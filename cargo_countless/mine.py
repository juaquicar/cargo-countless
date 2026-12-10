"""Mine the constraints a crate enforces in its source but does not declare in Cargo.toml.

Pattern: `#[cfg(<predicate>)] compile_error!(...)` means "<predicate> must be false".
Feature predicates (`feature = "x"`) become model variables; every other predicate
(target_os, custom --cfg flags, ...) is evaluated for the default host build, where custom
cfg flags are unset. The result is a list of UVL constraints over feature names."""
import re
from pathlib import Path

HOST = {'unix': True, 'windows': False, 'target_os': 'linux', 'target_family': 'unix',
        'target_arch': 'x86_64', 'target_pointer_width': '64', 'target_endian': 'little',
        'debug_assertions': True, 'panic': 'unwind', 'target_env': 'gnu'}
TOK = re.compile(r'\s*(all|any|not|\(|\)|,|"(?:[^"\\]|\\.)*"|=|[A-Za-z_][A-Za-z0-9_]*)')


def _parse(tokens):
    t = tokens.pop(0)
    if t in ('all', 'any', 'not'):
        assert tokens.pop(0) == '('
        args = []
        while tokens[0] != ')':
            args.append(_parse(tokens))
            if tokens[0] == ',':
                tokens.pop(0)
        tokens.pop(0)
        return (t, args)
    if tokens and tokens[0] == '=':
        tokens.pop(0)
        return ('kv', t, tokens.pop(0).strip('"'))
    return ('flag', t)


def _fold(e):
    """-> True, False, or a UVL boolean expression string over features."""
    kind = e[0]
    if kind == 'kv':
        if e[1] == 'feature':
            return '"' + e[2] + '"'
        return HOST.get(e[1]) == e[2]
    if kind == 'flag':
        return bool(HOST.get(e[1], False))
    vals = [_fold(a) for a in e[1]]
    if kind == 'not':
        v = vals[0]
        return (not v) if isinstance(v, bool) else f'!({v})'
    if kind == 'all':
        if any(v is False for v in vals):
            return False
        vals = [v for v in vals if v is not True]
        return True if not vals else vals[0] if len(vals) == 1 else '(' + ' & '.join(vals) + ')'
    if any(v is True for v in vals):
        return True
    vals = [v for v in vals if v is not False]
    return False if not vals else vals[0] if len(vals) == 1 else '(' + ' | '.join(vals) + ')'


def cfg_to_uvl(pred):
    toks = TOK.findall(pred)
    return _fold(_parse(toks))


def _cfg_block(text, start):
    i, depth = start, 1
    while depth and i < len(text):
        depth += {'(': 1, ')': -1}.get(text[i], 0)
        i += 1
    return text[start:i - 1], i


def module_gate(src_dir, f):
    """Conjunction of the #[cfg(...)] attributes on the `mod` items that lead to file f
    (one per path level), e.g. src/ffi/client.rs is only built under `mod ffi`'s cfg."""
    rel = Path(f).relative_to(Path(src_dir) / 'src') if (Path(src_dir) / 'src') in Path(f).parents else None
    if rel is None:
        return True
    parts = list(rel.with_suffix('').parts)
    if parts[-1] == 'mod':
        parts = parts[:-1]
    gate, parent = [], Path(src_dir) / 'src'
    for name in parts:
        cands = [parent / 'lib.rs', parent / 'mod.rs', parent.with_suffix('.rs')] if parent != Path(src_dir) / 'src' \
            else [parent / 'lib.rs', parent / 'main.rs']
        for c in cands:
            if not c.exists():
                continue
            t = c.read_text(errors='ignore')
            for m in re.finditer(r'#\[cfg\(', t):
                pred, j = _cfg_block(t, m.end())
                if re.match(r'\]\s*(#\[[^\]]*\]\s*)*(pub(\([^)]*\))?\s+)?mod\s+' + re.escape(name) + r'\s*;', t[j:j + 200]):
                    gate.append(pred)
            break
        parent = parent / name
    return gate


def mine(src_dir, features):
    rules = []
    for f in Path(src_dir).rglob('*.rs'):
        if {'tests', 'benches', 'examples', 'fuzz'} & set(f.relative_to(src_dir).parts[:-1]):
            continue  # only code that is built when the crate is used as a dependency
        text = f.read_text(errors='ignore')
        for m in re.finditer(r'#\[cfg\(', text):
            i, depth = m.end(), 1
            while depth and i < len(text):
                depth += {'(': 1, ')': -1}.get(text[i], 0)
                i += 1
            pred = text[m.end():i - 1]
            rest = text[i:i + 300]
            if not re.match(r'\]\s*(//[^\n]*\n\s*)*((::)?(core|std)::)?compile_error!', rest):
                continue
            gate = module_gate(src_dir, f)
            if gate is not True and gate:
                pred = 'all(' + ', '.join(gate + [pred]) + ')'
            try:
                v = cfg_to_uvl(pred)
            except Exception:
                continue
            if v is True:          # fires on every host build: not a feature rule
                continue
            if v is False:
                continue
            if any(n.strip('"') not in features for n in re.findall(r'"[^"]+"', v)):
                continue           # mentions a feature that does not exist
            msg = re.search(r'compile_error!\s*[\(\{\[]\s*(?:concat!\s*\()?\s*"((?:[^"\\]|\\.)*)"', rest)
            rules.append({'constraint': f'!({v})', 'file': str(f.relative_to(src_dir)),
                          'message': msg.group(1) if msg else ''})
        # `#![cfg_attr(<pred>, feature(...))]` turns on an unstable language feature:
        # on a stable toolchain <pred> must be false.
        for m in re.finditer(r'#!\[cfg_attr\(', text):
            body, _ = _cfg_block(text, m.end())
            depth, cut = 0, None
            for j, ch in enumerate(body):
                depth += {'(': 1, ')': -1}.get(ch, 0)
                if ch == ',' and depth == 0:
                    cut = j
                    break
            if cut is None or not re.match(r'\s*feature\s*\(', body[cut + 1:]):
                continue
            try:
                v = cfg_to_uvl(body[:cut])
            except Exception:
                continue
            if isinstance(v, bool) or any(n.strip('"') not in features for n in re.findall(r'"[^"]+"', v)):
                continue
            rules.append({'constraint': f'!({v})', 'file': str(f.relative_to(src_dir)),
                          'message': 'needs a nightly toolchain: ' + body[cut + 1:].strip()[:80]})
    seen, out = set(), []
    for r in rules:
        if r['constraint'] not in seen:
            seen.add(r['constraint'])
            out.append(r)
    return out
