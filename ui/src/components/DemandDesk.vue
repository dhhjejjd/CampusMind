<script setup lang="ts">
import {computed,ref,onBeforeUnmount,onDeactivated,watch} from 'vue'
import {useRouter} from 'vue-router'
import {BookOpen, ChevronRight, RefreshCw, UsersRound} from 'lucide-vue-next'
import {useCampus} from '../services/store'
import {sessionHeaders,form} from '../services/http'
import {topics} from './StudyLab.vue'
import {campusInput,campusSeconds,roundRange} from '../services/rounds'
import {shanghai} from '../services/places'

type Topic=keyof typeof topics
type Service={id:number;title:string;place:string;starts:number;reason:string}
type Progress={rid:string;topic:Topic;shared:boolean;solved:boolean;events:Service[]}
type Entry={topic:Topic;title:string;band:string;snapshot:string;events:Service[];draft?:number;blocked:boolean}
type Action='read'|'optin'|'optout'|'solve'|'draft'
const props=defineProps<{rid?:string;topic?:Topic;canSuggest?:boolean}>()
const emit=defineEmits<{resolved:[];suggest:[topic:Topic];navigate:[]}>()
const s=useCampus(), router=useRouter()
const owner=computed(()=>s.user&&!sessionStorage.getItem('zx-grant')&&
  (props.rid?s.role==='student':['club','admin'].includes(s.role))?s.role+'/'+s.user:'')
const suggestions=['boundary','containment','travel','literature'] as const
const visible=ref(false),busy=ref(false),notice=ref(''),loaded=ref(false)
const progress=ref<Progress>(),entries=ref<Entry[]>([]),editing=ref<Entry>()
const confirm=ref<'optin'|'solve'|'draft'>(),start=ref(''),capacity=ref<number|string>(''),place=ref('')
const starts=computed(()=>campusSeconds(start.value))
const venues=computed(()=>s.venues.filter(v=>!v.availability||v.availability==='open'))
const venue=computed(()=>venues.value.find(v=>v.name===place.value))
const limit=computed(()=>Math.min(30,venue.value?.seats??30))
const serverNow=ref(0)
const earliest=computed(()=>campusInput(Math.ceil((serverNow.value+3600)/60)*60))
const latest=computed(()=>campusInput(Math.floor((serverNow.value+7*86400)/60)*60))
const valid=computed(()=>venue.value&&Number.isInteger(capacity.value)&&Number(capacity.value)>=2&&
  Number(capacity.value)<=limit.value&&starts.value>=serverNow.value+3600&&starts.value<=serverNow.value+604800)
const services=computed<Entry[]>(()=>progress.value?[{topic:progress.value.topic,events:progress.value.events,title:topics[progress.value.topic][0],band:'',blocked:false,snapshot:''}]:entries.value)
let task:AbortController|undefined

