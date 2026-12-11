import {test} from 'node:test';
import assert from 'node:assert/strict';
import {scryptSync} from 'node:crypto';
import {createAuth} from '../src/auth.mjs';
const salt='0123456789abcdef0123456789abcdef';const users={ana:{salt,hash:scryptSync('test-secret',Buffer.from(salt,'hex'),32).toString('hex')}};
test('credentials and random distinct sessions',()=>{const a=createAuth(users);assert.equal(a.login('ana','wrong'),null);assert.equal(a.login('unknown','test-secret'),null);const x=a.login('ana','test-secret'),y=a.login('ana','test-secret');assert.notEqual(x.token,y.token);assert.equal(a.resolve(x.token),'ana');assert.equal(a.resolve('demo-ana'),null);});
test('logout invalidates only selected token',()=>{const a=createAuth(users);const x=a.login('ana','test-secret'),y=a.login('ana','test-secret');a.logout(x.token);assert.equal(a.resolve(x.token),null);assert.equal(a.resolve(y.token),'ana');});
test('expiration and altered token',()=>{let t=1000;const a=createAuth(users,{ttl:1,clock:()=>t});const x=a.login('ana','test-secret');assert.equal(a.resolve((x.token[0]==='a'?'b':'a')+x.token.slice(1)),null);t=2000;assert.equal(a.resolve(x.token),null);});
test('failed login throttling',()=>{let t=1000;const a=createAuth(users,{limit:2,clock:()=>t});a.login('ana','bad');a.login('ana','bad');assert.equal(a.login('ana','test-secret'),null);t+=60001;assert.ok(a.login('ana','test-secret'));});
