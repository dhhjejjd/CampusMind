// Measure actual browser response sizes, including route-dependent imports.
const { chromium } = require('playwright-core')
const assert = require('node:assert/strict')
async function run(){
 const browser=await chromium.launch({executablePath:process.env.CAMPUS_BROWSER})
 try {
  const page=await browser.newPage({viewport:{width:1440,height:930}})
  page.setDefaultTimeout(10000)
  const errors=[]
  page.on('pageerror',e=>errors.push(e.name))
  await page.goto(process.env.CAMPUS_UI_URL+'/#/login',{waitUntil:'networkidle'})
  await page.getByPlaceholder('输入校园账号').waitFor()
  const result=await page.evaluate(()=>{
   const entries=[...performance.getEntriesByType('resource'),...performance.getEntriesByType('navigation')]
     .filter(e=>new URL(e.name).origin===location.origin)
   const path=e=>new URL(e.name).pathname
   const bytes=rows=>rows.reduce((sum,e)=>sum+e.encodedBodySize,0)
   const entry=entries.find(e=>e.name===document.querySelector('script[type=module][src]').src)
   return {requests:entries.length,entryJS:entry.decodedBodySize,
    initialCSS:entries.filter(e=>path(e).endsWith('.css')).reduce((n,e)=>n+e.decodedBodySize,0),
    encodedBytes:bytes(entries),jsBytes:bytes(entries.filter(e=>path(e).endsWith('.js'))),
    heavy:entries.some(e=>/\/(charts-|GeoScene-|activities-|scenes-|tessdata|ocr\/)/.test(path(e)))}
  })
  console.log(JSON.stringify(result))
  assert.deepEqual(errors,[])
  assert(!result.heavy)
  assert(result.entryJS>0&&result.entryJS<=350000)
  assert(result.initialCSS>0&&result.initialCSS<=150000)
  assert(result.encodedBytes>0&&result.encodedBytes<=1500000)
  console.log('PASS desktop login static entry budgets')
 }finally{await browser.close()}
}
run().catch(e=>{console.error(e.message);process.exitCode=1})
