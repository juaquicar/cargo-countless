"""Scenes of the cargo-countless film and screenshots: text, narration and one 1920x1080 page.

Each scene has narration lines; line i of a scene shows visual step i (elements with class
sN appear from step N on). The page reads ?s=SCENE&step=N&sub=TEXT and draws that frame.
Every number on screen comes from results/ or from a real run of the CLI (see CLI below).
"""
import html
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
R = ROOT / 'results'

# Real CLI runs (10/12/2026, crates.io index of that day)
CLI = {
    'count': [
        ('python -m cargo_countless count tokio',
         'tokio 1.54.1: 26 features, 2^26 selections, 935,488 distinct builds'),
        ('python -m cargo_countless count bevy',
         'bevy 0.20.1: 177 features, 2^177 selections,\n'
         '33,550,893,646,671,637,324,090,553,295,586,743,336,629,698,560 distinct builds'),
    ],
    'matrix': ('python -m cargo_countless matrix tokio -n 5 --seed 7',
               '{"include": [\n'
               ' {"features": "default,io-uring,macros,rt,rt-multi-thread,sync,taskdump,…"},\n'
               ' {"features": "io-std,io-uring,taskdump,time,bytes,libc,mio,…"},\n'
               ' {"features": "io-std,io-util,macros,process,rt,sync,taskdump,test-util,…"},\n'
               ' {"features": "default,io-uring,io-util,macros,rt,sync,time,bytes,…"},\n'
               ' {"features": "fs,io-std,io-util,rt,rt-multi-thread,schedule-latency,…"}\n'
               ']}'),
    'diff': ('python -m cargo_countless diff tokio 1.18.2 1.18.3',
             '{\n "old_builds": 1157584,\n "new_builds": 896464,\n "lost": 896464,\n'
             ' "gained": 635344,\n "shared": 261120,\n "kind": "arbitrary edit",\n'
             ' "features_removed": ["once_cell"],\n "features_added": []\n}'),
}
CARGO_TOML = '''[features]
alloc = ["serde_core/alloc"]
arbitrary_precision = []
default = ["std"]
float_roundtrip = []
preserve_order = [
    "indexmap",
    "alloc",
    "dep:foldhash",
]
raw_value = []
std = ["memchr/std", "serde_core/std"]
unbounded_depth = []'''
UVL = '''features
    "serde_json" {abstract}
        optional
            "alloc"
            "arbitrary_precision"
            "default"
            "float_roundtrip"
            "preserve_order"
            "raw_value"
            "std"
            "unbounded_depth"
            "indexmap"
            "dep:foldhash"

constraints
    "default" => "std"
    "preserve_order" => "alloc"
    "preserve_order" => "dep:foldhash"
    "preserve_order" => "indexmap"
    "dep:foldhash" => "preserve_order"'''
SNIPPET = '''#[cfg(not(any(feature = "std", feature = "alloc")))]
compile_error! {
    "serde_json requires that either `std` (default)
     or `alloc` feature is enabled"
}'''
YAML = '''jobs:
  plan:
    runs-on: ubuntu-latest
    outputs:
      matrix: ${{ steps.m.outputs.matrix }}
    steps:
      - id: m
        run: echo "matrix=$(python -m cargo_countless
               matrix tokio -n 20)" >> "$GITHUB_OUTPUT"
  check:
    needs: plan
    strategy:
      matrix: ${{ fromJSON(needs.plan.outputs.matrix) }}
    steps:
      - run: cargo check --no-default-features
               --features "${{ matrix.features }}"'''


def data():
    u = json.loads((R / 'uniform_checks.json').read_text())
    r = json.loads((R / 'repaired_checks.json').read_text())
    rows = []
    for c in u:
        fail = lambda s: (sum(x['ok'] is False for x in s if x['ok'] is not None), sum(x['ok'] is not None for x in s))
        d, n = fail(u[c]['samples'])
        rr, rn = fail(r[c]['samples'])
        rows.append({'crate': c, 'fail': d, 'n': n, 'rfail': rr, 'rn': rn,
                     'share': int(r[c]['repaired']) / int(r[c]['declared'])})
    ds = json.loads((R / 'diff_top100_summary.json').read_text())
    return rows, ds


