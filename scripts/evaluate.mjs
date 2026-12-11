import assert from 'node:assert/strict';
import {readFileSync,mkdirSync,writeFileSync} from 'node:fs';
import {resolve} from 'node:path';
import {fileURLToPath} from 'node:url';
import {JsonRpcProvider,ContractFactory,id} from 'ethers';
import solc from 'solc';
import {tree} from './merkle.mjs';
const base=fileURLToPath(new URL('../',import.meta.url));
const out=resolve(process.env.EVIDENCE_DIR||resolve(base,'evidencias/consortium/gas',new Date().toISOString().replace(/[:.]/g,'-')));
mkdirSync(out,{recursive:true});
const provider=new JsonRpcProvider(process.env.RPC_URL||'http://127.0.0.1:18545');
const chain=await provider.getNetwork();
if(chain.chainId!==31347n || process.env.DEMO_ONLY!=='1') throw Error('Use an isolated test chain: DEMO_ONLY=1 (chainId 31347)');
const [admin,patient,doctor,pharmacy,other]=await Promise.all([0,1,2,3,4].map(i=>provider.getSigner(i)));
const A=await Promise.all([admin,patient,doctor,pharmacy,other].map(s=>s.getAddress()));
const rows=[],checks=[];let current='setup';
const save=()=>{writeFileSync(resolve(out,'gas.csv'),'profile,contract,operation,items,gas_used,gas_per_item,tx_hash\n'+rows.map(r=>Object.values(r).join(',')).join('\n')+'\n');writeFileSync(resolve(out,'checks.json'),JSON.stringify({chainId:String(chain.chainId),compiler:solc.version(),checks},null,2));};
function compile(runs){const sources=Object.fromEntries(['CareEfficiency.sol','LayoutBenchmark.sol'].map(f=>[f,{content:readFileSync(resolve(base,'contracts',f),'utf8')}]));const result=JSON.parse(solc.compile(JSON.stringify({language:'Solidity',sources,settings:{evmVersion:'shanghai',optimizer:{enabled:runs!==0,runs:runs||200},outputSelection:{'*':{'*':['abi','evm.bytecode.object','evm.deployedBytecode.object','storageLayout']}}}})));const errors=(result.errors||[]).filter(e=>e.severity==='error');if(errors.length)throw Error(errors.map(e=>e.formattedMessage).join('\n'));return result.contracts;}
let profile;
async function record(c,op,n,tx){const r=await (await tx).wait();assert.equal(r.status,1);rows.push({profile,contract:c,operation:op,items:n,gas_used:String(r.gasUsed),gas_per_item:(Number(r.gasUsed)/n).toFixed(2),tx_hash:r.hash});save();return r;}
async function deploy(compiled,file,name){const a=compiled[file][name];const c=await new ContractFactory(a.abi,a.evm.bytecode.object,admin).deploy();await record(name,'deploy',1,c.deploymentTransaction());await c.waitForDeployment();return c;}
async function check(name,fn){current=name;try{await fn();checks.push({name,pass:true});}catch(e){checks.push({name,pass:false,error:String(e.shortMessage||e.message)});save();throw e;}save();console.log('PASS',name);}
// Check expected custom error selector, not arbitrary connection errors.
async function rejected(contract,name,fn){await assert.rejects(fn,e=>{const data=e.data??e.info?.error?.data?.data;return typeof data==='string'&&data.slice(0,10)===contract.interface.getError(name).selector;});}
try{
 for(const runs of [0,1,200,1000]){
  profile=runs===0?'off':String(runs);current='compile '+profile;const compiled=compile(runs);
  writeFileSync(resolve(out,`layout-${profile}.json`),JSON.stringify(Object.fromEntries(Object.entries(compiled).flatMap(([f,cs])=>Object.entries(cs).map(([n,a])=>[n,{storage:a.storageLayout,bytecodeBytes:a.evm.deployedBytecode.object.length/2}]))),null,2));
  const now=BigInt((await provider.getBlock('latest')).timestamp);
  for(const name of ['WideGrant','PackedGrant']){
   const c=await deploy(compiled,'LayoutBenchmark.sol',name),p=c.connect(patient);
   await record(name,'grant_new',1,p.grant(A[2],now+3600n,1,3));
   assert.deepEqual(Array.from(await p.read(A[1],A[2])),[now+3600n,1n,3n]);
   await record(name,'grant_update',1,p.grant(A[2],now+7200n,2,7));
   assert.deepEqual(Array.from(await p.read(A[1],A[2])),[now+7200n,2n,7n]);
   await record(name,'revoke',1,p.revoke(A[2]));assert.deepEqual(Array.from(await p.read(A[1],A[2])),[0n,0n,0n]);
  }
  if(runs!==200)continue;
  const c=await deploy(compiled,'CareEfficiency.sol','CareEfficiency');const name='CareEfficiency';
  for(const [i,mask] of [[0,8],[1,1],[2,2],[3,4]])await record(name,'register_role',1,c.setRoles(A[i],mask));
  const p=c.connect(patient),d=c.connect(doctor),ph=c.connect(pharmacy),x=c.connect(other);
  await check('Unauthorized role assignment',()=>rejected(c,'Unauthorized',()=>x.setRoles.staticCall(A[4],8)));
  await check('Consent grant and scope isolation',async()=>{await record(name,'grant',1,p.grant(A[2],3,now+3600n));assert.equal(await c.canAccess(A[1],A[2],1),true);assert.equal(await c.canAccess(A[1],A[2],4),false);assert.equal(await c.canAccess(A[1],A[4],1),false);});
  await check('Patient-wide revocation',async()=>{await record(name,'grant',1,p.grant(A[3],8,now+3600n));await record(name,'revoke_all',2,p.revokeAll());assert.equal(await c.canAccess(A[1],A[2],1),false);assert.equal(await c.canAccess(A[1],A[3],8),false);});
  await check('Explicit regrant and single revocation',async()=>{await record(name,'grant',1,p.grant(A[2],1,now+3600n));assert.equal(await c.canAccess(A[1],A[2],1),true);await record(name,'revoke',1,p.revoke(A[2]));assert.equal(await c.canAccess(A[1],A[2],1),false);});
  await check('Delegate removal and re-enrolment does not revive consent',async()=>{await record(name,'grant',1,p.grant(A[2],1,now+3600n));await record(name,'remove_role',1,c.setRoles(A[2],0));assert.equal(await c.canAccess(A[1],A[2],1),false);await record(name,'register_role',1,c.setRoles(A[2],2));assert.equal(await c.canAccess(A[1],A[2],1),false);});
  const rx=id('synthetic-prescription'),op=id('synthetic-dispense-1');
  await check('Issue prescription and partial dispense',async()=>{await record(name,'issue',1,d.issue(rx,id('synthetic-commitment'),A[3],now+3600n,5));await record(name,'dispense',1,ph.dispense(rx,op,2));assert.equal((await c.prescriptions(rx)).remaining,3n);});
  await check('Duplicate and excess dispense rejected',async()=>{await rejected(c,'Conflict',()=>ph.dispense.staticCall(rx,op,1));await rejected(c,'Invalid',()=>ph.dispense.staticCall(rx,id('new-op'),4));await rejected(c,'Unauthorized',()=>x.dispense.staticCall(rx,id('new-op'),1));});
  await check('Cancellation blocks dispense',async()=>{await record(name,'cancel',1,d.cancel(rx));await rejected(c,'Unavailable',()=>ph.dispense.staticCall(rx,id('after-cancel'),1));});
  await check('Expired grant and prescription',async()=>{await rejected(c,'Invalid',()=>p.grant.staticCall(A[2],1,now-1n));const expiry=BigInt((await provider.getBlock('latest')).timestamp)+20n;await record(name,'grant',1,p.grant(A[2],1,expiry));const r=id('expiry-rx');await record(name,'issue',1,d.issue(r,id('expiry-doc'),A[3],expiry,1));await provider.send('evm_setNextBlockTimestamp',[Number(expiry)+1]);await provider.send('evm_mine',[]);assert.equal(await c.canAccess(A[1],A[2],1),false);await rejected(c,'Unavailable',()=>ph.dispense.staticCall(r,id('expired-op'),1));});
  await check('Audit authorization',()=>rejected(c,'Unauthorized',()=>x.anchor.staticCall(id('root'),1,1)));
  for(const n of [1,8,32,64])await check(`Merkle audit ${n} items`,async()=>{
    const items=Array.from({length:n},(_,i)=>id(`synthetic-audit-${n}-${i}`));
    // Both paths start with nonzero sequence (warm-up), avoid initial zero-to-nonzero bias.
    for(const mode of ['single','batch']){
     const ac=await deploy(compiled,'CareEfficiency.sol','CareEfficiency');await record(name,'register_role',1,ac.setRoles(A[0],8));await record(name,'anchor_warmup',1,ac.anchor(tree([id('warmup')]).root,1,1));
     let seq=1;
     for(const group of mode==='single'?items.map(i=>[i]):[items]){const t=tree(group);seq++;await record(name,`anchor_${mode}_${n}`,group.length,ac.anchor(t.root,group.length,seq));for(let i=0;i<group.length;i++)assert.equal(await ac.verify(A[0],seq,group[i],t.proof(i)),true);assert.equal(await ac.verify(A[0],seq,id('tampered'),t.proof(0)),false);await rejected(ac,'Conflict',()=>ac.anchor.staticCall(t.root,group.length,seq));if(mode==='batch')writeFileSync(resolve(out,`proof-${n}.json`),JSON.stringify({synthetic:true,contract:await ac.getAddress(),writer:A[0],sequence:seq,root:t.root,items:group.map((value,i)=>({value,proof:t.proof(i)}))},null,2));}
    }
  });
 }
 console.log('All checks passed; receipts in',out);
}catch(e){checks.push({name:'Fatal: '+current,pass:false,error:String(e.shortMessage||e.message)});save();throw e;}finally{await provider.destroy();}
