"""Local-only figures and evidence catalogue. No external APIs or AI services."""
import csv, hashlib, html, json, statistics
from pathlib import Path
from collections import Counter

DIAGRAMS = [
('architecture','Arquitectura de MediTrust V4',['Portal web / roles','Nginx · proxy HTTP','Identity · Clinical · Pharmacy','Scheduling · Alerts','Ethereum / Besu QBFT','IPFS A + IPFS B'], 'Las APIs aplican reglas y consultan contratos; Clinical almacena documentos cifrados en IPFS. Esquema lógico, no prueba de ejecución.'),
('clinical','Documento clínico e integridad',['Paciente concede permiso','Médico o laboratorio emite documento','Clinical cifra el contenido','IPFS almacena y replica el cifrado','Ethereum registra ID y digest','Lectura autorizada y verificación'], 'El CID referencia el contenido externo; el digest compromete su integridad. No se publica el documento clínico en claro.'),
('pharmacy','Trazabilidad y receta electrónica',['Fabricante registra lote','Propone transferencia','Farmacia acepta custodia','Comprueba receta y restricciones','Dispensación: saldo y stock','Autoridad bloquea o retira'], 'PharmaSafety registra la custodia y la dispensación; las comprobaciones clínicas se realizan en la API.'),
('consensus','Consenso y gobernanza',['Cuatro validadores Besu','Propuesta de bloque','Quorum QBFT: 3 de 4','Bloque finalizado','Gobernanza de aplicación','Propuesta institucional: 2 de 3'], 'Quorum de red y votación institucional son mecanismos distintos. El estado real se documenta mediante la vista Network.'),
('authentication','Autenticación y autorización',['Identidad de prueba','Login en Identity','Token de sesión','API comprueba rol y permiso','Contrato comprueba regla crítica','Respuesta permitida o rechazada'], 'La contraseña y el token nunca se incorporan a las figuras.'),
('coordination','Coordinación asistencial',['Paciente autoriza profesionales','Solicitud / derivación entre centros','Documento de referencia','Recepción autorizada','Cita y seguimiento','Tratamientos y alertas'], 'Flujo conceptual basado en los módulos del frontend.'),
('audit','Auditoría y prueba Merkle',['Operación o acceso','Evento de auditoría','Agrupación de eventos','Raíz Merkle','Anclaje en blockchain','Prueba de inclusión'], 'La existencia de una vista no prueba la ejecución de todas las operaciones.'),
('replication','Disponibilidad de IPFS',['Documento cifrado','CID / digest','IPFS A: pin y lectura','IPFS B: pin y lectura','Validar réplica disponible','Recuperar o reparar'], 'La recuperación efectiva debe acreditarse con resultados de pruebas de fallo, no únicamente con este esquema.'),
]

def esc(x): return html.escape(str(x),quote=True)
def write_json(path,x): path.write_text(json.dumps(x,ensure_ascii=False,indent=2),encoding='utf-8')
def svg_doc(title,inner,height=620):
 return f'<svg xmlns="http://www.w3.org/2000/svg" width="1440" height="{height}" viewBox="0 0 1440 {height}"><rect width="100%" height="100%" fill="#f4f7fb"/><rect width="1440" height="94" fill="#10283d"/><text x="45" y="58" fill="white" font-family="Arial" font-size="32" font-weight="bold">{esc(title)}</text><g font-family="Arial" fill="#16334a">{inner}</g></svg>'