function back(){
  confirm.value=undefined
  editing.value=undefined
  start.value=place.value=capacity.value=''
}
function close(){
  task?.abort()
  task=undefined
  visible.value=busy.value=loaded.value=false
  back()
  entries.value=[]
  progress.value=undefined
  notice.value=''
}
watch([owner,()=>props.rid],close,{flush:'sync'})
onDeactivated(close)
onBeforeUnmount(close)
function open(){
  visible.value=true
  void run()
}
function propose(topic:Topic){
  if(!props.canSuggest||!props.rid)return
  close()
  emit('suggest',topic)
}
async function jump(id:number){
  if(!owner.value||busy.value)return
  busy.value=true
  const identity=owner.value
  try{
    await s.load(true)
    if(!visible.value||identity!==owner.value)return
    close()
    emit('navigate')
    await router.push('/events?id='+id)
  }catch{notice.value='活动列表暂时无法刷新，请稍后重试。'}
  finally{busy.value=false}
}
function edit(row:Entry){
  back()
  notice.value=''
  serverNow.value=Math.floor((s.synced?s.synced+performance.now():Date.now())/1000)
  editing.value=row
}
async function run(action:Action='read'){
  if(!owner.value||busy.value||!visible.value)return
  if(action==='draft'&&(!valid.value||!editing.value||s.role!=='club'))return
  if(action!=='read'&&action!=='optout'&&confirm.value!==action)return
  const req=task=new AbortController()
  const timeout=window.setTimeout(()=>req.abort(),18000)
  busy.value=true
  notice.value=''
  let refresh=false
  try{
    const headers=await sessionHeaders()
    if(task!==req)return
    if(!owner.value||headers['X-Campus-Grant'])throw 403
    const body=props.rid?{action,rid:props.rid,consent:action==='optin'?1:undefined}:
      action==='draft'?{action,topic:editing.value!.topic,snapshot:editing.value!.snapshot,place:place.value,starts:starts.value,capacity:capacity.value}:{action}
    const r=await fetch('/demand.jsp',{method:'POST',headers,body:form(body),cache:'no-store',signal:req.signal})
    if(!r.ok)throw r.status
    const result=await r.json()
    if(task!==req)return
    back()
    if(props.rid){
      if(result.rid!==props.rid||result.topic!==props.topic)throw 403
      if(result.solved){close();emit('resolved');return}
      progress.value=result
    }else if(action==='draft'){
      if(!result.event)throw Error()
      const row=entries.value.find(v=>v.topic===body.topic)
      if(row){row.draft=result.event;row.blocked=true}
      notice.value='已创建一场草稿。请前往活动中心完善内容、提交审批。'
    }else entries.value=result.items
    loaded.value=true
  }catch(code){
    if(task!==req)return
    back()
    loaded.value=false
    entries.value=[]
    progress.value=undefined
    refresh=code===409&&action!=='read'
    notice.value=code===401||code===403?'本人身份、角色或求助状态已变化，请重新核对。':
      code===400?'请核对主题、时间、场地与人数后刷新。':
      action==='read'?'暂时无法查看进展，请稍后刷新。':'未能确认结果，请刷新核对后再决定是否重试。'
  }finally{
    clearTimeout(timeout)
    if(task===req){task=undefined;busy.value=false}
  }
  if(refresh){
    await run()
    if(loaded.value)notice.value='状态已变化。已重新读取，请核对当前需求、场地和时段。'
  }
}
</script>
<template>
  <el-button type="primary" plain v-if="owner" data-testid="demand-open" :data-topic="topic" @click="open">
    <UsersRound :size="16"/>&nbsp;{{rid?'小班进展':'小班需求'}}
  </el-button>
  <el-drawer :model-value="visible" :title="rid?'小班进展':'小班需求'" size="min(100vw,520px)" append-to-body destroy-on-close
    :close-on-click-modal="false" :close-on-press-escape="!busy" :show-close="!busy" @close="close">
    <section class="demand" data-testid="demand-panel" v-if="visible&&owner" :aria-busy="busy">
      <p v-if="busy||notice" role="status">{{busy?'正在核对…':notice}}</p>
      <template v-if="progress&&confirm">
        <h3>{{progress.topic&&topics[progress.topic][0]}}</h3>
        <template v-if="confirm==='optin'">
          <p>同意后，系统会将你计入这个疑点的有效需求。同一学生只计一次。至少 5 人同意后，社团与校方可看到主题和人数区间，看不到学生名单、原题或对话。</p>
          <p>你可以随时撤回统计授权，求助失效后也会自动停止统计。这不会替你报名。</p>
          <button class="primary" data-testid="demand-confirm" :disabled="busy" @click="run('optin')">同意计入这个主题</button>
        </template>
        <template v-else>
          <p>确认已经会了？这条求助将结束，统计授权同时失效。已有活动报名不受影响。</p>
          <button class="primary" data-testid="demand-confirm" :disabled="busy" @click="run('solve')">确认结束这条求助</button>
        </template>
        <button class="link" data-testid="demand-cancel" :disabled="busy" @click="confirm=undefined">取消</button>
      </template>
      <template v-else-if="editing">
        <h3>{{editing.title}}</h3>
        <p class="intro">已核对未来七天的公开活动，暂未找到匹配场次。可补开一场 60 分钟的共学活动。</p>
        <template v-if="confirm==='draft'">
          <h4>核对草稿</h4>
          <p>{{roundRange(starts,starts+3600)}}（北京时间）</p>
          <p>{{place}} · {{capacity}} 人</p>
          <p>只创建活动草稿。发布前仍需提交审批，关注小班的同学需自行报名。</p>
          <button class="primary" data-testid="demand-confirm" :disabled="busy||!valid" @click="run('draft')">确认创建一场草稿</button>
          <button class="link" :disabled="busy" @click="confirm=undefined">返回修改</button>
        </template>
        <template v-else>
          <label>开始时间（北京时间）
            <input data-testid="demand-start" type="datetime-local" v-model="start" :min="earliest" :max="latest"/>
            <small>至少提前 1 小时，限未来 7 天内。</small>
          </label>
          <label>活动场地
            <select data-testid="demand-place" v-model="place">
              <option value="">{{venues.length?'请选择场地':'暂无开放场地'}}</option>
              <option v-for="v in venues" :key="v.id" :value="v.name">{{v.name}}</option>
            </select>
          </label>
          <label>报名人数上限（2 至 {{limit}} 人）
            <input data-testid="demand-capacity" v-model.number="capacity" type="number" inputmode="numeric" min="2" :max="limit" placeholder="填写名额"/>
          </label>
          <p><small>统计区间代表求助意向。请结合场地和讲解人手确定名额。提交时会重新核对需求和场地。</small></p>
          <button class="primary" data-testid="demand-review" :disabled="busy||!valid" @click="confirm='draft'">核对一场草稿</button>
          <button class="link" :disabled="busy" @click="back">暂不补开</button>
        </template>
      </template>
      <template v-else>
        <div class="row"><strong>{{rid?'我的小班意向':'按疑点查看'}}</strong>
          <button class="link" data-testid="demand-refresh" :disabled="busy" @click="run()"><RefreshCw :size="15"/>刷新</button>
        </div>
        <p v-if="!rid" class="intro">每个疑点至少 5 名学生主动同意后才显示人数区间。已去掉重复、到期和已解决的求助。不同主题的人数不能相加。</p>
        <p v-if="loaded&&!services.length" data-testid="demand-empty">目前没有达到展示门槛的主题。</p>
        <article v-for="row in services" :key="row.topic" :data-testid="'demand-'+row.topic">
          <div class="row"><h3>{{row.title}}</h3><b v-if="row.band">{{row.band}}</b></div>
          <div v-if="progress">
            <template v-if="row.topic!=='other'">
              <p>{{progress.shared?'已同意计入小班统计。撤回授权不会结束求助。':'尚未授权统计。你仍然可以查看公开活动。'}}</p>
              <button v-if="progress.shared" data-testid="demand-optout" :disabled="busy" @click="run('optout')">撤回统计授权</button>
              <button v-else class="primary" data-testid="demand-optin" :disabled="busy" @click="confirm='optin'">参与小班统计</button>
            </template>
            <template v-else>
              <p>「其他」不参与统计。可以另选一个具体疑点，原求助不变。</p>
              <div v-if="canSuggest" class="row">
                <button v-for="k in suggestions" :key="k" :disabled="busy" @click="propose(k)">{{topics[k][0]}}</button>
              </div>
              <small v-else>请先处理已有的私密草稿。</small>
            </template>
          </div>
          <h4><BookOpen :size="16"/>未来七天的公开活动</h4>
          <button v-for="event in row.events" :key="event.id" class="service" data-testid="demand-service" :disabled="busy" @click="jump(event.id)">
            <span><strong>{{event.title}}</strong><small>{{shanghai(event.starts)}} · {{event.place}}</small><small>{{event.reason}}</small></span>
            <ChevronRight :size="17"/>
          </button>
          <p v-if="row.events.length"><small>按标题匹配，最多显示 5 场。请在详情页核对活动内容和余位。</small></p>
          <p v-else>暂未找到匹配的公开场次。</p>
          <template v-if="!rid">
            <button class="primary" v-if="row.draft&&s.role==='club'" data-testid="demand-manage" :disabled="busy" @click="jump(row.draft)">查看筹备进度</button>
            <p v-else-if="row.blocked">已有社团筹备中。</p>
            <button v-else-if="!row.events.length&&s.role==='club'" class="primary" data-testid="demand-plan" :disabled="busy" @click="edit(row)">补开一场共学</button>
          </template>
        </article>
        <div v-if="progress">
          <small>请回本页查看公开活动的最新进展。不会自动报名或发送外部提醒。</small>
          <button class="link" data-testid="demand-solve" :disabled="busy" @click="confirm='solve'">我会了，结束求助</button>
        </div>
      </template>
    </section>
  </el-drawer>
