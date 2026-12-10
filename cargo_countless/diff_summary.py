"""Summarise the diff scan: feature-space changes in semver-compatible releases."""
import json
import sys

d = json.load(open(sys.argv[1]))
errors = {c: v['error'] for c, v in d.items() if isinstance(v, dict)}
rows = [r for v in d.values() if isinstance(v, list) for r in v]
compat = [r for r in rows if not r['semver_breaking_bump']]
removed = [r for r in compat if r['features_removed']]
lost_only = [r for r in compat if r['lost'] and not r['features_removed']]
summary = {
    'crates': len(d), 'errors': errors,
    'releases_with_feature_space_change': len(rows),
    'compatible_releases_with_change': len(compat),
    'compatible_releases_removing_features': len(removed),
    'crates_removing_features_in_compatible_release': sorted({r['crate'] for r in removed}),
    'compatible_releases_losing_builds_without_removing_features': len(lost_only),
    'crates_losing_builds_without_removal': sorted({r['crate'] for r in lost_only}),
    'examples_removed': [{k: r[k] for k in ('crate', 'old', 'new', 'features_removed', 'lost', 'gained')}
                         for r in sorted(removed, key=lambda r: -r['lost'])[:25]],
    'examples_lost_only': [{k: r[k] for k in ('crate', 'old', 'new', 'lost', 'gained', 'old_builds', 'new_builds')}
                           for r in sorted(lost_only, key=lambda r: -r['lost'] / max(r['old_builds'], 1))[:25]],
}
json.dump(summary, open(sys.argv[2], 'w'), indent=1)
for k, v in summary.items():
    if not k.startswith('examples'):
        print(k, ':', v)
for r in summary['examples_removed'][:12]:
    print('  REMOVED', r['crate'], r['old'], '->', r['new'], r['features_removed'][:6])
for r in summary['examples_lost_only'][:10]:
    print('  LOST', r['crate'], r['old'], '->', r['new'], f"lost {r['lost']:,} of {r['old_builds']:,}")
