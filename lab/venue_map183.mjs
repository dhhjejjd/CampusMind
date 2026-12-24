// Only synthetic data, only mocked browser requests. No listening server.
import {build} from 'vite'
import vue from '@vitejs/plugin-vue'
import {chromium} from 'playwright-core'
import assert from 'node:assert/strict'
import fs from 'node:fs'
import path from 'node:path'
const entry=path.resolve('ui/src/fixture183.js')
const bundle=await build({configFile:false,logLevel:'warn',define:{'process.env.NODE_ENV':'"production"'},
 plugins:[vue(),{name:'offline-fixture',enforce:'pre',resolveId(id){if([entry,'./store','./http'].includes(id))return id},load(id){
 if(id==='./store')return 'export const useCampus=()=>window.mock'
 if(id==='./http')return 'export const http={},form=()=>{throw Error("No writes")}'
 if(id===entry)return `
 import {createApp,h,KeepAlive} from 'vue'
 import {createRouter,createMemoryHistory,RouterView} from 'vue-router'
 import MapPage from './Map.vue'
 import Edit from './ReviewActions.vue'
 import places from './venueExtensions.json'
 import ElementPlus from 'element-plus'
 import 'element-plus/dist/index.css'
 const router=createRouter({history:createMemoryHistory(),routes:[{path:'/map',component:MapPage},{path:'/events',component:Edit}]})
 window.mock={role:'club',user:'club',catalog:[],venues:places.map(v=>({...v,availability:'open'})),synced:Date.now()-performance.now()}

 createApp({render(){return h(RouterView,null,{default:({Component})=>Component?h(KeepAlive,null,()=>Component):null})}}).use(ElementPlus).use(router).mount('#app')
 router.push('/map')
 `}}],
 build:{write:false,cssCodeSplit:false,lib:{entry,name:'Offline',formats:['iife']}}})
const assets=[bundle].flat()[0].output
const html='<!DOCTYPE html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><style>'+assets.find(e=>e.fileName.endsWith('.css')).source+'*{box-sizing:border-box}body{font:16px system-ui;margin:12px;color:#1f2638;--muted:#48546a;--line:#d8d9e4;--el-color-primary:#5146e5;--el-color-primary-light-9:#eeedff;--surface:white;--soft:#f2f3f8;--el-color-danger:#aa3300}</style><div class="business" id="app"></div><script src="/fixture.js"></script></html>'
const out=process.env.OUT183||'work/next183'
fs.mkdirSync(out,{recursive:true})
const b=await chromium.launch({args:['--enable-unsafe-swiftshader'],...(process.env.CAMPUS_BROWSER?{executablePath:process.env.CAMPUS_BROWSER}:{channel:'msedge'})})
try{
for(const width of [1366,390]){
 const p=await b.newPage({viewport:{width,height:900},serviceWorkers:'block'})
 p.on('pageerror',e=>console.error(e.message))
 p.setDefaultTimeout(7500)
 await p.route('**/*',r=>{
  const file=new URL(r.request().url()).pathname
  if(file==='/')return r.fulfill({contentType:'text/html',body:html})
  if(file==='/fixture.js')return r.fulfill({contentType:'text/javascript',body:assets.find(x=>x.type==='chunk').code})
  if(file==='/assets/campus-geo.json')return r.fulfill({contentType:'application/json',body:fs.readFileSync('src/main/webapp/assets/campus-geo.json')})
  return r.abort()
 })
 await p.goto('http://fixture.invalid/')

 await p.locator('.space').waitFor()
 assert.ok(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1))
 const labels=p.locator('.space g[role=button]')
 await labels.first().waitFor()
 await p.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve))))
 // Each caption has a transparent 44px touch target and a smaller visual plate.
 const boxes=await labels.evaluateAll(all=>all.map(e=>e.getBoundingClientRect().toJSON()))
 const pois=JSON.parse(fs.readFileSync('src/main/webapp/assets/campus-geo.json','utf8')).pois
 const names=await labels.evaluateAll(all=>all.map(e=>e.getAttribute('aria-label')))
 assert.equal(pois.length,13)
 assert.equal(new Set(names).size,boxes.length)
 assert(names.every(name=>pois.some(poi=>poi.name===name)))
 assert(boxes.every(b=>b.height>=43.9))
 if(width===1366)assert.equal(boxes.length,13)
 else assert.ok(boxes.length>=10,'mobile map lost too many labels')
 const selector=p.getByLabel('定位到校园地点',{exact:true})
 assert.deepEqual((await selector.locator('option').allTextContents()).slice(1).sort(),pois.map(poi=>poi.name).sort())
 for(const poi of pois.filter(poi=>!names.includes(poi.name))){
  await selector.selectOption({label:poi.name})
  await p.locator('.space').getByRole('button',{name:poi.name,exact:true}).waitFor()
 }
 await p.getByRole('button',{name:'复位',exact:true}).click()
 for(const [i,a] of boxes.entries())for(const b of boxes.slice(i+1))assert.ok(a.left>=b.right||a.right<=b.left||a.bottom<=b.top||a.top>=b.bottom)
 await p.screenshot({path:out+'/overview-'+width+'.png'})
 const name=width===1366?'文理楼':'五人制足球场',seats=width===1366?24:10
 await p.getByRole('navigation').getByText(name,{exact:true}).click()
 await p.locator('.place-note').first().waitFor()
 const threeButton=p.getByRole('button',{name:'3D 校园',exact:true})
 const fallbackButton=p.getByRole('button',{name:'启用 3D',exact:true})
 if(await fallbackButton.isVisible()) await fallbackButton.click()
 else await threeButton.click()
 await p.locator('.space canvas').waitFor()
 await p.waitForTimeout(550)
 await p.screenshot({path:out+'/mapped-'+width+'.png'})
 const hostHere=p.locator('.host-here')
  await hostHere.waitFor({state:'visible'})
  // The surrounding 3D view can keep updating while the button itself is ready.
  // Scroll deterministically, then keep the real dialog and capacity assertions.
  await hostHere.evaluate(el=>el.scrollIntoView({block:'center'}))
 await p.waitForTimeout(250)
 await hostHere.click({force:true})
 const dialog=p.getByRole('dialog')
 await dialog.getByText('此处报名上限',{exact:false}).waitFor()
 assert.ok((await dialog.innerText()).includes(name))
 assert.equal(Number(await dialog.getByRole('spinbutton').inputValue()),seats)
 await dialog.getByRole('spinbutton').fill('38')
 await dialog.getByRole('spinbutton').blur()
 await dialog.getByText('改为 '+seats+' 人').click()
 assert.equal(Number(await dialog.getByRole('spinbutton').inputValue()),seats)
 await p.screenshot({path:out+'/prefill-'+width+'.png'})
 console.log('PASS synthetic club map, 3D scene, prefilled place, capacity correction',width)
 await p.close()
}
}finally{await b.close()}
