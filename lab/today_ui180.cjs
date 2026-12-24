// Synthetic in-memory store and transport, real Vue SFC, router and CSS. Never calls the live app.
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict')
const {parse,compileScript,compileStyle}=require('vue/compiler-sfc'),{build}=require('esbuild')
const {chromium}=require('playwright-core')
const dir=path.resolve(__dirname,'../ui/src/components'),filename=path.join(dir,'PlanPulse.vue'),id='data-v-cm180'
const {descriptor,errors}=parse(fs.readFileSync(filename,'utf8'),{filename})
assert.equal(errors.length,0)
const compiled=compileScript(descriptor,{id,inlineTemplate:true,genDefaultAs:'Pulse'})
const style=compileStyle({filename,source:descriptor.styles[0].content,id,scoped:true})
assert.equal(style.errors.length,0)
const mock=`
import {createApp,h,reactive} from 'vue'
import {createRouter,createMemoryHistory} from 'vue-router'
const t=Date.UTC(2026,11,15,1)/1000
const e=(id,title,place,start,end)=>({id,title,place,starts:t+start,ends:t+end,deadline:t+start-1,revision:2,phase:'live'})
const events=[e(1,'晨练','田径场',-1800,-60),e(2,'海洋遥感与能源探索','南教楼',1500,3600),e(3,'摄影工作坊','图书馆总馆',4000,6500),e(4,'羽毛球训练','体育馆',7200,8400)]
const s0=reactive({user:'synthetic',role:'student',synced:t*1000-performance.now(),updated:t*1000,events,moves:[{event_id:2}],tickets:[{event_id:1,state:'in'},{event_id:2,state:'booked'},{event_id:4,state:'offered',expires:t+300}],load:async()=>{}})
const plan0={revision:1,reviewedAt:t,eligible:true,gap:10,avoidSteps:true,saved:[{...events[1],place:'讲堂群',revision:1},events[2]],liveVersions:{2:2,3:2},risks:{2:['地点已调整'],3:[]}}
window.reviews=0
window.mode='ok'
window.refresh=()=>window.dispatchEvent(new Event('zx-plan-changed'))
window.bump=(dt)=>{s0.synced=(t+dt)*1000-performance.now();s0.updated=(t+dt)*1000;plan0.reviewedAt=t+dt}
window.event=(changes)=>Object.assign(s0.events[1],changes)
const useCampus=()=>s0
const http={async get(path){
 if(path!=='/compat/personal-plan?review=1')throw Error('unexpected path')
 if(window.mode==='fail')throw Error('offline')
 if(window.mode==='late')return new Promise(resolve=>{window.late=()=>resolve({data:{...plan0,revision:20}})})
 return {data:structuredClone(plan0)}
}}
const router=createRouter({history:createMemoryHistory(),routes:[{path:'/:pathMatch(.*)*',component:{render:()=>null}}]})
window.where=()=>router.currentRoute.value.fullPath
Pulse.__scopeId='data-v-cm180'
router.push('/home').then(()=>createApp({render:()=>h(Pulse,{now:t,onReview:()=>window.reviews++})}).use(router).mount('main'))
`
async function main(){
 const app=(await build({plugins:[require('./child240.cjs')(style)],stdin:{resolveDir:dir,loader:'ts',contents:compiled.content.replace(/import [^\n]+ from ['"](?:\.\.\/services\/)?(store|http)['"]/g,'')+'\n'+mock},
 bundle:true,platform:'browser',write:false,define:{'process.env.NODE_ENV':'"production"'}})).outputFiles[0].text
 const b=await chromium.launch({...(process.env.CAMPUS_BROWSER?{executablePath:process.env.CAMPUS_BROWSER}:{channel:'msedge'})})
 try{
 const p=await b.newPage({viewport:{width:1200,height:860}}),network=[],issues=[]
 p.setDefaultTimeout(4500)
 await p.route('**/*',async route=>{
  const url=route.request().url()
  if(url==='https://fixture.invalid/')return route.fulfill({contentType:'text/html',body:'<meta charset="utf-8"><style>:root{--muted:#566782;--line:#dfe6f0;--surface:#fff;color:#202b3d;background:#f4f7fc}.dark{--muted:#b7c5d8;--line:#34445a;--surface:#182239;color:#efeff1;background:#080f19;--el-color-primary:#95baff}body{font:14px system-ui;margin:16px}'+style.code+'</style><main></main>'})
  if(url==='https://fixture.invalid/assets/campus-geo.json')return route.fulfill({json:{pois:[{name:'田径场',anchor:1,gap:0},{name:'南教楼',anchor:2,gap:0},{name:'讲堂群',anchor:3,gap:0}],roads:[[1,2,'path'],[1,3,'path']],points:{1:[0,0],2:[180,0],3:[36,0]}}})
  network.push(url);return route.abort()
 })
 p.on('pageerror',e=>issues.push(e.message))
 await p.goto('https://fixture.invalid/')
 await p.addScriptTag({content:app})
 const pulse=p.locator('.plan-pulse'),btn=name=>pulse.getByRole('button',{name,exact:true})
 await pulse.getByText(/场需要核对/).waitFor()
 await pulse.getByText('今日下一场').waitFor()
 await pulse.getByText(/建议最晚/).waitFor()
 assert.match(await pulse.innerText(),/09:12:30/)
 assert.match(await pulse.innerText(),/提前 2 分钟/)
 const href=async name=>pulse.getByRole('link',{name}).getAttribute('href')
 assert.equal(await href('查看电子票'),'/events?id=2&wallet=1')
 assert.equal(await href('核对新地点'),'/notices')
 assert.match(decodeURI(await href('3D 校园地图')),/venue=南教楼&view=3d&avoid=1/)
 await btn('看计划').click()
 await pulse.getByText(/第 1 版/).waitFor()
 await btn('小知帮我重排').click()
 assert.equal(await p.evaluate(()=>window.reviews),1)
 assert.match(await pulse.innerText(),/仅计划 · 未报名/)
 assert.match(await pulse.innerText(),/讲堂群/)
 for(const width of [1200,640,390,320]){
  await p.setViewportSize({width,height:850})
  await p.evaluate(width=>document.documentElement.classList.toggle('dark',width<=390),width)
  assert.ok(await pulse.evaluate(el=>el.scrollWidth<=el.clientWidth+1))
  assert.equal(await pulse.evaluate(el=>getComputedStyle(el).getPropertyValue('--amber').trim()),width<=390?'#ffce90':'#914710')
  if(process.env.TODAY180_SHOTS)await pulse.screenshot({path:path.join(process.env.TODAY180_SHOTS,'synthetic-'+width+'.png')})
 }
 await p.evaluate(()=>window.dispatchEvent(new Event('offline')))
 await pulse.getByText(/行程暂未同步/).waitFor()
 assert.equal(await pulse.locator('.departure-change').count(),0)
 assert.equal(await pulse.locator('.seat-invite button,.actions a,.review').count(),0)
 await p.evaluate(()=>{window.mode='fail';window.refresh()})
 await pulse.getByText('重试同步').waitFor()
 await p.evaluate(()=>{window.mode='late';window.refresh()})
 await p.waitForFunction(()=>!!window.late)
 await p.evaluate(()=>{window.mode='ok';window.refresh();window.late()})
 await pulse.locator('.review').waitFor()
 await pulse.getByText(/第 1 版/).waitFor()
 assert.doesNotMatch(await pulse.innerText(),/第 20 版/)
 await p.evaluate(()=>window.event({revision:3}))
 await pulse.getByText(/场次数据有更新/).first().waitFor()
 assert.equal(await pulse.locator('.actions a').count(),0)
 assert.equal(await pulse.locator('.departure-change').count(),0)
 await p.evaluate(()=>{window.event({revision:2});window.bump(300);window.refresh()})
 await pulse.locator('.actions a').first().waitFor()
 assert.match(await pulse.innerText(),/提前 2 分钟/)
 assert.equal(await pulse.locator('.seat-invite button').count(),0)
 await p.evaluate(()=>{window.bump(0);window.refresh()})
 await pulse.locator('.seat-invite button').click()
 await p.waitForFunction(()=>window.where()==='/events?id=4&wallet=1')
 assert.deepEqual(network,[]);assert.deepEqual(issues,[])
 console.log('PASS today_ui180: real Vue, Edge 1200/640/390/320, dark, review, map/notice/ticket/offer links, offline, late/inconsistent responses, expiry')
 }finally{await b.close()}
}
main().catch(e=>{console.error(e);process.exitCode=1})
