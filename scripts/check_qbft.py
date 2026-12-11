#!/usr/bin/env python3
"""Check real QBFT agreement and optionally stop ONE validator; never touch Hardhat."""
import argparse,json,pathlib,subprocess,time,urllib.request
from auth_client import Sessions
p=argparse.ArgumentParser(description=__doc__);p.add_argument('--url',default='http://127.0.0.1:8083');p.add_argument('--failover',action='store_true');p.add_argument('--output',default='evidencias/consortium/qbft');a=p.parse_args();root=pathlib.Path(a.output);root.mkdir(parents=True,exist_ok=True);rows=[];sessions=Sessions(a.url)
dc=['docker','compose','-p','meditrust-consortium-qbft','-f','docker-compose.qbft.yml']
def sample(label):
    req=urllib.request.Request(a.url.rstrip('/')+'/api/identity/network',headers={'Authorization':'Bearer '+sessions.token('ana')})
    with urllib.request.urlopen(req,timeout=30) as r:data=json.load(r)
    row={'label':label,'time':time.time(),'data':data};rows.append(row);(root/'network.json').write_text(json.dumps(rows,indent=2));print(label,data['online'],data['commonHeight'],data['agreement'],flush=True)
    if data['configured']!=4 or any(n['online'] and n['chainId']!=31348 for n in data['nodes']):raise RuntimeError('No es la red QBFT de MediTrust; no se detiene ningún nodo')
    return data
def wait(label,predicate,timeout=120):
    deadline=time.monotonic()+timeout
    while time.monotonic()<deadline:
        try:
            data=sample(label)
            if predicate(data):return data
        except (OSError,TimeoutError):pass
        time.sleep(3)
    raise RuntimeError('No se cumple: '+label)
full=lambda d:d['online']==4 and d['agreement']=='match' and all(len(n.get('validators') or [])==4 for n in d['nodes'])
first=wait('Cuatro validadores, mismo hash',full)
wait('Altura avanza',lambda d:full(d) and d['commonHeight']>first['commonHeight'])
if a.failover:
    running=subprocess.check_output(dc+['ps','--status','running','--services'],text=True).splitlines()
    if 'node-d' not in running:raise RuntimeError('node-d no está en marcha; no se altera nada')
    try:
        subprocess.run(dc+['stop','node-d'],check=True)
        reduced=wait('Tres nodos disponibles',lambda d:d['online']==3 and d['agreement']=='match')
        wait('Tres validadores siguen finalizando bloques',lambda d:d['online']==3 and d['agreement']=='match' and d['commonHeight']>reduced['commonHeight'])
    finally:subprocess.run(dc+['start','node-d'],check=True)
    wait('Cuatro nodos recuperados',full,180)
print('Comprobaciones completadas; muestras en',root/'network.json')
