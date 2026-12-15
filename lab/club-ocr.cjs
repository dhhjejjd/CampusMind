const {chromium}=require('playwright-core'),fs=require('fs'),assert=require('node:assert/strict')
;(async()=>{
const b=await chromium.launch({executablePath:process.env.CAMPUS_BROWSER})
try{
const p=await b.newPage({viewport:{width:1366,height:850}})
p.setDefaultTimeout(9000)
const click=name=>p.getByRole('button',{name,exact:true}).first().click()
await p.goto(process.env.CAMPUS_UI_URL)
await p.getByPlaceholder('输入校园账号').fill('club')
await p.getByPlaceholder('输入密码',{exact:true}).fill(JSON.parse(fs.readFileSync(process.env.CAMPUS_UI_ACCOUNTS)).club)
await click('登录')
await p.locator('.home-ask').waitFor()
const go=async route=>{await p.goto(process.env.CAMPUS_UI_URL+'/#/'+route)}
await go('chat')
await click('识别图片')
const image=await p.evaluate(()=>{
 const c=document.createElement('canvas');c.width=840;c.height=270
 const x=c.getContext('2d');x.fillStyle='white';x.fillRect(0,0,840,270);x.fillStyle='black';x.font='48px Microsoft YaHei';x.fillText('校园摄影展',45,95);x.fillText('图书馆  2026年12月25日',45,190)
 return c.toDataURL().split(',')[1]
})
p.on('pageerror',e=>console.log(e.message.slice(0,100)))
p.on('response',r=>{if(r.url().includes('/ocr/'))console.log(r.status(),r.url())})
await p.locator('.el-dialog:visible input[type=file]').setInputFiles({name:'test.png',mimeType:'image/png',buffer:Buffer.from(image,'base64')})
await p.getByText(/请核对名称/).waitFor({timeout:20000})
await p.screenshot({path:process.env.OUT+'/ocr.png'})
await click('插入草稿')
await click('生成活动草稿')
await p.getByPlaceholder('请输入活动名称').waitFor()
assert.equal(await p.getByPlaceholder('请输入活动名称').inputValue(),'校园摄影展')
assert.equal(await p.locator('.event-application .el-select').innerText(),'选择场馆')
await p.waitForTimeout(500)
await p.screenshot({path:process.env.OUT+'/posterDraft.png'})
console.log('PASS club poster draft, ambiguous venue blank')
}finally{await b.close()}
})()
