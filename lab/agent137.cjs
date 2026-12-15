const {chromium}=require('playwright-core'),assert=require('node:assert/strict'),fs=require('fs')
;(async()=>{
const b=await chromium.launch({channel:'msedge'})
try{
const p=await b.newPage(),url='http://127.0.0.1:18088/'
p.setDefaultTimeout(13000)
await p.goto(url+'#/login')
await p.getByPlaceholder('输入校园账号').fill('s001')
await p.getByPlaceholder('输入密码',{exact:true}).fill(JSON.parse(fs.readFileSync(process.env.CAMPUS_UI_ACCOUNTS)).s001)
await p.getByRole('button',{name:'登录',exact:true}).first().click()
await p.waitForURL('**/#/home')

await p.goto(url+'#/chat')
const t=p.locator('.composer textarea:visible').first()
p.on('response',r=>{if(r.url().includes('student-chat.jsp'))console.log('model route',r.status())})
for(const msg of ['你是谁？','今天有哪些活动？','我报名了哪些活动？','介绍一下音乐的历史']){
 await t.fill(msg)
 await t.press('Enter')
 if(msg.startsWith('介绍')){
  await p.getByText(/输入已保留/).first().waitFor()
  assert.equal(await t.inputValue(),msg)
 }else{
  await p.locator('.rescue:visible').filter({hasText:msg}).waitFor()
  console.log(msg,await p.locator('.rescue:visible p').innerText())
  if(msg.startsWith('你'))await p.locator('.rescue:visible').screenshot({path:'../agent137.png'})
 }
 assert(!(await p.locator('body').innerText()).includes('（503）'))
}
console.log('PASS fallback and draft')
}finally{await b.close()}
})()

