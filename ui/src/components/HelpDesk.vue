<script setup lang="ts">
import { computed, onBeforeUnmount, onDeactivated, ref, watch } from 'vue'
import { BookOpen, ChevronRight, Clock3, Lightbulb, LockKeyhole, MessageCircleQuestion, Sparkles, UsersRound } from 'lucide-vue-next'
import { practiceTopic, topics, requestId } from './StudyLab.vue'
import { exercises, isConcept, type Concept } from '../services/practice'
import Practice from './Practice.vue'
import Dictation from './Dictation.vue'
import ImageReader from './ImageReader.vue'
import HelpReference from './HelpReference.vue'
import PeerDesk from './PeerDesk.vue'
import DemandDesk from './DemandDesk.vue'
import { form, sessionHeaders } from '../services/http'
import { useCampus } from '../services/store'

defineProps<{example?:string}>()
const s=useCampus()
const owner=computed(()=>s.role==='student'&&!sessionStorage.getItem('zx-grant')?s.user:'')
const channels={peer:'找人讲 15 分钟',group:'关注小班进展'}
type Topic=keyof typeof topics
type Channel=keyof typeof channels
type Item={id:string;topic:Topic;channel:Channel;created:number;expires:number}
type Candidate={key:Concept;topic:Topic;label:string;evidence:string}
const searches=['and','or'] as const
const examples:Record<string,string>={
  boundary:'上午 10 点下课，下一节恰好 10 点开始。要不要算重叠？',
  travel:'两节课之间有五分钟，走到另一栋楼要八分钟。能赶到吗？',
  containment:'自习从 8 点到 10 点，班会从 9 点到 9 点半。怎样发现冲突？',
  and:'找资料时，每篇都必须同时提到能源和环境。',
  or:'找资料时，只提到能源或者环境也能入选。'
}
type Diagnosis={clarify?:boolean;mode:'cloud'|'rule'|'manual';question:string;uncertainty:string;candidates:Candidate[];yes:string;no:string}
type Memory={revision:string;now:number;items:{concept:Concept;reviewed:number;due_at:number;stage:number}[]}
const memory=ref<Memory>(),confirmClear=ref(false),exerciseRevision=ref(''),recorded=ref(false)
type Variant={revision?:string;prompt:string;options:string[];answer?:number;why?:string}
const picked=ref<Candidate>(),unsure=ref(false),variant=ref<Variant>(),attempt=ref<number>()
const visible=ref(false), page=ref<'draft'|'review'|'mine'|'memory'>('draft')
const text=ref(''), topic=ref<Topic>(), hint=ref(false), suggestion=ref<Diagnosis>()
const items=ref<Item[]>([]), removal=ref(''), pending=ref<Pick<Item,'id'|'topic'|'channel'>>()
const busy=ref(false), note=ref(''), saved=ref(false)
let controller:AbortController|undefined
let selectionVersion=0

function clearDraft(){
  text.value=''
  choose()
  pending.value=undefined
}
function reset(){
  controller?.abort()
  controller=undefined
  busy.value=false
  saved.value=false
  clearDraft()
  memory.value=undefined
  confirmClear.value=false
  items.value=[]
  removal.value=note.value=''
  visible.value=false
}
onDeactivated(reset)
onBeforeUnmount(reset)
watch(owner,reset,{flush:'sync'})
watch(text,()=>{choose()},{flush:'sync'})

function open(){
  window.dispatchEvent(new Event('zx-stop-mic'))
  window.dispatchEvent(new Event('zx-stop-audio'))
  page.value='draft'
  note.value= saved.value?'已恢复本页草稿。':''
  saved.value=false
  visible.value=true
}
function receiveDraft(author:string,incoming:string){
  if(!owner.value||author!==owner.value||busy.value||visible.value||incoming.length>500)return false
  if(saved.value||text.value.trim()||pending.value||topic.value){
    open()
    note.value='已保留原草稿。新问题仍在对话输入框。'
    return false
  }
  text.value=incoming
  open()
  note.value='尚未发送。可以修改问题，再选择分析方式。'
  return true
}
defineExpose({receiveDraft, showMemory(){ if (!busy.value) {open();openMemory()} }})
function stash(){
  choose(topic.value)
  saved.value=true
  visible.value=false
}

