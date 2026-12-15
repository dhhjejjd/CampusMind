const {chromium}=require('playwright-core'),fs=require('fs'),assert=require('node:assert/strict')
;(async()=>{
const dir=process.env.OUT,pw=JSON.parse(fs.readFileSync(process.env.CAMPUS_UI_ACCOUNTS,'utf8')),url=process.env.CAMPUS_UI_URL||'http://127.0.0.1:18088'
fs.mkdirSync(dir,{recursive:true})
const b=await chromium.launch({executablePath:process.env.CAMPUS_BROWSER})
try{
for(const user of ['s001','club']){
const p=await b.newPage({viewport:{width:390,height:844}})
p.setDefaultTimeout(25000)
const button=name=>p.getByRole('button',{name,exact:true}).first()
async function shot(label){await p.waitForTimeout(500);await p.screenshot({path:dir+'/'+label+'.png',animations:'disabled'});assert.equal(await p.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false)}
await p.goto(url)
await p.getByPlaceholder('输入校园账号').fill(user)
await p.getByPlaceholder('输入密码',{exact:true}).fill(pw[user])
await button('登录').click()
await p.waitForURL('**/#/home')
if(user==='s001'){
await p.goto(url+'/#/events')
await p.getByPlaceholder('按活动名称搜索').waitFor()
await shot('list')
const item=p.locator('.el-table__body button:visible,.compact-events button:visible').first()
const title=(await item.getAttribute('aria-label')||await item.innerText()).trim()
await p.getByPlaceholder('按活动名称搜索').fill(title)
await item.click()
await p.locator('.el-drawer:visible').waitFor()
await shot('detail')
await p.keyboard.press('Escape')
await p.locator('.el-drawer:visible').waitFor({state:'hidden'})
assert.equal(await p.getByPlaceholder('按活动名称搜索').inputValue(),title)
if(process.env.AFTER){
 await p.getByPlaceholder('按活动名称搜索').fill('空结果测试934')
 await button('清除筛选').first().click()
 assert.equal(await p.getByPlaceholder('按活动名称搜索').inputValue(),'')
}
await button('我的票夹').click()
await p.getByRole('heading',{name:'我的票夹'}).waitFor()
await shot('wallet')
if(process.env.AFTER){
 assert(!(await p.locator('.compact-events').innerText()).includes('QA-'))
 await p.locator('.event-filters .el-select').last().click()
 await p.locator('.el-select-dropdown__item:visible').filter({hasText:'待确认'}).first().click()
 await p.getByText('没有符合条件的场次',{exact:true}).waitFor()
 await button('清除筛选').click()
 await p.locator('.compact-events').waitFor()
 console.log('PASS wallet filter and reset on historical demo')
 const archive=p.getByRole('button',{name:/测试记录/})
 if(await archive.count()){
 await archive.click()
 await button('返回我的票夹').click()
 }
 await p.setViewportSize({width:1366,height:850})
 await p.locator('.el-table__body').first().waitFor()
 await shot('wallet-wide')
}
}else{
await button('我的申请').click()
await button('新建活动').click()
await p.getByPlaceholder('请输入活动名称').waitFor()
await shot('form')
if(process.env.AFTER){
 const end=p.locator('.event-application input[type=datetime-local]').last()
 assert(await end.evaluate(el=>el.getBoundingClientRect().bottom<=el.closest('form').getBoundingClientRect().bottom+1))
 await button('保存草稿').click()
 await p.getByText('请填写活动名称',{exact:true}).first().waitFor()
 assert(await p.locator('.el-dialog:visible').count())
}
}
await p.close()
console.log('PASS mobile',user)
}
}finally{await b.close()}
})()