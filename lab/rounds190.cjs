const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict')
const {chromium}=require('playwright-core')
async function main(){
 const port=Number(process.env.CAMPUS_FIXTURE_PORT),vault=process.env.CAMPUS_UI_ACCOUNTS
 assert.ok(port>1024&&port<65536&&![18080,18081,18082,18088,18880].includes(port))
 assert.match(vault,/[/\\]cm175-[\w-]+[/\\]private-accounts\.json$/)
 const origin='http://127.0.0.1:'+port, id=Number(process.env.CM_EVENT_ID)
 assert.ok(Number.isInteger(id)&&id>0)
 const mode=process.env.CM_ROUND_STEP,uid=mode==='agree'?'s002':'s001'
 const b=await chromium.launch(process.env.CAMPUS_BROWSER?{executablePath:process.env.CAMPUS_BROWSER}:{channel:'msedge'})
 try{
   const p=await b.newPage({serviceWorkers:'block',viewport:{width:390,height:855}})
   p.setDefaultTimeout(15000)
   const click=name=>p.getByRole('button',{name,exact:true}).click()
   await p.goto(origin+'/#/login')
   await p.getByPlaceholder('输入校园账号').fill(uid)
   await p.getByPlaceholder('输入密码',{exact:true}).fill(JSON.parse(fs.readFileSync(vault))[uid])
   await click('登录')
   await p.waitForURL('**/#/home')
   await p.goto(origin+'/#/events?id='+id)
   const status=p.locator('.round-status')
   if(mode==='agree'){
     await click('同意调整')
     await click('确认同意')
     await status.filter({hasText:'全员已同意'}).waitFor()
   }else if(mode==='read'){
     const receipt=JSON.parse(fs.readFileSync(path.join(path.dirname(vault),'expected.json')))[uid]
     await p.locator('.round-receipt').filter({hasText:receipt}).waitFor()
   }else{
     assert.equal(mode,'stale')
     await status.filter({hasText:/失效|已变化|有变化/}).waitFor()
     assert.equal(await p.locator('.round-receipt').count(),0)
     assert.doesNotMatch(await status.innerText(),/PC-01|回执编号/)
   }
   console.log('PASS browser node 1',mode)
 }finally{await b.close()}
}
main().catch(e=>{console.error(e.name);process.exitCode=1})