// Only this drawer can read the draft. Never send it through chat, or attach it to a request.
async function call<T>(body:Record<string,unknown>|undefined,done:(data:T)=>void){
  if(!owner.value||busy.value)return
  const task=controller=new AbortController()
  const alarm=window.setTimeout(()=>task.abort(),20000)
  busy.value=true
  note.value=''
  try{
    const headers=await sessionHeaders()
    if(controller!==task||task.signal.aborted)throw Error()
    if(['variant','memory','remember','forget','forgetOne'].includes(String(body?.action)))headers['X-Study-Account']=encodeURIComponent(owner.value)
    const response=await fetch('/study-help.jsp',{
      method:body?'POST':'GET',headers,body:body?form(body):undefined,
      cache:'no-store',signal:task.signal
    })
    if(!response.ok)throw response.status
    const data=await response.json()
    if(controller===task)done(data)
  }catch(code){
    if(controller!==task)return
    note.value=code===401||code===403?'当前身份无法操作，请重新登录学生本人账号。':
      body?.action==='contrast'?'暂时无法对照，请手动选择疑点。':
      body?.action==='variant'?'练习暂时不可用，请稍后重试。':
      ['remember','forget','forgetOne','memory'].includes(String(body?.action))?
        (code===409?'复习记录已变化。请重新打开「复习本」核对后再练。':'未能同步复习本，请联网后再查看。'):
      code===409?'记录已变化或已选了另一种方式。请先核对我的求助，换方式前需撤回原记录。':
      body?'未能确认结果，请先查看我的求助。':'暂时无法读取，请联网后刷新。'
  }finally{
    clearTimeout(alarm)
    if(controller===task){busy.value=false;controller=undefined}
  }
}
function diagnose(cloud:boolean){
  const draft=text.value.trim()
  if(!draft||busy.value)return
  choose()
  const version=selectionVersion
  void call<Diagnosis>({action:'contrast',text:draft,consent:cloud?1:0},data=>{
    if(version!==selectionVersion||text.value.trim()!==draft)return
    if((data.mode==='rule'||data.mode==='cloud'&&cloud)&&data.candidates?.length===2&&data.yes!==data.no&&
        data.candidates.every(c=>isConcept(c.key)&&practiceTopic(c.key)===c.topic&&[data.yes,data.no].includes(c.key))&&
        data.candidates[0].key!==data.candidates[1].key)suggestion.value=data
    else note.value=data.mode==='manual'&&data.question?data.question:'暂时无法判断，请手动选择疑点。'
  })
}
function choose(value?:Topic,retain=false){
  selectionVersion++
  topic.value=value
  hint.value=false
  if(!retain)suggestion.value=undefined
  picked.value=!retain&&isConcept(value)?manualCandidate(value):undefined
  exerciseRevision.value=''
  recorded.value=false
  variant.value=undefined
  unsure.value=false
  attempt.value=undefined
  note.value=''
  if(pending.value?.topic!==value)pending.value=undefined
}
function manualCandidate(key:Concept):Candidate{
  return {key,topic:practiceTopic(key),label:exercises[key].label,evidence:''}
}
function selectSearch(key:typeof searches[number]){
  if(busy.value||topic.value!=='literature')return
  choose('literature')
  picked.value=manualCandidate(key)
}
function select(key?:string){
  if(busy.value)return
  const candidate=suggestion.value?.candidates.find(c=>c.key===key)
  choose(candidate?.topic,true)
  picked.value=candidate
  unsure.value=!candidate
}
function practice(choice?:number){
  const key=picked.value?.key
  if(!key||busy.value)return
  const version=selectionVersion
  void call<Variant>({action:'variant',key,...(choice===undefined?{}:{choice})},data=>{
    if(version!==selectionVersion||key!==picked.value?.key)return
    if(typeof data.prompt!=='string'||!data.prompt.trim()||!Array.isArray(data.options)||data.options.length!==3||
        !data.options.every(o=>typeof o==='string'&&o.trim()))throw Error()
    if(choice!==undefined&&(!variant.value||data.prompt!==variant.value.prompt||
        data.options.some((o,i)=>o!==variant.value?.options[i])||
        ![0,1,2].includes(data.answer??-1)||typeof data.why!=='string'||!data.why.trim()))throw Error()
    if(choice===undefined)exerciseRevision.value=data.revision??''
    variant.value=data
    attempt.value=choice
  })
}
function openMemory(){
  if(busy.value)return
  page.value='memory'
  confirmClear.value=false
  memory.value=undefined
  void call<Memory>({action:'memory'},data=>{memory.value=data})
}
function remember(){
  if(!exerciseRevision.value||recorded.value||!picked.value||attempt.value===undefined)return
  const key=picked.value.key
  void call<Memory>({action:'remember',key,choice:attempt.value,revision:exerciseRevision.value},data=>{
    memory.value=data
    recorded.value=true
    note.value='已保存到复习本。'
  })
}
function forgetOne(key:Concept){
  if(busy.value||!memory.value)return
  void call<Memory>({action:'forgetOne',key,revision:memory.value.revision},data=>{
    memory.value=data
    confirmClear.value=false
    note.value='已移除该知识点，其他复习安排不变。'
  })
}
function forget(){
  if(!confirmClear.value||!memory.value)return
  void call<Memory>({action:'forget',revision:memory.value.revision},data=>{
    memory.value=data
    confirmClear.value=false
    choose()
    note.value='已清空账号复习本。'
  })
}
function revisit(key:Concept){
  if(busy.value||!isConcept(key))return
  choose(practiceTopic(key))
  picked.value=manualCandidate(key)
  page.value='draft'
  practice()
}
function review(channel:Channel){
  if(!topic.value||busy.value)return
  if(pending.value?.channel!==channel||pending.value.topic!==topic.value){
    pending.value={id:requestId(),topic:topic.value,channel}
  }
  note.value=''
  page.value='review'
}
function mine(message=''){
  page.value='mine'
  removal.value=''
  items.value=[]
  void call<{items:Item[]}>(undefined,data=>{
    items.value=data.items
    note.value=message
  })
}
function prepareGroup(value:Topic){
  if(text.value||topic.value||busy.value)return
  choose(value)
  page.value='draft'
  note.value='已选「'+topics[value][0]+'」。可以改选，原求助不变。请自行选择是否登记。'
}
async function submit(){
  if(!pending.value||page.value!=='review'||busy.value)return
  let confirmed=false
  await call<Item>({action:'request',...pending.value,consent:1},()=>{
    confirmed=true
    clearDraft()
  })
  if(confirmed&&visible.value)mine('已登记。同一疑点只保留一条有效求助。')
}
function withdraw(id:string){
  if(removal.value!==id||busy.value)return
  void call<{ok:boolean}>({action:'withdraw',id},data=>{
    if(!data.ok)throw Error()
    items.value=items.value.filter(item=>item.id!==id)
    if(pending.value?.id===id)pending.value=undefined
    removal.value=''
    note.value='已撤回求助。'
  })
}
function expires(seconds:number){
  return new Date(seconds*1000).toLocaleString('zh-CN',{timeZone:'Asia/Shanghai',month:'numeric',day:'numeric',hour:'2-digit',minute:'2-digit',hour12:false})
}
</script>
<template>
  <button type="button" v-if="owner" data-testid="help-open" class="help-entry" @click="open">
    <MessageCircleQuestion :size="17"/>哪一步没想通<span v-if="saved"> · 草稿</span>
  </button>
  <el-drawer title="哪一步没想通" size="min(100vw, 510px)" v-model="visible" append-to-body destroy-on-close
    :close-on-click-modal="false" :close-on-press-escape="!busy" :show-close="!busy" @close="!saved&&reset()">
    <section v-if="visible" class="desk" data-testid="help-desk" :aria-busy="busy">
      <nav>
        <button :aria-pressed="page==='draft'||page==='review'" :disabled="busy" @click="page='draft';note=''">私密草稿</button>
        <button :aria-pressed="page==='mine'" data-testid="help-mine" :disabled="busy" @click="mine()">我的求助</button>
        <button :aria-pressed="page==='memory'" data-testid="memory-open" :disabled="busy" @click="openMemory">复习本</button>
      </nav>
      <template v-if="page==='memory'">
        <div class="row"><h3>我的复习本</h3><button class="link" :disabled="busy" @click="openMemory">刷新</button></div>
        <small>同一账号可跨设备查看。仅记录主动保存的知识点、复习阶段和时间，不保存题干或答案。时间为北京时间。</small>
        <p role="status">{{busy?'正在同步…':note}}</p>
        <template v-if="memory">
          <p v-if="!memory.items.length">还没有记录。在私密草稿中练一题，再选择「加入复习本」。</p>
          <template v-else>
            <p>按建议复习时间排序。答错后 10 分钟重练，到期答对后间隔逐步延长，最长 30 天。提前答对不延后计划。</p>
            <article v-for="item in memory.items" :key="item.concept">
              <strong>{{exercises[item.concept].label}}</strong>
              <p>{{item.stage===0?'需要再巩固':'已通过第 '+item.stage+' 轮'}} · 上次练习 {{expires(item.reviewed)}}</p>
              <p>{{item.due_at<=memory.now?'已到复习时间':'建议复习'}} · {{expires(item.due_at)}}</p>
              <button :disabled="busy" @click="revisit(item.concept)">再练一遍</button>
              <button :disabled="busy" @click="forgetOne(item.concept)">移除该知识点</button>
            </article>
            <button v-if="!confirmClear" :disabled="busy" @click="confirmClear=true">清空复习本</button>
            <aside v-else>
              <p>清空后所有设备上的账号复习记录都将删除，无法恢复。本机单独保存的练习不受影响。</p>
              <button :disabled="busy" @click="forget">确认清空</button>
              <button :disabled="busy" @click="confirmClear=false">取消</button>
            </aside>
          </template>
        </template>
      </template>
      <template v-else-if="page==='draft'">
        <p class="muted"><LockKeyhole :size="15"/> 独立于小知会话。可以直接选疑点，也可以先写下问题。</p>
        <HelpReference v-if="owner" :key="owner" :owner="owner"/>
        <div class="editor">
          <textarea v-model="text" data-testid="help-text" maxlength="500" rows="3" :disabled="busy"
            autocomplete="off" spellcheck="false" aria-label="我的疑问" placeholder="例如，14 点到 15 点上课，15 点值班，这两段时间算冲突吗？"/>
          <div class="row">
            <button v-if="example&&!text" class="link" :disabled="busy" @click="text=example"><BookOpen :size="15"/>带入练习题干</button>
            <ImageReader v-if="!busy" v-model="text" :limit="500"/>
            <small>{{text.length}} / 500</small>
          </div>
        </div>
        <Dictation v-model="text" :limit="500" :disabled="busy"/>
        <div class="consent">
          <small>站内分析不发送到云端。选择云端补充时，可能发送本次问题框里的文字，请先去掉个人信息。</small>
          <div class="row">
            <button data-testid="help-rule" :disabled="!text.trim()||busy" @click="diagnose(false)">先在站内分析</button>
            <button data-testid="help-analyze" :disabled="!text.trim()||busy" @click="diagnose(true)"><Sparkles :size="16"/>这次允许云端补充</button>
          </div>
        </div>
        <aside v-if="suggestion" data-testid="help-contrast" aria-live="polite">
          <strong>{{suggestion.clarify?'需要你确认一下':'两种可能'}} · {{suggestion.mode==='rule'?'站内规则':'云端建议'}}</strong>
          <p v-if="suggestion.uncertainty">{{suggestion.uncertainty}}</p>
          <p><strong>{{suggestion.question}}</strong></p>
          <p v-if="unsure">换个例子，哪件事更像你遇到的问题？</p>
          <div class="pair" :class="{expanded:unsure}">
            <button v-for="c in suggestion.candidates" :key="c.key" :data-testid="'help-candidate-'+c.key"
                :aria-pressed="picked?.key===c.key" :disabled="busy" @click="select(c.key)">
              <strong>{{c.label}}</strong>
              <span v-if="unsure">{{examples[c.key]}}</span>
              <small v-else-if="c.evidence&&text.includes(c.evidence)">“{{c.evidence}}”</small>
            </button>
          </div>
          <div class="row probe">
            <button data-testid="help-yes" :disabled="busy" @click="select(suggestion.yes)">是</button>
            <button data-testid="help-no" :disabled="busy" @click="select(suggestion.no)">否</button>
            <button data-testid="help-unsure" :disabled="busy" :aria-pressed="unsure" @click="select()">不确定</button>
          </div>
          <p v-if="unsure" data-testid="help-examples">例子只用来区分疑点。你还没有登记求助。</p>
          <p v-else-if="picked" data-testid="help-picked">已选「{{picked.label}}」，可随时改选。</p>
          <button class="link" data-testid="help-reject" :disabled="busy" @click="choose()">{{picked?'改选其他疑点':'都不是，我自己选'}}</button>
        </aside>
        <template v-if="!suggestion||!picked">
          <h3>{{suggestion?'或改选其他疑点':'哪一项最接近你的问题？'}}</h3>
          <div class="choices">
            <button v-for="(info,key) in topics" :key="key" :data-testid="'help-topic-'+key"
              :aria-pressed="topic===key" :disabled="busy" @click="choose(key)">
              <strong>{{info[0]}}</strong><small>{{info[1]}}</small>
            </button>
          </div>
        </template>
        <div v-if="topic==='literature'&&!suggestion" class="search-choice">
          <strong>想练哪一种检索？</strong>
          <div class="row" role="group" aria-label="检索练习">
            <button v-for="key in searches" :key="key" :data-testid="'help-search-'+key" :aria-pressed="picked?.key===key"
              :disabled="busy" @click="selectSearch(key)">{{exercises[key].label}}</button>
          </div>
          <small>也可以跳过练习，直接求助。</small>
        </div>
        <section v-if="picked" class="practice-choice" aria-label="自主练习">
          <button v-if="!variant" class="primary option" data-testid="help-practice" :disabled="busy" @click="practice()">练一题 · {{exercises[picked.key].label}}</button>
          <div v-if="variant" class="variant" data-testid="help-variant">
            <p>{{variant.prompt}}</p>
            <button v-for="(option,i) in variant.options" :key="i" :data-testid="'help-option-'+i"
              :aria-pressed="attempt===i" :disabled="busy||attempt!==undefined" @click="practice(i)">{{option}}</button>
            <p v-if="attempt!==undefined&&variant.answer!==undefined" role="status" data-testid="help-explanation">
              <strong>{{attempt===variant.answer?'答对了':'再想想'}} · {{variant.options[variant.answer]}}</strong><br>{{variant.why}}
            </p>
            <div v-if="attempt!==undefined&&exerciseRevision">
              <small>可将知识点、复习阶段和时间保存到本人账号，跨设备复习，随时可清空。</small>
              <button v-if="!recorded" data-testid="memory-save" :disabled="busy" @click="remember">加入复习本</button>
              <button v-else :disabled="busy" @click="openMemory">查看复习计划</button>
            </div>
          </div>
        </section>
        <Practice v-if="owner" :key="owner" :owner="owner" :concept="attempt!==undefined?picked?.key:undefined"/>
        <p v-if="note" role="status">{{note}}</p>
        <template v-if="topic">
          <h3>想怎么解决？</h3>
          <button class="option" data-testid="help-hint" :aria-expanded="hint" @click="hint=!hint"><Lightbulb :size="18"/>给我一点提示<small>仅本页</small></button>
          <aside v-if="hint" role="status">
            <div class="axis" v-if="topic==='boundary'" aria-label="上课到十五点结束，值班从十五点开始"><span>14:00 上课 ○</span><b>15:00</b><span>● 值班 16:00</span></div>
            {{topics[topic][2]}}
          </aside>
          <button class="option" v-for="(name,channel) in channels" :key="channel" :data-testid="'help-'+channel" @click="review(channel)">
            <component :is="channel==='peer'?Clock3:UsersRound" :size="18"/>{{name}}<ChevronRight :size="16"/>
          </button>
        </template>
        <footer>
          <div class="row">
            <button :disabled="busy||(!text&&!topic)" @click="stash">暂存本页</button>
            <button class="link" :disabled="busy" data-testid="help-cancel" @click="reset">取消并清空</button>
          </div>
          <small>暂存仅在当前页面有效。刷新或退出后清空，联网后需自行提交。</small>
        </footer>
      </template>
      <template v-else-if="page==='review'&&pending">
        <h3>确认私密求助</h3>
        <aside>
          <b>{{topics[pending.topic][0]}}</b>
          <p>{{channels[pending.channel]}}</p>
          <p v-if="picked" data-testid="help-review-local">本页选择了「{{picked.label}}」。登记不发送细分说明。另行同意的本机复习可在草稿页删除。</p>
          <small>仅登记本人的疑点类别和所选方式，不附上原题、答案或对话。有效期 7 天，可提前撤回。</small>
        </aside>
        <p>{{pending.channel==='peer'?'登记后可选择同主题的线上时段，需你再次确认才会预约。':'登记后可在本页查看匹配的公开活动。参与小班统计需要另行同意。'}}同一疑点只登记一次，重复提交不延长有效期。</p>
        <p role="status" v-if="note">{{note}}</p>
        <div class="row">
          <button class="primary" data-testid="help-confirm" :disabled="busy" @click="submit">{{busy?'正在确认…':'同意并确认求助'}}</button>
          <button :disabled="busy" data-testid="help-cancel" @click="page='draft';note=''">取消，返回草稿</button>
        </div>
      </template>
      <div v-else data-testid="help-items">
        <div class="row"><h3>有效求助</h3><button class="link" :disabled="busy" @click="mine()">刷新</button></div>
        <PeerDesk/>
        <p role="status">{{busy?'正在核对…':note}}</p>
        <p v-if="!busy&&!note&&!items.length">暂无有效求助。</p>
        <article v-for="item in items" :key="item.id">
          <strong>{{topics[item.topic][0]}} · {{channels[item.channel]}}</strong>
          <p>意向已登记 · {{expires(item.expires)}} 到期（北京时间）</p>
          <DemandDesk v-if="item.channel==='group'&&removal!==item.id" :rid="item.id" :topic="item.topic" :can-suggest="!text&&!topic"
            @resolved="mine('已标为我会了，这条求助和统计授权已结束。')" @suggest="prepareGroup" @navigate="reset"/>
          <div class="row" v-if="removal===item.id">
            <small v-if="item.channel==='group'">撤回会同时结束这条求助的统计授权，不影响已有报名。</small>
            <small v-if="item.channel==='peer'">撤回会同时取消这条求助下尚未结束的暂留和已确认预约。</small>
            <button data-testid="help-withdraw-confirm" :disabled="busy" @click="withdraw(item.id)">确认撤回</button>
            <button class="link" :disabled="busy" @click="removal=''">保留求助</button>
          </div>
          <button v-else data-testid="help-withdraw" :disabled="busy" @click="removal=item.id;note=''">撤回求助</button>
        </article>
        <small>仅显示本人的有效求助。可在「15 分钟互助」中核对预约。小班进展请回到本页查看，不另发通知。</small>
      </div>
    </section>
  </el-drawer>
