import {createAuth} from './auth.mjs';
import http from 'node:http';
import fs from 'node:fs/promises';
import { JsonRpcProvider, Contract } from 'ethers';
import {ROLE, ORGS, CATALOG} from './actors.mjs';
import {db,persist,uploadEncrypted,readEncrypted,getEncrypted,verifyReplicas,repairReplicas} from './storage.mjs';
import {now,sha256,newId,ZERO,matchesAllergy,scheduleDoses,nextProvider,reminderState} from './rules.mjs';
const service=process.env.SERVICE||'identity';
const deployment=JSON.parse(await fs.readFile(process.env.DEPLOYMENT||'/shared/deployment.json','utf8'));
const provider = new JsonRpcProvider(
    process.env.RPC_URL || "http://chain:8545",
    undefined,
    {
        cacheTimeout: -1,
        pollingInterval: 1000,
        batchMaxCount: 1
    }
);
const actors=deployment.actors;
const byId=id=>actors.find(a=>a.id===id);
const byAddress=addr=>actors.find(a=>a.address.toLowerCase()===String(addr).toLowerCase());
const contract=Object.fromEntries(Object.entries(deployment.contracts).map(([name,c])=>[name,new Contract(c.address,c.abi,provider)]));
const I=contract.IdentityGovernance, M=contract.MedicalRecords, P=contract.PharmaSafety, A=contract.Appointments;
const INTERNAL=process.env.INTERNAL_KEY||'demo-internal-only';
const statusNames={1:'active',2:'blocked',3:'recalled',4:'expired',5:'empty'};
const reviewNames={0:'none',1:'pending',2:'approved',3:'discrepancy'};
const appointmentNames={1:'confirmed',2:'cancelled',3:'completed'};
const fail=(code,message)=>{let e=new Error(message);e.status=code;throw e;};
const requireThat=(ok,message,code=400)=>{if(!ok)fail(code,message);};
const int=(v,min,max)=>{const n=Number(v);requireThat(Number.isSafeInteger(n)&&n>=min&&n<=max,'Número fuera de rango');return n;};
const str=(v,max=400)=>{requireThat(typeof v==='string'&&v.trim().length>0&&v.length<=max,'Texto inválido');return v.trim();};
const bytes32=v=>{requireThat(typeof v==='string'&&/^0x[0-9a-f]{64}$/i.test(v),'Identificador inválido');return v;};
const publicActor=a=>({id:a.id,name:a.name,role:a.role,org:a.org,organization:ORGS[a.org],specialty:a.specialty,address:a.address});
const auth=service==='identity'?createAuth(JSON.parse(await fs.readFile('/auth/users.json','utf8'))):null;
const bearer=req=>(req.headers.authorization||'').replace(/^Bearer /,'');
async function getActor(req){const token=bearer(req);let id;if(auth)id=auth.resolve(token);else {try{id=(await callInternal('identity','/internal/session',{token})).id;}catch(e){if(e.status===401)fail(401,'Sesión inválida o caducada');fail(503,'Servicio de identidad no disponible');}}const a=byId(id);if(!a)fail(401,'Sesión inválida o caducada');requireThat(await I.isRole(a.address,ROLE[a.role]),'Identidad no habilitada',403);return a;}

