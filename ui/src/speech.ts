import {computed,ref,shallowRef,onActivated,onMounted,onDeactivated,onUnmounted,watch,type ComputedRef} from 'vue'
import {ElMessage} from 'element-plus'
import {sessionHeaders} from './http'

// Voice audio is synthesized by the AI service via `/api/ai/tts` using a
// server-side local offline Piper model, lazily loaded on first use and
// verified with SHA-256 digests (`TTS_MODEL_SHA256` / `TTS_CONFIG_SHA256`).
// The list below is retained only for backwards-compatible display of old preferences.
export function localChinese(voices:SpeechSynthesisVoice[]){
 const rank=(v:SpeechSynthesisVoice)=>
  (/^(zh[-_]?(cn|hans)|cmn)/i.test(v.lang)?100:0)+
  (/natural|premium|enhanced|neural|高质量|自然|增强|高品质/i.test(v.name)?40:0)+
  (/yaoyao|瑶瑶|tingting|婷婷/i.test(v.name)?10:0)+(v.default?1:0)
 return voices.filter(v=>v.localService&&/^(zh|cmn|yue)([-_]|$)/i.test(v.lang))
 .sort((a,b)=>rank(b)-rank(a))
}
export function voiceName(v:SpeechSynthesisVoice){
 const name=v.name.replace(/^Microsoft\s+/i,'').split(' - ')[0]
 const friendly:Record<string,string>={Huihui:'慧慧',Yaoyao:'瑶瑶',Kangkang:'康康',Tingting:'婷婷'}
 return friendly[name]||name
}
export function narration(raw:string){
 // Suppress the entire answer for account/credential content, even inside markup.
 const scan=raw.normalize('NFKC').replace(/[\s\u200B-\u200F\uFEFF*_~]/g,'')
 if(/密码|口令|验证码|密钥|秘钥|票码|签到码|邀请码|恢复码|令牌|学号|身份证|手机号|二维码|(?:pass(?:word|code)|bearer|token|api[-_]?key|secret|otp)[:=]|[a-z0-9-]{27,}|\d{6,}|[\w.+-]+@[\w.-]+\.\w+/i.test(scan))return []
 const plain=raw
  .replace(/(?:\x60{3}|~{3})[\s\S]*?(?:\x60{3}|~{3}|$)/g,' ')
  .replace(/\x60[^\x60\n]*\x60|<[^>\n]*>|!\[[^\]]*\]\([^)]*\)/g,' ')
  .replace(/\[([^\]]+)\]\([^)]*\)/g,'$1')
  .replace(/(?:https?:\/\/|www\.)[^\s，。！？；]+|\[(?:来源|引用)?\s*[\d,， -]+\]/gi,' ')
  .replace(/^\s*(?:[-*+>#]+\s*|\d+\s*[·.、]\s*)/gm,'')
  .replace(/[*#_~|\x60]/g,'').replace(/[·•]/g,'，')
  .replace(/(\d{1,2}):([0-5]\d)(?::[0-5]\d)?/g,(_,h,m)=>Number(h)+'点'+(Number(m)===0?'整':Number(m)+'分'))
  .replace(/[ \t]+/g,' ').trim()
 return (plain.match(/[^。？！；\n]{1,88}[。？！；]?/gu)||[]).map(x=>x.trim()).filter(x=>/[\p{L}\p{N}]/u.test(x))
}
export function useSpeech(owner?:ComputedRef<string>){
 const current=ref(-1),auto=ref(false),paused=ref(false),preferred=ref(''),rate=ref(1),pitch=ref(1.08)
 const voices=shallowRef<SpeechSynthesisVoice[]>([])
 const selected=computed(()=>voices.value.find(v=>v.voiceURI===preferred.value)||voices.value[0])
 const engine=window.speechSynthesis
 const supported=typeof window.fetch==='function'&&typeof window.Audio==='function'
 const available=computed(()=>supported)
 const unavailable=supported?'语音合成服务暂不可用，请稍后重试。':'当前浏览器不支持音频播放。'
 let generation=0,alive=false,queue:string[]=[],timer=0,settingsKey='',audio:HTMLAudioElement|undefined,audioUrl=''
 function releaseAudio(){
  if(audio){audio.onended=null;audio.onerror=null;audio.pause();audio.src='';audio=undefined}
  if(audioUrl){URL.revokeObjectURL(audioUrl);audioUrl=''}
 }
 function stop(){
  generation++
  const active=current.value!==-1
  current.value=-1
  paused.value=false
  queue=[]
  clearTimeout(timer)
  if(active)engine?.cancel()
  releaseAudio()
 }
 function refresh(){
  if(!supported)return
  const all=engine?.getVoices?.()||[]
  const chinese=localChinese(all)
  // Keep old browser preferences readable, while playback itself uses server-side local offline Piper TTS.
  voices.value=chinese.length?chinese:(all.filter(v=>v.localService).length?all.filter(v=>v.localService):all)
  if(!preferred.value&&voices.value.length){
   const girl=voices.value.find(x=>/yaoyao|tingting|huihui|瑶瑶|婷婷|慧慧|female|女/i.test(x.name))
   preferred.value=(girl||voices.value[0]).voiceURI
  }
  if(!available.value){auto.value=false;stop()}
 }
 function read(key:string){
  stop()
  auto.value=false
  preferred.value=''
  rate.value=1
  settingsKey=key?'zx:voice:183:'+key:''
  if(!settingsKey)return
  try{
   const cfg=JSON.parse(localStorage.getItem(settingsKey)||'{}')
   if(typeof cfg.voice==='string')preferred.value=cfg.voice
   if([0.85,1,1.15,1.3].includes(cfg.rate))rate.value=cfg.rate
   if(typeof cfg.pitch==='number'&&cfg.pitch>=0.5&&cfg.pitch<=2)pitch.value=cfg.pitch
  }catch{}
 }
 if(owner)watch(owner,read,{immediate:true,flush:'sync'})
 function configure(voice:string,speed:number,tone=1.08){
  stop()
  preferred.value=voice
  rate.value=speed
  pitch.value=tone
  if(settingsKey)try{localStorage.setItem(settingsKey,JSON.stringify({voice,rate:speed,pitch:tone}))}catch{}
 }
 function girl(){
  refresh()
  const v=voices.value.find(x=>/^(zh|cmn)([-_]|$)/i.test(x.lang)&&/yaoyao|tingting|huihui|瑶瑶|婷婷|慧慧|female|女/i.test(x.name))
  configure((v||selected.value||voices.value[0])?.voiceURI||'',rate.value,1.14)
 }
 function toggle(){
  stop()
  refresh()
  if(!available.value){ElMessage.info(unavailable);return}
  auto.value=!auto.value
 }
 async function next(){
  if(!queue.length||!alive||document.hidden||!available.value||paused.value)return stop()
  const id=generation,text=queue[0]
  const fail=()=>{
   if(id!==generation)return
   stop()
   auto.value=false
   ElMessage.warning('声音未播放，点「朗读回答」重试或换个音色。')
  }
  // Server-side local offline Piper TTS (`/api/ai/tts`) is the default. The AI
  // service lazily loads the model on first use with SHA-256 digest verification,
  // so clients do not need a local voice pack or an extra application.
  timer=window.setTimeout(fail,10000)
  try{
   const headers=await sessionHeaders()
   if(id!==generation)return
   const response=await fetch('/api/ai/tts',{method:'POST',headers:{...headers,'Content-Type':'application/json','Cache-Control':'no-store'},body:JSON.stringify({text}),cache:'no-store'})
   if(!response.ok||id!==generation)throw new Error('tts unavailable')
   const blob=await response.blob()
   if(id!==generation)return
   clearTimeout(timer)
   audioUrl=URL.createObjectURL(blob)
   audio=new Audio(audioUrl)
   audio.playbackRate=rate.value
   audio.onended=()=>{
    if(id!==generation)return
    releaseAudio()
    queue.shift()
    if(!queue.length){current.value=-1;stop();return}
    generation++
    timer=window.setTimeout(next,90)
   }
   audio.onerror=fail
   await audio.play()
  }catch{fail()}
 }
 function pause(){
  if(current.value===-1)return
  paused.value=!paused.value
  if(audio){
   // Keep this clip's completion callback valid across pause and resume.
   const clip=audio
   if(paused.value)clip.pause()
   else clip.play().catch(()=>{if(clip===audio)clip.onerror?.(new Event('error'))})
  }else if(paused.value){
   generation++
   clearTimeout(timer)
  }else next()
 }
 function speak(text:string,index:number){
  const same=current.value===index
  stop()
  if(same||!alive||document.hidden||!text.trim())return
  refresh()
  if(!available.value){ElMessage.info(unavailable);return}
  const parts=narration(text)
  if(!parts.length){ElMessage.info('这条内容不适合朗读，请查看文字。');return}
  window.dispatchEvent(new Event('zx-stop-mic'))
  queue=parts
  current.value=index
  next()
 }
 // One delivery per originating request. Stopping, closing the dock, changing
 // identity or hiding the page also invalidates replies still in flight.
 function begin(){
  stop()
  const serial=generation
  let sent=false
  const granted=!!owner?.value&&alive&&!document.hidden&&auto.value
  return (text:string,index=Number.MAX_SAFE_INTEGER)=>{
   if(!granted||sent||serial!==generation||!auto.value||!alive||document.hidden)return
   sent=true
   speak(text,index)
  }
 }
 function hide(){if(document.hidden)stop()}
 function bind(){
  alive=true
  refresh()
  engine?.addEventListener?.('voiceschanged',refresh)
  document.addEventListener('visibilitychange',hide)
  window.addEventListener('pagehide',stop)
  window.addEventListener('zx-stop-audio',stop)
 }
 function release(){
  alive=false
  stop()
  engine?.removeEventListener?.('voiceschanged',refresh)
  document.removeEventListener('visibilitychange',hide)
  window.removeEventListener('pagehide',stop)
  window.removeEventListener('zx-stop-audio',stop)
 }
 onMounted(bind);onActivated(bind);onUnmounted(release);onDeactivated(release)
 return {current,speak,stop,pause,paused,begin,auto,toggle,voices,selected,available,rate,pitch,configure,girl,refresh,unavailable}
}
