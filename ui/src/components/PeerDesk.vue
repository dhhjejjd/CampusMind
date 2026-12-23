<script lang="ts">
import StudyLab, { topics, requestId } from './StudyLab.vue'
export { topics, requestId }
// Only a lost transport response can trigger the read-only receipt check.
export class HoldReceiptUnknown extends Error {}
export type WindowCommand={action:'shortRequest';operation:string;consent:'1'}|
  {action:'shortHold';operation:string;slot:string;rid:string}
</script>
<script setup lang="ts">
import { computed, ref, onBeforeUnmount, onDeactivated, watch } from 'vue'
import { Clock3, RefreshCw, ShieldCheck } from 'lucide-vue-next'
import { useCampus } from '../services/store'
import { sessionHeaders, form } from '../services/http'
import { shanghai } from '../services/places'
import StudyHints from './StudyHints.vue'

type Topic=keyof typeof topics
const previewLabels={
  open:'当前有可用名额，预演不占座。',
  waiting:'该时段暂时没有可用名额，请稍后刷新。',
  later:'提前 7 天内才能申请，请临近时再来。',
  busy:'与已约活动或互助时段冲突，请核对安排。',
  committed:'该主题已有安排，请先核对已有预约。'
}
type Preview=keyof typeof previewLabels
const props=defineProps<{windowHint?:{topic:Topic;starts:number};checkWindow?:(signal:AbortSignal,command?:WindowCommand)=>Promise<unknown>}>()
const forecast=ref<Preview>()
async function preflight(signal:AbortSignal){
  const state=await props.checkWindow?.(signal)
  if(signal.aborted||typeof state!=='string'||!Object.prototype.hasOwnProperty.call(previewLabels,state))throw 409
  forecast.value=state as Preview
}
type Demand={id:string;channel:string;topic:Topic;expires:number}
const demandForHint=ref<Demand>()
type Skill={id:string;topic:Topic;state:'pending'|'approved'|'revoked';student?:string}
type Slot={rid?:string;id:string;topic:Topic;starts:number;capacity:number;available:number;mine:boolean}
type Booking={id:string;slot:string;topic:Topic;starts:number;expires:number;mentor:boolean;state:keyof typeof labels}
type Snapshot={now:number;skills:Skill[];slots:Slot[];bookings:Booking[]}
type Pane='slots'|'bookings'|'mentor'
type Action='apply'|'approve'|'revoke'|'offer'|'close'|'hold'|'accept'|'decline'|'cancel'
type Command={action:Action;id:string;topic?:Topic;slot?:string;rid?:string;starts?:number;capacity?:number}
type Apply={action:'request';id:string;consent:'1'}
const labels={held:'待确认',accepted:'已确认',declined:'已拒绝',cancelled:'已取消',expired:'已过期',ended:'已结束'}
const skillLabels={pending:'待校方审核',approved:'已核准',revoked:'已撤销'}
const tabs={slots:'可约时段',bookings:'我的预约',mentor:'我来讲解'}
const s=useCampus(),admin=computed(()=>s.role==='admin')
const owner=computed(()=>!sessionStorage.getItem('zx-grant')&&(s.role==='student'||admin.value)?s.user+'/'+s.role:'')
const visible=ref(false),pane=ref<Pane>('slots'),busy=ref(false),note=ref('')
const data=ref<Snapshot>(),now=ref(0),topic=ref<Topic>('boundary'),start=ref(''),capacity=ref(1)
const pending=ref<{command:Command;message:string}>()
const study=ref<Booking>()
const mine=computed(()=>data.value?.slots.filter(x=>x.mine)??[])
const matches=computed(()=>data.value?.slots.filter(x=>!x.mine&&x.starts>now.value&&(!props.windowHint||
  (forecast.value==='open'&&x.available>0&&demandForHint.value?.channel==='peer'&&demandForHint.value.expires>x.starts&&
    x.topic===props.windowHint.topic&&x.starts===props.windowHint.starts&&x.rid===demandForHint.value.id)))??[])
