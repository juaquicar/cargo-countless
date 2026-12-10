"""Draw uniformly random builds of a crate and `cargo check` each one.

Each sampled build is compiled as a dependency of a throw-away crate with
`default-features = false, features = [...]`, which is exactly how a downstream user
gets that build. A shared target directory keeps unchanged dependencies cached."""
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from flamapy.metamodels.countless_metamodel._native import Circuit

from .model import CrateModel, index_entry

ERR = re.compile(r'error(\[E\d+\])?: (.*)$', re.M)


def save(report, path):
    """Write atomically, so a crash or a second writer never leaves half a file."""
    tmp = f'{path}.tmp{os.getpid()}'
    with open(tmp, 'w') as fh:
        json.dump(report, fh, indent=1)
    os.replace(tmp, path)


def check(name, version, features, target_dir, timeout=600):
    with tempfile.TemporaryDirectory() as d:
        Path(d, 'src').mkdir()
        Path(d, 'src', 'lib.rs').write_text('')
        feats = ', '.join(json.dumps(f) for f in features)
        Path(d, 'Cargo.toml').write_text(
            f'[package]\nname = "probe"\nversion = "0.0.0"\nedition = "2021"\n\n'
            f'[dependencies]\n{json.dumps(name)} = {{ version = "={version}", '
            f'default-features = false, features = [{feats}] }}\n')
        t = time.perf_counter()
        try:
            p = subprocess.run(['cargo', 'check', '--quiet', '--message-format=short'], cwd=d,
                               capture_output=True, text=True, timeout=timeout,
                               env={**os.environ, 'CARGO_TARGET_DIR': target_dir})
            ok, out = p.returncode == 0, p.stderr
        except subprocess.TimeoutExpired:
            ok, out = None, 'timeout'
        errors = [m.group(2) for m in ERR.finditer(out)][:5]
        return {'ok': ok, 's': time.perf_counter() - t, 'errors': errors,
                'tail': out[-1500:] if ok is False else ''}


def run(name, k, seed, out_path, target_dir):
    m = CrateModel(index_entry(name))
    c = Circuit(m.uvl())
    total = int(c.count())
    names = list(c.features)
    rows = c.sample(k, seed)
    report = json.load(open(out_path)) if Path(out_path).exists() else {}
    rec = report.setdefault(name, {'version': m.version, 'selectable': len(m.selectable),
                                   'valid_builds': str(total), 'samples': []})
    for i, row in enumerate(rows):
        if i < len(rec['samples']):
            continue
        on = {names[j] for j, b in enumerate(row) if b}
        feats = sorted(f for f in m.selectable if f in on)
        r = check(name, m.version, feats, target_dir)
        r['features'] = feats
        rec['samples'].append(r)
        save(report, out_path)
        status = {True: 'ok', False: 'FAIL', None: 'timeout'}[r['ok']]
        print(f'{name} {i + 1}/{k} {status} {r["s"]:.0f}s {len(feats)} features '
              f'{r["errors"][:1]}', flush=True)


if __name__ == '__main__':
    k, out, target = int(sys.argv[1]), sys.argv[2], sys.argv[3]
    for crate in sys.argv[4:]:
        run(crate, k, 1, out, target)
