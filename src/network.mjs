// RPC diagnostics only. Never return transaction calldata, raw keys or patient addresses.
export async function rpc(url,method,params=[],timeout=3500){
 const r=await fetch(url,{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify({jsonrpc:'2.0',id:1,method,params}),signal:AbortSignal.timeout(timeout)});
 if(!r.ok)throw Error(`RPC HTTP ${r.status}`);const j=await r.json();if(j.error||!Object.hasOwn(j,'result'))throw Error(j.error?.message||'RPC response invalid');return j.result;
}
export function summarizeNetwork(rows){
 const online=rows.filter(n=>n.online), height=online.length?Math.min(...online.map(n=>n.height)):null;
 const comparable=online.filter(n=>n.commonHash&&n.commonHeight===height), hashes=new Set(comparable.map(n=>n.commonHash));
 return {online:online.length,configured:rows.length,commonHeight:height,agreement:comparable.length>=2&&comparable.length===online.length?(hashes.size===1&&new Set(online.map(n=>n.chainId)).size===1?'match':'mismatch'):'unknown'};
}
export async function inspectNetwork(config,call=rpc){
 const rows=await Promise.all(config.map(async n=>{
  const node={id:n.id,label:n.label,online:false};
  try{const [version,chain,height]=await Promise.all([call(n.url,'web3_clientVersion'),call(n.url,'eth_chainId'),call(n.url,'eth_blockNumber')]);
   Object.assign(node,{online:true,client:version,chainId:Number(BigInt(chain)),height:Number(BigInt(height))});
   const [peers,validators]=await Promise.allSettled([call(n.url,'net_peerCount'),call(n.url,'qbft_getValidatorsByBlockNumber',['latest'])]);
   node.peers=peers.status==='fulfilled'?Number(BigInt(peers.value)):null;
   node.validators=validators.status==='fulfilled'&&Array.isArray(validators.value)?validators.value:null;
  }catch{node.online=false;}
  return node;
 }));
 const online=rows.filter(n=>n.online);
 if(online.length){const h=Math.min(...online.map(n=>n.height));await Promise.all(rows.map(async(n,i)=>{if(!n.online)return;try{const b=await call(config[i].url,'eth_getBlockByNumber',['0x'+h.toString(16),false]);n.commonHash=b?.hash||null;n.commonHeight=h;}catch{n.commonHash=null;}}));}
 return {nodes:rows,...summarizeNetwork(rows),mode:config.length===1?'single-node':'qbft-lab',checkedAt:Math.floor(Date.now()/1000)};
}
