// No server, model, accounts or clock required. Invoke from repository root.
const fs = require('node:fs'), assert = require('node:assert/strict'), ts = require('typescript')
function load(name){
 const x={}
 const code=ts.transpile(fs.readFileSync('ui/src/services/'+name+'.ts','utf8'),{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2022})
 new Function('exports','require',code)(x,path=>load(path.slice(2)))
 return x
}
const {initial,merge,explicit,wantsPlan,manualBlock,meterLookup,candidates}=load('agentJourney')
const now=Date.parse('2026-12-15T08:00:00+08:00')/1000
const e=(id,hr,place='甲馆',extra={})=>({
 id,title:'阅读 '+id,place,starts:now+hr*3600,ends:now+(hr+1)*3600,phase:'live',
 capacity:2,booked:0,offered:0,deadline:now+hr*3600,...extra,
})
const a=e(1,1),b=e(2,2.5,'乙馆'),c=e(3,30),f=e(4,78),sa=e(5,97),su=e(6,121)
const defaults=initial(15),test=(rows,opts={})=>candidates(rows,opts.mine??[],now,
 {...defaults,...opts.filters},opts.busy??[],opts.skip??[],opts.lock??[],opts.interest??'',()=>opts.meters)
const ids=x=>x.routes[0]?.rows.map(r=>r.id)
assert.ok(wantsPlan('明天下午想运动',false))
assert.ok(wantsPlan('我周五下午临时有课，重新安排之前的行程。',true))
for(const q of ['帮我报名第一场','删除日程','查看活动安排','帮我签到','保存计划','退票'])assert.ok(!wantsPlan(q,true))
const tomorrow=merge(defaults,explicit('明天下午想运动，两场之间留半小时'))
assert.deepEqual(tomorrow,{...defaults,day:'tomorrow',period:'下午',theme:'运动',gap:30})
assert.deepEqual(merge(tomorrow,explicit('未来七天不限时段不限主题')),{...defaults,gap:30})
assert.throws(()=>merge(defaults,explicit('留121分钟')))
assert.throws(()=>merge(tomorrow,{...explicit('明天'),day:'invented'}))
assert.throws(()=>merge(tomorrow,explicit('排除运动')))
assert.deepEqual(ids(test([a,c,f,sa,su],{filters:{day:'weekend'}})),[5,6])
const slot=manualBlock('我周五下午临时有课，重新安排之前的行程。')
assert.deepEqual(slot,{day:'fri',period:'下午'})
assert.deepEqual(ids(test([a,c,f],{busy:[slot]})),[1,3])
assert.deepEqual(ids(test([a,c,f],{skip:[1],lock:[4]})),[3,4])
assert.match(test([a],{lock:[2]}).error,/锁定/)
const booked=[{event_id:4,state:'booked'}]
assert.deepEqual(test([a,f],{busy:[slot],mine:booked}).conflicts,[f.title])
assert.deepEqual(ids(test([a,b],{meters:1080})),[1,2])
assert.equal(test([a,b],{meters:1081}).routes[0].count,1)
assert.equal(test([a,b]).disconnected,true)
assert.equal(test([a,b],{lock:[1,2]}).routes.length,0)
assert.equal(test([a,b],{mine:[{event_id:1,state:'offered',expires:now+1}]}).routes.length,0)
assert.deepEqual(ids(test([a,b],{mine:[{event_id:1,state:'offered',expires:now}]})),[2])
assert.deepEqual(ids(test([a,e(2,1,'乙馆',{title:'运动'})],{interest:'运动'})),[2])
for(const change of [{public_catalog:0},{phase:'cancelled'},{booked:1,offered:1},{deadline:now},{register_at:now+1}]){
 assert.equal(test([{...a,...change}]).routes.length,0)
}
const distance=meterLookup(JSON.parse(fs.readFileSync('src/main/webapp/assets/upc-geo.json','utf8')))
assert.ok(distance('体育馆','南教楼')>0)
assert.equal(distance('未知入口','南教楼'),undefined)
assert.equal(distance('体育馆','体育馆'),0)
console.log('PASS intent, dates, user blocks, hard constraints, ticket windows, walking boundary and campus road network')
