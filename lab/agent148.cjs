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
await t.fill('哪几场能参加？');await t.press('Enter')
await card.locator('.trip-note').first().waitFor()
console.log(await card.locator(".trip-note").allTextContents())
assert.match(await card.innerText(),/已有记录，请查看票夹/)
assert.match(await card.innerText(),/建议参加/)
await card.getByText('20 分钟',{exact:true}).click()
await p.waitForFunction(()=>document.querySelector('.trip [aria-pressed=true]')?.textContent.includes('20'))
await card.locator('.trip-note').first().waitFor()
await card.locator(".trip").screenshot({path:'../agent148.png'})
await p.locator('.cloud-status:visible input[type=checkbox]').check()
const title=await card.locator('.result-row').filter({hasText:'能源科普讲座'}).innerText()
async function query(msg){
const wait=p.waitForResponse(r=>r.url().includes('student-chat.jsp')&&r.request().method()==='POST',{timeout:80000})
await t.fill(msg);await t.press('Enter')
const resp=await wait;console.log(resp.status());assert.equal(resp.status(),200);return (await resp.json()).position
}
const pos=await query('图书馆的活动还有名额吗？');console.log('ambiguous',pos);assert.equal(pos,0)
await p.getByText(/请点选具体活动/).first().waitFor()
assert.equal(await card.locator('.selected-session').count(),0)
console.log('specific',await query('那个讲能源科普的活动还有几个名额呀？'))
const details=card.locator('.selected-session');await details.waitFor()
assert(title.includes(await details.locator('strong').innerText()))
console.log(await details.innerText());await details.screenshot({path:'../agent146.png'})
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