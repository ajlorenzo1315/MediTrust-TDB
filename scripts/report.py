#!/usr/bin/env python3
"""Summarize actual successful transaction receipts; no synthetic measured values."""
import csv, html, json, pathlib, sys
from collections import defaultdict
p = pathlib.Path(sys.argv[1])
with (p / 'gas.csv').open() as f:
    rows = list(csv.DictReader(f))
checks = json.loads((p / 'checks.json').read_text())
sums = defaultdict(int)
for r in rows:
    sums[r['profile'], r['contract'], r['operation']] += int(r['gas_used'])
comparisons = []
for profile in ['off','1','200','1000']:
    for op in ['grant_new','grant_update','revoke']:
        a, b = [sums.get((profile,c,op)) for c in ('WideGrant','PackedGrant')]
        if a and b: comparisons.append((f'Layout {profile} / {op}', a,b))
for n in (1,8,32,64):
    a,b = [sums.get(('200','CareEfficiency',f'anchor_{mode}_{n}')) for mode in ('single','batch')]
    if a and b: comparisons.append((f'Audit {n} commitments',a,b))
with (p/'comparison.csv').open('w',newline='') as f:
    w=csv.writer(f);w.writerow(['comparison','baseline_gas','optimized_gas','savings_percent']);w.writerows((n,a,b,round(100*(a-b)/a,3)) for n,a,b in comparisons)
body=''.join(f'<tr><td>{html.escape(n)}</td><td>{a:,}</td><td>{b:,}</td><td>{100*(a-b)/a:.2f}%</td></tr>' for n,a,b in comparisons)
passed=sum(bool(c['pass']) for c in checks['checks']);total=len(checks['checks'])
(p/'report.html').write_text(f'''<!doctype html><html lang="es"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>MediTrust · Gas V3</title><style>body{{font:16px system-ui;max-width:1000px;margin:40px auto;padding:0 20px;color:#182b39}}table{{border-collapse:collapse;width:100%}}td,th{{border-bottom:1px solid #d6dee4;padding:12px;text-align:right}}td:first-child,th:first-child{{text-align:left}}h1{{color:#125d61}}.note{{color:#475569}}@media(max-width:600px){{td,th{{padding:5px;font-size:12px}}}}</style><h1>MediTrust · Evaluación de gas V3</h1><p>Comprobaciones funcionales: {passed}/{total}. Compilador: {html.escape(checks['compiler'])}. Recibos: {len(rows)}.</p><table><thead><tr><th>Comparación</th><th>Base</th><th>Optimizado</th><th>Ahorro</th></tr></thead><tbody>{body}</tbody></table><p class="note">Gas medido en recibos de una red Hardhat de pruebas. Los ensayos de layout son fixtures equivalentes; el anclaje por lotes ofrece prueba de inclusión pero exige disponibilidad del manifiesto externo. No son mediciones de MedicalRecords original ni de QBFT. Despliegues y warm-up excluidos de estas comparaciones.</p></html>''',encoding='utf-8')
print('Created comparison.csv and report.html')
