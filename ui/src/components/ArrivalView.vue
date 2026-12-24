<script setup lang="ts">
import {computed,ref,shallowRef,watch,onActivated,onDeactivated,onMounted,onBeforeUnmount} from 'vue'
import {restoreCalendar} from '../services/calendarMemory'
import {arrival} from '../services/arrival'
import {dueAt} from '../services/today'
import type {Distance} from '../services/journey'
import {preferences} from '../services/preferences'
import {useCampus as campus} from '../services/store'
import {sessionHeaders} from '../services/http'
import {mandatory,sameStop,type SavedStop} from '../services/planReview'
import {meterLookup} from '../services/agentJourney'
import {decide,peerTopic,readFacts,stamp,versionOf,type Snapshot,type Source,type BusySlot} from '../services/decision'
import ImageReader from './ImageReader.vue'
import Dictation from './Dictation.vue'

const s=campus()
const props=defineProps<{event:SavedStop;now:number;meters?:Distance;gap:number}>()
const active=ref(false), opened=ref(false), speed=ref(1.2), slots=shallowRef<ReturnType<typeof restoreCalendar>>(null)
const official=computed(()=>s.events.find(e=>e.id===props.event.id))
const personal=()=>s.role==='student'&&!!s.user&&!sessionStorage.getItem('zx-grant')
const eligible=computed(()=>active.value&&personal()&&official.value?.phase==='live'&&
  sameStop(props.event,official.value)&&official.value.starts>props.now)
const stale=computed(()=>!s.updated||!s.synced||!Number.isFinite(props.now)||props.now-s.updated/1000>90||props.now-s.updated/1000< -5)
const reserved=computed(()=>s.tickets.some(t=>{
 const e=s.events.find(row=>row.id===t.event_id)
 return mandatory(t,props.now)&&e?.phase==='live'&&e.starts<props.event.starts+900&&props.event.starts<e.ends
}))
// Keep existing tickets distinct from imported busy periods. Never count the target itself twice.
const schedule=computed<BusySlot[]>(()=>{
 const busy:BusySlot[]=[...(slots.value??[])]
 for(const ticket of s.tickets){
  if(!mandatory(ticket,props.now)||ticket.event_id===props.event.id)continue
  const row=s.events.find(e=>e.id===ticket.event_id&&e.phase==='live')
  if(row)busy.push({source:'manual',starts:row.starts,ends:row.ends,place:row.place,
    activity:{id:row.id,revision:row.revision}})
 }
 return busy
})
const path=shallowRef<Distance>()
const route=computed(()=>arrival(props.event,schedule.value,props.meters??path.value,speed.value,props.gap,props.now))
const input=ref(''), poster=ref(''), source=ref<Source>('text')
const heard=ref(0), scanned=ref(0), syncedAt=ref(0), editor=ref(0)
const dateOK=ref(false), skipped=ref(false), meaning=ref<'away'|'busy'>(), online=ref<'yes'|'no'>()
const busy=ref(false), notice=ref(''), snapshot=shallowRef<Snapshot>()
let request:AbortController|undefined, road:AbortController|undefined
function invalidate(){
 cancel()
 if(online.value==='yes')online.value=undefined
}
function offline(){
 invalidate()
 if(opened.value)notice.value='已离线，线上时段需联网后重新核对。'
}
function cancel(){
 request?.abort();request=undefined;busy.value=false;notice.value='';snapshot.value=undefined
}
function reset(){
 cancel();dateOK.value=skipped.value=false;meaning.value=online.value=undefined
}
function clear(){
 reset();editor.value++;poster.value=input.value='';scanned.value=heard.value=0;source.value='text'
}
function edit(value:string,from:Source){
 reset()
 if(from==='image'){poster.value=value;scanned.value=props.now}
 else{
  source.value=value&&input.value&&source.value!==from?'mixed':from
  input.value=value;heard.value=props.now
 }
}
function close(){
 opened.value=false;clear();road?.abort();road=undefined;path.value=undefined;speed.value=1.2
}
function sync(){
 close()
 slots.value=active.value&&personal()?restoreCalendar(s.user):null
 syncedAt.value=props.now
}
function hide(){
 if(document.hidden)invalidate()
 else if(!personal())sync()
}
function start(){
 active.value=true;sync()
 window.addEventListener('zx-calendar-update',sync)
 window.addEventListener('offline',offline)
 document.addEventListener('visibilitychange',hide)
}
function stop(){
 active.value=false;sync()
 window.removeEventListener('zx-calendar-update',sync)
 window.removeEventListener('offline',offline)
 document.removeEventListener('visibilitychange',hide)
}
onMounted(start);onActivated(start);onDeactivated(stop);onBeforeUnmount(stop)
watch(()=>[s.user,s.role,official.value&&versionOf(official.value),eligible.value].join('|'),sync,{flush:'sync'})
watch([stale,reserved,()=>JSON.stringify(schedule.value)],invalidate)
watch(()=>props.now,now=>{
 if(!personal()){close();return}
 if(snapshot.value&&(now-snapshot.value.now>=30||now-snapshot.value.now< -5)){
  invalidate();if(!skipped.value&&online.value!=='no'&&meaning.value!=='busy')notice.value='时段信息已过期，请重新核对。'
 }
})
async function toggle(){
 if(opened.value||!personal()){close();return}
 opened.value=true
 if(props.meters||route.value.type!=='unknown')return
 const task=road=new AbortController()
 try{
  const r=await fetch('/assets/campus-geo.json',{signal:task.signal})
  if(!r.ok)return
  const geo=await r.json()
  if(road===task&&Array.isArray(geo.pois)&&Array.isArray(geo.roads)&&geo.points)path.value=meterLookup(geo,true)
 }catch{ /* Unavailable route remains unknown. */ }
}
const facts=computed(()=>{
 const e=official.value!
 const local=readFacts(e,input.value,source.value,heard.value||s.updated/1000)
 for(const fact of local.evidence)if(fact.source==='published')fact.at=s.updated/1000
 if(poster.value){
  const image=readFacts(e,poster.value,'image',scanned.value)
  local.evidence.push(...image.evidence.filter(x=>x.source==='image'))
  local.uncertainDate ||= image.uncertainDate
  local.differentPlace ||= image.differentPlace
 }
 return local
})
const choice=computed(()=>decide({
 event:official.value!,now:props.now,calendar:schedule.value,calendarAt:syncedAt.value,route:facts.value.needsAccess?{type:'unknown'}:route.value,
 facts:facts.value,confirmedDate:dateOK.value,meaning:meaning.value,online:online.value,skipped:skipped.value,
 reserved:reserved.value,snapshot:snapshot.value
}))
const canLook=computed(()=>!stale.value&&!reserved.value&&peerTopic(official.value!)&&
 !facts.value.differentPlace&&!facts.value.readings.includes('decline')&&online.value!=='no'&&
 choice.value.choice==='check'&&!schedule.value.some(x=>x.starts<props.event.starts+900&&props.event.starts<x.ends))
