#!/usr/bin/env python3
"""DOSSIER.md / DOSSIER.en.md + results -> DOSSIER_final[.en].md and dossier[.en].html (light/dark)."""
import json
import re
from pathlib import Path

import markdown

ROOT = Path(__file__).resolve().parent.parent
V = {
 'es': dict(lang='es', src='DOSSIER.md', tables='tables.md', final='DOSSIER_final.md', html='dossier.html',
            re=r'\*\*Total:\*\* (\d+) de (\d+) builds uniformes no compilan \((\d+ %)\)', total='{} de {} ({})',
            title='Dossier cargo-countless', switch='<a href="dossier.en.html">English version</a> · <a href="https://youtu.be/9jlzzMxwwbA">Vídeo (2:40)</a>',
            h1='Un tercio de las combinaciones de features que Cargo declara válidas no compila.',
            lede='Conteo exacto, muestreo uniforme y restricciones ocultas en crates.io: una línea nueva para el ecosistema UVL/flamapy.',
            k1='de builds uniformes «válidos» que no compilan ({} de {})', k2='versiones compatibles de los 100 crates más descargados que eliminaron features',
            bevy='3,4·10<sup>46</sup>', k3='builds distintos de bevy, contados en milisegundos',
            cap='Proporción de builds, tomados de forma uniforme del modelo que declara Cargo.toml, que no compilan (15 por crate).'),
 'en': dict(lang='en', src='DOSSIER.en.md', tables='tables.en.md', final='DOSSIER_final.en.md', html='dossier.en.html',
            re=r'\*\*Total:\*\* (\d+) of (\d+) uniform builds do not compile \((\d+ %)\)', total='{} of {} ({})',
            title='cargo-countless dossier', switch='<a href="dossier.html">Versión en español</a> · <a href="https://youtu.be/9xVf_RCORZo">Video (2:30)</a>',
            h1='A third of the feature combinations that Cargo declares valid do not compile.',
            lede='Exact counting, uniform sampling and hidden constraints on crates.io: a new line for the UVL/flamapy ecosystem.',
            k1='of uniformly drawn “valid” builds do not compile ({} of {})', k2='semver-compatible releases of the 100 most downloaded crates removed features',
            bevy='3.4·10<sup>46</sup>', k3='distinct builds of bevy, counted in milliseconds',
            cap='Share of builds, drawn uniformly from the model Cargo.toml declares, that do not compile (15 per crate).'),
}
for X in V.values():
    md = (ROOT / 'dossier' / X['src']).read_text()
    tables = (ROOT / 'results' / X['tables']).read_text().split('<!-- split -->')
    md = md.replace('<!-- TABLA_CONTEOS -->', tables[0].strip()).replace('<!-- TABLA_CHECKS -->', tables[1].strip())
    total = re.search(X['re'], tables[1])
    md = md.replace('<!-- TOTAL -->', X['total'].format(*total.groups()))
    ds = json.loads((ROOT / 'results' / 'diff_top100_summary.json').read_text())
    for k, v in {'D_CHANGES': ds['releases_with_feature_space_change'],
                 'D_COMPAT': ds['compatible_releases_with_change'],
                 'D_REMOVED': ds['compatible_releases_removing_features'],
                 'D_REMOVED_CRATES': len(ds['crates_removing_features_in_compatible_release']),
                 'D_LOST': ds['compatible_releases_losing_builds_without_removing_features'],
                 'D_LOST_CRATES': len(ds['crates_losing_builds_without_removal'])}.items():
        md = md.replace(f'<!-- {k} -->', str(v))
    (ROOT / 'dossier' / X['final']).write_text(md)
    # Python-Markdown wants 4-space nested lists; the page already has the title card as its hero
    md_html = re.sub(r'^ {2,3}(?=[-*] |\d+\. )', '    ', md, flags=re.M)
    md_html = '\n'.join(l for l in md_html.splitlines() if '01-title.png' not in l)
    body = markdown.markdown(md_html, extensions=['tables', 'fenced_code'])
    body = body.replace('<table>', '<div class="scroll"><table>').replace('</table>', '</table></div>')
    u = json.loads((ROOT / 'results' / 'uniform_checks.json').read_text())
    bars = []
    for c, v in u.items():
        s_ = [x for x in v['samples'] if x['ok'] is not None]
        f = sum(x['ok'] is False for x in s_) / len(s_)
        bars.append(f'<div class="bar"><span class="lab">{c}</span><span class="track"><i class="nv" style="width:{100*f:.1f}%"></i></span><span class="num"><b>{100*f:.0f} %</b></span></div>')
    rows = ''.join(bars)
    hero = f'''<section class="hero"><div class="lead">
    <p class="sw">{X['switch']}</p><h1>{X['h1']}</h1>
    <p>{X['lede']}</p>
    <div class="kpis"><div><b>{total.group(3)}</b><span>{X['k1'].format(*total.groups())}</span></div>
    <div><b>{ds['compatible_releases_removing_features']}</b><span>{X['k2']}</span></div>
    <div><b>{X['bevy']}</b><span>{X['k3']}</span></div></div></div>
    <figure class="fig"><figcaption>{X['cap']}</figcaption>{rows}</figure></section>'''

    html = f'''<!DOCTYPE html><html lang="{X['lang']}"><head><meta charset="utf-8">
    <meta name="viewport" content="width=device-width,initial-scale=1">
    <title>{X['title']}</title>
    <meta name="claude:search" content="Dossier técnico en español sobre el modelo de features de Cargo (Rust) como feature model UVL: conteo exacto de builds, muestreo uniforme, restricciones ocultas que impiden compilar y diff semántico entre versiones de crates. Informe largo con tablas y un gráfico de barras de proporción de fallos por crate.">
    <link rel="preconnect" href="https://fonts.googleapis.com"><link href="https://fonts.googleapis.com/css2?family=Inter+Tight:wght@600;700&family=Inter:wght@400;600&display=swap" rel="stylesheet">
    <style>
    /* VOICE: sober technical report, finding first.
       IDEA: a build dashboard: how much of each crate's declared space fails.
       PICTURE: failure-rate bars per crate in the first screen.
       COLOUR and TYPE: steel panel, black ink, alarm red accent; Inter Tight + Inter.
       LAYOUT: headline and KPIs left, the figure as a long strip right; text column below. */
    :root{{color-scheme:light dark;--bg:light-dark(#f4f6f7,#16191c);--panel:light-dark(#d5dbe0,#22272b);--ink:light-dark(#0d0f11,#eef1f3);--mut:light-dark(#4a535a,#9aa5ad);--red:#e8251a;--line:light-dark(#c3cbd1,#343b40)}}
    :root[data-theme=light]{{color-scheme:light}}:root[data-theme=dark]{{color-scheme:dark}}
    *{{box-sizing:border-box;min-width:0}}
    body{{margin:0;background:var(--bg);color:var(--ink);font:16.5px/1.6 Inter,system-ui,sans-serif;overflow-x:clip}}
    h1,h2,h3{{font-family:"Inter Tight",Inter,sans-serif;line-height:1.1;text-wrap:balance}}
    .hero{{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1.1fr);gap:clamp(20px,4vw,56px);padding:clamp(28px,5vw,72px) max(5vw,16px);background:var(--panel)}}
    .hero h1{{font-size:clamp(30px,4vw,48px);margin:0 0 14px}}.hero p{{color:var(--mut);margin:0 0 24px}}
    .kpis{{display:grid;gap:14px}}.kpis div{{border-top:2px solid var(--ink);padding-top:8px}}.kpis b{{font:700 clamp(26px,3vw,36px)/1 "Inter Tight",sans-serif;display:block}}.kpis span{{color:var(--mut);font-size:14px}}
    .fig{{margin:0;display:grid;gap:10px;align-content:center}}figcaption{{font-size:14px;color:var(--mut);margin-bottom:6px}}
    .bar{{display:grid;grid-template-columns:9.5em minmax(0,1fr) 7.5em;gap:10px;align-items:center;font-size:14px}}
    .lab{{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}}.num{{text-align:right;white-space:nowrap;font-variant-numeric:tabular-nums}}.num b{{color:var(--red)}}
    .track{{position:relative;height:22px;background:var(--bg);border-radius:4px;overflow:hidden}}
    .track i{{position:absolute;left:0;border-radius:0 4px 4px 0}}.ex{{top:0;height:22px;background:light-dark(#9fb3c2,#4f6575)}}.nv{{top:7px;height:8px;background:var(--red)}}
    main{{max-width:900px;margin:0 auto;padding:clamp(24px,4vw,56px) max(5vw,16px) 80px}}
    main h1{{display:none}}main h2{{font-size:30px;margin:48px 0 12px;padding-top:12px;border-top:2px solid var(--ink)}}main h3{{font-size:20px;margin:32px 0 8px}}
    table{{border-collapse:collapse;width:100%;font-size:14.5px;margin:12px 0}}th,td{{text-align:left;padding:7px 10px;border-bottom:1px solid var(--line);vertical-align:top}}th{{font-weight:600}}
    .scroll{{overflow-x:auto}}code{{font-size:.9em;background:var(--panel);padding:1px 5px;border-radius:4px;overflow-wrap:anywhere}}a{{color:inherit;text-decoration-color:var(--red)}}
    .sw{{font-size:14px;margin:0 0 14px!important}}img{{max-width:100%;height:auto;border-radius:8px;margin:8px 0 16px;display:block}}blockquote{{margin:0;padding-left:14px;border-left:3px solid var(--red);color:var(--mut)}}
    @media(max-width:760px){{.hero{{grid-template-columns:1fr}}.bar{{grid-template-columns:7em minmax(0,1fr) 6.5em}}}}
    </style></head><body>{hero}<main>{body}</main></body></html>'''
    (ROOT / 'dossier' / X['html']).write_text(html)
    print('ok', len(html))
