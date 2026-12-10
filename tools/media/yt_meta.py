#!/usr/bin/env python3
"""build/yt_LANG.json (title, description with chapters, tags) for yt_upload.py."""
import json
import sys
from pathlib import Path

B = Path(__file__).resolve().parent / 'build'
lang = sys.argv[1]
ch = json.loads((B / f'cargo-countless_{lang}.chapters.json').read_text())
NAMES = {
 'en': {'title': 'Intro', 'model': 'Cargo features are a feature model', 'count': 'Exact count of distinct builds',
        'matrix': 'Uniform builds as a CI matrix', 'check': 'Declared builds that do not compile',
        'hidden': 'Hidden rules in the source', 'repair': 'The repaired model', 'diff': 'Semantic diff between versions', 'cta': 'Links'},
 'es': {'title': 'Intro', 'model': 'Las features de Cargo son un modelo de características', 'count': 'Conteo exacto de builds distintos',
        'matrix': 'Builds uniformes como matriz de CI', 'check': 'Builds declarados que no compilan',
        'hidden': 'Reglas ocultas en el código', 'repair': 'El modelo reparado', 'diff': 'Diff semántico entre versiones', 'cta': 'Enlaces'},
}[lang]
chapters = '\n'.join(f"{int(c['at'] // 60)}:{int(c['at'] % 60):02d} {NAMES[c['scene']]}" for c in ch)
if lang == 'en':
    title = '1 in 3 Cargo feature combinations does not compile | cargo-countless (Rust)'
    desc = f'''We drew builds uniformly at random among the feature combinations that Cargo.toml declares valid for 13 popular Rust crates, and compiled them: 64 of 195 failed (33 %). The real rules hide in the source code. cargo-countless mines them, confirms each one with a build that breaks it, and repairs the model: failures drop to 3 %.

Code, data and report: https://github.com/juaquicar/cargo-countless
Dossier (Spanish): https://juaquicar.github.io/cargo-countless/dossier/dossier.html
Built on countless (exact counting for feature models, Rust): https://github.com/juaquicar/countless

cargo-countless turns a crate's [features] into a UVL feature model with Cargo's exact semantics, counts its distinct builds exactly (bevy: 3.36·10^46), samples builds uniformly as a GitHub Actions matrix, mines hidden constraints (compile_error! behind cfg, nightly-only features, rules in dependencies) and diffs versions semantically: across every release of the 100 most downloaded crates, 96 semver-compatible releases removed features.

{chapters}

Prototype. Synthetic voice (Piper).'''
    tags = ['Rust', 'Cargo', 'crates.io', 'feature flags', 'Cargo features', 'CI', 'GitHub Actions', 'model counting',
            'feature models', 'UVL', 'software product lines', 'uniform sampling', 'semver', 'countless']
else:
    title = '1 de cada 3 combinaciones de features de Cargo no compila | cargo-countless (Rust)'
    desc = f'''Tomamos builds al azar, de forma uniforme, entre las combinaciones de features que Cargo.toml declara válidas en 13 crates populares de Rust, y los compilamos: fallaron 64 de 195 (33 %). Las reglas reales se esconden en el código. cargo-countless las extrae, confirma cada una con un build que la incumple y repara el modelo: los fallos bajan al 3 %.

Código, datos e informe: https://github.com/juaquicar/cargo-countless
Dossier: https://juaquicar.github.io/cargo-countless/dossier/dossier.html
Construido sobre countless (conteo exacto para modelos de características, en Rust): https://github.com/juaquicar/countless

cargo-countless convierte las [features] de un crate en un modelo de características UVL con la semántica exacta de Cargo, cuenta exactamente sus builds distintos (bevy: 3,36·10^46), saca builds uniformes como matriz de GitHub Actions, extrae restricciones ocultas (compile_error! detrás de cfg, features solo de nightly, reglas en las dependencias) y compara versiones de forma semántica: en todas las versiones de los 100 crates más descargados, 96 versiones compatibles según SemVer eliminaron features.

{chapters}

Prototipo. Voz sintética (Piper).'''
    tags = ['Rust', 'Cargo', 'crates.io', 'features', 'CI', 'GitHub Actions', 'conteo de modelos', 'modelos de características',
            'UVL', 'líneas de productos software', 'muestreo uniforme', 'semver', 'countless']
(B / f'yt_{lang}.json').write_text(json.dumps({'title': title, 'description': desc, 'tags': tags, 'privacy': 'unlisted',
                                                'language': lang}, ensure_ascii=False, indent=1))
print(title, len(title))
