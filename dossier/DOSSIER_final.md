# El modelo de features de Cargo está incompleto

**Conteo exacto, muestreo uniforme y restricciones ocultas en crates.io: una línea nueva para el ecosistema UVL/flamapy**

*10 de diciembre de 2026. Prototipo `cargo-countless`, construido sobre [countless](https://github.com/juaquicar/countless).*

**Vídeo (2:40, en español):** [https://youtu.be/9jlzzMxwwbA](https://youtu.be/9jlzzMxwwbA) · **English:** [https://youtu.be/9xVf_RCORZo](https://youtu.be/9xVf_RCORZo)

![cargo-countless: 1 de cada 3 combinaciones de features que Cargo acepta no compila](../media/es/01-title.png)

## 1. Resumen

1. **La idea.** Cada crate de Rust declara en `Cargo.toml` un modelo de variabilidad: features que activan otras features y dependencias opcionales. Ese modelo es un *feature model*, se puede escribir en UVL y countless lo cuenta y lo muestrea al instante. Nadie lo hace hoy:
   - Las herramientas de Cargo (cargo-hack, cargo-all-features, cargo-feature-combinations) prueban el *powerset* recortado a mano.
   - Ninguna cuenta configuraciones, razona sobre restricciones ni muestrea de forma uniforme.
2. **El hallazgo.** El modelo declarado **no es el real**. Al compilar builds elegidos de forma uniforme entre los que `Cargo.toml` declara válidos, **64 de 195 (33 %) no compilan**. Las restricciones verdaderas están escondidas en el código:
   - `compile_error!` en el propio crate o en sus dependencias;
   - features que solo funcionan en nightly;
   - features obligatorias de facto.
3. **La reparación.** `cargo-countless` extrae esas reglas automáticamente del código fuente, incluido el de las dependencias, y las traduce a UVL. Con el modelo reparado:
   - se cuenta exactamente cuántos builds respetan las restricciones reales encontradas (en hyper, solo el 25 % de los declarados);
   - los builds uniformes que no compilan bajan del **33 % al 3 %** (de 64 de 195 a 6 de 195).
   - a escala (150 crates populares con al menos 4 features, 9.000 compilaciones): **17 % de fallos con el modelo declarado y 7 % con el reparado**; 52 de los 150 crates tienen algún build declarado que no compila (sección 4.5).
4. **La historia de versiones.** Hemos comparado de forma semántica todas las versiones publicadas de los 100 crates más descargados:
   - **96 versiones compatibles según SemVer, en 39 de los 100 crates, eliminaron features que los usuarios podían usar.** La guía SemVer de Cargo lo considera un cambio incompatible.
   - Otras 128 versiones compatibles cambiaron el espacio de builds sin eliminar ninguna feature.
5. **El público.** crates.io: cargo-hack y cargo-all-features suman unas 85.000 descargas al mes. Es un público mucho mayor que el de la comunidad de líneas de producto, y les resolvemos un problema que ya sufren.

## 2. Por qué esta línea y no otra

Hemos revisado el ecosistema UVL/flamapy (lenguaje, parsers, flamapy y sus plugins, herramientas vecinas, trabajos con LLM). Ver también la comparativa de backends y las issues abiertas en flamapy esta semana. Los huecos con más recorrido son:

| Hueco | Estado | Por qué no lo elegimos como primera apuesta |
|---|---|---|
| Servidor MCP con estado (compilar una vez, consultar en ms, explicar) | flamapy-mcp 0.1.1, sin estado, parado desde 07/2025 | Bueno, pero el público son investigadores. Queda como segunda línea (D4). |
| Núcleo UVL nativo en Rust | Ningún crate de UVL en crates.io; los tres parsers oficiales divergen (12 issues el 18/11/2026) | Es infraestructura: útil pero poco visible por sí sola. Sale gratis de esta línea (D5). |
| Diff semántico de modelos UVL | Issue #70 abierta y un prototipo académico | Lo hemos hecho, aplicado a Cargo (sección 4.3). |
| Conteo con restricciones aritméticas | Solo prototipos | Es difícil; queda a largo plazo. |
| **Variabilidad de ecosistemas de paquetes (Cargo, Gentoo, Python extras)** | **Nadie cuenta ni muestrea; las restricciones reales no están modeladas** | **Elegida**: es la línea con más público, la demo es inmediata y los resultados son medibles. |

**Estado del arte específico** (investigado el 10/12/2026):

- **cargo-hack** (unas 66.700 descargas/mes): `--feature-powerset` con `--depth`, `--group-features` y `--mutually-exclusive-features`. Las exclusiones se escriben a mano; no muestrea ni cuenta.
- **cargo-all-features** (unas 19.300/mes) y **cargo-feature-combinations** (unas 1.100/mes, genera matrices para GitHub Actions con un tope de 100.000 combinaciones): el mismo enfoque, *powerset* con listas de exclusión.
- **cargo-semver-checks** detecta desde la versión 0.37 (diciembre de 2024) que se elimine una feature (`feature_missing`). No cuenta builds ni detecta cambios en lo que cada feature activa.
- **RustyEx** (arXiv 2601.16008, enero de 2026): reconstruye la variabilidad desde `cfg` y ordena configuraciones con un solver SAT. No cuenta ni muestrea de forma uniforme, y no usa UVL.
- **cargo-feature-analyzer** aparece en uvl-ecosystem.org como generador de UVL desde `Cargo.toml`, pero su repositorio da 404 y no tiene publicación. **Es el principal riesgo de novedad en la parte del modelado; en conteo, muestreo y reparación no hay nada.**
- En Cargo no se pueden declarar features mutuamente excluyentes. Se pide desde hace años (cargo#2980) y por eso las restricciones acaban en `compile_error!`.

## 3. Qué hemos construido

**CLI en Rust** (`cargo install --git https://github.com/juaquicar/cargo-countless`): subcomando `cargo countless` sobre el núcleo de countless, para el paquete local (vía `cargo metadata`) o cualquier crate de crates.io. Comandos `count`, `uvl`, `matrix` (con `--format github` para `$GITHUB_OUTPUT`), `mine` (con `--confirm`), `check` (estimación con intervalo de Wilson), `diff` e `history`; `--repair` añade las reglas extraídas del crate y de sus dependencias. Da los mismos conteos y las mismas reglas que el prototipo en los 15 crates de `results/`.

**Prototipo de investigación** (Python sobre countless), con el que se hicieron los experimentos:

| Pieza | Qué hace |
|---|---|
| `model.py` | Lee el índice de crates.io y traduce las features a UVL con la semántica exacta de Cargo: features, `dep:`, `d/f`, `d?/f`, features implícitas de dependencias opcionales y dependencias ocultas. Un build válido es un conjunto de features cerrado bajo «activa a», y cada uno es exactamente un modelo del CNF. |
| `__main__.py` | CLI: `count`, `uvl`, `matrix` (N builds uniformes como matriz JSON para GitHub Actions) y `diff`. |
| `check.py` | Muestra builds de forma uniforme y compila cada uno con `cargo check`, como dependencia con `default-features = false`, que es exactamente como lo recibe un usuario. |
| `mine.py` | Extrae las restricciones ocultas del código fuente: `#[cfg(...)] compile_error!`, teniendo en cuenta los módulos que solo se compilan con una feature, y `#![cfg_attr(feature = "x", feature(...))]` (feature que exige nightly). |
| `crossmine.py` | Extrae las reglas de las dependencias y las traduce a features del crate padre, por ejemplo de `chrono` → `rkyv`. |
| `repair.py` | **Confirma** cada regla extraída compilando un build que la viola: si compila, la regla se descarta. Así se rechazaron una regla de `tests/` en tokio y una de wasm32 en uuid. Después une el modelo declarado con las reglas confirmadas, cuenta ambos, vuelve a muestrear del modelo reparado y compila. |
| `diff.py`, `scan.py` | Diff semántico entre versiones contando `A∧¬B` y `B∧¬A`. Clasifica cada cambio como refactor, especialización, generalización o edición arbitraria (Thüm, Batory y Kästner, ICSE 2009). |

Las `[features]` de un crate, tal como se publican, y el modelo UVL que genera `cargo-countless uvl`:

![Cargo.toml de serde_json y su modelo UVL](../media/es/02-model.png)

`count` cuenta los builds distintos (salida real de la CLI):

![count de tokio y bevy](../media/es/03-count.png)

`matrix` saca N builds uniformes como `strategy.matrix` de GitHub Actions:

![matrix de tokio y un workflow de ejemplo](../media/es/04-matrix.png)

## 4. Resultados

### 4.1 ¿Cuántos builds distintos tiene un crate?

El *powerset* que recorren las herramientas actuales cuenta selecciones. Muchas selecciones dan el mismo build, porque una feature ya activa otras. countless cuenta los **builds distintos** exactos, en milisegundos, incluso cuando son 10⁴⁶.

| Crate | Versión | Features | Selecciones posibles | Builds distintos |
|---|---|---:|---:|---:|
| serde_json | 1.0.157 | 9 | 2^9 | 240 |
| rand | 0.10.5 | 11 | 2^11 | 448 |
| hyper | 1.13.1 | 11 | 2^11 | 1.088 |
| axum | 0.8.9 | 16 | 2^16 | 16.448 |
| regex | 1.13.2 | 22 | 2^22 | 301.884 |
| uuid | 1.29.3 | 24 | 2^24 | 2.322.432 |
| chrono | 0.4.45 | 25 | 2^25 | 1.542.144 |
| clap | 4.6.10 | 21 | 2^21 | 599.040 |
| tokio | 1.54.1 | 26 | 2^26 | 935.488 |
| tracing-subscriber | 0.3.23 | 27 | 2^27 | 957.432 |
| image | 0.25.10 | 23 | 2^23 | 1.310.816 |
| reqwest | 0.13.5 | 30 | 2^30 | 2,12·10^7 |
| sqlx | 0.9.1 | 52 | 2^52 | 1,45·10^12 |
| polars | 0.55.2 | 162 | 2^162 | 1,40·10^43 |
| bevy | 0.20.1 | 177 | 2^177 | 3,36·10^46 |

En tokio, 67 millones de selecciones se reducen a 935.488 builds. El *powerset* de bevy o polars no se puede recorrer, y aun así los contamos y muestreamos de forma uniforme sin problema.

### 4.2 Builds «válidos» que no compilan, y cómo se reparan

Se tomaron 15 builds uniformes por crate del modelo **declarado**, se compilaron, se extrajeron las reglas ocultas y se tomaron otros 15 del modelo **reparado**.

![Builds uniformes que fallan con el modelo declarado](../media/es/05-check.png)

| Crate | Builds declarados | Fallan (muestra uniforme) | IC 95 % | Reglas ocultas extraídas | Builds tras reparar | Fallan tras reparar |
|---|---:|---:|---:|---:|---:|---:|
| serde_json | 240 | 1/15 | 1 %–30 % | 1 | 208 (87 %) | 0/15 |
| rand | 448 | 9/15 | 36 %–80 % | 1 | 224 (50 %) | 0/15 |
| hyper | 1.088 | 11/15 | 48 %–89 % | 3 | 272 (25 %) | 0/15 |
| axum | 16.448 | 0/15 | 0 %–20 % | 0 | 16.448 (100 %) | 0/15 |
| regex | 301.884 | 10/15 | 42 %–85 % | 1 | 100.628 (33 %) | 0/15 |
| uuid | 2.322.432 | 0/15 | 0 %–20 % | 0 | 2.322.432 (100 %) | 0/15 |
| chrono | 1.542.144 | 9/15 | 36 %–80 % | 3 | 578.304 (38 %) | 1/15 |
| clap | 599.040 | 8/15 | 30 %–75 % | 1 | 304.128 (51 %) | 0/15 |
| tokio | 935.488 | 0/15 | 0 %–20 % | 0 | 935.488 (100 %) | 0/15 |
| tracing-subscriber | 957.432 | 0/15 | 0 %–20 % | 0 | 957.432 (100 %) | 0/15 |
| image | 1.310.816 | 5/15 | 15 %–58 % | 0 | 1.310.816 (100 %) | 3/15 |
| reqwest | 2,12·10^7 | 6/15 | 20 %–64 % | 1 | 1,50·10^7 (71 %) | 1/15 |
| sqlx | 1,45·10^12 | 5/15 | 15 %–58 % | 1 | 1,05·10^12 (72 %) | 1/15 |

**Total:** 64 de 195 builds uniformes no compilan (33 %).

**Con el modelo reparado los fallos pasan de 64 de 195 (33 %) a 6 de 195 (3 %).** Los 6 que quedan se revisaron a mano (10/12/2026), reproduciendo cada uno con el build mínimo:
- **1 de chrono: un bug real.** La feature pública `rkyv-validation` no compila sola: aplica `#[archive(check_bytes)]` sin activar rkyv (`rkyv-validation = ["rkyv?/validation"]`). Sigue así en la rama principal; lo hemos reportado: [chrono#1835](https://github.com/chronotope/chrono/issues/1835).
- **1 de reqwest y 1 de sqlx: features privadas.** Fallan con `__rustls` y `_sqlite`, que sus `Cargo.toml` marcan como internas («Don't rely on these whatsoever»). No son bugs: el modelo debe tratarlas como privadas. La CLI en Rust lo hace por defecto (una feature `_x` solo se activa a través de las públicas que la activan).
- **3 de image: entorno.** El *build script* de `rav1e` necesita la herramienta `nasm`, que pide la propia feature `nasm`. Es variabilidad del entorno, no de Cargo.

Restricciones ocultas encontradas y confirmadas, todas de forma automática:

| Crate | Restricción oculta | Dónde estaba |
|---|---|---|
| serde_json | `std` o `alloc` obligatorio | `compile_error!` en `lib.rs` |
| hyper | `ffi` exige `client` + `http1`, y además un flag `--cfg` inestable; `tracing` también exige un flag inestable | `compile_error!` en módulos condicionados (`ffi/mod.rs`, `trace.rs`) |
| rand | `simd_support` solo compila en nightly | `#![cfg_attr(feature = "simd_support", feature(portable_simd))]` |
| regex | `pattern` solo compila en nightly | `#![cfg_attr(feature = "pattern", feature(pattern))]` |
| chrono | `rkyv-16`, `rkyv-32`/`rkyv` y `rkyv-64` son mutuamente excluyentes | En la **dependencia** rkyv (`size_16`/`size_32`/`size_64`); traducido a features de chrono |
| clap | `std` es obligatorio aunque el `Cargo.toml` lo declara opcional | En la **dependencia** clap_builder |
| reqwest | `http3` exige un flag `--cfg` inestable | `compile_error!` en `lib.rs` |
| sqlx | `sqlite-preupdate-hook` exige `sqlite` o `sqlite-unbundled` | `compile_error!` en `lib.rs` |

![Una regla oculta de serde_json, extraída y confirmada](../media/es/06-hidden-rules.png)

![Modelo declarado frente a reparado](../media/es/07-repair.png)

Lo importante es la **estimación honesta**. Como la muestra es uniforme, la proporción de fallos es una estimación sin sesgo de la proporción del espacio declarado que no compila, con su intervalo de confianza. Ninguna herramienta actual puede dar esa cifra, porque ninguna muestrea de forma uniforme.

### 4.3 Historia semántica de los 100 crates más descargados

Comparamos todas las versiones publicadas, en orden SemVer, de los 100 crates más descargados de crates.io:

- **611 versiones** cambiaron el espacio de features; 421 de ellas eran compatibles según SemVer.
- **96 versiones compatibles eliminaron features utilizables** (sobre todo features implícitas de dependencias opcionales). Afecta a **39 crates**, entre ellos tokio, serde, hyper, regex, rand, clap y syn. Un usuario que pidiera esa feature deja de compilar con un `cargo update`.
- **128 versiones compatibles perdieron builds sin eliminar ninguna feature** (42 crates). Lo que activa cada feature cambió, por ejemplo tokio 1.18 → 1.19, donde `rt`, `process` y `signal` pasan a activar `once_cell`. No siempre es un error, pero es un cambio de semántica que nadie ve.

![Diff semántico de tokio 1.18.2 → 1.18.3 y resumen de los 100 crates](../media/es/08-diff.png)

Ejemplos: tokio 1.18.2 → 1.18.3 elimina `once_cell`; tokio 1.20.5 → 1.20.6 elimina `memchr`; rand 0.8.4 → 0.8.5 elimina `rand_hc`; rustix 0.36.1 → 0.36.2 elimina `async-std`, `mio`, `socket2` y `tokio`.

**Honestidad:**
- La eliminación de features ya la detecta cargo-semver-checks desde finales de 2024. Lo nuevo es la medida histórica a escala y el **conteo** de builds ganados y perdidos.
- El modelo es por crate. Cuando un crate delega sus features en otro (clap 4.1.14 → `clap_builder`), aparecen pérdidas que son un artefacto de no modelar el grafo completo.

### 4.4 Un bug en countless

El escaneo destapó que countless 0.1.0 **entraba en pánico** con una fórmula DIMACS sin variables (`p cnf 0 0`): no se reconocía como DIMACS y se codificaba como un modelo con una cláusula sobre la variable 1. Está arreglado en countless ([5a4d3f3](https://github.com/juaquicar/countless/commit/5a4d3f3), con test de regresión) y la CLI en Rust ya lo usa.

### 4.5 A escala: 150 crates populares

Para comprobar que el 33 % no era un efecto de haber elegido crates con muchas features, repetimos 4.2 sobre **todos los crates con al menos 4 features entre los 300 más descargados** de crates.io: 150 crates, 30 builds uniformes del modelo declarado y 30 del reparado por crate, 9.000 compilaciones (48 minutos en 4 procesos). Datos: `results/study/`.

- **Con el modelo declarado fallan 766 de 4.500 builds (17,0 %).** 52 de los 150 crates (35 %) tienen al menos un build «válido» que no compila.
- **Con el modelo reparado fallan 318 de 4.500 (7,1 %).** Se extrajeron y confirmaron 47 reglas ocultas en 34 crates.
- 3 crates (parking_lot, parking_lot_core y lock_api) fallan en todos los builds porque piden un compilador más nuevo que el usado (rustc 1.94.1); no es variabilidad de features. Sin ellos, **15,3 % → 5,2 %**.

Lo que queda con el modelo reparado, por tipo de error:

| Causa | Builds | Crates |
|---|---:|---:|
| Feature que solo compila en nightly y que la extracción no detecta (wasi, libm, redox_syscall, encoding_rs, serde, serde_core) | 80 | 6 |
| Compilador demasiado antiguo (MSRV) | 90 | 3 |
| Otros errores de compilación, por revisar | 77 | 16 |
| Features excluyentes no detectadas (chrono 0.4.46, ordered-float: las reglas de rkyv) | 35 | 2 |
| `compile_error!` no detectado (portable-atomic) | 19 | 1 |
| Fichero que falta en el crate publicado (url 2.5.9, `debug_meta`) | 17 | 1 |

La cifra es menor que el 33 % de 4.2 porque aquellos 13 crates se eligieron por tener muchas features; esta es la población de crates populares con al menos 4. Aun así, uno de cada seis builds declarados no compila y más de un tercio de los crates tiene alguno. Los huecos de la extracción (nightly y features excluyentes) están localizados y son los siguientes en mejorar. Este estudio usó el prototipo en Python, que no trata como privadas las features `_x`; solo 35 de los 766 fallos declarados las incluyen.

## 5. Puntos disruptivos, ordenados

### P1. `cargo countless`: matrices de CI uniformes y t-wise ⭐
- **Qué:** un subcomando de Cargo (en Rust, sobre el núcleo de countless) que:
  1. lee `cargo metadata`;
  2. extrae las reglas ocultas;
  3. emite N builds uniformes o un conjunto que cubra todas las parejas, como matriz de GitHub Actions;
  4. informa de la cobertura: «has probado X builds de Y, y estimamos que el Z % ± w del espacio compila».
- **Por qué es disruptivo:** pasa de «probar el *powerset* con un tope de profundidad puesto a mano» a «probar una muestra estadísticamente válida de un espacio contado exactamente». Por primera vez se puede responder a «¿qué parte de mis combinaciones compila?».
- **Público:** los usuarios de cargo-hack y cargo-all-features (unas 85.000 descargas/mes) y cualquier crate con features.
- **Esfuerzo:** bajo-medio. El prototipo ya funciona; falta portarlo a Rust y empaquetarlo.

### P2. Dataset «declarado frente a real» de crates.io (artículo)
- **Qué:** aplicar 4.2 a los 1.000 crates más usados. Para cada uno: builds declarados, builds reales (reparados), reglas ocultas por tipo y proporción de fallos con intervalo. Sería el primer estudio cuantitativo de variabilidad en Cargo; RustyEx no cuenta.
- **Dónde:** MSR o ICSE-SEIP 2027, o SPLC/VaMoS. Con DiversoLab o el grupo de Thüm.
- **Esfuerzo:** medio (horas de máquina compilando).

### P3. Diff semántico de features como lint complementario a cargo-semver-checks
- **Qué:** proponer upstream un lint que diga «esta versión patch cambia lo que activa la feature X: N builds de tus usuarios cambian». El conteo exacto distingue un cambio menor de uno que altera el 96 % de los builds.
- **Esfuerzo:** bajo-medio, más la conversación con los mantenedores.

### P4. Gentoo `REQUIRED_USE` → UVL → el árbol de portage entero
- **Qué:** sus operadores (`^^`, `||`, `??`, `flag? ( … )`) se traducen uno a uno a grupos de un feature model. Son decenas de miles de modelos reales, con restricciones explícitas, que nunca se han contado ni muestreado (solo resuelto con SMT). Daría el banco de pruebas más grande de la comunidad #SAT y de líneas de producto.
- **Esfuerzo:** bajo para el conteo, medio para el artículo.

### P5. Python: extras con `[tool.uv] conflicts`
- **Qué:** lo mismo para paquetes Python con muchos extras. El público es enorme, pero las restricciones son pobres (solo exclusiones), así que la parte de investigación es más débil.

### P6. Crate `uvl` nativo y MCP con estado (las piezas de infraestructura)
- **Qué:** el parser UVL de countless como crate independiente (no existe ninguno en crates.io) y un servidor MCP que compila una vez y responde en milisegundos. Salen gratis de P1 y dan visibilidad en la comunidad UVL (MODEVAR, UVLHub).

## 6. Riesgos y límites

- **cargo-feature-analyzer** (en uvl-ecosystem.org, repositorio caído) ya generaba UVL desde `Cargo.toml`. Antes de publicar hay que localizar a sus autores y su trabajo.
- Muestras pequeñas: 15 + 15 builds por crate. Los intervalos de confianza son anchos; para un artículo hacen falta cientos por crate.
- La extracción es heurística, basada en patrones de código. No ve las restricciones de `build.rs` ni las de dependencias de segundo nivel. La confirmación es débil: un build que viola la regla podría fallar por otro motivo.
- Las reglas se evalúan para Linux x86_64 con toolchain estable; con otro objetivo o en nightly el modelo real cambia. Eso también es variabilidad, y se puede modelar como features de plataforma.
- El modelo es por crate: no modela la unificación de features en el grafo completo de dependencias. Es el siguiente paso natural y el más novedoso.

## 7. Próximos pasos propuestos

- **Hecho (10/12/2026):** CLI en Rust (`cargo countless`), pánico de countless arreglado, revisión de los 6 fallos restantes (un bug real reportado en chrono).
- **Hecho:** 4.2 a escala intermedia (sección 4.5). Siguiente: cerrar los huecos de extracción que ha localizado (features solo de nightly y features excluyentes). La escala completa (1.000 crates, 200 muestras) son unas 200 horas de compilación a 3,6 s por build: necesita una máquina dedicada.
- **Pendiente de decidir:** publicar el crate en crates.io (exige publicar antes `countless-core`).
- **Mes 2:** escribir el artículo (MSR 2027 / VaMoS) y contactar con los autores de cargo-feature-analyzer y con los mantenedores de cargo-hack y cargo-semver-checks.

## Anexo: fuentes

- Cargo Book, «Features»: https://doc.rust-lang.org/cargo/reference/features.html · cargo#2980 (features excluyentes): https://github.com/rust-lang/cargo/issues/2980
- cargo-hack: https://github.com/taiki-e/cargo-hack · cargo-all-features: https://lib.rs/crates/cargo-all-features · cargo-feature-combinations: https://lib.rs/crates/cargo-feature-combinations
- cargo-semver-checks y las features: https://predr.ag/blog/breakage-in-the-cargo-toml-how-rust-package-features-work/
- RustyEx: https://arxiv.org/abs/2601.16008
- UVL ecosystem (cargo-feature-analyzer, CFMTools): https://uvl-ecosystem.org/
- Gentoo REQUIRED_USE: https://devmanual.gentoo.org/general-concepts/use-flags/index.html · Lazy Product Discovery: https://arxiv.org/abs/2003.07383
- Muestreo uniforme en Linux/Kconfig: Smarch https://apps.cs.utexas.edu/apps/tech-reports/171355 · BDDSampler https://www.cs.utexas.edu/ftp/predator/21Heradio.pdf
- Thüm, Batory, Kästner, «Reasoning about edits to feature models», ICSE 2009.
- Issues de uvl-parser (noviembre de 2026): https://github.com/Universal-Variability-Language/uvl-parser/issues · flamapy-mcp: https://github.com/flamapy/flamapy-mcp

Las referencias las reunieron búsquedas automáticas el 9 y 10/12/2026. Antes de citarlas en un artículo hay que comprobar cada enlace.
