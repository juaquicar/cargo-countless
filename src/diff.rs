//! Semantic diff of two feature spaces by exact counting.
//!
//! Both versions are put over the union of their variables (a variable a version does not
//! have is forced off). With A and B the two CNFs, lost = #(A and not B), gained =
//! #(B and not A), shared = #(A and B). `not B` is encoded with one fresh variable per
//! clause, defined by a full equivalence, so the counts stay exact. Classification after
//! Thüm, Batory and Kästner (ICSE 2009).

use crate::model::Model;
use countless_core::BigUint;
use std::collections::{BTreeMap, BTreeSet};

pub struct Diff {
    pub old: BigUint,
    pub new: BigUint,
    pub lost: BigUint,
    pub gained: BigUint,
    pub shared: BigUint,
    pub kind: &'static str,
    pub removed: Vec<String>,
    pub added: Vec<String>,
}

pub fn count(clauses: &[Vec<i32>], n: usize) -> Result<BigUint, String> {
    let mut text = format!("p cnf {n} {}\n", clauses.len());
    for c in clauses {
        for l in c {
            text += &format!("{l} ");
        }
        text += "0\n";
    }
    let m = countless_core::Model::from_text(&text).map_err(|e| e.to_string())?;
    Ok(m.count())
}

pub fn diff(a: &Model, b: &Model) -> Result<Diff, String> {
    let names: BTreeSet<&String> = a.vars.iter().chain(&b.vars).collect();
    let var: BTreeMap<String, i32> = names
        .iter()
        .enumerate()
        .map(|(i, v)| ((*v).clone(), i as i32 + 1))
        .collect();
    let n = var.len();
    let off = |m: &Model| -> Vec<Vec<i32>> {
        var.iter()
            .filter(|(v, _)| !m.vars.contains(v))
            .map(|(_, &i)| vec![-i])
            .collect()
    };
    let ca: Vec<Vec<i32>> = a.clauses(&var).into_iter().chain(off(a)).collect();
    let cb: Vec<Vec<i32>> = b.clauses(&var).into_iter().chain(off(b)).collect();
    let and_not = |x: &[Vec<i32>], y: &[Vec<i32>]| -> Result<BigUint, String> {
        let mut cnf: Vec<Vec<i32>> = x.to_vec();
        let mut k = n as i32;
        let mut ts = vec![];
        for c in y {
            k += 1;
            ts.push(k);
            // t <-> clause c is false
            for &l in c {
                cnf.push(vec![-k, -l]);
            }
            cnf.push(std::iter::once(k).chain(c.iter().copied()).collect());
        }
        cnf.push(ts);
        count(&cnf, k as usize)
    };
    let lost = and_not(&ca, &cb)?;
    let gained = and_not(&cb, &ca)?;
    let both: Vec<Vec<i32>> = ca.iter().chain(&cb).cloned().collect();
    let shared = count(&both, n)?;
    let zero = BigUint::from(0u32);
    let kind = match (lost == zero, gained == zero) {
        (true, true) => "refactoring",
        (false, true) => "specialization",
        (true, false) => "generalization",
        _ => "arbitrary edit",
    };
    let sa: BTreeSet<&String> = a.selectable.iter().collect();
    let sb: BTreeSet<&String> = b.selectable.iter().collect();
    Ok(Diff {
        old: &lost + &shared,
        new: &gained + &shared,
        lost,
        gained,
        shared,
        kind,
        removed: sa.difference(&sb).map(|s| s.to_string()).collect(),
        added: sb.difference(&sa).map(|s| s.to_string()).collect(),
    })
}
