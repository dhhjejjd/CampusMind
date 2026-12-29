<script setup lang="ts">
import {computed, onDeactivated, onUnmounted, ref, watch} from 'vue'
import {ArrowRight, RefreshCw, Rows3, LockKeyhole, AlertCircle} from 'lucide-vue-next'
import {http} from './http'
import {type EventRow,useCampus} from './store'

type Preview = {
  eventId:number; revision:number; now:number; validUntil:number; snapshot:string
  booked:number; arrived:number; offered:number; waiting:number; groups:number; fixed:number; teams:number
  desks:number; extra:number; feasible:boolean; shortage:number; fixedShortage:number; extraShortage:number
  movedPeople:number; movedGroups:number; proposals:{index:number; size:number}[]
}
const props=defineProps<{event:EventRow}>(), s=useCampus()
const opened=ref(false), result=ref<Preview>(), busy=ref(false), error=ref('')
const desks=ref<number>(), extra=ref<number>(0), page=ref(1)
const personal=()=>s.role==='club' && props.event.owner===s.user && !sessionStorage.getItem('zx-grant')
const valid=(n?:number)=>n!==undefined&&Number.isInteger(n)&&n>=0&&n<=10000
const complete=computed(()=>valid(desks.value)&&valid(extra.value))
const checked=computed(()=>result.value?new Date(result.value.now*1000).toLocaleTimeString('zh-CN',{timeZone:'Asia/Shanghai',hour12:false}):'')
const rows=computed(()=>result.value?.proposals.slice((page.value-1)*8,page.value*8)??[])
let task=0,expiry=0,seq=0,request:AbortController|undefined,lastSnapshot=''
let deadAt=0,wallDeadline=0
function stop(){
  seq++
  clearTimeout(task)
  request?.abort()
  request=undefined
  busy.value=false
}
function clear(){
  stop()
  clearTimeout(expiry)
  lastSnapshot=''
  result.value=undefined
}
function close(){
  opened.value=false
  clear()
  document.removeEventListener('visibilitychange',visibility)
  window.removeEventListener('pageshow',visibility)
  window.removeEventListener('offline',offline)
  window.removeEventListener('online',visibility)
}
function open(){
  if(!personal()||opened.value)return
  clear()
  desks.value=undefined
  extra.value=0
  error.value=''
  opened.value=true
  document.addEventListener('visibilitychange',visibility)
  window.addEventListener('pageshow',visibility)
  window.addEventListener('offline',offline)
  window.addEventListener('online',visibility)
  void fetchPlan(true)
}
function outdated(reason:string){
  clear()
  error.value=reason
}
function offline(){outdated('网络已断开。恢复连接后再核对名单。')}
function visibility(){
  if(document.hidden){outdated('返回时将重新读取报名情况。');return}
  if(!complete.value&&desks.value!==undefined){error.value='请补齐两轮工位数。';return}
  if(opened.value&&complete.value)void fetchPlan()
  else if(opened.value&&desks.value===undefined)void fetchPlan(true)
}
function isExpired(){return performance.now()>=deadAt || Date.now()>=wallDeadline}
async function fetchPlan(initial=false){
  stop()
  if(!opened.value||!personal()||document.hidden||(!initial&&!complete.value))return
  const id=props.event.id, revision=props.event.revision, round=seq
  const started=performance.now(), wall=Date.now()
  request=new AbortController()
  busy.value=true
  error.value=''
  try{
    const {data}=await http.get<Preview>('/api/rehearsal',{
      params:{id,revision,desks:initial?0:desks.value,extra:extra.value,snapshot:lastSnapshot||undefined},
      signal:request.signal,timeout:10000
    })
    if(round!==seq||!personal()||!opened.value||props.event.id!==id)return
    if(data.eventId!==id||data.revision!==props.event.revision) return outdated('活动已经变化，请重新核对。')
    // API timestamps are whole seconds. Subtract the possible rounding error.
    const ttl=(data.validUntil-data.now)*1000-999
    deadAt=started+ttl
    wallDeadline=wall+ttl
    if(ttl<=0||isExpired())return outdated('这份报名情况已过期，请重新读取。')
    lastSnapshot=data.snapshot
    if(initial){
      desks.value=data.groups
      if(data.groups>0)return void fetchPlan()
    }
    if(data.desks!==desks.value||data.extra!==extra.value)return
    result.value=data
    clearTimeout(expiry)
    expiry=window.setTimeout(()=>outdated('这份报名情况已过期，请重新读取。'),Math.max(0,deadAt-performance.now()))
    const wait=Math.min(20000,deadAt-performance.now()-1500)
    if(wait>500)task=window.setTimeout(()=>void fetchPlan(),wait)
  }catch(err){
    if(round!==seq)return
    const code=(err as {response?:{status:number}}).response?.status
    if(code===403){close();return}
    outdated(code===409?'活动或报名已变化，原建议已收起。请重新核对。':'暂时无法读取名单。原有安排未改变。')
  }finally{if(round===seq)busy.value=false}
}
function edit(){
  stop()
  page.value=1
  error.value=''
  result.value=undefined
  task=window.setTimeout(()=>void fetchPlan(),240)
}
function retry(){
  clear()
  page.value=1
  void fetchPlan(desks.value===undefined)
}
watch(()=>[s.user,s.role,props.event.id,props.event.revision,props.event.phase].join('/'),close)
watch(()=>[props.event.booked,props.event.arrived,props.event.offered,props.event.waiting].join('/'),()=>{
  if(opened.value&&lastSnapshot)outdated('报名或签到已变化，请重新读取。')
})
onDeactivated(close);onUnmounted(close)
</script>

