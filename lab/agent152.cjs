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
const card=p.locator('.rescue:visible')
async function ask(text){
 await t.fill(text);await t.press('Enter')
 await card.filter({hasText:text}).waitFor()
 console.log(text,await card.locator('p').innerText())
}
await p.getByRole('button',{name:'新对话',exact:true}).click()
const panel=p.locator('.memory-panel:visible')
const button=name=>panel.getByRole('button',{name,exact:true})
const open=async()=>{await p.getByRole('button',{name:'推荐偏好',exact:true}).click();await panel.waitFor()}
await open()
assert.match(await panel.innerText(),/仅保存在此浏览器/)
await button('能源').click()
await button('30 分钟').click()
await p.reload()
await p.getByRole('button',{name:'新对话',exact:true}).click()
await open()
assert.equal(await button('能源').getAttribute('aria-pressed'),'true')
assert.equal(await button('30 分钟').getAttribute('aria-pressed'),'true')
await p.waitForTimeout(400)
await panel.screenshot({path:'../agent152.png'})
async function check(){
const wait=p.waitForResponse(r=>r.url().includes('student-chat.jsp')&&r.request().method()==='POST',{timeout:8000})
await button('按当前设置推荐').click()
const r=await wait
assert.equal(r.status(),200)
const done=(await r.text()).trim().split('\n').map(x=>JSON.parse(x)).find(x=>x.type==='done')?.data
console.log(done.reply,done.facts.map(x=>[x.title,x.reason,x.schedule]))
assert(!done.booking)
await panel.waitFor({state:'hidden'})
await open()
return done
}
const first=await check()
assert(first.facts.some(x=>x.reason.includes('保存的兴趣「能源」')&&x.schedule.includes('30 分钟')))
await button('暂停个性化').click()
const paused=await check()
assert(paused.reply.includes('未使用兴趣'))
assert(!paused.facts.some(x=>/已报名或到场|保存的兴趣/.test(x.reason)))
await button('恢复个性化').click()
assert((await check()).facts.some(x=>x.reason.includes('保存的兴趣')))
await button('清除兴趣').click()
await p.locator('.el-message-box:visible').getByText('确认修改').click()
assert(!(await check()).facts.some(x=>x.reason.includes('保存的兴趣')))
console.log('PASS')
}finally{await b.close()}
})()
