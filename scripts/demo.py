#!/usr/bin/env python3
"""Reproducible synthetic end-to-end demo through Nginx. Standard library only."""
import argparse
import base64
import datetime as dt
import json
import pathlib
import sys
import time
import urllib.error
import urllib.request

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--url', default='http://127.0.0.1:8082')
parser.add_argument('--output', default='evidencias/consortium')
args = parser.parse_args()
from auth_client import Sessions
sessions=Sessions(args.url)
root = pathlib.Path(args.output) / ('demo_' + dt.datetime.now(dt.timezone.utc).strftime('%Y%m%d_%H%M%S_%f'))
root.mkdir(parents=True, exist_ok=True)
results = []

def check(label, actor, endpoint, body=None, expected=200, predicate=None):
    start = time.monotonic()
    req = urllib.request.Request(args.url.rstrip('/') + '/api/' + endpoint,
        data=None if body is None else json.dumps(body).encode(),
        headers={'Authorization': 'Bearer ' + sessions.token(actor), 'Content-Type': 'application/json'},
        method='GET' if body is None else 'POST')
    try:
        with urllib.request.urlopen(req, timeout=180) as response:
            status, text = response.status, response.read().decode()
    except urllib.error.HTTPError as error:
        status, text = error.code, error.read().decode(errors='replace')
    except Exception as error:
        status, text = 0, json.dumps({'error': str(error)})
    try:
        value = json.loads(text)
    except ValueError:
        value = {'raw': text[:2000]}
    try:
        ok = status == expected and (predicate(value) if predicate else True)
    except Exception:
        ok = False
    item = {'step': len(results)+1, 'label': label, 'actor': actor, 'endpoint': endpoint,
            'expected': expected, 'actual': status, 'pass': bool(ok),
            'elapsed_ms': round((time.monotonic()-start)*1000), 'response': value}
    results.append(item)
    (root / f'{len(results):02d}.json').write_text(json.dumps(item, ensure_ascii=False, indent=2), encoding='utf8')
    print(f"[{len(results):02d}] {'PASS' if ok else 'FAIL'} {label}: {status} (esperado {expected})", flush=True)
    if not ok:
        print(json.dumps(value, ensure_ascii=False)[:1000], file=sys.stderr, flush=True)
        raise RuntimeError(label)
    return value


