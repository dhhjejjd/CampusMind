const {chromium}=require('playwright-core')
const assert=require('node:assert/strict')
async function main(){
 const browser=await chromium.launch({executablePath:process.env.CAMPUS_BROWSER})
 try{
  const p=await browser.newPage({locale:'en-US',timezoneId:'America/Chicago'})
  p.setDefaultTimeout(12000)
  let recent=[]
  await p.route('**/api/board',r=>r.fulfill({json:{updated:Date.now(),events:[{place:'体育馆',title:'空场',booked:0,waiting:0,arrived:0}],trend:[],recent}}))
  await p.goto(process.env.CAMPUS_UI_URL+'/#/screen')
  await p.getByText('暂无参与数据').waitFor()
  await p.getByText('近一小时暂无签到记录').waitFor()
  assert.equal(await p.locator('.trend canvas,.ring canvas').count(),0)
  assert.match(await p.locator('.screenstatus').innerText(),/最近同步 [0-2][0-9]:[0-5][0-9]:[0-5][0-9]/)
  recent=[{place:'体育馆',at_time:Date.UTC(2026,11,1,13,37,3)/1000,n:1}]
  await p.reload()
  await p.locator('.feed time').waitFor()
  assert.equal(await p.locator('.feed time').first().innerText(),'21:37:03')
  console.log('PASS empty donut, empty trend, Shanghai 24-hour time in US locale')
 }finally{await browser.close()}
}
main().catch(e=>{console.error(e.message);process.exitCode=1})
