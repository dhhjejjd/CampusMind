const {chromium}=require('playwright-core'),assert=require('node:assert/strict'),fs=require('fs')
;(async()=>{
const b=await chromium.launch({channel:'msedge'})
try{
let previous;for(const role of process.argv.slice(2)){try{const p=await b.newPage(),url='http://127.0.0.1:18088/'
p.setDefaultTimeout(13000)
await p.goto(url+'#/login')
await p.getByPlaceholder('输入校园账号').fill(role)
await p.getByPlaceholder('输入密码',{exact:true}).fill(JSON.parse(fs.readFileSync(process.env.CAMPUS_UI_ACCOUNTS))[role])
await p.getByRole('button',{name:'登录',exact:true}).first().click()
await p.waitForURL('**/#/home')
await p.setViewportSize({width:390,height:844})
await p.getByRole('button',{name:'打开小知助手'}).click()
await p.locator('.zx-dock .cloud-status').waitFor()
await p.locator('.zx-dock .composer textarea:visible').first().waitFor()
assert(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth))
await p.getByRole('button',{name:'展开为完整对话'}).click()
await p.waitForURL('**/#/chat')
await p.locator('.zx-full .cloud-status').waitFor()
console.log(role,'mobile dock OK')
await p.close()
}catch(e){console.log(role,e.message.slice(0,120));process.exitCode=1}}
}finally{await b.close()}
})()
