"""MediTrust synthetic lab: live English subtitles, real screen clips, existing tests."""
import argparse, json, os, re, shutil, socket, subprocess, time, sys
from pathlib import Path
from urllib.parse import urlparse
from playwright.sync_api import sync_playwright
import mt_demo_helpers as h
import mt_evidence as evidence

SCENES = [('overview', 'ana', 'Network', 'Inspect the Ethereum network and deployed smart contracts.'), ('network', 'ana', 'QBFT validators', 'Inspect validator availability and block agreement.'), ('explorer', 'ana', 'Block explorer', 'Inspect blocks and transactions.'), ('permissions', 'ana', 'Patient access', 'Patients control access to clinical information.'), ('history', 'ana', 'Clinical history', 'Inspect the authorised clinical history and integrity evidence.'), ('database', 'ana', 'Encrypted record index', 'Inspect document references and IPFS evidence.'), ('audit', 'ana', 'Audit', 'Inspect cryptographic audit evidence.'), ('write', 'garcia', 'Doctor', 'Prepare a synthetic clinical report.'), ('write', 'lab', 'Laboratory', 'Inspect the medical result registration form.'), ('review', 'lopez', 'Independent reviewer', 'Inspect the clinical review workflow.'), ('review', 'martin', 'Independent reviewer', 'Inspect independent review across institutions.'), ('lots', 'fabricante', 'Manufacturer', 'Inspect medicine batches and custody transfers.'), ('lots', 'farmacia', 'Pharmacy North', 'Inspect inventory and batch history.'), ('dispensations', 'farmacia', 'Medicine safety', 'Inspect dispensing and safety checks.'), ('prescriptions', 'farmacia2', 'Pharmacy South', 'Inspect shared electronic prescriptions.'), ('lots', 'autoridad', 'Health authority', 'Inspect batch recall controls.'), ('history', 'carlos', 'Second patient', 'Inspect the second patient’s own records.'), ('overview', 'lucia', 'Third patient', 'Inspect the third patient workspace.'), ('appointments', 'ana', 'Appointments', 'Inspect appointment scheduling.'), ('calendar', 'ana', 'Calendar', 'Inspect healthcare activity and reminders.'), ('treatments', 'ana', 'Treatment tracking', 'Inspect treatment schedules and dose confirmation.'), ('alerts', 'ana', 'Patient alerts', 'Inspect personalised safety alerts.'), ('exchanges', 'garcia', 'Care exchange', 'Inspect authorised inter-hospital exchange.'), ('referrals', 'ruiz', 'Specialist referral', 'Inspect referrals between healthcare professionals.'), ('prescriptions', 'garcia', 'Electronic prescriptions', 'Inspect shared prescriptions and remaining balances.'), ('governance', 'admin', 'Governance', 'Inspect institutional proposals and shared rules.')]
ALIASES={'laboratorio':['laboratorio','lab','laboratory','laboratory1','lab1'],'fabricante':['fabricante','manufacturer','manufacturer1'],'autoridad':['autoridad','authority','health-authority','health_authority','regulator','aemps'],'farmacia':['farmacia','pharmacy','pharmacy1','farmacia1','pharma'],'garcia':['garcia','doctor1'],'lopez':['lopez','doctor2'],'martin':['martin','doctor3']}
FLAGS=getattr(subprocess,'CREATE_NO_WINDOW',0)

def credentials(path):
    obj=json.loads(path.read_text(encoding='utf-8-sig')); out=h.credentials(path); out.update({k:v for k,v in obj.items() if isinstance(v,str)})
    def walk(v):
        if isinstance(v,dict):
            for k,x in v.items():
                if isinstance(x,str) and k.lower() in {a for xs in ALIASES.values() for a in xs}|{'ana','carlos','admin'}: out[k.lower()]=x
                elif isinstance(x,(list,dict)): walk(x)
        elif isinstance(v,list):
            for x in v: walk(x)
    walk(obj); return out

def banner(page,title,caption):
    h.install_overlay(page)
    page.evaluate('''([title,caption])=>{document.querySelector('#mt-demo-title').textContent=title;let b=document.querySelector('#mt-subtitle');if(!b){b=document.createElement('div');b.id='mt-subtitle';b.style.cssText='position:fixed;bottom:22px;left:8%;width:84%;box-sizing:border-box;padding:14px 22px;background:#071321ee;color:white;border:1px solid #65d8cb;border-radius:10px;font:600 23px/1.35 Arial;text-align:center;pointer-events:none;z-index:2147483647';document.body.append(b)}b.textContent=caption;}''',[title,caption])