ROWS, DS = data()
TOT = sum(r['fail'] for r in ROWS), sum(r['n'] for r in ROWS)
RTOT = sum(r['rfail'] for r in ROWS), sum(r['rn'] for r in ROWS)
REMOVED = DS['compatible_releases_removing_features']
REMOVED_CRATES = len(DS['crates_removing_features_in_compatible_release'])
LOST = DS['compatible_releases_losing_builds_without_removing_features']
LOST_CRATES = len(DS['crates_losing_builds_without_removal'])
pct = lambda a, b: round(100 * a / b)

# (scene, title, [(subtitle, spoken or None)])
EN = [
 ('title', '', [
  ("Every Rust crate declares its features in Cargo.toml, and Cargo accepts any combination of them.",
   "Every Rust crate declares its features in Cargo dot toml, and Cargo accepts any combination of them."),
  ("We drew builds at random among the ones Cargo accepts, and compiled them. One in three does not compile.", None),
  ("This is cargo-countless.", "This is cargo countless."),
 ]),
 ('model', 'Cargo features are a feature model', [
  ("Features turn on other features and optional dependencies. That is a feature model, the kind software product-line research has studied for decades.", None),
  ("cargo-countless reads the crates.io index, applies Cargo's exact rules, and writes the model in UVL, the Universal Variability Language.",
   "cargo countless reads the crates dot io index, applies Cargo's exact rules, and writes the model in U V L, the universal variability language."),
 ]),
 ('count', 'Exact count of distinct builds', [
  ("countless, a knowledge compiler written in Rust, counts the distinct builds exactly. tokio has 26 features: 67 million selections, but only 935,488 distinct builds.",
   "countless, a knowledge compiler written in Rust, counts the distinct builds exactly. tokio has twenty-six features: sixty-seven million selections, but only nine hundred and thirty-five thousand distinct builds."),
  ("bevy has a 47-digit number of builds. Counted in milliseconds.",
   "bevy has a forty-seven digit number of builds. Counted in milliseconds."),
 ]),
 ('matrix', 'Uniform builds as a CI matrix', [
  ("Because the count is exact, builds can be drawn uniformly at random. The matrix command turns them into a GitHub Actions matrix.", None),
  ("Today's tools walk the powerset with a depth you tune by hand. A uniform sample gives an unbiased estimate of how much of the feature space really compiles.", None),
 ]),
 ('check', 'Declared builds that do not compile', [
  ("So we did exactly that: 15 uniform builds of each of 13 popular crates, each compiled with cargo check, the way a user receives the crate.",
   "So we did exactly that: fifteen uniform builds of each of thirteen popular crates, each compiled with cargo check, the way a user receives the crate."),
  (f"{TOT[0]} of {TOT[1]} failed. In hyper, regex and rand, most of them do.",
   "Sixty-four of a hundred and ninety-five failed. In hyper, regex and rand, most of them do."),
 ]),
 ('hidden', 'The real rules hide in the source', [
  ("Why? The real rules are hidden in the source: compile_error! behind a cfg, features that only build on nightly, rules buried in dependencies.",
   "Why? The real rules are hidden in the source: compile error behind a config attribute, features that only build on nightly, rules buried in dependencies."),
  ("cargo-countless mines them automatically, and confirms each one by compiling a build that breaks it.",
   "cargo countless mines them automatically, and confirms each one by compiling a build that breaks it."),
 ]),
 ('repair', 'The repaired model', [
  (f"With the repaired model, failing builds drop from {pct(*TOT)} % to {pct(*RTOT)} %.",
   "With the repaired model, failing builds drop from thirty-three percent to three percent."),
  ("And the real space is now counted exactly: in hyper, only a quarter of the declared builds respect the hidden rules.", None),
 ]),
 ('diff', 'Semantic diff between versions', [
  ("It also compares two versions by counting the builds lost and gained. tokio 1.18.3, a patch release, removed the once_cell feature, and 896,464 builds of the old version are gone.",
   "It also compares two versions by counting the builds lost and gained. tokio one point eighteen point three, a patch release, removed the once cell feature, and almost nine hundred thousand builds of the old version are gone."),
  (f"Across every release of the 100 most downloaded crates, {REMOVED} semver-compatible releases removed features, in {REMOVED_CRATES} crates.",
   "Across every release of the hundred most downloaded crates, ninety-six semver compatible releases removed features, in thirty-nine crates."),
 ]),
 ('cta', '', [
  ("cargo-countless is a prototype built on countless. The code, the data and the full report are public on GitHub.",
   "cargo countless is a prototype built on countless. The code, the data and the full report are public on GitHub."),
  ("Links in the description.", None),
 ]),
]
ES = [
 ('title', '', [
  ("Cada crate de Rust declara sus features en Cargo.toml, y Cargo acepta cualquier combinación.",
   "Cada kreit de Rast declara sus fíchers en Cargo punto toml, y Cargo acepta cualquier combinación."),
  ("Tomamos builds al azar entre los que Cargo acepta y los compilamos. Uno de cada tres no compila.",
   "Tomamos bilds al azar entre los que Cargo acepta y los compilamos. Uno de cada tres no compila."),
  ("Esto es cargo-countless.", "Esto es cargo cáuntles."),
 ]),
 ('model', 'Las features de Cargo son un modelo de características', [
  ("Las features activan otras features y dependencias opcionales. Eso es un modelo de características, lo que la investigación en líneas de producto estudia desde hace décadas.",
   "Las fíchers activan otras fíchers y dependencias opcionales. Eso es un modelo de características, lo que la investigación en líneas de producto estudia desde hace décadas."),
  ("cargo-countless lee el índice de crates.io, aplica las reglas exactas de Cargo y escribe el modelo en UVL, el lenguaje universal de variabilidad.",
   "cargo cáuntles lee el índice de kreits punto i o, aplica las reglas exactas de Cargo y escribe el modelo en u uve ele, el lenguaje universal de variabilidad."),
 ]),
 ('count', 'Conteo exacto de builds distintos', [
  ("countless, un compilador de conocimiento escrito en Rust, cuenta exactamente los builds distintos. tokio tiene 26 features: 67 millones de selecciones, pero solo 935.488 builds distintos.",
   "cáuntles, un compilador de conocimiento escrito en Rast, cuenta exactamente los bilds distintos. Tókio tiene veintiséis fíchers: sesenta y siete millones de selecciones, pero solo novecientos treinta y cinco mil bilds distintos."),
  ("bevy tiene un número de builds de 47 cifras. Contado en milisegundos.",
   "Bevi tiene un número de bilds de cuarenta y siete cifras. Contado en milisegundos."),
 ]),
 ('matrix', 'Builds uniformes como matriz de CI', [
  ("Como el conteo es exacto, se pueden sacar builds al azar de forma uniforme. El comando matrix los convierte en una matriz de GitHub Actions.",
   "Como el conteo es exacto, se pueden sacar bilds al azar de forma uniforme. El comando mátrix los convierte en una matriz de guit jab áctions."),
  ("Las herramientas actuales recorren el powerset con una profundidad ajustada a mano. Una muestra uniforme da una estimación sin sesgo de cuánto del espacio compila de verdad.",
   "Las herramientas actuales recorren el páuerset con una profundidad ajustada a mano. Una muestra uniforme da una estimación sin sesgo de cuánto del espacio compila de verdad."),
 ]),
 ('check', 'Builds declarados que no compilan', [
  ("Así que lo hicimos: 15 builds uniformes de 13 crates populares, cada uno compilado con cargo check, tal como lo recibe un usuario.",
   "Así que lo hicimos: quince bilds uniformes de trece kreits populares, cada uno compilado con cargo chek, tal como lo recibe un usuario."),
  (f"Fallaron {TOT[0]} de {TOT[1]}. En hyper, regex y rand, la mayoría.",
   "Fallaron sesenta y cuatro de ciento noventa y cinco. En jáiper, régex y rand, la mayoría."),
 ]),
 ('hidden', 'Las reglas reales se esconden en el código', [
  ("¿Por qué? Las reglas reales están escondidas en el código: compile_error! detrás de un cfg, features que solo compilan en nightly y reglas enterradas en las dependencias.",
   "¿Por qué? Las reglas reales están escondidas en el código: compáil érror detrás de un atributo de configuración, fíchers que solo compilan en náitli, y reglas enterradas en las dependencias."),
  ("cargo-countless las extrae automáticamente y confirma cada una compilando un build que la incumple.",
   "cargo cáuntles las extrae automáticamente y confirma cada una compilando un bild que la incumple."),
 ]),
 ('repair', 'El modelo reparado', [
  (f"Con el modelo reparado, los builds que fallan bajan del {pct(*TOT)} % al {pct(*RTOT)} %.",
   "Con el modelo reparado, los bilds que fallan bajan del treinta y tres por ciento al tres por ciento."),
  ("Y el espacio real queda contado exactamente: en hyper, solo una cuarta parte de los builds declarados respeta las reglas ocultas.",
   "Y el espacio real queda contado exactamente: en jáiper, solo una cuarta parte de los bilds declarados respeta las reglas ocultas."),
 ]),
 ('diff', 'Diff semántico entre versiones', [
  ("También compara dos versiones contando los builds perdidos y ganados. tokio 1.18.3, una versión de parche, eliminó la feature once_cell, y desaparecieron 896.464 builds de la versión anterior.",
   "También compara dos versiones contando los bilds perdidos y ganados. Tókio uno punto dieciocho punto tres, una versión de parche, eliminó la fícher uans sel, y desaparecieron casi novecientos mil bilds de la versión anterior."),
  (f"En todas las versiones de los 100 crates más descargados, {REMOVED} versiones compatibles según SemVer eliminaron features, en {REMOVED_CRATES} crates.",
   "En todas las versiones de los cien kreits más descargados, noventa y seis versiones compatibles según sem ver eliminaron fíchers, en treinta y nueve kreits."),
 ]),
 ('cta', '', [
  ("cargo-countless es un prototipo construido sobre countless. El código, los datos y el informe completo están publicados en GitHub.",
   "cargo cáuntles es un prototipo construido sobre cáuntles. El código, los datos y el informe completo están publicados en guit jab."),
  ("Enlaces en la descripción.", None),
 ]),
]
SCRIPT = {'en': EN, 'es': ES}

