//! A crate's Cargo features as a feature model.
//!
//! Semantics (Cargo reference, "Features"): a feature lists what it enables: other features
//! `f`, optional dependencies `dep:d`, dependency features `d/f` (which also enables `d` when
//! `d` is optional) and weak dependency features `d?/f` (which enable nothing on their own).
//! An optional dependency `d` gets an implicit feature `d` unless some feature names `dep:d`;
//! then `d` can only be switched on through the features that name it.
//!
//! A build is a set of features and optional dependencies closed under "enables". The model
//! is a set of implications, plus "dep:d => one of the features that enable it" for each
//! hidden optional dependency, so every closed set is exactly one model: counting models
//! counts distinct builds.
//!
//! Features whose name starts with `_` are private by convention ("don't rely on these"):
//! by default they cannot be chosen directly, only through the public features that enable
//! them (`--include-private` lifts this).

use crate::expr::Expr;
use serde_json::Value;
use std::collections::{BTreeMap, BTreeSet};

#[derive(Clone, Debug)]
pub struct Dep {
    /// Name used in this crate's features (the rename, if any).
    pub alias: String,
    /// Real package name.
    pub package: String,
    pub req: String,
    pub optional: bool,
    pub dev: bool,
    pub default_features: bool,
    pub features: Vec<String>,
}

/// What Cargo knows about one version of a crate.
#[derive(Clone, Debug)]
pub struct Crate {
    pub name: String,
    pub version: String,
    pub features: BTreeMap<String, Vec<String>>,
    pub deps: Vec<Dep>,
}

fn strs(v: &Value) -> Vec<String> {
    v.as_array()
        .map(|a| {
            a.iter()
                .filter_map(|x| x.as_str().map(str::to_string))
                .collect()
        })
        .unwrap_or_default()
}

fn feature_map(v: &Value, into: &mut BTreeMap<String, Vec<String>>) {
    if let Some(o) = v.as_object() {
        for (k, vals) in o {
            into.insert(k.clone(), strs(vals));
        }
    }
}

impl Crate {
    /// From one line of the crates.io sparse index.
    pub fn from_index(e: &Value) -> Crate {
        let mut features = BTreeMap::new();
        feature_map(&e["features"], &mut features);
        feature_map(&e["features2"], &mut features);
        let deps = e["deps"]
            .as_array()
            .map(|a| {
                a.iter()
                    .map(|d| {
                        let alias = d["name"].as_str().unwrap_or_default().to_string();
                        Dep {
                            package: d["package"]
                                .as_str()
                                .map(str::to_string)
                                .unwrap_or_else(|| alias.clone()),
                            alias,
                            req: d["req"].as_str().unwrap_or("*").to_string(),
                            optional: d["optional"].as_bool().unwrap_or(false),
                            dev: d["kind"].as_str() == Some("dev"),
                            default_features: d["default_features"].as_bool().unwrap_or(true),
                            features: strs(&d["features"]),
                        }
                    })
                    .collect()
            })
            .unwrap_or_default();
        Crate {
            name: e["name"].as_str().unwrap_or_default().into(),
            version: e["vers"].as_str().unwrap_or_default().into(),
            features,
            deps,
        }
    }

    /// From a package of `cargo metadata`.
    pub fn from_metadata(p: &Value) -> Crate {
        let mut features = BTreeMap::new();
        feature_map(&p["features"], &mut features);
        let deps = p["dependencies"]
            .as_array()
            .map(|a| {
                a.iter()
                    .map(|d| {
                        let package = d["name"].as_str().unwrap_or_default().to_string();
                        Dep {
                            alias: d["rename"]
                                .as_str()
                                .map(str::to_string)
                                .unwrap_or_else(|| package.clone()),
                            package,
                            req: d["req"].as_str().unwrap_or("*").to_string(),
                            optional: d["optional"].as_bool().unwrap_or(false),
                            dev: d["kind"].as_str() == Some("dev"),
                            default_features: d["uses_default_features"].as_bool().unwrap_or(true),
                            features: strs(&d["features"]),
                        }
                    })
                    .collect()
            })
            .unwrap_or_default();
        Crate {
            name: p["name"].as_str().unwrap_or_default().into(),
            version: p["version"].as_str().unwrap_or_default().into(),
            features,
            deps,
        }
    }
}

