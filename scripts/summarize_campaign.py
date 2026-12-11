#!/usr/bin/env python3
"""Generate a readable evidence report from actual test outputs; no guessed measurements."""
import csv,html,json,pathlib,statistics,sys
p=pathlib.Path(sys.argv[1]);suites=[];tx=[]
def quantile(xs,q):
    if not xs:return None
    a=sorted(xs);i=(len(a)-1)*q;j=int(i);return a[j]+(a[min(j+1,len(a)-1)]-a[j])*(i-j)
for path in sorted(p.rglob('summary.json'))+sorted(p.rglob('results.json')):
    if path.name=='results.json' and (path.parent/'summary.json').exists():continue
    if path.parent==p:continue
    d=json.loads(path.read_text());rows=d if isinstance(d,list) else d.get('results',[])
    if not isinstance(rows,list):continue
    name=str(path.parent.relative_to(p));lat=[float(r.get('elapsed_ms',r.get('ms'))) for r in rows if isinstance(r.get('elapsed_ms',r.get('ms')),(int,float)) and r.get('endpoint')!='invariant'];g=[]
    for r in rows:
        data=r.get('response',{});gas=data.get('gas') if isinstance(data,dict) else None
        if gas is not None and data.get('tx'):
            gas=int(gas);g.append(gas);tx.append({'suite':name,'test':r.get('test',r.get('label')),'gas':gas,'tx':data['tx']})
    suites.append({'suite':name,'checks':len(rows),'passed':sum(bool(r.get('pass',r.get('pass_',False))) for r in rows),'mean_ms':round(statistics.mean(lat),2) if lat else None,'p95_ms':round(quantile(lat,.95),2) if lat else None,'tx_count':len(g),'gas_sum':sum(g)})
with (p/'campaign-summary.csv').open('w',newline='',encoding='utf-8') as f:
    w=csv.DictWriter(f,fieldnames=['suite','checks','passed','mean_ms','p95_ms','tx_count','gas_sum']);w.writeheader();w.writerows(suites)
with (p/'transactions.csv').open('w',newline='',encoding='utf-8') as f:
    w=csv.DictWriter(f,fieldnames=['suite','test','gas','tx']);w.writeheader();w.writerows(tx)
(p/'campaign-summary.json').write_text(json.dumps({'complete':(p/'COMPLETE').exists(),'suites':suites},indent=2))
maximum=max([r['mean_ms'] or 0 for r in suites]+[1]);rows=''
for r in suites:
    rows+=f'<tr><td>{html.escape(r["suite"])}</td><td>{r["passed"]}/{r["checks"]}</td><td>{r["mean_ms"] if r["mean_ms"] is not None else "—"}</td><td>{r["p95_ms"] if r["p95_ms"] is not None else "—"}</td><td>{r["tx_count"]}</td><td>{r["gas_sum"]}</td></tr>'
bars=''.join(f'<div class="barrow"><span>{html.escape(r["suite"])}</span><div class="track"><i style="width:{100*(r["mean_ms"] or 0)/maximum:.3f}%"></i></div><b>{r["mean_ms"] if r["mean_ms"] is not None else "—"} ms</b></div>' for r in suites if r['mean_ms'] is not None)
(p/'report.html').write_text(f'''<!doctype html><html lang="es"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>MediTrust · Evidencias</title><style>body{{font:15px system-ui;margin:36px auto;max-width:1060px;padding:0 20px;color:#183541}}h1{{color:#125d61}}table{{border-collapse:collapse;width:100%}}td,th{{padding:10px;border-bottom:1px solid #d6e2e4;text-align:left}}.barrow{{display:grid;grid-template-columns:220px 1fr 100px;gap:12px;align-items:center;margin:14px 0}}.track{{background:#e8efef;height:14px;border-radius:4px}}.track i{{display:block;background:#0d8078;height:14px;border-radius:4px}}.note{{color:#526774}}</style><h1>MediTrust Consortium · Resultados</h1><p>Campaña {'completa' if (p/'COMPLETE').exists() else 'incompleta o interrumpida'}. Solo resultados presentes en los archivos.</p><table><thead><tr><th>Suite</th><th>Superadas</th><th>Media ms</th><th>P95 ms</th><th>Tx</th><th>Gas acumulado</th></tr></thead><tbody>{rows}</tbody></table><h2>Latencia media HTTP</h2>{bars}<p class="note">Las suites incluyen operaciones distintas; no son comparaciones controladas de rendimiento. Las comprobaciones de invariantes locales quedan fuera de la latencia. Gas se cuenta solo cuando el recibo está presente en la respuesta. Consulte logs de pruebas Solidity y diagnósticos QBFT por separado.</p></html>''',encoding='utf-8')
print('Report:',p/'report.html')
