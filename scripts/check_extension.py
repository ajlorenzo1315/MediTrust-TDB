#!/usr/bin/env python3
"""Read-only validation of the extension against a running synthetic demo."""
import argparse, json, pathlib, urllib.request, urllib.error, subprocess, time, base64, hashlib
p=argparse.ArgumentParser();p.add_argument('--url',default='http://127.0.0.1:8080');p.add_argument('--scenario',required=True,type=pathlib.Path);p.add_argument('--failover',action='store_true');p.add_argument('--repair-pin',action='store_true',help='Prueba controlada: retira un pin de A y verifica su reposición; no ejecuta GC');args=p.parse_args()
from auth_client import Sessions
sessions=Sessions(args.url)
scenario=json.loads(args.scenario.read_text()); rows=[]
def get(path,actor='ana',body=None):
    req=urllib.request.Request(args.url.rstrip('/')+'/api/'+path,headers={'Authorization':'Bearer '+sessions.token(actor),'Content-Type':'application/json'},data=None if body is None else json.dumps(body).encode())
    start=time.monotonic()
    try:
        with urllib.request.urlopen(req,timeout=100) as r: return r.status,json.load(r),round((time.monotonic()-start)*1000)
    except urllib.error.HTTPError as e: return e.code,json.loads(e.read()),round((time.monotonic()-start)*1000)
def check(name,path,actor,expected,predicate,body=None):
    status,data,ms=get(path,actor,body);ok=status==expected and predicate(data);rows.append(dict(test=name,status=status,expected=expected,pass_=ok,ms=ms));print(name, 'PASS' if ok else 'FAIL',status,ms,flush=True);return data
try:
    check('Cliente Ethereum','identity/status','ana',200,lambda x: 'hardhat' in x.get('client','').lower())
    lot=scenario['recalledLot'];doc=scenario['result'];path='pharmacy/lot-history?id='+lot
    check('Trazabilidad del lote',path,'farmacia',200,lambda x: {'LotRegistered','TransferProposed','TransferAccepted','Dispensed','LotStatusChanged'} <= {e['event'] for e in x.get('events',[])} and all('digest' not in e and 'patient' not in e for e in x['events']))
    check('Paciente sin acceso a eventos de custodia',path,'ana',403,lambda x:True)
    verify='clinical/verify?id='+doc; document='clinical/document?id='+doc
    check('Réplicas originales',verify,'ana',200,lambda x:len(x.get('replicas',[]))==2 and all(r['ok'] for r in x['replicas']))
    verified=check('Pins persistentes',verify,'ana',200,lambda x:all(r.get('pinned') is True for r in x.get('replicas',[])) and len(x.get('replicas',[]))==2)
    check('Exportación cifrada: SHA-256', 'clinical/ciphertext?id='+doc,'ana',200,lambda x:'0x'+hashlib.sha256(base64.b64decode(x['ciphertext'])).hexdigest()==verified.get('digest'))
    check('Exportación ajena denegada','clinical/ciphertext?id='+doc,'carlos',403,lambda x:True)
    check('Reparación ajena denegada','clinical/replicas/repair','carlos',403,lambda x:True,{'id':doc})
    check('Reparación idempotente','clinical/replicas/repair','ana',200,lambda x:len(x.get('replicas',[]))==2 and all(r['ok'] and r['pinned'] for r in x['replicas']),{'id':doc})
    if args.repair_pin:
        if not (len(verified.get('replicas',[]))==2 and all(r['ok'] and r.get('pinned') for r in verified['replicas'])):
            raise RuntimeError('No se retira ningún pin: no se han comprobado dos copias sanas')
        cid=verified['cid']
        base=['docker','compose','exec','-T','ipfs-a','ipfs','--api','/ip4/127.0.0.1/tcp/5001']
        try:
            subprocess.run(base+['pin','rm',cid],check=True)
            check('Pin A ausente antes de reparar',verify,'ana',200,lambda x:len(x.get('replicas',[]))==2 and x['replicas'][0].get('pinned') is False and x['replicas'][1].get('pinned') is True)
            check('Reposición del pin mediante la API','clinical/replicas/repair','ana',200,lambda x:len(x.get('replicas',[]))==2 and x.get('cid')==cid and all(r['ok'] and r.get('pinned') for r in x['replicas']) and x['actions'][0]['action']=='republished',{'id':doc})
        finally:
            # Idempotent restore; no garbage collection or deletion of blocks.
            subprocess.run(base+['pin','add',cid],check=True)
    if args.failover:
        # Do not stop a node unless it is currently running.
        running=subprocess.check_output(['docker','compose','ps','--status','running','--services'],text=True).splitlines()
        if 'ipfs-a' not in running: raise RuntimeError('ipfs-a no está en ejecución; no se altera el estado')
        try:
            subprocess.run(['docker','compose','stop','ipfs-a'],check=True)
            check('Lectura con IPFS A detenido',document,'ana',200,lambda x:x.get('id')==doc)
            check('Solo réplica B disponible',verify,'ana',200,lambda x:{r['node']:r['ok'] for r in x.get('replicas',[])}=={1:False,2:True})
        finally: subprocess.run(['docker','compose','start','ipfs-a'],check=True)
finally:
    target=pathlib.Path('evidencias/extension');target.mkdir(parents=True,exist_ok=True);(target/'results.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2));print('Evidencias:',target/'results.json')
raise SystemExit(0 if rows and all(r['pass_'] for r in rows) else 1)
