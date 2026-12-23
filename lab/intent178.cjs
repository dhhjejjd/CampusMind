const assert=require('node:assert/strict')
const path=require('node:path'),fs=require('node:fs')
const dir=fs.existsSync(path.join(__dirname,'preciseIntent.ts'))?__dirname:path.resolve(__dirname,'../ui/src/services')
const mod={exports:{}}
new Function('module',require('esbuild').buildSync({entryPoints:[path.join(dir,'preciseIntent.ts')],bundle:true,write:false,platform:'node'}).outputFiles[0].text)(mod)
const {parsePreciseIntent:parse}=mod.exports
const epoch=t=>Date.parse(t+'+08:00')/1000
const now=epoch('2026-12-15T08:00:00')
const example='明天14:10我从南教楼下课，17:30前必须到体育馆值班，避开台阶，帮我安排摄影活动。'
const initial=parse(example,now).intent
const depart=epoch('2026-12-16T14:10:00'),arrive=epoch('2026-12-16T17:30:00')
assert.deepEqual(initial,{day:'tomorrow',from:'南教楼',to:'体育馆',departAt:depart,arriveBy:arrive,theme:'摄影',via:[],avoidSteps:true})
Object.freeze(initial.via)
Object.freeze(initial)
function planned(q,prev){
 const r=parse(q,now,prev)
 assert.equal(r.kind,'plan',q+' '+JSON.stringify(r))
 return r.intent
}
assert.deepEqual(planned('明天下午两点十分从南教楼下课，下午五点半前到体育馆值班，不走楼梯，安排摄影活动'),initial)
const second=planned('改为14:30下课',initial)
assert.deepEqual(second,{...initial,departAt:depart+1200})
const third=planned('取消值班约束',second)
assert.deepEqual(third,{day:'tomorrow',departAt:depart+1200,from:'南教楼',theme:'摄影',via:[],avoidSteps:true})
assert.deepEqual(planned('不用避开台阶',third),{...third,avoidSteps:false})
assert.deepEqual(planned('避开台阶',planned('可以走楼梯',initial)),initial)
assert.deepEqual(planned('改成后天',initial),{...initial,day:'after',departAt:depart+86400,arriveBy:arrive+86400})
assert.deepEqual(planned('改为周三',initial),initial)
assert.deepEqual(planned('间隔改为30分钟',initial),{...initial,gap:30})
assert.deepEqual(planned('从南教楼出发',initial),initial)
assert.deepEqual(planned('取消出发时间约束',initial),{day:'tomorrow',arriveBy:arrive,to:'体育馆',theme:'摄影',via:[],avoidSteps:true})
assert.deepEqual(planned('请安排明天14:10到17:30的摄影活动'),{day:'tomorrow',departAt:depart,arriveBy:arrive,theme:'摄影',via:[],avoidSteps:false})
assert.equal(planned('明天下午14:10:03下课').departAt,depart+3)
assert.equal(planned('明天１４：１０下课').departAt,depart)
assert.equal(planned('明天14:10从南教楼出发，预留0分钟').gap,0)
assert.equal(planned('明天14:10从南教楼出发，预留120分钟').gap,120)
assert.equal(planned('2026-12-16 14:10 下课').departAt,depart)
assert.equal(planned('12月16号 14:10 下课').departAt,depart)
assert.equal(planned('周三14:10下课').departAt,depart)
assert.equal(planned('周天14:10下课').day,'sun')
assert.equal(planned('周日14:10下课').day,'sun')
assert.equal(planned('下周一14:10下课').day,'mon')
assert.equal(planned('今天08:01从南教楼出发').departAt,now+60)
assert.equal(planned('明天17:30到体育馆值班').arriveBy,arrive)
for(const s of ['14:10下课','明天两点下课','明天3:30下课','明天25:00下课','明天14:99下课','明天14:9下课',
 '明天14:10:60下课','明天下午12:05下课','今天07:59从南教楼出发','今天08:00到体育馆值班','明天从南教楼出发',
 '明天14:10从未知楼出发','明天14:10从图书馆出发','明天14:10从图书馆东馆出发','明天14:10下课最晚到体育馆',
 '明天14:10下课，17:30前到岗','明天14:10下课，17:30到实验室值班','明天14:10下课，17:30到体育馆值班，途经田径场',
 '请安排明天14:10到17:30活动，无障碍','明天14:10下课，半小时后到体育馆','明天14:10下课，缓冲121分钟',
 '明天14:10下课，明天14:00从讲堂群出发','明天14:10下课，后天17:30到体育馆','下周二14:10下课',
 '2026-02-29 14:10下课','明天14:10下课，明天14:10前到体育馆','明天14:10下课，想参加摄影或音乐活动',
 '明天14:10左右下课','明天14:10下课，但是记不清','明天下午13:00下课，上午08:00到体育馆',
 '明天14:10下课，17:30前到体育馆，带同学','明天14:10下课，我要先去南教楼','明天14:10下课，14:20-15:00有事']){
 const r=parse(s,now)
 assert.equal(r.kind,'clarify',s+' '+JSON.stringify(r))
 assert.ok(r.question.length)
}
for(const s of ['明天14:10下课，帮我报名','明天14:10帮我退票','取消值班','帮我签到','换岗','我要查看手机号','保存计划',
 '今天天气如何','我是谁','查看票夹','你好','周五下午有课','未来七天排活动','换成明天'])assert.equal(parse(s,now).kind,'skip',s)
for(const s of ['退票','今天天气如何','明天审批活动','报名','换岗','取消值班','周五下午有课'])assert.equal(parse(s,now,initial).kind,'skip',s)
assert.equal(parse(example,NaN).kind,'clarify')
assert.equal(parse(example,now*1000).kind,'clarify')
assert.equal(parse('改成14:20',now,initial).kind,'clarify')
assert.equal(parse('改为15:00下课',now+2*86400,initial).kind,'clarify')
assert.equal(parse('1月1号14:10下课',epoch('2026-12-31T23:52:00')).intent.departAt,epoch('2027-01-01T14:10:00'))
assert.doesNotMatch(JSON.stringify(parse('明天14:10下课，私人内容XXX',now)),/XXX/)
console.log('PASS intent: precise time, Beijing day boundaries, multi-turn edits, ambiguity, hard constraints, action separation and conservative unknowns')