const skill=computed(()=>data.value?.skills.find(x=>x.topic===topic.value&&x.state!=='revoked'))
const starts=computed(()=>Date.parse(start.value+'+08:00')/1000)
const valid=computed(()=>starts.value>=now.value+60&&starts.value<=now.value+7*86400)
const oldestFirst=(a:Booking,b:Booking)=>a.starts-b.starts
const live=computed(()=>data.value?.bookings.filter(x=>x.state==='held'||x.state==='accepted').sort(oldestFirst)??[])
const history=computed(()=>data.value?.bookings.filter(x=>x.state!=='held'&&x.state!=='accepted')??[])
function alreadyBooked(slot:Slot){
  return live.value.some(x=>!x.mentor&&x.topic===slot.topic)
}
function localInput(seconds:number){return new Date((seconds+8*3600)*1000).toISOString().slice(0,16)}
function span(start:number){
  const end=shanghai(start+900)
  const nextDay=Math.floor((start+28800)/86400)!==Math.floor((start+29700)/86400)
  return shanghai(start)+' – '+(nextDay?end:end.split(' ').pop())
}
let controller:AbortController|undefined,timer=0,checkedAt=0
// Keep the original key across a lost POST response, even if the drawer is reopened.
const retryKeys=new Map<string,string>()
function dispose(){
  study.value=undefined
  clearInterval(timer)
  document.removeEventListener('visibilitychange',resume)
  controller?.abort()
  controller=undefined
  forecast.value=undefined
  demandForHint.value=undefined
  data.value=undefined
  pending.value=undefined
  note.value=start.value=''
  topic.value='boundary'
  capacity.value=1
  visible.value=busy.value=false
}
watch([()=>props.windowHint?.topic,()=>props.windowHint?.starts],()=>{retryKeys.clear();dispose()},{flush:'sync'})
watch(owner,()=>{retryKeys.clear();dispose()},{flush:'sync'})
onDeactivated(dispose)
onBeforeUnmount(dispose)
function resume(){
  if(!document.hidden&&visible.value&&!busy.value){
    data.value=undefined
    void update()
  }
}
function open(){
  if(!owner.value)return
  visible.value=true
  document.addEventListener('visibilitychange',resume)
  pane.value='slots'
  void update()
  clearInterval(timer)
  timer=window.setInterval(()=>{
    if(!data.value||busy.value||admin.value)return
    const prev=now.value
    now.value=data.value.now+Math.floor((performance.now()-checkedAt)/1000)
    if(live.value.some(x=>{
      const until=x.state==='held'?x.expires:x.starts+900
      return until>prev&&until<=now.value
    }))void update()
  },1000)
}
function select(tab:Pane){
  pane.value=tab
  note.value=''
  if(!data.value||(props.windowHint&&tab==='slots'))void update()
}
function create(payload:Omit<Command,'id'>){
  const key=JSON.stringify(payload)
  const id=retryKeys.get(key)??requestId()
  retryKeys.set(key,id)
  void update({...payload,id},key)
}
function ask(action:Action,id:string,message:string){
  pending.value={command:{action,id},message}
}
function applyForHelp(){
  const hint=props.windowHint
  if(!hint||forecast.value!=='open'||busy.value||admin.value||demandForHint.value||!data.value||hint.starts<=now.value||hint.starts>=now.value+7*86400)return
  const key='peer:'+hint.topic
  const id=retryKeys.get(key)??requestId()
  retryKeys.set(key,id)
  void update({action:'request',id,consent:'1'},key)
}
async function update(command?:Command|Apply,key?:string){
  if(!visible.value||busy.value||!owner.value)return
  busy.value=true
  note.value=''
  pending.value=undefined
  const task=controller=new AbortController()
  const timeout=window.setTimeout(()=>task.abort(),18000)
  let posted=false,conflict=''
  let recovered:Snapshot|undefined
  try{
    const headers=await sessionHeaders()
    if(controller!==task||task.signal.aborted||headers['X-Campus-Grant'])throw 403
    const options={headers,cache:'no-store' as const,signal:task.signal,redirect:'error' as const}
    if(props.windowHint&&(!command||command.action==='request'||command.action==='hold')){
      await preflight(task.signal)
      if(controller!==task)return
      if(command&&forecast.value!=='open')throw 409
    }
    if(command){
      if(command.action==='request'||(props.windowHint&&command.action==='hold')){
        // Repeat the preview checks and write under the same locks. Never fall back to an unbound POST.
        if(!props.windowHint||!props.checkWindow)throw 409
        let guided:WindowCommand
        if(command.action==='request'){
          guided={action:'shortRequest',operation:command.id,consent:command.consent}
        }else{
          if(!command.slot||!command.rid)throw 409
          guided={action:'shortHold',operation:command.id,slot:command.slot,rid:command.rid}
        }
        try{
          const submitted=await props.checkWindow(task.signal,guided)
          if(controller!==task)return
          if(submitted!==command.id)throw Error()
        }catch(error){
          if(!(error instanceof HoldReceiptUnknown)||guided.action!=='shortHold'||
             task.signal.aborted||controller!==task)throw error
          // Never repeat a write automatically. Look up this exact hold in the student's own snapshot.
          const response=await fetch('/peer-study.jsp',options)
          if(!response.ok)throw response.status
          const current:Snapshot=await response.json()
          if(controller!==task||task.signal.aborted)return
          const hint=props.windowHint
          if(!hint||!Number.isSafeInteger(current.now)||current.now<=0||!Array.isArray(current.bookings)||
             !Array.isArray(current.slots)||!Array.isArray(current.skills)||'error' in current)throw error
          const matches=current.bookings.filter(b=>b.id===guided.operation)
          const b=matches[0]
          if(matches.length!==1||b.mentor!==false||b.slot!==guided.slot||b.topic!==hint.topic||
             b.starts!==hint.starts||b.starts<=current.now||
             !(b.state==='accepted'||(b.state==='held'&&Number.isSafeInteger(b.expires)&&b.expires>current.now)))throw error
          recovered=current
        }
      }else{
        const r=await fetch('/peer-study.jsp',{...options,method:'POST',body:form(command)})
        if(r.status===409){
          const body=await r.json().catch(()=>null)
          if(typeof body?.error==='string')conflict=body.error
        }
        if(!r.ok)throw r.status
        const result=await r.json()
        if(controller!==task)return
        if(!result?.id)throw Error()
      }
      if(key)retryKeys.delete(key)
      posted=true
      if(command.action==='hold')pane.value='bookings'
      if(props.windowHint&&command.action!=='request')forecast.value=undefined
      if(command.action==='offer')start.value=''
    }
    let snapshot:Snapshot
    if(recovered)snapshot=recovered
    else{
      const r=await fetch('/peer-study.jsp',options)
      if(!r.ok)throw r.status
      snapshot=await r.json()
    }
    if(!admin.value&&(props.windowHint||snapshot.slots.some(x=>!x.mine))){
      const demand=await fetch('/study-help.jsp',options)
      if(!demand.ok)throw demand.status
      const requests:Demand[]=(await demand.json()).items
      if(controller!==task)return
      demandForHint.value=requests.find(d=>d.topic===props.windowHint?.topic)
      for(const slot of snapshot.slots)if(!slot.mine){
        slot.rid=requests.find(d=>d.channel==='peer'&&d.topic===slot.topic&&d.expires>slot.starts)?.id
      }
    }
    if(controller!==task)return
    checkedAt=performance.now()
    data.value=snapshot
    if(study.value&&!snapshot.bookings.some(b=>b.id===study.value?.id&&['accepted','ended'].includes(b.state)))study.value=undefined
    now.value=snapshot.now
    if(posted)note.value='已更新，请以当前记录为准。'
  }catch(code){
    if(controller!==task)return
    if(code===401||code===403)study.value=undefined
    forecast.value=undefined
    demandForHint.value=undefined
    data.value=undefined
    if(key&&(code===400||code===403||code===409))retryKeys.delete(key)
    note.value=code===401?'登录已过期，请重新登录。':
      props.windowHint&&(code===403||code===409)?'意向、求助或名额已变化，请刷新预演或重新打开提案。':
      code===403?'请用本人账号刷新并核对讲解资格或有效求助。':
      posted?'提交已收到，请刷新核对最新状态。':
      code===409?(conflict||'名额、时段或资格已变化')+'。请刷新后核对。':
      code===400?'请刷新并检查主题、时间和人数。':
      command?'暂时无法确认结果。请先刷新核对记录，再决定是否重试。':'暂时无法读取，请联网后刷新。'
  }finally{
    clearTimeout(timeout)
    if(controller===task){controller=undefined;busy.value=false}
  }
}
</script>
<template>
  <el-button v-if="owner&&(!windowHint||!admin)" :data-testid="windowHint?'peer-window':'peer-open'" plain type="primary" class="start" @click="open">
    <component :is="admin?ShieldCheck:Clock3" :size="17"/>&nbsp;{{windowHint?'预演这个时段':admin?'互助资格审核':'15 分钟互助'}}
  </el-button>
  <el-drawer :title="admin?'互助资格审核':'15 分钟互助'" size="min(100vw,510px)" v-model="visible" append-to-body destroy-on-close
    :close-on-click-modal="false" :close-on-press-escape="!busy" :show-close="!busy" @close="dispose">
    <section v-if="visible&&owner" class="peer" data-testid="peer-desk" :aria-busy="busy">
      <template v-if="pending">
        <h3>确认操作</h3>
        <p>{{pending.message}}</p>
        <div class="row">
          <button data-testid="peer-confirm" class="primary" @click="update(pending.command)">确认</button>
          <button @click="pending=undefined">返回</button>
        </div>
      </template>
      <template v-else>
        <nav v-if="!admin" aria-label="互助服务">
          <button v-for="(name,key) in tabs" :key="key" :data-testid="'peer-'+key" :disabled="busy" :aria-pressed="pane===key" @click="select(key)">{{name}}</button>
        </nav>
        <div class="row bar">
          <small>{{admin?'校方专用 · 按主题核准':'线上互助 · 北京时间'}}</small>
          <button class="link" data-testid="peer-refresh" :disabled="busy" @click="update()"><RefreshCw :size="15"/>刷新</button>
        </div>
        <p role="status" v-if="busy||note">{{busy?'正在核对…':note}}</p>
        <template v-if="data&&admin">
          <StudyHints :labels="topics"/>
          <p class="intro">请先在线下核对申请人身份和该主题的试讲表现，再核准讲解资格。</p>
          <p v-if="!data.skills.length">暂无申请。</p>
          <article v-for="a in data.skills" :key="a.id" data-testid="peer-skill">
            <div class="row"><strong>{{topics[a.topic][0]}}</strong><b>{{skillLabels[a.state]}}</b></div>
            <p>申请人　{{a.student}}</p>
            <small>申请编号　{{a.id}}</small>
            <div class="actions" v-if="a.state!=='revoked'">
              <button v-if="a.state==='pending'" class="primary" data-testid="peer-approve" :disabled="busy" @click="ask('approve',a.id,'已线下核对 '+a.student+' 的试讲，核准「'+topics[a.topic][0]+'」讲解资格？')">核准资格</button>
              <button data-testid="peer-revoke" :disabled="busy" @click="ask('revoke',a.id,'撤销 '+a.student+' 的「'+topics[a.topic][0]+'」申请或资格？相关时段和未结束的预约也会取消。')">撤销</button>
            </div>
          </article>
        </template>
        <template v-else-if="data">
          <template v-if="pane==='slots'">
            <p class="intro">仅显示与本人有效求助匹配的时段。先暂留一个名额，最迟在 2 分钟内且开始前确认。</p>
            <button v-if="live.length" class="link" :disabled="busy" @click="select('bookings')">查看进行中的预约（{{live.length}}）</button>
            <section v-if="windowHint" class="window" data-testid="peer-hint">
              <strong>仅看「{{topics[windowHint.topic][0]}}」</strong>
              <p>{{span(windowHint.starts)}}</p>
              <p v-if="windowHint.starts<=now">这个时段已开始，请另选时段。</p>
              <p v-else-if="forecast" data-testid="peer-preview" role="status">{{previewLabels[forecast]}}</p>
              <template v-if="forecast==='open'&&windowHint.starts>now">
              <template v-if="!demandForHint">
                <p>还没有同主题求助。仅登记主题和互助方式，有效期 7 天，可在「哪一步没想通」撤回。登记不占名额。</p>
                <button class="primary" data-testid="peer-request" :disabled="busy" @click="applyForHelp">同意登记求助并查找</button>
              </template>
              <p v-else-if="demandForHint.channel!=='peer'">该主题已登记其他求助方式。若要更换，请先在「哪一步没想通」撤回原申请。</p>
              <p v-else-if="demandForHint.expires<=windowHint.starts">原求助有效期未覆盖开讲时刻，请在到期后重新登记。</p>
              <p v-else-if="!matches.length">可用时段有变化，请刷新核对。</p>
              </template>
            </section>
            <p v-else-if="!matches.length">暂无匹配时段。可在「哪一步没想通」登记「找人讲 15 分钟」，已有登记可稍后刷新。</p>
            <article v-for="x in matches" :key="x.id" data-testid="peer-slot">
              <div class="row"><strong>{{topics[x.topic][0]}}</strong><b>余 {{x.available}} / {{x.capacity}} 席</b></div>
              <p>{{span(x.starts)}}</p>
              <button class="primary" data-testid="peer-hold" :disabled="busy||!x.rid||x.available<1||alreadyBooked(x)" @click="create({action:'hold',slot:x.id,rid:x.rid})">
                {{alreadyBooked(x)?'该疑点已有预约':x.available?'暂留一席':'已满'}}
              </button>
            </article>
          </template>
          <template v-else-if="pane==='bookings'">
            <p v-if="!data.bookings.length">暂无预约。选择时段暂留后，请在这里确认或拒绝。</p>
            <article v-for="b in live" :key="b.id" data-testid="peer-booking">
              <div class="row"><strong>{{topics[b.topic][0]}} · {{b.mentor?'我讲解':'我求助'}}</strong><b>{{labels[b.state]}}</b></div>
              <p>{{span(b.starts)}}</p>
              <template v-if="b.state==='held'">
                <p class="count">{{b.mentor?'等待同学确认':'请在时限内确认'}} · 剩余 {{Math.max(0,b.expires-now)}} 秒</p>
                <div v-if="!b.mentor" class="actions">
                  <button class="primary" data-testid="peer-accept" :disabled="busy||b.expires<=now" @click="update({action:'accept',id:b.id})">确认预约</button>
                  <button data-testid="peer-decline" :disabled="busy||b.expires<=now" @click="update({action:'decline',id:b.id})">拒绝并释放</button>
                </div>
              </template>
              <div v-else class="actions">
                <button class="primary" data-testid="study-booking" :disabled="busy" @click="study=b">{{b.mentor?'讲解卡与白板':'进入互助'}}</button>
                <button data-testid="peer-cancel" :disabled="busy||b.starts+900<=now" @click="ask('cancel',b.id,'取消 '+span(b.starts)+' 的「'+topics[b.topic][0]+'」预约？双方的预约状态都会更新。')">取消预约</button>
              </div>
            </article>
            <h3 v-if="history.length">过往记录</h3>
            <article v-for="b in history" :key="b.id" data-testid="peer-history">
              <div class="row"><strong>{{topics[b.topic][0]}} · {{b.mentor?'我讲解':'我求助'}}</strong><small>{{labels[b.state]}}</small></div>
              <small>{{span(b.starts)}}</small>
              <button v-if="b.state==='ended'" data-testid="study-booking" :disabled="busy" @click="study=b">{{b.mentor||b.topic==='other'?'回看白板':'白板与独立检测'}}</button>
            </article>
          </template>
          <template v-else>
            <p class="intro">自愿讲解一个小问题。校方可查看申请账号和主题，线下核对试讲并核准后，你就能开放时段。</p>
            <label>讲解主题
              <select data-testid="peer-topic" v-model="topic" :disabled="busy">
                <option v-for="(info,k) in topics" :key="k" :value="k">{{info[0]}} {{data.skills.some(a=>a.topic===k&&a.state==='approved')?'· 已核准':''}}</option>
              </select>
            </label>
            <article v-if="skill?.state==='approved'">
              <div class="row"><strong>开放 15 分钟</strong><b>已核准</b></div>
              <label>开始时间（北京时间）
                <input type="datetime-local" data-testid="peer-starts" :disabled="busy" v-model="start" :min="localInput(now+119)" :max="localInput(now+604800)"/>
              </label>
              <label>名额
                <select data-testid="peer-capacity" v-model.number="capacity" :disabled="busy"><option v-for="n in 3" :key="n" :value="n">{{n}} 人</option></select>
              </label>
              <p v-if="start&&valid">{{span(starts)}}</p>
              <p v-else>请选择至少 1 分钟后、7 天以内的时段。</p>
              <button class="primary" data-testid="peer-offer" :disabled="busy||!valid" @click="create({action:'offer',topic,starts,capacity})">确认开放时段</button>
            </article>
            <p v-else-if="skill" role="status">已提交，待校方审核。</p>
            <template v-else>
              <p v-if="data.skills.some(a=>a.topic===topic)">此前的资格已撤销。</p>
              <button class="primary" data-testid="peer-apply" :disabled="busy" @click="create({action:'apply',topic})">申请讲解「{{topics[topic][0]}}」</button>
            </template>
            <StudyHints :key="topic" :topic="topic" :labels="topics"/>
            <h3>我开放的时段</h3>
            <p v-if="!mine.length">尚未开放时段。</p>
            <article v-for="x in mine" :key="x.id" data-testid="peer-mine">
              <div class="row"><strong>{{topics[x.topic][0]}}</strong><b>余 {{x.available}} / {{x.capacity}} 席</b></div>
              <p>{{span(x.starts)}}</p>
              <button data-testid="peer-close" :disabled="busy" @click="ask('close',x.id,'关闭 '+span(x.starts)+' 的「'+topics[x.topic][0]+'」时段？所有关联的未结束预约都会取消。')">关闭时段</button>
            </article>
          </template>
          <footer>双方互不显示姓名和账号。约定时段内可用白板发送预设短句，语音通话请使用校方允许的线上渠道。</footer>
        </template>
      </template>
    </section>
  </el-drawer>
  <StudyLab v-if="visible&&study&&!admin" :booking="study.id" :topic="study.topic" :mentor="study.mentor" @close="study=undefined;update()"/>
