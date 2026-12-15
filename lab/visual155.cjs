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

for(const w of [1440,390]){
await p.setViewportSize({width:w,height:w===390?844:960})
for(const path of ['home','events','profile']){
 await p.goto(url+'#/'+path)
 await p.waitForTimeout(850)
 console.log(w,p.url(),await p.evaluate(()=>[document.documentElement.scrollWidth,document.documentElement.scrollHeight]))
 await p.screenshot({path:'../'+process.argv[2]+w+path+'.png'})
}}
}finally{await b.close()}
})()
