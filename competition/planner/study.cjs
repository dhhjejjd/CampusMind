// Synthetic rehearsal only. Browser clicks here are not observations of real users.
const {chromium}=require('playwright-core'), assert=require('node:assert/strict')
const {pathToFileURL}=require('node:url'),path=require('node:path'),fs=require('node:fs')
;(async()=>{
 fs.mkdirSync('work/contest173',{recursive:true})
 const b=await chromium.launch({...(process.env.CAMPUS_BROWSER?{executablePath:process.env.CAMPUS_BROWSER}:{channel:'msedge'})})
 try{
  for(const [order,scenes,expected] of [
    ['BA','XY','BX AY AX BY'],['AB','XY','AX BY BX AY'],
    ['AB','YX','AY BX BY AX'],['BA','YX','BY AX AY BX']
  ]){
   const p=await b.newPage({offline:true,viewport:{width:order==='BA'?(scenes==='XY'?390:320):1366,height:844}})
   const errors=[],network=[]
   p.on('request',r=>{if(!r.url().startsWith('file:'))network.push(r.resourceType())})
   p.on('pageerror',e=>errors.push(e.message))
   p.setDefaultTimeout(3500)
   await p.goto(pathToFileURL(path.resolve('competition/study.html')).href)
   assert(await p.isDisabled('#start'))
   assert.equal(await p.inputValue('#source'),'synthetic')
   await p.selectOption('#order',order)
   await p.selectOption('#scenes',scenes)
   await p.check('#consent')
   assert(await p.isDisabled('#order'))
   for(const [i,task] of expected.split(' ').entries()){
    assert.match(await p.innerText('#method'),new RegExp('^'+task[0]+'.*'+task[1]+'$'))
    await p.click('#start')
    assert(await p.isHidden('#follow'))
    assert.equal(await p.inputValue('#before'),'')
    if(task.startsWith('A')){
      await p.click('summary')
      assert.equal(await p.locator('#meters tr').count(),6)
      assert.equal(await p.locator('.changed:visible').count(),0)
      assert.match(await p.innerText('#catalog'),task==='AX'?/16:25/:/16:27/)
    }else assert(await p.isHidden('#manual'))
    if(!i){
      await p.fill('#before','1,1');await p.click('#announce')
      assert(await p.isVisible('#message'));assert(await p.isHidden('#follow'))
    }
    // AY recovery, BY keeps the now infeasible prior plan, AX no change, BX unfinished.
    const first=task.endsWith('Y')?'1，3 4':task==='BX'?'0':'1 4'
    await p.fill('#before',first);await p.click('#announce')
    assert(await p.isDisabled('#before'))
    assert.equal(await p.inputValue('#after'),'')
    if(task.startsWith('A')){
      assert.equal(await p.locator('.changed:visible').count(),7)
      if(task==='AY')await p.screenshot({path:'work/contest173/study'+p.viewportSize().width+'.png',fullPage:true})
    }
    assert(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth))
    await p.fill('#after',task==='BY'||task==='BX'?first:'1,4')
    await p.click('#stop')
    assert(await p.isDisabled('#after'))
    for(const field of ['clicks','errors','hints'])await p.fill('[name='+field+']','0')
    if(task.startsWith('B'))await p.selectOption('[name=accept]','不适用')
    else assert(await p.isHidden('[name=accept]'))
    assert(await p.isDisabled('#export'))
    await p.click('#save')
    if(i<3)assert.equal(await p.locator('#results').textContent(),'')
   }
   assert.equal(await p.locator('#results p').count(),4)
   const [file]=await Promise.all([p.waitForEvent('download'),p.click('#export')])
   assert.match(file.suggestedFilename(),/^study-synthetic-/)
   const [header,...data]=fs.readFileSync(await file.path(),'utf8').trim().split(/\r?\n/).map(x=>x.split(','))
   assert.equal(data.length,4)
   const rows=data.map(row=>{
    assert.equal(row.length,header.length)
    return Object.fromEntries(header.map((field,j)=>[field,row[j]]))
   })
   assert.equal(new Set(rows.map(r=>r.id)).size,1)
   assert.equal(rows.map(r=>r.method+r.scene).join(' '),expected)
   const table=Object.fromEntries(rows.map(r=>[r.method+r.scene,r]))
   for(const r of rows){
     assert.equal(r.source,'synthetic');assert.equal(r.schema,'bridge179')
     assert.equal(r.sequence,expected.replaceAll(' ','_'))
     assert.equal(r.accept,'不适用')
     assert(Math.abs(+r.seconds-r.firstSeconds-r.reviewSeconds)<0.002)
   }
   assert.equal(table.AX.beforeOptimal,'true');assert.equal(table.AX.changed,'false')
   assert.equal(table.AX.afterOptimal,'true');assert.equal(table.AX.recovered,'NA')
   assert.equal(table.AX.maintained,'1');assert.equal(table.BX.affected,'NA');assert.equal(table.BX.changed,'NA')
   assert.equal(table.AY.before,'1|3|4');assert.equal(table.AY.after,'1|4')
   assert.equal(table.AY.affected,'true');assert.equal(table.AY.recovered,'1')
   assert.equal(table.BY.afterReason,'transfer');assert.equal(table.BY.recovered,'0')
   assert.equal(table.BX.beforeReason,'unfinished');assert.equal(table.BX.recovered,'NA')
   await file.delete()
   await p.uncheck('#consent')
   assert(await p.isDisabled('#export'));assert(await p.isDisabled('#start'))
   assert.equal(await p.locator('#results').textContent(),'')
   await p.check('#consent');await p.click('#start');await p.fill('#before','1')
   await p.click('#reset')
   assert.equal(await p.inputValue('#before'),'');assert(await p.isDisabled('#start'))
   // Genuine consent is never simulated. Verify that switching modes requires new consent.
   await p.selectOption('#source','consented')
   assert(await p.isDisabled('#start'))
   assert.match(await p.innerText('#permission'),/自愿同意/)
   await p.click('#reset')
   assert.equal(await p.inputValue('#source'),'synthetic')
   assert.equal(await p.isChecked('#consent'),false)
   assert.deepEqual(network,[])
   assert.deepEqual(errors,[])
   console.log('Synthetic offline study',expected,'passed: consent, order, scoring, CSV, withdrawal')
   await p.close()
  }
 }finally{await b.close()}
})().catch(error=>{console.error(error);process.exitCode=1})
