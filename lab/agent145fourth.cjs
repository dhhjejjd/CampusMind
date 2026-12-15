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
await ask('未来七天活动')
const row=card.locator('.result-row').nth(3)
const title=await row.innerText()
await p.setViewportSize({width:390,height:844})
await t.fill('第四个还有名额吗？');await t.press('Enter')
const details=card.locator('.selected-session')
await details.waitFor()
const selected=await details.locator('strong').innerText()
assert(title.includes(selected))
console.log('SELECTED',selected,await details.locator('p').innerText())
await details.screenshot({path:'../session145fourth.png'})
const response=p.waitForResponse(r=>r.url().includes('student-chat.jsp')&&r.request().method()==='POST')
await t.fill('帮我报名');await t.press('Enter')
const r=await response
assert.equal(r.status(),200)
const turn=(await r.text()).trim().split('\n').map(x=>JSON.parse(x)).find(x=>x.type==='done').data
assert.equal(turn.model_name,'报名服务')
assert(turn.question.includes('#'))
console.log('preview',turn.question,turn.booking?.status,turn.reply)
if(turn.booking){
 assert.equal(turn.booking.status,'pending')
 assert(title.includes(turn.facts[0].title))
 assert.equal(turn.booking.event,Number(turn.question.split('#')[1]))
}
console.log('PASS preview only')
}finally{await b.close()}
})()
