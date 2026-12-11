// Run inside the existing MediTrust Node image: no host npm dependencies required.
import fs from 'node:fs/promises';
import path from 'node:path';
import {Wallet,encodeRlp,SigningKey} from 'ethers';
import {demoWallet} from './signer.mjs';
import {ACTORS} from './actors.mjs';
const root=process.env.QBFT_DIR||'/qbft';
const prefix=process.env.QBFT_PREFIX||'172.30.87';
if(!/^\d{1,3}\.\d{1,3}\.\d{1,3}$/.test(prefix)||prefix.split('.').some(x=>Number(x)>255))throw Error('Invalid QBFT subnet prefix');
await fs.mkdir(root,{recursive:true,mode:0o700});
const manifestPath=path.join(root,'manifest.json');
try{
 const previous=JSON.parse(await fs.readFile(manifestPath,'utf8'));
 if(previous.prefix!==prefix||previous.chainId!==31348)throw Error('Existing network has another configuration; do not overwrite genesis');
 for(const n of previous.nodes)for(const f of ['key','genesis.json','static-nodes.json'])await fs.access(path.join(root,n.id,'config',f));
 console.log('Existing QBFT genesis and validator keys preserved');process.exit(0);
}catch(e){if(e.code!=='ENOENT')throw e;}
// Do not generate keys over a partially initialized network.
if((await fs.readdir(root)).length)throw Error('QBFT folder is not empty without a complete manifest. Inspect it before retrying.');
const names=['chain','node-b','node-c','node-d'];
const labels=['Hospital A','Hospital B','Hospital C','Farmacia / autoridad'];
const nodes=names.map((id,i)=>{
 const w=Wallet.createRandom();const ip=`${prefix}.${11+i}`;
 return {id,label:labels[i],ip,address:w.address.toLowerCase(),key:w.privateKey.slice(2),enode:'enode://'+SigningKey.computePublicKey(w.privateKey,false).slice(4)+'@'+ip+':30303'};
});
const validators=nodes.map(n=>n.address).sort();
const alloc=Object.fromEntries(ACTORS.map(a=>[demoWallet(a.index).address.toLowerCase().slice(2),{balance:'0x'+(1000n*10n**18n).toString(16)}]));
// QBFT block-header validators; extraData follows Besu RLP format.
const genesis={config:{chainId:31348,berlinBlock:0,qbft:{blockperiodseconds:2,epochlength:30000,requesttimeoutseconds:8}},nonce:'0x0',timestamp:'0x'+Math.floor(Date.now()/1000).toString(16),extraData:encodeRlp(['0x'+'00'.repeat(32),validators,[],'0x',[]]),gasLimit:'0x1c9c380',difficulty:'0x1',mixHash:'0x63746963616c2062797a616e74696e65206661756c7420746f6c6572616e6365',coinbase:'0x'+'00'.repeat(20),alloc};
for(const n of nodes){const d=path.join(root,n.id,'config');await fs.mkdir(d,{recursive:true,mode:0o700});await fs.mkdir(path.join(root,n.id,'data'),{mode:0o700});await fs.writeFile(path.join(d,'key'),n.key,{mode:0o600,flag:'wx'});await fs.writeFile(path.join(d,'genesis.json'),JSON.stringify(genesis,null,2),{mode:0o600});await fs.writeFile(path.join(d,'static-nodes.json'),JSON.stringify(nodes.filter(p=>p.id!==n.id).map(p=>p.enode),null,2),{mode:0o600});}
await fs.writeFile(manifestPath,JSON.stringify({chainId:31348,prefix,nodes:nodes.map(({key,...n})=>n)},null,2),{mode:0o600,flag:'wx'});
console.log('QBFT genesis generated for four distinct validators; keys remain local.');
