const { chromium } = require('playwright-core')
const assert = require('node:assert/strict')
const path = require('node:path')
async function main(){
 const b=await chromium.launch({executablePath:process.env.CAMPUS_BROWSER})
 try{
  const p=await b.newPage({locale:'en-US',timezoneId:'America/Chicago'})
  p.setDefaultTimeout(12000)
  await p.route('**/api/board',r=>r.fulfill({json:{updated:Date.now(),events:[],entries:[],recent:[],trend:[]}}))
  await p.route('**/assets/campus-geo.json',r=>r.fulfill({path:path.resolve('src/main/webapp/assets/campus-geo.json')}))
  await p.goto(process.env.CAMPUS_UI_URL+'/#/screen')
  const svg=p.locator('svg.space')
  const labels=svg.locator('g[role=button]')
  await labels.first().waitFor()
  for(const width of [320,390,768,1440]){
   await p.setViewportSize({width,height:930})
   await p.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(()=>r()))))
   const boxes=await labels.evaluateAll(els=>els.map(el=>el.querySelector('rect').getBoundingClientRect().toJSON()))
   assert.ok(boxes.length>=3)
   for(const [i,a] of boxes.entries()){
    assert.ok(a.height>=43.9)
    for(const b of boxes.slice(i+1)) assert.ok(a.right<=b.left||b.right<=a.left||a.bottom<=b.top||b.bottom<=a.top)
   }
   console.log('PASS',width,boxes.length,'non-overlapping targets')
  }
  const initial=await svg.getAttribute('viewBox')
  await p.getByLabel('放大地图').click()
  assert.notEqual(initial,await svg.getAttribute('viewBox'))
  await p.getByLabel('定位到校园地点').selectOption({label:'体育馆'})
  await p.locator('.map h2').getByText('体育馆').waitFor()
  await p.getByRole('button',{name:'复位',exact:true}).click()
  await p.waitForFunction(v=>document.querySelector('svg.space').getAttribute('viewBox')===v,initial)
  console.log('PASS zoom, place focus and reset')
 }finally{await b.close()}
}
main().catch(e=>{console.error(e.message);process.exitCode=1})
