<script setup lang="ts">
import {computed,onBeforeUnmount,onDeactivated,ref,watch} from 'vue'
import {ChartNoAxesCombined,Clock3,RefreshCw} from 'lucide-vue-next'
import {useCampus} from '../../services/store'
import {sessionHeaders,form} from '../../services/http'
import {roundRange} from '../../services/rounds'

import PeerDesk,{topics,HoldReceiptUnknown,type WindowCommand} from '../PeerDesk.vue'

type Wish={
  id:string|number;owner?:string;mixTopic:keyof typeof topics;slot_a:number;slot_b:number;cutoff:number;shortOnline?:boolean;maximum_count:number
  mixEligible?:boolean;mixOnline?:boolean;mixVersion?:number
}
type Coverage={a:number;b:number;peer:number;covered:number}
type Budget={limitMinutes:number;usedMinutes:number;plan:Coverage;gain:number;waiting:number;longestWaitSeconds:number;protectedCount:number;reason:string}
type Impact={plan:Coverage;minutes:number;changed:number;moved:number;lost:number;added:number}
type Mix={
  changeNote?:string
  change?:{remaining:Impact;extended:Impact;budget:number;protectedCount:number;missingTime:number;noShortSeat:number;belowMinimum:number;full:number;historyKnown:boolean;exact:boolean}
  equalBudget?:Budget
  outage?:{fixed:Budget;expanded:Coverage;extraMinutes:number;extraCovered:number;unmet:number;noMatchingTime:number;belowQuorum:number;seatLimit:number}
  snapshot:string;demo:boolean;summary:string
  aOpen:boolean;bOpen:boolean;overlap:boolean
  unique?:number;baseline?:Coverage;withoutB?:Coverage;withPeer?:Coverage
}
const props=defineProps<{wish:Wish;uid:string;busy:boolean;now:number}>()
const emit=defineEmits<{
  online:[answer:'no',revision:string]
  short:[fields:{answer:'yes'|'no';revision:string;starts:number;topic:string;consent:'1'|'0'}]
}>()
const s=useCampus(),place=ref(''),result=ref<Mix>(),loading=ref(false),status=ref('')
const selected=ref(2),stale=ref(false)
const role=computed(()=>s.user===props.uid&&!sessionStorage.getItem('zx-grant')?s.role:'')
const club=computed(()=>role.value==='club'&&props.wish.owner===props.uid)
const student=computed(()=>role.value==='student'&&typeof props.wish.mixOnline==='boolean'&&Number.isInteger(props.wish.mixVersion))
const venues=computed(()=>s.venues.filter(v=>(!v.availability||v.availability==='open')&&(v.seats==null||v.seats>=props.wish.maximum_count)))
const valid=computed(()=>venues.value.some(v=>v.name===place.value))
const windowB=computed(()=>roundRange(props.wish.slot_b,Number(props.wish.slot_b)+900))
const accepted=computed(()=>props.wish.shortOnline||props.wish.mixOnline)
const taking=computed(()=>props.now<props.wish.cutoff&&props.now<props.wish.slot_b)
const hint=computed(()=>({topic:props.wish.mixTopic,starts:Number(props.wish.slot_b)}))
const scenarios=computed(()=>{
  const r=result.value
  if(r?.demo!==true||!r.baseline||!r.withoutB||!r.withPeer||r.unique==null)return []
  return [
    {label:'现有线下安排',key:'baseline',v:r.baseline},
    {label:'B 场不可用',key:'withoutB',v:r.withoutB},
    {label:'B 场改补 15 分钟线上讲解',key:'withPeer',v:r.withPeer},
  ]
})
const current=computed(()=>scenarios.value[selected.value])
const comparison=computed(()=>result.value?.demo?result.value.equalBudget:undefined)
const outage=computed(()=>result.value?.demo===true?result.value.outage:undefined)
const change=computed(()=>result.value?.demo===true?result.value.change:undefined)
const rows=computed(()=>change.value?[
  {title:'只保留 A 场',value:change.value.remaining},
  {title:'若批准再加 15 分钟',value:change.value.extended},
]:[])
const total=computed(()=>result.value?.demo===true?result.value.unique??0:0)
const gain=computed(()=>scenarios.value.length?scenarios.value[2].v.covered-scenarios.value[1].v.covered:0)
const width=(n:number)=>100*n/Math.max(1,total.value)+'%'
let controller:AbortController|undefined
function reset(){
  controller?.abort()
  controller=undefined
  loading.value=stale.value=false
  status.value=''
  result.value=undefined
  selected.value=2
}
watch([role,()=>props.wish,place],reset,{flush:'sync'})
watch(valid,ok=>{if(!ok)place.value=''})
onDeactivated(reset)
onBeforeUnmount(reset)

