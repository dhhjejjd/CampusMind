<script lang="ts">
import type { Concept } from '../services/practice'
export const topics={
  boundary:['时间边界','首尾相接算重叠吗？','把上课的结束时刻画成空心点，把值班的开始时刻画成实心点。15 点整被哪一段占用？'],
  containment:['包含关系','一段落在另一段里','从较短的一段里挑一分钟。它也在长的那段里吗？再试试只比较两个起点会漏掉什么。'],
  travel:['转场时间','下课后能赶到吗？','用下一场的开始时间减去上一场的结束时间，再和你估计的步行、等车及入场用时比较。地点未定时，先核对地点。'],
  literature:['文献检索','怎么组合关键词？','把同义词用 OR 连起来并加上括号，再用 AND 连接另一个必须出现的主题。试着只改一个条件，比较结果。'],
  other:['其他','还说不清','写下最后一个你能解释的步骤。下一步用了什么新条件？先用一个最小的例子试试看。'],
}
// The two search exercises share one broad topic when asking for help.
export function practiceTopic(key:Concept):keyof typeof topics {
  return key==='and'||key==='or'?'literature':key
}
export function requestId(){
  if(typeof crypto.randomUUID==='function')return crypto.randomUUID()
  const bytes=crypto.getRandomValues(new Uint8Array(16))
  bytes[6]=(bytes[6]&15)|64
  bytes[8]=(bytes[8]&63)|128
  return Array.from(bytes,(byte,i)=>([4,6,8,10].includes(i)?'-':'')+byte.toString(16).padStart(2,'0')).join('')
}
</script>
<script setup lang="ts">
import { computed, onBeforeUnmount, onDeactivated, onMounted, ref, watch } from 'vue'
import { RefreshCw, Lightbulb, BookOpenCheck, MessageCircle } from 'lucide-vue-next'
import { useCampus } from '../services/store'
import { form, sessionHeaders } from '../services/http'
import { shanghai } from '../services/places'
import StudyHints from './StudyHints.vue'
import StudyCard from './StudyCard.vue'