<template>
 <button v-if="personal()" class="rehearsal-entry" type="button" @click="open">
  <Rows3 :size="20"/><span><b>预演工位变动</b><small>按实际报名估算怎样安排两轮</small></span><ArrowRight :size="18"/>
 </button>
 <el-dialog :model-value="opened" @update:model-value="close" title="预演工位变动" append-to-body destroy-on-close
   width="min(650px,96vw)" top="4vh" class="rehearse-dialog" :close-on-click-modal="false">
  <article class="rehearse">
   <div class="headline"><b>{{event.title}}</b><span>仅预演</span></div>
   <p>一组共用一个工位，单人单独占用。先按当前组数试算，实际工位请手动填写。</p>
   <div class="controls">
    <label>首轮工位<el-input-number aria-label="首轮工位" v-model="desks" :min="0" :max="10000" :precision="0" @input="edit" @change="edit"/></label>
    <label>加开工位<el-input-number aria-label="加开工位" v-model="extra" :min="0" :max="10000" :precision="0" @input="edit" @change="edit"/></label>
   </div>
   <section v-if="error" class="recheck" role="alert"><AlertCircle :size="17"/>{{error}}<el-button @click="retry" plain>重新读取</el-button></section>
   <p v-else-if="!complete&&!busy" role="status">请补齐两轮工位数，没有加开时填 0。</p>
   <el-skeleton v-else-if="!result" :rows="4" animated/>
   <template v-else>
    <div class="headcount"><strong>{{result.booked}} 人已确认</strong><span>含 {{result.arrived}} 人签到</span><span>{{result.offered}} 人预留</span><span>{{result.waiting}} 人候补</span></div>
    <section v-if="!result.groups" class="empty">目前没有需要安排的报名或有效预留。有人报名后再来预演。</section>
    <template v-else>
     <section class="outcome" :class="{blocked:!result.feasible}" role="status">
      <h3 v-if="!result.shortage">首轮可以安排全部 {{result.groups}} 组</h3>
      <h3 v-else-if="!result.feasible">首轮还差 {{result.shortage}} 个工位</h3>
      <h3 v-else>建议 {{result.movedGroups}} 组后移，涉及 {{result.movedPeople}} 人</h3>
      <p>共 {{result.groups}} 组，含 {{result.teams}} 支队伍与 {{result.groups-result.teams}} 个单人名额。{{result.fixed}} 组须留在首轮。</p>
      <div class="meter" aria-hidden="true"><i :style="{width:Math.min(100,100*result.desks/result.groups)+'%'}"></i></div>
      <div class="ends"><span>首轮可安排 {{Math.min(result.desks,result.groups)}} 组</span><span>加开可容纳 {{result.extra}} 组</span></div>
      <p v-if="result.fixedShortage">有不能后移的组，首轮至少要再增加 {{result.fixedShortage}} 个工位。</p>
      <p v-if="result.extraShortage">两轮合计仍差 {{result.extraShortage}} 个工位。</p>
      <div class="options" v-if="!result.feasible">
       <button @click="desks=result.groups;edit()">首轮补至 {{result.groups}} 个</button>
       <button v-if="!result.fixedShortage" @click="extra=result.shortage;edit()">试算加开 {{result.shortage}} 个</button>
      </div>
     </section>
     <section v-if="result.movedGroups" class="proposals">
      <h4>需要征求意愿的组</h4>
      <div class="chips"><span v-for="item in rows" :key="item.index">第 {{item.index}} 组 · {{item.size}} 人</span></div>
      <el-pagination small v-model:current-page="page" layout="prev,pager,next" :pager-count="5" :page-size="8" :total="result.movedGroups" hide-on-single-page/>
      <p>先尽量少动组，再尽量少影响人。人数相同时保留先报名的组。编号仅用于当前预演。</p>
     </section>
     <details><summary>哪些安排受到保护？</summary><p>整组不拆开。有成员签到的组、尚未成队的组和有效预留固定在首轮。候补不占工位。按各组最早的报名记录排号。时间、设备和成员意愿仍需另行确认。</p></details>
     <slot v-if="result.feasible && result.movedGroups>0" name="invite" :preview="result" :finish="close"/>
    </template>
    <div class="sync"><span>名单核对于 {{checked}}</span><button type="button" :disabled="busy" @click="retry"><RefreshCw :size="14"/>刷新名单</button></div>
   </template>
  </article>
  <template #footer><div class="rehearsal-guard"><LockKeyhole :size="15"/>预演不改原票，不自动征询<el-button @click="close">结束预演</el-button></div></template>
 </el-dialog>
