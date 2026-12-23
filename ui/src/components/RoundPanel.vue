<script setup lang="ts">
import {computed, onActivated, onDeactivated, onMounted, onUnmounted, ref, watch} from 'vue'
import {ElMessage} from 'element-plus'
import {RefreshCw, UsersRound} from 'lucide-vue-next'
import Rehearsal from './Rehearsal.vue'
import RoundInvite from './RoundInvite.vue'
import {useCampus, type EventRow} from '../services/store'
import {http} from '../services/http'
import {accepting,countdown,roundRange,roundTime,type RoundRequest,type RoundStatus} from '../services/rounds'

const props=defineProps<{event:EventRow}>()
const s=useCampus(), user=s.user, role=s.role, id=props.event.id
const owner=role==='club'&&props.event.owner===user
const personal=()=>user===s.user&&role===s.role&&props.event.id===id&&!sessionStorage.getItem('zx-grant')&&
  (role==='student'||(owner&&props.event.owner===user))
const status=ref<RoundStatus>(), problem=ref(''), saving=ref(false), now=ref(0)
const plan=computed(()=>status.value?.stage==='none'?undefined:status.value)
const prompt=ref<'agree'|'decline'|'withdraw'|'confirm'>()
const open=computed(()=>!!plan.value&&accepting(plan.value.stage)&&now.value<plan.value.replyUntil&&!problem.value)
const passed=computed(()=>!!plan.value&&accepting(plan.value.stage)&&now.value>=plan.value.replyUntil)
const checkin=computed(()=>{
  const p=plan.value
  if(!p||!Number.isInteger(p.checkinStart)||!(p.checkinStop>p.checkinStart))return ''
  return roundRange(p.checkinStart,p.checkinStop)
})
const reminder=computed(()=>{
  const p=plan.value
  if(!p||!checkin.value)return ''
  if(now.value>=p.checkinStop)return '原签到已截止，分轮不会延长签到时间。'
  if(p.checkinStop<=p.split&&(owner||p.round===2))return '第二轮开始时签到已截止，需提前签到。'
  return ''
})
const impediment=computed(()=>{
  const p=plan.value
  if(!owner||p?.stage!=='ready')return ''
  if(p.confirmIssue)return p.confirmIssue
  if(now.value>=p.checkinStop)return '原签到已截止，不能再确认分轮。'
  if(!checkin.value||!p.deviceKeys?.length||!p.version||!p.invitedCount||p.agreeCount!==p.invitedCount)
    return '确认信息不完整，请刷新进度后再核对。'
  return ''
})
const canConfirm=computed(()=>owner&&open.value&&plan.value?.stage==='ready'&&!impediment.value)
const confirmUntil=computed(()=>plan.value?Math.min(plan.value.replyUntil,plan.value.checkinStop):0)
const receipt=computed(()=>{
  const p=plan.value
  if(owner||p?.stage!=='confirmed'||!p.round||!p.deviceKey||!p.receiptId||!p.confirmedAt)return
  return {
    key:p.deviceKey, id:p.receiptId, date:roundTime(p.confirmedAt),
    name:p.round===1?'首轮':'第二轮',
    time:p.round===1?roundRange(p.starts,p.split):roundRange(p.split,p.ends)
  }
})
const response=computed(()=>plan.value?.choice==='agree'?'撤回同意':'拒绝')
const label=computed(()=>prompt.value==='withdraw'?'撤回':prompt.value==='agree'?'同意':response.value)
const explanation=computed(()=>{
  if(passed.value)return '答复已截止，正在核对最终安排。'
  switch(plan.value?.stage){
    case 'pending': return owner?'等待每个人分别答复。':'请你本人答复，队友需各自确认。'
    case 'ready': return '全员已同意，等待负责人确认。截止前未确认则保留原安排。'
    case 'declined': return '已有成员拒绝，本次征询已终止。'
    case 'withdrawn': return '负责人已撤回本次征询。'
    case 'expired': return '答复已截止，本次调整未生效。'
    case 'stale': return '场次安排已变化，分轮方案已失效。请以原票和最新活动详情为准。'
    case 'confirmed': return '已确认分轮。'
    default: return ''
  }
})
let active=false, poll=0, ticker=0, before=0, wall=0, failures=0, task:AbortController|undefined
function cancel(){
  clearTimeout(poll)
  task?.abort()
  task=undefined
  saving.value=false
}
function suspend(){
  cancel()
  clearInterval(ticker)
  failures=0
  prompt.value=undefined
  status.value=undefined
  problem.value=''
}
function clock(){
  const state=status.value
  if(!state)return
  const last=now.value
  now.value=state.now+Math.floor(Math.max(performance.now()-before,Date.now()-wall)/1000)
  if(state.stage!=='none'&&accepting(state.stage)&&last<state.replyUntil&&now.value>=state.replyUntil&&!saving.value)void refresh()
}
function refresh(){if(!saving.value)return sync()}
async function sync(payload?:RoundRequest, finish?:()=>void){
  if(!active||!personal()||document.hidden||saving.value)return
  cancel()
  const controller=task=new AbortController()
  const signal=controller.signal, valid=()=>!signal.aborted&&active&&personal()&&task===controller
  saving.value=!!payload
  const started=performance.now(), wallStart=Date.now()
  try{
    const {data}=payload
      ?await http.post<RoundStatus>('/api/rounds',payload,{signal})
      :await http.get<RoundStatus>('/api/rounds',{params:{id},signal,timeout:10000})
    if(!valid())return
    if(data.eventId!==id||!Number.isFinite(data.now)||!data.stage)throw new Error('invalid round')
    before=started
    wall=wallStart
    failures=0
    status.value=data
    now.value=data.now+Math.floor((performance.now()-started)/1000)
    problem.value=''
    clearInterval(ticker)
    ticker=window.setInterval(clock,1000)
    poll=window.setTimeout(refresh,passed.value?1000:12000)
    if(payload){
      finish?.()
      if(payload.action==='confirm'){
        if(data.stage==='confirmed')ElMessage.success('已确认分轮，可在活动详情查看回执')
        else ElMessage.warning('场次安排已变化，请核对最新进度。')
      }else ElMessage.success(payload.action==='invite'?'已发起征询':payload.action==='withdraw'?'已撤回征询':'已记录你的答复')
    }
  }catch(e){
    if(!valid())return
    const response=(e as {response?:{status?:number;data?:{error?:string}}}).response
    if(response?.status===401||response?.status===403){suspend();return}
    problem.value=payload&&!response?'提交结果待核对，请刷新查看。':response?.data?.error||'暂时无法核对工位安排。'
    // After a lost response, read back the original plan. Never repeat a write automatically.
    poll=window.setTimeout(refresh,payload?1000:Math.min(60000,4000*2**Math.min(4,failures++)))
  }finally{
    if(valid())saving.value=false
  }
}
function confirm(){
  clock()
  const p=plan.value, action=prompt.value
  prompt.value=undefined
  if(!p||!action||!open.value||!p.planId||saving.value)return
  if(action==='withdraw'||action==='confirm'){
    if(owner&&p.version!==undefined&&(action==='withdraw'||canConfirm.value))
      void sync({eventId:id,action,planId:p.planId,version:p.version})
  }else if(role==='student'&&(p.choice==='pending'||(action==='decline'&&p.choice==='agree'))){
    void sync({eventId:id,action,planId:p.planId})
  }
}
// A dialog never follows a replacement proposal or an updated organiser version.
watch(()=>[plan.value?.planId,plan.value?.version,plan.value?.stage,plan.value?.choice,open.value,
  plan.value?.split,plan.value?.replyUntil,checkin.value,plan.value?.deviceKeys?.join(','),impediment.value].join('/'),
  ()=>{prompt.value=undefined})