pub struct Model {
    pub name: String,
    pub version: String,
    /// Names a user can pass to `--features`: declared features and implicit ones.
    pub selectable: Vec<String>,
    /// Optional dependencies only reachable as `dep:d`.
    pub hidden: Vec<String>,
    /// Model variables: `selectable` followed by `dep:d` for each hidden dependency.
    pub vars: Vec<String>,
    pub enables: BTreeMap<String, Vec<String>>,
    pub enabled_by: BTreeMap<String, Vec<String>>,
    /// Private features (`_x`) that may only be on when something enables them.
    pub private: Vec<String>,
    /// Extra rules: each one is a predicate that must be FALSE (mined from the source).
    pub forbidden: Vec<Expr>,
}

impl Model {
    pub fn new(c: &Crate, include_private: bool) -> Model {
        let optional: BTreeSet<String> = c
            .deps
            .iter()
            .filter(|d| d.optional && !d.dev)
            .map(|d| d.alias.clone())
            .collect();
        let named_dep: BTreeSet<String> = c
            .features
            .values()
            .flatten()
            .filter_map(|v| v.strip_prefix("dep:"))
            .map(str::to_string)
            .collect();
        let features: Vec<String> = c.features.keys().cloned().collect();
        let implicit: Vec<String> = optional
            .iter()
            .filter(|d| !named_dep.contains(*d) && !c.features.contains_key(*d))
            .cloned()
            .collect();
        let hidden: Vec<String> = optional
            .iter()
            .filter(|d| named_dep.contains(*d))
            .cloned()
            .collect();
        let selectable: Vec<String> = features.iter().chain(&implicit).cloned().collect();
        let vars: Vec<String> = selectable
            .iter()
            .cloned()
            .chain(hidden.iter().map(|d| format!("dep:{d}")))
            .collect();
        let mut enables: BTreeMap<String, Vec<String>> =
            vars.iter().map(|v| (v.clone(), vec![])).collect();
        for (f, vals) in &c.features {
            for v in vals {
                let target = if v.starts_with("dep:") {
                    Some(v.clone())
                } else if v.contains("?/") {
                    None
                } else if let Some((d, _)) = v.split_once('/') {
                    if hidden.iter().any(|h| h == d) {
                        Some(format!("dep:{d}"))
                    } else if implicit.iter().any(|h| h == d) {
                        Some(d.to_string())
                    } else {
                        None
                    }
                } else if enables.contains_key(v) {
                    Some(v.clone())
                } else {
                    None
                };
                if let Some(t) = target {
                    if enables.contains_key(&t) && &t != f {
                        let e = enables.get_mut(f).unwrap();
                        if !e.contains(&t) {
                            e.push(t);
                        }
                    }
                }
            }
        }
        let mut enabled_by: BTreeMap<String, Vec<String>> = BTreeMap::new();
        for (f, vals) in &enables {
            for v in vals {
                enabled_by.entry(v.clone()).or_default().push(f.clone());
            }
        }
        let private = if include_private {
            vec![]
        } else {
            selectable
                .iter()
                .filter(|f| f.starts_with('_'))
                .cloned()
                .collect()
        };
        Model {
            name: c.name.clone(),
            version: c.version.clone(),
            selectable,
            hidden,
            vars,
            enables,
            enabled_by,
            private,
            forbidden: vec![],
        }
    }

    /// Features worth passing to `--features` for a build: public, switched on.
    pub fn public(&self) -> impl Iterator<Item = &String> {
        self.selectable
            .iter()
            .filter(move |f| !self.private.contains(f))
    }

