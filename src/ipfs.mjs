import {sha256} from './rules.mjs';
// Transport isolated for testing. No keys or plaintext are sent to Kubo.
export function createIPFS(urls, request=fetch){
 const call=(url,route,options={})=>request(url+'/api/v0/'+route,{method:'POST',signal:AbortSignal.timeout(8000),...options});
 async function read(url,entry){const r=await call(url,'cat?arg='+encodeURIComponent(entry.cid));if(!r.ok)throw Error('IPFS HTTP '+r.status);const bytes=Buffer.from(await r.arrayBuffer());if(sha256(bytes)!==entry.digest)throw Error('Integrity mismatch');return bytes;}
 async function add(url,bytes){const f=new FormData();f.append('file',new Blob([bytes]),'encrypted.bin');const r=await call(url,'add?pin=true&cid-version=1&raw-leaves=true',{body:f,signal:AbortSignal.timeout(20000)});if(!r.ok)throw Error('IPFS add HTTP '+r.status);const cid=JSON.parse((await r.text()).trim().split('\n').at(-1)).Hash;if(!cid)throw Error('Missing CID');return cid;}
 async function probe(url,entry,i){let bytes;try{bytes=await read(url,entry);}catch(e){return {node:i+1,ok:false,pinned:false,error:e.message};}let pinned=null;try{const r=await call(url,'pin/ls?type=recursive&arg='+encodeURIComponent(entry.cid));if(r.ok){const j=await r.json();pinned=(j.Keys??j.PinLsList?.Keys)?.[entry.cid]?.Type==='recursive';}else if(r.status===500&&/not pinned/i.test(await r.text()))pinned=false;}catch{}return {node:i+1,ok:true,pinned,bytes:bytes.length};}
 async function recover(entry){const errors=[];for(const url of urls){try{return await read(url,entry);}catch(e){errors.push(e.message);}}throw Error('Cannot recover verified IPFS object: '+errors.join('; '));}
 async function verify(entry){return Promise.all(urls.map((u,i)=>probe(u,entry,i)));}
 async function repair(entry){const bytes=await recover(entry);const before=await verify(entry);const actions=await Promise.all(urls.map(async(u,i)=>{if(before[i].ok&&before[i].pinned===true)return {node:i+1,action:'unchanged'};try{if(await add(u,bytes)!==entry.cid)throw Error('CID mismatch');return {node:i+1,action:'republished'};}catch(e){return {node:i+1,action:'failed',error:e.message};}}));return {before,actions,replicas:await verify(entry)};}
 async function publish(bytes){const cids=await Promise.all(urls.map(u=>add(u,bytes)));if(!cids[0]||!cids.every(c=>c===cids[0]))throw Error('IPFS replication mismatch');return cids[0];}
 return {publish,recover,verify,repair};
}
