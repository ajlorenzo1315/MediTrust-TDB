#!/usr/bin/env python3
"""Synthetic, self-contained V4 scenario. Uses fresh IDs; preserves historical runs."""
import argparse, csv, datetime as dt, json, pathlib, time, urllib.error, urllib.request, uuid
from concurrent.futures import ThreadPoolExecutor
from auth_client import Sessions
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--url',default='http://127.0.0.1:8082')
p.add_argument('--output',default='evidencias/consortium/advanced')
a=p.parse_args();url=a.url.rstrip('/');root=pathlib.Path(a.output);root.mkdir(parents=True,exist_ok=True)
sessions=Sessions(url);rows=[];now=int(time.time());ok=False

def request(actor,path,body=None):
    start=time.monotonic()
    try:
        req=urllib.request.Request(url+'/api/'+path,data=None if body is None else json.dumps(body).encode(),headers={'Authorization':'Bearer '+sessions.token(actor),'Content-Type':'application/json'})
        with urllib.request.urlopen(req,timeout=180) as r: status,data=r.status,json.load(r)
    except urllib.error.HTTPError as e:
        status=e.code
        try:data=json.loads(e.read())
        except Exception:data={'error':'Non-JSON HTTP error'}
    except Exception as e:status,data=0,{'error':str(e)}
    return status,data,round((time.monotonic()-start)*1000)

