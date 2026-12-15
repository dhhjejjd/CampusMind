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
await p.locator('.cloud-status:visible input[type=checkbox]').check()
const msg='查明天的活动，再查我的候补，最后查未来七天有余位且和我行程不冲突的活动'
const wait=p.waitForResponse(r=>r.url().includes('student-chat.jsp')&&r.request().method()==='POST',{timeout:30000})
await t.fill(msg);await t.press('Enter')
const r=await wait
console.log('HTTP',r.status())
const data=(await r.text()).trim().split('\n').map(x=>JSON.parse(x))
console.log(data.map(x=>x.type))
const done=data.find(x=>x.type==='done')?.data
if(!done)throw Error('no response')
console.log(done.model_name,done.reply)
assert.match(done.reply,/活动查询 · 明天/)
assert.match(done.reply,/候补状态/)
assert.match(done.reply,/可选活动 · 未来七天/)
assert(!done.booking)
const answer=p.locator('article .reply').filter({hasText:'可选活动'}).last()
await answer.waitFor()
await answer.screenshot({path:'../agent150-live.png'})
await p.reload()
await answer.waitFor()
const restored=await answer.textContent()
for(const line of done.reply.split('\n'))assert(restored.includes(line.replace(/^• /,'')))
assert.equal(await answer.locator('section').count(),3)
assert(data.filter(x=>x.type==='status'&&x.data.startsWith('正在核对 ')).length===3)
console.log('PASS restored')
}finally{await b.close()}
})()
