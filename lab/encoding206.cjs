// Isolate legacy container headers from OS locale. No external requests or user data.
const {chromium}=require('playwright-core')
const assert=require('node:assert/strict')
const fs=require('node:fs')
const path=require('node:path')
const root=path.resolve(__dirname,'../src/main/webapp')
async function main(){
  const browser=await chromium.launch({executablePath:process.env.CAMPUS_BROWSER,headless:true})
  try {
    for(const entry of ['index.html','ui-dist/index.html']){
      const html=fs.readFileSync(path.join(root,entry))
      assert.equal(html.subarray(0,3).toString('hex'),'efbbbf')
      for(const legacy of [true,false]){
        const page=await browser.newPage()
        await page.route('**/*',route=>{
          const p=new URL(route.request().url()).pathname
          if(p==='/')return route.fulfill({contentType:'text/html;charset=ISO-8859-1',body:legacy?html.subarray(3):html})
          if(p==='/assets/attendance.js')return route.fulfill({contentType:'application/javascript',body:fs.readFileSync(path.join(root,'assets/attendance.js'))})
          return route.abort()
        })
        await page.goto('http://campus.invalid/')
        await page.addScriptTag({url:'/assets/attendance.js'})
        const observed=await page.evaluate(()=>[document.characterSet,window.campusAttendance.open.toString().includes('查找签到记录')])
        assert.deepEqual(observed,legacy?['windows-1252',false]:['UTF-8',true])
        console.log('PASS',entry,legacy?'control':'release',...observed)
        await page.close()
      }
    }
  } finally {await browser.close()}
}
main().catch(e=>{console.error(e.message);process.exitCode=1})
