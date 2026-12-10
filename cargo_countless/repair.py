"""Close the loop: declared model -> + constraints mined from compile_error! -> count both ->
draw uniform builds from the repaired model -> cargo check them."""
import glob
import json
import os
import sys
from pathlib import Path

from flamapy.metamodels.countless_metamodel._native import Circuit

from .check import check
from .crossmine import cross_rules
from .mine import mine
from .model import CrateModel, index_entry


def save(report, path):
    """Write atomically, so a crash or a second writer never leaves half a file."""
    tmp = f'{path}.tmp{os.getpid()}'
    with open(tmp, 'w') as fh:
        json.dump(report, fh, indent=1)
    os.replace(tmp, path)


def main(k, out_path, target, crates):
    report = json.load(open(out_path)) if Path(out_path).exists() else {}
    for name in crates:
        entry = index_entry(name)
        m = CrateModel(entry)
        src = glob.glob(f'{Path.home()}/.cargo/registry/src/*/{name}-{m.version}')
        if not src:
            print(name, 'no source in the cargo cache; run the uniform checks first')
            continue
        candidates = mine(src[0], set(m.selectable)) + cross_rules(entry, m)
        rules = []
        for r in candidates:
            # confirm: a build that violates the rule (and no other candidate) must fail
            violate = r['constraint'][1:]          # '!(X)' -> '(X)'
            cv = Circuit(m.uvl([violate]))
            if int(cv.count()) == 0:
                continue
            nm = list(cv.features)
            row = cv.sample(1, 3)[0]
            feats = sorted(f for f in m.selectable if row[nm.index(f)])
            res = check(name, m.version, feats, target)
            r['confirmed_by'] = {'features': feats, 'ok': res['ok'], 'errors': res['errors'][:2]}
            print(f"{name}: rule {r['constraint'][:80]} -> violating build "
                  f"{'compiles: REJECTED' if res['ok'] else 'fails: kept'}", flush=True)
            if res['ok'] is False:
                rules.append(r)
        declared = int(Circuit(m.uvl()).count())
        c = Circuit(m.uvl([r['constraint'] for r in rules]))
        repaired = int(c.count())
        report[name] = rec = report.get(name) if report.get(name, {}).get('final') else {'final': True, 'version': m.version, 'declared': str(declared),
                                       'repaired': str(repaired), 'rules': rules, 'samples': []}
        names = list(c.features)
        for i, row in enumerate(c.sample(k, 2)):
            if i < len(rec['samples']):
                continue
            feats = sorted(f for f in m.selectable if row[names.index(f)])
            r = check(name, m.version, feats, target)
            r['features'] = feats
            rec['samples'].append(r)
            save(report, out_path)
            print(f"{name} {i + 1}/{k} {'ok' if r['ok'] else 'FAIL' if r['ok'] is False else 'timeout'} "
                  f"{r['errors'][:1]}", flush=True)
        print(f'{name}: {len(rules)} mined rules, declared {declared:,} builds, repaired {repaired:,} '
              f'({100 * repaired / declared:.1f} %)', flush=True)


if __name__ == '__main__':
    main(int(sys.argv[1]), sys.argv[2], sys.argv[3], sys.argv[4:])
