const assert=require('node:assert/strict')
const {buildSync}=require('esbuild')
function bundle(name){
 const {outputFiles}=buildSync({entryPoints:['ui/src/services/'+name+'.ts'],platform:'node',bundle:true,write:false})
 const out={exports:{}}
 new Function('module',outputFiles[0].text)(out)
 return out.exports
}
const {assess,changes}=bundle('planReview')
const {initial,candidates}=bundle('agentJourney')
const t=Date.parse('2026-12-15T08:00:00+08:00')/1000
const row=(id,place,delta)=>({id,place,title:'阅读 '+id,revision:1,starts:t+delta,ends:t+delta+3600,
 capacity:4,phase:'live',offered:0,booked:0,deadline:t+delta})
const a=row(1,'甲',100),b=row(2,'乙',4700),c=row(3,'甲',100)
const plan={revision:5,eligible:true,saved:[a,b]}
const inspect=(events,options={})=>assess(plan,events,options.tickets||[],options.shifts||[],t,15,()=>options.meters).flatMap(x=>x.reasons)
assert.deepEqual(inspect([a,b],{meters:120}),[])
assert.match(inspect([a,b],{meters:121})[0],/步行/)
assert.match(inspect([a,b])[0],/路线待核实/)
assert.match(inspect([a])[0],/不可见/)
assert.match(inspect([{...a,place:'丙'},b])[0],/地点已调整/)
assert.match(inspect([{...a,starts:t+30},b])[0],/时间已调整/)
assert.match(inspect([{...a,deadline:t},b])[0],/截止/)
assert.match(inspect([{...a,waiting:1},b])[0],/候补/)
const shift={starts:a.ends-1,ends:a.ends+30,phase:'live',stage:'accepted'}
assert.match(inspect([a,b],{meters:0,shifts:[shift]})[0],/岗位/)
assert.deepEqual(inspect([a,b],{meters:0,shifts:[{...shift,starts:a.ends}]}),[])
assert.match(inspect([a,b,c],{meters:0,tickets:[{event_id:3,state:'booked'}]})[0],/冲突/)
const solve=(shifts,lock=[])=>candidates([a,b,c],[],t,initial(15),[],[],lock,'',()=>120,[3],shifts)
assert.deepEqual(solve([]).routes[0].rows.map(x=>x.id),[3,2])
assert.deepEqual(solve([shift]).routes[0].rows.map(x=>x.id),[2])
assert.deepEqual(solve([shift],[1]).routes,[])
const diff=changes(plan.saved,[{...b,revision:2},c])
assert.equal(diff.added[0].id,3)
assert.equal(diff.removed[0].id,1)
assert.equal(diff.updated[0].id,2)
assert.equal(plan.saved[1].revision,1)
console.log('PASS plan risk classification, seat waitlist, exact transfer time, duties, lock, preference and immutable diff')
