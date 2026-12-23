// Same time, same ID, different place. Synthetic itineraries, no claim about users.
// Run from the project root. Uses the production journey solver and map lookup.
const assert = require('node:assert/strict')
const fs = require('node:fs')
const {buildSync} = require('esbuild')
function load(entry){
  const mod={exports:{}}
  const bundle=buildSync({entryPoints:['ui/src/services/'+entry+'.ts'],bundle:true,write:false,platform:'node'})
  new Function('module',bundle.outputFiles[0].text)(mod)
  return mod.exports
}
const {journeys}=load('journey'), {meterLookup}=load('agentJourney')
const graph=require('../../src/main/webapp/assets/upc-geo.json')
const capacities=fs.readFileSync('lab/activities183.tsv','utf8').trim().split(/\r?\n/).map(s=>Number(s.split('\t')[4]))
const sites=graph.pois.filter(p=>!p.name.endsWith('门')).map(p=>p.name)
assert.ok(sites.length>=3)
let seed=184
function num(n){
  seed=(Math.imul(seed,1664525)+1013904223)>>>0
  return Math.floor(seed/4294967296*n)
}
const distance=meterLookup(graph,false)
const order=(a,b)=>a.starts-b.starts||a.id-b.id
const seconds=(a,b)=>Math.ceil(distance(a.place,b.place)*5/6)
function ok(seq,gap){
  return seq.every((r,i)=>!i||seq[i-1].ends+seconds(seq[i-1],r)+gap<=r.starts)
}
const retained=seq=>seq.filter(e=>!e.fixed).length
const utility=seq=>seq.reduce((s,e)=>s+(e.fixed?0:e.points),0)
function exhaustive(items,gap){
  let best=[0,0]
  for(let mask=0;mask<2**items.length;mask++){
    const sub=items.filter((e,i)=>mask>>i&1)
    if(!sub.some(e=>e.fixed)||!ok(sub,gap))continue
    const n=retained(sub),v=utility(sub)
    if(n>best[0]||n===best[0]&&v>best[1])best=[n,v]
  }
  return best
}
// Give each baseline the same mandatory stop, route distances and transfer allowance.
function insert(items,gap,cmp){
  let kept=items.filter(e=>e.fixed)
  for(const e of items.filter(e=>!e.fixed).sort(cmp)){
    const candidate=[...kept,e].sort(order)
    if(ok(candidate,gap))kept=candidate
  }
  return kept
}
const cases=1000
function evaluate(moveOptional){
seed=184
const counts={unchangedFeasible:0,needsRepair:0,oldStops:0,maximum:0,byTime:0,byPreference:0,timeLoss:0,preferenceLoss:0,timeTieLowerUtility:0,preferenceTieLowerUtility:0,noFlexibleLeft:0}
let example
for(let run=0;run<cases;run++){
  const gap=60*[5,10,15][num(3)]
  const n=4+num(4),fixed=1+num(n-2)
  let t=3600
  const original=[]
  for(let i=0;i<n;i++){
    const r={id:i+1,title:'S'+(i+1),place:sites[num(sites.length)],points:1+num(5),fixed:i===fixed}
    if(i)t+=gap+seconds(original[i-1],r)+num(11)*60
    r.starts=t
    r.ends=t+=(15+num(21))*60
    original.push(r)
  }
  assert.ok(ok(original,gap))
  // Paired counterfactual. Keep exactly the same trip and moved place, change
  // which appointment is mandatory. No new random draws between the arms.
  const moved=fixed
  if(moveOptional){
    original[moved].fixed=false
    original[0].fixed=true
  }
  const choices=sites.filter(s=>s!==original[moved].place)
  const items=original.map((e,i)=>i===moved?{...e,place:choices[num(choices.length)]}:e)
  const wanted=new Set(items.filter(e=>!e.fixed).map(e=>e.id))
  const [opt,points]=exhaustive(items,gap)
  const answer=journeys(items,distance,gap,[],1,wanted).routes[0]
  const selected=answer?.rows??items.filter(e=>e.fixed)
  assert.ok(selected.includes(items.find(e=>e.fixed))&&ok(selected,gap))
  assert.deepEqual([retained(selected),utility(selected)],[opt,points])
  const chronological=insert(items,gap,order)
  const preference=insert(items,gap,(a,b)=>b.points-a.points||order(a,b))
  const a=retained(chronological),b=retained(preference)
  if(ok(items,gap)){counts.unchangedFeasible++;assert.equal(opt,n-1)}
  else counts.needsRepair++
  counts.oldStops+=n-1
  counts.maximum+=opt
  counts.byTime+=a
  counts.byPreference+=b
  counts.timeLoss+=Number(opt>a)
  counts.preferenceLoss+=Number(opt>b)
  counts.noFlexibleLeft+=Number(opt===0)
  counts.timeTieLowerUtility+=Number(opt===a&&points>utility(chronological))
  counts.preferenceTieLowerUtility+=Number(opt===b&&points>utility(preference))
  if(!example&&(opt>a||opt>b))example={run,gap,oldPlace:original[fixed].place,items,selected:selected.map(e=>e.id),chronological:chronological.map(e=>e.id),preference:preference.map(e=>e.id)}
}
return {counts,example}
}
console.log(JSON.stringify({seed:184,cases,sites:sites.length,small:capacities.filter(n=>n<20).length,total:capacities.length,mandatory:evaluate(false),optional:evaluate(true)},null,2))