def diagram(title,steps,note):
 # 3x2 reading order, with arrows that do not cross cards.
 points=[(45,155),(525,155),(1005,155),(1005,350),(525,350),(45,350)]
 s='<defs><marker id="a" markerWidth="10" markerHeight="8" refX="9" refY="4" orient="auto"><path d="M0 0L10 4L0 8Z" fill="#147d82"/></marker></defs>'
 for i,((x,y),label) in enumerate(zip(points,steps)):
  s+=f'<rect x="{x}" y="{y}" width="390" height="125" rx="16" fill="white" stroke="#9cb8c9" stroke-width="2"/><text x="{x+22}" y="{y+34}" font-size="18" fill="#147d82">STEP {i+1:02}</text>'
  import textwrap
  for j,line in enumerate(textwrap.wrap(label,27)):s+=f'<text x="{x+22}" y="{y+68+j*28}" font-size="23" font-weight="bold">{esc(line)}</text>'
  if i<5:
   nx,ny=points[i+1]; a,b,c,d=(x+390,y+62,nx-10,ny+62) if nx>x else ((x,y+62,nx+400,ny+62) if nx<x else (x+195,y+125,nx+195,ny-10));s+=f'<path d="M{a} {b}L{c} {d}" stroke="#147d82" stroke-width="4" fill="none" marker-end="url(#a)"/>'
 import textwrap
 for j,line in enumerate(textwrap.wrap(note,115)):s+=f'<text x="45" y="{535+j*25}" font-size="19">{esc(line)}</text>'
 return svg_doc(title,s)

def rows_for(path):
 try:
  if path.suffix=='.csv':
   with path.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
  x=json.loads(path.read_text(encoding='utf-8-sig'));return x if isinstance(x,list) else x.get('results',[]) if isinstance(x,dict) else []
 except (ValueError,OSError):return []
def truth(x): return x is True or str(x).lower() in ('true','1','pass')
def counts(rows):
 known=[r for r in rows if isinstance(r,dict) and ('pass' in r or 'pass_' in r)];return sum(truth(r.get('pass',r.get('pass_'))) for r in known),len(known)