</template>
<style scoped>
.help-entry,.desk button{display:inline-flex;align-items:center;justify-content:center;gap:6px;border-radius:10px;border:1px solid var(--line);padding:8px 12px;min-height:44px;background:var(--surface);color:var(--ink);font:inherit;font-size:14px;line-height:1.45;cursor:pointer}
.help-entry{min-height:44px;padding:5px 10px;font-weight:600;color:var(--el-color-primary);background:var(--soft)}
.desk{color:var(--ink);font-size:15px;line-height:1.65;overflow-wrap:anywhere;padding-bottom:calc(22px + env(safe-area-inset-bottom))}
.desk nav,.row{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
.desk nav{border-radius:12px;background:var(--soft);padding:4px}
.desk nav button{flex:1;border:none;background:transparent}
.desk nav button[aria-pressed=true]{background:var(--surface);color:var(--el-color-primary);font-weight:700;box-shadow:0 1px 4px #14294216}
.desk small,.muted{font-size:13px;color:var(--muted)}
.desk svg{vertical-align:middle;color:var(--el-color-primary);flex:none}
.desk p{margin:10px 0}
.desk h3{font-size:16px;margin:18px 0 10px}
.desk .editor{border-radius:14px;border:1px solid var(--line);background:var(--surface);padding:12px 12px 4px}
.editor:focus-within{outline:2px solid var(--el-color-primary)}
.editor textarea{display:block;border:none;outline:none;resize:vertical;font:inherit;color:inherit;font-size:16px;width:100%;background:transparent;padding:0}
.desk .link{color:var(--el-color-primary);background:none;border:none;padding:5px}
.desk button:disabled{opacity:.6;cursor:default}
.desk button:enabled:hover,.choices button[aria-pressed=true]{border-color:var(--el-color-primary);color:var(--el-color-primary)}
.choices{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px}
.choices button{align-items:flex-start;text-align:left;flex-direction:column;gap:2px;min-height:62px}
.choices button:last-child{grid-column:1/-1;flex-direction:row;align-items:center;min-height:44px;justify-content:flex-start;gap:12px}
.choices button[aria-pressed=true]{box-shadow:inset 0 0 0 1px var(--el-color-primary);background:var(--soft)}
.desk .primary,.desk .primary:enabled:hover{color:white;background:var(--action);border-color:var(--action)}
.desk .option{display:flex;width:100%;justify-content:flex-start;margin:7px 0;gap:10px;min-height:46px}
.option>:last-child,.editor small,.row h3+button{margin-left:auto}
.consent .row{margin-top:6px}
.consent .row button{flex:1 1 146px;padding:8px}
.pair{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px}
.pair.expanded{grid-template-columns:1fr}
.pair button span{font-size:14px;line-height:1.6;color:var(--ink)}
.search-choice,.practice-choice{margin:14px 0}
.search-choice button{flex:1;min-height:46px}
.search-choice button[aria-pressed=true]{color:var(--el-color-primary);border-color:currentColor;background:var(--soft)}
.practice-choice .primary{justify-content:center}
.probe{margin-top:10px}
.probe button{flex:1;min-width:68px}
.pair button,.variant button{flex-direction:column;align-items:flex-start;overflow-wrap:anywhere;text-align:left}
.variant button[aria-pressed=true],.desk aside button[aria-pressed=true]{border-color:var(--el-color-primary);box-shadow:inset 0 0 0 1px var(--el-color-primary);color:var(--el-color-primary)}
.variant button{width:100%;margin-bottom:5px}
.variant button:disabled{opacity:1}
.desk aside,.desk article{padding:14px;border-radius:14px;background:var(--soft);margin:12px 0}
.axis{display:flex;text-align:center;align-items:center;gap:4px;margin:4px 0 12px;font-size:13px}
.axis span{flex:1;color:white;background:var(--action);border-radius:8px 0 0 8px;padding:6px 2px}
.axis span:last-child{border-radius:0 8px 8px 0;background:#4256a1}
.desk footer{margin-top:18px;border-top:1px solid var(--line);padding-top:14px}
.desk footer small{display:block;margin-top:8px}
</style>
