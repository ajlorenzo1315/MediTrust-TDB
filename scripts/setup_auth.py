#!/usr/bin/env python3
"""Generate private demo credentials once. Never commit .auth or publish its contents."""
import hashlib,json,secrets,os,pathlib
root=pathlib.Path(__file__).resolve().parents[1]; d=root/'.auth';d.mkdir(mode=0o700,exist_ok=True);d.chmod(0o700)
ids=['admin','ana','carlos','lucia','garcia','lopez','martin','lab','farmacia','fabricante','autoridad','farmacia2','ruiz']
a=d/'users.json';b=d/'passwords.json'
if a.exists() or b.exists():
    if not(a.is_file() and b.is_file()): raise SystemExit('Credenciales incompletas: restaura ambos archivos desde copia segura.')
    print('Credenciales existentes conservadas.');raise SystemExit(0)
users={}; passwords={}
for i in ids:
    p=secrets.token_urlsafe(16);salt=secrets.token_bytes(16);passwords[i]=p;users[i]={'salt':salt.hex(),'hash':hashlib.scrypt(p.encode(),salt=salt,n=16384,r=8,p=1,dklen=32).hex()}
for file,data in [(a,users),(b,passwords)]:
    fd=os.open(file,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(fd,'w') as f:json.dump(data,f,indent=2)
print('Credenciales generadas en .auth/passwords.json (solo laboratorio local).')
