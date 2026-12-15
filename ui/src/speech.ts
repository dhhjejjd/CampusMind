import {ref,onActivated,onMounted,onDeactivated,onUnmounted,watch} from 'vue'
import {ElMessage} from 'element-plus'

export function useSpeech(){
 const current=ref(-1)
 let generation=0
 function stop(){
  generation++
  if(current.value>=0)window.speechSynthesis?.cancel()
  current.value=-1
 }
 function speak(text:string,index:number){
  const same=current.value===index
  stop()
  if(same||!text.trim())return
  if(!window.speechSynthesis||!window.SpeechSynthesisUtterance){ElMessage.warning('此浏览器不支持朗读');return}
  window.dispatchEvent(new Event('zx-stop-mic'))
  const id=generation
  current.value=index
  const parts=text.match(/[\s\S]{1,150}(?:[。！？\n]|$)|[\s\S]{1,150}/gu)||[]
  function next(){
   if(id!==generation)return
   const part=parts.shift()
   if(!part){current.value=-1;return}
   const u=new SpeechSynthesisUtterance(part)
   u.lang=/[\u3400-\u9fff]/.test(text)?'zh-CN':'en-US'
   u.onend=next
   u.onerror=()=>{if(id===generation){stop();ElMessage.warning('无法朗读，请检查设备语音包')}}
   window.speechSynthesis.speak(u)
  }
  next()
 }
 function hide(){if(document.hidden)stop()}
 function bind(){document.addEventListener('visibilitychange',hide);window.addEventListener('zx-stop-audio',stop)}
 function release(){stop();document.removeEventListener('visibilitychange',hide);window.removeEventListener('zx-stop-audio',stop)}
 onMounted(bind);onActivated(bind);onUnmounted(release);onDeactivated(release)
 return {current,speak,stop}
}