T = {
 'en': {'h1': f'1 in 3 feature combinations that Cargo accepts does not compile.',
        'lede': 'Exact counting, uniform sampling and hidden-constraint mining for Rust crates, built on countless.',
        'k_fail': f'of uniformly drawn “valid” builds fail to compile ({TOT[0]} of {TOT[1]})',
        'k_rep': f'after repairing the model with mined rules ({RTOT[0]} of {RTOT[1]})',
        'k_rm': f'semver-compatible releases of the top-100 crates removed features',
        'toml': 'serde_json · Cargo.toml (as published)', 'uvl': 'cargo-countless uvl serde_json',
        'sel': 'selections', 'builds': 'distinct builds', 'ms': 'counted in 2.4 ms',
        'yaml': '.github/workflows/features.yml (example)',
        'chart_dec': f'Uniform builds that fail · declared model (15 per crate)',
        'chart_rep': 'Uniform builds that fail · declared vs repaired model',
        'leg_dec': 'declared model', 'leg_rep': 'repaired model', 'real': 'real share of declared space',
        'src': 'serde_json · src/lib.rs', 'mined': 'Mined rule (UVL)', 'conf': 'Confirmed: this build violates it and does not compile',
        'kinds': ['<code>compile_error!</code> behind <code>#[cfg]</code>', 'nightly-only: <code>cfg_attr(feature, feature(…))</code>', 'rules inside dependencies, lifted to the parent'],
        'more': 'Other confirmed hidden rules',
        'rules': [('hyper', '<code>ffi</code> needs <code>client</code> + <code>http1</code> and an unstable <code>--cfg</code>'),
                  ('rand', '<code>simd_support</code> only builds on nightly'),
                  ('regex', '<code>pattern</code> only builds on nightly'),
                  ('chrono', '<code>rkyv-16</code>, <code>rkyv-32</code>, <code>rkyv-64</code> mutually exclusive (from rkyv)'),
                  ('clap', '<code>std</code> is mandatory (from clap_builder)'),
                  ('sqlx', '<code>sqlite-preupdate-hook</code> needs <code>sqlite</code>')],
        'k_removed': f'semver-compatible releases removed features', 'k_removed2': f'of the 100 most downloaded crates did it',
        'k_lost': f'more compatible releases lost builds without removing any feature',
        'cta1': 'Code, data and report', 'cta2': 'Built on', 'cta3': 'Dossier',
        'fail': 'fail'},
 'es': {'h1': '1 de cada 3 combinaciones de features que Cargo acepta no compila.',
        'lede': 'Conteo exacto, muestreo uniforme y extracción de restricciones ocultas para crates de Rust, sobre countless.',
        'k_fail': f'de los builds «válidos» tomados al azar no compila ({TOT[0]} de {TOT[1]})',
        'k_rep': f'tras reparar el modelo con las reglas extraídas ({RTOT[0]} de {RTOT[1]})',
        'k_rm': 'versiones compatibles de los 100 crates más descargados eliminaron features',
        'toml': 'serde_json · Cargo.toml (publicado)', 'uvl': 'cargo-countless uvl serde_json',
        'sel': 'selecciones', 'builds': 'builds distintos', 'ms': 'contado en 2,4 ms',
        'yaml': '.github/workflows/features.yml (ejemplo)',
        'chart_dec': 'Builds uniformes que fallan · modelo declarado (15 por crate)',
        'chart_rep': 'Builds uniformes que fallan · modelo declarado frente a reparado',
        'leg_dec': 'modelo declarado', 'leg_rep': 'modelo reparado', 'real': 'parte real del espacio declarado',
        'src': 'serde_json · src/lib.rs', 'mined': 'Regla extraída (UVL)', 'conf': 'Confirmada: este build la incumple y no compila',
        'kinds': ['<code>compile_error!</code> detrás de <code>#[cfg]</code>', 'solo en nightly: <code>cfg_attr(feature, feature(…))</code>', 'reglas dentro de las dependencias, llevadas al padre'],
        'more': 'Otras reglas ocultas confirmadas',
        'rules': [('hyper', '<code>ffi</code> exige <code>client</code> + <code>http1</code> y un <code>--cfg</code> inestable'),
                  ('rand', '<code>simd_support</code> solo compila en nightly'),
                  ('regex', '<code>pattern</code> solo compila en nightly'),
                  ('chrono', '<code>rkyv-16</code>, <code>rkyv-32</code> y <code>rkyv-64</code> se excluyen (vienen de rkyv)'),
                  ('clap', '<code>std</code> es obligatoria (viene de clap_builder)'),
                  ('sqlx', '<code>sqlite-preupdate-hook</code> exige <code>sqlite</code>')],
        'k_removed': 'versiones compatibles según SemVer eliminaron features', 'k_removed2': 'de los 100 crates más descargados lo hicieron',
        'k_lost': 'versiones compatibles más perdieron builds sin eliminar ninguna feature',
        'cta1': 'Código, datos e informe', 'cta2': 'Construido sobre', 'cta3': 'Dossier',
        'fail': 'fallan'},
}

