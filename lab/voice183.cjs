// Offline Chromium harness for the production controls and speech lifecycle.
// Only synthetic inputs. Stub speech output before mounting, never record audio.
const fs=require('node:fs'),assert=require('node:assert/strict'),{chromium}=require('playwright-core')
const {compileTemplate,compileStyle}=require('vue/compiler-sfc')
const {buildSync}=require('esbuild')
const chat=fs.readFileSync('ui/src/Chat.vue','utf8')
const html=chat.match(/<section class="read-aloud"[\s\S]+?<\/section>/)[0]
const template=compileTemplate({filename:'Chat.vue',source:html,id:'data-v-suite',compilerOptions:{expressionPlugins:['typescript']}})
assert.deepEqual(template.errors,[])
const style=compileStyle({filename:'Chat.vue',id:'data-v-suite',source:chat.match(/\.read-aloud,\.voice-options[\s\S]*?(?=\.ask-box\{margin-top)/)[0]})
assert.deepEqual(style.errors,[])
assert.match(chat,/id !== sequence \|\| ctrl\?\.signal\.aborted/)
assert.match(chat,/if \(ok \|\| retracted\) return/)
assert.match(chat,/if\(regular&&typeof .*announce\(f\.data\.reply/)
const src=template.code+'\n'+
  "import {createApp,ref,computed} from 'vue';import {useSpeech,narration,localChinese} from './ui/src/speech';"+
  "import {Play,Pause,AudioLines,Square} from 'lucide-vue-next';"+
  "const owner=ref('synthetic-student'),app=createApp({render,setup(){"+
  "const voicePanel=ref(false),voice=useSpeech(computed(()=>owner.value)),mode=ref('regular');"+
  chat.slice(chat.indexOf('const {current:reading'),chat.indexOf('watch([mode,scope,tid,graph,'))+
  chat.slice(chat.indexOf('function sampleVoice()'),chat.indexOf('const showGuide='))+
  "Object.assign(window,{voice,owner,narration,localChinese});return {Pause,Play,voice,auto,voicePanel,available,rate,mode,paused,reading,stopReading,sampleVoice}}});"+
  "app.component('AudioLines',AudioLines);app.component('Play',Play);app.component('Square',Square);app.mount('#app')"
const build=buildSync({stdin:{contents:src,resolveDir:process.cwd(),loader:'ts'},bundle:true,write:false,define:{'process.env.NODE_ENV':'"production"'},platform:'browser',format:'iife'})
;(async()=>{
 const b=await chromium.launch(process.env.CAMPUS_BROWSER?{executablePath:process.env.CAMPUS_BROWSER}:{channel:'msedge'})
 try{
  const p=await b.newPage({viewport:{width:320,height:760}})
  const errors=[],network=[]
  p.setDefaultTimeout(4000)
  p.on('pageerror',e=>errors.push(e.message))
  await p.route('**/*',route=>{
   if(route.request().url()==='https://voice.invalid/')return route.fulfill({contentType:'text/html',body:'<!doctype html><meta charset="utf-8"><style>button,select{font:inherit}body{margin:24px;--surface:white;--muted:#445;--line:#eee;--el-color-primary:navy;--el-text-color-secondary:#999}'+style.code+'</style><div id="app"></div>'})
   network.push(route.request().resourceType());return route.abort()
  })
  await p.goto('https://voice.invalid/')
  await p.evaluate(()=>{
   sessionStorage.setItem('zx-session','synthetic')
   window.lines=[]
   window.events=[]
   window.micStops=0
   window.addEventListener('zx-stop-mic',()=>window.micStops++)
   const options=['外部','慧慧','自然普通话','瑶瑶'].map((name,i)=>({name,lang:'zh-CN',localService:i>0,voiceURI:'v'+i}))
   window.options=options
   Object.defineProperty(window,'speechSynthesis',{value:undefined,configurable:true})
   window.Audio=class {
    constructor(url){this.src=url;window.current=this}
    async play(){events.push(['play',this.playbackRate])}
    pause(){events.push(['pause'])}
   }
   window.fetch=async(url,init)=>{
    lines.push([url,init.method,init.headers.Authorization,init.cache,JSON.parse(init.body).text])
    if(window.hold)return new Promise(resolve=>{window.release=resolve})
    return new Response(new Blob(['synthetic'],{type:'audio/wav'}),{status:window.statusCode||200})
   }
  })
  await p.addScriptTag({content:build.outputFiles[0].text})
  assert.deepEqual(errors,[])
  const toggle=p.getByRole('switch',{name:'自动语音回答'})
  const click=name=>p.getByRole('button',{name,exact:true}).click()
  const lines=()=>p.evaluate(()=>window.lines)
  const played=n=>p.waitForFunction(n=>window.events.filter(e=>e[0]==='play').length>=n,n)
  const request=text=>['/api/ai/tts','POST','Bearer synthetic','no-store',text]
  assert.deepEqual(await p.evaluate(()=>localChinese(options).map(v=>v.name)),['自然普通话','瑶瑶','慧慧'])
  assert.equal(await toggle.getAttribute('aria-checked'),'false')
  await p.evaluate(()=>window.voice.begin()('默认静音'))
  assert.equal((await lines()).length,0)
  await toggle.click()
  await p.evaluate(()=>{const reply=voice.begin();reply('**下午** [讲座](https://example.org) 15:00 开始。');reply('重复')})
  await played(1)
  assert.deepEqual(await lines(),[request('下午 讲座 15点整 开始。')])
  assert.equal(await p.evaluate(()=>micStops),1)
  await click('暂停');await click('继续')
  await played(2)
  assert.deepEqual(await p.evaluate(()=>events),[['play',1],['pause'],['play',1]])
  await p.evaluate(()=>current.onended())
  assert.equal(await p.evaluate(()=>voice.current.value),-1)
  assert.equal((await lines()).length,1)
  await click('音色')
  await click('标准中文语音（离线）')
  await p.getByLabel('朗读速度').selectOption('0.85')
  await click('试听')
  await played(3)
  assert.deepEqual((await lines()).at(-1),request('你好，我是小知。'))
  assert.equal(await p.evaluate(()=>current.playbackRate),0.85)
  await p.evaluate(()=>current.onended())
  await played(4)
  assert.deepEqual((await lines()).at(-1),request('今天下午三点，我们在图书馆见。'))
  assert(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth))
  await p.evaluate(()=>{window.stale=current.onended})
  await click('停止播放')
  await p.evaluate(()=>{
   const late=voice.begin()
   window.dispatchEvent(new Event('zx-stop-audio'))
   late('收起浮窗后才收到的回答')
   stale()
   for(const v of ['验证码 1234','票码见下','https://voice.invalid/','ＡＰＩ＿ＫＥＹ：example','A'.repeat(43),'手机号 13800000000'])voice.begin()(v)
   const interrupted=voice.begin()
   Object.defineProperty(document,'hidden',{configurable:true,value:true})
   document.dispatchEvent(new Event('visibilitychange'))
   delete document.hidden
   interrupted('已经切到后台')
  })
  await p.waitForTimeout(150)
  assert.equal((await lines()).length,3)
  await p.evaluate(()=>{const reply=voice.begin();owner.value='synthetic-club';reply('早先账号的回答')})
  assert.equal(await toggle.getAttribute('aria-checked'),'false')
  assert.equal(await p.getByLabel('朗读速度').inputValue(),'1')
  await toggle.click()
  await p.evaluate(()=>voice.begin()('负责人现场概览'))
  await played(5)
  assert.deepEqual((await lines()).at(-1),request('负责人现场概览'))
  assert.equal(await p.evaluate(()=>current.playbackRate),1)
  await p.evaluate(()=>{owner.value='synthetic-student'})
  assert.equal(await p.getByLabel('朗读速度').inputValue(),'0.85')
  await p.evaluate(()=>{
   const set=window.setTimeout
   window.setTimeout=(fn,ms,...args)=>set(fn,ms===10000?50:ms,...args)
   window.hold=true
   voice.toggle()
   voice.begin()('静音超时')
   window.setTimeout=set
  })
  await p.waitForFunction(()=>typeof release==='function'&&!voice.auto.value)
  await p.evaluate(()=>{release(new Response('late'));window.hold=false})
  await p.evaluate(()=>{window.statusCode=503;voice.toggle();voice.begin()('服务不可用')})
  await p.waitForFunction(()=>!voice.auto.value)
  assert.equal(await toggle.getAttribute('aria-checked'),'false')
  assert.equal(await p.evaluate(()=>events.filter(e=>e[0]==='play').length),5)
  assert.equal((await lines()).length,6)
  assert.deepEqual(errors,[]);assert.deepEqual(network,[])
  if(process.env.CM_NATIVE_VOICE==='1'){
   const native=await b.newPage({offline:true})
   await native.setContent('<button>Test</button>')
   await native.evaluate(()=>{
    window.result=[]
    speechSynthesis.getVoices()
    document.querySelector('button').onclick=()=>{
     const voices=speechSynthesis.getVoices().filter(v=>v.lang.startsWith('zh')&&v.localService).slice(0,3)
     window.expected=voices.length
     for(const v of voices){
      const u=new SpeechSynthesisUtterance('合成演练，下午三点。')
      u.volume=0
      u.voice=v
      u.onstart=()=>result.push('start')
      u.onend=()=>result.push('end')
      u.onerror=()=>result.push('error')
      speechSynthesis.speak(u)
     }
    }
   })
   await native.waitForFunction(()=>speechSynthesis.getVoices().some(v=>v.lang.startsWith('zh')&&v.localService),undefined,{timeout:5000})
   await native.locator('button').click()
   await native.waitForFunction(()=>expected>0&&result.length===expected*2,undefined,{timeout:25000})
   const {result,expected}=await native.evaluate(()=>({result,expected}))
   assert.deepEqual(result,Array.from({length:expected},()=>['start','end']).flat())
   console.log('PASS offline native speech, synthetic muted start and end, local voices',expected)
  }
  console.log('PASS voice control 320px: opt-in, speech filtering, once, stop and resume, sample, rate, mock Piper, stale replies, mic, background, account isolation, no native pack, timeout, HTTP failure, no network')
 }finally{await b.close()}
})().catch(e=>{console.error(e);process.exitCode=1})
