<script setup lang="ts">
import {computed,ref,watch} from 'vue'
import type {EventRow} from '../services/store'
import {
  accepting, campusInput, campusSeconds, defaultWindow, roundRange, roundRequestId, roundTime,
  type RoundDraft, type RoundStatus
} from '../services/rounds'

const props=defineProps<{
  event:EventRow
  preview:Pick<RoundDraft,'eventId'|'revision'|'snapshot'|'desks'|'extra'> & {movedPeople:number; movedGroups:number}
  status?:RoundStatus
  now:number
  saving:boolean
  problem:string
}>()
const emit=defineEmits<{reload:[]; invite:[request:RoundDraft & {action:'invite';requestId:string}]}>()
const opened=ref(false), checking=ref(false), picked=ref<string[]>([])
const splitText=ref(''), untilText=ref('')
const need=computed(()=>Math.max(props.preview.desks,props.preview.extra))
const devices=computed(()=>[...new Set(props.status?.devices||[])].sort())
const split=computed(()=>campusSeconds(splitText.value))
const replyUntil=computed(()=>campusSeconds(untilText.value))
const block=computed(()=>{
  const {event,preview,status,now}=props
  if(!status)return '正在核对本场工位…'
  if(accepting(status.stage))return '本场已有征询，请回到活动详情查看进度。'
  if(status.stage==='confirmed')return '本场已确认分轮安排，请回到活动详情查看。'
  if(status.revision!==preview.revision||event.id!==preview.eventId)return '活动已变化，请重新打开详情核对。'
  if(now>=event.starts)return '活动已经开始，不能再发起征询。'
  if(event.ends-event.starts<600)return '两轮各需至少 5 分钟，本场时长不足。'
  if(preview.desks<1||preview.extra<1||need.value>48)return '发起征询时，两轮各需安排 1 到 48 个工位，数量以本场已预订的设备为准。'
  if(devices.value.length<need.value){
    return '还缺 '+(need.value-devices.value.length)+' 个工位。请联系校方在「现场互动与组队」→「联合排期」的设备编号中登记 PC- 开头的工位，例如 PC-01。多个编号用逗号分隔。'
  }
  return ''
})
const invalid=computed(()=>{
  if(!Number.isInteger(split.value)||split.value<props.event.starts+300||split.value>props.event.ends-300)
    return '分轮时间需在活动内，两轮各留至少 5 分钟。'
  if(!Number.isInteger(replyUntil.value)||replyUntil.value<=props.now||replyUntil.value>props.event.starts)
    return '答复截止须晚于现在，且不晚于活动开始时间。'
  if(picked.value.some(key=>!devices.value.includes(key)))return '已选工位有变化，请点「选齐工位」重新选择。'
  if(picked.value.length!==need.value)return '还需选择 '+(need.value-picked.value.length)+' 个工位。'
  return ''
})
const ready=computed(()=>!block.value&&!props.problem&&!invalid.value&&!props.saving)
function prepare(){
  const times=defaultWindow(props.event.starts,props.event.ends,props.now)
  splitText.value=campusInput(times.split)
  untilText.value=campusInput(times.replyUntil)
  opened.value=true
}
watch(ready,ok=>{if(!ok)checking.value=false})
// A transport retry for the same draft must identify the original request.
let previous='', requestId=''
function confirm(){
  if(!checking.value||!ready.value)return
  checking.value=false
  const {eventId,revision,snapshot,desks,extra}=props.preview
  const draft={eventId,revision,snapshot,desks,extra,devices:[...picked.value].sort(),split:split.value,replyUntil:replyUntil.value}
  const signature=JSON.stringify(draft)
  if(signature!==previous){
    requestId=roundRequestId()
    previous=signature
  }
  emit('invite',{...draft,action:'invite',requestId})
}
</script>

