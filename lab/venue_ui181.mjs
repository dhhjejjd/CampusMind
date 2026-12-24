// Only synthetic data, only mocked browser requests. No listening server.
import {build} from 'vite'
import vue from '@vitejs/plugin-vue'
import {chromium} from 'playwright-core'
import assert from 'node:assert/strict'
import fs from 'node:fs'
import path from 'node:path'
const entry=path.resolve('ui/src/fixture181.js')
const bundle=await build({configFile:false,logLevel:'warn',define:{'process.env.NODE_ENV':'"production"'},
 plugins:[vue(),{name:'offline-fixture',resolveId(id){if(id===entry)return entry},load(id){if(id===entry)return `
 import {createApp,ref} from 'vue'
 import VenueDesk from './components/services/VenueDesk.vue'
 import './assets/styles/services.css'
 import {h} from 'vue'
 const events=ref(window.seed.events)
 window.change=()=>{events.value[0].revision++}
 window.show=ref(true)
 const request=async(path,init)=>{
   const r=await fetch('/api/'+path,init)
   if(!r.ok)throw Error((await r.json()).error)
   return r
 }
 createApp({render(){ return window.show.value?h(VenueDesk,{events:events.value,request,kind:window.seed.kind,role:window.seed.kind==='club'?'owner':'admin',updated:window.seed.now*1000,changes:[],onRefresh:()=>window.refreshes=(window.refreshes||0)+1}):null }}).mount('#app')`}}],
 build:{write:false,cssCodeSplit:false,lib:{entry,name:'Offline',formats:['iife']}}})
