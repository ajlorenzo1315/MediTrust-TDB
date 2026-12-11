import fs from 'node:fs/promises';
import path from 'node:path';
import {randomBytes} from 'node:crypto';
import {createIPFS} from './ipfs.mjs';
import {seal,unseal,sha256} from './rules.mjs';
const root=process.env.DATA_DIR||'/data';
await fs.mkdir(root,{recursive:true});
const keyFile=path.join(root,'master.key');
let key;try{key=await fs.readFile(keyFile);}catch(e){if(e.code!=='ENOENT')throw e;key=randomBytes(32);await fs.writeFile(keyFile,key,{mode:0o600,flag:'wx'});}
if(key.length!==32)throw Error('Invalid local key');
const urls=(process.env.IPFS_URLS||'http://ipfs-a:5001,http://ipfs-b:5001').split(',').map(x=>x.trim()).filter(Boolean);
const ipfs=createIPFS(urls);
const file=path.join(root,'index.enc');
let state;try{state=JSON.parse(unseal(key,await fs.readFile(file),'local-index').toString());}catch(e){if(e.code!=='ENOENT')throw e;state={documents:{},dispensations:{},ack:{}};}
export const db=state;
let writeQueue=Promise.resolve();
export function persist(){const snapshot=seal(key,Buffer.from(JSON.stringify(db)),'local-index');const p=writeQueue.catch(()=>{}).then(async()=>{await fs.writeFile(file+'.tmp',snapshot,{mode:0o600});await fs.rename(file+'.tmp',file);});writeQueue=p;return p;}
export async function uploadEncrypted(id,content){
 const documentKey=randomBytes(32);const encrypted=seal(documentKey,Buffer.from(JSON.stringify(content)),id);
 const wrapped=seal(key,documentKey,id).toString('base64');
 const cid=await ipfs.publish(encrypted);
 return {cid,digest:sha256(encrypted),wrapped};
}
export const getEncrypted=entry=>ipfs.recover(entry);
export async function readEncrypted(entry,id){const bytes=await getEncrypted(entry);const docKey=unseal(key,Buffer.from(entry.wrapped,'base64'),id);return JSON.parse(unseal(docKey,bytes,id).toString());}
export const verifyReplicas=entry=>ipfs.verify(entry);
export const repairReplicas=entry=>ipfs.repair(entry);
