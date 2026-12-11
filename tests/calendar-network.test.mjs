import {test} from 'node:test';
import assert from 'node:assert/strict';
import {monthRange,treatmentEvents,utcDate} from '../src/calendar.mjs';
import {inspectNetwork,summarizeNetwork} from '../src/network.mjs';

test('UTC month boundaries include leap days and exclude next month',()=>{
 const feb=monthRange('2028-02');assert.equal(feb.to-feb.from,29*86400);assert.equal(utcDate(feb.from),'2028-02-01');assert.throws(()=>monthRange('2026-13'));assert.throws(()=>monthRange('2026-1'));
});
test('doses filtered by month, active flag and recorded intake; no fabricated dates',()=>{
 const {from,to}=monthRange('2026-12');const t={id:'a',type:'vaccine',product:'VAC-A',startAt:from-86400,intervalHours:24,doses:4,active:true};
 const events=treatmentEvents([t,{...t,id:'b',active:false}],[{treatment:'a',index:1}],from,to,from+43200);
 assert.equal(events.length,3);assert.deepEqual(events.map(x=>x.status),['completed','scheduled','scheduled']);assert.ok(events.every(e=>e.type==='vaccine'));
});
test('one node does not demonstrate cross-node agreement',()=>assert.equal(summarizeNetwork([{online:true,height:3,commonHeight:3,commonHash:'a',chainId:1}]).agreement,'unknown'));
test('compare hashes at common height, detect disagreement, omit unavailable node',async()=>{
 const nodes=[{id:'a',url:'a'},{id:'b',url:'b'},{id:'c',url:'c'}];let different=false;
 const fake=async (url,method,params)=>{
  if(url==='c')throw Error('offline');
  switch(method){case 'web3_clientVersion':return 'Besu/test';case 'eth_chainId':return '0x7a6a';case 'eth_blockNumber':return url==='a'?'0x9':'0x8';case 'net_peerCount':return '0x2';case 'qbft_getValidatorsByBlockNumber':return ['a','b','c','d'];case 'eth_getBlockByNumber':assert.deepEqual(params,['0x8',false]);return {hash:different&&url==='b'?'0xother':'0xsame'};default:throw Error(method);}
 };
 let r=await inspectNetwork(nodes,fake);assert.equal(r.online,2);assert.equal(r.commonHeight,8);assert.equal(r.agreement,'match');assert.equal(r.nodes[2].online,false);
 different=true;r=await inspectNetwork(nodes,fake);assert.equal(r.agreement,'mismatch');
});
test('nodes on different chain IDs cannot count as agreement',()=>assert.equal(summarizeNetwork([{online:true,height:5,commonHeight:5,commonHash:'a',chainId:1},{online:true,height:5,commonHeight:5,commonHash:'a',chainId:2}]).agreement,'mismatch'));
