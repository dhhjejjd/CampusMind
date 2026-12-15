const {chromium}=require('playwright-core'),assert=require('node:assert/strict')
;(async()=>{
 const b=await chromium.launch({executablePath:process.env.CAMPUS_BROWSER})
 try{
 const p=await b.newPage({viewport:{width:1440,height:960}})
 p.setDefaultTimeout(12000)
 await p.goto(process.env.CAMPUS_UI_URL+'/#/screen')
 await p.locator('.geoview summary').click()
 await p.locator('.route select').nth(1).selectOption({label:'讲堂群'})
 const result=p.locator('.geoview p[aria-live]')
 console.log(await result.innerText())
 await p.locator('.geoview polyline').waitFor()
 await p.screenshot({path:process.env.OUT+'/geo.png'})
 await p.getByText('3D 校园',{exact:true}).click()
 await p.locator('.geoview canvas').waitFor()
 await p.waitForTimeout(600)
 await p.screenshot({path:process.env.OUT+'/geo3.png'})
 await p.getByText('平面分布',{exact:true}).click()
 await p.locator('.route select').nth(1).selectOption({label:'北门'})
 assert.match(await result.innerText(),/换一个/)
 for(const width of [390,768,1440]){
 await p.setViewportSize({width,height:900})
 await p.waitForTimeout(300)
 assert.equal(await p.evaluate(()=>document.documentElement.scrollWidth),width)
 }
 console.log('PASS map route, 3D, same point and responsive layout')
 }finally{await b.close()}
})()