esc = html.escape


def term(cmds, cls=''):
    body = ''.join(f'<div class="{c}"><span class="pr">$</span> {esc(cmd)}\n<span class="out">{esc(out)}</span></div>'
                   for (cmd, out), c in cmds)
    return f'<div class="win {cls}"><div class="bar"><i></i><i></i><i></i></div><pre>{body}</pre></div>'


def code(title, text, cls=''):
    return f'<div class="win {cls}"><div class="bar"><i></i><i></i><i></i><span>{esc(title)}</span></div><pre>{esc(text)}</pre></div>'


def fmt(n, lang):
    s = f'{n:,}'
    return s.replace(',', '.') if lang == 'es' else s


def bars(lang, repaired):
    t = T[lang]
    out = []
    for r in sorted(ROWS, key=lambda r: -r['fail'] / r['n']):
        hot = r['crate'] in ('hyper', 'regex', 'rand')
        f = r['fail'] / r['n']
        row = (f'<div class="row{" hot" if hot else ""}"><span class="lab">{r["crate"]}</span><span class="track">'
               f'<i class="dec" style="width:{100 * f:.1f}%"></i>')
        if repaired:
            row += f'<i class="rep" style="width:{100 * r["rfail"] / r["rn"]:.1f}%"></i>'
        row += f'</span><span class="num"><b class="cd">{r["fail"]}/{r["n"]}</b>'
        if repaired:
            row += f' → <b class="cr">{r["rfail"]}/{r["rn"]}</b>'
        row += '</span>'
        if repaired:
            row += f'<span class="share s1">{round(100 * r["share"])} %</span>'
        out.append(row + '</div>')
    head = ''
    if repaired:
        head = (f'<div class="row hdr"><span class="legend"><span><i class="dec"></i>{t["leg_dec"]}</span><span><i class="rep"></i>{t["leg_rep"]}</span></span>'
                f'<span class="s1 sh">{t["real"]}</span></div>')
    return f'<div class="chart{" repaired" if repaired else ""}">{head}{"".join(out)}</div>'


