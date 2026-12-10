"""Markdown tables for the dossier from the JSON results: results/tables.md (Spanish) and tables.en.md."""
import json
import math
from pathlib import Path

R = Path(__file__).resolve().parent.parent / 'results'


def wilson(k, n, z=1.96):
    if n == 0:
        return (0, 0)
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return max(0, c - h), min(1, c + h)


LANG = 'es'


def sci(n):
    n = int(n)
    if n < 10 ** 7:
        return f'{n:,}'.replace(',', '.') if LANG == 'es' else f'{n:,}'
    e = len(str(n)) - 1
    m = f'{n / 10 ** e:.2f}'
    return (m.replace('.', ',') if LANG == 'es' else m) + f'·10^{e}'


def pct(x):
    return f'{100 * x:.0f} %'


L = {'es': ['| Crate | Versión | Features | Selecciones posibles | Builds distintos |', '| Crate | Builds declarados | Fallan (muestra uniforme) | IC 95 % | Reglas ocultas extraídas | Builds tras reparar | Fallan tras reparar |', '**Total:** {k} de {n} builds uniformes no compilan ({p}).', 'tables.md'], 'en': ['| Crate | Version | Features | Possible selections | Distinct builds |', '| Crate | Declared builds | Fail (uniform sample) | 95 % CI | Hidden rules mined | Builds after repair | Fail after repair |', '**Total:** {k} of {n} uniform builds do not compile ({p}).', 'tables.en.md']}
for LANG, H in L.items():
    out = []
    counts = json.load(open(R / 'counts.json'))
    out.append(H[0] + '\n|---|---|---:|---:|---:|')
    for r in counts:
        out.append(f"| {r['crate']} | {r['version']} | {r['features']} | 2^{r['features']} | {sci(r['builds'])} |")
    out.append('\n<!-- split -->\n')

    u = json.load(open(R / 'uniform_checks.json'))
    rep = json.load(open(R / 'repaired_checks.json')) if (R / 'repaired_checks.json').exists() else {}
    out.append(H[1] + '\n|---|---:|---:|---:|---:|---:|---:|')
    tot_k = tot_n = 0
    for c, v in u.items():
        s = [x for x in v['samples'] if x['ok'] is not None]
        k = sum(x['ok'] is False for x in s)
        tot_k += k
        tot_n += len(s)
        lo, hi = wilson(k, len(s))
        if c in rep and len(rep[c]['samples']) == 15:
            rs = rep[c]['samples']
            rk = sum(x['ok'] is False for x in rs)
            rcol = f"{len(rep[c]['rules'])} | {sci(rep[c]['repaired'])} ({pct(int(rep[c]['repaired']) / int(rep[c]['declared']))}) | {rk}/{len(rs)}"
        else:
            rcol = '— | — | —'
        out.append(f"| {c} | {sci(v['valid_builds'])} | {k}/{len(s)} | {pct(lo)}–{pct(hi)} | {rcol} |")
    out.append('\n' + H[2].format(k=tot_k, n=tot_n, p=pct(tot_k / tot_n)))
    (R / H[3]).write_text('\n'.join(out) + '\n')