function visibility(){
  if(!active)return
  if(document.hidden||!personal())suspend()
  else void refresh()
}
function start(){
  if(active||!personal())return
  active=true
  document.addEventListener('visibilitychange',visibility)
  window.addEventListener('online',visibility)
  window.addEventListener('pageshow',visibility)
  visibility()
}
function stop(){
  active=false
  suspend()
  document.removeEventListener('visibilitychange',visibility)
  window.removeEventListener('online',visibility)
  window.removeEventListener('pageshow',visibility)
}
onMounted(start);onActivated(start);onDeactivated(stop);onUnmounted(stop)
</script>

<template>
  <Rehearsal v-if="owner&&personal()" :event="event">
    <template #invite="{preview,finish}">
      <RoundInvite :key="preview.snapshot+(plan?.planId??'')" :event="event" :preview="preview" :status="status"
        :now="now" :problem="problem" :saving="saving" @reload="refresh" @invite="sync($event,finish)"/>
    </template>
  </Rehearsal>
  <section v-if="personal()&&(plan||problem)" class="round-status" aria-label="工位分轮">
    <header>
      <UsersRound :size="18"/>
      <b>{{owner?'工位分轮进度':plan?.stage==='confirmed'?'工位安排':'分轮意愿征询'}}</b>
      <button type="button" :disabled="saving" @click="refresh"><RefreshCw :size="14"/>刷新进度</button>
    </header>
    <div v-if="problem" role="alert">{{problem}}</div>
    <template v-else-if="plan">
      <div v-if="receipt" class="round-receipt">
        <b>我的分轮回执</b>
        <strong>{{receipt.name}} · 工位 {{receipt.key}}</strong>
        <span>{{receipt.time}}（北京时间）</span>
        <span v-if="checkin">原签到时段 · {{checkin}}</span>
        <b v-if="reminder" class="round-reminder">{{reminder}}</b>
        <span>原票和签到时间不变，回执不能用于签到。</span>
        <div class="round-proof">
          <span>确认于 {{receipt.date}}</span>
          <span>回执编号 · {{receipt.id}}</span>
        </div>
      </div>
      <div v-else-if="plan.stage==='confirmed'&&!owner" role="alert">正在核对个人回执。请刷新进度，以原票为准。</div>
      <div v-else-if="!passed&&(accepting(plan.stage)||plan.stage==='confirmed')" class="round-when">
        <span v-if="owner">首轮 · {{roundRange(plan.starts,plan.split)}} · {{plan.desks}} 个工位</span>
        <strong v-if="owner||plan.round===2">第二轮 · {{roundRange(plan.split,plan.ends)}}<template v-if="owner"> · {{plan.extra}} 个工位</template></strong>
        <span v-if="checkin">原签到时段 · {{checkin}}</span>
        <b v-if="reminder" class="round-reminder">{{reminder}}</b>
        <template v-if="open">
          <span>答复截止 · {{roundTime(plan.replyUntil)}}（北京时间）</span>
          <span v-if="owner&&confirmUntil<plan.replyUntil&&checkin">确认截止 · {{roundTime(confirmUntil)}}（原签到截止）</span>
          <b v-if="plan.replyUntil-now<=3600" class="round-reminder">剩余 {{countdown(plan.replyUntil-now)}}</b>
        </template>
        <template v-else-if="plan.stage==='confirmed'&&plan.confirmedAt">
          <span>确认于 {{roundTime(plan.confirmedAt)}}（北京时间）</span>
          <b>已生成 {{plan.receiptCount}} 份回执</b>
        </template>
      </div>
      <details v-if="owner&&plan.deviceKeys?.length&&(open||plan.stage==='confirmed')"><summary>已选 {{plan.deviceKeys.length}} 个工位</summary>{{plan.deviceKeys.join('、')}}</details>
      <div v-if="!receipt" role="status">
        <b v-if="owner">{{plan.agreeCount}} / {{plan.invitedCount}} 人同意。 </b>
        <b v-else-if="plan.choice==='agree'">你已同意。 </b>
        <b v-else-if="plan.choice==='decline'">你已拒绝。 </b>
        {{explanation}}
      </div>
      <span v-if="!receipt&&plan.stage!=='stale'" class="round-note">原票和签到时间不变。<template v-if="open">任一人拒绝或在负责人确认前撤回同意，本次调整即终止。</template></span>
      <div v-if="open&&impediment" class="round-reminder" role="alert">{{impediment}}</div>
      <div v-if="open" class="round-actions">
        <template v-if="owner">
          <el-button v-if="plan.stage==='ready'" type="primary" :disabled="saving||!canConfirm" @click="prompt='confirm'">确认分轮</el-button>
          <el-button :disabled="saving" @click="prompt='withdraw'">撤回征询</el-button>
        </template>
        <template v-else-if="plan.choice==='pending'">
          <el-button type="primary" :disabled="saving" @click="prompt='agree'">同意调整</el-button>
          <el-button :disabled="saving" @click="prompt='decline'">无法参加</el-button>
        </template>
        <el-button v-else-if="plan.choice==='agree'" :disabled="saving" @click="prompt='decline'">撤回同意</el-button>
      </div>
      <el-dialog v-if="prompt==='confirm'&&canConfirm" :model-value="true" @close="prompt=undefined"
        title="确认分轮安排？" width="min(470px,94vw)" top="5vh" append-to-body :close-on-click-modal="false">
        <div class="round-reply round-confirm">
          <b>{{event.title}} · {{event.place}}</b>
          <span>需调整的 {{plan.agreeCount}} / {{plan.invitedCount}} 人已同意</span>
          <span>首轮 · {{roundRange(plan.starts,plan.split)}} · {{plan.desks}} 个工位</span>
          <span>第二轮 · {{roundRange(plan.split,plan.ends)}} · {{plan.extra}} 个工位</span>
          <div class="round-list">工位 · {{plan.deviceKeys?.join('、')}}</div>
          <span>原签到时段 · {{checkin}}</span>
          <b v-if="reminder" class="round-reminder">{{reminder}}</b>
          <span>以上均为北京时间。确认后，每位参加者将收到站内通知，可在活动详情查看本人回执。原票和签到时间不变。</span>
          <b>剩余确认时间 · {{countdown(confirmUntil-now)}}</b>
        </div>
        <template #footer>
          <el-button @click="prompt=undefined">返回</el-button>
          <el-button type="primary" :disabled="!canConfirm||saving" @click="confirm">确认并通知</el-button>
        </template>
      </el-dialog>
      <el-dialog v-else-if="prompt&&prompt!=='confirm'&&open" :model-value="true" @close="prompt=undefined"
        :title="prompt==='withdraw'?'撤回本次征询？':prompt==='agree'?'同意改到第二轮？':response+'？'"
        width="min(410px,94vw)" append-to-body :close-on-click-modal="false">
        <div class="round-reply">
          <b>{{event.title}}</b>
          <span>第二轮 · {{roundRange(plan.split,plan.ends)}}（北京时间）</span>
          <span v-if="checkin&&prompt==='agree'">原签到时段 · {{checkin}}</span>
          <b v-if="reminder&&prompt==='agree'" class="round-reminder">{{reminder}}</b>
          <span v-if="prompt==='agree'">只记录你本人的同意。负责人确认前，你可以撤回同意。</span>
          <span v-else>本次调整将对所有人终止，大家保留原安排。</span>
          <span>原票和签到时间不变。</span>
        </div>
        <template #footer>
          <el-button @click="prompt=undefined">返回</el-button>
          <el-button type="primary" @click="confirm">确认{{label}}</el-button>
        </template>
      </el-dialog>
    </template>
  </section>
