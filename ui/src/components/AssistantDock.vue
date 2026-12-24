<script setup lang="ts">
import {computed,ref,watch,onMounted,onUnmounted,defineAsyncComponent,nextTick} from 'vue'
import {useRoute,useRouter} from 'vue-router'
import {useCampus} from '../services/store'
import {Maximize2,Minus,MessageCircle} from 'lucide-vue-next'
import {command as applicationCommand} from '../services/applications'
import TodoPanel from './TodoPanel.vue'
import {preferences,pull} from '../services/preferences'
const todo=ref<InstanceType<typeof TodoPanel>>()
const personal=!sessionStorage.getItem('zx-grant')
const Chat=defineAsyncComponent(()=>import('../views/Chat.vue'))
const r=useRoute(),router=useRouter(),s=useCampus()
function refreshSettings(){if(s.user)void pull(s.user)}
onMounted(()=>{refreshSettings();window.addEventListener('focus',refreshSettings);window.addEventListener('online',refreshSettings)})
onUnmounted(()=>{window.removeEventListener('focus',refreshSettings);window.removeEventListener('online',refreshSettings)})
const key='zx:dock:'+s.user+':'+s.role
const full=computed(()=>r.path==='/chat')
const open=ref(sessionStorage.getItem(key)==='1')
const loaded=ref(full.value||open.value)
const visible=computed(()=>open.value||full.value)
const hidden=ref(localStorage.getItem(key+':hide')==='1')
const panel=ref<HTMLElement>(),launcher=ref<HTMLButtonElement>()
const left=ref(localStorage.getItem(key+':side')==='left')
const top=ref(Number(localStorage.getItem(key+':y')||0))
function clamp(v:number){return Math.max(72,Math.min(innerHeight-152,v))}
const pocket=ref(innerWidth<840)
function resize(){pocket.value=innerWidth<840;if(top.value)top.value=clamp(top.value)}
let drag=false,x=0,y=0
function down(e:PointerEvent){
 if(pocket.value||e.button!==0)return
 drag=false;x=e.clientX;y=e.clientY
 launcher.value?.setPointerCapture(e.pointerId)
}
function move(e:PointerEvent){
 if(!launcher.value?.hasPointerCapture(e.pointerId))return
 if(Math.abs(e.clientX-x)+Math.abs(e.clientY-y)<8&&!drag)return
 drag=true;left.value=e.clientX<innerWidth/2;top.value=clamp(e.clientY-26)
}
function save(){
 if(!drag)return
 localStorage.setItem(key+':side',left.value?'left':'right')
 localStorage.setItem(key+':y',String(top.value))
}
function toggle(value:boolean){
 open.value=value
 sessionStorage.setItem(key,value?'1':'0')
 if(!value){
 window.dispatchEvent(new Event('zx-stop-mic'));window.dispatchEvent(new Event('zx-stop-audio'))
 nextTick(()=>launcher.value?.focus())
 }else nextTick(()=>panel.value?.focus())
}
function hot(e:KeyboardEvent){
 if(e.altKey&&e.code==='KeyK'&&!e.repeat&&!full.value){e.preventDefault();toggle(!open.value)}
 if(e.key==='Escape'&&open.value&&!full.value&&!document.querySelector('.el-overlay:not([style*="display: none"])'))toggle(false)
}
const agent=ref<any>()
const hour=ref(new Date().getHours())
let clock=0
onMounted(()=>{clock=window.setInterval(()=>hour.value=new Date().getHours(),60000)})
onUnmounted(()=>clearInterval(clock))
const quiet=computed(()=>preferences(s.user).quiet&&(hour.value>=22||hour.value<8))
const unread=computed(()=>s.notices.filter(n=>!Number(n.is_read)&&!/QA-[a-f0-9]{32}-|个人计划验证 ·/.test(n.body)).length)
function show(){toggle(true)}
const activeEvent=computed(()=>r.path==='/events'?s.catalog.find(e=>e.id===Number(r.query.id)&&e.phase==='live'):null)
async function launch(e:Event){
 const detail=(e as CustomEvent).detail
 const dest=s.role==='student'&&detail.text==='查看个人计划'?undefined:applicationCommand(s.role,detail.text)
 if(dest){detail.clear();toggle(false);router.push(dest);return}
 show()
 for(let i=0;i<80&&open.value&&!agent.value?.ready;i++)await new Promise(r=>setTimeout(r,50))
 if(open.value&&(todo.value?.command(detail.text)||(agent.value?.ready&&agent.value.fromHome(detail.text))))detail.clear()
 else detail.keep()
}
function prefs(){hidden.value=localStorage.getItem(key+':hide')==='1';if(hidden.value)toggle(false)}
watch(visible,v=>{if(v)loaded.value=true;else{window.dispatchEvent(new Event('zx-stop-mic'));window.dispatchEvent(new Event('zx-stop-audio'))}})
watch(()=>r.fullPath,()=>{if(full.value||innerWidth<780||r.query.id)toggle(false)})
onMounted(()=>{resize();window.addEventListener('resize',resize);window.addEventListener('keydown',hot);window.addEventListener('zx-home-send',launch);window.addEventListener('zx-open',show);window.addEventListener('zx-pref',prefs)})
onUnmounted(()=>{window.removeEventListener('resize',resize);window.removeEventListener('keydown',hot);window.removeEventListener('zx-home-send',launch);window.removeEventListener('zx-open',show);window.removeEventListener('zx-pref',prefs)})
</script>
<template>
<Teleport defer to="#pocket-assistant" :disabled="!pocket">
<button v-if="!visible&&!hidden&&!['/venues','/map'].includes(r.path)" ref="launcher" class="zx-float" :class="{left,'mobile-launch':!top&&['student','club','admin','gate'].includes(s.role)}" :style="top?{top:top+'px',bottom:'auto'}:{}" aria-label="打开小知助手" :title="pocket?'打开小知':'小知 · Alt + K，可拖动'" @pointerdown="down" @pointermove="move" @pointerup="save" @click="if(!drag||!$event.detail)show();drag=false">
 <i v-if="!quiet&&(unread||todo?.due.length)" class="zx-dot" aria-label="有未读通知"/><MessageCircle/><span class="campus-guide"></span>
