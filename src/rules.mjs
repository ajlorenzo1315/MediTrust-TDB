import {randomBytes, createCipheriv, createDecipheriv, createHash} from 'node:crypto';
export const now=()=>Math.floor(Date.now()/1000);
export const sha256=b=>'0x'+createHash('sha256').update(b).digest('hex');
export const newId=()=> '0x'+randomBytes(32).toString('hex');
export const ZERO='0x'+'0'.repeat(64);
export function seal(key, value, context='') {
 const iv=randomBytes(12);const cipher=createCipheriv('aes-256-gcm',key,iv);cipher.setAAD(Buffer.from(context));
 const data=Buffer.concat([cipher.update(value),cipher.final()]);return Buffer.concat([iv,cipher.getAuthTag(),data]);
}
export function unseal(key, value, context='') {
 if(value.length<28)throw Error('Invalid encrypted envelope');
 const dec=createDecipheriv('aes-256-gcm',key,value.subarray(0,12));dec.setAAD(Buffer.from(context));dec.setAuthTag(value.subarray(12,28));return Buffer.concat([dec.update(value.subarray(28)),dec.final()]);
}
export function matchesAllergy(ingredients,allergies){
 const set=new Set(ingredients.map(x=>String(x).trim().toUpperCase()));
 return allergies.filter(a=>a.active!==false && set.has(String(a.substance).trim().toUpperCase()));
}
export function scheduleDoses(t){
 if(!Number.isSafeInteger(t.startAt)||t.startAt<=0||!Number.isInteger(t.doses)||t.doses<1||t.doses>120||!Number.isInteger(t.intervalHours)||t.intervalHours<1||t.intervalHours>8760)throw Error('Invalid schedule');
 return Array.from({length:t.doses},(_,i)=>({index:i,at:t.startAt+i*t.intervalHours*3600}));
}
export function nextProvider(rows){return [...rows].filter(x=>x.capacity>0 && x.occupied<x.capacity && x.slot!==null).sort((a,b)=>a.occupied/a.capacity-b.occupied/b.capacity || a.slot-b.slot || a.id.localeCompare(b.id))[0]||null;}
export function reminderState(at,confirmed,ts=now()){if(confirmed)return 'completed';if(at<=ts)return 'due';if(at-ts<=86400)return 'upcoming';return 'scheduled';}
export function reviewStatus(votes){if(votes.length<3)return 'pending';return votes.filter(v=>v===1).length>=2&&!votes.includes(2)?'approved':'discrepancy';}