async function allowed(a,...roles){requireThat(roles.includes(a.role)&&await I.isRole(a.address,ROLE[a.role]),'Rol no autorizado',403);}
function patient(id){const p=byId(id);requireThat(p?.role==='patient','Paciente inválido',404);return p;}
async function access(a,p,scope=1){requireThat(await I.hasAccess(p.address,a.address,scope),'Acceso no autorizado o caducado',403);}
async function tx(c,a,method,...args){const signer=await provider.getSigner(a.address);const sent=await c.connect(signer)[method](...args);const receipt=await sent.wait();return {tx:receipt.hash,block:receipt.blockNumber,gas:receipt.gasUsed.toString()};}
async function callInternal(host,pathname,body){const r=await fetch('http://'+host+':3000'+pathname,{method:'POST',headers:{'content-type':'application/json','x-internal-key':INTERNAL},body:JSON.stringify(body),signal:AbortSignal.timeout(60000)});const j=await r.json();if(!r.ok)fail(r.status,j.error||'Internal error');return j;}
function internal(req){requireThat(req.headers['x-internal-key']===INTERNAL,'Servicio interno',403);}
async function bodyOf(req){let chunks=[],size=0;for await(const chunk of req){size+=chunk.length;if(size>8*1024*1024)fail(413,'Documento demasiado grande');chunks.push(chunk);}try{return JSON.parse(Buffer.concat(chunks).toString()||'{}');}catch{fail(400,'JSON inválido');}}
async function chainRecord(id){return M.records(bytes32(id));}
async function getDoc(id){const entry=db.documents[id];if(!entry)fail(404,'Documento no encontrado');const on=await chainRecord(id);requireThat(on.author!== '0x0000000000000000000000000000000000000000'&&on.digest===entry.digest,'Registro no confirmado o integridad incorrecta',409);let value;try{value=await readEncrypted(entry,id);}catch{fail(503,'No se pudo recuperar y autenticar el documento cifrado');}return {id,cid:entry.cid,digest:entry.digest,author:byAddress(on.author)?.id||on.author,patient:byAddress(on.patient)?.id,previous:on.previous,created:Number(on.created),superseded:await M.superseded(id),...value};}
async function history(p){const ids=await M.getHistory(p.address);const out=[];for(const id of ids){try{out.push(await getDoc(id));}catch(e){if([404,409,503].includes(e.status))out.push({id,unavailable:true,reason:e.message});else throw e;}}return out;}
async function addDoc(a,p,kind,data,previous=ZERO){const id=newId();const entry=await uploadEncrypted(id,{kind,data});db.documents[id]=entry;await persist();const receipt=await tx(M,a,'registerRecord',id,p.address,entry.digest,previous);return {id,cid:entry.cid,digest:entry.digest,...receipt};}
async function authorizedDoc(a,id){const r=await chainRecord(id);const p=byAddress(r.patient);requireThat(p?.role==='patient','Documento inexistente',404);await access(a,p);return getDoc(id);}
async function patientData(p){const docs=await history(p);requireThat(!docs.some(d=>d.unavailable),'Historial incompleto: no se pueden comprobar los datos de seguridad',503);const active=docs.filter(d=>!d.superseded&&!d.unavailable);return {allergies:active.filter(d=>d.kind==='allergy').map(d=>({id:d.id,...d.data})),treatments:active.filter(d=>d.kind==='treatment').map(d=>({id:d.id,...d.data})),intakes:active.filter(d=>d.kind==='intake'||d.kind==='vaccination').map(d=>({id:d.id,...d.data})),docs};}
function validateTreatment(data){const type=str(data.type,20);requireThat(['medication','vaccine','other'].includes(type),'Tipo de tratamiento inválido');const product=type==='other'?str(data.product,80):str(data.product,30);if(type!=='other')requireThat(CATALOG.some(c=>c.id===product),'Producto desconocido');if(type==='vaccine')requireThat(product.startsWith('VAC-'),'Seleccione una vacuna');if(type==='medication')requireThat(product.startsWith('MED-'),'Seleccione un medicamento');const t={type,product,instructions:str(data.instructions||'Pauta ficticia de demostración',500),startAt:int(data.startAt,1,4102444800),intervalHours:int(data.intervalHours,1,8760),doses:int(data.doses,1,120),active:data.active!==false};scheduleDoses(t);return t;}
async function identityRoute(req,p,q,b,a){
 if(req.method==='GET'&&p==='/actors')return {actors:actors.map(publicActor),catalog:CATALOG,organizations:ORGS,warning:'Identidades ficticias con sesión temporal; no autenticación de producción'};
 if(req.method==='GET'&&p==='/status'){const [block,network,client]=await Promise.all([provider.getBlockNumber(),provider.getNetwork(),provider.send('web3_clientVersion',[])]);return {service,chainId:Number(network.chainId),block,contracts:Object.fromEntries(Object.entries(deployment.contracts).map(([k,v])=>[k,v.address])),client,consensus:'Red local de desarrollo (un nodo); quorum de aplicación en Solidity'};}
 if(req.method==='GET'&&p==='/permissions'){const pat=patient(q.get('patient')||a.id);requireThat(a.id===pat.id,'Solo titular',403);const rows=[];for(const x of actors.filter(x=>['doctor','lab','pharmacy'].includes(x.role))){const scope=x.role==='pharmacy'?2:1;rows.push({professional:x.id,scope,expires:Number(await I.permissions(pat.address,x.address,scope)),active:await I.hasAccess(pat.address,x.address,scope)});}return rows;}
 if(req.method==='POST'&&(p==='/grant'||p==='/revoke')){await allowed(a,'patient');const to=byId(b.professional);requireThat(to,'Profesional no encontrado');const scope=to.role==='pharmacy'?2:1;return p==='/grant'?tx(I,a,'grant',to.address,scope,now()+int(b.days??30,1,364)*86400):tx(I,a,'revoke',to.address,scope);}
 if(req.method==='POST'&&p==='/governance/propose'){await allowed(a,'doctor');const delegate=byId(b.delegate);requireThat(delegate,'Delegado inválido');const r=await tx(I,a,'proposeOrganization',int(b.org,8,100000),delegate.address);return {...r,proposal:Number(await I.proposalCount())};}
 if(req.method==='POST'&&p==='/governance/vote'){await allowed(a,'doctor');return tx(I,a,'voteOrganization',int(b.proposal,1,1000000));}
 if(req.method==='GET'&&p==='/governance'){const rows=[];for(let i=1,n=Number(await I.proposalCount());i<=n;i++){const x=await I.proposals(i);rows.push({id:i,org:Number(x.org),delegate:byAddress(x.delegate)?.id||x.delegate,approvals:Number(x.approvals),executed:x.executed});}return rows;}
 fail(404,'Ruta de identidad no encontrada');
}
async function clinicalRoute(req,p,q,b,a){
 if(p==='/internal/safety'&&req.method==='POST'){internal(req);const pat=patient(b.patient),ph=byId(b.pharmacy);requireThat(ph?.role==='pharmacy','Farmacia inválida',403);await access(ph,pat,2);const d=await patientData(pat);return {allergies:d.allergies,treatments:d.treatments};}
 if(p==='/internal/patient'&&req.method==='POST'){internal(req);const pat=patient(b.patient);const d=await patientData(pat);return {allergies:d.allergies,treatments:d.treatments,intakes:d.intakes};}
 if(req.method==='GET'&&p==='/index'){const pat=patient(q.get('patient')||a.id);await access(a,pat);const ids=await M.getHistory(pat.address);const logs=await M.queryFilter(M.filters.RecordRegistered(null,pat.address));const events=new Map(logs.map(x=>[x.args.id,x]));const rows=[];for(const id of ids){const r=await chainRecord(id);const e=db.documents[id],event=events.get(id);rows.push({id,tx:event?.transactionHash||null,block:event?.blockNumber??null,author:byAddress(r.author)?.id||r.author,created:Number(r.created),previous:r.previous,digest:r.digest,cid:e?.digest===r.digest?e.cid:null,indexed:!!e&&e.digest===r.digest,superseded:await M.superseded(id)});}return rows;}
 if(req.method==='GET'&&p==='/history'){const pat=patient(q.get('patient')||a.id);await access(a,pat);return history(pat);}
 if(req.method==='GET'&&p==='/document'){const id=bytes32(q.get('id'));const r=await chainRecord(id);const pat=byAddress(r.patient);requireThat(pat?.role==='patient','Documento inexistente',404);await access(a,pat);return getDoc(id);}
 if(req.method==='GET'&&p==='/verify'){const id=bytes32(q.get('id'));const r=await chainRecord(id);const pat=byAddress(r.patient);requireThat(pat?.role==='patient','Documento inexistente',404);await access(a,pat);const entry=db.documents[id];requireThat(entry&&entry.digest===r.digest,'Compromiso no coincide',409);return {id,cid:entry.cid,digest:entry.digest,replicas:await verifyReplicas(entry),onChain:true};}
 if(req.method==='POST'&&p==='/replicas/repair'){await allowed(a,'patient');const id=bytes32(b.id);const r=await chainRecord(id);requireThat(byAddress(r.patient)?.id===a.id,'Solo titular del documento',403);await access(a,a);const entry=db.documents[id];requireThat(entry&&entry.digest===r.digest,'Compromiso no coincide',409);return {id,cid:entry.cid,...await repairReplicas(entry)};}
 if(req.method==='GET'&&p==='/ciphertext'){const id=bytes32(q.get('id'));const r=await chainRecord(id);const pat=byAddress(r.patient);requireThat(pat?.role==='patient','Documento inexistente',404);await access(a,pat);const e=db.documents[id];requireThat(e&&e.digest===r.digest,'No disponible',404);return {cid:e.cid,encoding:'base64',ciphertext:(await getEncrypted(e)).toString('base64')};}
 if(req.method==='POST'&&p==='/records'){
  const pat=patient(b.patient);await allowed(a,'doctor','lab');await access(a,pat);
  const kind=str(b.kind,25);let data=b.data||{};requireThat(typeof data==='object'&&!Array.isArray(data),'Datos inválidos');
  requireThat(['report','test-request','test-result','allergy','treatment'].includes(kind),'Tipo inválido');
  if(a.role==='lab')requireThat(kind==='test-result','El laboratorio solo emite resultados',403);
  if(kind==='allergy')data={substance:str(data.substance,80).toUpperCase(),status:['confirmed','suspected'].includes(data.status)?data.status:'suspected',active:data.active!==false,notes:String(data.notes||'').slice(0,500)};
  if(kind==='treatment')data=validateTreatment(data);
  if(kind==='test-request'||kind==='report')data={title:str(data.title,120),notes:str(data.notes||'Documento sintético',10000),...(data.attachment?{attachment:str(data.attachment,6*1024*1024),filename:str(data.filename||'informe.pdf',120)}:{})};
  if(kind==='test-result'){const linked=await authorizedDoc(a,bytes32(data.request));requireThat(linked.patient===pat.id&&linked.kind==='test-request'&&!linked.superseded,'Solicitud no válida');data={request:linked.id,title:str(data.title,120),notes:str(data.notes||'Resultado sintético',10000),...(data.attachment?{attachment:str(data.attachment,6*1024*1024),filename:str(data.filename||'resultado.pdf',120)}:{})};}
  const previous=b.previous?bytes32(b.previous):ZERO;if(previous!==ZERO){const old=await authorizedDoc(a,previous);requireThat(old.patient===pat.id&&old.author===a.id&&old.kind===kind&&!old.superseded,'Versión no válida',409);}
  return addDoc(a,pat,kind,data,previous);
 }
 if(req.method==='POST'&&p==='/intake'){
  await allowed(a,'patient','doctor');const pat=patient(b.patient||a.id);await access(a,pat);const pd=await patientData(pat);const t=pd.treatments.find(x=>x.id===b.treatment&&x.active);requireThat(t,'Tratamiento no activo',404);const index=int(b.index,0,t.doses-1);const dose=scheduleDoses(t)[index];requireThat(dose.at<=now()+300,'Toma aún no disponible');requireThat(!pd.intakes.some(i=>i.treatment===t.id&&i.index===index),'Toma duplicada',409);
  if(t.type==='vaccine')await allowed(a,'doctor');else requireThat(a.role==='patient','Confirmación del paciente requerida',403);
  return addDoc(a,pat,t.type==='vaccine'?'vaccination':'intake',{treatment:t.id,index,scheduledAt:dose.at,confirmedAt:now(),status:'recorded'});
 }
 if(req.method==='POST'&&p==='/review/open'){await allowed(a,'doctor');const d=await authorizedDoc(a,bytes32(b.id));requireThat(d.kind==='test-result'||d.kind==='report','Solo se revisan informes y resultados');requireThat(Array.isArray(b.reviewers)&&b.reviewers.length===3,'Se requieren tres revisores');const people=b.reviewers.map(byId);requireThat(people.every(Boolean),'Revisor inválido');return tx(M,a,'openReview',d.id,people.map(x=>x.address));}
 if(req.method==='POST'&&p==='/review/vote'){await allowed(a,'doctor');const d=await authorizedDoc(a,bytes32(b.id));const decision=int(b.decision,1,3);const note=str(b.note||'Valoración académica',2000);const key=newId();const e=await uploadEncrypted(key,{note,record:d.id,decision});db.reviewNotes??={};db.reviewNotes[key]={...e,record:d.id,reviewer:a.id};await persist();const receipt=await tx(M,a,'submitReview',d.id,decision,e.digest);return {evidence:key,...receipt};}
 if(req.method==='GET'&&p==='/review'){const d=await authorizedDoc(a,bytes32(q.get('id')));const r=await M.getReview(d.id);const votes=[];for(const address of r.reviewers){const reviewer=byAddress(address);if(reviewer){const v=Number(await M.votes(d.id,address));votes.push({reviewer:reviewer.id,vote:v});}}
  const logs=await M.queryFilter(M.filters.ReviewSubmitted(d.id));const notes=[];for(const [id,e] of Object.entries(db.reviewNotes||{})){if(e.record===d.id&&logs.some(l=>l.args.evidence===e.digest&&byAddress(l.args.reviewer)?.id===e.reviewer)){const val=await readEncrypted(e,id);notes.push({reviewer:e.reviewer,...val});}}
  return {status:reviewNames[Number(r.status)],approvals:Number(r.approvals),objections:Number(r.objections),total:Number(r.total),votes,notes};}
 fail(404,'Ruta clínica no encontrada');
}
async function lots(){const ids=await P.getLots();return Promise.all(ids.map(async id=>{const [l,s]=await Promise.all([P.lots(id),P.status(id)]);return {id,product:l.product,owner:byAddress(l.owner)?.id||l.owner,pending:byAddress(l.pending)?.id||null,expiry:Number(l.expiry),units:Number(l.units),state:statusNames[Number(s)]};}));}
async function getDispensations(pat){const rows=[];for(const [id,e] of Object.entries(db.dispensations)){if(e.patient===pat.id&&await P.dispensations(id)){rows.push({id,patient:e.patient,pharmacy:e.pharmacy,lot:e.lot,product:e.product,quantity:e.quantity,treatment:e.treatment,at:e.at});}}return rows;}
async function pharmacyRoute(req,p,q,b,a){
 if(req.method==='POST'&&p==='/internal/dispensations'){internal(req);return getDispensations(patient(b.patient));}
 if(req.method==='GET'&&p==='/lots')return lots();
 if(req.method==='GET'&&p==='/lot-history'){
  await allowed(a,'manufacturer','pharmacy','authority');
  const id=bytes32(q.get('id'));const lot=await P.lots(id);
  requireThat(lot.owner!=='0x0000000000000000000000000000000000000000','Lote inexistente',404);
  const from=0,to=await provider.getBlockNumber();
  const filters=[P.filters.LotRegistered(id),P.filters.TransferProposed(id),P.filters.TransferAccepted(id),P.filters.LotStatusChanged(id),P.filters.Dispensed(null,id)];
  const logs=[];
  for(let start=from;start<=to;start+=2000){for(const filter of filters)logs.push(...await P.queryFilter(filter,start,Math.min(start+1999,to)));}
  logs.sort((x,y)=>x.blockNumber-y.blockNumber||x.index-y.index);
  const events=logs.map(x=>{const args=x.args;let detail='';switch(x.eventName){
   case 'LotRegistered':detail=`${args.product} · ${args.units} unidades`;break;
   case 'TransferProposed':detail=`Destino: ${byAddress(args.to)?.id||args.to}`;break;
   case 'TransferAccepted':detail=`${byAddress(args.from)?.id||args.from} → ${byAddress(args.to)?.id||args.to}`;break;
   case 'LotStatusChanged':detail=statusNames[Number(args.state)]||'unknown';break;
   case 'Dispensed':detail=`${args.units} unidades`;break;
  }return {event:x.eventName,detail,block:x.blockNumber,tx:x.transactionHash,index:x.index};});
  return {id,product:lot.product,state:statusNames[Number(await P.status(id))],events};
 }

 if(req.method==='POST'&&p==='/lots'){await allowed(a,'manufacturer');const product=str(b.product,30);requireThat(CATALOG.some(c=>c.id===product),'Producto desconocido');const id=newId();return {id,...await tx(P,a,'registerLot',id,product,int(b.expiry,now()+1,4102444800),int(b.units,1,100000))};}
 if(req.method==='POST'&&p==='/transfer'){await allowed(a,'manufacturer','pharmacy');const to=byId(b.to);requireThat(to?.role==='pharmacy','Destino inválido');return tx(P,a,'proposeTransfer',bytes32(b.lot),to.address);}
 if(req.method==='POST'&&p==='/accept'){await allowed(a,'pharmacy');return tx(P,a,'acceptTransfer',bytes32(b.lot));}
 if(req.method==='POST'&&p==='/status'){await allowed(a,'authority');return tx(P,a,'setStatus',bytes32(b.lot),int(b.state,1,3));}
 if(req.method==='POST'&&(p==='/check'||p==='/dispense')){
  await allowed(a,'pharmacy');const pat=patient(b.patient);await access(a,pat,2);const l= (await lots()).find(x=>x.id===b.lot);requireThat(l,'Lote inexistente',404);requireThat(l.owner===a.id,'La farmacia no es propietaria del lote',403);const quantity=int(b.quantity??1,1,100000);
  const {allergies,treatments}=await callInternal('clinical','/internal/safety',{patient:pat.id,pharmacy:a.id});const t=treatments.find(t=>t.id===b.treatment&&t.active);const product=CATALOG.find(x=>x.id===l.product);const matches=matchesAllergy(product?.ingredients||[],allergies);
  const reasons=[];if(l.state!=='active')reasons.push('Lote '+l.state);if(l.units<quantity)reasons.push('Stock insuficiente');if(!t||t.product!==l.product||!['medication','vaccine'].includes(t.type))reasons.push('Prescripción activa no coincidente');if(matches.length)reasons.push('Coincidencia con alergia registrada: '+matches.map(x=>x.substance).join(', '));if(!product)reasons.push('Composición desconocida');
  if(t){const prior=await getDispensations(pat);if(prior.some(x=>x.treatment===t.id))reasons.push('Prescripción ya dispensada (una dispensación por pauta en demo)');}
  const safety={ok:reasons.length===0,reasons,allergyInformation:allergies.length?'registered':'no allergy records (not proof of absence)',disclaimer:'Comprobación de coincidencias exactas; no valida interacciones ni seguridad clínica'};
  if(p==='/check')return safety;requireThat(safety.ok,reasons.join('; '),409);
  const id=newId();const payload={patient:pat.id,pharmacy:a.id,lot:l.id,product:l.product,quantity,treatment:t.id,at:now(),salt:newId()};const digest=sha256(Buffer.from(JSON.stringify(payload)));db.dispensations[id]=payload;await persist();return {id,...await tx(P,a,'dispense',id,l.id,quantity,digest),safety};
 }
 if(req.method==='GET'&&p==='/dispensations'){const pat=patient(q.get('patient')||a.id);if(a.id!==pat.id){await allowed(a,'pharmacy');await access(a,pat,2);}const rows=await getDispensations(pat);return a.id===pat.id?rows:rows.filter(x=>x.pharmacy===a.id);}
 fail(404,'Ruta de farmacia no encontrada');
}
function parseDay(value){requireThat(typeof value==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(value),'Fecha UTC inválida');const t=Date.parse(value+'T00:00:00Z')/1000;requireThat(Number.isSafeInteger(t)&&new Date(t*1000).toISOString().slice(0,10)===value,'Fecha inválida');return t;}
async function capacityRows(day,specialty){const candidates=actors.filter(a=>a.role==='doctor'&&(!specialty||a.specialty===specialty));const rows=[];for(const a of candidates){if(!await I.isRole(a.address,ROLE.doctor))continue;const cap=Number(await A.capacity(a.address)),occupied=Number(await A.occupied(a.address,day));let slot=null;for(let h=8;h<18;h++){if(day+h*3600>now()&&!await A.busy(a.address,day,h)){slot=h;break;}}rows.push({id:a.id,name:a.name,organization:ORGS[a.org],specialty:a.specialty,capacity:cap,occupied,slot});}return rows;}
async function appointmentsFor(a){const ids=await A.getAppointments();const rows=[];for(const id of ids){const x=await A.appointments(id);if(x.patient.toLowerCase()!==a.address.toLowerCase()&&x.doctor.toLowerCase()!==a.address.toLowerCase())continue;rows.push({id,patient:byAddress(x.patient)?.id,doctor:byAddress(x.doctor)?.id,date:new Date(Number(x.day)*1000).toISOString().slice(0,10),slot:Number(x.slot),at:Number(x.day)+Number(x.slot)*3600,state:appointmentNames[Number(x.state)]});}return rows;}
async function schedulingRoute(req,p,q,b,a){
 if(req.method==='POST'&&p==='/internal/patient'){internal(req);return appointmentsFor(patient(b.patient));}
 if(req.method==='GET'&&p==='/capacity'){await allowed(a,'patient','doctor','admin');return capacityRows(parseDay(q.get('date')),q.get('specialty'));}
 if(req.method==='POST'&&p==='/capacity'){await allowed(a,'doctor');return tx(A,a,'setCapacity',int(b.capacity,1,10));}
 if(req.method==='GET'&&p==='/appointments'){await allowed(a,'patient','doctor');return appointmentsFor(a);}
 if(req.method==='POST'&&p==='/book'){await allowed(a,'patient');const day=parseDay(b.date);const specialty=str(b.specialty,30);const rows=await capacityRows(day,specialty);for(const row of rows){const doctor=byId(row.id);row.slot=null;for(let h=8;h<18;h++){if(day+h*3600>now()&&!await A.busy(doctor.address,day,h)&&!await A.patientBusy(a.address,day,h)){row.slot=h;break;}}}const chosen=nextProvider(rows);requireThat(chosen,'Sin huecos para esta especialidad',409);const id=newId();return {id,doctor:chosen.id,date:b.date,slot:chosen.slot,...await tx(A,a,'book',id,byId(chosen.id).address,day,chosen.slot)};}
 if(req.method==='POST'&&(p==='/cancel'||p==='/complete')){await allowed(a,'doctor','patient');return tx(A,a,p.slice(1),bytes32(b.id));}
 fail(404,'Ruta de citas no encontrada');
}
async function alertsRoute(req,p,q,b,a){
 await allowed(a,'patient');
 if(req.method==='GET'&&p==='/alerts'){
  const [clinical,disp,appointments]=await Promise.all([callInternal('clinical','/internal/patient',{patient:a.id}),callInternal('pharmacy','/internal/dispensations',{patient:a.id}),callInternal('scheduling','/internal/patient',{patient:a.id})]);const ls=await lots();const alerts=[];const add=(id,type,level,message,extra={})=>alerts.push({id,type,level,message,acknowledged:Boolean(db.ack[a.id+':'+id]),...extra});
  for(const d of disp){const l=ls.find(x=>x.id===d.lot);if(l&&['recalled','blocked','expired'].includes(l.state))add('lot:'+d.id+':'+l.state,'pharmacy','warning','Lote de '+d.product+' '+l.state+'. Comprueba el envase y consulta a farmacia.',{lot:l.id});const product=CATALOG.find(c=>c.id===d.product);const matches=matchesAllergy(product?.ingredients||[],clinical.allergies);if(matches.length)add('allergy:'+d.id+':'+matches.map(x=>x.id).sort().join(','),'allergy','warning','Coincidencia de alergia registrada con un medicamento dispensado. Solicita revisión profesional.');}
  for(const t of clinical.treatments.filter(x=>x.active)){
   const product=CATALOG.find(c=>c.id===t.product);if(product&&matchesAllergy(product.ingredients,clinical.allergies).length)add('treatment-allergy:'+t.id,'allergy','warning','Coincidencia con alergia registrada en el tratamiento '+t.product+'. Revisión profesional necesaria.');
   for(const dose of scheduleDoses(t)){const confirmed=clinical.intakes.some(x=>x.treatment===t.id&&x.index===dose.index);const s=reminderState(dose.at,confirmed);if(s==='due'||s==='upcoming')add('dose:'+t.id+':'+dose.index,t.type==='vaccine'?'vaccine':'treatment',s==='due'?'warning':'info',`${t.type==='vaccine'?'Cita de vacunación / dosis prevista':'Toma o sesión programada'}: ${t.product}, dosis ${dose.index+1}.`,{at:dose.at,treatment:t.id,index:dose.index,state:s});}
  }
  for(const x of appointments.filter(x=>x.state==='confirmed'&&x.at>=now()&&x.at-now()<=86400))add('appointment:'+x.id,'appointment','info','Cita médica próxima con '+(byId(x.doctor)?.name||x.doctor),{at:x.at});
  return alerts.sort((a,b)=>Number(a.acknowledged)-Number(b.acknowledged)||(a.at||0)-(b.at||0));
 }
 if(req.method==='POST'&&p==='/ack'){const id=str(b.id,500);db.ack[a.id+':'+id]=true;await persist();return {ok:true};}
 fail(404,'Ruta de alertas no encontrada');
}
const routes={identity:identityRoute,clinical:clinicalRoute,pharmacy:pharmacyRoute,scheduling:schedulingRoute,alerts:alertsRoute};
let mutations=Promise.resolve();
function serialize(fn){const run=mutations.catch(()=>{}).then(fn);mutations=run;return run;}
const server=http.createServer(async(req,res)=>{
 res.setHeader('content-type','application/json; charset=utf-8');res.setHeader('cache-control','no-store');
 try{const u=new URL(req.url,'http://localhost');const p=u.pathname.replace(/\/$/,'')||'/';
 if (p === "/health") {
    const code = await provider.getCode(
        deployment.contracts.IdentityGovernance.address
    );

    requireThat(
        code !== "0x",
        "Blockchain state lost; reset demo required",
        503
    );

    res.end(
        JSON.stringify({
            ok: true,
            service
        })
    );

    return;
    }
  requireThat(['GET','POST'].includes(req.method),'Método no permitido',405);
  const b=req.method==='POST'?await bodyOf(req):{};
  if(service==='identity'&&req.method==='POST'&&p==='/login'){const session=auth.login(b.username,b.password);requireThat(session&&byId(b.username),'Credenciales inválidas o límite de intentos',401);res.end(JSON.stringify({...session,actor:publicActor(byId(b.username))}));return;}
  if(service==='identity'&&req.method==='POST'&&p==='/internal/session'){internal(req);const id=auth.resolve(b.token);requireThat(id,'Sesión inválida',401);res.end(JSON.stringify({id}));return;}
  const a=p.startsWith('/internal/')?null:await getActor(req);
  if(service==='identity'&&p==='/logout'&&req.method==='POST'){auth.logout(bearer(req));res.end(JSON.stringify({ok:true}));return;}
  if(service==='identity'&&p==='/me'&&req.method==='GET'){res.end(JSON.stringify(publicActor(a)));return;}
  const handler=()=>routes[service](req,p,u.searchParams,b,a);
  const result=req.method==='POST'&&!p.startsWith('/internal/')?await serialize(handler):await handler();
  res.end(JSON.stringify(result,(_,v)=>typeof v==='bigint'?v.toString():v));
 }catch(e){const isRevert=e.code==='CALL_EXCEPTION'||e.code==='UNPREDICTABLE_GAS_LIMIT';res.statusCode=e.status||(isRevert?409:500);const message=e.status?e.message:isRevert?(e.reason||e.info?.error?.message||'Transacción rechazada por el contrato'):'Error de servicio: '+e.message;console.error(service,res.statusCode,message);res.end(JSON.stringify({error:message}));}
});
server.listen(3000,'0.0.0.0',()=>console.log(`${service} ready`));
