import {test} from 'node:test';
import assert from 'node:assert/strict';
import {boundedMap} from '../src/performance.mjs';
test('bounded concurrency preserves input order and caps in-flight requests',async()=>{let active=0,peak=0;const items=[9,1,7,3,2,5,4];const r=await boundedMap(items,3,async n=>{active++;peak=Math.max(peak,active);await new Promise(r=>setTimeout(r,n));active--;return n*2;});assert.deepEqual(r,items.map(n=>n*2));assert.equal(peak,3);});
test('empty inputs and invalid limits are handled explicitly',async()=>{assert.deepEqual(await boundedMap([],4,()=>{throw Error('unexpected');}),[]);await assert.rejects(boundedMap([1],0,x=>x));await assert.rejects(boundedMap([1],33,x=>x));});
test('read failure propagates; no hidden retry of callbacks',async()=>{let n=0;await assert.rejects(boundedMap([1],1,async()=>{n++;throw Error('RPC failed');}));assert.equal(n,1);});
