//! Where crates come from: the crates.io sparse index, `cargo metadata` for a local
//! package, and the crate sources (Cargo's registry cache, or a download).

use crate::model::{Crate, Dep};
use serde_json::Value;
use std::path::{Path, PathBuf};
use std::process::Command;

const UA: &str = concat!(
    "cargo-countless/",
    env!("CARGO_PKG_VERSION"),
    " (https://github.com/juaquicar/cargo-countless)"
);

pub type Res<T> = Result<T, String>;

fn get(url: &str) -> Res<ureq::Response> {
    ureq::get(url)
        .set("User-Agent", UA)
        .call()
        .map_err(|e| format!("{url}: {e}"))
}

/// Every published, non-yanked version of a crate, oldest first (index order).
pub fn index(name: &str) -> Res<Vec<Value>> {
    let n = name.to_lowercase();
    let path = match n.len() {
        1 => format!("1/{n}"),
        2 => format!("2/{n}"),
        3 => format!("3/{}/{n}", &n[..1]),
        _ => format!("{}/{}/{n}", &n[..2], &n[2..4]),
    };
    let body = get(&format!("https://index.crates.io/{path}"))?
        .into_string()
        .map_err(|e| e.to_string())?;
    Ok(body
        .lines()
        .filter_map(|l| serde_json::from_str::<Value>(l).ok())
        .filter(|r| !r["yanked"].as_bool().unwrap_or(false))
        .collect())
}

fn semver_of(r: &Value) -> Option<semver::Version> {
    semver::Version::parse(r["vers"].as_str()?).ok()
}

/// One version (exact), or the newest stable one.
pub fn index_crate(name: &str, version: Option<&str>) -> Res<Crate> {
    let rows = index(name)?;
    let pick = match version {
        Some(v) => rows.iter().find(|r| r["vers"].as_str() == Some(v)),
        None => rows
            .iter()
            .filter(|r| semver_of(r).is_some_and(|v| v.pre.is_empty()))
            .max_by_key(|r| semver_of(r))
            .or(rows.last()),
    };
    pick.map(Crate::from_index)
        .ok_or_else(|| format!("{name} {} not found on crates.io", version.unwrap_or("")))
}

/// Newest version that satisfies a requirement.
pub fn resolve(name: &str, req: &str) -> Res<Crate> {
    let req = semver::VersionReq::parse(req).map_err(|e| e.to_string())?;
    let rows = index(name)?;
    rows.iter()
        .filter(|r| semver_of(r).is_some_and(|v| req.matches(&v)))
        .max_by_key(|r| semver_of(r))
        .map(Crate::from_index)
        .ok_or_else(|| format!("no version of {name} matches {req}"))
}

/// Versions in semver order (stable only).
pub fn versions(name: &str) -> Res<Vec<String>> {
    let mut v: Vec<semver::Version> = index(name)?
        .iter()
        .filter_map(semver_of)
        .filter(|v| v.pre.is_empty())
        .collect();
    v.sort();
    v.dedup();
    Ok(v.into_iter().map(|v| v.to_string()).collect())
}

/// A local package and everything `cargo metadata` resolved for it.
pub struct Local {
    pub krate: Crate,
    pub dir: PathBuf,
    pub manifest: PathBuf,
    /// Resolved packages of the dependency graph: (crate, source directory).
    pub graph: Vec<(Crate, PathBuf)>,
}