// The short path rechecks the user's grant before sharing a topic with the separate peer service.
async function checkWindow(signal:AbortSignal,command?:WindowCommand){
  const w=props.wish
  const headers=await sessionHeaders()
  if(!student.value||!accepted.value||headers['X-Campus-Grant']||props.wish!==w)throw 403
  const request=new Request('/wishes.jsp',{method:'POST',headers,signal,cache:'no-store',redirect:'error',
    body:form({id:w.id,...hint.value,revision:w.mixVersion,...(command??{action:'shortPreview'})})})
  // Keep session lookups, request construction, HTTP errors and JSON validation outside recovery.
  const failed=(error:unknown):never=>{
    if(command?.action==='shortHold'&&!signal.aborted&&error instanceof TypeError)throw new HoldReceiptUnknown()
    throw error
  }
  const response=await fetch(request).catch(failed)
  if(!response.ok)throw response.status
  const result=JSON.parse(await response.text().catch(failed))
  if(!student.value||props.wish!==w||result?.id!==w.id||'error' in result||
     result.ok===false||result.success===false)throw 409
  return command?result.operation:result.status
}
function decide(){
  const w=props.wish
  if(!student.value||props.busy||(!accepted.value&&!taking.value))return
  if(w.mixOnline)return emit('online','no',String(w.mixVersion))
  emit('short',{...hint.value,revision:String(w.mixVersion),answer:w.shortOnline?'no':'yes',consent:w.shortOnline?'0':'1'})
}
async function preview(confirmGoal=false){
  if(confirmGoal&&!result.value?.bOpen)return
  if(!valid.value||!club.value||loading.value||props.busy)return
  const snapshot=result.value?.snapshot||undefined
  const task=controller=new AbortController()
  const deadline=window.setTimeout(()=>task.abort(),15000)
  loading.value=true
  status.value=''
  try{
    const headers=await sessionHeaders()
    if(controller!==task)return
    if(!club.value||headers['X-Campus-Grant'])throw 403
    const r=await fetch('/wishes.jsp',{method:'POST',headers,cache:'no-store',signal:task.signal,
      body:form({action:'mix',id:props.wish.id,place:place.value,snapshot,
        ...(confirmGoal?{sameGoal:1,...hint.value,slotA:props.wish.slot_a}:{})})})
    if(!r.ok)throw r.status
    const data=await r.json()
    if(controller!==task)return
    if(String(data.id)!==String(props.wish.id)||typeof data.mix?.snapshot!=='string'||typeof data.mix.summary!=='string')throw Error()
    result.value=data.mix
    stale.value=false
    if(confirmGoal)status.value='已按同一答疑目标核对，不会修改报名或预约。'
    else if(snapshot)status.value='已重新核对当前条件。'
  }catch(code){
    if(controller!==task)return
    result.value=undefined
    stale.value=code===409
    status.value=stale.value?'投票、线上意向或可用资源已变化，原预演已失效。请刷新预演。':
      code===401||code===403?'请核对本人账号和提案认领状态。':
      code===400?'请重新核对场地、主题与候选时间。':'未能核对最新条件，请稍后重试。'
  }finally{
    clearTimeout(deadline)
    if(controller===task){controller=undefined;loading.value=false}
  }
}
</script>
<template>
  <section v-if="student||club" class="mix" data-testid="mix-panel" aria-label="线上互助预演">
    <template v-if="student">
      <h4><Clock3 :size="18"/>15 分钟线上短讲</h4>
      <strong>{{topics[wish.mixTopic][0]}}</strong>
      <small>{{windowB}}（北京时间）</small>
      <p v-if="now>=wish.slot_b">短讲时段已开始，不能再申请。</p>
      <template v-else>
        <p v-if="accepted" role="status" data-testid="mix-consent">已计入预演，尚未因此预约。{{wish.mixOnline?'这份意向随 B 场投票撤销。':'修改整场投票不影响这份意向。'}}撤回意向不会取消求助或预约。</p>
        <p v-else-if="taking">即使整场没空，也可以单独登记。系统会核对已约活动和互助时段，仅用于排期估算。不改投票，不占名额。</p>
        <p v-else>意向征集已结束。</p>
        <div class="controls">
          <button type="button" v-if="accepted||taking" :disabled="busy" @click="decide"
            :data-testid="accepted?'mix-decline':wish.mixEligible?'mix-allow':'mix-short'">{{accepted?'撤回线上意向':'同意计入短讲预演'}}</button>
          <PeerDesk v-if="accepted" :key="wish.mixVersion" :window-hint="hint" :check-window="checkWindow"/>
        </div>
        <small v-if="accepted">如需参加，请查找这个时段，另行申请并亲自确认名额。</small>
      </template>
    </template>
    <template v-else>
      <h4><ChartNoAxesCombined :size="19"/>如果 B 场临时不可用</h4>
      <p>比较正常双场、只保留 A 场和补入线上讲解。线上按一位已核准帮手的可用名额估算，仅计入本人同意的同学。</p>
      <small>备选线上时段 · {{windowB}}（北京时间）</small>
      <div class="controls">
        <select v-model="place" aria-label="预演场地" data-testid="mix-place" :disabled="busy||loading">
          <option value="">{{venues.length?'请选择预演场地':'暂无容量合适的场地'}}</option>
          <option v-for="v in venues" :key="v.id" :value="v.name">{{v.name}}</option>
        </select>
        <button type="button" class="run" :disabled="!valid||busy||loading" :data-testid="result?'mix-recheck':'mix-preview'" @click="preview()">
          <RefreshCw v-if="result||stale" :size="15"/>{{loading?'核对中…':result?'重新核对':stale?'刷新预演':'预演三种安排'}}
        </button>
      </div>
      <p v-if="status" role="status" :data-testid="stale?'mix-stale':'mix-status'">{{status}}</p>
      <div v-if="result&&!loading" data-testid="mix-result">
        <template v-if="result.demo===true">
          <div class="heading"><strong data-testid="mix-demo">模拟数据</strong><b v-if="scenarios.length">共 {{total}} 人 · 已去重</b></div>
          <p v-if="result.overlap||!result.aOpen||!result.bOpen">{{result.overlap?'两个时段有重叠。':''}}{{!result.aOpen?'A 场不可用。':''}}{{!result.bOpen?'B 场不可用。':''}}按可用资源估算。</p>
          <div v-if="current" class="comparison" aria-label="各方案预计覆盖人数">
            <button type="button" v-for="(row,i) in scenarios" :key="row.key" :data-testid="'mix-'+row.key" :data-covered="row.v.covered"
              :aria-pressed="selected===i" @click="selected=i">
              <span>{{row.label}}</span><b>{{row.v.covered}} 人</b>
              <span class="track" aria-hidden="true"><i :style="{width:width(row.v.a)}"></i><i :style="{width:width(row.v.b)}"></i><i :style="{width:width(row.v.peer)}"></i></span>
            </button>
            <div class="detail" aria-live="polite">
              <strong>{{current.label}}</strong>
              <div class="legend"><span>A 场 {{current.v.a}}</span><span>B 场 {{current.v.b}}</span><span>线上 {{current.v.peer}}</span><span>未覆盖 {{total-current.v.covered-(comparison?.protectedCount??0)}}</span></div>
              <p v-if="selected===2">{{gain>0?'相比只保留 A 场，预计可多帮助 '+gain+' 人。':'补入线上讲解暂时不能增加覆盖人数。'}}</p>
            </div>
          </div>
          <section v-if="outage" class="outage" data-testid="mix-outage" aria-label="失去 B 场后的安排">
            <h5>失去 B 场后，还能帮到谁？</h5>
            <p>可将授课时间改给短讲。保留原有安排 {{outage.fixed.protectedCount}} 人，以下不重复计入。</p>
            <dl>
              <div><dt>剩余 {{outage.fixed.limitMinutes}} 分钟内</dt><dd>{{outage.fixed.plan.covered}} 人</dd></div>
              <div v-if="outage.extraCovered"><dt>另增 {{outage.extraMinutes}} 分钟 · 待审批</dt><dd>{{outage.expanded.covered}} 人</dd></div>
            </dl>
            <p v-if="outage.extraCovered">补入短讲后合计 {{outage.fixed.limitMinutes+outage.extraMinutes}} 分钟，多覆盖 {{outage.extraCovered}} 人。这部分不计入同等预算收益。</p>
            <p v-else>另加短讲不能继续增加覆盖。</p>
            <template v-if="outage.unmet">
              <strong>仍有 {{outage.unmet}} 人需要其他安排</strong>
              <ul>
                <li v-if="outage.noMatchingTime">{{outage.noMatchingTime}} 人没有匹配的可用时段。重新征集意向。</li>
                <li v-if="outage.belowQuorum">{{outage.belowQuorum}} 人只能参加未达开班人数的 A 场。尝试合班。</li>
                <li v-if="outage.seatLimit">{{outage.seatLimit}} 人受名额限制。核对教室和帮手余量后再考虑加场。</li>
              </ul>
            </template>
          </section>
          <section v-if="comparison" class="budget" data-testid="mix-budget">
            <strong>按当前实际开放的时段核对</strong>
            <p>最多 {{comparison.limitMinutes}} 分钟，预计用 {{comparison.usedMinutes}} 分钟覆盖 {{comparison.plan.covered}} 人<span v-if="comparison.gain>0">，多覆盖 {{comparison.gain}} 人</span>。</p>
            <p>A 场 {{comparison.plan.a}} 人 · B 场 {{comparison.plan.b}} 人 · 短讲 {{comparison.plan.peer}} 人</p>
            <p>保留已有安排 {{comparison.protectedCount}} 人，仍需等待 {{comparison.waiting}} 人<span v-if="comparison.waiting">{{comparison.longestWaitSeconds<0?'（暂无可用开场时间或等待记录）':'，截至首场开始，预计最长等待 '+Math.ceil(comparison.longestWaitSeconds/60)+' 分钟'}}</span>。</p>
            <small>{{comparison.reason}} 同等覆盖、同等用时下，优先等待更久的人。旧票未记录时间时同级优先。</small>
          </section>
        </template>
        <section v-if="result.bOpen" class="budget" aria-label="比较调整人数">
          <strong>如果 B 场取消，要改动多少安排？</strong>
          <p>请核对 A、B 与 {{windowB}} 的短讲是否都能解答「{{topics[wish.mixTopic][0]}}」。只比较本次答疑，不抵整场课程或签到。</p>
          <div class="controls">
            <button type="button" data-testid="mix-goal" :disabled="busy||!valid" @click="preview(true)">确认目标一致，比较调整方案</button>
          </div>
          <div v-if="change" data-testid="mix-change" aria-live="polite">
            <p>按原线下分场比较，A 场时间不转给短讲。保留已有预约 {{change.protectedCount}} 人，不计入下方人数。</p>
            <dl>
              <template v-for="row in rows" :key="row.title">
                <dt>{{row.title}} · 用 {{row.value.minutes}} 分钟</dt>
                <dd>覆盖 {{row.value.plan.covered}} 人，变动 {{row.value.changed}} 人<br>
                  换场 {{row.value.moved}} · 未能保留 {{row.value.lost}} · 新增 {{row.value.added}}</dd>
              </template>
            </dl>
            <p v-if="change.missingTime+change.noShortSeat+change.belowMinimum+change.full">追加后仍有缺口。时段不符 {{change.missingTime}} 人，短讲暂无可用名额 {{change.noShortSeat}} 人，未达开班人数 {{change.belowMinimum}} 人，名额不足 {{change.full}} 人。</p>
            <p>{{change.exact?'各自预算内，先尽量覆盖更多同学，再减少变动。':'已核对最大覆盖人数，暂不能保证变动最少。'}}</p>
            <small v-if="!change.historyKnown">没有可靠的历次让位记录，本次未使用历史偏好。</small>
          </div>
          <p v-else-if="result.changeNote" role="status">{{result.changeNote}}</p>
        </section>
        <p data-testid="mix-summary">{{result.summary}}</p>
        <p v-if="!result.demo">为保护学生隐私，不展示个人意愿或分组人数。若 B 场取消，先按剩余时长重新核对，再决定是否补充短讲。</p>
        <small>变更须另行核对场地、办理审批并通知学生。短讲需本人确认，不能代为预约。</small>
      </div>
      <small>预演不会占用场地或名额，也不会创建草稿、预约或改动已有安排。</small>
    </template>
  </section>