</button>
</Teleport>
<div v-show="visible" ref="panel" tabindex="-1" :class="full?'zx-full':'zx-dock'" aria-label="小知助手">
 <header v-if="!full"><strong>小知</strong><small>{{r.meta.label}}</small>
 <button aria-label="展开为完整对话" @click="router.push('/chat')"><Maximize2 :size="17"/></button>
 <button aria-label="收起小知" @click="toggle(false)"><Minus :size="20"/></button></header>
 <button v-if="!full&&activeEvent&&s.role==='student'" class="focus-event" @click="router.push('/chat?event='+activeEvent.id)">询问当前场次 · {{activeEvent.title}}</button>
 <TodoPanel v-if="personal" ref="todo"/>
 <KeepAlive><Chat :todo="todo?.command" ref="agent" v-if="loaded"/></KeepAlive>
</div>
</template>
<style>
.zx-float,.zx-dock{position:fixed;right:22px;bottom:26px;z-index:1050;box-shadow:0 10px 35px #15336529;border:1px solid var(--line);background:var(--surface);color:var(--ink)}
.zx-float{touch-action:none;width:56px;height:56px;display:grid;place-items:center;border-radius:50%;cursor:grab;user-select:none;color:var(--el-color-primary)}
.zx-dot{position:absolute;top:0;right:0;border:2px solid white;width:12px;height:12px;background:#ee634b;border-radius:50%;z-index:1}@media(prefers-reduced-motion:no-preference){.zx-float .campus-guide{animation:zx-idle 5s ease-in-out infinite}@keyframes zx-idle{50%{transform:translateY(-3px)}}}
.zx-float.left{right:auto;left:16px}
.zx-float .campus-guide{position:absolute;width:60px;border-radius:50%;background-color:var(--surface);pointer-events:none}
.zx-dock{width:min(455px,94vw);max-height:calc(100dvh - 108px);border-radius:20px;overflow:auto;overscroll-behavior:contain;outline:none}
.zx-dock>header{display:flex;align-items:center;gap:10px;padding:8px 15px;border-bottom:1px solid var(--line);position:sticky;top:0;background:var(--surface);z-index:5}
.zx-dock>header small{margin-right:auto;color:var(--muted)}
.zx-dock>header button{border:none;background:transparent;color:inherit;cursor:pointer;width:38px;height:38px}
.zx-dock>.pagetitle{display:none}.zx-dock .panel{min-width:0}.zx-dock .el-button{white-space:normal;height:auto;min-height:33px}.zx-dock .composer .el-button{white-space:nowrap;flex:none;min-width:60px}.zx-dock .composer .el-textarea{min-width:0}.zx-dock .suggestions{flex-wrap:wrap}.zx-dock .conversation{overflow-wrap:anywhere}
.zx-dock>.panel{border:0;margin:0;padding:14px;box-shadow:none}
.zx-dock .conversation{min-height:120px;max-height:36dvh}
.zx-dock .filters{display:flex;flex-wrap:wrap;gap:6px}
.zx-dock .filters .segmented{max-width:100%;flex-wrap:wrap}
.zx-dock .filters .el-select{max-width:190px}
.zx-dock .greeting .campus-guide{width:66px}
.zx-dock .greeting h2{font-size:18px}
.focus-event{background:var(--surface);color:var(--el-color-primary);border:none;padding:10px 16px;cursor:pointer}.zx-full{outline:none}
@media(max-width:840px){.zx-float{right:12px;bottom:calc(84px + env(safe-area-inset-bottom))}.zx-dock{right:2vw;width:96vw;bottom:calc(78px + env(safe-area-inset-bottom));max-height:calc(100dvh - 98px)}}
</style>

<style scoped>
.zx-float.mobile-launch{width:48px;height:48px}
.zx-float.mobile-launch .campus-guide{width:48px;height:48px}
</style>
