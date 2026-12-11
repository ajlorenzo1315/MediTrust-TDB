import {scheduleDoses} from './rules.mjs';
export const utcDate=seconds=>new Date(seconds*1000).toISOString().slice(0,10);
export function within(at,from,to){return Number.isFinite(at)&&at>=from&&at<to;}
export function monthRange(value){
 if(typeof value!=='string'||!/^\d{4}-\d{2}$/.test(value))throw Error('Mes UTC inválido');
 const [year,month]=value.split('-').map(Number);if(year<2020||year>2099||month<1||month>12)throw Error('Mes UTC inválido');
 return {from:Date.UTC(year,month-1,1)/1000,to:Date.UTC(year,month,1)/1000};
}
export function treatmentEvents(treatments,intakes,from,to,now){
 const out=[];for(const t of treatments.filter(t=>t.active!==false))for(const d of scheduleDoses(t))if(within(d.at,from,to)){
  const recorded=intakes.some(i=>i.treatment===t.id&&i.index===d.index);out.push({id:`dose:${t.id}:${d.index}`,type:t.type==='vaccine'?'vaccine':'treatment',at:d.at,title:`${t.product} · ${t.type==='vaccine'?'Dosis':'Toma / sesión'} ${d.index+1}`,status:recorded?'completed':d.at<=now?'due':'scheduled',ref:t.id});
 }return out;
}