<template>
  <section class="round-prepare" aria-label="征询分轮意愿">
    <div v-if="problem" role="alert">{{problem}} <el-button @click="emit('reload')" :disabled="saving">重新核对</el-button></div>
    <div v-else-if="block" role="status">{{block}}</div>
    <el-button v-else-if="!opened" type="primary" plain @click="prepare">准备征询</el-button>
    <form v-if="opened&&!block" class="round-form" @submit.prevent="ready&&(checking=true)" novalidate>
      <div class="selection">
        <b>本场工位 · 已选 {{picked.length}} / {{need}}</b>
        <el-button size="small" :disabled="saving" @click="picked=devices.slice(0,need)">选齐工位</el-button>
      </div>
      <small>两轮共用，按编号顺序分别取前 {{preview.desks}} 个和前 {{preview.extra}} 个。</small>
      <div class="stations" role="group" aria-label="已登记工位">
        <label v-for="key in devices" :key="key" :class="{chosen:picked.includes(key)}">
          <input type="checkbox" v-model="picked" :value="key" :disabled="saving||(!picked.includes(key)&&picked.length>=need)"/><span>{{key}}</span>
        </label>
      </div>
      <div class="moments">
        <label>分轮时间<input aria-label="分轮时间" v-model="splitText" type="datetime-local" step="1"
          :min="campusInput(event.starts+300)" :max="campusInput(event.ends-300)" :disabled="saving"/></label>
        <label>答复截止<input aria-label="答复截止" v-model="untilText" type="datetime-local" step="1"
          :max="campusInput(event.starts)" :disabled="saving"/></label>
      </div>
      <small>北京时间 · 活动 {{roundRange(event.starts,event.ends)}}，每轮至少 5 分钟。请在答复截止前收齐意愿并完成确认。</small>
      <div v-if="invalid" role="status" class="hint">{{invalid}}</div>
      <div v-else>将向 {{preview.movedGroups}} 组的 {{preview.movedPeople}} 人逐人征询，任一人拒绝即终止本次调整。</div>
      <el-button type="primary" native-type="submit" :loading="saving" :disabled="!ready">发起征询</el-button>
    </form>
    <el-dialog v-if="checking && ready" v-model="checking" title="确认发起分轮征询？"
      width="min(440px,94vw)" append-to-body :close-on-click-modal="false">
      <div class="round-check">
        <b>{{event.title}}</b>
        <span>首轮 · {{roundRange(event.starts,split)}}</span>
        <span>第二轮 · {{roundRange(split,event.ends)}}</span>
        <span>工位 · {{[...picked].sort().join('、')}}</span>
        <span v-if="event.gate_start&&event.gate_stop">原签到时段 · {{roundRange(event.gate_start,event.gate_stop)}}</span>
        <b v-if="event.gate_stop&&event.gate_stop<=split">第二轮开始时签到已截止，请提醒参加第二轮的同学提前签到。</b>
        <span>答复截止 · {{roundTime(replyUntil)}}（北京时间）</span>
        <span>将向 {{preview.movedPeople}} 人发送站内通知，请他们在活动详情中分别答复。所有人同意后，仍需你在截止前确认。原票和签到时间不变。</span>
      </div>
      <template #footer>
        <el-button @click="checking=false">返回修改</el-button>
        <el-button type="primary" @click="confirm">确认发起</el-button>
      </template>
    </el-dialog>
  </section>
</template>

<style scoped>
.round-prepare{border-top:1px solid var(--el-border-color-lighter);padding-top:14px;overflow-wrap:anywhere}
.round-form,.round-check{display:grid;grid-template-columns:minmax(0,1fr);gap:10px;line-height:1.65;overflow-wrap:anywhere}
.round-form small,.hint{font-size:13px;color:var(--el-text-color-regular)}
.selection,.stations{display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:8px}
.stations{justify-content:start;max-height:148px;overflow:auto;padding:2px}
.stations label{display:flex;align-items:center;gap:6px;margin:0;padding:8px 11px;cursor:pointer;border:1px solid var(--el-border-color);border-radius:9px;max-width:100%}
.stations label span{min-width:0;overflow-wrap:anywhere}.stations input{width:16px;height:16px;flex:0 0 16px;padding:0;margin:0;accent-color:var(--el-color-primary)}
.stations .chosen{background:var(--el-color-primary-light-9);border-color:var(--el-color-primary-light-5)}
.moments{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,245px),1fr));gap:10px}
.moments label{margin:0;font-weight:550;min-width:0}
.moments input{display:block;margin-top:4px;width:100%;min-width:0;box-sizing:border-box;min-height:42px;padding:6px 8px;font:inherit;font-weight:400;color:inherit;background:var(--el-bg-color);border:1px solid var(--el-border-color);border-radius:8px}
.round-form>.el-button{min-height:42px}
</style>