</template>

<style scoped>
.round-status,.round-when,.round-reply{display:grid;grid-template-columns:minmax(0,1fr);gap:9px;overflow-wrap:anywhere;line-height:1.6}
.round-status{font-size:14px;margin:14px 0;padding:14px;border-radius:14px;border:1px solid var(--el-color-primary-light-7);background:var(--el-color-primary-light-9);color:var(--el-text-color-primary)}
.round-status header,.round-status button,.round-actions{display:flex;align-items:center;gap:7px;flex-wrap:wrap}
.round-status header b{font-size:16px}
.round-status header button{font:inherit;margin-left:auto;cursor:pointer;color:var(--el-color-primary);background:none;border:none;min-height:32px;padding:0}
.round-when{gap:3px;font-variant-numeric:tabular-nums}
.round-when strong{color:var(--el-color-primary)}
.round-status summary{cursor:pointer}
.round-note{font-size:13px;color:var(--el-text-color-regular)}
.round-actions .el-button{margin:0;min-height:42px;flex:1 1 auto}
.round-receipt,.round-proof{display:grid;gap:6px;grid-template-columns:minmax(0,1fr);overflow-wrap:anywhere;font-variant-numeric:tabular-nums}
.round-receipt strong{color:var(--el-color-primary);font-size:19px}
.round-proof{font-size:13px;color:var(--el-text-color-regular);border-top:1px dashed var(--el-color-primary-light-5);padding-top:9px;margin-top:4px}
.round-reminder{color:var(--el-text-color-primary);background:var(--el-color-warning-light-9);border-left:3px solid var(--el-color-warning);padding:5px 8px;border-radius:4px}
.round-list{max-height:96px;overflow:auto}
.round-confirm{max-height:58dvh;overflow:auto;font-variant-numeric:tabular-nums}
</style>
