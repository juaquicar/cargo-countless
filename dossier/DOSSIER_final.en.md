# Cargo's feature model is incomplete

**Exact counting, uniform sampling and hidden constraints on crates.io: a new line of work for the UVL/flamapy ecosystem**

*10 December 2026. Prototype `cargo-countless`, built on [countless](https://github.com/juaquicar/countless).*

**Video (2:30, English):** [https://youtu.be/9xVf_RCORZo](https://youtu.be/9xVf_RCORZo) · **Spanish:** [https://youtu.be/9jlzzMxwwbA](https://youtu.be/9jlzzMxwwbA)

![cargo-countless: 1 in 3 feature combinations that Cargo accepts does not compile](../media/en/01-title.png)

## 1. Summary

1. **The idea.** Every Rust crate declares a variability model in `Cargo.toml`: features that enable other features, and optional dependencies. That model is a *feature model*; it can be written in UVL, and countless counts and samples it instantly. Nobody does this today:
   - Cargo's tools (cargo-hack, cargo-all-features, cargo-feature-combinations) test the *powerset*, pruned by hand.
   - None of them counts configurations, reasons about constraints or samples uniformly.
2. **The finding.** The declared model **is not the real one**. When we compile builds chosen uniformly from those that `Cargo.toml` declares valid, **64 of 195 (33 %) do not compile**. The true constraints are hidden in the code:
   - `compile_error!` in the crate itself or in its dependencies;
   - features that only work on nightly;
   - features that are mandatory in practice.
3. **The repair.** `cargo-countless` extracts those rules automatically from the source code, including that of the dependencies, and translates them to UVL. With the repaired model:
   - we count exactly how many builds respect the real constraints found (in hyper, only 25% of the declared ones);
   - uniform builds that do not compile drop from **33% to 3%** (from 64 of 195 to 6 of 195).
   - at scale (150 popular crates with at least 4 features, 9,000 compilations): **17% of builds fail with the declared model and 7% with the repaired one**; 52 of the 150 crates have some declared build that does not compile (section 4.5).
4. **Version history.** We semantically compared every published version of the 100 most downloaded crates:
   - **96 SemVer-compatible versions, in 39 of the 100 crates, removed features that users could use.** Cargo's SemVer guide considers this a breaking change.
   - Another 128 compatible versions changed the build space without removing any feature.
5. **The audience.** crates.io: cargo-hack and cargo-all-features together have about 85,000 downloads per month. That is a much larger audience than the product-line community, and we solve a problem they already suffer from.

## 2. Why this line and not another

We reviewed the UVL/flamapy ecosystem (language, parsers, flamapy and its plugins, neighbouring tools, LLM-based work). See also the backend comparison and the issues opened in flamapy this week. The gaps with the most potential are:

| Gap | Status | Why we did not choose it as the first bet |
|---|---|---|
| Stateful MCP server (compile once, query in ms, explain) | flamapy-mcp 0.1.1, stateless, inactive since July 2025 | Good, but the audience is researchers. It remains a second line (D4). |
| Native UVL core in Rust | No UVL crate on crates.io; the three official parsers diverge (12 issues on 18 November 2026) | It is infrastructure: useful but not very visible on its own. It comes for free with this line (D5). |
| Semantic diff of UVL models | Issue #70 open and an academic prototype | We did it, applied to Cargo (section 4.3). |
| Counting with arithmetic constraints | Prototypes only | It is hard; left for the long term. |
| **Variability of package ecosystems (Cargo, Gentoo, Python extras)** | **Nobody counts or samples; the real constraints are not modelled** | **Chosen**: it is the line with the largest audience, the demo is immediate and the results are measurable. |

**Specific state of the art** (researched on 10 December 2026):

- **cargo-hack** (about 66,700 downloads/month): `--feature-powerset` with `--depth`, `--group-features` and `--mutually-exclusive-features`. Exclusions are written by hand; it neither samples nor counts.
- **cargo-all-features** (about 19,300/month) and **cargo-feature-combinations** (about 1,100/month, generates GitHub Actions matrices with a cap of 100,000 combinations): the same approach, *powerset* with exclusion lists.
- **cargo-semver-checks** has detected the removal of a feature (`feature_missing`) since version 0.37 (December 2024). It does not count builds or detect changes in what each feature enables.
- **RustyEx** (arXiv 2601.16008, January 2026): reconstructs variability from `cfg` and ranks configurations with a SAT solver. It does not count or sample uniformly, and does not use UVL.
- **cargo-feature-analyzer** appears on uvl-ecosystem.org as a UVL generator from `Cargo.toml`, but its repository returns 404 and it has no publication. **It is the main novelty risk for the modelling part; for counting, sampling and repair there is nothing.**
- Cargo cannot declare mutually exclusive features. This has been requested for years (cargo#2980), and that is why constraints end up in `compile_error!`.

## 3. What we have built

**Rust CLI** (`cargo install --git https://github.com/juaquicar/cargo-countless`): a `cargo countless` subcommand on top of the countless core, for the local package (through `cargo metadata`) or any crate on crates.io. Commands `count`, `uvl`, `matrix` (with `--format github` for `$GITHUB_OUTPUT`), `mine` (with `--confirm`), `check` (estimate with a Wilson interval), `diff` and `history`; `--repair` adds the rules mined from the crate and its dependencies. It gives the same counts and rules as the prototype on the 15 crates of `results/`.

**Research prototype** (Python on top of countless), used for the experiments:

| Component | What it does |
|---|---|
| `model.py` | Reads the crates.io index and translates features to UVL with Cargo's exact semantics: features, `dep:`, `d/f`, `d?/f`, implicit features of optional dependencies, and hidden dependencies. A valid build is a set of features closed under "enables", and each one is exactly one model of the CNF. |
| `__main__.py` | CLI: `count`, `uvl`, `matrix` (N uniform builds as a JSON matrix for GitHub Actions) and `diff`. |
| `check.py` | Samples builds uniformly and compiles each one with `cargo check`, as a dependency with `default-features = false`, which is exactly how a user receives it. |
| `mine.py` | Extracts hidden constraints from the source code: `#[cfg(...)] compile_error!`, taking into account modules that are only compiled with a given feature, and `#![cfg_attr(feature = "x", feature(...))]` (feature that requires nightly). |
| `crossmine.py` | Extracts the rules of the dependencies and translates them to features of the parent crate, for example from `chrono` → `rkyv`. |
| `repair.py` | **Confirms** each extracted rule by compiling a build that violates it: if it compiles, the rule is discarded. This is how a `tests/` rule in tokio and a wasm32 rule in uuid were rejected. It then merges the declared model with the confirmed rules, counts both, resamples from the repaired model and compiles. |
| `diff.py`, `scan.py` | Semantic diff between versions by counting `A∧¬B` and `B∧¬A`. Classifies each change as refactoring, specialization, generalization or arbitrary edit (Thüm, Batory and Kästner, ICSE 2009). |

A crate's `[features]`, as published, and the UVL model generated by `cargo-countless uvl`:

![serde_json's Cargo.toml and its UVL model](../media/en/02-model.png)

`count` counts the distinct builds (real CLI output):

![count for tokio and bevy](../media/en/03-count.png)

`matrix` outputs N uniform builds as a GitHub Actions `strategy.matrix`:

![matrix for tokio and an example workflow](../media/en/04-matrix.png)

## 4. Results

### 4.1 How many distinct builds does a crate have?

The *powerset* that current tools walk through counts selections. Many selections yield the same build, because one feature already enables others. countless counts the exact **distinct builds**, in milliseconds, even when there are 10⁴⁶ of them.

| Crate | Version | Features | Possible selections | Distinct builds |
|---|---|---:|---:|---:|
| serde_json | 1.0.157 | 9 | 2^9 | 240 |
| rand | 0.10.5 | 11 | 2^11 | 448 |
| hyper | 1.13.1 | 11 | 2^11 | 1,088 |
| axum | 0.8.9 | 16 | 2^16 | 16,448 |
| regex | 1.13.2 | 22 | 2^22 | 301,884 |
| uuid | 1.29.3 | 24 | 2^24 | 2,322,432 |
| chrono | 0.4.45 | 25 | 2^25 | 1,542,144 |
| clap | 4.6.10 | 21 | 2^21 | 599,040 |
| tokio | 1.54.1 | 26 | 2^26 | 935,488 |
| tracing-subscriber | 0.3.23 | 27 | 2^27 | 957,432 |
| image | 0.25.10 | 23 | 2^23 | 1,310,816 |
| reqwest | 0.13.5 | 30 | 2^30 | 2.12·10^7 |
| sqlx | 0.9.1 | 52 | 2^52 | 1.45·10^12 |
| polars | 0.55.2 | 162 | 2^162 | 1.40·10^43 |
| bevy | 0.20.1 | 177 | 2^177 | 3.36·10^46 |

In tokio, 67 million selections reduce to 935,488 builds. The *powerset* of bevy or polars cannot be enumerated, and yet we count them and sample them uniformly without any problem.

### 4.2 "Valid" builds that do not compile, and how they are repaired

We took 15 uniform builds per crate from the **declared** model, compiled them, extracted the hidden rules and took another 15 from the **repaired** model.

![Uniform builds that fail with the declared model](../media/en/05-check.png)

| Crate | Declared builds | Fail (uniform sample) | 95 % CI | Hidden rules mined | Builds after repair | Fail after repair |
|---|---:|---:|---:|---:|---:|---:|
| serde_json | 240 | 1/15 | 1 %–30 % | 1 | 208 (87 %) | 0/15 |
| rand | 448 | 9/15 | 36 %–80 % | 1 | 224 (50 %) | 0/15 |
| hyper | 1,088 | 11/15 | 48 %–89 % | 3 | 272 (25 %) | 0/15 |
| axum | 16,448 | 0/15 | 0 %–20 % | 0 | 16,448 (100 %) | 0/15 |
| regex | 301,884 | 10/15 | 42 %–85 % | 1 | 100,628 (33 %) | 0/15 |
| uuid | 2,322,432 | 0/15 | 0 %–20 % | 0 | 2,322,432 (100 %) | 0/15 |
| chrono | 1,542,144 | 9/15 | 36 %–80 % | 3 | 578,304 (38 %) | 1/15 |
| clap | 599,040 | 8/15 | 30 %–75 % | 1 | 304,128 (51 %) | 0/15 |
| tokio | 935,488 | 0/15 | 0 %–20 % | 0 | 935,488 (100 %) | 0/15 |
| tracing-subscriber | 957,432 | 0/15 | 0 %–20 % | 0 | 957,432 (100 %) | 0/15 |
| image | 1,310,816 | 5/15 | 15 %–58 % | 0 | 1,310,816 (100 %) | 3/15 |
| reqwest | 2.12·10^7 | 6/15 | 20 %–64 % | 1 | 1.50·10^7 (71 %) | 1/15 |
| sqlx | 1.45·10^12 | 5/15 | 15 %–58 % | 1 | 1.05·10^12 (72 %) | 1/15 |

**Total:** 64 of 195 uniform builds do not compile (33 %).

**With the repaired model, failures go from 64 of 195 (33%) to 6 of 195 (3%).** The remaining 6 were reviewed by hand (10 December 2026), reproducing each one with the minimal build:
- **1 from chrono: a real bug.** The public feature `rkyv-validation` does not compile on its own: it applies `#[archive(check_bytes)]` without enabling rkyv (`rkyv-validation = ["rkyv?/validation"]`). It is still like this on the main branch; we reported it: [chrono#1835](https://github.com/chronotope/chrono/issues/1835).
- **1 from reqwest and 1 from sqlx: private features.** They fail with `__rustls` and `_sqlite`, which their `Cargo.toml` mark as internal ("Don't rely on these whatsoever"). These are not bugs: the model must treat them as private. The Rust CLI does so by default (a `_x` feature is only on through the public features that enable it).
- **3 from image: environment.** The *build script* of `rav1e` needs the `nasm` tool, which the `nasm` feature itself asks for. This is environment variability, not Cargo variability.

Hidden constraints found and confirmed, all automatically:

| Crate | Hidden constraint | Where it was |
|---|---|---|
| serde_json | `std` or `alloc` is mandatory | `compile_error!` in `lib.rs` |
| hyper | `ffi` requires `client` + `http1`, plus an unstable `--cfg` flag; `tracing` also requires an unstable flag | `compile_error!` in conditional modules (`ffi/mod.rs`, `trace.rs`) |
| rand | `simd_support` only compiles on nightly | `#![cfg_attr(feature = "simd_support", feature(portable_simd))]` |
| regex | `pattern` only compiles on nightly | `#![cfg_attr(feature = "pattern", feature(pattern))]` |
| chrono | `rkyv-16`, `rkyv-32`/`rkyv` and `rkyv-64` are mutually exclusive | In the **dependency** rkyv (`size_16`/`size_32`/`size_64`); translated to chrono features |
| clap | `std` is mandatory even though `Cargo.toml` declares it optional | In the **dependency** clap_builder |
| reqwest | `http3` requires an unstable `--cfg` flag | `compile_error!` in `lib.rs` |
| sqlx | `sqlite-preupdate-hook` requires `sqlite` or `sqlite-unbundled` | `compile_error!` in `lib.rs` |

![A hidden rule in serde_json, extracted and confirmed](../media/en/06-hidden-rules.png)

![Declared versus repaired model](../media/en/07-repair.png)

What matters is the **honest estimate**. Because the sample is uniform, the failure rate is an unbiased estimate of the fraction of the declared space that does not compile, with its confidence interval. No current tool can provide that figure, because none of them samples uniformly.

### 4.3 Semantic history of the 100 most downloaded crates

We compared every published version, in SemVer order, of the 100 most downloaded crates on crates.io:

- **611 versions** changed the feature space; 421 of them were SemVer-compatible.
- **96 compatible versions removed usable features** (mostly implicit features of optional dependencies). This affects **39 crates**, including tokio, serde, hyper, regex, rand, clap and syn. A user who requested that feature stops compiling after a `cargo update`.
- **128 compatible versions lost builds without removing any feature** (42 crates). What each feature enables changed, for example tokio 1.18 → 1.19, where `rt`, `process` and `signal` start enabling `once_cell`. It is not always a mistake, but it is a change in semantics that nobody sees.

![Semantic diff of tokio 1.18.2 → 1.18.3 and summary of the 100 crates](../media/en/08-diff.png)

Examples: tokio 1.18.2 → 1.18.3 removes `once_cell`; tokio 1.20.5 → 1.20.6 removes `memchr`; rand 0.8.4 → 0.8.5 removes `rand_hc`; rustix 0.36.1 → 0.36.2 removes `async-std`, `mio`, `socket2` and `tokio`.

**Honesty:**
- Feature removal is already detected by cargo-semver-checks since late 2024. What is new is the historical measurement at scale and the **counting** of builds gained and lost.
- The model is per crate. When a crate delegates its features to another (clap 4.1.14 → `clap_builder`), losses appear that are an artefact of not modelling the full graph.

### 4.4 A bug in countless

The scan revealed that countless 0.1.0 **panicked** on a DIMACS formula with no variables (`p cnf 0 0`): it was not recognised as DIMACS and was encoded as a model with a clause over variable 1. It is fixed in countless ([5a4d3f3](https://github.com/juaquicar/countless/commit/5a4d3f3), with a regression test) and the Rust CLI already uses the fix.

### 4.5 At scale: 150 popular crates

To check that the 33% was not an effect of having chosen crates with many features, we repeated 4.2 on **every crate with at least 4 features among the 300 most downloaded** on crates.io: 150 crates, 30 uniform builds from the declared model and 30 from the repaired one per crate, 9,000 compilations (48 minutes on 4 processes). Data: `results/study/`.

- **With the declared model, 766 of 4,500 builds fail (17.0%).** 52 of the 150 crates (35%) have at least one "valid" build that does not compile.
- **With the repaired model, 318 of 4,500 fail (7.1%).** 47 hidden rules were mined and confirmed in 34 crates.
- 3 crates (parking_lot, parking_lot_core and lock_api) fail on every build because they require a newer compiler than the one used (rustc 1.94.1); that is not feature variability. Without them, **15.3% → 5.2%**.

What remains with the repaired model, by kind of error:

| Cause | Builds | Crates |
|---|---:|---:|
| Nightly-only feature the mining does not detect (wasi, libm, redox_syscall, encoding_rs, serde, serde_core) | 80 | 6 |
| Compiler too old (MSRV) | 90 | 3 |
| Other compile errors, to review | 77 | 16 |
| Mutually exclusive features not detected (chrono 0.4.46, ordered-float: the rkyv rules) | 35 | 2 |
| `compile_error!` not detected (portable-atomic) | 19 | 1 |
| File missing from the published crate (url 2.5.9, `debug_meta`) | 17 | 1 |

The figure is lower than the 33% of 4.2 because those 13 crates were chosen for having many features; this is the population of popular crates with at least 4. Still, one in six declared builds does not compile and more than a third of the crates have one. The gaps in the mining (nightly and mutually exclusive features) are located and are the next to improve. This study used the Python prototype, which does not treat `_x` features as private; only 35 of the 766 declared failures include one.

## 5. Disruptive points, ranked

### P1. `cargo countless`: uniform and t-wise CI matrices ⭐
- **What:** a Cargo subcommand (in Rust, on top of the countless core) that:
  1. reads `cargo metadata`;
  2. extracts the hidden rules;
  3. emits N uniform builds, or a set that covers all pairs, as a GitHub Actions matrix;
  4. reports coverage: "you have tested X builds out of Y, and we estimate that Z% ± w of the space compiles".
- **Why it is disruptive:** it moves from "test the *powerset* with a hand-set depth cap" to "test a statistically valid sample of an exactly counted space". For the first time it is possible to answer "what fraction of my combinations compiles?".
- **Audience:** users of cargo-hack and cargo-all-features (about 85,000 downloads/month) and any crate with features.
- **Effort:** low-medium. The prototype already works; it needs to be ported to Rust and packaged.

### P2. "Declared versus real" dataset of crates.io (paper)
- **What:** apply 4.2 to the 1,000 most used crates. For each one: declared builds, real (repaired) builds, hidden rules by type, and failure rate with interval. It would be the first quantitative study of variability in Cargo; RustyEx does not count.
- **Where:** MSR or ICSE-SEIP 2027, or SPLC/VaMoS. With DiversoLab or Thüm's group.
- **Effort:** medium (machine hours spent compiling).

### P3. Semantic feature diff as a lint complementary to cargo-semver-checks
- **What:** propose upstream a lint that says "this patch version changes what feature X enables: N of your users' builds change". Exact counting distinguishes a minor change from one that alters 96% of the builds.
- **Effort:** low-medium, plus the conversation with the maintainers.

### P4. Gentoo `REQUIRED_USE` → UVL → the entire portage tree
- **What:** its operators (`^^`, `||`, `??`, `flag? ( … )`) translate one-to-one to feature model groups. These are tens of thousands of real models, with explicit constraints, that have never been counted or sampled (only solved with SMT). It would provide the largest benchmark for the #SAT and product-line communities.
- **Effort:** low for counting, medium for the paper.

### P5. Python: extras with `[tool.uv] conflicts`
- **What:** the same for Python packages with many extras. The audience is huge, but the constraints are poor (exclusions only), so the research side is weaker.

### P6. Native `uvl` crate and stateful MCP (the infrastructure pieces)
- **What:** countless's UVL parser as a standalone crate (none exists on crates.io) and an MCP server that compiles once and answers in milliseconds. They come for free from P1 and give visibility in the UVL community (MODEVAR, UVLHub).

## 6. Risks and limitations

- **cargo-feature-analyzer** (on uvl-ecosystem.org, repository down) already generated UVL from `Cargo.toml`. Before publishing, its authors and their work must be located.
- Small samples: 15 + 15 builds per crate. Confidence intervals are wide; a paper needs hundreds per crate.
- Extraction is heuristic, based on code patterns. It does not see constraints in `build.rs` or in second-level dependencies. Confirmation is weak: a build that violates the rule could fail for another reason.
- Rules are evaluated for Linux x86_64 with the stable toolchain; with another target or on nightly the real model changes. That is also variability, and it can be modelled as platform features.
- The model is per crate: it does not model feature unification across the full dependency graph. This is the natural next step and the most novel one.

## 7. Proposed next steps

- **Done (10 December 2026):** Rust CLI (`cargo countless`), countless panic fixed, review of the 6 remaining failures (one real bug reported to chrono).
- **Done:** 4.2 at an intermediate scale (section 4.5). Next: close the mining gaps it located (nightly-only and mutually exclusive features). The full scale (1,000 crates, 200 samples) is about 200 hours of compilation at 3.6 s per build: it needs a dedicated machine.
- **To decide:** publishing the crate on crates.io (requires publishing `countless-core` first).
- **Month 2:** write the paper (MSR 2027 / VaMoS) and contact the authors of cargo-feature-analyzer and the maintainers of cargo-hack and cargo-semver-checks.

## Appendix: sources

- Cargo Book, "Features": https://doc.rust-lang.org/cargo/reference/features.html · cargo#2980 (mutually exclusive features): https://github.com/rust-lang/cargo/issues/2980
- cargo-hack: https://github.com/taiki-e/cargo-hack · cargo-all-features: https://lib.rs/crates/cargo-all-features · cargo-feature-combinations: https://lib.rs/crates/cargo-feature-combinations
- cargo-semver-checks and features: https://predr.ag/blog/breakage-in-the-cargo-toml-how-rust-package-features-work/
- RustyEx: https://arxiv.org/abs/2601.16008
- UVL ecosystem (cargo-feature-analyzer, CFMTools): https://uvl-ecosystem.org/
- Gentoo REQUIRED_USE: https://devmanual.gentoo.org/general-concepts/use-flags/index.html · Lazy Product Discovery: https://arxiv.org/abs/2003.07383
- Uniform sampling in Linux/Kconfig: Smarch https://apps.cs.utexas.edu/apps/tech-reports/171355 · BDDSampler https://www.cs.utexas.edu/ftp/predator/21Heradio.pdf
- Thüm, Batory, Kästner, "Reasoning about edits to feature models", ICSE 2009.
- uvl-parser issues (November 2026): https://github.com/Universal-Variability-Language/uvl-parser/issues · flamapy-mcp: https://github.com/flamapy/flamapy-mcp

The references were gathered by automated searches on 9 and 10 December 2026. Each link must be checked before citing them in a paper.
