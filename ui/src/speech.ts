import {computed,ref,shallowRef,onActivated,onMounted,onDeactivated,onUnmounted,watch,type ComputedRef} from 'vue'
import {ElMessage} from 'element-plus'

// Do not fall back to a vendor's network voice. Prefer the best available
// mainland Chinese pack and keep every supported local choice in the picker.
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
 const available=computed(()=>!!selected.value)
 const engine=window.speechSynthesis
 const supported=!!engine&&!!window.SpeechSynthesisUtterance
 const unavailable=supported?'未找到本机中文声音，请在系统中添加中文语音后再试。':'当前浏览器不能朗读，请更换浏览器。'
 let generation=0,alive=false,queue:string[]=[],timer=0,settingsKey=''
 function stop(){
  generation++
  const active=current.value!==-1
  current.value=-1
  paused.value=false
  queue=[]
  clearTimeout(timer)
  if(active)engine?.cancel()
 }
 function refresh(){
  if(!supported)return
  voices.value=localChinese(engine.getVoices())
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
  if(!v){ElMessage.info('未找到本机中文女声，请在 Windows 设置中添加中文语音后再试。');return}
  configure(v.voiceURI,.98,1.14)
 }
 function toggle(){
  stop()
  refresh()
  if(!available.value){ElMessage.info(unavailable);return}
  auto.value=!auto.value
 }
 function next(){
  if(!queue.length||!alive||document.hidden||!available.value)return stop()
  const id=generation
  const u=new SpeechSynthesisUtterance(queue[0])
  u.voice=selected.value
  u.lang=selected.value.lang
  u.rate=rate.value
  u.pitch=pitch.value
  const fail=()=>{
   if(id!==generation)return
   stop()
   auto.value=false
   ElMessage.warning('声音未播放，点「朗读回答」重试或换个音色。')
  }
  // Some browsers silently refuse delayed playback after a network response.
  timer=window.setTimeout(fail,10000)
  u.onstart=()=>{if(id===generation)clearTimeout(timer)}
  u.onend=()=>{
   if(id!==generation)return
   clearTimeout(timer)
   queue.shift()
   if(!queue.length){current.value=-1;return}
   generation++
   timer=window.setTimeout(next,90)
  }
  u.onerror=fail
  try{engine.speak(u)}catch{fail()}
 }
 function pause(){
  if(current.value===-1)return
  // Cancel and resume at the current sentence. Native pause is unreliable
  // on some mobile browsers, and can leave later utterances muted.
  generation++
  clearTimeout(timer)
  paused.value=!paused.value
  if(paused.value)engine.cancel()
  else next()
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
