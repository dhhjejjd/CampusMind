// Synthetic isolated browser test for the actual ticket nav and date/time controls.
const assert = require('node:assert/strict')
const path = require('node:path')
const fs = require('node:fs')
const { parse } = require('vue/compiler-sfc')
const { buildSync } = require('esbuild')
const { chromium } = require('playwright-core')
const dir = path.resolve(__dirname,'../ui/src')
const read = f => fs.readFileSync(path.join(dir,f),'utf8')
const plan = read('components/services/CampusPlan.vue')
const events = read('views/Events.vue')
const pick = (s,re) => {const m=s.match(re); assert(m);return m[0]}
const nav = pick(events,/<nav class="pocket-tabs"[\s\S]*?<\/nav>/)
const controls = pick(plan,/<div class="plan-window">[\s\S]*?<\/div>/)
const template = '<div class="panel student-plan">'+nav+'<div class="plan-builder">'+controls+'</div></div>'
const style = [plan,events].flatMap(s=>parse(s).descriptor.styles.map(x=>x.content)).join('\n')
const bundle = buildSync({
 stdin:{resolveDir:dir,loader:'ts',contents:`
 import { createApp } from 'vue/dist/vue.esm-bundler.js'
 import { ElDatePicker,ElTimePicker } from 'element-plus'
 import { pocketTabs,pocketFor,badgeFor } from './services/ticketView'
 window.classify=pocketFor; window.badge=badgeFor
 const app=createApp({components:{ElDatePicker,ElTimePicker},
 data:()=>({date:'2026-12-15',days:7,begin:'08:00',end:'22:00',duration:90,
   pocketTabs,alias:null,pocket:'all',pocketRows:[],archive:false}),
 methods:{selectPocket(k){this.pocket=k}},template:${JSON.stringify(template)}})
 window.view=app.mount('main')
 `},platform:'browser',bundle:true,write:false,define:{'process.env.NODE_ENV':'"production"'}
}).outputFiles[0].text
async function main(){
 const browser=await chromium.launch({executablePath:process.env.CAMPUS_BROWSER,headless:true})
 try{
 const page=await browser.newPage({locale:'en-US'})
 page.setDefaultTimeout(5000)
 await page.setContent('<main class="business"></main>')
 await page.addStyleTag({path:require.resolve('element-plus/dist/index.css')})
 await page.addStyleTag({content:[read('assets/styles/style.css'),read('assets/styles/services.css'),style].join('\n')})
 await page.addScriptTag({content:bundle})
 assert.deepEqual(await page.evaluate(()=>['booked','offered','waiting','in','expired','cancelled'].map(s=>classify(s,false))),['upcoming','waiting','waiting','done','all','all'])
 assert.deepEqual(await page.evaluate(()=>['booked','in','offered'].map(s=>classify(s,true))),['all','done','all'])
 assert.deepEqual(await page.evaluate(()=>['open','pending','cancelled','ended'].map(badge)),['positive','attention','negative','neutral'])
 for(const width of [320,390,1440]){
  await page.setViewportSize({width,height:820})
  const tabs=page.locator('.pocket-tabs button')
  assert.equal(await tabs.count(),4)
  for(const [index,key] of ['all','upcoming','waiting','done'].entries()){
    await tabs.nth(index).click()
    assert.equal(await page.evaluate(()=>view.pocket),key)
    assert((await tabs.nth(index).boundingBox()).height>=44)
  }
  const fields=page.locator('.plan-window input')
  assert.deepEqual(await fields.evaluateAll(xs=>xs.map(x=>x.value)),['2026年12月15日','08:00','22:00','90'])
  assert((await fields.first().boundingBox()).width<=282)
  assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth))
  console.log('PASS wallet classes and 24h planning inputs',width)
 }
 // Focus mounts the spinner, which selects the hour segment. Finish that transition
 // before selecting all, otherwise a single fill can prepend to the old value.
 const begin=page.locator('.plan-window input').nth(1)
 await begin.click()
 await page.locator('.el-time-panel:visible').waitFor()
 await begin.press('ControlOrMeta+a')
 assert.ok(await begin.evaluate(el=>document.activeElement===el&&el.selectionStart===0&&el.selectionEnd===el.value.length))
 await page.keyboard.insertText('09:35')
 assert.equal(await begin.inputValue(),'09:35')
 await begin.press('Enter')
 await page.waitForFunction(()=>view.begin==='09:35')
 await page.locator('.el-time-panel:visible').waitFor({state:'hidden'})
 await page.locator('.plan-window input').last().focus()
 assert.equal(await begin.inputValue(),'09:35')
 assert.deepEqual(await page.evaluate(()=>[view.begin,view.end]),['09:35','22:00'])
 console.log('PASS edited value preserved in HH:mm')
 }finally{await browser.close()}
}
main().catch(e=>{console.error(e);process.exitCode=1})
