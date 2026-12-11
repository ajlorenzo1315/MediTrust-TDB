// Ordered bounded concurrency for read-only operations. Does not retry mutations.
export async function boundedMap(items, limit, fn) {
  if (!Number.isInteger(limit) || limit < 1 || limit > 32) throw new RangeError('Invalid concurrency');
  const out = new Array(items.length); let cursor = 0;
  await Promise.all(Array.from({length:Math.min(items.length,limit)}, async()=>{
    while(cursor<items.length) { const i=cursor++; out[i]=await fn(items[i],i); }
  }));
  return out;
}
