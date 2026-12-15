const {chromium}=require('playwright-core'),fs=require('fs'),assert=require('node:assert/strict')
;(async()=>{
const dir=process.env.OUT,pw=JSON.parse(fs.readFileSync(process.env.CAMPUS_UI_ACCOUNTS,'utf8')),url=process.env.CAMPUS_UI_URL||'http://127.0.0.1:18088'
fs.mkdirSync(dir,{recursive:true})
const b=await chromium.launch({executablePath:process.env.CAMPUS_BROWSER})
try{
const p=await b.newPage({viewport:{width:390,height:844}})
p.setDefaultTimeout(9000)
const button=name=>p.getByRole('button',{name,exact:true}).first()
async function shot(label){await p.waitForTimeout(500);await p.screenshot({path:dir+'/'+label+'.png',animations:'disabled'});assert.equal(await p.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false)}
await p.goto(url)
await button('学生注册').click()
await shot('register')
await button('账号登录').click()
await p.getByPlaceholder('输入校园账号').fill('s001')
await p.getByPlaceholder('输入密码',{exact:true}).fill(pw.s001)
await button('登录').click()
await p.waitForURL('**/#/home')
await p.goto(url+'/#/profile')
await p.locator('h1').filter({hasText:'个人中心'}).waitFor()
if(process.env.AFTER)await p.getByText(/登记状态.*读取中/).waitFor({state:'hidden',timeout:25000})
await shot('profile')
if(process.env.AFTER){
 assert.equal(await p.locator('.el-message--error:visible').count(),0)
 if(await button('重新连接').count())assert.equal(await button('采集面孔').count(),0)
}
await button('消息通知').click()
await p.locator('.el-drawer:visible').waitFor()
await shot('inbox')
if(process.env.AFTER){
 const drawer=p.locator('.el-drawer:visible')
 assert(!/QA-[0-9a-f]{32}/.test(await drawer.innerText()))
 await drawer.getByRole('button',{name:/未读（/}).click()
 assert.equal(await drawer.locator('.notification-item small').filter({hasText:/^已读/}).count(),0)
 console.log('PASS unread filter and fixture exclusion')
}
console.log('PASS register, profile, notifications at 390px')
} finally {await b.close()}
})()