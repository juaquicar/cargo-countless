"""Hidden constraints of DEPENDENCIES, translated to the parent crate's features.

A dependency `d` enforces rules over its own features (mined as in mine.py). From the
parent's side, d's feature `x` is on when the dependency declaration asks for it, when it
comes with d's defaults, or when some parent feature lists `d/x` (or `d?/x`). Substituting
that expression for `"x"` in d's rules gives rules over the parent's features (other crates
in the graph could switch more of d's features on; we ignore them, so the rules are the
ones a crate imposes on its own direct users)."""
import glob
import re
from pathlib import Path

from .mine import mine
from .model import CrateModel, index_entry


def _closure(m, start):
    seen, todo = set(), list(start)
    while todo:
        f = todo.pop()
        if f in seen or f not in m.enables:
            continue
        seen.add(f)
        todo.extend(m.enables[f])
    return seen


def cross_rules(parent_entry, parent_model):
    feats = dict(parent_entry.get('features', {}))
    feats.update(parent_entry.get('features2') or {})
    out = []
    for dep in parent_entry['deps']:
        if dep.get('kind', 'normal') == 'dev':
            continue
        dname = dep.get('package') or dep['name']
        alias = dep['name']
        users = {}
        for f, vals in feats.items():
            for v in vals:
                m = re.match(re.escape(alias) + r'\??/(.+)$', v)
                if m:
                    users.setdefault(m.group(1), []).append(f)
        dirs = sorted(glob.glob(f'{Path.home()}/.cargo/registry/src/*/{dname}-[0-9]*'))
        if not dirs or not users and not dep.get('features'):
            continue
        version = dirs[-1].rsplit(f'{dname}-', 1)[1]
        try:
            dm = CrateModel(index_entry(dname, version))
        except Exception:
            continue
        base = set(dep.get('features') or [])
        if dep.get('default_features', True):
            base |= {'default'}
        always = _closure(dm, base)
        for rule in mine(dirs[-1], set(dm.selectable)):
            expr = rule['constraint']

            def sub(mt):
                x = mt.group(1)
                if x in always:
                    return 'true'
                src = users.get(x, [])
                if not src:
                    return 'false'
                return '(' + ' | '.join(f'"{s}"' for s in src) + ')'

            translated = re.sub(r'"([^"]+)"', sub, expr)
            if '"' not in translated:
                continue  # does not depend on the parent's choices
            if dep.get('optional'):
                # the rule only bites when the optional dependency is actually built
                on = f'"dep:{alias}"' if f'dep:{alias}' in parent_model.vars else f'"{alias}"'
                assert translated.startswith('!(') and translated.endswith(')')
                translated = f'!({on} & {translated[1:]})'
            out.append({'constraint': translated, 'file': f'{dname}-{version}/{rule["file"]}',
                        'message': rule['message'], 'via': dname,
                        'optional_dep': dep.get('optional', False), 'dep_alias': alias})
    return out
