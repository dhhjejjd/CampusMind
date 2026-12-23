// Development examples only. No cloud, personal data, real appointments or measured road lengths.
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict')
const {createHash}=require('node:crypto')
const {build,buildSync}=require('esbuild'),{chromium}=require('playwright-core')
const box={exports:{}}
const source=buildSync({stdin:{contents:"export * from './decision';export * from './arrival'",loader:'ts',resolveDir:path.resolve('ui/src/services')},platform:'node',format:'cjs',bundle:true,write:false})
new Function('module',source.outputFiles[0].text)(box)
const {readFacts,decide,availablePeer,arrival}=box.exports
const starts=Date.parse('2027-01-08T14:00:00+08:00')/1000,now=starts-480
const event={id:9,revision:2,phase:'live',title:'文献检索式练习',place:'讲堂群',peer_topic:'literature',starts,ends:starts+3600}
const slot={id:'test',starts,topic:'literature',mine:false,available:1}
const snapshot={now,slots:[slot],bookings:[]}
const previous={starts:now-3600,ends:now,source:'manual',place:'南教楼'}
const route=arrival(event,[previous],()=>864,1.2,2,now)
assert.equal(route.margin,-6)
const cases=[]
function test(text,expected,extra={},source='text'){
 const facts=readFacts(event,text,source,now)
 const out=decide({event,now,snapshot,calendar:[previous],route,facts,...extra})
 assert.equal(out.choice,expected,text+' / '+out.reason)
 assert.ok(out.evidence.every(x=>x.revision===2&&x.eventId===9&&x.at===(x.source==='peer'?(extra.snapshot??snapshot).now:now)&&(!x.span||text.slice(...x.span).length)))
 cases.push({text,source,choice:out.choice})
 return out
}
test('不能到场','askOnline')
test('没法到场','askOnline',{},'voice')
for(const raw of ['2027-01-08 14:00-15:00 不能到场','我在南教楼，无法到场','我从南教楼赶不到讲堂群'])
 test(raw,'askOnline')
for(const raw of ['不能到场，也不能参加线上','不能到场，线上也没空','我有课，不能上网也不能到场','我不能到场，不在线上参加'])
 test(raw,'otherTime')
for(const raw of ['我没有完全没空，只是不能到场','我没说完全没空','我能不能到场','只有前15分钟完全没空，后面可以来','我的同学完全没空，我可以到','朋友说他不能到场','我能到场，室友整段没空','小王完全没空，我可以到场','老李完全没空，我可以来','我爸完全没空','我哥完全没空','我同事完全没空','我姐不能到场','我爸说，完全没空','我哥说，完全没空','我爸说，完全没空，我可以到场',
 '班主任发来：不能到场','同行者表示。完全没空','朋友转述：不能到场'])
 test(raw,'askMeaning')
for(const raw of ['下个月不能到场','周末不能到场','两周后完全没空','2027-01-08 14:00 CET 不能到场'])
 test(raw,'askDate')
test('不能到场','check',{snapshot:{...snapshot,now:now-30}})
test('不能到场','askOnline',{snapshot:{...snapshot,now:now-29}})
test('完全没空','otherTime')
test('我完全没空','otherTime')
test('这整段完全没空','otherTime')
test('不想参加线上，不能到场','otherTime')
test('不确定能不能到场','askMeaning')
test('参加不了','askMeaning')
test('参加不了','check',{snapshot:undefined})
test('参加不了','otherTime',{meaning:'busy'})
test('参加不了','askOnline',{meaning:'away'})
test('参加不了','skip',{skipped:true})
test('没法到场','offer',{online:'yes'})
test('没法到场','otherTime',{online:'no'})
test('没法到场','check',{reserved:true})
test('完全没空','keep',{route:{type:'none'}},'image')
test('地点：体育馆','check',{},'image')
test('不了解','keep',{route:{type:'unknown'}})
const exact=test('活动时间：2027年1月8日 14:00至15:00，地点：讲堂群','askOnline',{},'image')
assert.equal(exact.evidence.find(x=>x.field==='date').value,'2027-01-08')
for(const text of ['下周五','明天下午','2027-02-29','1月8日','周日','14:00','2027年1月9日','2027-01-08 15:00','14:00 UTC','下午两点']){
 test(text,'askDate')
 test(text,'askOnline',{confirmedDate:true})
}
for(const raw of ['我不能走楼梯','我坐轮椅']){
 const result=test(raw,'check',{route:{...route,margin:5},snapshot:undefined})
 test(raw,'askOnline',{route:{...route,margin:5}})
 test(raw,'check',{snapshot:{...snapshot,slots:[{...slot,available:0}]}})
 assert.match(result.reason,/无障碍/)
}
test('下周五','skip',{skipped:true})
test('不能到场','expired',{now:starts})
for(const delta of [{revision:3},{id:10},{phase:'cancelled'},{starts:starts+60},{place:'南教楼'},{title:'文献检索上机'}])
 test('不能到场','expired',{event:{...event,...delta}})