def scenes(lang):
    t = T[lang]
    S = {}
    S['title'] = f'''<div class="title"><h1>{t["h1"]}</h1><p class="lede">{t["lede"]}</p>
<div class="kpis s1"><div><b>{pct(*TOT)} %</b><span>{t["k_fail"]}</span></div><div><b>{pct(*RTOT)} %</b><span>{t["k_rep"]}</span></div>
<div><b>{REMOVED}</b><span>{t["k_rm"]}</span></div></div><div class="logo s2">cargo-<b>countless</b></div></div>'''
    S['model'] = f'<div class="two">{code(t["toml"], CARGO_TOML)}<div class="arrow s1">→</div>{code(t["uvl"], UVL, "s1 uvl")}</div>'
    S['count'] = f'''<div class="one">{term([(CLI["count"][0], ""), (CLI["count"][1], "s1")], "big")}
<div class="facts"><div><b>2<sup>26</sup> = {fmt(2 ** 26, lang)}</b><span>{t["sel"]} · tokio</span></div><div class="arr">→</div>
<div><b class="r">{fmt(935488, lang)}</b><span>{t["builds"]}</span></div>
<div class="s1 sep"></div><div class="s1"><b>3,36·10<sup>46</sup></b><span>bevy · {t["ms"]}</span></div></div></div>'''.replace('3,36', '3,36' if lang == 'es' else '3.36')
    S['matrix'] = f'<div class="two">{term([(CLI["matrix"], "")], "mx")}{code(t["yaml"], YAML, "s1 yaml")}</div>'
    S['check'] = f'''<div class="chartwrap"><div class="ctop"><div class="cap">{t["chart_dec"]}</div><div class="ck"><b>{TOT[0]}/{TOT[1]}</b><span>{pct(*TOT)} % {t["fail"]}</span></div></div>{bars(lang, False)}</div>'''
    kinds = ''.join(f'<li>{k}</li>' for k in t['kinds'])
    rules = ''.join(f'<div><b>{c}</b><span>{d}</span></div>' for c, d in t['rules'])
    S['hidden'] = f'''<div class="hid"><div class="left">{code(t["src"], SNIPPET)}<ul class="kinds">{kinds}</ul></div>
<div class="right s1"><div class="mined"><div class="cap">{t["mined"]}</div><pre class="rule">"std" | "alloc"</pre>
<div class="conf">✗ {t["conf"]}<br><code>--no-default-features --features arbitrary_precision,indexmap,raw_value,unbounded_depth</code></div></div>
<div class="cap">{t["more"]}</div><div class="rules">{rules}</div></div></div>'''
    S['repair'] = f'''<div class="chartwrap"><div class="ctop"><div class="cap">{t["chart_rep"]}</div><div class="ck"><b>{pct(*TOT)} % → {pct(*RTOT)} %</b><span>{TOT[0]}/{TOT[1]} → {RTOT[0]}/{RTOT[1]}</span></div></div>{bars(lang, True)}</div>'''
    S['diff'] = f'''<div class="two">{term([(CLI["diff"], "")], "mid")}<div class="kp s1"><div><b>{REMOVED}</b><span>{t["k_removed"]}</span></div>
<div><b>{REMOVED_CRATES}</b><span>{t["k_removed2"]}</span></div><div><b>{LOST}</b><span>{t["k_lost"]}</span></div></div></div>'''
    S['cta'] = f'''<div class="cta"><div class="logo">cargo-<b>countless</b></div>
<div class="links"><div><span>{t["cta1"]}</span><b>github.com/juaquicar/cargo-countless</b></div>
<div><span>{t["cta3"]}</span><b>juaquicar.github.io/cargo-countless</b></div>
<div><span>{t["cta2"]}</span><b>github.com/juaquicar/countless</b></div></div></div>'''
    return S


