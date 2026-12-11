#!/usr/bin/env python3
"""Integration checks against a running synthetic environment; no chain mutations."""
import argparse,json,pathlib,urllib.request,urllib.error
from auth_client import Sessions
p=argparse.ArgumentParser();p.add_argument('--url',default='http://127.0.0.1:8082');p.add_argument('--output',default='evidencias/consortium/auth');args=p.parse_args();sessions=Sessions(args.url);results=[]
def req(path,token=None,body=None):
    headers={'Content-Type':'application/json'}
    if token:headers['Authorization']='Bearer '+token
    r=urllib.request.Request(args.url.rstrip('/')+'/api/'+path,headers=headers,data=None if body is None else json.dumps(body).encode())
    try:
        with urllib.request.urlopen(r,timeout=60) as f:return f.status,json.load(f)
    except urllib.error.HTTPError as e:return e.code,json.loads(e.read()) if e.headers.get('Content-Type','').startswith('application/json') else {}
def check(name,path,expected,token=None,body=None,predicate=lambda x:True):
    code,data=req(path,token,body);ok=code==expected and predicate(data);results.append({'test':name,'expected':expected,'actual':code,'pass':ok});print(name,code,'PASS' if ok else 'FAIL');return data
ana=sessions.token('ana');carlos=sessions.token('carlos')
check('No token','identity/me',401)
check('Legacy public token rejected','identity/me',401,'demo-ana')
check('Wrong password','identity/login',401,body={'username':'ana','password':'invalid-password'})
check('Identity bound to token','identity/me',200,ana,predicate=lambda x:x.get('id')=='ana')
check('Authorized index','clinical/index?patient=ana',200,ana,predicate=lambda x:isinstance(x,list) and all('wrapped' not in r and 'data' not in r for r in x))
check('Other patient denied','clinical/index?patient=ana',403,carlos)
check('Internal introspection hidden by proxy','identity/internal/session',403,body={'token':ana})
check('Logout','identity/logout',200,ana,{})
check('Revoked token rejected across services','clinical/index?patient=ana',401,ana)
check('Other session survives','identity/me',200,carlos,predicate=lambda x:x.get('id')=='carlos')
req('identity/logout',carlos,{})
out=pathlib.Path(args.output);out.mkdir(parents=True,exist_ok=True);(out/'results.json').write_text(json.dumps(results,indent=2));raise SystemExit(0 if all(x['pass'] for x in results) else 1)
