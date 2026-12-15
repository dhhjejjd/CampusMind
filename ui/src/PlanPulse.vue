<script setup lang="ts">
import {computed,ref,shallowRef,onActivated,onDeactivated,onMounted,onBeforeUnmount,watch} from 'vue'
import {CalendarClock,RefreshCw,ChevronRight} from 'lucide-vue-next'
import {useCampus} from './store'
import {http} from './http'
import {assess,type PlanSnapshot,type Duty} from './planReview'
import {shanghai} from './places'
import {useRoute} from 'vue-router'
const s=useCampus(),route=useRoute()
const props=defineProps<{now:number}>()
const emit=defineEmits<{review:[]}>()
const plan=shallowRef<PlanSnapshot>(),shifts=shallowRef<Duty[]>([])
const busy=ref(false),error=ref(false),expanded=ref(false)
const rows=computed(()=>{
 const snapshot=plan.value
 if(!snapshot||!s.synced)return []
 const now=Math.max(props.now,(s.synced+performance.now())/1000)
 return assess(snapshot,s.events,s.tickets,shifts.value,now,snapshot.gap??15).map(row=>{
  const server=snapshot.risks?.[row.old.id]
  const stale=snapshot.liveVersions?.[row.old.id] !== (row.live?.phase==='live'?row.live.revision:0)
  const reasons=stale||!server?['场次状态待重新同步']:server
  if(row.live&&row.live.ends<=now)return {...row,reasons:['已结束']}
  return {...row,reasons}
 })
})
const flagged=computed(()=>rows.value.filter(x=>x.reasons.length))
const first=computed(()=>flagged.value[0]??rows.value[0])
let serial=0,timer=0,active=false
let abort:AbortController|undefined
async function refresh(){
 if(!active||route.path!=='/home'||document.hidden||s.role!=='student'||!s.user||sessionStorage.getItem('zx-grant'))return
 const id=++serial,user=s.user
 abort?.abort()
 const task=abort=new AbortController()
 busy.value=true
 try{
  const {data}=await http.get<PlanSnapshot>('/compat/personal-plan?review=1',{signal:task.signal})
  if(id!==serial||s.user!==user)return
  if(data.saved.length){
   const [r]=await Promise.all([http.get<Duty[]>('/compat/shifts',{signal:task.signal}),
    s.load(true)])
   if(id!==serial||s.user!==user)return
   shifts.value=r.data
  }
  if(plan.value?.revision!==data.revision)expanded.value=false
  plan.value=data
  error.value=false
 }catch{if(id===serial)error.value=true}
 finally{if(id===serial)busy.value=false}
}
function start(){
 if(active)return
 active=true
 window.addEventListener('focus',refresh)
 window.addEventListener('zx-plan-changed',refresh)
 document.addEventListener('visibilitychange',refresh)
 timer=window.setInterval(refresh,60000)
 void refresh()
}
function stop(){
 active=false
 serial++
 abort?.abort()
 window.clearInterval(timer)
 window.removeEventListener('focus',refresh)
 window.removeEventListener('zx-plan-changed',refresh)
 document.removeEventListener('visibilitychange',refresh)
}
watch(()=>s.user,()=>{plan.value=undefined;shifts.value=[];expanded.value=false;void refresh()})
onMounted(start)
onActivated(start)
onDeactivated(stop)
onBeforeUnmount(stop)
</script>
<template>
 <section v-if="error||first" class="plan-pulse" aria-label="个人计划动态">
  <div class="pulse-summary">
   <CalendarClock :size="22" aria-hidden="true"/>
   <div class="brief" aria-live="polite">
    <strong v-if="error">个人计划暂未同步</strong>
    <template v-else-if="first">
     <strong>{{flagged.length?flagged.length+' 场需要核对':'已保存 '+rows.length+' 场'}} · {{first.old.title}}</strong>
     <span>{{first.reasons[0]||first.note}} · {{shanghai(first.old.starts)}} · {{first.old.place}}{{first.reasons.length?'（保存时）':''}}</span>
    </template>
   </div>
   <button class="sync" :disabled="busy" aria-label="同步个人计划" @click="refresh"><RefreshCw :size="16" />同步</button>
   <template v-if="!error">
    <button :aria-expanded="expanded" @click="expanded=!expanded">{{expanded?'收起':'看计划'}}</button>
    <button class="review" :disabled="busy" @click="emit('review')">小知帮我重排<ChevronRight :size="15"/></button>
   </template>
  </div>
  <div v-if="expanded&&!error" class="details">
   <div v-for="row in rows" :key="row.old.id">
    <b>{{row.old.title}}{{plan?.lockedIds?.includes(row.old.id)?' · 已锁定':''}}</b>
    <span>{{shanghai(row.old.starts)}} · {{row.old.place}} · {{row.reasons.join('，')||row.note}}</span>
    <router-link v-if="row.live?.phase==='live'" :to="'/events?id='+row.old.id">核对详情</router-link>
   </div>
   <small>转场缓冲 {{plan?.gap}} 分钟{{plan?.avoidSteps?' · 避开台阶':''}} · 第 {{plan?.revision}} 版 · {{rows.length}} 场。保存不会占座，报名情况以票夹为准。</small>
  </div>
 </section>
</template>
<style scoped>
.plan-pulse{background:var(--surface);border:1px solid var(--line);border-radius:16px;padding:14px 18px;margin:0 0 18px}
.pulse-summary,.details div,button{display:flex;align-items:center;gap:12px;flex-wrap:wrap}
.pulse-summary>svg,.details a{color:var(--el-color-primary)}
.brief{display:grid;gap:4px;flex:1 1 240px;overflow-wrap:anywhere}
.brief span,.details span,small{font-size:13px;color:var(--muted);line-height:1.55}
button{font:inherit;font-size:14px;padding:7px 10px;cursor:pointer;gap:5px;border:none;border-radius:9px;color:inherit;background:var(--el-fill-color-light)}
button.review{color:var(--el-color-primary);background:var(--el-color-primary-light-9);font-weight:600}
button:disabled{cursor:wait;opacity:.65}
button:hover{box-shadow:inset 0 0 0 1px var(--el-color-primary)}
.details{margin-top:16px;font-size:14px;overflow-wrap:anywhere}
.details div{border-top:1px solid var(--line);padding:10px 0}
.details span{flex:auto}
@media(max-width:600px){.plan-pulse{padding:12px}.brief{flex-basis:100%}.pulse-summary>svg{display:none}.pulse-summary{gap:6px}button{font-size:13px;padding:7px}}
</style>
