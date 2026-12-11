import {test} from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import {fileURLToPath} from 'node:url';
import solc from 'solc';
import {BrowserProvider,ContractFactory,Signature,keccak256,toUtf8Bytes} from 'ethers';
import {newId,ZERO} from '../src/rules.mjs';
import {tree,commitment} from '../src/merkle.mjs';
import {demoWallet} from '../src/signer.mjs';
process.env.HARDHAT_CONFIG=fileURLToPath(new URL('../ethereum-local/hardhat.config.cjs',import.meta.url));
const {default:hh}=await import('hardhat');
const files=['MediTrust.sol','CareExchange.sol','CareCoordination.sol'];
const sources=Object.fromEntries(await Promise.all(files.map(async f=>[f,{content:await fs.readFile(new URL('../ethereum-local/contracts/'+f,import.meta.url),'utf8') }])));
const compilation=JSON.parse(solc.compile(JSON.stringify({language:'Solidity',sources,settings:{optimizer:{enabled:true,runs:200},viaIR:true,evmVersion:'paris',outputSelection:{'*':{'*':['abi','evm.bytecode.object']}}}})));
assert.equal((compilation.errors||[]).filter(e=>e.severity==='error').map(e=>e.formattedMessage).join('\n'),'');
const artifacts=Object.assign({},...Object.values(compilation.contracts));
const mined=async p=>{const r=await(await p).wait();assert.equal(r.status,1);return r;};
const hashProduct=p=>keccak256(toUtf8Bytes(p));
// Only the in-process Hardhat provider is reset; never connect this suite to the Compose ledger.
test('Consortium V4: atomic workflows and cryptographic controls',{timeout:300000},async t=>{
 const raw=hh.network.provider;await raw.request({method:'hardhat_reset',params:[]});const provider=new BrowserProvider(raw,undefined,{pollingInterval:100,cacheTimeout:-1});
 try{
 const s=await Promise.all(Array.from({length:13},(_,i)=>provider.getSigner(i))),a=await Promise.all(s.map(x=>x.getAddress()));
 const make=async(n,...args)=>{const c=await new ContractFactory(artifacts[n].abi,'0x'+artifacts[n].evm.bytecode.object,s[0]).deploy(...args);await c.waitForDeployment();return c;};
 const I=await make('IdentityGovernance',[a[4],a[5],a[6]]),M=await make('MedicalRecords',await I.getAddress()),P=await make('PharmaSafety',await I.getAddress(),await M.getAddress()),A=await make('Appointments',await I.getAddress()),R=await make('ReferralRegistry',await I.getAddress(),await M.getAddress(),await A.getAddress()),U=await make('AuditRegistry',await I.getAddress());
 for(const [i,r,o] of [[1,2,0],[2,2,0],[3,2,0],[4,3,1],[5,3,2],[6,3,3],[7,4,4],[8,5,5],[9,6,6],[10,7,7],[11,5,9],[12,3,1]])await mined(I.register(a[i],r,o));
 const clock=(await provider.getBlock('latest')).timestamp,expiry=clock+86400*30;
 const grant=async(i,scope=1)=>mined(I.connect(s[1]).grant(a[i],scope,expiry));
 for(const i of [4,5,6,7,12])await grant(i);for(const i of [8,11])await grant(i,2);
 const createTreatment=async(product='MED-D',kind=1)=>{const id=newId();await mined(M.connect(s[4]).registerTreatment(id,a[1],newId(),ZERO,kind,3,true,kind===3?ZERO:hashProduct(product)));return id;};
 const rx=await createTreatment();
 await t.test('Prescription must bind to a valid clinical treatment and its product',async()=>{
  const report=newId();await mined(M.connect(s[4]).registerRecord(report,a[1],newId(),ZERO));
  await assert.rejects(P.connect(s[4]).issuePrescription.staticCall(report,'MED-D',6,expiry));
  await assert.rejects(P.connect(s[4]).issuePrescription.staticCall(rx,'MED-A',6,expiry));
  await assert.rejects(P.connect(s[5]).issuePrescription.staticCall(rx,'MED-D',6,expiry));
  await mined(P.connect(s[4]).issuePrescription(rx,'MED-D',6,expiry));
  assert.equal((await P.prescriptions(rx)).remaining,6n);
  await assert.rejects(P.connect(s[4]).issuePrescription.staticCall(rx,'MED-D',6,expiry));
 });
 const root=newId(),l1=newId(),l2=newId();
 await t.test('One-level lot split conserves units and locks pending transfers',async()=>{
  await mined(P.connect(s[9]).registerLot(root,'MED-D',expiry,10));
  await mined(P.connect(s[9]).splitLot(root,l1,5));
  await assert.rejects(P.connect(s[9]).splitLot.staticCall(root,newId(),6));
  await mined(P.connect(s[9]).splitLot(root,l2,5));
  assert.equal((await P.lots(root)).units+(await P.lots(l1)).units+(await P.lots(l2)).units,10n);
  assert.equal((await P.lots(l1)).root,root);
  await assert.rejects(P.connect(s[9]).splitLot.staticCall(l1,newId(),1));
  await mined(P.connect(s[9]).proposeTransfer(l1,a[8]));
  await assert.rejects(P.connect(s[11]).acceptTransfer.staticCall(l1));
  await mined(P.connect(s[8]).cancelTransfer(l1));
  await mined(P.connect(s[9]).proposeTransfer(l1,a[8]));await mined(P.connect(s[8]).acceptTransfer(l1));
  await mined(P.connect(s[9]).proposeTransfer(l2,a[11]));await mined(P.connect(s[11]).acceptTransfer(l2));
 });
 let winner,loser,winLot,loseLot;
 await t.test('Competing pharmacy transactions bypass HTTP prechecks; only one spends 4 of 6',async()=>{
  const op1=newId(),op2=newId(),d1=newId(),d2=newId();
  const r=await Promise.allSettled([mined(P.connect(s[8]).dispensePrescription(op1,l1,rx,4,d1,{gasLimit:500000})),mined(P.connect(s[11]).dispensePrescription(op2,l2,rx,4,d2,{gasLimit:500000}))]);
  assert.equal(r.filter(x=>x.status==='fulfilled').length,1);
  const first=r[0].status==='fulfilled';winner=first?8:11;loser=first?11:8;winLot=first?l1:l2;loseLot=first?l2:l1;
  assert.equal((await P.prescriptions(rx)).remaining,2n);
  assert.equal((await P.lots(winLot)).units,1n);assert.equal((await P.lots(loseLot)).units,5n);
  assert.equal(await P.dispensationDigest(first?op1:op2),first?d1:d2);assert.equal(await P.dispensations(first?op2:op1),false);
  await assert.rejects(P.connect(s[winner]).dispensePrescription.staticCall(first?op1:op2,winLot,rx,1,newId()));
  await mined(P.connect(s[loser]).dispensePrescription(newId(),loseLot,rx,2,newId()));
  assert.equal((await P.prescriptions(rx)).remaining,0n);assert.equal((await P.lots(l1)).units+(await P.lots(l2)).units,4n);
 });
 await t.test('Root recall disables all descendants with remaining stock',async()=>{
  const fresh=await createTreatment();await mined(P.connect(s[4]).issuePrescription(fresh,'MED-D',2,expiry));
  await mined(P.connect(s[10]).setStatus(root,3));assert.equal(await P.status(l1),3n);assert.equal(await P.status(l2),3n);
  await assert.rejects(P.connect(s[loser]).dispensePrescription.staticCall(newId(),loseLot,fresh,1,newId()));
  await assert.rejects(P.connect(s[10]).setStatus.staticCall(root,1));
 });
 await t.test('Dose confirmation unique per treatment/index and vaccine requires doctor',async()=>{
  await mined(M.connect(s[1]).registerIntake(newId(),rx,0,newId()));assert.equal(await M.doseConfirmed(rx,0),true);
  await assert.rejects(M.connect(s[1]).registerIntake.staticCall(newId(),rx,0,newId()));
  await assert.rejects(M.connect(s[4]).registerIntake.staticCall(newId(),rx,1,newId()));
  const vac=await createTreatment('VAC-A',2);await assert.rejects(M.connect(s[1]).registerIntake.staticCall(newId(),vac,0,newId()));
  await mined(M.connect(s[4]).registerIntake(newId(),vac,0,newId()));assert.equal(await M.doseConfirmed(vac,0),true);
 });
 const refDoc=newId();await mined(M.connect(s[4]).registerRecord(refDoc,a[1],newId(),ZERO));
 await t.test('Referral links only the correct reserved appointment; cancellation reopens waitlist',async()=>{
  const id=newId();await assert.rejects(R.connect(s[4]).request.staticCall(newId(),refDoc,a[12]));
  await mined(R.connect(s[4]).request(id,refDoc,a[5]));await assert.rejects(R.connect(s[4]).request.staticCall(newId(),refDoc,a[5]));
  await assert.rejects(R.connect(s[6]).respond.staticCall(id,true));await mined(R.connect(s[5]).respond(id,true));await mined(R.connect(s[5]).waitlist(id));
  const day=Math.floor((clock+2*86400)/86400)*86400;await mined(A.connect(s[5]).setCapacity(4));await mined(A.connect(s[4]).setCapacity(4));
  const wrong=newId(),appt=newId();await mined(A.connect(s[1]).book(wrong,a[4],day,8));await mined(A.connect(s[1]).book(appt,a[5],day,9));
  await assert.rejects(R.connect(s[1]).linkAppointment.staticCall(id,wrong));await mined(R.connect(s[1]).linkAppointment(id,appt));assert.equal((await R.referrals(id)).state,4n);
  await assert.rejects(R.connect(s[5]).complete.staticCall(id));await assert.rejects(R.connect(s[1]).cancel.staticCall(id));
  await mined(A.connect(s[1]).cancel(appt));await mined(R.connect(s[1]).reopen(id));assert.equal((await R.referrals(id)).state,3n);await mined(R.connect(s[1]).cancel(id));assert.equal((await R.referrals(id)).state,7n);
 });
 await t.test('EIP-712 domain, nonce, epoch and expiry prevent replay; relayer is separate',async()=>{
  const domain={name:'MediTrustConsent',version:'4',chainId:Number((await provider.getNetwork()).chainId),verifyingContract:await I.getAddress()};
  const types={Grant:[{name:'patient',type:'address'},{name:'professional',type:'address'},{name:'scope',type:'uint8'},{name:'expiry',type:'uint64'},{name:'epoch',type:'uint64'},{name:'nonce',type:'uint256'},{name:'deadline',type:'uint64'}]};
  const wallet=demoWallet(1);assert.equal(wallet.address.toLowerCase(),a[1].toLowerCase());
  const message=async()=>({patient:a[1],professional:a[7],scope:1,expiry,epoch:await I.consentEpoch(a[1]),nonce:await I.consentNonce(a[1]),deadline:clock+86400});
  const submit=(m,sig,staticOnly=false)=>{const v=Signature.from(sig),fn=I.connect(s[0]).grantBySignature;return (staticOnly?fn.staticCall:fn)(m.patient,m.professional,m.scope,m.expiry,m.epoch,m.nonce,m.deadline,v.v,v.r,v.s);};
  let m=await message(),sig=await wallet.signTypedData(domain,types,m);
  await assert.rejects(submit(m,await wallet.signTypedData({...domain,chainId:999},types,m),true));await mined(submit(m,sig));assert.equal(await I.hasAccess(a[1],a[7],1),true);
  await assert.rejects(submit(m,sig,true));m=await message();sig=await wallet.signTypedData(domain,types,m);
  await mined(I.connect(s[1]).revokeAll());for(const i of [4,5,7,8,11])assert.equal(await I.hasAccess(a[1],a[i],i===8||i===11?2:1),false);
  await assert.rejects(submit(m,sig,true));await grant(4);assert.equal(await I.hasAccess(a[1],a[4],1),true);assert.equal(await I.hasAccess(a[1],a[5],1),false);
 });
 await t.test('Merkle inclusion, altered leaves and sequence replay',async()=>{
  const cs=Array.from({length:5},()=>commitment(newId(),newId()).value),tr=tree(cs);
  await mined(U.connect(s[4]).anchor(tr.root,newId(),cs.length,1));
  for(let i=0;i<cs.length;i++)assert.equal(await U.verify(a[4],1,cs[i],tr.proof(i)),true);
  assert.equal(await U.verify(a[4],1,newId(),tr.proof(2)),false);
  assert.equal(await U.verify(a[5],1,cs[2],tr.proof(2)),false);
  await assert.rejects(U.connect(s[4]).anchor.staticCall(tr.root,newId(),cs.length,1));
  await assert.rejects(U.connect(s[8]).anchor.staticCall(tr.root,newId(),cs.length,1));
 });
 }finally{await provider.destroy();}
});
