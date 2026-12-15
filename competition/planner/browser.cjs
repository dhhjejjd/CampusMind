const {chromium}=require('playwright-core'),assert=require('node:assert/strict'),{pathToFileURL}=require('node:url'),path=require('node:path')
;(async()=>{
const b=await chromium.launch({channel:'msedge'})
try{
for(const width of [1366,390]){
const p=await b.newPage({viewport:{width,height:width===390?844:900},offline:true})
p.setDefaultTimeout(4500)
const errs=[]
p.on('pageerror',e=>{console.log(e.message);errs.push(e.message)})
await p.goto(pathToFileURL(path.resolve('outputs/contest173/CampusMind.html')).href)
await p.locator('.variants').waitFor()
assert.equal(await p.locator('.variants button').count(),3)
await p.screenshot({path:'work/contest173/plan'+width+'.png',fullPage:true})
assert(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth))
await p.getByPlaceholder('如：摄影').fill('摄影')
const row=p.locator('.line').filter({hasText:'摄影构图工作坊'})
await row.getByText('锁定',{exact:true}).click()
await p.locator('aside select').selectOption({label:'14:30'})
await p.getByText(/无法衔接/).first().waitFor()
await p.getByText('还原情境').click()
await p.getByText('摄影构图工作坊取消').click()
assert((await p.locator('[role=status]').innerText()).includes('取消'))
await p.getByText('清空锁定与排除').click()
await p.getByText('中央步桥临时关闭').click()
await p.locator('.variants button').first().waitFor()
assert.equal(await row.count(),0)
assert.deepEqual(errs,[])
console.log('offline',width,'lock, delay, cancellation, reroute passed')
}
}finally{await b.close()}
})()