test('不能到场','check',{calendar:[{starts,ends:starts+1}]})
test('不能到场','otherTime',{calendar:[{starts,ends:starts+3600}]})
test('不能到场','askOnline',{calendar:[{starts:starts+900,ends:starts+1200}]})
for(const invalid of [{available:0},{available:-1},{available:'1'},{starts:starts+1},{id:''},{mine:true},{topic:'travel'}])
 test('不能到场','check',{snapshot:{...snapshot,slots:[{...slot,...invalid}]}})
for(const bad of [{now:now-31},{now:now+31},{slots:null},{slots:[slot,{...slot,mine:true}]},
 {bookings:[{starts,topic:'travel',state:'accepted'}]},{bookings:[{starts:starts+3600,topic:'literature',state:'held',mentor:false}]}])
 test('不能到场','check',{snapshot:{...snapshot,...bad}})
for(const delta of [{peer_topic:undefined},{ends:starts+899},{title:'文献检索上机'}])
 assert.equal(availablePeer({...event,...delta},snapshot,now,[]),undefined)
assert.equal(availablePeer(event,snapshot,now,[previous]),slot)
const paper='📖 明天，不能到场'
const quote=readFacts(event,paper,'voice',now).evidence.find(x=>x.field==='intent')
assert.equal(paper.slice(...quote.span),'不能到场')
console.log('PASS',cases.length,'decisions and snapshot, evidence, interval and version checks')
// Replay one deliberately imperfect extraction per input. No model performance is inferred.
function paired(){
 const rows=[]
 for(const [raw,reading,quoted,truth] of [
  ['不能到场','away','不能到场','askOnline'],
  ['完全没空','away','完全没空','otherTime'],
  ['完全没空','busy','完全没空','otherTime'],
  ['不确定能不能到场','away','不能到场','askMeaning'],
  ['明天完全没空','busy','完全没空','askDate'],
  ['不能到场','busy','别的文字','askOnline']
 ]){
  const input={raw,source:'text',event,calendar:[previous],route,snapshot,now}
  const same=createHash('sha256').update(JSON.stringify(input)).digest('hex')
  const base=readFacts(event,raw,'text',now)
  const recorded={reading,quoted,revision:event.revision,offset:raw.indexOf(quoted)}
  const common={event,calendar:[previous],route,snapshot,now}
  const valid=recorded.revision===event.revision&&base.evidence.some(f=>
   f.source==='text'&&f.field==='intent'&&f.value===recorded.reading&&f.span&&
   f.span[0]===recorded.offset&&raw.slice(...f.span)===recorded.quoted)
  const single=()=>decide({...common,facts:{...base,readings:[recorded.reading]}}).choice
  const policy=decide({...common,facts:base}).choice
  const chosen=valid?single():'abstain'
  const branches={rules:policy,rawReplay:single(),checkedReplay:chosen,fusionReplay:valid?chosen:policy}
  assert.equal(policy,truth)
  rows.push({same,input,recorded,truth,branches})
 }
 assert.equal(rows[1].same,rows[2].same)
 assert.equal(rows[1].branches.rawReplay,'askOnline')
 assert.equal(rows[1].branches.checkedReplay,'abstain')
 assert.equal(rows[1].branches.fusionReplay,'otherTime')
 return rows
}
const replay=paired()

