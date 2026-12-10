# cargo-countless

[English](README.md) · **Español**

[![cargo-countless: 1 de cada 3 combinaciones de features que Cargo acepta no compila](media/es/01-title.png)](https://youtu.be/9jlzzMxwwbA)

▶ **Vídeo (2:40):** [Español](https://youtu.be/9jlzzMxwwbA) · [English](https://youtu.be/9xVf_RCORZo)
📄 **Dossier:** [Español](https://juaquicar.github.io/cargo-countless/dossier/dossier.html) · [English](https://juaquicar.github.io/cargo-countless/dossier/dossier.en.html)

Las features de Cargo son un modelo de características. Este prototipo traduce las
`[features]` de un crate (del índice de crates.io, con la semántica exacta de Cargo: `dep:`,
`dep/feat`, `dep?/feat` y features implícitas de dependencias opcionales) a UVL, y usa
[countless](https://github.com/juaquicar/countless) (`pip install flamapy-countless`) para:

- **contar** exactamente los builds distintos de un crate (tokio: 935.488; bevy: 3,4·10^46);
- **muestrear** builds de forma uniforme, por ejemplo como matriz de GitHub Actions;
- **compilarlos** con `cargo check` y estimar sin sesgo qué parte del espacio declarado no compila;
- **extraer** las restricciones que el crate esconde en su código (`compile_error!` detrás de
  `cfg`, features que solo compilan en nightly con `cfg_attr(..., feature(...))`), también en
  sus dependencias, y **reparar** el modelo;
- **comparar** dos versiones de forma semántica: builds perdidos y ganados, contados exactamente.

## Resultados

De 195 builds tomados de forma uniforme de los modelos que declara `Cargo.toml` en 13 crates
populares, **64 no compilan (33 %)**. Con las reglas extraídas, **6 de 195 (3 %)**. En todas
las versiones de los 100 crates más descargados, **96 versiones compatibles según SemVer
eliminaron features**, en 39 crates.

A escala, en los 150 crates con al menos 4 features entre los 300 más descargados (9.000
compilaciones), **fallan el 17 % de los builds declarados y el 7 % tras reparar**, y 52 de los 150
crates tienen algún build declarado que no compila (dossier, sección 4.5).

## Recorrido

**Las features de Cargo son un modelo de características.** `uvl` lo escribe, con la
semántica exacta de Cargo:

![Cargo.toml de serde_json y su modelo UVL](media/es/02-model.png)

**Conteo exacto de builds distintos.** Muchas selecciones dan el mismo build, porque una
feature ya activa otras. countless cuenta los distintos, en milisegundos:

![count de tokio y bevy](media/es/03-count.png)

**Builds uniformes como matriz de CI.** Como el conteo es exacto, se pueden sacar builds al
azar de forma uniforme:

![matrix de tokio y un workflow de ejemplo](media/es/04-matrix.png)

**Builds declarados que no compilan.** 15 builds uniformes por crate, cada uno compilado con
`cargo check` como dependencia con `default-features = false`:

![builds uniformes que fallan con el modelo declarado](media/es/05-check.png)

**Las reglas reales se esconden en el código.** Se extraen automáticamente y cada una se
confirma compilando un build que la incumple:

![una regla oculta de serde_json, extraída y confirmada](media/es/06-hidden-rules.png)

**El modelo reparado.** Los fallos bajan del 33 % al 3 %, y la parte real del espacio
declarado queda contada exactamente (hyper: 25 %):

![modelo declarado frente a reparado](media/es/07-repair.png)

**Diff semántico entre versiones.** Builds perdidos y ganados, contados exactamente:

![diff semántico de tokio 1.18.2 → 1.18.3](media/es/08-diff.png)

## Instalación y uso (Rust)

```sh
cargo install --git https://github.com/juaquicar/cargo-countless
```

Dentro de un paquete (o con `--manifest-path`, y `-p` en un workspace), o sobre cualquier crate de
crates.io (`NOMBRE` o `NOMBRE@VERSIÓN`):

```sh
cargo countless count                     # número exacto de builds distintos de este paquete
cargo countless count tokio               # ... de un crate publicado
cargo countless mine --confirm            # restricciones ocultas, cada una confirmada con un build que falla
cargo countless count --repair            # builds que respetan las restricciones extraídas
cargo countless matrix -n 20 --repair     # builds uniformes como matriz de GitHub Actions
cargo countless check -n 20               # compila builds uniformes y estima la parte que falla
cargo countless diff tokio 1.18.2 1.18.3  # builds perdidos y ganados entre dos versiones
cargo countless history tokio             # versiones compatibles según SemVer que eliminan features
cargo countless uvl serde_json            # el modelo de características en UVL
```

Las features que empiezan por `_` son privadas por convención («no dependáis de ellas»): por
defecto solo se activan a través de las features públicas que las activan; `--include-private`
quita esa restricción. Las reglas se evalúan para el host, con toolchain estable.

En GitHub Actions:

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

## Prototipo de investigación (Python)

Los experimentos del dossier se hicieron con el prototipo en Python de `cargo_countless/`, sobre
[flamapy-countless](https://pypi.org/project/flamapy-countless/). La CLI en Rust da los mismos
conteos y las mismas reglas (comprobado en los 15 crates de `results/`).

```sh
uv venv -p 3.12 .venv && uv pip install -p .venv/bin/python flamapy-countless markdown
.venv/bin/python -m cargo_countless count tokio
.venv/bin/python -m cargo_countless uvl serde_json
.venv/bin/python -m cargo_countless matrix tokio -n 20
.venv/bin/python -m cargo_countless diff tokio 1.18.2 1.18.3
# experimentos
.venv/bin/python -m cargo_countless.check 15 results/uniform_checks.json /tmp/target serde_json hyper ...
.venv/bin/python -m cargo_countless.repair 15 results/repaired_checks.json /tmp/target serde_json hyper ...
.venv/bin/python -m cargo_countless.scan results/diff_top100.json $(cat results/top100.txt)
.venv/bin/python -m cargo_countless.diff_summary results/diff_top100.json results/diff_top100_summary.json
.venv/bin/python -m cargo_countless.report && .venv/bin/python dossier/build_html.py
```

| Fichero de resultados | Qué contiene |
|---|---|
| `results/counts.json` | Número de features y de builds distintos exactos de 15 crates. |
| `results/uniform_checks.json` | 15 builds uniformes por crate del modelo declarado, resultado de `cargo check` y errores. |
| `results/repaired_checks.json` | Reglas extraídas, conteo declarado frente a reparado y 15 builds uniformes del modelo reparado. |
| `results/diff_top100*.json` | Diff semántico de todas las versiones de los 100 crates más descargados. |

Las capturas y los vídeos se generan a partir de los resultados con `tools/media`
(`python make.py shots`, `python make.py video en|es`; necesita Chrome, node, ffmpeg y piper).

## Licencia

A elección del usuario, [Apache License 2.0](LICENSE-APACHE) o [MIT](LICENSE-MIT), como
[countless](https://github.com/juaquicar/countless), sobre el que se construye.
