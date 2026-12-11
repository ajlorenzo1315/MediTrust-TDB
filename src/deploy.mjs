import fs from 'node:fs/promises';
import path from 'node:path';
import solc from 'solc';
import { JsonRpcProvider, ContractFactory, Contract } from 'ethers';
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

if ((await provider.getNetwork()).chainId !== 31337n) {
    throw Error("Unexpected chain ID");
}

const input={language:'Solidity',sources:{'MediTrust.sol':{content:source}},settings:{optimizer:{enabled:true,runs:200},viaIR:true,evmVersion:'paris',outputSelection:{'*':{'*':['abi','evm.bytecode.object']}}}};
console.log('[1/5] Compilando Solidity...');
const output=JSON.parse(solc.compile(JSON.stringify(input)));
for(const e of output.errors||[]) console.log(e.formattedMessage);
if((output.errors||[]).some(e=>e.severity==='error'))throw Error('Compilation failed');
const artifacts=output.contracts['MediTrust.sol'];
console.log('[2/5] Conectando con Ethereum...');
await wait();
console.log('[OK] RPC disponible');
const accounts=await provider.send('eth_accounts',[]);
const actors=ACTORS.map(a=>({...a,address:accounts[a.index]}));
const admin=await provider.getSigner(actors[0].address);
const names=['IdentityGovernance','MedicalRecords','PharmaSafety','Appointments'];
let previous;
try{previous=JSON.parse(await fs.readFile(file,'utf8'));}catch{}
if(previous?.ready && (await Promise.all(names.map(async n=>previous.contracts[n] && (await provider.getCode(previous.contracts[n].address))!=='0x'))).every(Boolean)){
 console.log('Existing deployment retained');process.exit(0);
}
console.log('[3/5] Desplegando contratos...');
const contracts={};
for(const name of names){
 const a=artifacts[name];const f=new ContractFactory(a.abi,'0x'+a.evm.bytecode.object,admin);
 const args=name==='IdentityGovernance'?[[actors[4].address,actors[5].address,actors[6].address]]:[contracts.IdentityGovernance.address];
 const c=await f.deploy(...args);await c.waitForDeployment();contracts[name]={address:await c.getAddress(),abi:a.abi};console.log(name,contracts[name].address);
}
console.log('[4/5] Registrando identidades...');
const identity=new Contract(contracts.IdentityGovernance.address,contracts.IdentityGovernance.abi,admin);
for(const a of actors.slice(1)) await (await identity.register(a.address,ROLE[a.role],a.org)).wait();
const schedule=new Contract(contracts.Appointments.address,contracts.Appointments.abi,provider);
for(const a of actors.filter(a=>a.role==='doctor'))await (await schedule.connect(await provider.getSigner(a.address)).setCapacity(a.id==='garcia'?4:6)).wait();
console.log('[5/5] Guardando despliegue...');
await fs.mkdir(path.dirname(file),{recursive:true});
await fs.writeFile(file+'.tmp',JSON.stringify({ready:true,chainId:Number((await provider.getNetwork()).chainId),actors,contracts},null,2));await fs.rename(file+'.tmp',file);
console.log('Deployment complete');await provider.destroy();
