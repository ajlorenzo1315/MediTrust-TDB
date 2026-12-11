import {inspectNetwork} from './network.mjs';
import fs from 'node:fs/promises';
import path from 'node:path';
import solc from 'solc';
import { JsonRpcProvider, ContractFactory, Contract, keccak256, toUtf8Bytes } from 'ethers';
import {demoWallet,localSigning,signerFor} from './signer.mjs';
import {ACTORS, ROLE} from './actors.mjs';
const file=process.env.DEPLOYMENT || '/shared/deployment.json';
const provider = new JsonRpcProvider(
    process.env.RPC_URL || 'http://chain:8545',
    undefined,
    {
        cacheTimeout: -1,
        pollingInterval: 1000,
        batchMaxCount: 1
    }
);
async function wait(){for(let i=0;i<60;i++){try{await provider.send('eth_chainId',[]);return;}catch{await new Promise(r=>setTimeout(r,2000));}}throw Error('RPC unavailable');}

const source = await fs.readFile(
    new URL(
        "../ethereum-local/contracts/MediTrust.sol",
        import.meta.url
    ),
    "utf8"
);
await wait();
if(process.env.NETWORK_NODES){
 const config=JSON.parse(process.env.NETWORK_NODES);let initial=null,ready=false;
 for(let i=0;i<60;i++){
  const n=await inspectNetwork(config);
  if(n.online===4&&n.agreement==='match'&&n.nodes.every(x=>x.chainId===31348&&x.validators?.length===4&&x.peers>=2)){
   if(initial===null)initial=n.commonHeight;
   else if(n.commonHeight>initial){ready=true;break;}
  }
  await new Promise(r=>setTimeout(r,2000));
 }
 if(!ready)throw Error('QBFT validators are not connected and producing matching blocks');
 console.log('[OK] Four validators share a progressing QBFT ledger');
}

if ((await provider.getNetwork()).chainId !== BigInt(process.env.CHAIN_ID||31347)) {
    throw Error("Unexpected chain ID");
}

const exchangeSource=await fs.readFile(new URL('../ethereum-local/contracts/CareExchange.sol',import.meta.url),'utf8');
const coordinationSource=await fs.readFile(new URL('../ethereum-local/contracts/CareCoordination.sol',import.meta.url),'utf8');
const input={language:'Solidity',sources:{'MediTrust.sol':{content:source},'CareExchange.sol':{content:exchangeSource},'CareCoordination.sol':{content:coordinationSource}},settings:{optimizer:{enabled:true,runs:200},viaIR:true,evmVersion:'paris',outputSelection:{'*':{'*':['abi','evm.bytecode.object']}}}};
const sourceHash=keccak256(toUtf8Bytes(JSON.stringify(input)));
console.log('[1/5] Compilando Solidity...');
const output=JSON.parse(solc.compile(JSON.stringify(input)));
for(const e of output.errors||[]) console.log(e.formattedMessage);
if((output.errors||[]).some(e=>e.severity==='error'))throw Error('Compilation failed');
const artifacts={...output.contracts['MediTrust.sol'],...output.contracts['CareExchange.sol'],...output.contracts['CareCoordination.sol']};
console.log('[2/5] Conectando con Ethereum...');
await wait();
console.log('[OK] RPC disponible');
const accounts=localSigning?ACTORS.map(a=>demoWallet(a.index).address):await provider.send('eth_accounts',[]);
const actors=ACTORS.map(a=>({...a,address:accounts[a.index]}));
const admin=await signerFor(provider,actors[0]);
const names=['IdentityGovernance','MedicalRecords','PharmaSafety','Appointments','CareExchange','ReferralRegistry','AuditRegistry'];
const save=async data=>{await fs.mkdir(path.dirname(file),{recursive:true});await fs.writeFile(file+'.tmp',JSON.stringify(data,null,2));await fs.rename(file+'.tmp',file);};
let previous;
try{previous=JSON.parse(await fs.readFile(file,'utf8'));}catch{}
if(previous?.ready){
 if(previous.schemaVersion!==4||previous.sourceHash!==sourceHash)throw Error('Legacy deployment detected. Use a separate Consortium Compose project; do not overwrite existing data.');
 if(previous.chainId!==Number((await provider.getNetwork()).chainId)||!(await Promise.all(names.map(async n=>previous.contracts[n] && previous.contracts[n].runtimeHash===keccak256(await provider.getCode(previous.contracts[n].address))))).every(Boolean))throw Error('Existing deployment does not match the running ledger. Preserve data; choose a fresh lab.');
 console.log('Existing Consortium deployment retained');provider.destroy();process.exit(0);
}
console.log('[3/5] Desplegando contratos...');
const contracts={};
for(const name of names){
 const a=artifacts[name];const f=new ContractFactory(a.abi,'0x'+a.evm.bytecode.object,admin);
 const i=contracts.IdentityGovernance?.address,m=contracts.MedicalRecords?.address;
 const args=name==='IdentityGovernance'?[[actors[4].address,actors[5].address,actors[6].address]]:name==='PharmaSafety'||name==='CareExchange'?[i,m]:name==='ReferralRegistry'?[i,m,contracts.Appointments.address]:[i];
 const c=await f.deploy(...args);await c.waitForDeployment();contracts[name]={address:await c.getAddress(),abi:a.abi,runtimeHash:keccak256(await provider.getCode(await c.getAddress()))};console.log(name,contracts[name].address);
}
console.log('[4/5] Registrando identidades...');
const identity=new Contract(contracts.IdentityGovernance.address,contracts.IdentityGovernance.abi,admin);
for(const a of actors.slice(1)) await (await identity.register(a.address,ROLE[a.role],a.org)).wait();
const schedule=new Contract(contracts.Appointments.address,contracts.Appointments.abi,provider);
for(const a of actors.filter(a=>a.role==='doctor'))await (await schedule.connect(await signerFor(provider,a)).setCapacity(a.id==='garcia'?4:6)).wait();
console.log('[5/5] Guardando despliegue...');
await save({ready:true,schemaVersion:4,sourceHash,chainId:Number((await provider.getNetwork()).chainId),actors,contracts});
console.log('Deployment complete');await provider.destroy();
