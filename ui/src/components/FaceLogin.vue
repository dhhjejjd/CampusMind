<script setup lang="ts">
import {onMounted,onBeforeUnmount,ref} from 'vue'
import {ScanFace,ArrowRight,RefreshCw} from 'lucide-vue-next'
import Camera from './Camera.vue'
import {currentDevice,signCapture,type FaceDevice} from '../services/faceDevice'
const emit=defineEmits<{login:[token:string],password:[]}>()
const state=ref<'checking'|'setup'|'offline'|'ready'|'camera'|'failed'|'unsupported'>('checking')
const busy=ref(false)
const copy={
 checking:['正在检查登录条件','检查期间不会打开摄像头。'],
 setup:['这台设备还没有登记','请先用账号登录，在个人中心开启刷脸登录。如果你已经登记，请使用当时的浏览器和网址。'],
 offline:['暂时不能刷脸','刷脸服务暂不可用。摄像头已关闭，你仍可用账号登录。'],
 unsupported:['请换用常用浏览器','请在支持摄像头的浏览器中打开校园安全网址。'],
 ready:['可以直接刷脸登录','仅在你同意后打开摄像头。请在光线均匀的位置正对镜头。'],
 camera:['请正对镜头','点击下方按钮拍摄一次，用于本人登录核验。'],
 failed:['本次未能确认身份','请检查光线和网络，再试一次。也可以使用账号登录。'],
}
let device:FaceDevice|undefined,challenge='',controller:AbortController|undefined,until=0
function stop(){controller?.abort();controller=undefined;challenge='';if(state.value==='camera')state.value='ready';busy.value=false}
async function request(path:string,headers:Record<string,string>,body?:Blob){
 controller?.abort()
 const task=controller=new AbortController()
 const timer=setTimeout(()=>task.abort(),18000)
 try{
  const reply=await fetch('/api/face/'+path,{method:'POST',cache:'no-store',credentials:'omit',referrerPolicy:'no-referrer',headers,body,signal:task.signal})
  if(!reply.ok)throw new Error()
  return await reply.json()
 }finally{clearTimeout(timer)}
}
let version=0
async function check(start=false){
 const attempt=++version
 stop();state.value='checking'
 if(!window.isSecureContext||!crypto.subtle||!window.indexedDB){state.value='unsupported';return}
 try{
  device=await currentDevice()
  if(version!==attempt)return
  const t=performance.now()
  const result=await request('prepare',device?{'X-Face-Device':device.publicId}:{})
  if(version!==attempt)return
  if(result.state==='setup'){state.value='setup';return}
  if(!device||result.state!=='ready'||!result.challenge)throw Error()
  challenge=result.challenge;until=t+55000
  state.value=start?'camera':'ready'
 }catch{if(version===attempt)state.value='offline'}
}
async function capture(photo:Blob){
 if(!device||busy.value||state.value!=='camera')return
 if(performance.now()>=until){await check();return}
 busy.value=true
 const attempt=version
 try{
  const proof=await signCapture(device,challenge,photo)
  if(attempt!==version)return
  const result=await request('login',{'Content-Type':'image/jpeg','X-Face-Device':device.publicId,'X-Face-Challenge':challenge,'X-Face-Proof':proof},photo)
  if(attempt!==version)return
  if(!result.ok||!result.data?.token)throw Error()
  stop();emit('login',result.data.token)
 }catch{if(attempt===version){stop();state.value='failed'}}
}
function hide(){if(document.hidden){version++;stop();state.value='ready'}else check()}
onMounted(()=>{check();document.addEventListener('visibilitychange',hide)})
onBeforeUnmount(()=>{version++;stop();document.removeEventListener('visibilitychange',hide)})
</script>
<template>
 <section class="face-area" aria-label="刷脸登录">
  <div aria-live="polite">
   <ScanFace v-if="state!=='camera'" :size="46" :stroke-width="1.5" />
   <h2>{{copy[state][0]}}</h2><p>{{copy[state][1]}}</p>
  </div>
  <Camera v-if="state==='camera'" :busy="busy" @capture="capture"/>
  <el-button v-if="state==='ready'" type="primary" size="large" class="wide" @click="check(true)">同意并打开摄像头</el-button>
  <el-button v-if="['offline','failed'].includes(state)" size="large" class="wide" @click="check()"><RefreshCw :size="16"/>重新检查</el-button>
  <button class="back" type="button" @click="emit('password')">用账号登录<ArrowRight :size="16"/></button>
 </section>
</template>
<style scoped>
.face-area{text-align:center;padding:12px 0 0}.face-area svg{color:var(--el-color-primary)}
.face-area h2{font-size:20px;margin:12px 0 8px}.face-area p{font-size:14px;color:var(--muted);line-height:1.8;margin:0 auto 18px;max-width:315px}.face-area :deep(video){width:100%;max-height:228px;object-fit:contain;background:#161e32;border-radius:18px}.face-area :deep(.el-button){width:100%;margin:8px 0}.back{margin:16px auto 0;display:flex;align-items:center;gap:5px;color:var(--el-color-primary);padding:8px}.back:focus-visible{outline:2px solid currentColor}
</style>