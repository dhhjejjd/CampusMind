const {chromium}=require('playwright-core'),fs=require('fs'),assert=require('node:assert/strict')
;(async()=>{
const dir=process.env.OUT,pw=JSON.parse(fs.readFileSync(process.env.CAMPUS_UI_ACCOUNTS,'utf8')),url=process.env.CAMPUS_UI_URL||'http://127.0.0.1:18788'
fs.mkdirSync(dir,{recursive:true})
const b=await chromium.launch({executablePath:process.env.CAMPUS_BROWSER})
try{
for(const [user,name] of [['s001','我的票夹'],['gate','查看核验任务'],['admin','待我审批'],['club','我的申请']]){
const p=await b.newPage({viewport:{width:1366,height:900}})
p.setDefaultTimeout(25000)
const button=name=>p.getByRole('button',{name,exact:true}).first()
async function shot(label){await p.waitForTimeout(450);await p.screenshot({path:dir+'/'+label+'.png',animations:'disabled'})}
await p.goto(url)
await p.getByPlaceholder('输入校园账号').fill(user)
await p.getByPlaceholder('输入密码',{exact:true}).fill(pw[user])
await button('登录').click()
await p.waitForURL('**/#/home')
await p.locator('.agenda .event-cover').first().waitFor()
if(user==='s001'){
 await p.waitForFunction(()=>document.querySelectorAll('.agenda img.event-cover').length>=5)
 await shot('home')
}
await button(name).click()
await p.waitForURL('**/#/events?**')
if(user==='s001'){
 await p.getByText(/待确认 ·/).first().waitFor()
 await button('羽毛球体验课 · 演示').click()
 await button('查看电子票').waitFor()
 await p.locator('.el-drawer:visible img.event-cover').waitFor()
 await shot('ticket')
 await p.goto(url+'/#/events')
 await p.setViewportSize({width:390,height:844})
 await p.waitForFunction(()=>[...document.querySelectorAll('.compact-events img.event-cover')].filter(i=>i.naturalWidth>0).length>=6)
 await shot('list')
 await button('校园接力跑 · 演示').click()
 await button('报名参加').waitFor()
 await p.locator('.el-drawer:visible img.event-cover').waitFor()
 await shot('detail')
}else if(user==='gate'){
 await button('羽毛球体验课 · 演示').click()
 await button('开启现场核验').waitFor()
 await shot('gate')
}else{
 await button(user==='admin'?'影像工作坊 · 光线与取景 · 演示':'春季摄影展 · 作品征集 · 演示').click()
 await button('更换封面').waitFor()
 await shot(user)
}
console.log('PASS',user,name)
await p.close()
}
}finally{await b.close()}
})()