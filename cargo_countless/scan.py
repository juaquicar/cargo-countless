"""Run the semantic diff over every release of many crates; keep going on errors."""
import json
import sys
import traceback

from .diff import history

out_path, crates = sys.argv[1], sys.argv[2:]
report = {}
for c in crates:
    try:
        report[c] = history(c)
    except BaseException as e:  # a malformed entry (or a native panic) must not stop the scan
        if isinstance(e, KeyboardInterrupt):
            raise
        report[c] = {'error': f'{type(e).__name__}: {e}'}
        traceback.print_exc()
    print(c, 'done', flush=True)
    json.dump(report, open(out_path, 'w'), indent=1)
