"""Turn a crate's Cargo features (from the crates.io sparse index) into a feature model.

Semantics (Cargo reference, "Features"):
- a feature lists what it enables: other features `f`, optional dependencies `dep:d`,
  dependency features `d/f` (which also enables `d` when `d` is optional) and weak
  dependency features `d?/f` (which enable nothing on their own);
- an optional dependency `d` gets an implicit feature `d` unless some feature mentions
  `dep:d`; then `d` can only be switched on through the features that name it.

A valid configuration is a set of features (and optional dependencies) closed under
"enables". The CNF is a set of implications plus, for each hidden optional dependency,
"d => one of the features that enable it". Every such closed set is one model of the CNF,
so counting CNF models counts the distinct builds of the crate.
"""
import json
import urllib.request

UA = {'User-Agent': 'cargo-countless research prototype'}


def index_entry(name, version=None):
    n = name.lower()
    path = {1: f'1/{n}', 2: f'2/{n}', 3: f'3/{n[0]}/{n}'}.get(len(n), f'{n[:2]}/{n[2:4]}/{n}')
    req = urllib.request.Request(f'https://index.crates.io/{path}', headers=UA)
    rows = [json.loads(l) for l in urllib.request.urlopen(req, timeout=30).read().decode().splitlines()]
    rows = [r for r in rows if not r.get('yanked') and (version is None or r['vers'] == version)]
    stable = [r for r in rows if '-' not in r['vers']] or rows
    return stable[-1]


class CrateModel:
    def __init__(self, entry):
        self.name, self.version = entry['name'], entry['vers']
        feats = dict(entry.get('features', {}))
        feats.update(entry.get('features2') or {})
        optional = sorted({d.get('package') and d['name'] or d['name'] for d in entry['deps']
                           if d.get('optional') and d.get('kind', 'normal') != 'dev'})
        hidden = {v[4:] for vals in feats.values() for v in vals if v.startswith('dep:')}
        self.features = sorted(feats)
        self.implicit = [d for d in optional if d not in hidden and d not in feats]
        self.hidden = sorted(d for d in optional if d in hidden)
        self.selectable = self.features + self.implicit      # what a user can name in --features
        self.vars = self.selectable + [f'dep:{d}' for d in self.hidden]
        self.enables = {f: [] for f in self.vars}
        for f, vals in feats.items():
            for v in vals:
                if v.startswith('dep:'):
                    self.enables[f].append(v)
                elif '?/' in v:
                    continue
                elif '/' in v:
                    d = v.split('/')[0]
                    if d in self.hidden:
                        self.enables[f].append(f'dep:{d}')
                    elif d in self.implicit:
                        self.enables[f].append(d)
                elif v in self.enables:
                    self.enables[f].append(v)
        self.enabled_by = {}
        for f, vals in self.enables.items():
            for v in vals:
                self.enabled_by.setdefault(v, []).append(f)

    def uvl(self, extra_constraints=()):
        q = lambda s: '"' + s.replace('"', '') + '"'
        lines = ['features', f'    {q(self.name)} {{abstract}}', '        optional']
        lines += [f'            {q(v)}' for v in self.vars]
        cons = [f'    {q(f)} => {q(v)}' for f, vals in self.enables.items() for v in sorted(set(vals)) if v != f]
        for d in self.hidden:
            src = self.enabled_by.get(f'dep:{d}', [])
            cons.append(f'    {q("dep:" + d)} => ' + (' | '.join(q(s) for s in src) if src else 'false'))
        cons += [f'    {c}' for c in extra_constraints]
        if cons:
            lines += ['', 'constraints'] + cons
        return '\n'.join(lines) + '\n'