type Topic=keyof typeof topics
const reasons={ambiguous:'题干有歧义',wrong:'参考答案有误',unclear:'解析不清'}
const states={pending:'待复核',confirmed:'已确认问题',dismissed:'复核后未采纳'}
type Appeal={round:number;index:number;reason:keyof typeof reasons;state:keyof typeof states}
type Receipt={present:boolean;heard:boolean;canHear:boolean;self:'none'|'clear'|'unsure';solved:number|null}
type Test={
  id:string;round:1|2;stage:'ready'|'answered'|'waiting'|'complete'|'missed'
  opens:number;closes:number;firstScore?:number
  questions?:{prompt:string;options:string[]}[]
  result?:{answers:number[];correct:number[];why:string[];score:number}
  appeals?:Appeal[];changes?:string[]
}
type Room={
  now:number;topic:Topic;mentor:boolean;window:'before'|'open'|'ended'|'solo';starts:number
  prompts?:string[];options:string[];lines:{side:'mentor'|'student';text:string;at:number}[];test?:Test
  receipt?:Receipt
}
type Action='read'|'say'|'finish'|'answer'|'apply'|'checkin'|'receipt'|'appeal'
const props=defineProps<{topic:Topic;booking?:string;mentor?:boolean}>()
const emit=defineEmits<{close:[]}>()
const s=useCampus()
const owner=computed(()=>s.role==='student'&&!sessionStorage.getItem('zx-grant')?s.user:'')
const topic=ref(props.topic),visible=ref(true),busy=ref(false),note=ref(''),blocked=ref(false)
const room=ref<Room>(),choices=ref([-1,-1]),applied=ref(false),hidden=ref(document.hidden)
const test=computed(()=>props.mentor||room.value?.mentor?undefined:room.value?.test)
const receipt=computed(()=>!props.mentor&&!room.value?.mentor&&props.booking?room.value?.receipt:undefined)
const editing=ref<{heard?:boolean;self:Receipt['self']}>()
const concern=ref<{id:string;round:number;index:number;reason:keyof typeof reasons|''}>()
function appealFor(index:number){
  return test.value?.appeals?.find(a=>a.round===test.value?.round&&a.index===index)
}
function report(){
  const a=concern.value,t=test.value
  if(!a||!a.reason||a.id!==t?.id||a.round!==t.round||!t.result||appealFor(a.index))return
  void request('appeal',{...a})
}
function editReceipt(){
  const r=receipt.value
  if(!r)return
  editing.value={heard:r.self==='none'?undefined:r.heard,self:r.self}
}
function saveReceipt(){
  const draft=editing.value,r=receipt.value
  if(!draft||!r||draft.self==='none'||(r.canHear&&draft.heard===undefined))return
  void request('receipt',{heard:r.canHear&&draft.heard?1:0,self:draft.self})
}
const canSend=computed(()=>room.value?.window==='open'&&!test.value&&!busy.value)
const complete=computed(()=>test.value?.stage==='complete')
const board=computed(()=>room.value?.lines.slice(-12)??[])
const soloTopics=['boundary','containment','travel','literature'] as const
function exact(seconds:number){
  return new Date(seconds*1000).toLocaleString('zh-CN',{timeZone:'Asia/Shanghai',month:'numeric',day:'numeric',hour:'2-digit',minute:'2-digit',second:'2-digit',hour12:false})
}
const selectionComplete=computed(()=>choices.value.length===2&&choices.value.every(i=>i>=0))
let timer=0,controller:AbortController|undefined,lastRead=0
const replay=new Map<string,string>()
function clear(){
  controller?.abort()
  controller=undefined
  room.value=undefined
  editing.value=concern.value=undefined
  choices.value=[-1,-1]
  note.value=''
  busy.value=applied.value=blocked.value=false
}
function dispose(){
  visible.value=false
  clearInterval(timer)
  document.removeEventListener('visibilitychange',resume)
  clear()
  replay.clear()
}
function close(){
  if(!visible.value)return
  dispose()
  emit('close')
}
watch(owner,close,{flush:'sync'})
onBeforeUnmount(dispose)
onDeactivated(close)
function resume(){
  hidden.value=document.hidden
  if(!hidden.value&&!busy.value){
    blocked.value=true
    void request()
  }
}
onMounted(()=>{
  if(!owner.value){close();return}
  document.addEventListener('visibilitychange',resume)
  void request()
  timer=window.setInterval(()=>{
    if(hidden.value||busy.value||controller||blocked.value||!room.value)return
    const elapsed=(performance.now()-lastRead)/1000
    const now=room.value.now+elapsed
    const t=test.value
    if((props.booking&&elapsed>=5)||
       (t?.stage==='waiting'&&now>=t.opens)||
       (t?.stage==='ready'&&t.round===2&&now>=t.closes))void request('read',{},true)
  },1000)
})
function changeTopic(next:Topic){
  if(props.booking||busy.value||next===topic.value)return
  if(choices.value.some(i=>i>=0)&&!window.confirm('切换主题会清空尚未提交的选择，继续吗？'))return
  clear()
  topic.value=next
  void request()
}
function send(choice:number){
  if(canSend.value)void request('say',{choice})
}
function answer(){
  const t=test.value
  if(!t||t.stage!=='ready'||!selectionComplete.value)return
  void request('answer',{id:t.id,round:t.round,a:choices.value[0],b:choices.value[1]})
}
async function request(action:Action='read',fields:Record<string,unknown>={},background=false){
  if(!owner.value||sessionStorage.getItem('zx-grant')){close();return}
  if(!visible.value||busy.value)return
  if(action!=='read'&&blocked.value)return
  controller?.abort()
  const task=controller=new AbortController()
  const timeout=window.setTimeout(()=>task.abort(),16000)
  const key=JSON.stringify([topic.value,action,fields])
  if(action==='say'||action==='apply'){
    if(!replay.has(key))replay.set(key,requestId())
    fields.id=replay.get(key)
  }
  if(!background){busy.value=true;note.value=''}
  try{
    const headers=await sessionHeaders()
    if(controller!==task)return
    if(!owner.value||headers['X-Campus-Grant'])throw 403
    const apply=action==='apply'
    const context=props.booking&&!apply?{booking:props.booking}:{topic:topic.value}
    const detail=['read','finish','answer','say'].includes(action)?{details:1}:{}
    const r=await fetch(apply?'/peer-study.jsp':'/study-lab.jsp',{
      method:'POST',headers,cache:'no-store',signal:task.signal,body:form({action,...context,...detail,...fields})
    })
    if(!r.ok)throw r.status
    const result=await r.json()
    if(controller!==task)return
    if(apply){
      if(!result.id)throw Error()
      applied.value=true
      note.value='已提交试讲申请，可在校园搭子的「我来讲解」查看审核进度。'
    }else{
      const next:Room=result
      if(next.topic!==topic.value||next.mentor!==!!props.mentor)throw 403
      if(action==='receipt'){editing.value=undefined;note.value='已更新本次自评。'}
      if(action==='checkin')note.value='已记录本人签到。'
      if(action==='appeal'){concern.value=undefined;note.value='已提交复核，请在本题下查看进度。'}
      if(next.test?.id!==test.value?.id||next.test?.round!==test.value?.round)concern.value=undefined
      if(next.test?.id!==test.value?.id||next.test?.round!==test.value?.round||next.test?.stage!=='ready'){
        choices.value=[-1,-1]
      }
      room.value=next
      lastRead=performance.now()
      blocked.value=false
    }
    replay.delete(key)
  }catch(code){
    if(controller!==task)return
    if(code===401||code===403){
      room.value=undefined
      editing.value=concern.value=undefined
      choices.value=[-1,-1]
      replay.clear()
      note.value='当前账号无法访问，请核对本人身份和预约状态。'
    }else if(action==='apply'&&code===409){
      note.value='申请状态已变化，请到校园搭子的「我来讲解」核对。'
      return
    }else{
      note.value=code===409?'预约、检测或答复已更新，请刷新核对。':
        action==='read'?'暂时无法核对，请联网后刷新。':'未能确认操作结果，请先刷新核对记录。'
    }
    blocked.value=true
  }finally{
    clearTimeout(timeout)
    if(controller===task){controller=undefined;busy.value=false}
  }
}
</script>
<template>
  <el-drawer :model-value="visible" size="min(100vw,530px)" append-to-body destroy-on-close
    :title="mentor?'讲解卡与白板':booking?'互助与独立检测':'独立检测与次日复测'"
    :close-on-click-modal="false" :close-on-press-escape="!busy" :show-close="!busy" @close="close">
    <section v-if="visible&&owner&&!hidden" class="lab" data-testid="study-lab" :aria-busy="busy">
      <div class="row">
        <strong>{{booking?topics[topic][0]:'练习版 · 选择主题'}}</strong>
        <button class="link" data-testid="study-refresh" :disabled="busy" @click="request()"><RefreshCw :size="15"/>刷新</button>
      </div>
      <nav v-if="!booking" aria-label="检测主题">
        <button v-for="key in soloTopics" :key="key" :aria-pressed="topic===key" :data-testid="'study-topic-'+key" :disabled="busy" @click="changeTopic(key)">{{topics[key][0]}}</button>
      </nav>
      <p v-if="note||busy" role="status">{{busy?'正在核对…':note}}</p>
      <template v-if="room&&!blocked">
        <StudyCard v-if="booking&&!test&&room.window!=='ended'&&room.topic!=='other'"
          :key="booking+'-'+owner" :booking="booking" :mentor="room.mentor" :owner="owner"/>
        <section v-if="receipt&&(room.window==='open'||room.window==='ended')" class="record" data-testid="study-receipt">
          <div class="row">
            <strong>本次学习记录</strong>
            <button class="link" v-if="room.window==='open'&&!receipt.present" data-testid="study-checkin" :disabled="busy" @click="request('checkin')">本人签到</button>
            <small v-else>{{receipt.present?'本人已签到':'未签到'}}</small>
          </div>
          <p>讲解 · {{receipt.heard?'已听到':receipt.self==='none'?'未反馈':'未听到'}}　自评 · {{receipt.self==='clear'?'想通了':receipt.self==='unsure'?'仍有疑问':'未填写'}}</p>
          <div class="row">
            <small>{{receipt.solved==null?'尚无即测结果':'即测答对 '+receipt.solved+' / 2 题'}}</small>
            <button v-if="!editing" data-testid="study-edit-receipt" :disabled="busy" @click="editReceipt">{{receipt.self==='none'?'填写自评':'修改自评'}}</button>
          </div>
          <template v-if="editing">
            <small>自愿填写。签到、个人感受与答题结果分别记录。</small>
            <template v-if="receipt.canHear">
              <p>你听到或读到讲解了吗？</p>
              <div class="row">
                <button data-testid="study-heard" :disabled="busy" :aria-pressed="editing.heard===true" @click="editing.heard=true">已听到</button>
                <button data-testid="study-not-heard" :disabled="busy" :aria-pressed="editing.heard===false" @click="editing.heard=false">未听到</button>
              </div>
            </template>
            <small v-else>白板上还没有讲解，将记录为未听到。</small>
            <p>你觉得这一步想通了吗？</p>
            <div class="row">
              <button data-testid="study-clear" :disabled="busy" :aria-pressed="editing.self==='clear'" @click="editing.self='clear'">想通了</button>
              <button data-testid="study-unsure" :disabled="busy" :aria-pressed="editing.self==='unsure'" @click="editing.self='unsure'">仍有疑问</button>
            </div>
            <div class="row">
              <button data-testid="study-save-receipt" :disabled="busy||editing.self==='none'||(receipt.canHear&&editing.heard===undefined)" @click="saveReceipt">保存自评</button>
              <button class="link" :disabled="busy" @click="editing=undefined">取消</button>
            </div>
          </template>
        </section>
        <template v-if="booking&&test?.stage!=='ready'">
          <small>{{shanghai(room.starts)}} 起 · 北京时间 · 15 分钟</small>
          <p v-if="room.window==='before'">还没到约定时间。开始后可在白板上互发预设短句。</p>
          <p v-else-if="room.window==='ended'">本次互助已结束，白板可回看。</p>
          <template v-if="mentor">
            <h3><Lightbulb :size="19"/>三步讲解卡</h3>
            <p>等对方想一想，再继续下一步。你看不到对方的检测题和作答。</p>
            <article v-for="(prompt,i) in room.prompts" :key="i" class="card" :data-testid="'study-prompt-'+i">
              <small>第 {{i+1}} 步</small>
              <p>{{prompt}}</p>
              <button v-if="room.window==='open'&&room.options[i]===prompt" :data-testid="'study-say-'+i" :disabled="!canSend" @click="send(i)">发送这条追问</button>
            </article>
          </template>
          <h3><MessageCircle :size="18"/>互助白板</h3>
          <div class="board" role="log" data-testid="study-lines" aria-label="最近的白板记录">
            <small v-if="!board.length">还没有追问或反馈。</small>
            <small v-if="room.lines.length>board.length">最近 {{board.length}} 条记录</small>
            <div v-for="(line,i) in board" :key="i" :class="{mine:(line.side==='mentor')===!!mentor}">
              <small>{{(line.side==='mentor')===!!mentor?'我':mentor?'求助同学':'讲解同学'}} · {{shanghai(line.at)}}</small>
              <p>{{line.text}}</p>
            </div>
          </div>
          <template v-if="!mentor&&room.window==='open'&&!test">
            <p>给讲解同学一个反馈</p>
            <button class="phrase" v-for="(item,i) in room.options" :key="i" :data-testid="'study-say-'+i" :disabled="!canSend" @click="send(i)">{{item}}</button>
            <template v-if="topic!=='other'">
              <p><small>准备好后再开始。进入检测后请独立作答，不再发送白板反馈。</small></p>
              <button class="primary" data-testid="study-finish" :disabled="busy" @click="request('finish')">结束白板，独立试试</button>
            </template>
          </template>
          <p v-if="!mentor&&topic==='other'">目前提供时间判断和文献检索两类检测，本主题暂无对应题目。</p>
        </template>
        <template v-if="!mentor&&test">
          <h3><BookOpenCheck :size="19"/>{{test.round===1?'即时检测':'次日复测'}} · 练习版</h3>
          <p class="notice" v-if="test.stage==='ready'">共两题，一次提交。首次提交后不可修改。{{test.round===1?'提交后 20 至 28 小时内可复测。':'请在复测窗口内提交。'}}关闭页面会清空未提交的选择。</p>
          <div class="notice" v-if="test.stage==='waiting'||test.round===2||test.stage==='missed'">
            <strong>{{test.stage==='missed'?'复测窗口已过，未作答不记错':complete?'次日复测已完成':test.stage==='waiting'?'次日复测尚未开放':'次日复测进行中'}}</strong>
            <p v-if="test.opens&&test.closes">{{exact(test.opens)}} 至 {{exact(test.closes)}}（北京时间）</p>
            <small v-if="test.stage==='waiting'">即测提交后 20 至 28 小时内，从本入口返回作答。</small>
            <p v-if="test.firstScore!=null&&test.round===2">即测首答 {{test.firstScore}} / 2</p>
          </div>
          <div v-if="test.result&&test.stage!=='ready'" data-testid="study-result" class="score">
            <strong>首答正确 {{test.result.score}} / 2</strong>
            <small>只记录本次练习结果，不计入成绩。</small>
          </div>
          <article class="card" v-for="(q,i) in test.questions" :key="test.id+'-'+test.round+'-'+i">
            <small>第 {{i+1}} 题</small>
            <h4>{{q.prompt}}</h4>
            <div v-if="test.stage==='ready'" role="group" :aria-label="'第'+(i+1)+'题选项'">
              <button class="choice" v-for="(option,j) in q.options" :key="j" :aria-pressed="choices[i]===j"
                :data-testid="'study-option-'+i+'-'+j" :disabled="busy" @click="choices[i]=j"><b>{{String.fromCharCode(65+j)}}</b>{{option}}</button>
            </div>
            <template v-else-if="test.result">
              <p>你的首答　{{q.options[test.result.answers[i]]}}</p>
              <p v-if="test.result.answers[i]!==test.result.correct[i]">参考答案　{{q.options[test.result.correct[i]]}}</p>
              <div class="notice">{{test.result.why[i]}}</div>
              <p v-if="complete&&test.changes?.[i]" data-testid="study-change"><strong>这次变在哪里？</strong>{{test.changes[i]}}</p>
              <small v-if="appealFor(i)" :data-testid="'study-appealed-'+i">
                {{reasons[appealFor(i)!.reason]}} · {{states[appealFor(i)!.state]}}
              </small>
              <div v-else-if="concern?.index===i" class="appeal">
                <small>每题可提交一次，仅发送题号和原因。首答保持不变。</small>
                <select aria-label="复核原因" v-model="concern.reason" data-testid="study-reason" :disabled="busy">
                  <option value="" disabled>请选择原因</option>
                  <option v-for="(label,key) in reasons" :key="key" :value="key">{{label}}</option>
                </select>
                <div class="row">
                  <button data-testid="study-submit-appeal" :disabled="busy||!concern.reason" @click="report">确认提交复核</button>
                  <button class="link" :disabled="busy" @click="concern=undefined">取消</button>
                </div>
              </div>
              <button v-else class="link" :data-testid="'study-appeal-'+i" :disabled="busy" @click="concern={id:test.id,round:test.round,index:i,reason:''}">对这道题有疑问？</button>
            </template>
          </article>
          <button class="primary" v-if="test.stage==='ready'" data-testid="study-submit" :disabled="busy||!selectionComplete" @click="answer">提交两题并锁定首答</button>
          <div v-if="test.appeals?.some(a=>a.round!==test?.round)" class="notice">
            <small v-for="a in test.appeals.filter(a=>a.round!==test?.round)" :key="a.round+'-'+a.index">
              即测第 {{a.index+1}} 题 · {{reasons[a.reason]}} · {{states[a.state]}}
            </small>
          </div>
          <StudyHints v-if="test.result&&test.stage!=='ready'" :key="topic" :topic="topic" :labels="topics"/>
          <aside v-if="complete">
            <h3>也想试着讲这一步？</h3>
            <p>试讲完全自愿。申请后，校方可查看你的账号和主题，线下核对试讲后再审核资格。</p>
            <button data-testid="study-apply" :disabled="busy||applied" @click="request('apply')">{{applied?'已提交试讲申请':'自愿申请试讲「'+topics[topic][0]+'」'}}</button>
          </aside>
        </template>
      </template>
    </section>
  </el-drawer>
