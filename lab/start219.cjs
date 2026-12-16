const {chromium}=require('playwright-core')
const assert=require('node:assert/strict')
;(async()=>{
 const b=await chromium.launch({executablePath:process.env.CAMPUS_BROWSER})
 try {
  for(const url of ['**/index-*.js','**/Login-*.js','**/Login-*.js']){
   const p=await b.newPage({viewport:{width:390,height:844}})
   let failed=0,loads=0
   p.on('request',r=>{if(r.isNavigationRequest())loads++})
   const permanent=url.includes('Login')&&process.env.TEST_LIMIT==='yes'
   await p.route(url,r=>permanent||loads===1?r.abort().then(()=>failed++):r.continue())
   await p.goto(process.env.CAMPUS_UI_URL+'/#/login')
   if(permanent){
    await p.locator('#campus-loading a:visible').waitFor()
    await p.waitForTimeout(3700)
    assert.equal(loads,2)
    assert(failed>=2)
    await p.unroute(url)
    await p.locator('#campus-loading a').click()
   }
   await p.getByPlaceholder('输入校园账号').waitFor({timeout:12000})
   assert.equal(await p.locator('#campus-loading').count(),0)
   assert(failed>0)
   assert.equal(loads,permanent?3:2)
   console.log('PASS',url,permanent?'manual retry after two failures':'one automatic retry')
   await p.close()
   if(url.includes('Login')) process.env.TEST_LIMIT='yes'
  }
 }finally{await b.close()}
})().catch(e=>{console.error(e.message);process.exitCode=1})
