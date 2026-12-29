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
await p.getByRole('button',{name:'新对话',exact:true}).click()
await p.locator('.cloud-status:visible input[type=checkbox]').check()
const t=p.locator('.composer textarea:visible').first()
for(const msg of ['你是谁？','请用一句话解释什么是光合作用。','刚才提到的过程会释放什么气体？']){
 await t.fill(msg)
 const reply=p.waitForResponse(r=>r.url().includes('student-chat.jsp')&&r.request().method()==='POST',{timeout:80000})
 await p.locator('.composer:visible button[type=submit]').click()
 const r=await reply
 console.log('status',r.status());if(!r.ok())throw Error('provider failure');const frames=(await r.text()).trim().split('\n').map(l=>JSON.parse(l))
 const done=frames.find(f=>f.type==='done')?.data
 console.log(msg,r.status(),done?.model_name,done?.reply?.slice(0,180),frames.filter(f=>f.type==='delta').length)
 assert.equal(done?.model_name,'deepseek-v4-pro')
 await p.locator('p.reply').filter({hasText:done.reply.slice(0,8)}).last().waitFor()
}
await p.screenshot({path:'../deepseek144.png'})
await p.reload()
await p.getByText('刚才提到的过程会释放什么气体？',{exact:true}).first().waitFor()
console.log('PASS reload')
}finally{await b.close()}
})()