const assets=[bundle].flat()[0].output
const html='<!DOCTYPE html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><style>'+assets.find(e=>e.fileName.endsWith('.css')).source+'body{font:16px system-ui;margin:12px;color:#1f2638;--muted:#48546a;--line:#d8d9e4;--el-color-primary:#5146e5;--el-color-primary-light-9:#eeedff;--surface:white;--soft:#f2f3f8;--el-color-danger:#aa3300}</style><div class="business" id="app"></div><script src="/fixture.js"></script></html>'
const out=process.env.OUT181||'work/venue181'
fs.mkdirSync(out,{recursive:true})
const b=await chromium.launch({...(process.env.CAMPUS_BROWSER?{executablePath:process.env.CAMPUS_BROWSER}:{channel:'msedge'})})
try{
for(const [width,kind] of [[1366,'club'],[390,'admin'],[320,'club']]){
 const p=await b.newPage({viewport:{width,height:900},serviceWorkers:'block'})
 p.setDefaultTimeout(4500)
 const calls=[],errors=[]
 p.on('pageerror',e=>errors.push(e.message))
 const now=1800000000
 const events=[11,22,33].map(id=>({id,owner:id===33?'other':'owner',phase:'live',starts:now+1800,ends:now+5500,place:'体育馆',revision:7,title:'交流会 '+id,booked:34,capacity:120}))
 await p.addInitScript(seed=>{window.seed=seed},{events,kind,now})
 let mode='default'
 let pending
 await p.route('**/*',async route=>{
  const req=route.request(),url=new URL(req.url())
  if(url.origin!=='https://fixture.invalid'){errors.push('External request');return route.abort()}
  const ok=(json,status=200)=>route.fulfill({json,status})
  if(url.pathname==='/')return route.fulfill({body:html,contentType:'text/html'})
  if(url.pathname==='/fixture.js')return route.fulfill({body:assets.find(e=>e.type==='chunk').code,contentType:'application/javascript'})
  if(url.pathname==='/assets/campus-geo.json')return route.fulfill({path:path.resolve('src/main/webapp/assets/campus-geo.json')})
  const op=url.pathname.slice(5),id=+url.searchParams.get('id')
  calls.push({op,id,method:req.method(),query:Object.fromEntries(url.searchParams),body:Object.fromEntries(new URLSearchParams(req.postData()||''))})
  if(op==='venueDirectory')return ok([])
  if(op==='venueImpact'){
   if(mode==='delay')await new Promise(resolve=>pending=resolve)
   if(mode==='changed')return ok({error:'场次已更新'},409)
   const base={venueId:'a',venueVersion:3,starts:now+1800,ends:now+5500,seats:140,capacity:120,blockers:[],warnings:[],canPreview:false,
    impact:mode==='hidden'?null:{sample:50,assessed:40,unknown:10,conflicts:10,paired:40,newConflicts:0,resolved:0}}
   const other=mode==='hidden'?null:{...base.impact,conflicts:20,paired:20,newConflicts:10,resolved:null}
   return ok({eventId:id,revision:mode==='mismatch'?88:Number(url.searchParams.get('revision')),checkedAt:now,scope:kind==='club'?'owned':'campus',threshold:10,notes:['只比较获授权的已发布场次。'],
    scenarios:[{...base,kind:'current',place:'体育馆'},
    {...base,kind:'venue',place:'讲堂群',venueId:'b',impact:other,canPreview:kind==='club'},
    {...base,kind:'venue',place:'图书馆东馆',venueId:'c',blockers:['条件不满足']},
    {...base,kind:'delay',place:'体育馆',starts:now+3000,ends:now+6700}]})
  }
  if(op==='venuePreview')return ok({preview:'opaque-fixture',place:'讲堂群',held:34,affected:36,expires:mode==='expired'?now:now+300})
  if(op==='venueSubmit')return ok({ok:true})
  errors.push(op);return route.abort()
 })
 await p.goto('https://fixture.invalid/')
 const panel=p.locator('.impact')
 const dropdown=panel.getByLabel('待换场活动')
 const compare=()=>panel.locator('form button').click()
 const picks=panel.locator('.choices button')
 const preview=panel.getByText('预览换至讲堂群',{exact:true})
 const submit=panel.getByText('确认预览并提交',{exact:true})
 const select=async id=>dropdown.selectOption(String(id))
 const overflow=async()=>assert.ok(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth))
 assert.equal(await dropdown.locator('option').count(),kind==='club'?3:4)
 await select(11)
 await panel.getByLabel('必需设施').fill('投影')
 await compare()
 await panel.getByText(/852 米/).waitFor()
 assert.deepEqual(calls.at(-1).query,{id:'11',revision:'7',needs:'投影'})
 assert.equal(await picks.count(),4)
 assert.equal(await panel.locator('tbody tr').nth(4).locator('td').last().textContent(),'20')
 assert.equal(await panel.locator('tbody tr').last().locator('td').last().textContent(),'—')
 assert.equal(await panel.locator('tbody tr').last().locator('td').first().textContent(),'0')
 assert.equal(await panel.locator('a[href^="#/map"]').getAttribute('href'),'#/map?venue='+encodeURIComponent('讲堂群'))
 await overflow();await p.screenshot({path:out+'/venue-'+width+'.png',fullPage:true})
 await panel.getByLabel('避开已标注台阶').check()
 await panel.getByText(/没有已核实的连通道路/).waitFor()
 for(const i of [0,2,3]){
  await picks.nth(i).click()
  assert.equal(await preview.count(),0)
  if(i===2)assert.equal(await panel.locator('a[href^="#/map"]').count(),0)
 }
 assert.equal(calls.filter(c=>c.method==='POST').length,0)
 if(kind==='admin'){
  await picks.nth(1).click()
  assert.equal(await preview.count(),0)
 }else{
  await picks.nth(1).click();await preview.click();await submit.waitFor()
  assert.deepEqual(calls.at(-1).body,{revision:'7',needs:'投影',venue:'b',venueVersion:'3'})
  assert.equal(calls.at(-1).op,'venuePreview')
  await panel.getByLabel('必需设施').fill('白板')
  assert.equal(await submit.count(),0)
  mode='expired';await compare();await preview.click()
  await panel.getByText(/数据已过期/).waitFor()
  mode='hidden';await compare();await panel.getByText(/暂无可展示/).waitFor()
  assert.equal(await panel.locator('table').count(),0)
  await preview.click();await submit.click();await panel.getByText(/已提交校方/).waitFor()
  assert.equal(await p.evaluate(()=>window.refreshes),1)
  mode='mismatch';await compare();await panel.getByText(/与当前场次不一致/).waitFor()
  mode='changed';await compare();await panel.getByText('场次已更新',{exact:true}).waitFor()
  mode='delay';await compare()
  for(let i=0;i<100&&!pending;i++)await new Promise(r=>setTimeout(r,10))
  assert.ok(pending)
  await select(22);mode='default';await compare();await preview.waitFor();pending()
  await preview.click();await submit.waitFor();assert.equal(calls.at(-1).id,22)
  await p.evaluate(()=>window.change()) // other event
  assert.equal(await submit.count(),1)
  await select(11);assert.equal(await submit.count(),0)
  mode='matching'
  await compare();await preview.click();await submit.waitFor()
  await p.evaluate(()=>window.change())
  assert.equal(await submit.count(),0)
  await panel.getByText(/场次或条件已变化/).waitFor()
  assert.equal(calls.filter(c=>c.op==='venueSubmit').length,1)
 }
 assert.deepEqual(errors,[])
 await p.close()
 console.log('PASS mock venue',kind,width,'read only, privacy, map, version and approval boundary')
}
}finally{await b.close()}