    /// Everything a set of features turns on.
    pub fn closure<'a>(&self, start: impl IntoIterator<Item = &'a String>) -> BTreeSet<String> {
        let mut seen = BTreeSet::new();
        let mut todo: Vec<String> = start.into_iter().cloned().collect();
        while let Some(f) = todo.pop() {
            if !self.enables.contains_key(&f) || !seen.insert(f.clone()) {
                continue;
            }
            todo.extend(self.enables[&f].iter().cloned());
        }
        seen
    }

    /// Variables that may only be on when one of their enablers is.
    fn guarded(&self) -> Vec<String> {
        self.hidden
            .iter()
            .map(|d| format!("dep:{d}"))
            .chain(self.private.iter().cloned())
            .collect()
    }

    pub fn uvl(&self) -> String {
        let q = |s: &str| format!("\"{}\"", s.replace('"', ""));
        let mut out = format!(
            "features\n    {} {{abstract}}\n        optional\n",
            q(&self.name)
        );
        for v in &self.vars {
            out += &format!("            {}\n", q(v));
        }
        let mut cons = vec![];
        for (f, vals) in &self.enables {
            for v in vals {
                cons.push(format!("{} => {}", q(f), q(v)));
            }
        }
        for g in self.guarded() {
            let src = self.enabled_by.get(&g).cloned().unwrap_or_default();
            let rhs = if src.is_empty() {
                "false".to_string()
            } else {
                src.iter().map(|s| q(s)).collect::<Vec<_>>().join(" | ")
            };
            cons.push(format!("{} => {}", q(&g), rhs));
        }
        for e in &self.forbidden {
            cons.push(format!("!({})", e.uvl()));
        }
        if !cons.is_empty() {
            out += "\nconstraints\n";
            for c in cons {
                out += &format!("    {c}\n");
            }
        }
        out
    }

    /// CNF clauses over a variable numbering (used by `diff`; mined rules are not included).
    pub fn clauses(&self, var: &BTreeMap<String, i32>) -> Vec<Vec<i32>> {
        let mut cs = vec![];
        for (f, vals) in &self.enables {
            for v in vals {
                cs.push(vec![-var[f], var[v]]);
            }
        }
        for g in self.guarded() {
            let mut c = vec![-var[&g]];
            c.extend(
                self.enabled_by
                    .get(&g)
                    .into_iter()
                    .flatten()
                    .map(|s| var[s]),
            );
            cs.push(c);
        }
        cs
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn krate(features: &[(&str, &[&str])], optional: &[&str]) -> Crate {
        Crate {
            name: "c".into(),
            version: "1.0.0".into(),
            features: features
                .iter()
                .map(|(k, v)| (k.to_string(), v.iter().map(|s| s.to_string()).collect()))
                .collect(),
            deps: optional
                .iter()
                .map(|d| Dep {
                    alias: d.to_string(),
                    package: d.to_string(),
                    req: "1".into(),
                    optional: true,
                    dev: false,
                    default_features: true,
                    features: vec![],
                })
                .collect(),
        }
    }

    fn count(m: &Model) -> u64 {
        countless_core::Model::from_text(&m.uvl())
            .unwrap()
            .count()
            .to_string()
            .parse()
            .unwrap()
    }

    #[test]
    fn cargo_semantics() {
        // implicit feature `a`; `b` only through `dep:b`; `x?/f` enables nothing
        let c = krate(
            &[
                ("default", &["std"]),
                ("std", &[]),
                ("tls", &["dep:b"]),
                ("weak", &["a?/f"]),
            ],
            &["a", "b"],
        );
        let m = Model::new(&c, false);
        assert_eq!(m.selectable, ["default", "std", "tls", "weak", "a"]);
        assert_eq!(m.hidden, ["b"]);
        // default=>std; dep:b <=> tls: 2^5 selections, 3 * 2^3 distinct builds
        assert_eq!(count(&m), 24);
    }

    #[test]
    fn private_features() {
        let c = krate(&[("_p", &[]), ("json", &["_p"]), ("x", &[])], &[]);
        assert_eq!(count(&Model::new(&c, true)), 6); // _p free unless json
        assert_eq!(count(&Model::new(&c, false)), 4); // _p exactly when json
    }
}