async function browserTest(){
 const style={code:''}
 const stub={name:'fixtures',setup(b){
  b.onResolve({filter:/^\.\.\/services\/(store|http)$/},()=>({path:'demo',namespace:'demo'}))
  b.onLoad({filter:/.*/,namespace:'demo'},()=>({contents:'export const useCampus=()=>window.fixture,sessionHeaders=async()=>({}),http={},form=()=>{}'}))
 }}
 const js=(await build({plugins:[stub,require('./child240.cjs')(style)],
  stdin:{resolveDir:path.resolve('ui/src/components'),loader:'ts',contents:`
   import {createApp,h,reactive} from 'vue'
   import {ElDialog,ElInput,ElButton,ElCheckbox} from 'element-plus'
   import Card from './ArrivalView.vue'
   const s=window.fixture=reactive({user:'fixture',role:'student',updated:window.time*1000,synced:1,events:[window.record],tickets:[],now:window.time})
   createApp({render(){return h(Card,{event:s.events[0],now:s.now,gap:2,meters:()=>864})}})
    .component('RouterLink',{props:['to'],render(){return h('a',{href:this.to},this.$slots.default())}})
    .component('ElDialog',ElDialog).component('ElInput',ElInput).component('ElButton',ElButton)
    .component('ElCheckbox',ElCheckbox).mount('main')`},
  bundle:true,write:false,platform:'browser',define:{'process.env.NODE_ENV':'"production"','import.meta.env.BASE_URL':'"/"'}})).outputFiles[0].text
 const browser=await chromium.launch(process.env.CAMPUS_BROWSER?{executablePath:process.env.CAMPUS_BROWSER}:{channel:'msedge'})
 const calls=[],errors=[],origin='https://example.invalid/'
 let fault='',resume
 try{
  const p=await browser.newPage({viewport:{width:320,height:760},reducedMotion:'reduce'})
  p.setDefaultTimeout(4200)
  p.on('pageerror',e=>errors.push(e.message))
  const css=['node_modules/element-plus/dist/index.css','ui/src/assets/styles/theme.css','ui/src/assets/styles/style.css'].map(x=>fs.readFileSync(x,'utf8')).join('\n')
  await p.route('**/*',async r=>{
   const req=r.request()
   if(req.url()===origin)return r.fulfill({contentType:'text/html; charset=utf-8',body:'<meta charset="utf-8"><style>'+css+style.code+'</style><main></main>'})
   if(!['xhr','fetch'].includes(req.resourceType()))return r.abort()
   calls.push([req.method(),req.url(),req.postData()])
   if(req.url()!==origin+'peer-study.jsp'||req.method()!=='GET'||req.postData()!==null)return r.abort()
   if(fault==='offline')return r.abort()
   if(fault==='delay')await new Promise(resolve=>{resume=resolve;setTimeout(resolve,2500)})
   await r.fulfill({json:snapshot}).catch(()=>{})
  })
  await p.goto(origin)
  await p.evaluate(([time,record])=>Object.assign(window,{time,record}),[now,event])
  await p.addScriptTag({content:js})
  const button=name=>p.getByRole('button',{name,exact:true})
  const action=async name=>button(name).click()
  const show=()=>p.locator('.toggle').click()
  const input=p.locator('aside textarea')
  const expect=choice=>p.locator('[data-choice="'+choice+'"]').waitFor()
  const fit=async()=>assert.ok(await p.locator('aside').evaluate(d=>d.scrollWidth<=d.clientWidth+1&&document.documentElement.scrollWidth<=innerWidth))
  await show()
  await expect('keep')
  await input.fill('完全没空')
  await expect('otherTime')
  await fit()
  await input.fill('下周五不能到场')
  await expect('askDate')
  await action('跳过')
  await expect('skip')
  await action('重新判断')
  await action('是，按活动时间')
  await expect('check')
  assert.equal(calls.length,0)
  await action('查同主题线上互助')
  await expect('askOnline')
  await fit()
  await action('有空，愿意了解')
  await expect('offer')
  assert.equal(await p.locator('[data-choice] a').getAttribute('href'),'/buddies')
  await p.evaluate(()=>fixture.now+=31)
  await expect('check')
  await p.evaluate(()=>fixture.now=window.time)
  await expect('check')
  await input.fill('参加不了')
  fault='offline'
  await action('查同主题线上互助')
  await p.getByText('未能核对线上时段',{exact:false}).waitFor()
  fault=''
  await action('查同主题线上互助')
  await expect('askMeaning')
  await action('整段没空')
  await expect('otherTime')
  await p.evaluate(()=>fixture.now+=31)
  await expect('otherTime')
  await p.evaluate(()=>fixture.now=window.time)
  await input.fill('不能到场')
  await p.evaluate(()=>fixture.tickets.push({event_id:9,state:'booked'}))
  await p.getByText('无法同时预约',{exact:false}).waitFor()
  assert.equal(await button('查同主题线上互助').count(),0)
  await p.evaluate(()=>{
   fixture.events.push({...fixture.events[0],id:10,starts:time+420,ends:time+960})
   fixture.tickets=[{event_id:10,state:'booked'}]
  })
  await input.fill('')
  await expect('check')
  await p.getByText('已有活动与开场时段冲突',{exact:false}).waitFor()
  await p.evaluate(()=>fixture.tickets=[])
  await input.fill('不能到场')
  fault='delay'
  const got=p.waitForRequest(origin+'peer-study.jsp')
  await action('查同主题线上互助')
  await got
  await p.evaluate(()=>fixture.events[0].revision++)
  await input.waitFor({state:'hidden'})
  if(resume)resume()
  await show()
  assert.equal(await input.inputValue(),'')
  await expect('keep')
  await action('识别图片')
  const dialog=p.getByRole('dialog',{name:'提取海报或课表文字'})
  await dialog.getByRole('textbox').fill('明天 完全没空')
  await action('插入草稿')
  await expect('askDate')
  await action('是，按活动时间')
  await expect('keep')
  await p.evaluate(row=>{
   sessionStorage.setItem('zx:private-calendar:v1',JSON.stringify({owner:fixture.user,slots:[row]}))
   window.dispatchEvent(new Event('zx-calendar-update'))
  },previous)
  await show()
  await p.getByText('至少差 6 分钟',{exact:false}).waitFor()
  await fit()
  await p.evaluate(()=>{sessionStorage.removeItem('zx:private-calendar:v1');window.dispatchEvent(new Event('zx-calendar-update'))})
  await show()
  await expect('keep')
  await input.fill('我坐轮椅')
  await expect('check')
  fault=''
  await action('查同主题线上互助')
  await expect('askOnline')
  assert.ok(!((await p.locator('aside').innerText()).includes('暂未找到')))
  await action('不考虑线上')
  await expect('otherTime')
  await p.evaluate(()=>fixture.now+=31)
  await expect('otherTime')
  await p.evaluate(()=>fixture.now=window.time)
  await input.fill('本人说明')
  await p.evaluate(()=>fixture.user='other')
  await input.waitFor({state:'hidden'})
  await show()
  assert.equal(await input.inputValue(),'')
  assert.ok(!await p.evaluate(()=>JSON.stringify([localStorage,sessionStorage]).includes('本人说明')))
  await p.evaluate(()=>fixture.now+=91)
  await button('重新核对').waitFor()
  await p.evaluate(()=>fixture.role='club')
  await p.locator('aside').waitFor({state:'hidden'})
  assert.deepEqual(errors,[])
  assert.deepEqual(calls,Array(5).fill(['GET',origin+'peer-study.jsp',null]))
  return {engine:browser.version(),width:320,requests:calls.length,errors}
 }finally{resume?.();await browser.close()}
}
browserTest().then(browser=>{
 if(process.argv[2])fs.writeFileSync(process.argv[2],JSON.stringify({cases,browser,replay,cloud:'not run'},null,2))
 console.log('PASS 320px, no calendar, skip, deadline, late read, offline, busy ticket, draft isolation and calendar removal',browser)
}).catch(e=>{console.error(e);process.exitCode=1})
