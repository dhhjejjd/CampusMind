const {chromium}=require('playwright-core'),fs=require('fs'),assert=require('node:assert/strict')
const {CAMPUS_BROWSER,CAMPUS_UI_URL:url,CAMPUS_UI_ACCOUNTS,OUT}=process.env
;(async()=>{
const b=await chromium.launch({executablePath:CAMPUS_BROWSER})
try{
for(const user of ['club','admin']){
 const p=await b.newPage({viewport:{width:1366,height:850}})
 p.setDefaultTimeout(6500)
 const click=name=>p.getByRole('button',{name,exact:true}).first().click()
 await p.goto(url)
 await p.getByPlaceholder('输入校园账号').fill(user)
 await p.getByPlaceholder('输入密码',{exact:true}).fill(JSON.parse(fs.readFileSync(CAMPUS_UI_ACCOUNTS))[user])
 await click('登录')
 await p.waitForURL('**/#/home')
 await p.route('**/canvas.jsp?*',async route=>{
 const res=await route.fetch()
 assert.equal(res.status(),200)
 const data=await res.json()
 assert.equal(data.editable,user==='club')
 data.objects=[
 {id:'a',title:'核对会场和音响',lead:'场务组',stage:'进行中',category:'设备',due_day:'2024-01-01',revision:1},
 {id:'b',title:'组织志愿者彩排',lead:'',stage:'待办',category:'人员',dependency:'a',due_day:'',revision:1}]
 await route.fulfill({response:res,json:data})
 })
 await p.goto(url+'/#/planning')
 await p.locator('.kanban button').first().waitFor()
 await p.locator('.prep-filters button').filter({hasText:'等待前置'}).click()
 assert.equal(await p.locator('.kanban button').count(),1)
 await p.locator('.kanban button').first().click()
 const d=p.locator('.el-drawer:visible')
 await d.waitFor()
 if(user==='club'){
 await d.locator('.el-select').last().click()
 await p.locator('.el-select-dropdown__item:visible').getByText('完成',{exact:true}).first().click()
 assert(await d.getByRole('button',{name:'核对修改'}).isDisabled())
 }else{
 assert(await d.locator('input').first().evaluate(e=>e.readOnly))
 assert.equal(await d.getByText('核对修改').count(),0)
 }
 await d.locator('.el-drawer__close-btn').click()
 await d.waitFor({state:'hidden'})
 await p.locator('.prep-filters button').first().click()
 for(const width of [1366,390,320]){
 await p.setViewportSize({width,height:844})
 await p.waitForTimeout(320)
 assert(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1))
 await p.screenshot({path:OUT+'/fixture-'+user+width+'.png'})
 }
 await click('返回活动详情')
 await p.locator('.el-drawer:visible h1').waitFor()
 await click('进入筹备')
 await p.locator('.kanban').waitFor()
 console.log('PASS fixture',user)
 await p.close()
}
}finally{await b.close()}
})()
