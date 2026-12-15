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

await p.locator('.home-ask input').fill('今天有哪些活动？')
await p.locator('.home-ask input').press('Enter')
await p.locator('.zx-dock .rescue:visible').waitFor()
await p.getByLabel('展开为完整对话').click()
await p.waitForURL('**/#/chat')
console.log('PASS home dock to full')
await p.locator('.cloud-status:visible').filter({hasText:'gpt-6.3-astra'}).waitFor()
assert((await p.locator('.cloud-status:visible').innerText()).includes('尚未配置'))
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
let count=0
p.on('request',r=>{if(r.url().includes('student-chat.jsp')&&r.method()==='POST')count++})
await p.getByRole('button',{name:'重新发送'}).click()
await p.locator('.recovery').waitFor()
assert.equal(count,1)
await t.fill('更改后的问题')
assert.equal(await p.locator('.recovery').count(),0)
for(const width of [1366,390,320]){
 await p.setViewportSize({width,height:850})
 const tools=p.locator('.ask-tools>button:visible').first()
 await tools.click()
 await p.getByText('打开资料库',{exact:true}).first().waitFor()
 assert(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1))
 await tools.click()
 const send=p.locator('.composer:visible button[type=submit]').first()
 await send.evaluate(e=>e.scrollIntoView({block:'center',behavior:'instant'}))
 await send.click({trial:true,timeout:2200})
 assert(await send.evaluate(e=>{const r=e.getBoundingClientRect();return e.contains(document.elementFromPoint(r.x+r.width/2,r.y+r.height/2))}))
 await p.locator('.ask-box:visible').first().screenshot({path:'../compose'+width+'.png'})
}
console.log('PASS fallback, retry, tools and widths')
}finally{await b.close()}
})()

