# cargo-countless (prototype)

Cargo features are a feature model. This prototype translates a crate's `[features]`
(from the crates.io index, with Cargo's exact semantics: `dep:`, `dep/feat`, `dep?/feat`,
implicit optional-dependency features) into UVL, then uses
[countless](https://github.com/juaquicar/countless) (`pip install flamapy-countless`) to:

- **count** the distinct builds of a crate exactly (tokio: 935,488; bevy: 3.4·10^43);
- **sample** builds uniformly at random, e.g. as a GitHub Actions matrix;
- **check** them with `cargo check` and estimate, without bias, how much of the declared
  space does not compile;
- **mine** the constraints the crate hides in its source (`compile_error!` behind `cfg`,
  nightly-only features via `cfg_attr(..., feature(...))`), also in its dependencies, and
  **repair** the model;
- **diff** two versions semantically: builds lost and gained, counted exactly.

**Dossier (Spanish): https://juaquicar.github.io/cargo-countless/dossier/dossier.html** — sources in `dossier/` (`DOSSIER_final.md`,
`dossier.html`).

```sh
uv venv -p 3.12 .venv && uv pip install -p .venv/bin/python flamapy-countless markdown
.venv/bin/python -m cargo_countless count tokio
.venv/bin/python -m cargo_countless uvl serde_json
.venv/bin/python -m cargo_countless matrix tokio -n 20
.venv/bin/python -m cargo_countless diff tokio 1.18.2 1.18.3
# experiments
.venv/bin/python -m cargo_countless.check 15 results/uniform_checks.json /tmp/target serde_json hyper ...
.venv/bin/python -m cargo_countless.repair 15 results/repaired_checks.json /tmp/target serde_json hyper ...
.venv/bin/python -m cargo_countless.scan results/diff_top100.json $(cat results/top100.txt)
.venv/bin/python -m cargo_countless.diff_summary results/diff_top100.json results/diff_top100_summary.json
.venv/bin/python -m cargo_countless.report && .venv/bin/python dossier/build_html.py
```

| Result file | What |
|---|---|
| `results/counts.json` | Feature count and exact number of distinct builds of 15 crates. |
| `results/uniform_checks.json` | 15 uniform builds per crate from the declared model, `cargo check` outcome and errors. |
| `results/repaired_checks.json` | Mined rules, declared vs repaired counts, 15 uniform builds from the repaired model. |
| `results/diff_top100*.json` | Semantic diff of every release of the 100 most downloaded crates. |
