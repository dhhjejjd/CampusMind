// Offline decision contract. Run from repository root.
const assert = require('node:assert/strict')
const {buildSync} = require('esbuild')
function load(file){
 const mod={exports:{}}
 const js=buildSync({entryPoints:['ui/src/services/'+file+'.ts'],platform:'node',bundle:true,write:false})
 new Function('module',js.outputFiles[0].text)(mod)
 return mod.exports
}
const {candidates,initial,meterLookup}=load('agentJourney')
const {localPatch}=load('planPatch')
const {newDeparture,journeys}=load('journey')
const graph=require('../src/main/webapp/assets/upc-geo.json')
const standard=meterLookup(graph),avoid=meterLookup(graph,true)
const now=Date.parse('2026-12-15T06:00:00+08:00')/1000
const row=(id,delta=id*2400)=>({id,title:'阅读 '+id,place:'讲堂群',revision:1,starts:now+delta,ends:now+delta+1200,phase:'live',booked:0,waiting:0,deadline:now+delta,capacity:4})
for(const n of [4,6,20]){
 const saved=Array.from({length:n},(_,i)=>row(i+1))
 const ids=saved.map(x=>x.id)
 const result=candidates(saved,[],now,initial(15),[],[],[1],'',standard,ids)
 assert.ok(result.routes.length)
 for(const r of result.routes)assert.deepEqual(r.rows.map(x=>x.id),ids)
 const other=candidates([...saved,row(21),row(22),row(23),row(24)],[],now,initial(15),[],[],[],'',standard,ids)
 assert.equal(other.routes[0].count,Math.min(n+3,20))
}
const today=row(1),later=row(2),tomorrow={...row(3,90000),place:'图书馆东馆'}
const cast=[today,later,tomorrow]
const snapshot={revision:1,saved:cast,eligible:true}
const inspect=(items,events,locks=[],tickets=[])=>localPatch(snapshot,items,events,tickets,now,{...initial(15),day:'today'},[],locks)
assert.deepEqual(inspect([today],cast).preserveIds,[3])
assert.deepEqual(inspect([today],[today,{...later,revision:2},tomorrow]).preserveIds,[2,3])
assert.deepEqual(inspect([today],cast,[],[{event_id:2,state:'booked'}]).preserveIds,[2,3])
assert.ok(inspect([today],cast,[2]).error)
assert.deepEqual(inspect([today,later],cast,[2]).lockedIds,[2])
assert.equal(standard('体育馆','讲堂群'),852)
assert.equal(avoid('体育馆','讲堂群'),undefined)
const from={...today,place:'体育馆'}
assert.equal(journeys([from,later],standard,0,[1,2]).routes.length,1)
assert.equal(journeys([from,later],avoid,0,[1,2]).routes.length,0)
assert.equal(journeys([from,tomorrow],avoid,0,[1,3]).routes[0].walk,0)
const nearMidnight=now+17*3600
assert.equal(newDeparture(nearMidnight,nearMidnight+14399),false)
assert.equal(newDeparture(nearMidnight,nearMidnight+14400),true)
assert.equal(newDeparture(now,now+14400),false)
console.log('PASS saved 4/6/20, new limit, pinned, partial preserve, ticket snapshot, changed snapshot, no stairs and overnight boundaries')
