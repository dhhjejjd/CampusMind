<script setup lang="ts">
import {ref,watch,onMounted,onActivated,onDeactivated,onUnmounted} from 'vue'
import {Mic,Square} from 'lucide-vue-next'
const text=defineModel<string>({required:true})
const props=defineProps<{limit:number;disabled:boolean}>()
const Recognition=(window as any).SpeechRecognition||(window as any).webkitSpeechRecognition
const lang=ref('zh-CN'),live=ref(false),hint=ref(''),partial=ref(''),confirm=ref(false)
let engine:any,deadline=0,approved=false
const continuous=ref(false),level=ref(0),meter=ref(false)
let stream:MediaStream|undefined,ctx:AudioContext|undefined,frame=0
async function monitor(session:any){
 if(!meter.value||!navigator.mediaDevices?.getUserMedia)return
 try{
  const mic=await navigator.mediaDevices.getUserMedia({audio:true})
  if(session!==engine){mic.getTracks().forEach(t=>t.stop());return}
  stream=mic
  ctx=new AudioContext()
  const analyzer=ctx.createAnalyser()
  analyzer.fftSize=512
  ctx.createMediaStreamSource(mic).connect(analyzer)
  const data=new Uint8Array(analyzer.fftSize)
  function sample(){
   if(session!==engine)return
   analyzer.getByteTimeDomainData(data)
   level.value=Math.min(1,Math.sqrt(data.reduce((sum,x)=>sum+(x-128)**2,0)/data.length)/32)
   frame=requestAnimationFrame(sample)
  }
  sample()
 }catch{if(session===engine)meter.value=false}
}
function reset(){
 cancelAnimationFrame(frame)
 stream?.getTracks().forEach(t=>t.stop())
 stream=undefined
 void ctx?.close().catch(()=>{})
 ctx=undefined
 level.value=0
 const old=engine
 engine=null
 clearTimeout(deadline)
 partial.value=''
 live.value=false
 confirm.value=false
 try{old?.abort()}catch{}
}
function cancel(){reset();hint.value=''}
function begin(){
 if(!window.isSecureContext||!Recognition){hint.value='语音识别不可用。请使用支持语音的浏览器和安全连接，或使用系统键盘听写。';return}
 if(!approved){confirm.value=true;return}
 start()
}
function start(){
 if(props.disabled||live.value)return
 approved=true
 confirm.value=false
 window.dispatchEvent(new Event('zx-stop-audio'))
 try{
  const r=engine=new Recognition()
  r.lang=lang.value;r.interimResults=true;r.continuous=continuous.value
  live.value=true
  hint.value='正在连接麦克风…'
  r.onstart=()=>{if(engine===r){hint.value='正在听，请说话…';void monitor(r)}}
  r.onresult=(e:any)=>{
   if(engine!==r)return
   let final='',temp=''
   for(let i=e.resultIndex||0;i<e.results.length;i++){
    const row=e.results[i]
    if(row.isFinal)final+=row[0].transcript
    else temp+=row[0].transcript
   }
   partial.value=temp
   if(!final.trim())return
   const next=text.value+(text.value&&lang.value==='en-US'?' ':'')+final.trim()
   if(!continuous.value)reset()
   if(next.length>props.limit){reset();hint.value='超过输入上限，已保留原草稿，请分段录入。';return}
   text.value=next
   hint.value=continuous.value?'已追加，继续听写中…':'已转成文字，请核对后发送。'
  }
  r.onerror=(e:any)=>{
   if(engine!==r)return
   const errors:Record<string,string>={'not-allowed':'未获得麦克风权限，请在浏览器站点设置中允许。','service-not-allowed':'浏览器未开放语音服务，可使用系统听写。','audio-capture':'找不到可用麦克风。','no-speech':'没有听清，请重试。',network:'语音服务连接失败，请检查网络或使用系统听写。','language-not-supported':'当前设备不支持此语言，请切换语言。'}
   reset();hint.value=errors[e.error]||'语音识别中断，原草稿已保留。'
  }
  r.onend=()=>{if(engine===r){reset();hint.value=text.value?'录入结束，请核对草稿。':'未收到识别结果，请重试。'}}
  deadline=window.setTimeout(()=>{if(engine===r){reset();hint.value='录入超时，请重试。'}},45000)
  r.start()
 }catch{reset();hint.value='麦克风启动失败，请使用系统听写或键盘输入。'}
}
function finish(){try{engine?.stop();hint.value='正在转写…'}catch{cancel()}}
function hide(){if(document.hidden)cancel()}
function bind(){window.addEventListener('zx-stop-mic',cancel);document.addEventListener('visibilitychange',hide)}
function release(){cancel();approved=false;window.removeEventListener('zx-stop-mic',cancel);document.removeEventListener('visibilitychange',hide)}
watch(()=>props.disabled,v=>{if(v)cancel()})
watch(text,v=>{if(!v&&!live.value)hint.value=''})
onMounted(bind);onActivated(bind);onUnmounted(release);onDeactivated(release)
</script>
<template>
<div class="dictation">
 <button type="button" :disabled="disabled" :aria-pressed="live" @click="live?finish():begin()"><component :is="live?Square:Mic" :size="16"/>{{live?'结束录入':'语音输入'}}</button>
 <select aria-label="识别语言" v-model="lang" :disabled="live"><option value="zh-CN">普通话</option><option value="zh-HK">粤语</option><option value="en-US">English</option></select>
 <button v-if="live" type="button" @click="cancel">取消</button>
 <meter v-if="live&&meter" aria-label="麦克风音量" min="0" max="1" :value="level"></meter>
 <span role="status">{{partial||hint}}</span>
 <el-dialog class="dictation-consent" v-model="confirm" title="开启语音输入" width="min(410px,92vw)" append-to-body>
 浏览器可能会将音频发送到在线语音服务。请勿口述密码、票码或敏感资料。转写内容会追加到草稿，核对后由你发送。
 <div><el-checkbox v-model="continuous">连续听写（最多 45 秒）</el-checkbox>
 <el-checkbox v-model="meter">显示本机麦克风音量</el-checkbox></div>
 <template #footer><el-button @click="cancel">取消</el-button><el-button type="primary" @click="start">开始录入</el-button></template>
 </el-dialog>
</div>
</template>
<style scoped>
.dictation{display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin:10px 0}
.dictation button,.dictation select{display:flex;align-items:center;gap:5px;border:1px solid var(--line);background:var(--surface);color:inherit;min-height:44px;border-radius:10px;padding:6px 10px;font-size:14px;cursor:pointer}
.dictation button[aria-pressed=true]{background:var(--el-color-danger);color:white}
.dictation span{color:var(--muted);font-size:13px;overflow-wrap:anywhere}
:global(.dictation-consent .el-checkbox),:global(.dictation-consent .el-button){height:auto;min-height:44px;max-width:100%}
:global(.dictation-consent .el-checkbox__label){white-space:normal;overflow-wrap:anywhere}
</style>
