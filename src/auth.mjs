import {randomBytes,createHash,scryptSync,timingSafeEqual} from 'node:crypto';
const digest=t=>createHash('sha256').update(t).digest('hex');
export function createAuth(users,{ttl=3600,clock=()=>Date.now(),limit=8,windowMs=60000}={}){
 const sessions=new Map(), failures=new Map();let attempts=[];
 const prune=()=>{const t=clock();for(const [k,v] of sessions)if(v.exp<=t)sessions.delete(k);for(const [k,v] of failures)if(v.until<=t)failures.delete(k);attempts=attempts.filter(x=>x>t-windowMs);};
 function login(id,password){prune();if(typeof id!=='string'||id.length>80||typeof password!=='string'||password.length>256)return null;const t=clock();const u=Object.hasOwn(users,id)?users[id]:null;const key=u?id:'unknown';const f=failures.get(key)||{n:0,until:t+windowMs};if(f.n>=limit||attempts.length>=80)return null;attempts.push(t);const salt=u?.salt||'00000000000000000000000000000000';const expected=Buffer.from(u?.hash||'0'.repeat(64),'hex');const actual=scryptSync(password,Buffer.from(salt,'hex'),32);if(!u||expected.length!==32||!timingSafeEqual(actual,expected)){f.n++;failures.set(key,f);return null;}failures.delete(key);if(sessions.size>=5000)return null;const token=randomBytes(32).toString('base64url');const exp=t+ttl*1000;sessions.set(digest(token),{id,exp});return {token,expiresAt:Math.floor(exp/1000)};}
 function resolve(token){prune();if(typeof token!=='string'||! /^[A-Za-z0-9_-]{43}$/.test(token))return null;return sessions.get(digest(token))?.id||null;}
 function logout(token){if(typeof token==='string'&&token.length===43)sessions.delete(digest(token));}
 return {login,resolve,logout};
}
