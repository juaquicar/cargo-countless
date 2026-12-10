"""Semantic diff of the feature space of two versions of a crate, by exact counting.

Both versions are put over the union of their variables (a variable a version does not
have is forced off). With A and B the two CNFs:
    lost   = #(A and not B)   builds the old version allowed and the new one does not
    gained = #(B and not A)
    shared = #(A and B)
`not B` is encoded with one fresh variable per clause, each defined by a full equivalence,
so it adds no models and the counts stay exact. Classification after Thüm, Batory and
Kästner (ICSE 2009): refactoring (same set), specialization (only lost), generalization
(only gained), arbitrary edit (both)."""
import json
import sys
import urllib.request

from flamapy.metamodels.countless_metamodel._native import Circuit

from .model import UA, CrateModel


def clauses(m, var):
    cs = []
    for f, vals in m.enables.items():
        for v in set(vals):
            if v != f:
                cs.append([-var[f], var[v]])
    for d in m.hidden:
        cs.append([-var['dep:' + d]] + [var[s] for s in m.enabled_by.get('dep:' + d, [])])
    return cs


def count(cnf, n):
    # countless 0.1.0 panics on an empty clause or on a formula without variables
    if any(len(c) == 0 for c in cnf):
        return 0
    if n == 0:
        return 1
    text = f'p cnf {n} {len(cnf)}\n' + ''.join(' '.join(map(str, c)) + ' 0\n' for c in cnf)
    return int(Circuit(text).count())


def diff(a, b):
    names = sorted(set(a.vars) | set(b.vars))
    var = {v: i + 1 for i, v in enumerate(names)}
    n = len(names)
    off = lambda m: [[-var[v]] for v in names if v not in m.vars]
    A, B = clauses(a, var) + off(a), clauses(b, var) + off(b)

    def a_and_not(X, Y):
        nonlocal n
        cnf, ts, k = list(X), [], n
        for c in Y:
            k += 1
            t = k
            ts.append(t)
            # t <-> clause c is false  (t <-> AND of negated literals)
            for l in c:
                cnf.append([-t, -l])
            cnf.append([t] + list(c))
        cnf.append(ts)
        return cnf, k

    lost = count(*a_and_not(A, B))
    gained = count(*a_and_not(B, A))
    shared = count(A + B, n)
    kind = ('refactoring' if not lost and not gained else 'specialization' if not gained
            else 'generalization' if not lost else 'arbitrary edit')
    return {'old_builds': lost + shared, 'new_builds': gained + shared, 'lost': lost,
            'gained': gained, 'shared': shared, 'kind': kind,
            'features_removed': sorted(set(a.selectable) - set(b.selectable)),
            'features_added': sorted(set(b.selectable) - set(a.selectable))}


def versions(name):
    n = name.lower()
    path = {1: f'1/{n}', 2: f'2/{n}', 3: f'3/{n[0]}/{n}'}.get(len(n), f'{n[:2]}/{n[2:4]}/{n}')
    req = urllib.request.Request(f'https://index.crates.io/{path}', headers=UA)
    rows = [json.loads(l) for l in urllib.request.urlopen(req, timeout=30).read().decode().splitlines()]
    rows = [r for r in rows if not r.get('yanked') and '-' not in r['vers']]
    key = lambda r: tuple(int(x) for x in r['vers'].split('+')[0].split('.'))
    return sorted(rows, key=key)  # publish order interleaves backports; compare in semver order


def breaking(old, new):
    o, n = [int(x) for x in old.split('.')[:3]], [int(x) for x in new.split('.')[:3]]
    if o[0] != n[0]:
        return True
    return o[0] == 0 and o[1] != n[1]


def history(name, last=10_000):
    rows = versions(name)[-last:]
    out = []
    for prev, cur in zip(rows, rows[1:]):
        d = diff(CrateModel(prev), CrateModel(cur))
        if d['kind'] != 'refactoring':
            d.update(crate=name, old=prev['vers'], new=cur['vers'],
                     semver_breaking_bump=breaking(prev['vers'], cur['vers']))
            out.append(d)
    return out


if __name__ == '__main__':
    report = {}
    for crate in sys.argv[2:]:
        report[crate] = history(crate)
        for d in report[crate]:
            flag = '' if d['semver_breaking_bump'] or not d['lost'] else '  <-- builds lost in a compatible release'
            print(f"{crate} {d['old']} -> {d['new']}: {d['kind']}, lost {d['lost']:,}, gained {d['gained']:,}, "
                  f"removed {d['features_removed']} added {d['features_added']}{flag}", flush=True)
    json.dump(report, open(sys.argv[1], 'w'), indent=1)
