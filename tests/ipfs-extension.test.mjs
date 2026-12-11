import test from 'node:test';
import assert from 'node:assert/strict';
import {createIPFS} from '../src/ipfs.mjs';
import {sha256} from '../src/rules.mjs';
const bytes=Buffer.from('synthetic encrypted bytes'),cid='fake-cid',entry={cid,digest:sha256(bytes)};
function fixture(){const nodes={a:{bytes,pinned:true},b:{bytes,pinned:true}};const rpc=async(url,o)=>{const [host,route]=url.split('/api/v0/');const n=nodes[host];if(n.down)throw Error('offline');if(route.startsWith('cat'))return new Response(n.bytes??'',{status:n.bytes?200:404});if(route.startsWith('pin/ls'))return Response.json({Keys:n.pinned?{[cid]:{Type:'recursive'}}:{}});if(route.startsWith('add')){n.bytes=Buffer.from(await o.body.get('file').arrayBuffer());n.pinned=true;return Response.json({Hash:cid});}throw Error('unexpected');};return {nodes,ipfs:createIPFS(['a','b'],rpc)};}
test('replicas verify hash and recursive pin',async()=>{const {ipfs}=fixture();assert.ok((await ipfs.verify(entry)).every(x=>x.ok&&x.pinned));});
test('fallback on offline node',async()=>{const {ipfs,nodes}=fixture();nodes.a.down=true;assert.deepEqual(await ipfs.recover(entry),bytes);});
test('fallback on corrupted bytes',async()=>{const {ipfs,nodes}=fixture();nodes.a.bytes=Buffer.from('corrupt');assert.deepEqual(await ipfs.recover(entry),bytes);assert.equal((await ipfs.verify(entry))[0].ok,false);});
test('repair missing replica without changing CID or digest',async()=>{const {ipfs,nodes}=fixture();nodes.a.bytes=null;nodes.a.pinned=false;const r=await ipfs.repair(entry);assert.equal(r.actions[0].action,'republished');assert.ok(r.replicas.every(x=>x.ok&&x.pinned));});
test('repair restores pin even if cat succeeds',async()=>{const {ipfs,nodes}=fixture();nodes.a.pinned=false;assert.equal((await ipfs.repair(entry)).actions[0].action,'republished');assert.equal(nodes.a.pinned,true);});
test('cannot repair if both copies invalid',async()=>{const {ipfs,nodes}=fixture();nodes.a.bytes=null;nodes.b.bytes=Buffer.from('corrupt');await assert.rejects(ipfs.repair(entry));});
test('offline replica reports failed repair, healthy copy survives',async()=>{const {ipfs,nodes}=fixture();nodes.a.down=true;const r=await ipfs.repair(entry);assert.equal(r.actions[0].action,'failed');assert.equal(r.replicas[1].ok,true);});
