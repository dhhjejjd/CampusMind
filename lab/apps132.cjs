const {chromium}=require('playwright-core'),fs=require('fs'),assert=require('node:assert/strict')
const url=process.env.CAMPUS_UI_URL,accounts=JSON.parse(fs.readFileSync(process.env.CAMPUS_UI_ACCOUNTS)),out=process.env.OUT
const widths=[1920,1440,1366,1024,768,430,390,360,320],heights=[1080,900,768,768,1024,932,844,800,568]
;(async()=>{
const b=await chromium.launch({executablePath:process.env.CAMPUS_BROWSER})
let errors=[]
const checks=[]
async function check(user){
 const p=await b.newPage({viewport:{width:1366,height:768}})
 p.setDefaultTimeout(8500)
 let route='login'
 const error=msg=>{console.log('FAIL',user,route,msg);errors.push([user,route,msg])}
 p.on('pageerror',e=>error(e.message.slice(0,110)))
 p.on('response',r=>{if(r.status()>=400)error(r.status()+' '+new URL(r.url()).pathname)})
 p.on('console',m=>{if(m.type()==='error'&&m.text().includes('Error'))error(m.text().slice(0,100))})
 try{
 if(user==='guest'){
  await p.goto(url+'/#/screen');await p.waitForTimeout(1500)
  assert((await p.locator('body').innerText()).trim().length>20)
  assert(!await p.locator('.hub').count())
  console.log('PASS guest screen');return
 }
 await p.goto(url)
 await p.getByPlaceholder('输入校园账号').fill(user)
 await p.getByPlaceholder('输入密码',{exact:true}).fill(accounts[user])
 await p.getByRole('button',{name:'登录',exact:true}).first().click()
 await p.waitForURL('**/#/home')
 await p.getByRole('button',{name:'全部应用',exact:true}).last().click()
 await p.locator('.hub .launch').first().waitFor()
 const apps=await p.locator('.launch b').allTextContents()
 console.log('ROLE',user,apps.join(' '))
 assert.equal(apps.some(a=>a.includes('账号管理')),user==='operations')
 assert.equal(apps.some(a=>a.includes('审批中心')),user==='admin')
 if(user==='s001'){
  await p.getByLabel('固定校园愿望',{exact:true}).click()
  await p.reload();await p.locator('.pinned').getByText('校园愿望').waitFor()
  await p.getByLabel('取消固定校园愿望').click()
 }
 for(let i=0;i<widths.length;i++){
  route='apps'+widths[i]
  await p.setViewportSize({width:widths[i],height:heights[i]})
  await p.waitForTimeout(140)
  const diff=await p.evaluate(()=>document.documentElement.scrollWidth-innerWidth)
  if(diff>1)error('overflow '+diff)
  if([1366,390].includes(widths[i]))await p.screenshot({path:out+'/'+user+widths[i]+'.png',fullPage:true})
 }
 await p.setViewportSize({width:1366,height:768})
 for(const name of apps){
  route=name
  await p.goto(url+'/#/apps')
  const button=p.locator('.hub .launch').filter({hasText:name.replace(/\d+$/,'').trim()}).first()
  await button.click()
  await p.waitForTimeout(650)
  if(p.url().includes('classic.html')||p.url().endsWith('#/apps'))error('bad destination')
  const data=await p.evaluate(()=>({hash:location.hash,txt:document.body.innerText.length,content:document.querySelector('.service-body')?.innerText.length}))
  if(data.txt<10||data.content===0)error('empty')
  checks.push({user,name,...data})
  console.log('CHECK',user,name,data.hash,data.content??'-')
 }
 if(user!=='operations'){
  await p.goto(url+'/#/accounts')
  await p.waitForURL('**/#/apps')
 }
 console.log('DONE',user)
 }catch(e){error(e.message.slice(0,200))}finally{await p.close()}
}
try{for(const group of [['s001','club'],['admin','gate'],['operations','reviewer'],['guest']])await Promise.all(group.map(check))}finally{await b.close();fs.writeFileSync(out+'/routes.json',JSON.stringify({checks,errors},null,2))}
console.log('VISITS',checks.length,'ERRORS',errors.length);if(errors.length)process.exitCode=1
})()