def edge_path():
    for key in ('ProgramFiles(x86)','ProgramFiles','LOCALAPPDATA'):
        p=Path(os.environ.get(key,''))/'Microsoft/Edge/Application/msedge.exe'
        if p.is_file(): return str(p)
    raise RuntimeError('Microsoft Edge not found')

def run_tests(root,out,url,skip):
    if skip:return [{'suite':'Existing tests','status':'SKIPPED','reason':'--skip-tests'}]
    wslroot='/mnt/'+root.drive[0].lower()+'/'+root.as_posix().split(':/',1)[1]
    wsl=['wsl.exe','-d','Ubuntu','--cd',wslroot]
    base=str(out.relative_to(root)).replace('\\','/')+'/tests'
    results=[]
    def run(label,cmd):
        log=out/'tests'/(label.replace(' ','_')+'.log');print('Running',label,flush=True)
        try:
            with log.open('wb') as stream: rc=subprocess.run(wsl+cmd,stdout=stream,stderr=subprocess.STDOUT,timeout=1800,creationflags=FLAGS).returncode
            row={'suite':label,'status':'EXIT 0' if rc==0 else 'FAIL','exit_code':rc,'log':log.name}
        except (OSError,subprocess.SubprocessError) as exc:row={'suite':label,'status':'ERROR','reason':type(exc).__name__}
        results.append(row);evidence.write_json(out/'test_results.json',results)
    dc=['docker','compose','-p','meditrust-consortium-qbft','-f','docker-compose.qbft.yml']
    run('Containers',dc+['ps','-a'])
    run('Unit and contract tests',dc+['exec','-T','clinical','sh','-c','node --test --test-concurrency=1 tests/*.test.mjs'])
    def suite(label,name,folder,extra=()):run(label,['python3','-u','scripts/'+name,'--url',url,'--output',base+'/'+folder,*extra])
    suite('Core scenario','demo.py','core')
    scenarios=list((out/'tests'/'core').glob('demo_*/scenario.json'))
    suite('Authentication','check_auth.py','auth')
    if scenarios:
        sc=str(scenarios[-1].relative_to(root)).replace('\\','/')
        suite('IPFS extension','check_extension.py','ipfs',['--scenario',sc,'--mode','qbft'])
        suite('Professional workflow','check_professional.py','professional',['--scenario',sc])
    else:
        results.extend([{'suite':n,'status':'SKIPPED','reason':'No completed core scenario'} for n in ('IPFS extension','Professional workflow')])
    suite('Advanced consortium','check_consortium.py','advanced')
    suite('QBFT verification','check_qbft.py','qbft')
    return results

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--url',default='http://127.0.0.1:8083');ap.add_argument('--skip-tests',action='store_true'); a=ap.parse_args()
    if os.name!='nt' or urlparse(a.url).hostname not in ('localhost','127.0.0.1'): raise SystemExit('Run from Windows against the local synthetic lab only.')
    import pyautogui as mouse
    import ctypes
    ctypes.windll.user32.SetProcessDPIAware()
    root=Path.cwd();out=root/'evidencias/demo_full_en'/time.strftime('%Y%m%d_%H%M%S');out.mkdir(parents=True);(out/'tests').mkdir();(out/'captures').mkdir();(out/'clips').mkdir()
    ff=shutil.which('ffmpeg'); probe=shutil.which('ffprobe');
    if not ff or not probe: raise SystemExit('FFmpeg and FFprobe required')
    creds=credentials(root/'.auth/passwords.json');
    if not creds: raise SystemExit('No supported local test credentials found')
    results=run_tests(root,out,a.url,a.skip_tests);(out/'test_results.json').write_text(json.dumps(results,indent=2),encoding='utf-8')
    # A dedicated persistent Edge profile; no browser.close() or context.close().
    with socket.socket() as sock: sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
    profile=Path(os.environ['LOCALAPPDATA'])/'MediTrustDemo'/str(port)
    subprocess.Popen([edge_path(),f'--user-data-dir={profile}',f'--remote-debugging-port={port}','--remote-debugging-address=127.0.0.1','--no-first-run','--no-default-browser-check','--disable-background-networking','--disable-sync','--disable-features=Translate,msEdgeSidebarV2','--kiosk','about:blank'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    events=[];clips=[]; actor_now=None
    def record(page,i,title,caption,action):
        banner(page,title,caption); page.bring_to_front();page.wait_for_timeout(450)
        raw=out/'clips'/f'{i:02}.mkv'; w,hh=mouse.size();
        # Capture primary monitor only; verify fullscreen before recording (no misplaced physical clicks).
        d=page.evaluate('()=>({w:innerWidth,h:innerHeight,x:screenX,y:screenY,r:devicePixelRatio})')
        if abs(d['w']*d['r']-w)>40 or abs(d['h']*d['r']-hh)>40 or abs(d['x'])>20 or abs(d['y'])>20:
            # Browser-only fallback: capture genuine browser frames, without exposing other windows.
            frames=out/'clips'/f'frames_{i:02}';frames.mkdir(exist_ok=True)
            original=h.move; count=0
            def snapshot():
                nonlocal count
                page.screenshot(path=str(frames/f'{count:05}.png'));count+=1
            def tracked(p,loc,physical=True):
                original(p,loc,False);snapshot()
            h.move=tracked
            try:
                snapshot();action();banner(page,title,caption);snapshot();page.wait_for_timeout(600);snapshot()
            finally: h.move=original
            page.screenshot(path=str(out/'captures'/f'{i:02}.png'))
            h.ff([ff,'-y','-framerate','1','-i',str(frames/'%05d.png'),'-vf','scale=1280:720:force_original_aspect_ratio=decrease,pad=1280:720:(ow-iw)/2:(oh-ih)/2,fps=25','-c:v','libx264','-pix_fmt','yuv420p',str(raw)])
            clips.append((raw,float(count),caption));events.append({'view':title,'status':'BROWSER FRAME FALLBACK'});return
        with (out/'clips'/f'{i:02}.log').open('wb') as log:
            proc=subprocess.Popen([ff,'-y','-f','gdigrab','-framerate','25','-draw_mouse','1','-video_size',f'{w}x{hh}','-i','desktop','-vf','scale=1280:720:force_original_aspect_ratio=decrease,pad=1280:720:(ow-iw)/2:(oh-ih)/2','-c:v','libx264','-preset','ultrafast','-pix_fmt','yuv420p',str(raw)],stdin=subprocess.PIPE,stdout=log,stderr=log,creationflags=FLAGS)
            try:
                page.wait_for_timeout(700); action(); banner(page,title,caption);page.wait_for_timeout(1500);page.screenshot(path=str(out/'captures'/f'{i:02}.png'))
            finally:
                if proc.poll() is None: proc.communicate(b'q\n',timeout=30)
        if proc.returncode!=0: raise RuntimeError('Screen capture failed')
        dur=float(subprocess.check_output([probe,'-v','error','-show_entries','format=duration','-of','default=nw=1:nk=1',str(raw)],creationflags=FLAGS))
        clips.append((raw,dur,caption))
    with sync_playwright() as pw:
        for attempt in range(30):
            try: browser=pw.chromium.connect_over_cdp(f'http://127.0.0.1:{port}',timeout=1500);break
            except Exception: time.sleep(1)
        else: raise RuntimeError('Could not connect to Edge')
        context=browser.contexts[0];
        # Block external HTTP requests from the controlled browser.
        origin=urlparse(a.url)
        def local_only(route):
            u=urlparse(route.request.url)
            if u.scheme in ('data','blob','about') or (u.scheme==origin.scheme and u.hostname==origin.hostname and u.port==origin.port): route.continue_()
            else: route.abort()
        context.route('**/*',local_only)
        if hasattr(context,'route_web_socket'):
            def local_ws(ws):
                u=urlparse(ws.url)
                if u.hostname==origin.hostname and u.port==origin.port: ws.connect_to_server()
                else: ws.close()
            context.route_web_socket('**/*',local_ws)
        page=context.pages[0];page.set_default_timeout(4000);page.goto(a.url,wait_until='domcontentloaded');page.bring_to_front()
        for i,(view,role,title,caption) in enumerate(SCENES,1):
            actor=next((x for x in ALIASES.get(role,[role]) if x in creds),role)
            try:
                if actor_now!=actor:
                    actor_now=None; h.login(page,actor,creds);actor_now=actor
                # Explicit fullscreen using CDP, same tab throughout.
                cdp=context.new_cdp_session(page);win=cdp.send('Browser.getWindowForTarget')['windowId'];cdp.send('Browser.setWindowBounds',{'windowId':win,'bounds':{'windowState':'normal'}});cdp.send('Browser.setWindowBounds',{'windowId':win,'bounds':{'left':0,'top':0,'width':1200,'height':700}});cdp.send('Browser.setWindowBounds',{'windowId':win,'bounds':{'windowState':'fullscreen'}});cdp.detach();page.wait_for_timeout(700)
                def action():
                    h.nav(page,view);banner(page,title,caption);h.operate(page,view,False, out/'captures', f'{i:02}_{view}_{actor}', next((json.loads(x.read_text(encoding='utf-8')) for x in (out/'tests'/'core').glob('demo_*/scenario.json')),{}))
                record(page,i,title+' | '+actor,caption,action)
                events.append({'view':view,'actor':actor,'status':'CAPTURED'})
                page.evaluate('()=>{for(const id of ["mt-subtitle","mt-demo-title","mt-demo-cursor"])document.getElementById(id)?.remove()}')
                page.screenshot(path=str(out/'captures'/f'{i:02}_{view}_{actor}_clean.png'),full_page=True)
            except Exception as exc:
                events.append({'view':view,'actor':actor,'status':'SKIPPED','reason':str(exc) if isinstance(exc,RuntimeError) else type(exc).__name__});print('Skipped',view,actor,events[-1]['reason'],flush=True)
                try:
                    diagnostic=h.inspect_ui(page); diagnostic.update({'view':view,'actor':actor,'reason':events[-1]['reason']}); (out/'tests'/f'ui_{i:02}_{view}.json').write_text(json.dumps(diagnostic,ensure_ascii=False,indent=2),encoding='utf-8')
                except Exception: pass
                actor_now=None
            (out/'events.json').write_text(json.dumps(events,indent=2),encoding='utf-8')
        if clips:
            def show_results():
                page.evaluate('''rows=>{let e=document.createElement('div');e.id='mt-results';e.style.cssText='position:fixed;inset:12% 12% 20%;background:#102438;color:white;padding:36px;font:24px Arial;z-index:2147483645;border-radius:16px';let h=document.createElement('h2');h.textContent='Live test execution';e.append(h);for(let r of rows){let p=document.createElement('p');p.textContent=r.suite+' — '+r.status;e.append(p)}document.body.append(e)}''',results)
            try: record(page,99,'Validation evidence','These are the actual exit statuses of the executed test suites.',show_results)
            except Exception: pass
            page.evaluate('()=>{for(const id of ["mt-results","mt-subtitle","mt-demo-title","mt-demo-cursor"])document.getElementById(id)?.remove()}')
        try:
            figure_page=context.new_page(); evidence.build(root,out,figure_page); figure_page.close(); page.bring_to_front()
        except Exception as exc:
            print('Figure export:',type(exc).__name__,flush=True); evidence.build(root,out)
        # Disconnect Playwright only; Edge remains running with last authenticated session.
    if not clips: raise SystemExit('No successful scenes; see events.json')
    for duration,label in [(59,'60s'),(180,'180s'),(sum(x[1] for x in clips),'FULL')]:
        parts=[];subs=[];cursor=0;total=sum(x[1] for x in clips)
        for i,(raw,length,caption) in enumerate(clips):
            seconds=duration*length/total; frames=max(1,round(seconds*25));seconds=frames/25;part=out/'clips'/f'{label}_{i:02}.mp4'
            h.ff([ff,'-y','-i',str(raw),'-vf',f'setpts={seconds/length}*PTS,fps=25,tpad=stop_mode=clone:stop_duration=1','-frames:v',str(frames),'-an','-c:v','libx264','-preset','fast','-pix_fmt','yuv420p',str(part)])
            parts.append(part);subs.append(f'{i+1}\n{h.stamp(cursor)} --> {h.stamp(cursor+seconds)}\n{caption}\n');cursor+=seconds
        lst=out/'clips'/f'{label}.txt';lst.write_text('\n'.join("file '"+p.name+"'" for p in parts),encoding='utf-8')
        h.ff([ff,'-y','-f','concat','-safe','0','-i',str(lst),'-c','copy',str(out/f'MediTrust_EN_{label}.mp4')]);(out/f'subtitles_{label}_en.srt').write_text('\n'.join(subs),encoding='utf-8')
        for p in parts:p.unlink()
    print(out)
if __name__=='__main__':main()
