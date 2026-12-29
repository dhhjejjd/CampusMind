const {chromium}=require('playwright-core'),assert=require('node:assert/strict'),fs=require('fs')
;(async()=>{
const b=await chromium.launch({channel:'msedge'})
try{
for(const role of ['club','admin','gate']){const p=await b.newPage(),url='http://127.0.0.1:18088/'
p.setDefaultTimeout(13000)
await p.goto(url+'#/login')
await p.getByPlaceholder('输入校园账号').fill(role)
await p.getByPlaceholder('输入密码',{exact:true}).fill(JSON.parse(fs.readFileSync(process.env.CAMPUS_UI_ACCOUNTS))[role])
await p.getByRole('button',{name:'登录',exact:true}).first().click()
await p.waitForURL('**/#/home')

await p.waitForTimeout(900)
console.log(role,(await p.locator('main').first().innerText()).slice(0,360))
for(const w of [1440,390]){
 await p.setViewportSize({width:w,height:w===390?844:960})
 await p.waitForTimeout(450)
 console.log(w,await p.evaluate(()=>document.documentElement.scrollWidth))
 await p.screenshot({path:'../'+process.argv[2]+w+role+'.png'})
}
await p.close()}
}finally{await b.close()}
})()
