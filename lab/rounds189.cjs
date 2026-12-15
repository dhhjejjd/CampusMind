// Reuse the 188 isolated browser journey through the two individual agreements.
const assert=require('node:assert/strict')
const journey=require('./rounds188.cjs')

journey(async({host,leader,member,open,expect,click,shot,status})=>{
 const first=await open('s003',390)
 await expect(leader,'需提前签到')
 await click(host,'确认分轮')
 await host.locator('.round-confirm').filter({hasText:'原签到时段'}).waitFor()
 await shot(host,'final-check',host.locator('.round-confirm'))
 let submitted=0, committed=0
 // Discard the first successful response after Tomcat commits. Recovery must fetch without resubmitting.
 await host.route('**/api/rounds', async route=>{
   const req=route.request()
   if(req.method()!=='POST'||req.postDataJSON()?.action!=='confirm')return route.continue()
   submitted++
   const result=await route.fetch()
   if(result.status()===200&&(await result.json()).stage==='confirmed')committed++
   await route.abort('failed')
 })
 await click(host,'确认并通知')
 await expect(host,'已生成 4 份回执')
 assert.equal(committed,1)
 assert.equal(submitted,1)
 await shot(host,'confirmed')
 const seen=new Set()
 for(const [p,label,name] of [[member,'第二轮','second-320'],[leader,'第二轮','second-390'],[first,'首轮','first-390']]){
    const receipt=p.locator('.round-receipt')
    await receipt.filter({hasText:label}).waitFor({timeout:21000})
    const text=await receipt.innerText()
    assert.match(text,/PC-01/)
    assert.match(text,/原签到时段/)
    if(label==='第二轮')assert.match(text,/需提前签到/)
    assert.doesNotMatch(text,/s001|s002|s003/)
    const code=text.match(/[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}/g)
    assert.equal(code?.length,1)
    seen.add(code[0])
    await shot(p,name)
 }
 assert.equal(seen.size,3)
 const record=await member.locator('.round-proof').innerText()
 await member.reload()
 await member.locator('.round-receipt').waitFor()
 assert.equal(await member.locator('.round-proof').innerText(),record)
 assert.equal(submitted,1)
 assert.doesNotMatch(await status(host).innerText(),/回执编号|s00[123]/)
 console.log('PASS browser confirmation lost reply, GET recovery, one submission, 3 private receipts, early check-in notice, reload')
}).catch(e=>{console.error(e);process.exitCode=1})
