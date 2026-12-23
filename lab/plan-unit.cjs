const ts=require('typescript'),fs=require('fs'),assert=require('node:assert/strict')
const load=(name)=>{
 const source=fs.readFileSync('ui/src/services/'+name+'.ts','utf8')
 const x={}
 new Function('exports','require',ts.transpile(source,{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2022}))(x,()=>load('places'))
 return x
}
const {plan}=load('itinerary'),now=1800000000
function event(id,start,end,place='体育馆'){
 return {id,starts:now+start*60,ends:now+end*60,place,deadline:now+30,title:'校园接力跑',capacity:5,booked:0,phase:'live'}
}
const a=event(1,10,60),b=event(2,75,100,'讲堂群'),c=event(3,74,95,'讲堂群')
const run=(items,t=[],pref='')=>plan(items,t,now,null,15,pref,[]).map(x=>x.id)
assert.deepEqual(run([a,b]),[1,2])
assert.deepEqual(run([a,c]),[1])
assert.deepEqual(run([a,c],[{event_id:1,state:'offered',expires:now+1}]),[])
assert.deepEqual(run([a,c],[{event_id:1,state:'offered',expires:now}]),[3])
assert.deepEqual(run([a,c],[{event_id:1,state:'booked'}]),[])
assert.deepEqual(run([{...a,booked:4,offered:1},{...c,deadline:now}]),[])
assert.deepEqual(run([a,{...c,title:'阅读交流'}],[],'阅读'),[3])
assert.deepEqual(run([a,event(4,60,70)]),[1,4])
console.log('PASS 8 deterministic checks')
const parse=load('itinerary').parsePlan
const first=parse('明天下午想运动，两场之间留半小时')
assert.deepEqual(first,{day:1,period:'下午',theme:'运动',gap:30})
assert.deepEqual(parse('换成今天',first),{...first,day:0})
assert.equal(parse('帮我报名 #37',first),undefined)
assert.equal(parse('帮我签到',first),undefined)
assert.deepEqual(plan([a,event(4,60,70)],[],now,null,15,'',[],{day:null,theme:'',period:'',gap:15}).map(e=>e.id),[1])
console.log('PASS 5 assistant checks')
