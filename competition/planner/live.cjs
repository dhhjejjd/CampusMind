const {chromium}=require('playwright-core'),assert=require('node:assert/strict'),fs=require('fs')
;(async()=>{
const b=await chromium.launch({channel:'msedge'})
try{
let previous;for(const role of ['s001']){try{const p=await b.newPage(),url='http://127.0.0.1:18088/'
p.setDefaultTimeout(13000)
await p.goto(url+'#/login')
await p.getByPlaceholder('输入校园账号').fill(role)
await p.getByPlaceholder('输入密码',{exact:true}).fill(JSON.parse(fs.readFileSync(process.env.CAMPUS_UI_ACCOUNTS))[role])
await p.getByRole('button',{name:'登录',exact:true}).first().click()
await p.waitForURL('**/#/home')
await p.locator('.itinerary>summary').click()
await p.getByText('比较步行方案 · 试验功能').click()
await p.locator('.journey').waitFor()
await p.waitForTimeout(500)
console.log('live choices',await p.locator('.variants button').count(),(await p.locator('.journey [role=status]').allTextContents()).join())
await p.locator('.journey').screenshot({path:'work/contest173/live.png'})
await p.close()
}catch(e){console.error(e.message.slice(0,180));process.exitCode=1}}
}finally{await b.close()}
})()