const labels:Record<string,string>={published:'活动详情',calendar:'个人日历',ticket:'已有活动',peer:'线上互助',text:'本人填写',image:'图片草稿',voice:'口述核对',mixed:'文字与口述'}
const names:Record<string,string>={access:'无障碍通行',place:'地点',available:'剩余名额',starts:'开始',ends:'结束',date:'日期',start:'开始',end:'结束',dateCheck:'待确认',intent:'个人说明'}
async function check(){
 cancel()
 if(!canLook.value||!personal()||!opened.value)return
 const task=request=new AbortController()
 const timer=window.setTimeout(()=>task.abort(),8000)
 busy.value=true
 try{
  const headers=await sessionHeaders()
  if(task.signal.aborted||headers['X-Campus-Grant']||!personal())throw Error()
  const response=await fetch('/peer-study.jsp',{headers,cache:'no-store',signal:task.signal})
  if(!response.ok)throw Error()
  const result:Snapshot=await response.json()
  if(request!==task||!personal()||!canLook.value)return
  if(task.signal.aborted)throw Error()
  if(!Number.isSafeInteger(result.now)||props.now-result.now>=30||result.now-props.now>5||!Array.isArray(result.slots)||!Array.isArray(result.bookings))throw Error()
  snapshot.value=result
  if(choice.value.choice==='check'&&!choice.value.evidence.some(f=>f.source==='peer'))notice.value='暂未找到你可约的同主题时段。'
 }catch{
  if(request===task)notice.value='未能核对线上时段，可稍后重试。'
 }finally{
  clearTimeout(timer)
  if(request===task){request=undefined;busy.value=false}
 }
}
</script>
<template>
 <aside v-if="eligible" class="check230">
  <button class="toggle" type="button" :aria-expanded="opened" @click="toggle">
   <b>{{!preferences(s.user).quiet&&route.type==='overlap'?'与已有安排冲突':'我能按时参加吗？'}}</b>
   <span>{{opened?'收起':'核对时间'}}</span>
  </button>
  <template v-if="opened">
   <p v-if="stale" role="status">活动信息需要更新。<button type="button" @click="s.load(true)">重新核对</button></p>
   <div v-else :key="editor">
    <strong>{{stamp(event.starts)}} 至 {{dueAt(event.ends).slice(0,-3)}} · {{event.place}}</strong>
    <p v-if="route.type==='overlap'">忙碌时段 {{dueAt(route.slot.starts)}} 至 {{dueAt(route.slot.ends)}} 与本场重叠。请核对已有安排。</p>
    <p v-else-if="facts.needsAccess">需要先核实无障碍路线和入口，暂不按普通步行速度估算。</p>
    <p v-else-if="route.type==='unknown'">起点或路线不明确，暂时无法估算。</p>
    <template v-else-if="route.type==='route'">
     <p>从{{route.from}}去{{event.place}}，步行约 {{route.walk}} 分钟，另留 {{gap}} 分钟。建议 {{dueAt(route.leave)}} 前出发。</p>
     <p><strong>{{route.margin<0?'时间不足，至少差 '+(-route.margin)+' 分钟':route.margin===0?'刚好赶上，没有额外余量':'还有 '+route.margin+' 分钟余量'}}</strong></p>
     <label>步行速度 <select v-model.number="speed" @change="reset"><option :value="0.8">慢行 · 0.8 米/秒</option><option :value="1.2">平常 · 1.2 米/秒</option><option :value="1.4">快步 · 1.4 米/秒</option></select></label>
     <router-link :to="{path:'/map',query:{venue:event.place}}">查看目的地</router-link>
    </template>
    <p v-else>没有可用的上一段日程。你可以直接说明情况。</p>
    <label>你的情况（选填）
     <textarea rows="2" maxlength="400" placeholder="例如，没法到场，或整段时间完全没空" :value="input" @input="edit(($event.target as HTMLTextAreaElement).value,'text')"/>
    </label>
    <Dictation :model-value="input" :limit="400" :disabled="false" @update:model-value="edit($event,'voice')"/>
    <ImageReader v-if="!poster" model-value="" :limit="800" @update:model-value="edit($event,'image')"/>
    <details v-else open><summary>图片草稿 · 仅核对时间和地点</summary><p>{{poster}}</p><button @click="edit('','image')">移除图片文字</button></details>
    <div aria-live="polite" :data-choice="choice.choice">
     <p><strong>{{choice.reason}}</strong></p>
     <template v-if="choice.choice==='askDate'">
      <button @click="dateOK=true">是，按活动时间</button>
      <button @click="skipped=true">不是这个时段</button>
     </template>
     <template v-if="choice.choice==='askMeaning'">
      <button @click="meaning='away'">无法到场</button>
      <button @click="meaning='busy'">整段没空</button>
     </template>
     <template v-if="choice.choice==='askOnline'">
      <button @click="online='yes'">有空，愿意了解</button>
      <button @click="online='no'">不考虑线上</button>
     </template>
     <button v-if="choice.choice.startsWith('ask')" @click="skipped=true">跳过</button>
     <router-link v-if="choice.choice==='offer'" to="/buddies">前往校园搭子，选择「15 分钟互助」</router-link>
    </div>
    <button v-if="canLook" :disabled="busy" @click="check">{{busy?'正在核对…':snapshot?'再查一次':'查同主题线上互助'}}</button>
    <p v-if="notice" role="status">{{notice}}</p>
    <button v-if="skipped||online||meaning||dateOK" @click="reset">重新判断</button>
    <details>
     <summary>查看判断依据</summary>
     <p>活动第 {{event.revision}} 版 · 时间按北京时间显示</p>
     <p v-for="(f,i) in choice.evidence" :key="i">
      {{labels[f.source]}}<template v-if="f.source==='ticket'"> #{{f.eventId}} 第 {{f.revision}} 版</template> · {{names[f.field]}} · {{f.field==='available'?f.value:typeof f.value==='number'?stamp(f.value):f.field==='intent'?(f.value?'本人说明':'未确认'):f.value??'未知'}}
      <q v-if="f.span">{{(f.source==='image'?poster:input).slice(...f.span)}}</q>
      <small>{{stamp(f.at)}} 核对</small>
     </p>
    </details>
    <small>核对已订活动和本标签页保留的日历。路线为估算，未使用定位。核对不会报名、退票或替你约人。</small>
   </div>
  </template>
 </aside>
</template>
<style scoped>
.check230{background:var(--soft);padding:0 14px;margin:4px 0 12px;border-radius:12px;color:var(--ink);min-width:0;overflow-wrap:anywhere}
.toggle{display:flex;justify-content:space-between;gap:10px;align-items:center;width:100%;background:none;border:0;text-align:left;padding:8px 0;font:inherit;min-height:46px}
a,span{color:var(--el-color-primary)}
a,button,select,summary{display:inline-flex;align-items:center;min-height:44px;margin:2px 8px 2px 0;cursor:pointer;max-width:100%}
button,select,textarea{font:inherit;background:var(--surface);color:var(--ink);border:1px solid var(--line);border-radius:8px;padding:6px 10px}
summary{display:list-item;line-height:44px}
textarea{display:block;width:100%;box-sizing:border-box;resize:vertical}
small{display:block;padding:6px 0 10px;color:var(--muted)}
.check230 :deep(.dictation button),.check230 :deep(.dictation select){min-height:44px;max-width:100%}
</style>
