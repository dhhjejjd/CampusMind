// Isolated synthetic fixtures only.
const assert=require('node:assert/strict')
const load=(name)=>{
 const m={exports:{}}
 new Function('module',require('esbuild').buildSync({entryPoints:['ui/src/services/'+name+'.ts'],platform:'node',bundle:true,write:false}).outputFiles[0].text)(m)
 return m.exports
}
const {conflict}=load('timeWindow')
const {candidates,initial}=load('agentJourney')
const {parsePreciseIntent}=load('preciseIntent')
const now=Date.parse('2026-12-15T08:00:00+08:00')/1000
const {intent}=parsePreciseIntent('明天14:10我从南教楼下课，17:30前必须到体育馆值班，避开台阶，帮我安排摄影活动。',now)
const rules={intent,slots:[]}
const row={title:'摄影展',id:7,starts:intent.departAt+1000,ends:intent.arriveBy-1000,place:'讲堂群',phase:'live',deadline:intent.departAt,capacity:40,booked:0}
const paths=()=>120
const test=(e,rs=rules)=>conflict(e,rs,paths,15)
assert.equal(test(row),'')
assert.match(test({...row,starts:row.starts-1}),/出发时间不足/)
assert.match(test({...row,ends:row.ends+1}),/到达时间不足/)
assert.match(conflict(row,rules,()=>undefined,0),/路线待核实/)
const busy={source:'ics',starts:row.starts-50,ends:row.starts}
assert.equal(test(row,{slots:[busy]}),'')
assert.match(test(row,{slots:[{...busy,ends:busy.ends+1}]}),/重叠/)
assert.match(test(row,{slots:[{...busy,place:'体育馆'}]}),/出发时间不足/)
const solve=(rs)=>candidates([row],[],now,{...initial(15),day:intent.day,theme:'摄影'},[],[],[],'',paths,[],[],rs)
assert.equal(solve(rules).routes[0].count,1)
assert.equal(solve({...rules,slots:[{...busy,ends:busy.ends+1}]}).routes.length,0)
assert.equal(solve({...rules,intent:{...intent,arriveBy:row.ends}}).routes.length,0)
const {restoreCalendar,writeCalendar}=load('calendarMemory')
const store=new Map()
global.sessionStorage={setItem:(k,v)=>store.set(k,v),getItem:k=>store.get(k),removeItem:k=>store.delete(k)}
writeCalendar('A',[busy],false)
assert.equal(restoreCalendar('A'),null)
writeCalendar('A',[busy],true)
assert.deepEqual(restoreCalendar('A'),[busy])
assert.equal(restoreCalendar('B'),null)
assert.equal(restoreCalendar('A'),null)
assert.equal(writeCalendar('A',[{...busy,summary:'secret'}],true),false)
console.log('PASS arrival/departure second boundaries, incomplete paths, private intervals, real candidate pruning, tab isolation and minimal fields')
