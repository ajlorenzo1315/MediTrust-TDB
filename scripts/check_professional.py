#!/usr/bin/env python3
"""Integration checks against a SYNTHETIC scenario. Creates two on-chain exchanges."""
import argparse, datetime as dt, json, pathlib, time, urllib.request, urllib.error
from auth_client import Sessions
p=argparse.ArgumentParser(description=__doc__);p.add_argument('--url',default='http://127.0.0.1:8082');p.add_argument('--scenario',required=True);p.add_argument('--output',default='evidencias/consortium/professional');a=p.parse_args();scenario=json.loads(pathlib.Path(a.scenario).read_text());sessions=Sessions(a.url);rows=[]
def check(label,user,path,expected=200,body=None,predicate=lambda x:True):
    req=urllib.request.Request(a.url.rstrip('/')+'/api/'+path,data=None if body is None else json.dumps(body).encode(),headers={'Authorization':'Bearer '+sessions.token(user),'Content-Type':'application/json'})
    start=time.monotonic()
    try:
        with urllib.request.urlopen(req,timeout=180) as r: code,data=r.status,json.load(r)
    except urllib.error.HTTPError as e:
        code=e.code
        try:data=json.loads(e.read())
        except Exception:data={}
    ok=code==expected and bool(predicate(data));rows.append({'test':label,'expected':expected,'actual':code,'pass':ok,'ms':round((time.monotonic()-start)*1000),'response':data});print(('PASS' if ok else 'FAIL'),label,code,flush=True)
    if not ok:raise RuntimeError(label)
    return data
try:
    month=dt.datetime.now(dt.timezone.utc).strftime('%Y-%m');doc=scenario['revised']
    check('Contrato adicional','ana','identity/status',predicate=lambda d:d.get('schemaVersion')==4 and 'CareExchange' in d['contracts'] and scenario.get('chainId')==d['chainId'] and scenario.get('contracts')==d['contracts'])
    check('Documento del escenario disponible','garcia','clinical/verify?id='+doc,predicate=lambda d:d.get('onChain') and all(x['ok'] for x in d['replicas']))
    check('Calendario paciente','ana','clinical/calendar?month='+month,predicate=lambda d:isinstance(d['events'],list) and 'warnings' in d)
    check('Calendario médico','garcia','clinical/calendar?month='+month,predicate=lambda d:isinstance(d['events'],list))
    check('Calendario farmacia','farmacia','pharmacy/calendar?month='+month,predicate=lambda d:all('patient' not in x for x in d['events']))
    check('Paciente no accede al calendario de farmacia','ana','pharmacy/calendar?month='+month,403)
    check('Mes inválido','ana','clinical/calendar?month=2026-99',400)
    check('Paciente no envía como médico','ana','clinical/exchanges',403,{'record':doc,'recipient':'lopez'})
    check('Destino del mismo centro rechazado','garcia','clinical/exchanges',409,{'record':doc,'recipient':'ruiz'})
    x=check('Envío del hospital A al B','garcia','clinical/exchanges',body={'record':doc,'recipient':'lopez'},predicate=lambda d:bool(d.get('tx')))
    eid=x['id'];check('Recepción pendiente en otro centro','lopez','clinical/exchanges',predicate=lambda d:any(z['id']==eid and z['state']=='pending' for z in d))
    check('Paciente ajeno no ve intercambio','carlos','clinical/exchanges',predicate=lambda d:not any(z['id']==eid for z in d))
    check('Otro médico no puede aceptar','martin','clinical/exchanges/respond',409,{'id':eid,'accept':True})
    check('Confirmación de recepción','lopez','clinical/exchanges/respond',body={'id':eid,'accept':True},predicate=lambda d:bool(d.get('tx')))
    check('Segunda confirmación rechazada','lopez','clinical/exchanges/respond',409,{'id':eid,'accept':True})
    check('Paciente ve ambas transacciones','ana','clinical/exchanges',predicate=lambda d:any(z['id']==eid and z['state']=='accepted' and z['requestTx'] and z['responseTx'] for z in d))
    check('Recibos verificables por nodo','ana','clinical/exchanges/proof?id='+eid,predicate=lambda d:len(d['proofs'])==2 and all(any(r['state']=='verified' for r in pr['replicas']) for pr in d['proofs']))
    check('Otro paciente no puede consultar pruebas','carlos','clinical/exchanges/proof?id='+eid,403)
    y=check('Nuevo envío','garcia','clinical/exchanges',body={'record':doc,'recipient':'martin'})
    check('Paciente cancela pendiente','ana','clinical/exchanges/cancel',body={'id':y['id']})
    check('No aceptar un envío cancelado','martin','clinical/exchanges/respond',409,{'id':y['id'],'accept':True})
    check('Diagnóstico RPC','ana','identity/network',predicate=lambda d:d['online']>=1 and len(d['nodes'])==d['configured'])
finally:
    root=pathlib.Path(a.output);root.mkdir(parents=True,exist_ok=True);(root/'results.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2));print('Evidencias:',root/'results.json')
