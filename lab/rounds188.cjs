// Only temporary, synthetic accounts provisioned by rounds188.py.
const {chromium}=require('playwright-core'), fs=require('node:fs'), assert=require('node:assert/strict')
async function main(afterReady){
 const port=Number(process.env.CAMPUS_FIXTURE_PORT),vault=process.env.CAMPUS_UI_ACCOUNTS
 assert.ok(port>1024&&port<65536&&![18080,18081,18082,18088,18880].includes(port))
 assert.match(vault,/[/\\]cm175-[\w-]+[/\\]private-accounts\.json$/)
 const origin='http://127.0.0.1:'+port,out=process.env.OUT||'work/rounds188'
 fs.mkdirSync(out,{recursive:true})
 const id=Number(process.env.CM_EVENT_ID)
 assert.ok(Number.isInteger(id)&&id>0)
 const b=await chromium.launch(process.env.CAMPUS_BROWSER?{executablePath:process.env.CAMPUS_BROWSER}:{channel:'msedge'})
 const errors=[], accounts=JSON.parse(fs.readFileSync(vault)), pages=[]
 const click=(p,name)=>p.getByRole('button',{name,exact:true}).click()
 const status=p=>p.locator('.round-status')
 const expect=(p,text)=>status(p).filter({hasText:text}).waitFor()
 const shot=async(p,name,loc=status(p))=>{
   await loc.scrollIntoViewIfNeeded()
   await p.waitForTimeout(350)
   assert.ok(await loc.evaluate(el=>[el,document.documentElement].every(e=>e.scrollWidth<=e.clientWidth+2)),name+' overflow')
   await loc.screenshot({path:out+'/'+name+'.png'})
 }
 async function open(uid,width){
   const p=await b.newPage({serviceWorkers:'block',viewport:{width,height:895},timezoneId:'America/New_York'})
   p.setDefaultTimeout(13000)
   p.on('pageerror',e=>errors.push(e.name))
   await p.goto(origin+'/#/login')
   await p.getByPlaceholder('输入校园账号').fill(uid)
   await p.getByPlaceholder('输入密码',{exact:true}).fill(accounts[uid])
   await click(p,'登录')
   await p.waitForURL('**/#/home')
   await p.goto(origin+'/#/events?id='+id)
   pages.push(p)
   return p
 }
 try{
   const host=await open('club',1366)
   await host.locator('.rehearsal-entry').click()
   const panel=host.locator('.rehearse')
   await panel.locator('h3').filter({hasText:'全部 2 组'}).waitFor()
   const n=panel.getByRole('spinbutton').first()
   await n.fill('1')
   await n.press('Tab')
   await click(host,'试算加开 1 个')
   await click(host,'准备征询')
   const form=host.locator('.round-form')
   assert.equal(await form.locator('input[type=checkbox]').count(),1)
   await click(host,'选齐工位')
   await shot(host,'invite',form)
   assert.ok(await form.locator('.stations label span').first().evaluate(e=>e.offsetHeight<=30),'short workstation ID wraps')
   await click(host,'发起征询')
   await click(host,'确认发起')
   await expect(host,'0 / 2 人同意')
   const leader=await open('s001',390), member=await open('s002',320)
   await expect(member,'第二轮')
   await shot(member,'pending-320')
   await click(leader,'同意调整')
   await click(leader,'确认同意')
   await expect(leader,'你已同意')
   await click(host,'刷新进度')
   await expect(host,'1 / 2 人同意')
   assert.doesNotMatch(await status(host).innerText(),/s001|s002/)
   await shot(host,'one-vote')
   await click(member,'同意调整')
   await click(member,'确认同意')
   await expect(member,'全员已同意')
   await click(host,'刷新进度')
   await expect(host,'全员已同意')
   await shot(host,'ready')
   await click(leader,'刷新进度')
   await expect(leader,'全员已同意')
   if(afterReady){
     await afterReady({host,leader,member,open,expect,click,shot,status})
     assert.deepEqual(errors,[])
     return
   }
   await click(leader,'撤回同意')
   await click(leader,'确认撤回同意')
   await expect(leader,'你已拒绝')
   await shot(leader,'declined-390')
   await expect(host,'本次征询已终止')
   await expect(member,'本次征询已终止')
   assert.equal(await status(host).getByText('撤回征询').count(),0)
   assert.deepEqual(errors,[])
   console.log('PASS browser organizer, 2 individual sessions, 320/390/1366, ready, consent retracted, automatic refresh')
 }catch(e){
   for(const [index,p] of pages.entries())await p.screenshot({path:out+'/error-'+index+'.png'}).catch(()=>{})
   throw e
 }finally{await b.close()}
}
module.exports=main
if(require.main===module)main().catch(e=>{console.error(e);process.exitCode=1})