</template>
<style scoped>
.peer{font-size:15px;color:var(--ink);line-height:1.65;overflow-wrap:anywhere;padding-bottom:calc(20px + env(safe-area-inset-bottom))}
.row,.actions,.peer nav,.peer button{display:flex;flex-wrap:wrap;align-items:center;gap:8px}
.row{justify-content:space-between}
.peer nav{padding:4px;border-radius:14px;background:var(--soft);gap:2px}
.peer nav button{flex:1;border:none;padding:6px 2px;background:transparent}
.peer nav button[aria-pressed=true]{background:var(--surface);box-shadow:0 1px 4px #152e3b16;color:var(--el-color-primary);font-weight:700}
.peer button,.peer input,.peer select{border:1px solid var(--line);border-radius:10px;color:var(--ink);background:var(--surface);font:inherit;min-height:42px;padding:7px 12px}
.peer button{min-height:44px;font-size:14px;justify-content:center}
.peer button:enabled:hover{border-color:var(--el-color-primary)}
.peer button:disabled{opacity:.55;cursor:default}
.peer .primary{background:var(--action);color:#fff}
.peer .link{border:none;padding:4px 0;color:var(--el-color-primary);background:none}
.peer p{margin:8px 0 12px}
.peer small,.peer footer{font-size:13px;color:var(--muted)}
.peer .intro{border-radius:14px;background:var(--soft);padding:14px;margin:0 0 16px}
.peer article{border:1px solid var(--line);border-radius:16px;padding:15px;margin:12px 0;background:var(--surface)}
.peer b{color:var(--el-color-primary);font-size:14px}
.peer .count{font-variant-numeric:tabular-nums;font-weight:600;color:var(--el-color-primary)}
.peer label{display:grid;grid-template-columns:minmax(0,1fr);gap:6px;margin:12px 0;font-size:14px}
.peer input,.peer select{width:100%;min-width:0;font-size:16px}
.peer h3{font-size:16px;margin:22px 0 10px}
.peer footer{margin-top:20px;padding-top:14px;border-top:1px solid var(--line)}
.peer .actions{margin-top:10px}
.peer .bar{margin:6px 0}
</style>