def run():
    n = int(time.time())
    status=check('Estado de Ethereum y contratos', 'ana', 'identity/status', predicate=lambda x: x.get('schemaVersion')==4 and {'IdentityGovernance','MedicalRecords','PharmaSafety','Appointments','CareExchange','ReferralRegistry','AuditRegistry'}.issubset(x['contracts']))
    check('Denegar acceso sin credenciales', 'unknown', 'identity/status', expected=401)
    check('Bloquear ruta privada por el proxy', 'ana', 'clinical/internal/patient', {'patient':'carlos'}, expected=403)
    check('Restablecer permiso de Carlos', 'carlos', 'identity/revoke', {'professional':'garcia'})
    check('Acceso a paciente no autorizado', 'garcia', 'clinical/history?patient=carlos', expected=403)
    for professional in ('garcia','lopez','martin','lab','farmacia'):
        check('Autorizar a ' + professional, 'ana', 'identity/grant', {'professional':professional,'days':30})
    check('Paciente no puede emitir informe médico', 'ana', 'clinical/records', {'patient':'ana','kind':'report','data':{'title':'No autorizado'}}, expected=403)
    req = check('Solicitud de prueba', 'garcia', 'clinical/records', {'patient':'ana','kind':'test-request','data':{'title':'Analítica sintética','notes':'Caso de prueba, sin interpretación clínica'}})
    marker = 'INFORME-SINTETICO-IDENTIFICADOR-' + str(n)
    result = check('Laboratorio emite resultado cifrado', 'lab', 'clinical/records', {'patient':'ana','kind':'test-result','data':{'request':req['id'],'title':'Resultado analítico ficticio','notes':marker}})
    rid = result['id']
    check('Dos réplicas IPFS verificadas', 'ana', 'clinical/verify?id='+rid, predicate=lambda x: x['onChain'] and len(x['replicas'])==2 and all(r['ok'] for r in x['replicas']))
    check('Texto clínico no visible en el cifrado', 'ana', 'clinical/ciphertext?id='+rid, predicate=lambda x: marker.encode() not in base64.b64decode(x['ciphertext']))
    check('Descifrado autorizado', 'ana', 'clinical/document?id='+rid, predicate=lambda x: x['data']['notes']==marker)
    check('Descifrado ajeno denegado', 'carlos', 'clinical/document?id='+rid, expected=403)
    reviewers = ['garcia','lopez','martin']
    check('No aceptar revisores repetidos', 'garcia', 'clinical/review/open', {'id':rid,'reviewers':['garcia','garcia','martin']}, expected=409)
    check('Abrir revisión de tres centros', 'garcia', 'clinical/review/open', {'id':rid,'reviewers':reviewers})
    check('Primer voto', 'garcia', 'clinical/review/vote', {'id':rid,'decision':1,'note':'Valoración A ficticia'})
    check('Voto duplicado rechazado', 'garcia', 'clinical/review/vote', {'id':rid,'decision':1}, expected=409)
    check('Segundo voto favorable', 'lopez', 'clinical/review/vote', {'id':rid,'decision':1})
    check('Pendiente hasta recibir tres decisiones', 'ana', 'clinical/review?id='+rid, predicate=lambda x:x['status']=='pending' and x['approvals']==2)
    check('Tercer revisor se abstiene', 'martin', 'clinical/review/vote', {'id':rid,'decision':3})
    check('Quorum de aprobación alcanzado', 'ana', 'clinical/review?id='+rid, predicate=lambda x:x['status']=='approved' and x['total']==3 and len(x['notes'])==3)
    rev = check('Nueva versión no hereda aprobaciones', 'lab', 'clinical/records', {'patient':'ana','kind':'test-result','previous':rid,'data':{'request':req['id'],'title':'Informe corregido ficticio','notes':'Nueva versión sintética'}})
    check('Revisión de la nueva versión inicia vacía', 'ana', 'clinical/review?id='+rev['id'], predicate=lambda x:x['status']=='none')
    check('Revocación de laboratorio', 'ana', 'identity/revoke', {'professional':'lab'})
    check('Consulta tras revocación bloqueada', 'lab', 'clinical/document?id='+rid, expected=403)
    check('Registrar alergia sintética', 'garcia', 'clinical/records', {'patient':'ana','kind':'allergy','data':{'substance':'SUB-A','status':'confirmed','active':True,'notes':'Simulación'}})
    def treatment(product, kind='medication', interval=8, doses=3):
        return check('Prescripción / pauta '+product, 'garcia', 'clinical/records', {'patient':'ana','kind':'treatment','data':{'type':kind,'product':product,'instructions':'Pauta ficticia. No usar clínicamente.','startAt':n-60,'intervalHours':interval,'doses':doses}})
    bad = treatment('MED-A'); good = treatment('MED-B'); vac = treatment('VAC-A','vaccine',24*30,2); other = treatment('Sesión de rehabilitación','other',24,2)
    for t in (bad, good, vac):
        check('Emitir receta electrónica vinculada', 'garcia', 'clinical/prescriptions', {'treatment':t['id'],'quantity':1,'expires':n+30*86400})
    def make_lot(product):
        lot = check('Registrar lote '+product, 'fabricante', 'pharmacy/lots', {'product':product,'expiry':n+86400*365,'units':20})['id']
        check('Proponer custodia', 'fabricante', 'pharmacy/transfer', {'lot':lot,'to':'farmacia'})
        check('Aceptar custodia', 'farmacia', 'pharmacy/accept', {'lot':lot})
        return lot
    bad_lot=make_lot('MED-A'); good_lot=make_lot('MED-B'); vac_lot=make_lot('VAC-A')
    payload = lambda lot, t: {'patient':'ana','lot':lot,'treatment':t['id'],'quantity':1}
    check('Coincidencia con alergia', 'farmacia', 'pharmacy/check', payload(bad_lot,bad), predicate=lambda x:not x['ok'] and any('alergia' in s for s in x['reasons']))
    check('Dispensación incompatible bloqueada', 'farmacia', 'pharmacy/dispense', payload(bad_lot,bad), expected=409)
    disp=check('Dispensación válida', 'farmacia', 'pharmacy/dispense', payload(good_lot,good), predicate=lambda x:x['safety']['ok'])
    check('Dispensación duplicada bloqueada', 'farmacia', 'pharmacy/dispense', payload(good_lot,good), expected=409)
    check('Vacuna dispensada', 'farmacia', 'pharmacy/dispense', payload(vac_lot,vac))
    check('Alarmas de toma y vacuna pendientes', 'ana', 'alerts/alerts', predicate=lambda x:any(a.get('treatment')==good['id'] and a.get('index')==0 for a in x) and any(a.get('treatment')==vac['id'] and a['type']=='vaccine' for a in x))
    check('Paciente confirma toma', 'ana', 'clinical/intake', {'treatment':good['id'],'index':0})
    check('Confirmación de toma duplicada rechazada', 'ana', 'clinical/intake', {'treatment':good['id'],'index':0}, expected=409)
    check('Paciente no certifica administración vacunal', 'ana', 'clinical/intake', {'treatment':vac['id'],'index':0}, expected=403)
    check('Médico registra vacunación', 'garcia', 'clinical/intake', {'patient':'ana','treatment':vac['id'],'index':0})
    check('Paciente confirma sesión de otro tratamiento', 'ana', 'clinical/intake', {'treatment':other['id'],'index':0})
    check('Desaparece recordatorio de dosis completada', 'ana', 'alerts/alerts', predicate=lambda x:not any(a.get('treatment')==good['id'] and a.get('index')==0 for a in x))
    check('Farmacia no puede declarar retirada oficial', 'farmacia', 'pharmacy/status', {'lot':good_lot,'state':3}, expected=403)
    check('Autoridad declara retirada', 'autoridad', 'pharmacy/status', {'lot':good_lot,'state':3})
    alerts=check('Paciente recibe alerta por lote dispensado', 'ana', 'alerts/alerts', predicate=lambda x:any(a.get('lot')==good_lot and a['type']=='pharmacy' for a in x))
    alert=next(a for a in alerts if a.get('lot')==good_lot)
    check('Paciente reconoce alerta', 'ana', 'alerts/ack', {'id':alert['id']})
    check('Alerta reconocida se conserva', 'ana', 'alerts/alerts', predicate=lambda x:any(a['id']==alert['id'] and a['acknowledged'] for a in x))
    check('Otro paciente no recibe alerta ajena', 'carlos', 'alerts/alerts', predicate=lambda x:not any(a.get('lot')==good_lot for a in x))
    check('Retirada bloquea dispensación', 'farmacia', 'pharmacy/dispense', payload(good_lot,good), expected=409)
    date=(dt.datetime.now(dt.timezone.utc)+dt.timedelta(days=1+n%20)).date().isoformat()
    check('Carga de trabajo inicial', 'ana', 'scheduling/capacity?date='+date+'&specialty=general')
    a1=check('Asignación de cita Ana', 'ana', 'scheduling/book', {'date':date,'specialty':'general'})
    a2=check('Asignación de cita Carlos', 'carlos', 'scheduling/book', {'date':date,'specialty':'general'})
    check('Carga de trabajo tras asignación', 'ana', 'scheduling/capacity?date='+date+'&specialty=general')
    check('Paciente ajeno no cancela cita', 'lucia', 'scheduling/cancel', {'id':a1['id']}, expected=409)
    check('Paciente cancela su cita', 'carlos', 'scheduling/cancel', {'id':a2['id']})
    org=100+int(time.time())%99000
    prop=check('Gobernanza: proponer centro', 'garcia', 'identity/governance/propose', {'org':org,'delegate':'ruiz'})
    check('Gobernanza: primer voto', 'garcia', 'identity/governance/vote', {'proposal':prop['proposal']})
    check('Gobernanza: segundo voto', 'lopez', 'identity/governance/vote', {'proposal':prop['proposal']})
    check('Centro aprobado por quorum', 'admin', 'identity/governance', predicate=lambda x:any(p['id']==prop['proposal'] and p['executed'] for p in x))
    check('Historial cronológico completo', 'ana', 'clinical/history?patient=ana', predicate=lambda x:all(any(d['id']==i for d in x) for i in [rid,rev['id'],good['id'],vac['id'],other['id']]))
    (root/'scenario.json').write_text(json.dumps({'chainId':status['chainId'],'contracts':status['contracts'],'schemaVersion':status['schemaVersion'],'request':req['id'],'result':rid,'revised':rev['id'],'badTreatment':bad['id'],'treatment':good['id'],'vaccine':vac['id'],'recalledLot':good_lot,'dispensation':disp['id'],'appointment':a1['id']},indent=2),encoding='utf8')

exit_code=0
try:
    run()
except Exception as error:
    print('Demostración interrumpida: '+str(error),file=sys.stderr)
    exit_code=1
finally:
    summary={'total':len(results),'passed':sum(x['pass'] for x in results),'failed':sum(not x['pass'] for x in results),'complete':exit_code==0,'results':results}
    (root/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf8')
    import csv
    with (root/'summary.csv').open('w',encoding='utf8',newline='') as f:
        w=csv.writer(f);w.writerow(['step','label','actor','expected','actual','pass','elapsed_ms','tx']);w.writerows([[x['step'],x['label'],x['actor'],x['expected'],x['actual'],x['pass'],x['elapsed_ms'],x['response'].get('tx','') if isinstance(x['response'],dict) else ''] for x in results])
    print(f"Resultados: {summary['passed']}/{summary['total']} · {root}")
sys.exit(exit_code)