CSS = '''
:root{--bg:#14181b;--panel:#1d2226;--ink:#eef1f3;--mut:#9aa5ad;--red:#e8251a;--blue:#3d8fd1;--line:#343b40}
*{box-sizing:border-box}html,body{margin:0;width:1920px;height:1080px;overflow:hidden;background:var(--bg);color:var(--ink);font:28px/1.4 Inter,sans-serif}
code,pre{font-family:"JetBrains Mono",monospace}
.frame{position:absolute;inset:0;padding:70px 110px 190px;display:flex;flex-direction:column}
.head{display:flex;align-items:baseline;gap:28px;margin-bottom:38px}.head .k{font:600 24px "JetBrains Mono";color:var(--red)}
.head h2{font:700 50px/1.1 "Inter Tight";margin:0}
.stage{flex:1;display:flex;align-items:center;justify-content:center;min-height:0}
.sub{position:absolute;left:0;right:0;bottom:46px;display:flex;justify-content:center}
.sub span{max-width:1560px;text-align:center;font:500 37px/1.35 Inter;background:rgba(8,10,12,.82);padding:14px 30px;border-radius:10px}
.sub span:empty{display:none}
.win{background:#0b0d0f;border:1px solid var(--line);border-radius:14px;overflow:hidden;box-shadow:0 20px 60px rgba(0,0,0,.4)}
.win .bar{height:44px;display:flex;align-items:center;gap:10px;padding:0 18px;background:#22282c}
.win .bar i{width:14px;height:14px;border-radius:50%;background:#4a5359}.win .bar span{margin-left:14px;color:var(--mut);font:22px "JetBrains Mono"}
.win pre{margin:0;padding:26px 30px;font-size:24px;line-height:1.45;white-space:pre-wrap}
.pr{color:var(--red);font-weight:700}.out{color:#c9d1d6}
.big pre{font-size:30px}.mx pre{font-size:18.5px}.two>.win.mx{max-width:900px;flex:1}.two>.win.yaml{max-width:860px;flex:1}.mid pre{font-size:25px}
.two{display:flex;gap:40px;align-items:center;width:100%;justify-content:center}.two>.win{flex:1;max-width:820px}
.arrow{font-size:80px;color:var(--red)}.uvl pre{font-size:21px}.yaml pre{font-size:21px}
.one{display:flex;flex-direction:column;gap:46px;width:100%}
.facts{display:flex;gap:44px;align-items:center}.facts b{font:700 54px "Inter Tight";display:block}.facts b.r{color:var(--red)}.facts span{color:var(--mut);font-size:26px}.facts .arr{font-size:54px;color:var(--mut)}
.facts .sep{width:2px;height:90px;background:var(--line)}
.s1,.s2,.s3{opacity:0}.st1 .s1,.st2 .s1,.st2 .s2,.st3 .s1,.st3 .s2,.st3 .s3{opacity:1}
.title{display:flex;flex-direction:column;justify-content:center;height:100%}
.kick{font:600 30px "JetBrains Mono";color:var(--red);margin-bottom:24px}
.title h1{font:700 86px/1.06 "Inter Tight";margin:0 0 26px;max-width:1550px}.lede{font-size:34px;color:var(--mut);margin:0 0 50px;max-width:1400px}
.kpis{display:flex;gap:60px}.kpis div{border-top:3px solid var(--ink);padding-top:14px;width:430px}.kpis b{font:700 74px/1 "Inter Tight";display:block;margin-bottom:8px}.kpis div:first-child b{color:var(--red)}.kpis span{color:var(--mut);font-size:25px}
.logo{font:700 64px "JetBrains Mono";letter-spacing:-1px}.logo b{color:var(--red)}.title .logo{position:absolute;right:110px;top:80px;font-size:44px}
.chartwrap{width:100%;display:grid;grid-template-columns:1fr;gap:12px;position:relative}
.ctop{display:flex;justify-content:space-between;align-items:flex-end;margin-bottom:8px}.ck{text-align:right}.ck b{font:700 60px/1 "Inter Tight";color:var(--red);display:block}.ck span{color:var(--mut)}
.hdr .legend{grid-column:1/4}.sh{grid-column:4;text-align:right;color:var(--mut);font-size:20px;line-height:1.2}
.cap{color:var(--mut);font-size:25px;margin-bottom:6px}
.chart{display:grid;gap:9px}.row{display:grid;grid-template-columns:270px 880px 200px 190px;gap:22px;align-items:center;font-size:25px}
.chart:not(.repaired) .row{grid-template-columns:270px 1100px 200px}
.lab{font-family:"JetBrains Mono";font-size:24px}.num{font-variant-numeric:tabular-nums;white-space:nowrap}
.cd{color:var(--ink)}.cr{color:var(--ink)}
.track{position:relative;height:34px;background:var(--panel);border-radius:4px}
.track i{position:absolute;left:0;border-radius:0 4px 4px 0}.track .dec{top:0;height:34px;background:var(--red)}
.repaired .track .dec{height:15px;top:0}.repaired .track .rep{top:19px;height:15px;background:var(--blue)}
.st1 .check-hl .row:not(.hot),.st1 .chart:not(.repaired) .row:not(.hot){opacity:.38}
.share{font:700 28px "Inter Tight";text-align:right}.row.hot .share{color:var(--red)}
.legend{display:flex;gap:34px;color:var(--mut);font-size:24px}.legend i{display:inline-block;width:26px;height:14px;border-radius:3px;margin-right:10px}
.legend .dec{background:var(--red)}.legend .rep{background:var(--blue)}
.hid{display:grid;grid-template-columns:1fr 1fr;gap:56px;width:100%;align-items:start}
.hid .win pre{font-size:23px}.kinds{margin:32px 0 0;padding-left:28px;font-size:28px;line-height:1.75}
.kinds code,.rules code,.conf code{font-size:.86em;background:var(--panel);padding:1px 7px;border-radius:5px}
.mined{background:var(--panel);border-radius:14px;padding:22px 28px;margin-bottom:30px}
.rule{font-size:44px;color:var(--red);margin:4px 0 14px;font-weight:700}.conf{font-size:22px;color:var(--mut);line-height:1.6}
.rules{display:grid;gap:12px}.rules div{display:grid;grid-template-columns:120px 1fr;gap:16px;font-size:23px}.rules b{font-family:"JetBrains Mono";font-weight:600}
.kp{display:grid;gap:30px;max-width:640px}.kp div{border-top:3px solid var(--ink);padding-top:12px}.kp b{font:700 80px/1 "Inter Tight";display:block;margin-bottom:6px}.kp div:first-child b{color:var(--red)}.kp span{color:var(--mut);font-size:26px}
.cta{display:flex;flex-direction:column;justify-content:center;height:100%;gap:60px}.cta .logo{font-size:110px}
.links{display:grid;gap:26px}.links div{display:grid;grid-template-columns:420px 1fr;font-size:36px;align-items:baseline}.links span{color:var(--mut)}.links b{font-family:"JetBrains Mono";font-weight:600}
'''


