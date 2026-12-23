// Synthetic account identities, real Vue SFC and origin-isolated browser storage. No real service.
const {build}=require('esbuild')
const {chromium}=require('playwright-core')
const assert=require('node:assert/strict')
const path=require('node:path')
async function main(){
 const style={code:''}
 const js=(await build({plugins:[require('./child240.cjs')(style)],stdin:{
   resolveDir:path.resolve(__dirname,'../ui/src/components'),loader:'ts',
   contents:`import {createApp,h,ref} from 'vue'
   import Practice from './Practice.vue'
   import {exercises,deviceKey} from '../services/practice'
   const owner=ref('mockA'), concept=ref('boundary')
   window.switchTo=(who,key)=>{owner.value=who;concept.value=key}
   window.exercises=exercises
   window.deviceKey=deviceKey
   createApp({render:()=>h(Practice,{owner:owner.value,concept:concept.value})}).mount('main')`},
   bundle:true,platform:'browser',write:false,define:{'process.env.NODE_ENV':'"production"'}})).outputFiles[0].text
 const b=await chromium.launch(process.env.CAMPUS_BROWSER?{executablePath:process.env.CAMPUS_BROWSER}:{channel:'msedge'})
 try{
  const ctx=await b.newContext({viewport:{width:320,height:790},timezoneId:'America/Chicago'})
  const leaks=[], errors=[]
  const url='https://example.invalid/'
  await ctx.route('**/*',route=>{
   if(route.request().url()===url)return route.fulfill({contentType:'text/html',body:'<meta charset="utf-8"><style>'+style.code+'</style><main></main>'})
   leaks.push(route.request().resourceType())
   return route.abort()
  })
  async function page(){
   const p=await ctx.newPage()
   p.setDefaultTimeout(4000)
   p.on('pageerror',e=>errors.push(e.name))
   await p.goto(url)
   await p.evaluate(()=>{Date.now=()=>Date.UTC(2026,9,10,15,59,59)})
   await p.addScriptTag({content:js})
   return p
  }
  const p=await page(), button=n=>p.getByRole('button',{name:n,exact:true})
  const agree='同意在本机保留并换题复习', revoke='撤回并删除本机复习'
  await button(agree).waitFor()
  const empty=async()=>assert.equal(await p.evaluate(()=>localStorage.length),0)
  await empty()
  const first=await p.evaluate(()=>window.exercises)
  for(const [key,data] of Object.entries(first)){
   await p.evaluate(c=>window.switchTo('mockA',c),key)
   await button(agree).click()
   await button(revoke).waitFor()
   assert.equal(await p.getByText(data.question).count(),0)
   const row=await p.evaluate(()=>JSON.parse(Object.values(localStorage)[0]))
   assert.deepEqual(Object.keys(row).sort(),['concept','day'])
   assert.equal(row.concept,key)
   await p.evaluate(()=>window.switchTo('mockB',undefined))
   await button(revoke).waitFor({state:'hidden'})
   await p.evaluate(async()=>{
    await window.deviceKey('mockB')
    Date.now=()=>Date.UTC(2026,9,10,16)
    window.switchTo('mockA',undefined)
   })
   await p.getByText(data.question).waitFor()
   await button(data.options[1-data.correct]).click()
   await p.getByText(/再想想/).waitFor()
   assert.ok(await button(data.options[data.correct]).isDisabled())
   assert.ok(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth))
   const peer=await page()
   await peer.getByRole('button',{name:revoke}).click()
   await peer.close()
   await button(revoke).waitFor({state:'hidden'})
   await empty()
   await p.evaluate(()=>{Date.now=()=>Date.UTC(2026,9,10,15,59,59)})
  }
  await p.evaluate(()=>window.switchTo('mockA','and'))
  await button(agree).click()
  await button(revoke).waitFor()
  await p.evaluate(()=>{Date.now=()=>Date.UTC(2026,9,18,16);document.dispatchEvent(new Event('visibilitychange'))})
  await empty()
  await p.evaluate(async()=>{
   const key=await window.deviceKey('mockA')
   localStorage.setItem(key,JSON.stringify({concept:'__proto__',day:Math.floor(Date.now()/86400000)}))
   document.dispatchEvent(new Event('visibilitychange'))
  })
  await empty()
  assert.deepEqual(leaks,[])
  assert.deepEqual(errors,[])
  console.log('PASS five concepts, optional consent, no network, account swap, Shanghai midnight, feedback, peer removal, expiry and invalid local record at 320px')
 }finally{await b.close()}
}
main().catch(e=>{console.error(e);process.exitCode=1})
