"""Markdown tables (Spanish) for the dossier from the JSON results."""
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


def sci(n):
    n = int(n)
    if n < 10 ** 7:
        return f'{n:,}'.replace(',', '.')
    e = len(str(n)) - 1
    return f'{n / 10 ** e:.2f}'.replace('.', ',') + f'·10^{e}'


def pct(x):
    return f'{100 * x:.0f} %'


out = []
counts = json.load(open(R / 'counts.json'))
out.append('| Crate | Versión | Features | Selecciones posibles | Builds distintos |\n|---|---|---:|---:|---:|')
for r in counts:
    out.append(f"| {r['crate']} | {r['version']} | {r['features']} | 2^{r['features']} | {sci(r['builds'])} |")
out.append('\n<!-- split -->\n')

u = json.load(open(R / 'uniform_checks.json'))
rep = json.load(open(R / 'repaired_checks.json')) if (R / 'repaired_checks.json').exists() else {}
out.append('| Crate | Builds declarados | Fallan (muestra uniforme) | IC 95 % | Reglas ocultas extraídas | Builds tras reparar | Fallan tras reparar |\n|---|---:|---:|---:|---:|---:|---:|')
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
out.append(f'\n**Total:** {tot_k} de {tot_n} builds uniformes no compilan ({pct(tot_k / tot_n)}).')
(R / 'tables.md').write_text('\n'.join(out) + '\n')
print('\n'.join(out))
