//! cargo-countless: count, sample and check the feature combinations of a Rust crate exactly.

mod diff;
mod expr;
mod mine;
mod model;
mod source;

use clap::{Args, Parser, Subcommand};
use countless_core::{rng::Rng, BigUint};
use expr::Expr;
use mine::Rule;
use model::{Crate, Dep, Model};
use regex::Regex;
use source::{Local, Res};
use std::path::PathBuf;
use std::process::Command;

#[derive(Parser)]
#[command(name = "cargo-countless", bin_name = "cargo countless", version, about, long_about = None)]
struct Cli {
    #[command(subcommand)]
    cmd: Cmd,
}

#[derive(Args, Clone)]
struct Target {
    /// A crate on crates.io, as NAME or NAME@VERSION. Without it, the local package.
    krate: Option<String>,
    /// Path to Cargo.toml of the local package
    #[arg(long)]
    manifest_path: Option<PathBuf>,
    /// Package to use in a workspace
    #[arg(short, long)]
    package: Option<String>,
    /// Let private features (named `_x`) be chosen directly
    #[arg(long)]
    include_private: bool,
    /// Add the constraints mined from the source of the crate and its dependencies
    #[arg(long)]
    repair: bool,
}

#[derive(Subcommand)]
enum Cmd {
    /// Count the distinct builds exactly
    Count(Target),
    /// Print the feature model in UVL
    Uvl(Target),
    /// Draw builds uniformly at random, as a GitHub Actions matrix
    Matrix {
        #[command(flatten)]
        t: Target,
        /// Number of builds
        #[arg(short, default_value_t = 20)]
        n: usize,
        #[arg(long, default_value_t = 1)]
        seed: u64,
        /// json: {"include": [...]}; github: `matrix=...` for $GITHUB_OUTPUT; lines: one feature list per line
        #[arg(long, default_value = "json")]
        format: String,
    },
    /// List the constraints the source enforces but Cargo.toml does not declare
    Mine {
        #[command(flatten)]
        t: Target,
        /// Confirm each rule by compiling a build that breaks it (drops rules whose build compiles)
        #[arg(long)]
        confirm: bool,
    },
    /// Compile uniformly drawn builds with `cargo check` and estimate how much of the space builds
    Check {
        #[command(flatten)]
        t: Target,
        #[arg(short, default_value_t = 20)]
        n: usize,
        #[arg(long, default_value_t = 1)]
        seed: u64,
    },
    /// Compare the feature spaces of two published versions: builds lost and gained
    Diff {
        krate: String,
        old: String,
        new: String,
    },
    /// Diff every pair of consecutive releases; flag semver-compatible ones that remove
    /// features or lose builds
    History {
        krate: String,
        /// Show every release that changes the feature space, not only the flagged ones
        #[arg(long)]
        all: bool,
    },
}

enum Src {
    Local(Local),
    Remote(Crate),
}