</template>
<style scoped>
.outage{margin-top:14px;padding:14px;background:var(--surface);border-inline-start:3px solid var(--el-color-primary)}
.outage h5{margin:0;font-size:16px}
.outage dl{margin:10px 0}
.outage dl div{display:flex;flex-wrap:wrap;align-items:baseline;gap:4px 12px;border-bottom:1px solid var(--line);padding:6px 0}
.outage dd{font-weight:700;font-size:18px;font-variant-numeric:tabular-nums;margin-left:auto}
.outage ul{padding-inline-start:20px;margin:5px 0;line-height:1.7}
.budget{margin-top:14px;border-block-start:1px solid currentColor;padding-block:14px 4px;line-height:1.65}.budget p{margin:.25em 0}.budget dt{font-weight:650}.budget dd{margin:0 0 10px}.budget button{white-space:normal}
.mix{margin:14px 0;padding:15px 17px;border-radius:16px;background:var(--soft);color:var(--ink);font-size:15px;overflow-wrap:anywhere}
.mix h4,.mix .controls,.heading,.legend,.mix button.run{display:flex;align-items:center;gap:8px}
.mix h4{margin:0 0 7px;font-size:17px}
.mix h4 svg{color:var(--el-color-primary)}
.mix p{line-height:1.6;margin:8px 0 10px}
.mix small{display:block;font-size:13px;line-height:1.6;color:var(--muted)}
.mix .controls,.heading,.legend{flex-wrap:wrap}
.mix .controls{margin:12px 0}
.mix .controls select{flex:1 1 175px;min-width:0}
.mix .controls select,.mix .controls button,.mix .controls :deep(.start){min-height:44px;font-size:14px;margin:0}
.mix button.run{background:var(--action);border:1px solid var(--action);color:white;justify-content:center}
.heading{justify-content:space-between;font-size:14px;margin:16px 0 10px}
.heading strong{background:#ffedc0;color:#774709;border-radius:8px;padding:4px 9px}
.comparison{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:9px}
.mix .comparison button{display:grid;grid-template-columns:1fr auto;align-content:space-between;gap:8px;color:var(--ink);background:var(--surface);font-size:14px;line-height:1.5;margin:0;padding:12px;border:1px solid var(--line)}
.mix .comparison button[aria-pressed=true]{border-color:var(--el-color-primary);box-shadow:inset 0 0 0 1px var(--el-color-primary)}
.track{display:flex;grid-column:1/-1;overflow:hidden;background:var(--line);height:9px;border-radius:8px}
.legend span{display:inline-flex;align-items:center;gap:5px;font-size:14px}
.legend span:before{content:'';width:10px;height:10px;border-radius:3px;background:var(--line)}
.track i:first-child,.legend span:first-child:before{background:#138071}
.track i:nth-child(2),.legend span:nth-child(2):before{background:#5265c5}
.track i:nth-child(3),.legend span:nth-child(3):before{background:#cb7a20}
.detail{grid-column:1/-1;padding:12px 14px;background:var(--surface);border-radius:12px}
.detail .legend{margin-top:6px;gap:6px 15px}
.detail p{margin-bottom:0}
@media(max-width:850px){.comparison{grid-template-columns:minmax(0,1fr)}}
@media(max-width:520px){.mix{padding:12px}.mix .controls button{width:100%}.mix .comparison button{padding:10px}.mix h4{font-size:16px}}
</style>
