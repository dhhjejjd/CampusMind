const {chromium}=require('playwright-core'), assert=require('node:assert/strict')
const {pathToFileURL}=require('node:url'),path=require('node:path'),fs=require('node:fs')
;(async()=>{
 const b=await chromium.launch({channel:'msedge'})
 try{
 const p=await b.newPage({offline:true,viewport:{width:390,height:844}})
 p.setDefaultTimeout(3000)
 await p.goto(pathToFileURL(path.resolve('competition/study.html')).href)
 assert(await p.isDisabled('#start'))
 await p.check('#consent')
 await p.selectOption('#order','BA')
 await p.click('summary')
 assert.equal(await p.locator('tr').count(),7)
 assert(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth))
 for (let i=0;i<2;i++) {
  await p.click('#start');await p.click('#stop')
  for(const field of ['clicks','errors','hints'])await p.fill('[name='+field+']','0')
  for(const field of ['success','feasible','accept'])await p.selectOption('[name='+field+']','是')
  await p.click('#save')
 }
 const [file]=await Promise.all([p.waitForEvent('download'),p.click('#export')])
 const rows=fs.readFileSync(await file.path(),'utf8').split(/\r?\n/).map(r=>r.split(','))
 assert.equal(rows.length,3); assert.equal(rows[1][3],'B');assert.equal(rows[2][3],'A')
 assert.equal(rows[2][10],'不适用');assert.equal(rows[1][0],rows[2][0]);await file.delete()
 await p.uncheck('#consent')
 assert(await p.isDisabled('#export')); assert(await p.isDisabled('#start'))
 console.log('Study form offline: consent, BA, synthetic pair, CSV and withdrawal passed')
 }finally{await b.close()}
})()
