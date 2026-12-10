//! Boolean expressions over feature names, and `cfg(...)` predicates read into them.
//!
//! In a predicate, `feature = "x"` becomes a variable; every other key (target_os,
//! target_arch, custom `--cfg` flags, ...) is evaluated for the host build, where custom
//! flags are unset.

#[derive(Clone, Debug, PartialEq)]
pub enum Expr {
    B(bool),
    F(String),
    Not(Box<Expr>),
    All(Vec<Expr>),
    Any(Vec<Expr>),
}

impl Expr {
    /// Constant-fold.
    pub fn simplify(self) -> Expr {
        match self {
            Expr::Not(e) => match e.simplify() {
                Expr::B(b) => Expr::B(!b),
                Expr::Not(x) => *x,
                x => Expr::Not(Box::new(x)),
            },
            Expr::All(xs) => {
                let mut out = vec![];
                for x in xs.into_iter().map(Expr::simplify) {
                    match x {
                        Expr::B(false) => return Expr::B(false),
                        Expr::B(true) => {}
                        x => out.push(x),
                    }
                }
                match out.len() {
                    0 => Expr::B(true),
                    1 => out.pop().unwrap(),
                    _ => Expr::All(out),
                }
            }
            Expr::Any(xs) => {
                let mut out = vec![];
                for x in xs.into_iter().map(Expr::simplify) {
                    match x {
                        Expr::B(true) => return Expr::B(true),
                        Expr::B(false) => {}
                        x => out.push(x),
                    }
                }
                match out.len() {
                    0 => Expr::B(false),
                    1 => out.pop().unwrap(),
                    _ => Expr::Any(out),
                }
            }
            e => e,
        }
    }

    pub fn vars(&self, out: &mut Vec<String>) {
        match self {
            Expr::F(f) => out.push(f.clone()),
            Expr::Not(e) => e.vars(out),
            Expr::All(xs) | Expr::Any(xs) => xs.iter().for_each(|x| x.vars(out)),
            Expr::B(_) => {}
        }
    }

    /// Replace every variable, then fold.
    pub fn subst(&self, f: &dyn Fn(&str) -> Expr) -> Expr {
        match self {
            Expr::F(x) => f(x),
            Expr::Not(e) => Expr::Not(Box::new(e.subst(f))),
            Expr::All(xs) => Expr::All(xs.iter().map(|x| x.subst(f)).collect()),
            Expr::Any(xs) => Expr::Any(xs.iter().map(|x| x.subst(f)).collect()),
            Expr::B(b) => Expr::B(*b),
        }
        .simplify()
    }

    pub fn uvl(&self) -> String {
        match self {
            Expr::B(b) => b.to_string(),
            Expr::F(f) => format!("\"{}\"", f.replace('"', "")),
            Expr::Not(e) => format!("!({})", e.uvl()),
            Expr::All(xs) => format!(
                "({})",
                xs.iter().map(Expr::uvl).collect::<Vec<_>>().join(" & ")
            ),
            Expr::Any(xs) => format!(
                "({})",
                xs.iter().map(Expr::uvl).collect::<Vec<_>>().join(" | ")
            ),
        }
    }

    /// Short human form, e.g. `ffi & !(client & http1)`.
    pub fn show(&self) -> String {
        match self {
            Expr::B(b) => b.to_string(),
            Expr::F(f) => f.clone(),
            Expr::Not(e) => match **e {
                Expr::F(_) => format!("!{}", e.show()),
                _ => format!("!({})", e.show()),
            },
            Expr::All(xs) => xs
                .iter()
                .map(|x| paren(x, true))
                .collect::<Vec<_>>()
                .join(" & "),
            Expr::Any(xs) => xs
                .iter()
                .map(|x| paren(x, false))
                .collect::<Vec<_>>()
                .join(" | "),
        }
    }
}

fn paren(x: &Expr, in_and: bool) -> String {
    match x {
        Expr::Any(_) if in_and => format!("({})", x.show()),
        Expr::All(_) if !in_and => format!("({})", x.show()),
        _ => x.show(),
    }
}

