// Real HelpDesk + ElDrawer in Edge, synthetic identity, actual Java responses via isolated HTTP replay.
// Run after mvn package. No live database, student account or external model is used.
const fs=require('node:fs'), path=require('node:path'), os=require('node:os')
const assert=require('node:assert/strict')
const {execFileSync}=require('node:child_process')
const {build}=require('esbuild'), {chromium}=require('playwright-core')
function fixtures(){
 const tmp=fs.mkdtempSync(path.join(os.tmpdir(),'desk253-'))
 try{
  const cp=['target/classes','target/ROOT/WEB-INF/lib/*'].join(path.delimiter)
  execFileSync('javac',['-encoding','UTF-8','-proc:none','-cp',cp,'-d',tmp,'lab/Practice253.java'])
  return JSON.parse(execFileSync('java',['-cp',tmp+path.delimiter+cp,'campus.Practice253'],{encoding:'utf8'}))
 }finally{fs.rmSync(tmp,{recursive:true,force:true})}
}
async function main(){
 const data=fixtures(), style={code:''}
 const old=process.argv[3]==='--baseline'
 const baseline='db91c024d073aeaaccb8f12ac2583f099e55beef'
 // Replay the same component probe at both revisions. Only these two SFCs differ.
 function readSource(file){
  if(old&&['HelpDesk.vue','StudyLab.vue'].includes(path.basename(file)))
   return execFileSync('git',['show',baseline+':ui/src/'+path.basename(file)],{encoding:'utf8'})
  return fs.readFileSync(file,'utf8')
 }
 const keys=['boundary','containment','travel','and','or']
 const answers=[0,1,2,1,2]
 const mock={name:'synthetic',setup(b){
  b.onResolve({filter:/^\.\.\/services\/(store|http)$/},()=>({path:'synthetic',namespace:'stub'}))
  b.onLoad({filter:/.*/,namespace:'stub'},()=>({resolveDir:path.resolve('ui/src/services'),contents:"import {reactive} from 'vue';const student=window.student=reactive({role:'student',user:'fixture'});export const useCampus=()=>student,sessionHeaders=async()=>({}),form=x=>new URLSearchParams(x),http={},setToken=()=>{},token=()=>''"}))
 }}
 const js=(await build({plugins:[mock,require('./child240.cjs')(style,readSource)],stdin:{
  resolveDir:path.resolve('ui/src/components'),loader:'ts',
  contents:`import {createApp} from 'vue'
   import {ElDrawer, ElDialog, ElButton, ElInput} from 'element-plus'
   import Desk from './HelpDesk.vue'
   createApp(Desk).component('ElDrawer',ElDrawer).component('ElDialog',ElDialog).component('ElButton',ElButton).component('ElInput',ElInput).mount('main')`},
  bundle:true,write:false,platform:'browser',define:{'process.env.NODE_ENV':'"production"'}})).outputFiles[0].text
 const browser=await chromium.launch(process.env.CAMPUS_BROWSER?{executablePath:process.env.CAMPUS_BROWSER}:{channel:'msedge'})
 let notebook={now:1800000000,revision:'fresh',items:[]}
 const rows=[], errors=[], posts=[], origin='https://example.invalid/'
 const css=['node_modules/element-plus/dist/index.css','ui/src/assets/styles/theme.css','ui/src/assets/styles/style.css'].map(file=>fs.readFileSync(file,'utf8')).join('\n')
 let fault='', phase='startup', delayed
 try{
  const p=await browser.newPage({viewport:{width:390,height:844},reducedMotion:'reduce'})
  p.on('pageerror',e=>errors.push(e.message))
  p.setDefaultTimeout(5000)
  const replay=async r=>{
   const req=r.request()
   if(req.url()===origin)return r.fulfill({contentType:'text/html',body:'<meta charset="utf-8"><style>'+css+style.code+'</style><main></main>'})
   if(req.url()!==origin+'study-help.jsp'){
    if(['xhr','fetch'].includes(req.resourceType()))errors.push('unexpected '+req.method())
    return r.abort()
   }
   if(req.method()==='GET')return r.fulfill({json:{items:[]}})
   const body=Object.fromEntries(new URLSearchParams(req.postData()))
   posts.push(body)
   if(fault==='503')return r.fulfill({status:503,body:''})
   if(body.action==='contrast'){
    if(fault==='slow')await new Promise(resolve=>{delayed=resolve})
    const item=Object.values(data).find(x=>x.text===body.text)
    const result=structuredClone(item[body.consent==='1'?'outage':'local'])
    if(fault==='topic')result.candidates[0].topic='other'
    return r.fulfill({json:result})
   }
   if(['variant','memory','remember','forget','forgetOne'].includes(body.action)){
    const account=await p.evaluate(()=>window.student.user)
    if(req.headers()['x-study-account']!==account)errors.push('account mismatch')
   }
   if(body.action==='memory')return r.fulfill({json:notebook})
   if(body.action==='forgetOne'){
    if(body.revision!==notebook.revision)return r.fulfill({status:409})
    notebook={...notebook,revision:'removed',items:notebook.items.filter(x=>x.concept!==body.key)}
    return r.fulfill({json:notebook})
   }
   if(body.action==='remember'||body.action==='forget'){
    if(body.revision!==notebook.revision)return r.fulfill({status:409})
    notebook={...notebook,revision:body.action,items:body.action==='forget'?[]:
      [{concept:body.key,stage:0,reviewed:1799999000,due_at:1799999600}]}
    return r.fulfill({json:notebook})
   }
   if(body.action==='variant'){
    const row=data[body.key]
    if(fault==='grade')return r.fulfill({json:row.issue})
    return r.fulfill({json:body.choice===undefined?{...row.issue,revision:notebook.revision}:row.answers[body.choice]})
   }
   if(body.action==='request')return r.fulfill({json:{id:body.id}})
   errors.push('unexpected action')
   return r.abort()
  }
  await p.route('**/*',replay)
  async function mount(){
   await p.goto(origin)
   await p.addScriptTag({content:js})
   await id('open').click()
   await id('desk').waitFor()
  }
  const id=k=>p.getByTestId('help-'+k), button=name=>p.getByRole('button',{name,exact:true})
  const tap=k=>id(k).click()
  const absent=async k=>assert.equal(await id(k).count(),0,k)
  const empty=async()=>assert.equal(await p.evaluate(()=>localStorage.length),0)
  const manual=async key=>{
   if(['and','or'].includes(key)){
    await tap('topic-literature')
    await absent('practice')
    await tap('search-'+key)
   }else await tap('topic-'+key)
  }
  const fit=async()=>assert.ok(await id('desk').evaluate(d=>d.scrollWidth<=d.clientWidth+1&&document.documentElement.scrollWidth<=innerWidth))
  const start=async key=>{
   await absent('explanation')
   await absent('variant')
   const n=posts.length
   await tap('practice')
   await id('variant').waitFor()
   assert.deepEqual(posts.slice(n),[{action:'variant',key}])
   assert.ok((await id('variant').innerText()).includes(data[key].issue.prompt))
   for(const i of [0,1,2])assert.equal(await id('option-'+i).getAttribute('aria-pressed'),'false')
  }
  await mount()
  const beforeAfter={manual:[]}
  for(const topic of ['boundary','containment','travel','literature']){
   await tap('topic-'+topic)
   await id('hint').waitFor()
   if(topic==='literature'&&await id('search-and').isVisible())await tap('search-and')
   beforeAfter.manual.push(await id('practice').isVisible())
  }
  await id('text').fill(data.containment.text)
  await tap('rule')
  await tap('yes')
  beforeAfter.accept=await id('practice').isVisible()
  await tap('reject')
  await tap('topic-containment')
  beforeAfter.afterRejection=await id('practice').isVisible()
  assert.deepEqual(beforeAfter,{manual:Array(4).fill(!old),accept:true,afterRejection:!old})
  if(old){
   assert.deepEqual(errors,[])
   fs.writeFileSync(process.argv[2],JSON.stringify({baseline,width:390,beforeAfter,errors},null,2))
   console.log('REPRODUCED old failure',JSON.stringify(beforeAfter))
   return
  }
  posts.length=0
  for(const mode of ['local','outage'])for(const route of ['manual','accept','reject'])for(const [i,key] of keys.entries()){
   phase=[mode,route,key].join('/')
   await tap('topic-other')
   await absent('practice')
   const n=posts.length
   if(route==='manual'){
    if(mode==='outage'){
     const text=data.unclear.text
     await id('text').fill(text)
     await tap('analyze')
     await p.getByText(data.unclear.outage.question).waitFor()
     await absent('contrast')
     assert.deepEqual(posts.slice(n),[{action:'contrast',text,consent:'1'}])
    }
    await manual(key)
    assert.equal(posts.length,n+Number(mode==='outage'))
   }else{
    const from=route==='accept'?key:(i<3?'or':'containment')
    const text=data[from].text
    await id('text').fill(text)
    await tap(mode==='local'?'rule':'analyze')
    await id('contrast').waitFor()
    assert.deepEqual(posts.slice(n),[{action:'contrast',text,consent:mode==='local'?'0':'1'}])
    assert.match(await id('contrast').innerText(),/站内规则/)
    await absent('practice')
    if(route==='accept')await tap('candidate-'+key)
    else{
     await tap('candidate-'+from)
     await tap('reject')
     await absent('practice')
     await manual(key)
    }
   }
   await start(key)
   const choice=route==='reject'?0:answers[i]
   await tap('option-'+choice)
   await id('explanation').waitFor()
   assert.deepEqual(posts.at(-1),{action:'variant',key,choice:String(choice)})
   const feedback=await id('explanation').innerText()
   assert.ok(feedback.includes(data[key].answers[choice].why))
   assert.ok(feedback.includes(choice===answers[i]?'答对了':'再想想'))
   assert.ok(await id('option-0').isDisabled())
   await empty()
   await fit()
   rows.push({mode,route,key,choice,passed:true})
   if(route==='accept')await tap('reject')
  }
  phase='storage'
  assert.equal(posts.filter(x=>x.action==='variant').length,60)
  assert.equal(posts.filter(x=>x.action==='contrast').length,25)
  await button('同意在本机保留并换题复习').click()
  await button('撤回并删除本机复习').waitFor()
  assert.equal(await p.evaluate(()=>JSON.parse(Object.values(localStorage)[0]).concept),'or')
  const other=await browser.newPage({viewport:{width:390,height:844}})
  await other.route('**/*',replay)
  await other.goto(origin)
  await other.addScriptTag({content:js})
  await other.getByTestId('help-open').click()
  await other.getByTestId('help-desk').waitFor()
  assert.equal(await other.evaluate(()=>localStorage.length),0)
  assert.equal(await other.getByRole('button',{name:'撤回并删除本机复习'}).count(),0)
  await other.close()
  await manual('and')
  await start('and')
  await button('撤回并删除本机复习').click()
  await empty()
  await tap('option-1')
  await id('explanation').waitFor()
  await button('暂存本页').click()
  await id('desk').waitFor({state:'hidden'})
  await tap('open')
  await id('desk').waitFor()
  await absent('variant')
  await absent('explanation')
  await mount()
  await empty()
  await absent('variant')
  await absent('practice')
  phase='after revocation'
  const initial=posts.length
  for(const key of keys){
   await manual(key)
   await start(key)
   await tap('option-0')
   await id('explanation').waitFor()
   await empty()
  }
  await tap('search-and')
  await start('and')
  await tap('option-0')
  await id('explanation').waitFor()
  await tap('search-or')
  await start('or')
  assert.ok(posts.slice(initial).every(x=>x.action==='variant'))
  await mount()
  await empty()
  phase='direct refusal and uncertain'
  await id('text').fill(data.containment.text)
  await tap('rule')
  await tap('reject')
  await absent('practice')
  await manual('travel')
  await start('travel')
  await tap('rule')
  await tap('unsure')
  await id('examples').waitFor()
  await absent('practice')
  await tap('yes')
  await start('containment')
  await tap('no')
  await start('boundary')
  phase='delayed draft'
  fault='slow'
  const sentContrast=p.waitForRequest(r=>r.url()===origin+'study-help.jsp')
  await tap('rule')
  await sentContrast
  assert.ok(await id('text').isDisabled())
  // Simulate a late input event, even though normal editing is disabled during analysis.
  await id('text').evaluate(t=>{
   const saved=t.value
   for(const value of ['其他问题',saved]){t.value=value;t.dispatchEvent(new Event('input',{bubbles:true}))}
  })
  for(let i=0;!delayed&&i<100;i++)await new Promise(resolve=>setTimeout(resolve,10))
  assert.equal(typeof delayed,'function')
  delayed()
  fault=''
  await p.locator('[data-testid="help-desk"][aria-busy="false"]').waitFor()
  await absent('contrast')
  await absent('practice')
  phase='account change'
  await id('text').fill(data.travel.text)
  await manual('travel')
  const sent=posts.length
  await id('practice').evaluate(b=>{b.click();b.click()})
  await id('variant').waitFor()
  assert.deepEqual(posts.slice(sent),[{action:'variant',key:'travel'}])
  await tap('option-0')
  await id('explanation').waitFor()
  await p.evaluate(()=>{window.student.user='fixtureB'})
  await id('desk').waitFor({state:'hidden'})
  await tap('open')
  assert.equal(await id('text').inputValue(),'')
  await absent('variant')
  await absent('explanation')
  await absent('practice')
  phase='fallback'
  await p.setViewportSize({width:320,height:790})
  await id('text').fill(data.travel.text)
  await button('识别图片').click()
  const dialog=p.getByRole('dialog',{name:'提取海报或课表文字'})
  await dialog.waitFor()
  await dialog.getByRole('textbox').fill('合成测试条目')
  assert.ok(await dialog.evaluate(d=>d.scrollWidth<=d.clientWidth+1))
  // Chromium sizes native file inputs differently across platforms and font settings.
  const picker=dialog.locator('input[type=file]')
  const sizes=[]
  async function checkSize(width,px,stage){
   assert.equal(await picker.count(),stage==='draft'?1:0)
   assert.equal(await dialog.locator('.el-dialog__footer button').count(),stage==='draft'?3:2)
   const layout=await dialog.evaluate(d=>{
    const panel=d.querySelector('.el-dialog')
    const actions=d.querySelector('.el-dialog__footer')
    const content=d.querySelector('.el-dialog__body')
    const file=content.querySelector('input[type=file]')?.getBoundingClientRect()
    const bounds=content.getBoundingClientRect()
    return {
     widths:[d,panel,content,actions].map(el=>[el.clientWidth,el.scrollWidth]),
     fileFits:!file||file.height>=44&&file.width>0&&file.left>=bounds.left-1&&file.right<=bounds.right+1,
     actionsFit:[...actions.querySelectorAll('button')].every(b=>b.offsetHeight>=44&&b.scrollWidth<=b.clientWidth+1)
    }
   })
   sizes.push({width,px,stage,...layout})
   assert.ok(layout.fileFits&&layout.actionsFit&&layout.widths.every(([client,scroll])=>client>0&&scroll<=client+1),
    JSON.stringify(sizes.at(-1)))
  }
  for(const [width,px] of [[320,0],[280,0],[390,0],[320,20],[280,20],[390,24]]){
   await p.setViewportSize({width,height:790})
   await picker.evaluate((file,size)=>{file.style.fontSize=size?size+'px':''},px)
   await checkSize(width,px,'draft')
   assert.equal(await picker.getAttribute('aria-label'),'选择待识别图片')
   await picker.click({trial:true})
   await button('加入日历').click()
   await button('返回核对').waitFor()
   const fields=dialog.locator('.time-pair input')
   assert.equal(await fields.count(),4)
   for(const [i,v] of ['2027-01-08','14:00','2027-01-08','15:00'].entries())await fields.nth(i).fill(v)
   await checkSize(width,px,'calendar')
   assert.ok(await fields.evaluateAll(list=>list.every(f=>f.offsetHeight>=44&&f.offsetWidth<=f.parentElement.clientWidth+1)))
   assert.ok(await button('下载日历').isEnabled())
   for(let i=0;i<4;i++){
    const field=fields.nth(i),value=await field.inputValue()
    assert.ok(value)
    await field.fill('')
    assert.ok(await button('下载日历').isDisabled())
    await field.fill(value)
    assert.ok(await button('下载日历').isEnabled())
   }
   await fields.last().fill('13:59')
   await button('下载日历').click()
   assert.ok((await dialog.getByRole('status').innerText()).trim().length>0)
   assert.equal(await button('下载日历').isEnabled(),true)
   await button('返回核对').click()
   assert.equal(await dialog.getByRole('textbox').inputValue(),'合成测试条目')
  }
  await p.setViewportSize({width:320,height:790})
  await button('插入草稿').click()
  await dialog.waitFor({state:'hidden'})
  assert.ok((await id('text').inputValue()).endsWith('合成测试条目'))
  await p.setViewportSize({width:320,height:480})
  await button('识别图片').click()
  await dialog.waitFor()
  assert.equal(await dialog.getByRole('textbox').inputValue(),'')
  await dialog.getByRole('textbox').fill('不插入')
  await dialog.getByRole('button',{name:'取消'}).click()
  await dialog.waitFor({state:'hidden'})
  assert.ok((await id('text').inputValue()).endsWith('合成测试条目'))
  await p.setViewportSize({width:320,height:790})
  await id('text').fill(data.travel.text)
  for(const failure of ['topic','503']){
   fault=failure
   await tap('analyze')
   await p.getByText(/请手动选择疑点/).waitFor()
   await absent('contrast')
   await absent('practice')
   fault=''
   await manual('travel')
   await start('travel')
   await fit()
  }
  fault='grade'
  await tap('option-2')
  await p.getByText(/练习暂时不可用/).waitFor()
  await absent('explanation')
  fault=''
  await tap('option-2')
  await id('explanation').waitFor()
  await manual('or')
  await start('or')
  await tap('option-2')
  await id('explanation').waitFor()
  phase='review notebook'
  assert.equal(posts.filter(x=>x.action==='remember').length,0)
  await p.getByTestId('memory-save').click()
  await p.getByText('已保存到复习本。').waitFor()
  assert.deepEqual(posts.at(-1),{action:'remember',key:'or',choice:'2',revision:'fresh'})
  await p.getByTestId('memory-open').click()
  await p.getByText(/已到复习时间/).waitFor()
  await button('再练一遍').click()
  await id('variant').waitFor()
  assert.deepEqual(posts.at(-1),{action:'variant',key:'or'})
  await p.getByTestId('memory-open').click()
  await button('移除该知识点').click()
  await p.getByText(/还没有记录/).waitFor()
  assert.deepEqual(posts.at(-1),{action:'forgetOne',key:'or',revision:'remember'})
  notebook={...notebook,items:[{concept:'travel',stage:0,reviewed:1799999000,due_at:1799999600}]}
  await button('私密草稿').click()
  await p.getByTestId('memory-open').click()
  await button('清空复习本').click()
  assert.equal(posts.filter(x=>x.action==='forget').length,0)
  await button('确认清空').click()
  await p.getByText(/还没有记录/).waitFor()
  assert.deepEqual(posts.at(-1),{action:'forget',revision:'removed'})
  await button('私密草稿').click()
  await manual('or')
  await start('or')
  await tap('option-2')
  await id('explanation').waitFor()
  phase='consent'
  await tap('peer')
  await id('review-local').waitFor()
  await tap('cancel')
  assert.equal(posts.filter(x=>x.action==='request').length,0)
  await tap('peer')
  await tap('confirm')
  await p.getByText(/已登记。同一疑点/).waitFor()
  const requests=posts.filter(x=>x.action==='request')
  assert.equal(requests.length,1)
  const {id:reference,...payload}=requests[0]
  assert.ok(reference)
  assert.deepEqual(payload,{action:'request',topic:'literature',channel:'peer',consent:'1'})
  await empty()
  assert.deepEqual(errors,[])
  assert.equal(rows.length,30)
  const result={engine:browser.version(),sizes,width:390,beforeAfter,rows,extras:['separate browser storage','direct refusal','unsure/yes/no','AND to OR','all five after revoke','late draft','image dialog','double click','switch user','stash','revoke','reload','bad topic','503','retry grade','320px','broad topic only'],errors}
  if(process.argv[2])fs.writeFileSync(process.argv[2],JSON.stringify(result,null,2))
  console.log('PASS 30/30 paths at 390px, 320px fallback, storage, grade retry, no implicit registration; real Java fixtures, synthetic HTTP')
 }catch(e){console.error('Phase:',phase);throw e}finally{await browser.close()}
}
main().catch(e=>{console.error(e);process.exitCode=1})
