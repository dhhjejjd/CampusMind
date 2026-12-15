const {chromium}=require('playwright-core'),fs=require('fs'),assert=require('node:assert/strict')
const {CAMPUS_BROWSER,CAMPUS_UI_URL:url,CAMPUS_UI_ACCOUNTS,OUT}=process.env
;(async()=>{
const b=await chromium.launch({executablePath:CAMPUS_BROWSER})
try{
for(const user of ['club','gate']){
 const p=await b.newPage({viewport:{width:1366,height:850}})
 p.setDefaultTimeout(6500)
 const click=name=>p.getByRole('button',{name,exact:true}).first().click()
 await p.goto(url)
 await p.getByPlaceholder('输入校园账号').fill(user)
 await p.getByPlaceholder('输入密码',{exact:true}).fill(JSON.parse(fs.readFileSync(CAMPUS_UI_ACCOUNTS))[user])
 await click('登录')
 await p.waitForURL('**/#/home')
 await p.goto(url+'/#/events?'+(user==='club'?'tasks':'gate')+'=1')
 if(user==='club'){
 await click('新建活动')
 await p.getByPlaceholder('请输入活动名称').fill('冬日校园读书会')
 const fields=p.locator('.schedule input')
 await fields.first().fill('2027-03-02T16:00')
 assert.match(await fields.nth(1).inputValue(),/^2027-03-02T17:00/)
 await click('90 分钟')
 await click('提前 1 天')
 assert.match(await fields.nth(1).inputValue(),/^2027-03-02T17:30/)
 assert.match(await fields.last().inputValue(),/^2027-03-01T16:00/)
 await fields.first().fill('2027-03-02T18:00')
 await p.getByText('结束时间须晚于开始时间').waitFor()
 await fields.first().fill('2027-03-02T16:00')
 await click('取消')
 await p.locator('.schedule').waitFor({state:'hidden'})
 await click('新建活动')
 assert.equal(await p.getByPlaceholder('请输入活动名称').inputValue(),'冬日校园读书会')
 await p.locator('.el-dialog:visible .el-select').click()
 await p.locator('.el-select-dropdown__item:visible').filter({hasText:'图书馆东馆'}).first().click()
 }else{
 const tabs=p.locator('.shift-tabs button')
 await tabs.first().waitFor()
 const counts=(await tabs.locator('b').allTextContents()).map(Number)
 assert.equal(counts[0],counts[1]+counts[2])
 for(const i of [1,2,0]){
 await tabs.nth(i).click()
 assert.equal(await tabs.nth(i).getAttribute('aria-pressed'),'true')
 assert.equal(await p.locator('.el-table__row').count(),Math.min(counts[i],10))
 }
 const search=p.getByPlaceholder('搜索活动、入口或场馆')
 await search.fill('不存在的任务zzzz')
 assert.equal(await tabs.first().locator('b').innerText(),'0')
 await search.fill('南教楼入口')
 assert.equal(Number(await tabs.first().locator('b').innerText()),await p.locator('.el-table__row').count())
 await search.fill('')
 console.log('tasks',counts)
 }
 for(const width of [1366,320,390]){
 await p.setViewportSize({width,height:844})
 await p.waitForTimeout(400)
 assert.ok(await p.evaluate(()=>[document.documentElement,...document.querySelectorAll('.event-application,.shift-tabs')].every(el=>el.scrollWidth<=el.clientWidth+1)))
 await p.screenshot({path:OUT+'/'+user+width+'.png'})
 }
 console.log('PASS',user)
 await p.close()
}
}finally{await b.close()}
})()