def record(label,actor,path,result,expected=200,predicate=lambda x:True):
    code,data,ms=result
    try:passed=(code in expected if isinstance(expected,(tuple,list)) else code==expected) and bool(predicate(data))
    except Exception:passed=False
    row={'test':label,'actor':actor,'endpoint':path,'expected':expected,'actual':code,'pass':passed,'ms':ms,'response':data};rows.append(row)
    (root/'results.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2));print(('PASS' if passed else 'FAIL'),label,code,ms,'ms',flush=True)
    if not passed:raise RuntimeError(f'{label}: {data}')
    return data

def check(label,actor,path,body=None,expected=200,predicate=lambda x:True):return record(label,actor,path,request(actor,path,body),expected,predicate)
def local_check(label,predicate,data):return record(label,'analysis','invariant',(200,data,0),200,predicate)
def op():return '0x'+uuid.uuid4().hex+uuid.uuid4().hex

def run():
    status=check('Seven V4 contracts','lucia','identity/status',predicate=lambda d:d.get('schemaVersion')==4 and d.get('chainId') in (31347,31348) and {'IdentityGovernance','MedicalRecords','PharmaSafety','Appointments','CareExchange','ReferralRegistry','AuditRegistry'}<=set(d['contracts']))
    for user in ['garcia','lopez','martin','ruiz','farmacia','farmacia2']:
        check('Grant '+user,'lucia','identity/grant',{'professional':user,'days':30})
    def rx(quantity):
        doc=check('New synthetic treatment','garcia','clinical/records',{'patient':'lucia','kind':'treatment','data':{'type':'medication','product':'MED-D','instructions':'Synthetic V4 test only','startAt':now-60,'intervalHours':24,'doses':3}})
        check('Issue prescription with shared balance','garcia','clinical/prescriptions',{'treatment':doc['id'],'quantity':quantity,'expires':now+30*86400})
        return doc['id']
    prescription=rx(6)
    parent=check('Register root lot','fabricante','pharmacy/lots',{'product':'MED-D','expiry':now+180*86400,'units':10})['id']
    n=check('Split lot for pharmacy North','fabricante','pharmacy/split',{'lot':parent,'units':5})['id']
    check('Reject over-allocation','fabricante','pharmacy/split',{'lot':parent,'units':6},409)
    s=check('Split lot for pharmacy South','fabricante','pharmacy/split',{'lot':parent,'units':5})['id']
    for lot,who in [(n,'farmacia'),(s,'farmacia2')]:
        check('Propose custody to '+who,'fabricante','pharmacy/transfer',{'lot':lot,'to':who})
        check('Accept custody '+who,who,'pharmacy/accept',{'lot':lot})
    # Both prechecks must succeed. On the real network the API may reject before submission;
    # direct Solidity tests additionally bypass HTTP prechecks and race the state transitions.
    b1={'patient':'lucia','lot':n,'treatment':prescription,'quantity':4,'operation':op()}
    b2={'patient':'lucia','lot':s,'treatment':prescription,'quantity':4,'operation':op()}
    check('North initial safety','farmacia','pharmacy/check',b1,predicate=lambda d:d['ok'])
    check('South initial safety','farmacia2','pharmacy/check',b2,predicate=lambda d:d['ok'])
    with ThreadPoolExecutor(max_workers=2) as executor:
        first=executor.submit(request,'farmacia','pharmacy/dispense',b1);second=executor.submit(request,'farmacia2','pharmacy/dispense',b2)
        r1,r2=first.result(),second.result()
    record('Concurrent North','farmacia','pharmacy/dispense',r1,(200,409));record('Concurrent South','farmacia2','pharmacy/dispense',r2,(200,409))
    local_check('Exactly one concurrent dispense succeeds',lambda d:sorted(d['codes'])==[200,409],{'codes':[r1[0],r2[0]]})
    winner,loser,win,lose=('farmacia','farmacia2',b1,b2) if r1[0]==200 else ('farmacia2','farmacia',b2,b1)
    def balance(v):return lambda d:any(x['id']==prescription and x['remaining']==v for x in d)
    check('Balance after contention is 2','lucia','clinical/prescriptions',predicate=balance(2))
    check('Winning operation confirmed',winner,'pharmacy/dispensation-status?id='+win['operation'],predicate=lambda d:d['state']=='confirmed')
    check('Reject duplicate operation',winner,'pharmacy/dispense',{**win,'quantity':1},409)
    check('Consume remaining two units',loser,'pharmacy/dispense',{**lose,'quantity':2,'operation':op()})
    check('Shared balance is exhausted','lucia','clinical/prescriptions',predicate=balance(0))
    def stock(d):
        ls={x['id']:x for x in d};return ls[parent]['units']+ls[n]['units']+ls[s]['units']==4 and ls[n]['root']==ls[s]['root']==parent
    check('Stock invariant: 10 - 6 = 4','autoridad','pharmacy/lots',predicate=stock)
    check('Prescription information inaccessible to other patient','carlos','clinical/prescriptions?patient=lucia',expected=403)
    fresh=rx(2)
    check('Recall root by authority','autoridad','pharmacy/status',{'lot':parent,'state':3})
    check('Both child lots inherit recall','autoridad','pharmacy/lots',predicate=lambda d:all(any(x['id']==i and x['state']=='recalled' for x in d) for i in [parent,n,s]))
    check('Recall blocks new valid prescription',loser,'pharmacy/dispense',{'patient':'lucia','lot':lose['lot'],'treatment':fresh,'quantity':1,'operation':op()},409)
    check('Root event visible in child history',loser,'pharmacy/lot-history?id='+lose['lot'],predicate=lambda d:d['root']==parent and any(x['event']=='LotStatusChanged' for x in d['events']))
    check('Patient receives affected lot alerts','lucia','alerts/alerts',predicate=lambda d:any(x.get('lot') in (n,s) and x['type']=='pharmacy' for x in d))
    check('Confirm intake once','lucia','clinical/intake',{'treatment':prescription,'index':0})
    check('Reject repeated intake','lucia','clinical/intake',{'treatment':prescription,'index':0},409)
    doc=check('Create referral document','garcia','clinical/records',{'patient':'lucia','kind':'report','data':{'title':'Synthetic referral '+uuid.uuid4().hex[:8],'notes':'No real clinical data'}})['id']
    check('Refuse same organization','garcia','clinical/referrals',{'record':doc,'recipient':'ruiz'},409)
    ref=check('Request cross-center referral','garcia','clinical/referrals',{'record':doc,'recipient':'lopez'})['id']
    check('Refuse unrelated recipient','martin','clinical/referrals/respond',{'id':ref,'accept':True},409)
    check('Accept referral','lopez','clinical/referrals/respond',{'id':ref,'accept':True})
    check('Join destination waitlist','lopez','clinical/referrals/waitlist',{'id':ref})
    date=(dt.datetime.now(dt.timezone.utc)+dt.timedelta(days=7+now%40)).date().isoformat()
    ap=check('Book selected receiving doctor','lucia','scheduling/book',{'date':date,'specialty':'general','doctor':'lopez'},predicate=lambda d:d['doctor']=='lopez')['id']
    check('Link correct appointment','lucia','clinical/referrals/link',{'id':ref,'appointment':ap})
    check('Prevent premature completion','lopez','clinical/referrals/complete',{'id':ref},409)
    check('Cancel appointment','lucia','scheduling/cancel',{'id':ap})
    check('Reopen referral waiting list','lucia','clinical/referrals/reopen',{'id':ref})
    check('Patient sees waiting referral','lucia','clinical/referrals',predicate=lambda d:any(x['id']==ref and x['state']=='waiting' for x in d))
    check('Unrelated patient does not see referral','carlos','clinical/referrals',predicate=lambda d:not any(x['id']==ref for x in d))
    check('Cancel referral','lucia','clinical/referrals/cancel',{'id':ref})
    check('Authorized document access creates audit evidence','lopez','clinical/document?id='+doc,predicate=lambda d:d['id']==doc)
    aud=check('Read own audit events','lopez','clinical/audit',predicate=lambda d:d['pending']>0 and any(x['record']==doc for x in d['events']))
    event=next(x['id'] for x in aud['events'] if x['record']==doc and x['reader']=='lopez')
    for _ in range(5):
        check('Anchor audit batch','lopez','clinical/audit/anchor',{},predicate=lambda d:d['count']>0 and bool(d['root']))
        after=check('Read confirmed audit batches','lopez','clinical/audit')
        row=next((x for x in after['events'] if x['id']==event and x['anchored']),None)
        if row:break
    else:raise RuntimeError('Target audit event not anchored after five batches')
    seq=row['anchor']['sequence'];path=f'clinical/audit/proof?writer=lopez&sequence={seq}&event={event}'
    check('Patient verifies own access event via Solidity','lucia',path,predicate=lambda d:d['verified'] and d['event']['record']==doc)
    check('Other patient denied audit proof','carlos',path,expected=403)
    state=check('Read consent epoch','lucia','identity/consent-state')
    check('One transaction revokes all consent','lucia','identity/revoke-all',{})
    check('Epoch increased','lucia','identity/consent-state',predicate=lambda d:d['epoch']==state['epoch']+1)
    check('All permissions invalidated','lucia','identity/permissions',predicate=lambda d:all(not x['active'] for x in d))
    check('Doctor denied after global revoke','garcia','clinical/document?id='+doc,expected=403)
    check('Pharmacy denied after global revoke','farmacia','pharmacy/prescriptions?patient=lucia',expected=403)
    check('Regrant only one doctor','lucia','identity/grant',{'professional':'garcia','days':30})
    check('Regranted doctor reads document','garcia','clinical/document?id='+doc)
    check('Other doctor still denied','lopez','clinical/document?id='+doc,expected=403)
    check('Patient cannot inspect another user receipt','lucia','identity/explorer/transaction?hash='+ (r1[1] if r1[0]==200 else r2[1])['tx'],expected=403)
    check('Auditor sees block receipts','admin','identity/explorer/blocks?limit=5',predicate=lambda d:len(d['blocks'])>0)
    check('Storage technical counters','admin','clinical/storage-health',predicate=lambda d:d['confirmed']>0 and d['conflict']==0)
    (root/'scenario.json').write_text(json.dumps({'chainId':status['chainId'],'contracts':status['contracts'],'prescription':prescription,'rootLot':parent,'childLots':[n,s],'referral':ref,'document':doc,'auditEvent':event},indent=2))

try:
    run();ok=True
finally:
    (root/'summary.json').write_text(json.dumps({'complete':ok,'total':len(rows),'passed':sum(x['pass'] for x in rows),'results':rows},ensure_ascii=False,indent=2))
    with (root/'summary.csv').open('w',newline='',encoding='utf-8') as f:
        w=csv.writer(f);w.writerow(['test','actor','expected','actual','pass','ms','gas','tx']);w.writerows([[x['test'],x['actor'],x['expected'],x['actual'],x['pass'],x['ms'],x['response'].get('gas','') if isinstance(x['response'],dict) else '',x['response'].get('tx','') if isinstance(x['response'],dict) else ''] for x in rows])
    print('Evidence:',root,'complete:',ok,flush=True)
