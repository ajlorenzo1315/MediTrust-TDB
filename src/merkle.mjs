import {keccak256, concat, randomBytes} from 'ethers';
export const leaf = x => keccak256(concat(['0x00',x]));
export function pair(a,b) { return keccak256(concat(['0x01',...(BigInt(a)<BigInt(b)?[a,b]:[b,a])])); }
// Commit to an encrypted record digest with fresh 256-bit salt. Save salt securely off-chain.
export function commitment(digest,salt=randomBytes(32)) { return {value:keccak256(concat(['0x02',salt,digest])),salt}; }
export function tree(items) {
  if (!items.length || items.length>256) throw Error('Batch size must be 1..256');
  const levels=[items.map(leaf)];
  while(levels.at(-1).length>1) { const a=levels.at(-1), b=[]; for(let i=0;i<a.length;i+=2) b.push(i+1<a.length?pair(a[i],a[i+1]):a[i]); levels.push(b); }
  return {root:levels.at(-1)[0],proof(index){ if(!Number.isInteger(index)||index<0||index>=items.length) throw Error('Invalid index'); const p=[]; for(const a of levels.slice(0,-1)){const j=index^1;if(j<a.length)p.push(a[j]);index=Math.floor(index/2);}return p;}};
}
