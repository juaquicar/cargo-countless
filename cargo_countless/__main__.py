"""cargo-countless (prototype CLI)

    python -m cargo_countless count  CRATE [VERSION]
    python -m cargo_countless uvl    CRATE [VERSION]          print the feature model (UVL)
    python -m cargo_countless matrix CRATE -n 20 [--seed 1]   uniform builds as a GitHub Actions matrix
    python -m cargo_countless diff   CRATE OLD NEW
"""
import argparse
import json

from flamapy.metamodels.countless_metamodel._native import Circuit

from .diff import diff
from .model import CrateModel, index_entry


def main():
    ap = argparse.ArgumentParser(prog='cargo-countless')
    sub = ap.add_subparsers(dest='cmd', required=True)
    for c in ('count', 'uvl'):
        p = sub.add_parser(c)
        p.add_argument('crate')
        p.add_argument('version', nargs='?')
    p = sub.add_parser('matrix')
    p.add_argument('crate')
    p.add_argument('-n', type=int, default=20)
    p.add_argument('--seed', type=int, default=1)
    p.add_argument('--version')
    p = sub.add_parser('diff')
    p.add_argument('crate')
    p.add_argument('old')
    p.add_argument('new')
    a = ap.parse_args()

    if a.cmd == 'diff':
        print(json.dumps(diff(CrateModel(index_entry(a.crate, a.old)),
                              CrateModel(index_entry(a.crate, a.new))), indent=1))
        return
    m = CrateModel(index_entry(a.crate, a.version))
    if a.cmd == 'uvl':
        print(m.uvl(), end='')
        return
    c = Circuit(m.uvl())
    if a.cmd == 'count':
        n = int(c.count())
        print(f'{m.name} {m.version}: {len(m.selectable)} features, 2^{len(m.selectable)} selections, '
              f'{n:,} distinct builds')
        return
    names = list(c.features)
    include = [{'features': ','.join(f for f in m.selectable if row[names.index(f)])}
               for row in c.sample(a.n, a.seed)]
    print(json.dumps({'include': include}))


if __name__ == '__main__':
    main()
