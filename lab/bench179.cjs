// Node-only synthetic, warm-up excluded. Peak RSS refers to this process, not the whole system.
const {buildSync}=require('esbuild'),assert=require('node:assert/strict')
function unit(file){
 const m={exports:{}}
 new Function('module',buildSync({entryPoints:['ui/src/services/'+file+'.ts'],platform:'node',bundle:true,write:false}).outputFiles[0].text)(m)
 return m.exports
}
const {journeys}=unit('journey'),{legs,midpoint,closeRoad}=unit('transfers')
const {meterLookup}=unit('agentJourney')
const map=require('../src/main/webapp/assets/upc-geo.json')
const metres=meterLookup(map),segment=midpoint(map,'体育馆','讲堂群',false)
const rerouted=meterLookup(closeRoad(map,segment))('体育馆','讲堂群')
assert.ok(rerouted===undefined||rerouted>852)
assert.equal(metres('体育馆','讲堂群'),852)
const slot=(id,place,starts,points)=>({id,place,starts,ends:starts+600,points,title:'E'+id})
const sample=[slot(1,'体育馆',1000,1),slot(2,'讲堂群',2400,4),slot(3,'体育馆',2400,1)]
const pick=(mode,rows=sample)=>journeys(rows,metres,60,[1],3,new Set(),mode).routes[0]
assert.equal(pick('interest').rows[1].id,2)
assert.equal(pick('walk').rows[1].id,3)
assert.equal(pick('margin').rows[1].id,3)
assert.equal(legs(pick('interest').rows,metres,1)[0].slack,30)
assert.equal(pick('interest',[sample[0],{...sample[1],starts:2000},sample[2]]).rows[1].id,3)
assert.equal(journeys(sample,meterLookup(closeRoad(map,segment)),60,[1,2]).routes.length,0)
assert.equal(journeys(sample,metres,60,[1,2]).routes.length,1)
let seed=179
const rnd=n=>((seed=Math.imul(seed,1664525)+1013904223>>>0)%n)
const modes=['interest','walk','margin']
const names=['体育馆','讲堂群','田径场','南教楼','图书馆总馆']
function dataset(n){return Array.from({length:n},(_,k)=>slot(k+1,names[rnd(5)],1000+rnd(43200),1+rnd(4))).sort((a,b)=>a.starts-b.starts||a.id-b.id)}
for(let i=0;i<100;i++){
 const rows=dataset(8),old=new Set([1,2])
 const opts=[]
 for(let mask=1;mask<256;mask++){
  const select=rows.filter((_,j)=>mask>>j&1)
  if(select.filter(e=>!old.has(e.id)).length>3)continue
  let walk=0,near=0,ok=true
  for(let j=1;j<select.length;j++){
   const a=select[j-1],b=select[j],w=Math.ceil(metres(a.place,b.place)/1.2)
   const margin=b.starts-a.ends-60-w
   walk+=w
   if(margin<0){ok=false;break}
   if(margin<300)near++
  }
  if(ok)opts.push({walk,near,n:select.length,keep:select.filter(e=>old.has(e.id)).length,score:select.reduce((s,e)=>s+e.points,0),ids:select.map(x=>x.id).join()})
 }
 for(const m of modes){
  const order=(a,b)=>b.keep-a.keep||(m==='interest'?0:b.n-a.n)||(m==='margin'?a.near-b.near:0)||(m==='walk'?a.walk-b.walk:0)||b.score-a.score||a.walk-b.walk||a.ids.localeCompare(b.ids,'en')
  const r=journeys(rows,metres,60,[],3,old,m)
  const x=opts.sort(order)[0]
  assert.equal(r.routes[0].rows.map(e=>e.id).join(),x.ids)
 }
}
for(const n of [48,67,100,150]){
 for(let i=0;i<12;i++){
  const input=dataset(n)
  const must=i%3?[input[12].id]:[]
  if(i%2)input[7].fixed=true
  const old=new Set([1,2,5])
  for(const mode of ['walk','interest']){
   const run=fast=>journeys(input,metres,60,must,3,old,mode,fast).routes.map(r=>r.rows.map(e=>e.id))
   assert.deepEqual(run(true),run(false))
  }
 }
}
console.log('PASS 96 indexed top-3 comparisons against reference scan')
console.log('PASS 300 first-choice comparisons, 3 strategies, blocked segment, delay, restoration')
for(const n of [100,500,1000]){
 const rows=dataset(n),timings=[]
 for(let i=0;i<6;i++){
  const t=performance.now()
  const outcome=journeys(rows,metres,300)
  if(i)timings.push(+(performance.now()-t).toFixed(1))
  assert.equal(outcome.routes[0].count,3)
 }
 console.log(JSON.stringify({node:process.version,n,ms:timings,medianMs:[...timings].sort((a,b)=>a-b)[2],peakRssKiB:process.resourceUsage().maxRSS}))
}
