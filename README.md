# cargo-countless

**English** · [Español](README.es.md)

[![cargo-countless: 1 in 3 feature combinations that Cargo accepts does not compile](media/en/01-title.png)](https://youtu.be/9xVf_RCORZo)

▶ **Video (2:30):** [English](https://youtu.be/9xVf_RCORZo) · [Español](https://youtu.be/9jlzzMxwwbA)
📄 **Dossier:** [English](https://juaquicar.github.io/cargo-countless/dossier/dossier.en.html) · [Español](https://juaquicar.github.io/cargo-countless/dossier/dossier.html)

Cargo features are a feature model. This prototype translates a crate's `[features]`
(from the crates.io index, with Cargo's exact semantics: `dep:`, `dep/feat`, `dep?/feat`,
implicit optional-dependency features) into UVL, then uses
[countless](https://github.com/juaquicar/countless) (`pip install flamapy-countless`) to:

- **count** the distinct builds of a crate exactly (tokio: 935,488; bevy: 3.4·10^46);
- **sample** builds uniformly at random, e.g. as a GitHub Actions matrix;
- **check** them with `cargo check` and estimate, without bias, how much of the declared
  space does not compile;
- **mine** the constraints the crate hides in its source (`compile_error!` behind `cfg`,
  nightly-only features via `cfg_attr(..., feature(...))`), also in its dependencies, and
  **repair** the model;
- **diff** two versions semantically: builds lost and gained, counted exactly.

## Findings

Of 195 builds drawn uniformly from the models that `Cargo.toml` declares for 13 popular
crates, **64 do not compile (33 %)**. With the mined rules, **6 of 195 (3 %)**. Across every
release of the 100 most downloaded crates, **96 semver-compatible releases removed
features**, in 39 crates.

At scale, on the 150 crates with at least 4 features among the 300 most downloaded (9,000
compilations), **17 % of declared builds fail, 7 % after repair**, and 52 of the 150 crates have
some declared build that does not compile (dossier, section 4.5).

## A tour

**Cargo features are a feature model.** `uvl` prints it, with Cargo's exact semantics:

![serde_json's Cargo.toml and its UVL model](media/en/02-model.png)

**Exact count of distinct builds.** Many selections give the same build, because a feature
already turns on others. countless counts the distinct ones, in milliseconds:

![count for tokio and bevy](media/en/03-count.png)

**Uniform builds as a CI matrix.** Because the count is exact, builds can be drawn
uniformly at random:

![matrix for tokio and an example workflow](media/en/04-matrix.png)

**Declared builds that do not compile.** 15 uniform builds per crate, each compiled with
`cargo check` as a dependency with `default-features = false`:

![uniform builds that fail, declared model](media/en/05-check.png)

**The real rules hide in the source.** They are mined automatically and each one is
confirmed by compiling a build that breaks it:

![a hidden rule in serde_json, mined and confirmed](media/en/06-hidden-rules.png)

**The repaired model.** Failures drop from 33 % to 3 %, and the real share of the
declared space is counted exactly (hyper: 25 %):

![declared vs repaired model](media/en/07-repair.png)

**Semantic diff between versions.** Builds lost and gained, counted exactly:

![semantic diff of tokio 1.18.2 → 1.18.3](media/en/08-diff.png)

## Install and use (Rust)

```sh
cargo install --git https://github.com/juaquicar/cargo-countless
```

Inside a package (or with `--manifest-path`, `-p` in a workspace), or on any crate of crates.io
(`NAME` or `NAME@VERSION`):

```sh
cargo countless count                     # exact number of distinct builds of this package
cargo countless count tokio               # ... of a published crate
cargo countless mine --confirm            # hidden constraints, each confirmed by a failing build
cargo countless count --repair            # builds that respect the mined constraints
cargo countless matrix -n 20 --repair     # uniform builds as a GitHub Actions matrix
cargo countless check -n 20               # compile uniform builds, estimate the share that fails
cargo countless diff tokio 1.18.2 1.18.3  # builds lost and gained between two versions
cargo countless history tokio             # flag semver-compatible releases that remove features
cargo countless uvl serde_json            # the feature model in UVL
```

Features named `_x` are private by convention ("don't rely on these"): by default they can only
be switched on through the public features that enable them; `--include-private` lifts this.
Rules are evaluated for the host build on a stable toolchain.

In GitHub Actions:

```yaml
jobs:
  plan:
    runs-on: ubuntu-latest
    outputs:
      matrix: ${{ steps.m.outputs.matrix }}
    steps:
      - uses: actions/checkout@v4
      - run: cargo install --git https://github.com/juaquicar/cargo-countless
      - id: m
        run: cargo countless matrix -n 20 --repair --format github >> "$GITHUB_OUTPUT"
  check:
    needs: plan
    runs-on: ubuntu-latest
    strategy:
      matrix: ${{ fromJSON(needs.plan.outputs.matrix) }}
    steps:
      - uses: actions/checkout@v4
      - run: cargo check --no-default-features --features "${{ matrix.features }}"
```

## Research prototype (Python)

The experiments of the dossier were run with the Python prototype in `cargo_countless/`, on
[flamapy-countless](https://pypi.org/project/flamapy-countless/). The Rust CLI gives the same
counts and mined rules (checked on the 15 crates of `results/`).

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

Screenshots and videos are generated from the results by `tools/media`
(`python make.py shots`, `python make.py video en|es`; needs Chrome, node, ffmpeg and piper).

## License

Licensed under either of [Apache License 2.0](LICENSE-APACHE) or [MIT](LICENSE-MIT), at your
option, like [countless](https://github.com/juaquicar/countless), which it builds on.