/// The host build's cfg values (custom flags are unset).
fn host(key: &str, value: Option<&str>) -> bool {
    use std::env::consts::{ARCH, FAMILY, OS};
    let width = (std::mem::size_of::<usize>() * 8).to_string();
    match (key, value) {
        ("unix", None) => FAMILY == "unix",
        ("windows", None) => FAMILY == "windows",
        ("debug_assertions", None) => true,
        ("target_os", Some(v)) => v == OS,
        ("target_family", Some(v)) => v == FAMILY,
        ("target_arch", Some(v)) => v == ARCH,
        ("target_pointer_width", Some(v)) => v == width,
        ("target_endian", Some(v)) => {
            v == if cfg!(target_endian = "little") {
                "little"
            } else {
                "big"
            }
        }
        ("panic", Some(v)) => v == "unwind",
        ("target_env", Some(v)) => {
            v == if cfg!(target_env = "gnu") {
                "gnu"
            } else if cfg!(target_env = "msvc") {
                "msvc"
            } else {
                ""
            }
        }
        _ => false,
    }
}

/// Read a `cfg(...)` predicate (the text inside the parentheses).
pub fn parse_cfg(src: &str) -> Option<Expr> {
    let toks = tokenize(src)?;
    let mut i = 0;
    let e = parse(&toks, &mut i)?;
    (i == toks.len()).then(|| e.simplify())
}

fn tokenize(s: &str) -> Option<Vec<String>> {
    let b = s.as_bytes();
    let mut out = vec![];
    let mut i = 0;
    while i < b.len() {
        let c = b[i];
        if c.is_ascii_whitespace() {
            i += 1;
        } else if matches!(c, b'(' | b')' | b',' | b'=') {
            out.push((c as char).to_string());
            i += 1;
        } else if c == b'"' {
            let mut j = i + 1;
            while j < b.len() && b[j] != b'"' {
                j += if b[j] == b'\\' { 2 } else { 1 };
            }
            out.push(s.get(i..(j + 1).min(b.len()))?.to_string());
            i = j + 1;
        } else if c.is_ascii_alphabetic() || c == b'_' {
            let mut j = i;
            while j < b.len() && (b[j].is_ascii_alphanumeric() || b[j] == b'_') {
                j += 1;
            }
            out.push(s[i..j].to_string());
            i = j;
        } else if c == b'/' && b.get(i + 1) == Some(&b'/') {
            while i < b.len() && b[i] != b'\n' {
                i += 1;
            }
        } else {
            return None;
        }
    }
    Some(out)
}

fn parse(t: &[String], i: &mut usize) -> Option<Expr> {
    let head = t.get(*i)?.clone();
    *i += 1;
    if matches!(head.as_str(), "all" | "any" | "not") && t.get(*i).map(String::as_str) == Some("(")
    {
        *i += 1;
        let mut args = vec![];
        while t.get(*i)?.as_str() != ")" {
            args.push(parse(t, i)?);
            if t.get(*i)?.as_str() == "," {
                *i += 1;
            }
        }
        *i += 1;
        return Some(match head.as_str() {
            "all" => Expr::All(args),
            "any" => Expr::Any(args),
            _ => Expr::Not(Box::new(args.into_iter().next()?)),
        });
    }
    if !(head.starts_with(|c: char| c.is_ascii_alphabetic() || c == '_')) {
        return None;
    }
    if t.get(*i).map(String::as_str) == Some("=") {
        *i += 1;
        let v = t.get(*i)?.trim_matches('"').to_string();
        *i += 1;
        return Some(if head == "feature" {
            Expr::F(v)
        } else {
            Expr::B(host(&head, Some(&v)))
        });
    }
    Some(Expr::B(host(&head, None)))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn cfg_predicates() {
        let e = parse_cfg(r#"not(any(feature = "std", feature = "alloc"))"#).unwrap();
        assert_eq!(e.show(), "!(std | alloc)");
        let e =
            parse_cfg(r#"all(feature = "ffi", not(all(feature = "client", feature = "http1")))"#)
                .unwrap();
        assert_eq!(e.show(), "ffi & !(client & http1)");
        // a custom --cfg flag is unset on a normal build
        assert_eq!(
            parse_cfg(r#"all(feature = "tracing", not(hyper_unstable_tracing))"#)
                .unwrap()
                .show(),
            "tracing"
        );
        assert_eq!(parse_cfg("target_os = \"plan9\"").unwrap(), Expr::B(false));
        assert!(parse_cfg("all(").is_none());
    }
}