impl Src {
    fn load(t: &Target) -> Res<Src> {
        match &t.krate {
            Some(spec) => {
                let (name, ver) = spec
                    .split_once('@')
                    .map(|(a, b)| (a, Some(b)))
                    .unwrap_or((spec, None));
                Ok(Src::Remote(source::index_crate(name, ver)?))
            }
            None => Ok(Src::Local(source::local(
                t.manifest_path.as_deref(),
                t.package.as_deref(),
            )?)),
        }
    }
    fn krate(&self) -> &Crate {
        match self {
            Src::Local(l) => &l.krate,
            Src::Remote(c) => c,
        }
    }
    fn dir(&self) -> Res<PathBuf> {
        match self {
            Src::Local(l) => Ok(l.dir.clone()),
            Src::Remote(c) => source::crate_source(&c.name, &c.version),
        }
    }
    fn dep(&self, d: &Dep) -> Option<(Crate, PathBuf)> {
        match self {
            Src::Local(l) => l.dep(d),
            Src::Remote(_) => {
                let c = source::resolve(&d.package, &d.req).ok()?;
                let dir = source::crate_source(&c.name, &c.version).ok()?;
                Some((c, dir))
            }
        }
    }
    fn rules(&self, m: &Model) -> Res<Vec<Rule>> {
        let dir = self.dir()?;
        let mut rules = mine::mine(&dir, &m.selectable.iter().cloned().collect());
        rules.extend(mine::cross(self.krate(), m, &|d| self.dep(d)));
        Ok(rules)
    }
    /// Compile one build; Some(true) = compiles, Some(false) = does not, None = could not tell.
    fn build(&self, features: &[String]) -> (Option<bool>, Vec<String>) {
        let mut cmd = Command::new(std::env::var("CARGO").unwrap_or_else(|_| "cargo".into()));
        let _probe;
        match self {
            Src::Local(l) => {
                cmd.args([
                    "check",
                    "--quiet",
                    "--message-format=short",
                    "--no-default-features",
                    "--manifest-path",
                ])
                .arg(&l.manifest)
                .arg("--features")
                .arg(features.join(","));
            }
            Src::Remote(c) => {
                let dir = std::env::temp_dir()
                    .join(format!("cargo-countless-probe-{}", std::process::id()));
                let _ = std::fs::create_dir_all(dir.join("src"));
                let _ = std::fs::write(dir.join("src/lib.rs"), "");
                let feats: Vec<String> = features.iter().map(|f| format!("{f:?}")).collect();
                let toml = format!(
                    "[package]\nname = \"probe\"\nversion = \"0.0.0\"\nedition = \"2021\"\n\n[dependencies]\n{:?} = {{ version = \"={}\", default-features = false, features = [{}] }}\n\n[workspace]\n",
                    c.name, c.version, feats.join(", ")
                );
                let _ = std::fs::write(dir.join("Cargo.toml"), toml);
                let target = std::env::var("HOME")
                    .map(|h| PathBuf::from(h).join(".cache/cargo-countless/target"))
                    .unwrap_or(dir.join("target"));
                cmd.args(["check", "--quiet", "--message-format=short"])
                    .current_dir(&dir)
                    .env("CARGO_TARGET_DIR", target);
                _probe = dir;
            }
        }
        let Ok(out) = cmd.output() else {
            return (None, vec!["could not run cargo".into()]);
        };
        let err = String::from_utf8_lossy(&out.stderr);
        let re = Regex::new(r"(?m)error(\[E\d+\])?: (.*)$").unwrap();
        let errors: Vec<String> = re
            .captures_iter(&err)
            .map(|c| c[2].to_string())
            .take(3)
            .collect();
        (Some(out.status.success()), errors)
    }
}

fn compile(m: &Model) -> Res<countless_core::Model> {
    countless_core::Model::from_text(&m.uvl()).map_err(|e| e.to_string())
}

/// `n` uniform builds, each as the public features to pass to `--features`.
fn sample(m: &Model, n: usize, seed: u64) -> Res<Vec<Vec<String>>> {
    let c = compile(m)?;
    let idx: Vec<(String, usize)> = m
        .public()
        .filter_map(|f| c.find(f).map(|i| (f.clone(), i + 1)))
        .collect();
    let open = c.dnnf.open();
    let mut rng = Rng::new(seed);
    Ok(c.dnnf
        .sample(&open, n, &mut rng)
        .into_iter()
        .map(|s| {
            idx.iter()
                .filter(|(_, i)| s[*i])
                .map(|(f, _)| f.clone())
                .collect()
        })
        .collect())
}

fn sci(n: &BigUint) -> String {
    let s = n.to_string();
    if s.len() <= 15 {
        let mut out = String::new();
        for (i, ch) in s.chars().enumerate() {
            if i > 0 && (s.len() - i).is_multiple_of(3) {
                out.push(',');
            }
            out.push(ch);
        }
        out
    } else {
        format!("{}.{}e{}", &s[..1], &s[1..3], s.len() - 1)
    }
}

fn wilson(k: usize, n: usize) -> (f64, f64) {
    if n == 0 {
        return (0.0, 1.0);
    }
    let (z, p, n) = (1.96f64, k as f64 / n as f64, n as f64);
    let d = 1.0 + z * z / n;
    let c = (p + z * z / (2.0 * n)) / d;
    let h = z * (p * (1.0 - p) / n + z * z / (4.0 * n * n)).sqrt() / d;
    ((c - h).max(0.0), (c + h).min(1.0))
}