pub fn local(manifest_path: Option<&Path>, package: Option<&str>) -> Res<Local> {
    let mut cmd = Command::new(std::env::var("CARGO").unwrap_or_else(|_| "cargo".into()));
    cmd.args(["metadata", "--format-version", "1"]);
    if let Some(m) = manifest_path {
        cmd.arg("--manifest-path").arg(m);
    }
    let out = cmd.output().map_err(|e| format!("cargo metadata: {e}"))?;
    if !out.status.success() {
        return Err(String::from_utf8_lossy(&out.stderr).trim().to_string());
    }
    let meta: Value = serde_json::from_slice(&out.stdout).map_err(|e| e.to_string())?;
    let pkgs = meta["packages"].as_array().cloned().unwrap_or_default();
    let members: Vec<&str> = meta["workspace_members"]
        .as_array()
        .map(|a| a.iter().filter_map(Value::as_str).collect())
        .unwrap_or_default();
    let root_id = meta["resolve"]["root"].as_str();
    let pkg = pkgs
        .iter()
        .find(|p| match package {
            Some(n) => {
                p["name"].as_str() == Some(n)
                    && members.contains(&p["id"].as_str().unwrap_or_default())
            }
            None => root_id.is_some_and(|r| p["id"].as_str() == Some(r)),
        })
        .or_else(|| {
            (package.is_none() && members.len() == 1)
                .then(|| pkgs.iter().find(|p| p["id"].as_str() == Some(members[0])))
                .flatten()
        })
        .ok_or(
            "no package selected: run inside a package or pass -p NAME (workspace) or a crate name",
        )?;
    let manifest = PathBuf::from(pkg["manifest_path"].as_str().unwrap_or_default());
    let graph = pkgs
        .iter()
        .map(|p| {
            (
                Crate::from_metadata(p),
                PathBuf::from(p["manifest_path"].as_str().unwrap_or_default())
                    .parent()
                    .unwrap()
                    .to_path_buf(),
            )
        })
        .collect();
    Ok(Local {
        krate: Crate::from_metadata(pkg),
        dir: manifest.parent().unwrap().to_path_buf(),
        manifest,
        graph,
    })
}

impl Local {
    /// The resolved package for a dependency (newest one in the graph matching the requirement).
    pub fn dep(&self, d: &Dep) -> Option<(Crate, PathBuf)> {
        let req = semver::VersionReq::parse(&d.req).ok()?;
        self.graph
            .iter()
            .filter(|(c, _)| {
                c.name == d.package
                    && semver::Version::parse(&c.version).is_ok_and(|v| req.matches(&v))
            })
            .max_by_key(|(c, _)| semver::Version::parse(&c.version).ok())
            .cloned()
    }
}

/// Source directory of a published crate: Cargo's registry cache, else a download into
/// `~/.cache/cargo-countless`.
pub fn crate_source(name: &str, version: &str) -> Res<PathBuf> {
    let home = std::env::var("HOME")
        .map(PathBuf::from)
        .map_err(|_| "HOME is not set")?;
    let cargo_home = std::env::var("CARGO_HOME")
        .map(PathBuf::from)
        .unwrap_or_else(|_| home.join(".cargo"));
    let dirname = format!("{name}-{version}");
    if let Ok(rd) = std::fs::read_dir(cargo_home.join("registry/src")) {
        for e in rd.flatten() {
            let p = e.path().join(&dirname);
            if p.join("Cargo.toml").exists() {
                return Ok(p);
            }
        }
    }
    let cache = home.join(".cache/cargo-countless");
    let dir = cache.join(&dirname);
    if dir.join("Cargo.toml").exists() {
        return Ok(dir);
    }
    std::fs::create_dir_all(&cache).map_err(|e| e.to_string())?;
    let resp = get(&format!(
        "https://static.crates.io/crates/{name}/{dirname}.crate"
    ))?;
    let mut ar = tar::Archive::new(flate2::read::GzDecoder::new(resp.into_reader()));
    for entry in ar.entries().map_err(|e| e.to_string())? {
        let mut entry = entry.map_err(|e| e.to_string())?;
        let path = entry.path().map_err(|e| e.to_string())?.into_owned();
        // keep inside the cache: every entry must start with name-version/
        if !path.starts_with(&dirname)
            || path
                .components()
                .any(|c| matches!(c, std::path::Component::ParentDir))
        {
            continue;
        }
        if entry.header().entry_type().is_file() {
            let dest = cache.join(&path);
            std::fs::create_dir_all(dest.parent().unwrap()).map_err(|e| e.to_string())?;
            entry.unpack(&dest).map_err(|e| e.to_string())?;
        }
    }
    Ok(dir)
}