</template>
<style scoped>
.lab{font-size:15px;color:var(--ink);line-height:1.65;padding:0 2px calc(26px + env(safe-area-inset-bottom));overflow-wrap:anywhere}
.lab button,.row,.lab h3,.lab nav{display:flex;align-items:center;gap:7px}
.row{justify-content:space-between}
.lab button{font:inherit;font-size:14px;line-height:1.55;padding:9px 12px;color:inherit;background:var(--surface);border:1px solid var(--line);border-radius:12px;min-height:42px;text-align:left}
.lab button:enabled:hover,.lab button[aria-pressed=true]{border-color:var(--el-color-primary);color:var(--el-color-primary)}
.lab button[aria-pressed=true]{background:var(--soft);box-shadow:inset 0 0 0 1px var(--el-color-primary)}
.lab .primary,.lab .primary:enabled:hover{width:100%;justify-content:center;background:var(--action);color:#fff;min-height:47px}
.lab .link{border:none;background:transparent;color:var(--el-color-primary)}
.lab button:disabled{opacity:.55;cursor:default}
.lab nav{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));margin:4px 0 18px}
.lab nav button{justify-content:center}
.lab h3{font-size:17px;margin:20px 0 10px}
.lab h3 svg,.lab b{color:var(--el-color-primary)}
.lab h4{white-space:pre-line;font-size:16px;margin:6px 0 13px}
.lab p{margin:8px 0 12px}
.lab small{display:block;font-size:13px;color:var(--muted)}
.notice,.score,.board,.lab aside{border-radius:15px;background:var(--soft);padding:14px;margin:14px 0}
.lab .card{padding:14px;border-radius:15px;border:1px solid var(--line);background:var(--surface);margin:12px 0}
.lab .card p:last-child,.lab .card .notice{margin-bottom:0}
.lab .choice,.lab .phrase{width:100%;margin-top:8px}
.lab .choice b{font-size:15px;min-width:20px}
.lab .score strong{font-size:19px;color:var(--el-color-primary)}
.board p{display:inline-block;text-align:left;background:var(--surface);border-radius:0 12px 12px;padding:9px 12px;margin:4px 0 10px}
.board .mine{text-align:right}
.board .mine p{background:var(--action);color:white;border-radius:12px 0 12px 12px}
.lab aside h3{margin:0}
.record{margin:10px 0 16px;padding:12px 14px;border:1px solid var(--line);border-radius:14px}
.record .row,.appeal .row{flex-wrap:wrap;gap:6px;margin:5px 0}
.record .row button{padding:7px 9px}
.record p{margin:5px 0}
.appeal select{font:inherit;padding:8px;margin:8px 0;width:100%;background:var(--surface);color:inherit;border-radius:10px;border:1px solid var(--line)}
</style>
