const {chromium}=require('playwright-core'),fs=require('fs'),assert=require('assert/strict')
const dir=process.env.OUT,url=process.env.CAMPUS_UI_URL||'http://127.0.0.1:18088',pw=JSON.parse(fs.readFileSync(process.env.CAMPUS_UI_ACCOUNTS,'utf8'))
fs.mkdirSync(dir,{recursive:true})
;(async()=>{
const b=await chromium.launch({executablePath:process.env.CAMPUS_BROWSER})
const rows=[]
try{
for(const [i,user] of ['guest','s001','club','gate','admin','operations','reviewer'].entries()){
const page=await b.newPage({viewport:{width:1366,height:850}})
page.setDefaultTimeout(12000)
try{
await page.goto(url)
if(i){
await page.getByPlaceholder('输入校园账号').fill(user)
await page.getByPlaceholder('输入密码').fill(pw[user])
await page.getByRole('button',{name:'登录',exact:true}).click()
await page.waitForURL('**/#/home')
await page.locator('h1').first().waitFor()
}else await page.getByPlaceholder('输入校园账号').waitFor()
await page.waitForTimeout(550)
let row={user}
for(const [label,width,height] of [['desktop',1366,850],['mobile',390,844]]){
await page.setViewportSize({width,height})
await page.waitForTimeout(250)
row[label]=await page.evaluate(()=>({overflow:document.documentElement.scrollWidth-innerWidth,broken:[...document.images].filter(i=>i.complete&&!i.naturalWidth).length,buttons:[...document.querySelectorAll('main button')].filter(b=>b.offsetWidth).map(b=>b.innerText.trim()).filter(Boolean).slice(0,14)}))
await page.screenshot({path:dir+'/'+user+'-'+label+'.png',animations:'disabled'})
}
await page.setViewportSize({width:1366,height:850})
const targets=['实时大屏','我的票夹','我的申请','查看核验任务','待我审批','运维中心','权限审计']
if(process.env.AFTER){
 assert.equal(row.mobile.overflow,0)
 assert(!row.desktop.buttons.some(t=>t.includes('个人计划验证')||t.includes('QA-')))
 if(i)await page.locator('main').getByRole('button',{name:targets[i],exact:true}).first().click()
 else await page.getByRole('link',{name:'访客大屏'}).click()
 await page.waitForURL(u=>u.hash.includes(['screen','wallet=1','tasks=1','gate=1','tasks=1','ops','audit'][i]))
}else await page.goto(url+'/#/'+['screen','events?wallet=1','events?tasks=1','events?gate=1','events?tasks=1','ops','audit'][i])
await page.waitForTimeout(850)
row.destination=page.url().split('#')[1]
row.heading=await page.locator('h1,h2').first().innerText({timeout:1500}).catch(()=>null)
console.log(user,row.mobile.overflow,row.destination,row.heading)
if(process.env.AFTER){
 const expected=['唐岛湾校区 · 活动概览','我的票夹','我的申请','现场核验','待我审批','运维中心','权限审计'][i]
 await page.getByRole('heading',{name:expected,exact:true}).first().waitFor()
 }
 rows.push(row)
} catch(e){console.log(user,e.message.slice(0,180));process.exitCode=1}finally{await page.close()}
}
}finally{fs.writeFileSync(dir+'/audit.json',JSON.stringify(rows,null,2));await b.close()}
})()