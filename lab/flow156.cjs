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

await p.setViewportSize({width:390,height:844})
for(const path of ['home','profile']){
 await p.goto(url+'#/'+path)
 const link=p.locator('.seat-invite button').first()
 await link.waitFor()
 const title=await link.locator('b').innerText()
 await link.click()
 await p.getByRole('button',{name:'确认递补席位'}).waitFor()
 console.log(path,title,p.url())
 await p.keyboard.press('Escape')
 await p.waitForTimeout(600)
}
await p.goto(url+'#/events')
await p.locator('.gallery button').first().waitFor()
const offered=p.locator('.gallery button').filter({hasText:'待确认'}).first()
assert(!/可加入候补|余 \d+ 席/.test(await offered.innerText()))
await p.getByText('更多筛选',{exact:true}).click()
await p.getByLabel('活动类型',{exact:true}).selectOption({label:'能源'})
await p.locator('.refine-btn').click()
await p.getByText('清除筛选',{exact:true}).click()
await offered.waitFor()
console.log('PASS filter reset')
await p.locator('.zx-float').click({timeout:2500})
await p.locator('.zx-dock').waitFor()
console.log('PASS assistant')
}finally{await b.close()}
})()
