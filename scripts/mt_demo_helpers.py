import argparse, json, os, re, time, subprocess, shutil, logging, unicodedata, tempfile
from pathlib import Path
from urllib.parse import urlparse
from playwright.sync_api import sync_playwright

SCENES=[
('overview','ana','Network and smart contracts','The dashboard displays the live Ethereum network and deployed smart contracts.'),
('permissions','ana','Patient access control','Patients control which healthcare professionals can access their clinical information.'),
('history','ana','Clinical records and integrity','Clinical documents can be retrieved and checked against their blockchain integrity evidence.'),
('write','garcia','Encrypted clinical document','A clinician prepares a synthetic report. Clinical content is encrypted and stored off-chain.'),
('review','garcia','Independent clinical review','Independent reviewers help coordinate clinical decisions across healthcare organisations.'),
('lots','farmacia','Pharmaceutical traceability','The pharmacy monitors medicine batches, custody and their safety status.'),
('dispensations','farmacia','Medication safety','Dispensing workflows check prescriptions, allergies and batch restrictions.'),
('appointments','ana','Appointment coordination','The patient portal supports appointment scheduling and workload coordination.'),
('treatments','ana','Treatment tracking','Treatment schedules and dose confirmations support patient follow-up.'),
('alerts','ana','Personalised alerts','The patient can consult reminders and alerts, including medicine safety notifications.'),
('exchange','garcia','Inter-hospital exchange','Healthcare organisations can coordinate authorised requests and document exchange.'),
('governance','garcia','Institutional governance','Shared smart-contract rules support institutional proposals and voting.')]
LABELS={'overview':['dashboard','overview','resumen','inicio','panel','vision general'],'permissions':['permissions','permisos','autorizaciones'],'history':['history','historial','expediente','historia clinica'],'write':['create document','new document','crear documento','nuevo documento','emitir documento','registrar documento','crear documento cifrado','emitir prueba','registrar resultado','resultados','documentos','nuevo informe','registro clinico','emision clinica'],'review':['reviews','review','revision','revisiones','consenso clinico','revision clinica','revision de documentos','validacion clinica','revisar documentos'],'lots':['lots','batches','lotes','farmacia','lotes de medicamentos','gestion de lotes','custodia','inventario','seguridad farmaceutica','retirada de lotes'],'dispensations':['dispensations','dispensar','dispensaciones','dispensacion','comprobar y dispensar','seguridad del medicamento','comprobar seguridad'],'appointments':['appointments','citas','agenda'],'treatments':['treatments','tratamientos','pautas','medication'],'alerts':['alerts','alertas','recordatorios'],'exchange':['exchange','intercambio','interhospitalario'],'governance':['governance','gobernanza','organizaciones']}
ALIASES={'review':['reviews','clinical-review'],'treatments':['therapy','medications','doses','plans'],'exchange':['care-exchange','exchanges'],'write':['records','new-record','document','documents','clinical-write','create-record'], 'lots':['batches','stock','inventory','pharmacy','lot-management'], 'dispensations':['dispense','dispensation','medication-safety','safety'], 'overview':['home','dashboard'], 'history':['clinical-history','medical-records'], 'governance':['organizations']}
def norm(s): return ''.join(c for c in unicodedata.normalize('NFD',str(s).lower()) if unicodedata.category(c)!='Mn').strip()
def credentials(path):
    obj=json.loads(path.read_text(encoding='utf-8-sig')); result={}
    def walk(v,key=''):
        if isinstance(v,dict):
            user=next((v[k] for k in ('username','user','actor','id','login') if isinstance(v.get(k),str)),key)
            pw=next((v[k] for k in ('password','pass','secret') if isinstance(v.get(k),str)),None)
            if user and pw: result[user.lower()]=pw
            for k,x in v.items():
                if isinstance(x,str) and k.lower() in ('ana','garcia','farmacia','lopez','martin','carlos','admin','laboratorio','authority','autoridad'): result[k.lower()]=x
                elif isinstance(x,(dict,list)): walk(x,k)
        elif isinstance(v,list):
            for x in v: walk(x,key)
    walk(obj); return result

def first(page, selectors):
    for s in selectors:
        try:
            for loc in page.locator(s).all():
                if loc.is_visible(): return loc
        except Exception: pass
    return None

def install_overlay(page):
    page.evaluate('''() => {if(document.querySelector('#mt-demo-cursor'))return; const e=document.createElement('div');e.id='mt-demo-cursor';e.style.cssText='position:fixed;left:50%;top:50%;width:26px;height:26px;border:3px solid #ffc247;border-radius:50%;background:#ffc24733;box-shadow:0 0 0 4px #18283a88;transform:translate(-50%,-50%);pointer-events:none;z-index:2147483647;transition:left .12s,top .12s';document.body.append(e);const b=document.createElement('div');b.id='mt-demo-title';b.style.cssText='position:fixed;right:18px;top:14px;max-width:65%;background:#102438ee;color:white;padding:12px 19px;font:600 19px Arial;border-radius:8px;pointer-events:none;z-index:2147483646';document.body.append(b);}''')
