// node ui/tests/perf296.cjs [--baseline] from repository root.
// Baseline mode needs the pinned Git object, omitted in shallow CI checkouts.
const assert=require('node:assert/strict')
const {execFileSync}=require('node:child_process')
const {readFileSync}=require('node:fs')
const {transformSync}=require('esbuild')
const {cpus}=require('node:os')
const file='ui/src/services/journey.ts', pin='14f7cc143cbfa6f7b118725f55a7613a4221f9ca'
function compile(source){
 const box={exports:{}}
 new Function('module',transformSync(source,{loader:'ts',format:'cjs'}).code)(box)
 return box.exports.journeys
}
const now=compile(readFileSync(file,'utf8'))
const baseline=process.argv.includes('--baseline')?compile(execFileSync('git',['show',pin+':'+file],{encoding:'utf8'})):null
const slot=(id,starts,place='1',points=1)=>({id,title:String(id),place,starts,ends:starts+300,points})
const distance=(a,b)=>Math.abs(Number(a)-Number(b))*120
// IDs are compared as text even when scores tie. A numeric fallback silently drops #10.
const ties=[slot(2,100),slot(10,100),slot(11,100),slot(22,500)]
assert.deepEqual(now(ties,distance,0,[],2).routes.map(r=>r.rows.map(s=>s.id)),[[10,22],[11,22]])
assert.throws(()=>now(ties,distance,0,[],0),/规划参数无效/)
assert.deepEqual(now([ties[0]],distance,0,[],10).routes.map(r=>r.rows.map(s=>s.id)),[[2]])
const blocked=[slot(1,100),slot(2,500,'2')]
assert.match(now(blocked,()=>undefined,0,[1,2]).error,/无法衔接/)
// Unavailable events must not change why the two locked stops cannot connect.
const padded=blocked.concat(Array.from({length:46},(_,i)=>({...slot(i+3,800+i),blocked:'不可选'})))
for(const [lookup,reason] of [[()=>undefined,'缺少可核对的步行路线'],[()=>240,'步行和缓冲时间不足']]){
 for(const mode of ['interest','walk']){
  const args=[padded,lookup,0,[1,2],3,new Set(),mode]
  const scan=now(...args,false)
  assert.equal(scan.reasons.get(2),reason)
  assert.deepEqual(now(...args),scan)
  const fixed=padded.map(s=>s.id<=2?{...s,fixed:true}:s)
  assert.deepEqual(now(fixed,lookup,0,[],3,new Set(),mode),scan)
 }
}
const overnight=[slot(1,56600),slot(2,73000,'2')]
assert.equal(now(overnight,()=>undefined,0,[1,2]).routes[0].walk,0)
assert.deepEqual(now([slot(3,200),slot(3,201)],distance,0).routes,[])
const snapshots=require('node:crypto').createHash('sha256')
let seed=296
const rnd=n=>(seed=Math.imul(seed,1664525)+1013904223>>>0)%n
const rows=(n,span)=>Array.from({length:n},(_,i)=>slot(i+1,100+rnd(span),String(rnd(6)),rnd(4)))
const modes=['interest','margin','walk']
for(let i=0;i<36;i++){
 const data=rows(i%2?52:25,i%3?45000:150000)
 if(i%2)data[0].fixed=true
 if(i%4===0)data[1].blocked='不可用'
 const args=[data,i%6?distance:()=>undefined,rnd(420),i%5?[4]:[],[1,3,10][i%3],new Set([1,3,5])]
 for(const mode of modes){
  const actual=now(...args,mode)
  if(baseline)assert.deepEqual(actual,baseline(...args,mode))
  snapshots.update(JSON.stringify([actual.routes,actual.error,[...actual.reasons]])+'\n')
 }
}
// Captured after deep equality against the pinned baseline for all 108 cases.
assert.equal(snapshots.digest('hex'),'120b3c9be33a247e3df0a4044d856ae4050747c12c7ea9c6ab9add9c7d3e034a')
console.log('PASS tie, missing route, overnight, duplicate and 108 '+(baseline?'baseline equivalence':'frozen output')+' cases')
if(!baseline)process.exit(0)
console.log(JSON.stringify({pin,node:process.version,cpu:cpus()[0].model,platform:process.platform}))
for(const [mode,n,span] of [['interest',500,45000],['margin',180,150000]]){
 const input=rows(n,span), a=[],b=[]
 const run=fn=>fn(input,distance,180,[],3,new Set(),mode)
 const expected=run(baseline)
 function measure(fn,samples,warm){
  const t=performance.now(),actual=run(fn),ms=performance.now()-t
  assert.deepEqual(actual,expected)
  if(!warm)samples.push(ms)
 }
 for(let i=0;i<25;i++){
  if(i%2)measure(now,b,i<5)
  measure(baseline,a,i<5)
  if(i%2===0)measure(now,b,i<5)
 }
 function stats(xs){
  xs.sort((x,y)=>x-y)
  return {median_ms:+((xs[9]+xs[10])/2).toFixed(2),p95_ms:+xs[18].toFixed(2)}
 }
 console.log(JSON.stringify({mode,n,span,rounds:a.length,before:stats(a),after:stats(b)}))
}