fn load_model(t: &Target) -> Res<(Src, Model, Vec<Rule>)> {
    let src = Src::load(t)?;
    let mut m = Model::new(src.krate(), t.include_private);
    let mut rules = vec![];
    if t.repair {
        rules = src.rules(&m)?;
        m.forbidden = rules.iter().map(|r| r.forbidden.clone()).collect();
    }
    Ok((src, m, rules))
}

fn run() -> Res<()> {
    // `cargo countless ...` runs us as `cargo-countless countless ...`
    let mut args: Vec<String> = std::env::args().collect();
    if args.get(1).map(String::as_str) == Some("countless") {
        args.remove(1);
    }
    match Cli::parse_from(args).cmd {
        Cmd::Count(t) => {
            let (_src, m, rules) = load_model(&t)?;
            let n = compile(&m)?.count();
            let public = m.public().count();
            print!("{} {}: {} features", m.name, m.version, public);
            if !m.private.is_empty() {
                print!(" (+{} private)", m.private.len());
            }
            println!(", 2^{public} selections, {} distinct builds", sci(&n));
            if t.repair {
                let mut d = m;
                d.forbidden.clear();
                let declared = compile(&d)?.count();
                let share = countless_core::ratio(&n, &declared);
                println!(
                    "{} mined rules; {} of the {} declared builds respect them ({:.0}%)",
                    rules.len(),
                    sci(&n),
                    sci(&declared),
                    100.0 * share
                );
            }
        }
        Cmd::Uvl(t) => print!("{}", load_model(&t)?.1.uvl()),
        Cmd::Matrix { t, n, seed, format } => {
            let (_, m, _) = load_model(&t)?;
            let rows = sample(&m, n, seed)?;
            let json = serde_json::json!({"include": rows.iter().map(|r| serde_json::json!({"features": r.join(",")})).collect::<Vec<_>>()});
            match format.as_str() {
                "github" => println!("matrix={json}"),
                "lines" => rows.iter().for_each(|r| println!("{}", r.join(","))),
                _ => println!("{json}"),
            }
        }
        Cmd::Mine { t, confirm } => {
            let (src, m, _) = load_model(&Target {
                repair: false,
                ..t.clone()
            })?;
            let rules = src.rules(&m)?;
            if rules.is_empty() {
                println!("no hidden constraints found");
            }
            for (i, r) in rules.iter().enumerate() {
                let mut line = format!("forbid {:<40} {}", r.forbidden.show(), r.file);
                if let Some(v) = &r.via {
                    line += &format!(" (dependency {v})");
                }
                if !r.message.is_empty() {
                    line += &format!("  \"{}\"", r.message.chars().take(90).collect::<String>());
                }
                if confirm {
                    // a build that breaks this rule and respects the others
                    let mut v = Model::new(src.krate(), t.include_private);
                    v.forbidden = rules
                        .iter()
                        .enumerate()
                        .filter(|(j, _)| *j != i)
                        .map(|(_, o)| o.forbidden.clone())
                        .collect();
                    v.forbidden.push(Expr::Not(Box::new(r.forbidden.clone())));
                    let build = sample(&v, 1, 1)
                        .ok()
                        .and_then(|s| s.into_iter().next())
                        .or_else(|| {
                            v.forbidden = vec![Expr::Not(Box::new(r.forbidden.clone()))];
                            sample(&v, 1, 1).ok().and_then(|s| s.into_iter().next())
                        });
                    let verdict = match build {
                        None => "cannot be broken (no build violates it)".to_string(),
                        Some(b) => match src.build(&b) {
                            (Some(false), _) => format!("CONFIRMED (--features {})", b.join(",")),
                            (Some(true), _) => format!(
                                "rejected: a build that breaks it compiles (--features {})",
                                b.join(",")
                            ),
                            (None, e) => format!("unknown: {}", e.join("; ")),
                        },
                    };
                    line += &format!("\n       {verdict}");
                }
                println!("{line}");
            }
        }
        Cmd::Check { t, n, seed } => {
            let (src, m, _) = load_model(&t)?;
            let total = compile(&m)?.count();
            let rows = sample(&m, n, seed)?;
            let mut fail = 0;
            let mut done = 0;
            for (i, r) in rows.iter().enumerate() {
                let (ok, errors) = src.build(r);
                match ok {
                    Some(true) => println!("[{}/{n}] ok    {}", i + 1, r.join(",")),
                    Some(false) => {
                        fail += 1;
                        println!(
                            "[{}/{n}] FAIL  {}\n        {}",
                            i + 1,
                            r.join(","),
                            errors.first().cloned().unwrap_or_default()
                        );
                    }
                    None => println!("[{}/{n}] ?     {}", i + 1, errors.join("; ")),
                }
                if ok.is_some() {
                    done += 1;
                }
            }
            let (lo, hi) = wilson(fail, done);
            println!(
                "\n{fail} of {done} uniform builds fail. Estimated share of the {} builds that do not compile: {:.0}% (95% CI {:.0}%–{:.0}%)",
                sci(&total),
                100.0 * fail as f64 / done.max(1) as f64,
                100.0 * lo,
                100.0 * hi
            );
        }
        Cmd::Diff { krate, old, new } => {
            let a = Model::new(&source::index_crate(&krate, Some(&old))?, false);
            let b = Model::new(&source::index_crate(&krate, Some(&new))?, false);
            let d = diff::diff(&a, &b)?;
            println!("{krate} {old} -> {new}: {}", d.kind);
            println!(
                "  builds: {} -> {}  (lost {}, gained {}, shared {})",
                sci(&d.old),
                sci(&d.new),
                sci(&d.lost),
                sci(&d.gained),
                sci(&d.shared)
            );
            if !d.removed.is_empty() {
                println!("  features removed: {}", d.removed.join(", "));
            }
            if !d.added.is_empty() {
                println!("  features added: {}", d.added.join(", "));
            }
        }
        Cmd::History { krate, all } => {
            let vs = source::versions(&krate)?;
            let rows = source::index(&krate)?;
            let model = |v: &str| {
                rows.iter()
                    .find(|r| r["vers"].as_str() == Some(v))
                    .map(|r| Model::new(&Crate::from_index(r), false))
            };
            let compatible = |a: &semver::Version, b: &semver::Version| {
                if a.major > 0 {
                    a.major == b.major
                } else if a.minor > 0 {
                    b.major == 0 && a.minor == b.minor
                } else {
                    b.major == 0 && b.minor == 0 && a.patch == b.patch
                }
            };
            let (mut flagged, mut changed) = (0, 0);
            for w in vs.windows(2) {
                let (Some(a), Some(b)) = (model(&w[0]), model(&w[1])) else {
                    continue;
                };
                let d = diff::diff(&a, &b)?;
                if d.kind == "refactoring" {
                    continue;
                }
                changed += 1;
                let compat = compatible(
                    &semver::Version::parse(&w[0]).unwrap(),
                    &semver::Version::parse(&w[1]).unwrap(),
                );
                let zero = BigUint::from(0u32);
                let flag = compat && (!d.removed.is_empty() || d.lost != zero);
                flagged += flag as usize;
                if flag || all {
                    let mut line = format!(
                        "{}{} -> {}: {} (lost {}, gained {})",
                        if flag { "! " } else { "  " },
                        w[0],
                        w[1],
                        d.kind,
                        sci(&d.lost),
                        sci(&d.gained)
                    );
                    if !d.removed.is_empty() {
                        line += &format!("; removed {}", d.removed.join(", "));
                    }
                    println!("{line}");
                }
            }
            println!("{krate}: {} releases, {changed} change the feature space, {flagged} semver-compatible ones remove features or lose builds (marked !)", vs.len());
        }
    }
    Ok(())
}

fn main() {
    if let Err(e) = run() {
        eprintln!("error: {e}");
        std::process::exit(1);
    }
}