</template>
<style scoped>
.demand{font-size:15px;line-height:1.65;color:var(--ink);overflow-wrap:anywhere;padding:0 1px calc(22px + env(safe-area-inset-bottom))}
.demand .row,.demand button,.demand h4{display:flex;align-items:center;gap:8px}
.row{justify-content:space-between;flex-wrap:wrap}
.demand button,.demand select,.demand input{font:inherit;color:inherit;border-radius:11px;border:1px solid var(--line);background:var(--surface);padding:9px 12px;min-height:42px}
.demand button{font-size:14px;text-align:left}
.demand button:enabled:hover{border-color:var(--el-color-primary)}
.demand button:disabled{opacity:.55;cursor:default}
.demand .primary{background:var(--action);color:#fff;justify-content:center;width:100%}
.demand .link{color:var(--el-color-primary);border:none;background:none;padding:6px 0}
.demand small{display:block;font-size:13px;color:var(--muted)}
.demand b,.demand svg{color:var(--el-color-primary);flex:none}
.demand .service{justify-content:space-between;width:100%;margin-bottom:8px}
.demand article{border-radius:15px;border:1px solid var(--line);padding:15px;margin:12px 0}
.demand .intro,.demand .service{border-radius:14px;background:var(--soft);padding:13px}
.demand p{margin:9px 0 13px}
.demand h3{font-size:17px;margin:0}
.demand h4{font-size:15px;margin:20px 0 8px}
.demand label{display:grid;grid-template-columns:minmax(0,1fr);gap:6px;margin:14px 0;font-size:14px}
.demand input,.demand select{font-size:16px;width:100%;min-width:0}
</style>
