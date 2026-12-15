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

for(const w of [390,1440]){
 await p.setViewportSize({width:w,height:w===390?844:960})
 for(const [name,path] of [['wallet','?wallet=1'],['offer','?wallet=1&id=39'],['event','?id=40']]){
 await p.goto(url+'#/events'+path)
 await p.waitForTimeout(900)
 console.log(w,name,await p.evaluate(()=>[document.documentElement.scrollWidth,document.querySelector('.primary-ticket-actions button.el-button--primary')?.getBoundingClientRect().top]))
 await p.screenshot({path:'../'+process.argv[2]+w+name+'.png'})
 if(name!=='wallet'){await p.keyboard.press('Escape');await p.waitForTimeout(450)}
 }
}
}finally{await b.close()}
})()