</template>
<style scoped>
.rehearsal-entry,.rehearsal-guard,.sync,.sync button,.headline,.ends,.recheck{display:flex;align-items:center;gap:9px}
.rehearsal-entry{cursor:pointer;text-align:left;background:var(--el-color-primary-light-9);border:1px solid var(--el-color-primary-light-7);border-radius:12px;color:var(--el-color-primary);padding:12px 14px;margin:14px 0;width:100%;font:inherit}
.rehearsal-entry span{display:grid;gap:3px;flex:1}.rehearsal-entry small{font-size:13px;color:var(--muted)}
.rehearse{display:grid;gap:14px;grid-template-columns:minmax(0,1fr);color:var(--el-text-color-primary);font-size:14px;line-height:1.55;overflow-wrap:anywhere}
.rehearse p,.rehearse h3,.rehearse h4{margin:0}
.rehearse p,.rehearsal-guard,.sync,.ends{font-size:13px;color:var(--muted)}
.headline,.sync,.ends{justify-content:space-between}
.headline b{font-size:17px}.headline span,.chips span{flex:none;font-size:13px;padding:3px 9px;background:var(--el-fill-color-light);border-radius:7px}
.controls{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:14px}
.controls label{font-weight:550;min-width:0;margin:0}
.controls .el-input-number{display:flex;width:100%;margin-top:6px;max-width:none}
.controls :deep(.el-input__wrapper){min-height:38px}
.headcount{font-size:13px;display:flex;align-items:center;gap:5px 12px;flex-wrap:wrap}.headcount span{white-space:nowrap}.outcome,.empty,.recheck{padding:15px;border-radius:12px;background:var(--el-color-primary-light-9)}
.outcome{display:grid;gap:6px}.outcome h3{color:var(--el-color-primary);font-size:18px;line-height:1.5}
.blocked,.recheck{background:var(--el-color-warning-light-9)}.blocked h3{color:var(--el-text-color-primary)}
.meter{height:8px;margin:6px 0 0;overflow:hidden;background:var(--el-border-color);border-radius:8px}
.meter i{display:block;height:100%;background:var(--el-color-primary)}
.options,.chips{display:flex;flex-wrap:wrap;gap:8px;margin-top:6px}
.options button,.sync button{cursor:pointer;border:1px solid var(--line);border-radius:8px;color:var(--el-color-primary);background:var(--surface);padding:7px 10px;font:inherit}
.chips{margin:6px 0}.proposals{display:grid;gap:4px}
summary{cursor:pointer;color:var(--el-color-primary)}
.rehearsal-guard{border-top:1px solid var(--line);padding-top:12px;text-align:left}
.rehearsal-guard .el-button,.recheck .el-button{margin-left:auto}
.rehearsal-guard svg,.recheck svg{flex:none}
@media(max-width:480px){.controls{grid-template-columns:1fr;gap:8px}.rehearse{gap:10px}.rehearsal-guard{font-size:12px}.rehearsal-guard .el-button{padding:0 10px}.ends{flex-wrap:wrap}}
</style>