def build(root,out,page=None):
 dest=out/'memory';dest.mkdir(exist_ok=True);fig=dest/'figures';fig.mkdir(exist_ok=True)
 for key,title,steps,note in DIAGRAMS:(fig/(key+'.svg')).write_text(diagram(title,steps,note),encoding='utf-8')
 tests=[]
 for p in sorted((out/'tests').rglob('*')):
  if p.name not in ('summary.csv','results.json'):continue
  rows=rows_for(p);passed,total=counts(rows)
  if total:tests.append((str(p.relative_to(out)),passed,total))
 s='';y=140
 for name,passed,total in tests:
  label=name.rsplit('/',1)[0].replace('tests/','')[:72];s+=f'<text x="45" y="{y}" font-size="22">{esc(label)} · {passed}/{total}</text><rect x="45" y="{y+12}" width="1320" height="22" rx="5" fill="#e2a5a5"/><rect x="45" y="{y+12}" width="{1320*passed/total:.1f}" height="22" rx="5" fill="#147d82"/>';y+=78
 if not tests:s='<text x="45" y="170" font-size="24">No hay resultados estructurados de esta ejecución.</text>'
 (fig/'validation.svg').write_text(svg_doc('Validación · resultados de esta ejecución',s,max(280,y+45)),encoding='utf-8')
 # Latency and per-test evidence use only actual structured results, no response bodies.
 for path in sorted((out/'tests').rglob('*')):
  if path.name not in ('summary.csv','results.json'):continue
  rows=rows_for(path);valid=[r for r in rows if isinstance(r,dict) and ('pass' in r or 'pass_' in r)]
  if not valid:continue
  name=path.parent.name; safe=''.join(c if c.isalnum() or c in '-_' else '_' for c in name)
  for offset in range(0,len(valid),16):
   chunk=valid[offset:offset+16];body=''; y=150
   for r in chunk:
    label=str(r.get('label',r.get('test','Test')))[:82]; passed=truth(r.get('pass',r.get('pass_'))); actual=r.get('actual',r.get('status','—')); expected=r.get('expected','—');ms=r.get('elapsed_ms',r.get('ms','—'))
    body+=f'<rect x="40" y="{y-28}" width="1360" height="42" rx="5" fill="white"/><text x="55" y="{y}" font-size="19">{esc(label)}</text><text x="920" y="{y}" font-size="18">HTTP {esc(actual)} / {esc(expected)} · {esc(ms)} ms</text><text x="1310" y="{y}" font-size="18" fill="{"#147d82" if passed else "#aa3030"}">{"PASS" if passed else "FAIL"}</text>';y+=48
   (fig/f'tests_{safe}_{offset//16+1:02}.svg').write_text(svg_doc('Pruebas reales · '+name,body,y+25),encoding='utf-8')
  times=[]
  for r in valid:
   try:times.append(float(r.get('elapsed_ms',r.get('ms'))))
   except (TypeError,ValueError):pass
  if times:
   values=[('Median',statistics.median(times)),('Mean',statistics.mean(times)),('Maximum',max(times))];body='';y=155;maximum=max(1,max(times))
   for label,v in values:
    body+=f'<text x="45" y="{y}" font-size="22">{label}: {v:.1f} ms</text><rect x="45" y="{y+14}" width="{max(1,1250*v/maximum):.1f}" height="34" rx="5" fill="#147d82"/>';y+=115
   (fig/f'latency_{safe}.svg').write_text(svg_doc('Latencia observada · '+name,body,y+25),encoding='utf-8')
 net=out/'tests'/'qbft'/'network.json'
 if net.exists():
  rows=rows_for(net);body='';y=155
  for r in rows[:20]:
   d=r.get('data',{});body+=f'<text x="45" y="{y}" font-size="22">{esc(r.get("label",""))} · online={esc(d.get("online","—"))} · height={esc(d.get("commonHeight","—"))} · agreement={esc(d.get("agreement","—"))}</text>';y+=45
  if rows:(fig/'qbft_observed.svg').write_text(svg_doc('QBFT · observaciones reales',body,y+25),encoding='utf-8')
 # Render SVG as PNG locally in a separate temporary tab, no network.
 if page:
  for p in sorted(fig.glob('*.svg')):
   page.set_content('<html><body style="margin:0">'+p.read_text(encoding='utf-8')+'</body></html>');page.locator('svg').screenshot(path=str(p.with_suffix('.png')))
 entries=[]
 for p in sorted((out/'captures').glob('*.png')):
  entries.append({'file':str(p.relative_to(out)).replace('\\','/'),'kind':'real browser screenshot','sha256':hashlib.sha256(p.read_bytes()).hexdigest()})
 for p in sorted(fig.glob('*')):
  entries.append({'file':str(p.relative_to(out)).replace('\\','/'),'kind':'conceptual diagram' if p.stem in {x[0] for x in DIAGRAMS} else 'derived test figure','sha256':hashlib.sha256(p.read_bytes()).hexdigest()})
 write_json(dest/'manifest.json',entries)
 events=rows_for(out/'events.json'); missing=[r for r in events if r.get('status')=='SKIPPED'];write_json(dest/'missing.json',missing)
 cards=''.join(f'<figure><img src="../{esc(e["file"])}"><figcaption>{esc(e["file"])} · {esc(e["kind"])}</figcaption></figure>' for e in entries if not e['file'].endswith('.svg') or not (out/e['file']).with_suffix('.png').exists())
 report='<!doctype html><meta charset=utf-8><title>MediTrust evidence</title><style>body{font:18px Arial;background:#f4f7fb;color:#10283d;margin:40px}main{max-width:1250px;margin:auto}figure{background:white;margin:20px 0;padding:20px;border:1px solid #ccd8e0;break-inside:avoid}img{max-width:100%;height:auto}figcaption{padding:10px}pre{white-space:pre-wrap}</style><main><h1>MediTrust V4 · Evidencias para la memoria</h1><p>Capturas reales, figuras conceptuales y resultados derivados. No equivalen a nuevas pruebas si se omiten los tests.</p>'+cards+'<h2>Vistas no capturadas</h2><pre>'+esc(json.dumps(missing,ensure_ascii=False,indent=2))+'</pre></main>'
 (dest/'index.html').write_text(report,encoding='utf-8')
 (dest/'README.md').write_text('# Figuras de la memoria\n\n'+ '\n'.join(f'- `{e["file"]}` — {e["kind"]}' for e in entries)+'\n\nConsultar missing.json antes de presentar la cobertura.\n',encoding='utf-8')
