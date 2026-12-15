const {chromium}=require('playwright-core'),fs=require('fs'),assert=require('node:assert/strict')
;(async()=>{
const b=await chromium.launch({executablePath:process.env.CAMPUS_BROWSER})
try{
const p=await b.newPage({viewport:{width:1366,height:850}})
p.setDefaultTimeout(9000)
const click=name=>p.getByRole('button',{name,exact:true}).first().click()
await p.goto(process.env.CAMPUS_UI_URL)
await p.getByPlaceholder('输入校园账号').fill('s001')
await p.getByPlaceholder('输入密码',{exact:true}).fill(JSON.parse(fs.readFileSync(process.env.CAMPUS_UI_ACCOUNTS)).s001)
await click('登录')
await p.locator('.week').waitFor()
const go=async route=>{await p.goto(process.env.CAMPUS_UI_URL+'/#/'+route)}
await go('events')
await p.locator('.gallery .print-cover').first().waitFor()
const writes=[]
p.on('request',r=>{if(r.method()==='POST')writes.push(new URL(r.url()).pathname)})
const title='校园接力跑 · 演示'
await click(title)
await p.locator('.detail-title').waitFor()
const id=new URLSearchParams(p.url().split('?')[1]).get('id')
assert(id)
async function shots(key){
for(const width of [1366,320,390]){
 await p.setViewportSize({width,height:844})
 await p.waitForTimeout(420)
 await p.screenshot({path:process.env.OUT+'/'+key+width+'.png'})
 assert(await p.evaluate(()=>[document.documentElement,...document.querySelectorAll('.el-drawer__body,.consult')].every(e=>e.scrollWidth<=e.clientWidth+1)))
}}
await shots('detail')
await click('问小知这场')
await p.locator('.consult h3').waitFor()
assert.equal(await p.locator('.consult h3').innerText(),title)
assert.equal(await p.locator('.conversation .bubble').count(),0)
await shots('question')
assert(!writes.includes('/student-chat.jsp'))
const post=p.waitForRequest(r=>r.method()==='POST'&&r.url().includes('/student-chat.jsp'))
await click('预览报名')
assert.equal(new URLSearchParams((await post).postData()).get('q'),'帮我报名 #'+id)
await p.getByRole('button',{name:'确认报名',exact:true}).waitFor()
await click('暂不报名')
await p.getByText(/已放弃申请/).first().waitFor()
assert(!writes.some(x=>/\/(chatJoin|join)$/.test(x)))
await p.locator('.consult').getByText('查看活动详情').click()
await p.locator('.detail-title').waitFor()
assert.equal(await p.locator('.detail-title h1').innerText(),title)
console.log('PASS exact event, no autosend, preview, dismiss, no join, return')
}finally{await b.close()}
})()