def move(page,loc,physical=True):
    loc.scroll_into_view_if_needed(timeout=2500); b=loc.bounding_box();
    if not b: raise RuntimeError('Element not visible')
    x=b['x']+b['width']/2; y=b['y']+b['height']/2
    install_overlay(page)
    page.evaluate('([x,y])=>{let e=document.querySelector("#mt-demo-cursor");e.style.left=x+"px";e.style.top=y+"px"}',[x,y]); page.mouse.move(x,y,steps=12)
    if physical and os.name=='nt':
        try:
            import pyautogui
            d=page.evaluate('()=>({x:screenX+(outerWidth-innerWidth)/2,y:screenY+outerHeight-innerHeight,w:innerWidth,h:innerHeight,r:devicePixelRatio})')
            sx,sy=pyautogui.size(); xx=round((d['x']+x)*d['r']); yy=round((d['y']+y)*d['r'])
            if 0<xx<sx-1 and 0<yy<sy-1: pyautogui.moveTo(xx,yy,duration=.18)
        except Exception: pass
    page.wait_for_timeout(160)
def click(page,loc): move(page,loc); loc.click(timeout=3500); page.wait_for_timeout(650)
def login(page,actor,creds):
    # Exact V4 frontend IDs; wait for logout and asynchronous login to complete.
    if page.locator('#logout').is_visible():
        page.locator('#logout').click();page.locator('#login-panel').wait_for(state='visible',timeout=20000)
    if actor not in creds:raise RuntimeError('Missing local password for '+actor)
    page.locator('#login-form input[name=username]').fill(actor)
    page.locator('#login-form input[name=password]').fill(creds[actor])
    page.locator('#login-form button').click()
    page.locator('#logout').wait_for(state='visible',timeout=25000)
    page.locator('#profile-card .profile').wait_for(state='visible',timeout=25000)
    page.locator('#content .card').first.wait_for(state='visible',timeout=25000)

def nav(page,view):
    loc=page.locator(f'#nav button[data-tab="{view}"]')
    if not loc.count() or not loc.is_visible():raise RuntimeError('Navigation not available for current role: '+view)
    click(page,loc)
    page.locator(f'#nav button[data-tab="{view}"][aria-current="page"]').wait_for(timeout=10000)
    page.wait_for_function("()=>{const c=document.querySelector('#content');return c&&!c.textContent.includes('Consultando la red…')}",timeout=30000)
    if page.locator('#content h2').filter(has_text='No se pudo completar la consulta').count():raise RuntimeError('API view returned an error')

def operate(page,view,submit,folder=None,prefix='',scenario=None):
    def save(name):
        if folder:
            page.wait_for_timeout(500);page.screenshot(path=str(folder/(prefix+'_'+name+'.png')),full_page=True)
    def read(sel,name):
        loc=first(page,[sel]);
        if loc:click(page,loc);page.wait_for_timeout(1200);save(name)
    save('initial')
    if view=='history':
        read('#load-history','history');read('button.doc','document');read('button.verify','integrity')
    if view=='database':read('#load-index','index');read('button.verify','integrity')
    if view=='lots':
        loc=first(page,['#lot-history select[name=lot]'])
        if loc and loc.locator('option').count() and loc.input_value():read('#lot-history button','custody_events')
    if view=='prescriptions':read('#rx-load','prescriptions')
    if view=='audit':read('.audit-proof','merkle_proof')
    if view=='exchanges':read('.exchange-proof','exchange_proof')
    if view=='review' and scenario and scenario.get('result'):
        field=page.locator('#show-review input[name=id]');move(page,field);field.fill(scenario['result']);read('#show-review button','consensus')
    if view=='write':
        form=page.locator('#write-form')
        for name,val in [('title','Synthetic follow-up report'),('summary','Routine follow-up; synthetic demonstration only.'),('content','Synthetic academic clinical report.')]:
            loc=first(form,[f'[name={name}]'])
            if loc:move(page,loc);loc.fill('');loc.press_sequentially(val,delay=32)
        loc=first(form,['textarea'])
        if loc and not loc.input_value():move(page,loc);loc.press_sequentially('Synthetic academic clinical report.',delay=30)
        save('prepared_form_not_submitted')
    page.evaluate('()=>window.scrollBy({top:240,behavior:"smooth"})');page.wait_for_timeout(800)
    save('final')

def ff(cmd): subprocess.run(cmd,check=True,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
def stamp(sec):
    ms=round(sec*1000);return f'{ms//3600000:02}:{ms//60000%60:02}:{ms//1000%60:02},{ms%1000:03}'


def inspect_ui(page):
    # Only navigation metadata. No passwords, tokens, form values or clinical content.
    return page.evaluate("""()=>({loginVisible:[...document.querySelectorAll('input[type=password]')].some(e=>e.getClientRects().length), navigation:[...document.querySelectorAll('nav button,nav a,aside button,aside a,[data-view],[data-tab],[data-page],[data-route],[role=tab],.sidebar button,.menu button')].filter(e=>e.getClientRects().length).slice(0,80).map(e=>({text:(e.innerText||'').trim().slice(0,90),id:e.id,view:e.getAttribute('data-view'),tab:e.getAttribute('data-tab'),page:e.getAttribute('data-page'),route:e.getAttribute('data-route')})), loginOptions:[...document.querySelectorAll('header select option,#actor option,#identity option,form:has(input[type=password]) select option')].map(e=>({value:e.value,label:e.textContent.trim().slice(0,80)}))})""")
