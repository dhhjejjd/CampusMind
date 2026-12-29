// Real login + live student chat. Only Piper transport and audio playback are simulated.
// Never print credentials, answers or requests. Use the disposable fixture only.
const fs=require('node:fs'),assert=require('node:assert/strict'),{chromium}=require('playwright-core')
async function run(){
 const port=Number(process.env.CAMPUS_FIXTURE_PORT),vault=process.env.CAMPUS_UI_ACCOUNTS
 assert.ok(Number.isInteger(port)&&port>1024&&port<65536&&![18080,18081,18082,18088,18880].includes(port))
 assert.match(vault,/[/\\]cm175-[\w-]+[/\\]private-accounts\.json$/)
 const origin='http://127.0.0.1:'+port
 const browser=await chromium.launch(process.env.CAMPUS_BROWSER?{executablePath:process.env.CAMPUS_BROWSER}:{channel:'msedge'})
 try{
  const context=await browser.newContext({viewport:{width:1280,height:860},serviceWorkers:'block'})
  let tts=0,firstDay=0,invalidTts=0,posts=0,history=0,cloud=0,external=0,thread=''
  await context.route('**/*',route=>{
   const r=route.request(),url=new URL(r.url())
   if(url.origin!==origin){external++;return route.abort()}
   if(url.pathname==='/api/ai/tts'){
    tts++
    const data=JSON.parse(r.postData()||'{}')
    if(r.method()!=='POST'||!r.headers().authorization?.startsWith('Bearer ')||
       typeof data.text!=='string'||!data.text.trim()||Object.keys(data).length!==1)invalidTts++
    if(data.text?.includes('今天的活动共'))firstDay++
    return route.fulfill({status:200,contentType:'audio/wav',body:Buffer.from('synthetic')})
   }
   if(url.pathname==='/compat/student-chat'){
    if(r.method()==='POST'){
     posts++
     const form=new URLSearchParams(r.postData())
     if(form.get('cloudConsent')||form.get('q')!=='推荐有余位的活动'){cloud++;return route.abort()}
     thread=form.get('thread')
    }else if(url.searchParams.has('thread'))history++
   }
   return route.continue()
  })
  await context.addInitScript(()=>{
   window.count={utterances:0,clears:0,invalid:0}
   // Hold the first sentence until the UI stops it. Extra plays are duplicates.
   window.Audio=class {
    constructor(url){this.src=url}
    async play(){
     if(!this.src.startsWith('blob:'+location.origin+'/'))count.invalid++
     count.utterances++
    }
    pause(){count.clears++}
   }
   Object.defineProperty(window,'speechSynthesis',{value:undefined})
  })
  const p=await context.newPage()
  p.setDefaultTimeout(13000)
  const counts=()=>p.evaluate(()=>window.count)
  const click=name=>p.getByRole('button',{name,exact:true}).first().click()
  const toggle=p.getByRole('switch',{name:'自动语音回答'})
  const ask=async text=>{
   await p.locator('form.composer').getByRole('textbox',{name:'给小知发消息',exact:true}).fill(text)
   await p.locator('form.composer').getByRole('button',{name:'发送',exact:true}).click()
  }
  await p.goto(origin+'/#/login')
  await p.getByPlaceholder('输入校园账号').fill('s003')
  await p.getByPlaceholder('输入密码',{exact:true}).fill(JSON.parse(fs.readFileSync(vault))['s003'])
  await click('登录')
  await p.waitForURL('**/#/home')
  await click('打开小知助手')
  await toggle.waitFor()
  assert.equal(await toggle.getAttribute('aria-checked'),'false')
  await toggle.click()
  await ask('今天有哪些活动')
  await p.locator('.rescue h3').filter({hasText:'今天有哪些活动'}).waitFor()
  await p.waitForFunction(()=>count.utterances>=1)
  await p.waitForTimeout(200)
  assert.equal((await counts()).utterances,1)
  assert.equal(firstDay,1)
  assert.equal(tts,1)
  assert.equal(posts,0)
  await toggle.click()
  assert.ok((await counts()).clears>0)
  await ask('明天有哪些活动')
  await p.locator('.rescue h3').filter({hasText:'明天有哪些活动'}).waitFor()
  // The seed's relative times may all fall outside "tomorrow" on some JVM time zones.
  // Always leave an actual list open, and check its local follow-up still works.
  await ask('未来七天有哪些活动')
  await p.locator('.rescue h3').filter({hasText:'未来七天有哪些活动'}).waitFor()
  await p.locator('.rescue .result-row').first().waitFor()
  await ask('第一场有余位吗')
  await p.locator('.rescue .selected-session').waitFor()
  await p.waitForTimeout(200)
  assert.equal((await counts()).utterances,1)
  assert.equal(posts,0)
  console.log('PASS real student login, dock local activity query once, disabled reply silent, no chat POST')
  await click('展开为完整对话')
  await p.waitForURL('**/#/chat')
  await toggle.click()
  const read=()=>p.waitForResponse(r=>{
   const url=new URL(r.url())
   return !!thread&&r.ok()&&r.request().method()==='GET'&&url.pathname==='/compat/student-chat'&&url.searchParams.get('thread')===thread
  })
  await Promise.all([read(),ask('推荐有余位的活动')])
  await p.locator('.conversation article .bubble').first().waitFor()
  await p.waitForFunction(()=>count.utterances>=2)
  await p.waitForTimeout(300)
  assert.equal((await counts()).utterances,2)
  assert.equal(posts,1)
  await click('新对话')
  await p.locator('.conversation article .bubble').first().waitFor({state:'hidden'})
  await click('历史对话')
  await Promise.all([read(),p.locator('.thread-line>button').first().click()])
  await p.locator('.conversation article .bubble').first().waitFor()
  await p.waitForTimeout(300)
  assert.equal(await toggle.getAttribute('aria-checked'),'true')
  assert.equal((await counts()).utterances,2)
  assert.equal((await counts()).invalid,0)
  assert.equal(invalidTts,0)
  assert.equal(tts,2)
  assert.ok(history>=2)
  assert.equal(posts,1)
  assert.equal(cloud,0)
  assert.equal(external,0)
  console.log('PASS genuine recommendation stream, fresh reply once, immediate readback and reopened history silent, no cloud authorization or external HTTP')
 }finally{await browser.close()}
}
run().catch(e=>{
 console.error(e.name,e.message.split('\n')[0],e.stack.split('\n').filter(s=>s.includes('voice_live183.cjs')).slice(-1))
 process.exitCode=1
})