def page(lang):
    titles = {sid: title for sid, title, _ in SCRIPT[lang]}
    sc = scenes(lang)
    js_scenes = json.dumps({k: v for k, v in sc.items()})
    return f'''<!DOCTYPE html><html lang="{lang}"><head><meta charset="utf-8">
<link href="https://fonts.googleapis.com/css2?family=Inter+Tight:wght@600;700&family=Inter:wght@400;500;600&family=JetBrains+Mono:wght@400;600;700&display=swap" rel="stylesheet">
<style>{CSS}</style></head><body><div class="frame" id="f"><div class="head" id="h"><span class="k">cargo-countless</span><h2 id="t"></h2></div>
<div class="stage" id="st"></div></div><div class="sub"><span id="sub"></span></div>
<script>
const S={js_scenes}, TT={json.dumps(titles)};
window.show=(s,step,sub)=>{{document.getElementById('st').innerHTML=S[s];document.getElementById('t').textContent=TT[s]||'';
document.getElementById('h').style.display=TT[s]?'flex':'none';document.getElementById('f').className='frame st'+step+(s==='check'?' check-hl':'');
document.getElementById('sub').textContent=sub||'';}};
</script></body></html>'''


if __name__ == '__main__':
    out = Path(__file__).resolve().parent / 'build'
    out.mkdir(exist_ok=True)
    for lang in SCRIPT:
        (out / f'scenes_{lang}.html').write_text(page(lang))
    print('ok')
