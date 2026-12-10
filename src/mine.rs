//! Constraints a crate enforces in its source but does not declare in Cargo.toml.
//!
//! - `#[cfg(P)] compile_error!(...)`: P must be false. A file only built under
//!   `#[cfg(G)] mod m;` adds G to P.
//! - `#![cfg_attr(P, feature(...))]` turns on an unstable language feature: on a stable
//!   toolchain, P must be false.
//! - Rules of a dependency, rewritten over the parent's features: the dependency's feature
//!   `x` is on when the dependency declaration asks for it (or its defaults do), or when a
//!   parent feature enables `d/x`.
//!
//! Only code that is built when the crate is a dependency is read (not tests, benches,
//! examples or fuzz targets).

use crate::expr::{parse_cfg, Expr};
use crate::model::{Crate, Model};
use regex::Regex;
use std::collections::{BTreeMap, BTreeSet};
use std::path::{Path, PathBuf};
use std::sync::OnceLock;

#[derive(Clone, Debug)]
pub struct Rule {
    /// Must be false.
    pub forbidden: Expr,
    pub file: String,
    pub message: String,
    /// Dependency the rule comes from, if any.
    pub via: Option<String>,
}

fn re(cell: &'static OnceLock<Regex>, pat: &str) -> &'static Regex {
    cell.get_or_init(|| Regex::new(pat).unwrap())
}

/// Text inside balanced parentheses starting after an opening one at `start`; returns
/// (inner text, index after the closing parenthesis).
fn balanced(t: &str, start: usize) -> (&str, usize) {
    let b = t.as_bytes();
    let (mut i, mut depth) = (start, 1);
    while depth > 0 && i < b.len() {
        match b[i] {
            b'(' => depth += 1,
            b')' => depth -= 1,
            _ => {}
        }
        i += 1;
    }
    (&t[start..i.saturating_sub(1).max(start)], i)
}

fn window(t: &str, from: usize, len: usize) -> &str {
    let mut end = (from + len).min(t.len());
    while !t.is_char_boundary(end) {
        end -= 1;
    }
    &t[from.min(end)..end]
}

fn rust_files(dir: &Path, root: &Path, out: &mut Vec<PathBuf>) {
    let Ok(rd) = std::fs::read_dir(dir) else {
        return;
    };
    for e in rd.flatten() {
        let p = e.path();
        if p.is_dir() {
            let name = p.file_name().and_then(|n| n.to_str()).unwrap_or_default();
            let top = p.parent() == Some(root);
            if matches!(
                name,
                "tests" | "benches" | "examples" | "fuzz" | "target" | ".git"
            ) || (top && name.starts_with('.'))
            {
                continue;
            }
            rust_files(&p, root, out);
        } else if p.extension().is_some_and(|x| x == "rs") {
            out.push(p);
        }
    }
}

/// The `#[cfg(...)]` predicates on the `mod` items that lead to file `f`.
fn module_gate(root: &Path, f: &Path) -> Vec<String> {
    static MOD: OnceLock<Regex> = OnceLock::new();
    let src = root.join("src");
    let Ok(rel) = f.strip_prefix(&src) else {
        return vec![];
    };
    let mut parts: Vec<String> = rel
        .with_extension("")
        .iter()
        .map(|s| s.to_string_lossy().into_owned())
        .collect();
    if parts.last().map(String::as_str) == Some("mod") {
        parts.pop();
    }
    if parts.len() == 1 && matches!(parts[0].as_str(), "lib" | "main") {
        return vec![];
    }
    let mut gate = vec![];
    let mut parent = src.clone();
    for name in parts {
        let cands = if parent == src {
            vec![parent.join("lib.rs"), parent.join("main.rs")]
        } else {
            vec![parent.join("mod.rs"), parent.with_extension("rs")]
        };
        if let Some(t) = cands.iter().find_map(|c| std::fs::read_to_string(c).ok()) {
            let m = re(
                &MOD,
                r"^\]\s*(#\[[^\]]*\]\s*)*(pub(\([^)]*\))?\s+)?mod\s+([A-Za-z0-9_]+)\s*;",
            );
            for (i, _) in t.match_indices("#[cfg(") {
                let (pred, j) = balanced(&t, i + 6);
                if let Some(c) = m.captures(window(&t, j, 200)) {
                    if c[4] == name {
                        gate.push(pred.to_string());
                    }
                }
            }
        }
        parent = parent.join(&name);
    }
    gate
}

/// Rules of one crate's own source.
pub fn mine(root: &Path, features: &BTreeSet<String>) -> Vec<Rule> {
    static ERR: OnceLock<Regex> = OnceLock::new();
    static MSG: OnceLock<Regex> = OnceLock::new();
    static NIGHTLY: OnceLock<Regex> = OnceLock::new();
    let err = re(
        &ERR,
        r"^\]\s*(//[^\n]*\n\s*)*((::)?(core|std)::)?compile_error!",
    );
    let msg = re(
        &MSG,
        r#"compile_error!\s*[\(\{\[]\s*(?:concat!\s*\()?\s*"((?:[^"\\]|\\.)*)""#,
    );
    let nightly = re(&NIGHTLY, r"^\s*feature\s*\(");
    let known = |e: &Expr| {
        let mut v = vec![];
        e.vars(&mut v);
        v.iter().all(|f| features.contains(f))
    };
    let mut files = vec![];
    rust_files(root, root, &mut files);
    files.sort();
    let mut out: Vec<Rule> = vec![];
    for f in files {
        let Ok(text) = std::fs::read_to_string(&f) else {
            continue;
        };
        let rel = f
            .strip_prefix(root)
            .unwrap_or(&f)
            .to_string_lossy()
            .into_owned();
        let mut gate: Option<Vec<String>> = None;
        for (i, _) in text.match_indices("#[cfg(") {
            let (pred, j) = balanced(&text, i + 6);
            let rest = window(&text, j, 300);
            if !err.is_match(rest) {
                continue;
            }
            let g = gate.get_or_insert_with(|| module_gate(root, &f));
            let full = if g.is_empty() {
                pred.to_string()
            } else {
                format!("all({}, {pred})", g.join(", "))
            };
            let Some(e) = parse_cfg(&full) else { continue };
            if matches!(e, Expr::B(_)) || !known(&e) {
                continue; // fires always / never on this host, or names an unknown feature
            }
            let message = msg
                .captures(rest)
                .map(|c| c[1].to_string())
                .unwrap_or_default();
            out.push(Rule {
                forbidden: e,
                file: rel.clone(),
                message,
                via: None,
            });
        }
        for (i, _) in text.match_indices("#![cfg_attr(") {
            let (body, _) = balanced(&text, i + 12);
            let b = body.as_bytes();
            let mut depth = 0i32;
            let cut = (0..b.len()).find(|&k| {
                depth += match b[k] {
                    b'(' => 1,
                    b')' => -1,
                    _ => 0,
                };
                b[k] == b',' && depth == 0
            });
            let Some(cut) = cut else { continue };
            if !nightly.is_match(&body[cut + 1..]) {
                continue;
            }
            let Some(e) = parse_cfg(&body[..cut]) else {
                continue;
            };
            if matches!(e, Expr::B(_)) || !known(&e) {
                continue;
            }
            let what: String = body[cut + 1..].trim().chars().take(80).collect();
            out.push(Rule {
                forbidden: e,
                file: rel.clone(),
                message: format!("needs a nightly toolchain: {what}"),
                via: None,
            });
        }
    }
    dedup(out)
}

fn dedup(rules: Vec<Rule>) -> Vec<Rule> {
    let mut seen = BTreeSet::new();
    rules
        .into_iter()
        .filter(|r| seen.insert(r.forbidden.uvl()))
        .collect()
}

/// Rules of the direct dependencies, rewritten over the parent's features.
/// `source` gives a dependency's resolved crate and its source directory.
pub fn cross(
    parent: &Crate,
    pm: &Model,
    source: &dyn Fn(&crate::model::Dep) -> Option<(Crate, PathBuf)>,
) -> Vec<Rule> {
    let mut out = vec![];
    let mut seen = BTreeSet::new();
    for dep in parent.deps.iter().filter(|d| !d.dev) {
        if !seen.insert((dep.alias.clone(), dep.package.clone())) {
            continue; // the same dependency listed per target
        }
        // parent feature -> the dependency features it names directly
        let mut names: BTreeMap<String, Vec<String>> = BTreeMap::new();
        for (f, vals) in &parent.features {
            for v in vals {
                let x = v
                    .strip_prefix(&format!("{}/", dep.alias))
                    .or_else(|| v.strip_prefix(&format!("{}?/", dep.alias)));
                if let Some(x) = x {
                    names.entry(f.clone()).or_default().push(x.to_string());
                }
            }
        }
        if names.is_empty() && dep.features.is_empty() {
            continue;
        }
        let Some((dc, dir)) = source(dep) else {
            continue;
        };
        let dm = Model::new(&dc, true);
        let mut base: Vec<String> = dep.features.clone();
        if dep.default_features {
            base.push("default".into());
        }
        let always = dm.closure(&base);
        // dependency feature -> parent features that turn it on
        let mut users: BTreeMap<String, Vec<String>> = BTreeMap::new();
        for (f, xs) in &names {
            for y in dm.closure(xs) {
                users.entry(y).or_default().push(f.clone());
            }
        }
        let on = if pm.vars.contains(&format!("dep:{}", dep.alias)) {
            format!("dep:{}", dep.alias)
        } else {
            dep.alias.clone()
        };
        for rule in mine(&dir, &dm.selectable.iter().cloned().collect()) {
            let t = rule.forbidden.subst(&|x| {
                if always.contains(x) {
                    Expr::B(true)
                } else {
                    Expr::Any(
                        users
                            .get(x)
                            .into_iter()
                            .flatten()
                            .map(|s| Expr::F(s.clone()))
                            .collect(),
                    )
                }
            });
            if matches!(t, Expr::B(_)) {
                continue; // does not depend on the parent's choices
            }
            // a rule of an optional dependency only bites when it is built
            let t = if dep.optional {
                Expr::All(vec![Expr::F(on.clone()), t]).simplify()
            } else {
                t
            };
            out.push(Rule {
                forbidden: t,
                file: format!("{}-{}/{}", dc.name, dc.version, rule.file),
                message: rule.message,
                via: Some(dc.name.clone()),
            });
        }
    }
    dedup(out)
}
