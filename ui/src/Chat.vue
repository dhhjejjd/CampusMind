<script setup lang="ts">
import { displayCopy } from "./campusProfile"
import {command as appCommand} from './applications'
import PlanCoach from './PlanCoach.vue'
import {readScenario} from './planCoach'
import AssistantAlerts from './AssistantAlerts.vue'
const alertsPanel=ref<InstanceType<typeof AssistantAlerts>>()
import ChatMarkdown from './ChatMarkdown.vue'
import ActionCards from './ActionCards.vue'
import { normalizedCards, type ActionCard, type AgentAction } from './actionCards'
import {closeRoad,midpoint,type BlockedSegment} from './transfers'
import TransferReview from './TransferReview.vue'
import type {Stop,Strategy} from './journey'
import CalendarImport from './CalendarImport.vue'
import type { CalendarSlot } from './calendarImport'
import {parsePreciseIntent,type PreciseIntent} from './preciseIntent'
import {restoreCalendar,writeCalendar} from './calendarMemory'
import ImageReader from './ImageReader.vue'
import HelpDesk from './HelpDesk.vue'
import {helpHandoff} from './helpHandoff216'
const helpDesk=ref<InstanceType<typeof HelpDesk>>()
import Dictation from './Dictation.vue'
import {useSpeech} from './speech'
import { nextTick, ref, shallowRef, computed, onActivated, onDeactivated, watch } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { ElMessage,ElMessageBox } from 'element-plus'
import { useCampus } from './store'
import { frames, form, http, download } from './http'
import ReviewTask from './ReviewTask.vue'
const reviewTask=ref<InstanceType<typeof ReviewTask>>()
import WorkEvidence from './WorkEvidence.vue'
import WorkQueue from './WorkQueue.vue'
import Graph from './Graph.vue'
import { localPatch } from './planPatch'
import {assess,changes,type PlanSnapshot,type Duty,type SavedStop} from './planReview'
import {resumeJourney,initial,merge,explicit,manualBlock,days,meterLookup,wantsPlan,candidates,type Constraints,type BusySlot} from './agentJourney'
import {shanghai,themes} from './places'
import { decideInference, isOnline, requiresLocalOnly } from './edgeRoute'
function draftSource(){
 const excerpt=String(sources.value?.text||'').trim().replace(/\s+/g,' ').slice(0,154)
 if(!excerpt||!props.todo?.('新建待办'+excerpt)){ElMessage.info('请先处理正在编辑的待办');return}
 sources.value=null
}
const props=defineProps<{todo?:(text:string)=>boolean}>()
const s = useCampus(),
  router = useRouter(),
  route = useRoute(),
  mode = ref('regular'),
  scope = ref('personal'),
  workflow = ref(false),
  graph = ref(false),
  q = ref(''),
  busy = ref(false),
  status = ref(''),
  draft = ref(''),
  messages = ref<any[]>([]),
  hits = ref<string[]>([]),
  question = ref(''),
  sources = ref<any>(),
  threads = ref<any[]>([]),
  tid = ref(''),
  revision = ref(0)
const voicePanel=ref(false)
const voiceOwner=computed(()=>s.user&&s.role?JSON.stringify([s.user,s.role,sessionStorage.getItem('zx-grant')||'']):'')
const voice=useSpeech(voiceOwner)
const {current:reading,speak,stop:stopReading,auto,paused,available,rate}=voice
watch([mode,scope,tid,graph,()=>route.fullPath],()=>{voicePanel.value=false;stopReading()},{flush:'sync'})
function sampleVoice(){
 voice.girl()
 speak('你好，我是小知。今天下午三点，我们在图书馆见。',-2)
}
const showGuide=ref(localStorage.getItem('zx-guide')!=='off')
function toggleGuide(){
 showGuide.value=!showGuide.value
 localStorage.setItem('zx-guide',showGuide.value?'on':'off')
 document.documentElement.classList.toggle('no-guide',!showGuide.value)
}
const staffMode=computed(()=>s.role!=='student')
const chatApi=computed(()=>staffMode.value?'/api/agent/chat/stream':'/student-chat.jsp')
const guides:Record<string,string[]> = {
 club:['社团筹备','我有多少草稿和退回事项？','帮我拟一份活动筹备清单','帮我把草稿送交校方审核'],
 gate:['现场签到','现在有几场可以核验？','学生的票码过期了怎么办？'],
 admin:['校方审核','待审核中有几场即将开始？','帮我整理审核注意事项','帮我批准并发布一份待审申请'],
 system:['系统运维','当前节点内存和主库连接如何？','如何判断是否需要排查内存？'],
 auditor:['审计复核','近24小时有多少审计记录？','如何制定抽样复核计划？']
}
const roleGuide=computed(()=>guides[s.role]||['工作助手','我可以查询什么？'])
const pinKey=computed(()=>'zx:pins:'+s.user+(staffMode.value?':'+s.role:''))
const pins=ref<string[]>([])
watch(pinKey,key=>{try{const ids=JSON.parse(localStorage.getItem(key)||'[]');pins.value=Array.isArray(ids)?ids:[]}catch{pins.value=[]}},{immediate:true})
const recentThreads=computed(()=>[...threads.value].sort((a,b)=>Number(pins.value.includes(b.id))-Number(pins.value.includes(a.id))))
function pinThread(){
 const next=pins.value.includes(tid.value)?pins.value.filter(t=>t!==tid.value):[...pins.value,tid.value]
 try{localStorage.setItem(pinKey.value,JSON.stringify(next));pins.value=next}catch{ElMessage.error('无法保存本机偏好')}
}
async function copyReply(text:string){
 try{await navigator.clipboard.writeText(text);ElMessage.success('已复制回答')}catch{ElMessage.warning('请手动选中回答复制')}
}
function inputKey(e:KeyboardEvent){
 if(e.isComposing||e.key!=='Enter'||e.shiftKey)return
 e.preventDefault()
 if(!e.repeat)send()
}
const choices = computed(() => [
  { v:'regular', n:s.role==='student'?'问校园':'小知对话' },
  ...(['club','admin','gate'].includes(s.role)?[{v:'work',n:'快捷查询'}]:[]),
  { v: 'rag', n: '查文档' },
  { v: 'local', n: '找关联' },
  { v: 'global', n: '归纳主题' },
  { v: 'hybrid', n: '综合问答' },
])
let ctrl: AbortController | undefined,
  sequence = 0
const acting = ref(false),
  loading = ref(false)
const states: Record<string, string> = {
  booked: '已确认正式席位',
  expired: '已过期，请重新核对',
  changed: '场次已变更',
  dismissed: '已放弃申请',
  superseded: '已被后续报名请求替代，未办理',
  already: '已有报名记录',
  conflict: '行程冲突',
  full: '已满，未加入候补',
}
const focusId=ref(0)
const at=ref(0)
let tick=0
function syncClock(){at.value=Math.floor((s.synced+performance.now())/1000)}
const target=computed(()=>s.catalog.find(e=>e.id===focusId.value&&e.phase==='live'&&e.ends>at.value))
const seats=computed(()=>target.value?Math.max(0,target.value.capacity-Number(target.value.booked)-Number(target.value.offered||0)):0)
const mySeat=computed(()=>s.tickets.find(t=>t.event_id===focusId.value))
const overlaps=computed(()=>{
 const e=target.value
 if(!e)return []
 return s.events.filter(o=>o.id!==e.id&&o.phase==='live'&&o.starts<e.ends&&e.starts<o.ends&&s.tickets.some(t=>t.event_id===o.id&&(['booked','in'].includes(t.state)||(t.state==='offered'&&t.expires>at.value))))
})
const threadKey=()=> 'zx:event-thread:'+s.user+':'+focusId.value
const quick=ref('')
const factAnswer=computed(()=>{
 const e=target.value
 if(!e||!quick.value)return ''
 switch(quick.value){
 case '地点':return [e.place,e.floor_no?e.floor_no+' 楼':'',e.room_name].filter(Boolean).join(' · ')
 case '时间':return shanghai(e.starts)+' 至 '+shanghai(e.ends)+'（北京时间）'
 case '截止':return '报名截止 '+shanghai(e.deadline)+'（北京时间）'
 case '余位':return '容量 '+e.capacity+' 人，已确认 '+e.booked+' 人，预留 '+Number(e.offered||0)+' 席，剩余 '+seats.value+' 席。'
 default:return overlaps.value.length?'有时间重叠：'+overlaps.value.map(x=>x.title+' · '+shanghai(x.starts)).join('、'):'与已报名和有效预留的活动时间无冲突。'
 }
})
// UUIDv8: event id + namespace + 74 random bits. Only match the authenticated owner's thread list.
function eventPrefix(id:number){
 return Number.isInteger(id)&&id>0&&id<=0xffffffff?id.toString(16).padStart(8,'0')+'-7ac1-8':''
}
function eventThread(){
 const uuid=crypto.randomUUID(),prefix=eventPrefix(focusId.value)
 return prefix?prefix+uuid.slice(prefix.length):uuid
}
const separate=ref(false)
const linked=computed(()=>threads.value.filter(t=>eventPrefix(focusId.value)&&t.id.startsWith(eventPrefix(focusId.value))&&Number(t.revision)>0))
function resumeEvent(id:string){
 if(q.value.trim()||!linked.value.some(t=>t.id===id))return
 separate.value=false
 tid.value=id
 messages.value=[]
 revision.value=0
 quick.value=''
 try{sessionStorage.removeItem(threadKey())}catch{}
 history()
}
function newEventChat(){separate.value=true;tid.value=eventThread();messages.value=[];revision.value=0;quick.value='';status.value='';try{sessionStorage.setItem(threadKey(),'new')}catch{}}
async function answerEvent(kind:string){
 const announce=voice.begin()
 quick.value=kind
 try{await s.load(true);if(quick.value===kind&&factAnswer.value)announce(factAnswer.value)}
 catch{ElMessage.warning('暂时无法核对最新场次信息')}
}
function localQuestion(input:string){
 const plain=input.replace(/[？?。！!， ]/g,'').replace(/^(请问|那|这场活动|这场|这个活动|活动|它)/,'')
 for(const [kind,pattern] of [
 ['地点',/^(在哪儿?|在哪里|地点|地址|在哪举行|在哪举办|在哪个教室)$/],
 ['时间',/^(时间|什么时候|什么时候开始|几点|几点开始|几点结束|什么时候结束)$/],
 ['截止',/^(报名截止|报名什么时候截止|什么时候截止|几点截止)$/],
 ['余位',/^(余位|还剩几席|还有名额吗|还有余位吗|还剩多少名额|还有多少名额)$/],
 ['冲突',/^(冲突|有冲突吗|时间冲突吗|和我的行程冲突吗)$/]
 ] as const)if(pattern.test(plain.replace(/呢$/,'')))return kind
 return ''
}
function unpinContext(){
 quick.value=''
 focusId.value=0
 if(route.path==='/chat'&&route.query.event)router.replace('/chat')
}
function fresh() {
  forgetFilter()
  unpinContext()
  sequence++
  tid.value = crypto.randomUUID()
  revision.value = 0
  messages.value = []
  status.value = ''
  q.value = ''
}
function askQuick(value: string) {
  if (q.value.trim()) return ElMessage.warning('请先发送或清空草稿')
  q.value = value
  send()
}
function preview(id: number) {
  if (q.value.trim()) return ElMessage.warning('请先发送或清空草稿')
  q.value = '帮我报名 #' + id
  send()
}
function eventCalendar(id: number) {
  const event = s.events.find((row) => row.id === id && row.phase === 'live')
  if (!event) return ElMessage.warning('活动已变化，请重新核对')
  const stamp = (value: number) =>
    new Date(value * 1000).toISOString().replace(/[-:]/g, '').replace(/\.\d{3}/, '')
  const esc = (value: string) => value.replace(/\\/g, '\\\\').replace(/\r?\n/g, '\\n').replace(/[,;]/g, '\\$&')
  download(
    new Blob([
      [
        'BEGIN:VCALENDAR',
        'VERSION:2.0',
        'PRODID:-//CampusMind//Daily Copilot//ZH',
        'BEGIN:VEVENT',
        `UID:event-${event.id}@${location.host}`,
        `DTSTAMP:${stamp(Date.now() / 1000)}`,
        `DTSTART:${stamp(event.starts)}`,
        `DTEND:${stamp(event.ends)}`,
        `SUMMARY:${esc(event.title)}`,
        `LOCATION:${esc(event.place)}`,
        'END:VEVENT',
        'END:VCALENDAR',
        '',
      ].join('\r\n'),
    ], { type: 'text/calendar;charset=utf-8' }),
    `活动-${event.id}.ics`,
  )
  ElMessage.success('日历文件已生成，请在系统日历中确认导入')
}
function runActionCard(card: ActionCard, action: AgentAction) {
  if (action.type === 'openEvent' || action.type === 'reviewSchedule' || action.type === 'openKnowledge') {
    router.push(action.target)
    return
  }
  if (action.type === 'openGraph') {
    graph.value = true
    router.replace({ path: '/chat', query: { graph: '1', event: action.target.split('event=')[1] || '' } })
    return
  }
  if (action.type === 'addToCalendar') {
    const id = Number(action.target.replace(/^event:/, ''))
    if (Number.isInteger(id) && id > 0) eventCalendar(id)
    return
  }
  if (action.type === 'reviewBooking') {
    const id = Number(action.target.replace(/^event:/, ''))
    if (Number.isInteger(id) && id > 0) preview(id)
  }
}
function defaultRouteOrigin(dest: string) {
  const now = at.value || Math.floor((s.synced + performance.now()) / 1000)
  const upcoming = s.tickets
    .filter((t) => ['booked', 'in'].includes(t.state))
    .map((t) => s.events.find((e) => e.id === t.event_id))
    .filter((e): e is NonNullable<typeof e> => !!e && e.phase === 'live' && e.ends > now && !!e.place && e.place !== dest)
    .sort((a, b) => a.starts - b.starts)[0]
  if (upcoming?.place) return upcoming.place
  return dest === '南门' ? '北门' : '南门'
}
function openVenueRoute3D(dest: string, explicitFrom?: unknown) {
  if (!dest) return
  const candidate = typeof explicitFrom === 'string' ? explicitFrom.trim() : ''
  const from = candidate && candidate !== dest ? candidate : defaultRouteOrigin(dest)
  router.push({ path: '/map', query: { view: '3d', venue: dest, from, dest, tour: '1' } })
}
async function decide(turn: any, dismiss: boolean) {
  if (
    acting.value ||
    busy.value ||
    loading.value ||
    turn.booking.status !== 'pending'
  )
    return
  acting.value = true
  try {
    const r = await http.post(
      dismiss ? '/api/chatDismiss' : '/api/chatJoin',
      form({ thread: tid.value, seq: turn.seq, id: turn.booking.event }),
    )
    turn.booking = r.data
    if (r.data.status === 'booked') {
      ElMessage.success('正式席位已确认')
      await s.load(true)
    } else if (!dismiss) {
      ElMessage.warning(states[r.data.status] || '请核对最新报名记录')
    }
  } catch {
    status.value = '请核对最新报名记录'
    await history()
  } finally {
    acting.value = false
  }
}
const cloud=ref<{provider:string,model:string,configured:boolean,lastSuccess:number}>()
const cloudConsent=ref(false)
const checkingCloud=ref(false)
async function refreshCloud(){
 if(checkingCloud.value)return
 checkingCloud.value=true
 try{
   const r=await http.get(chatApi.value+'?cloud=status')
   cloud.value=r.data
   if(!r.data.configured)cloudConsent.value=false
   unavailable.value=false
   retryText.value=''
   status.value=''
 }catch{ElMessage.warning('暂时无法检查服务，请稍后再试')}
 finally{checkingCloud.value=false}
}
watch([tid,mode,()=>cloud.value?.model,()=>cloud.value?.provider],()=>cloudConsent.value=false)
const archive=ref(false),term=ref(''),searching=ref(false),searchError=ref('')
const matches=ref<any[]>([])
let lookup=0
watch([term,archive],([value,open],_,clean)=>{
 const key=++lookup
 matches.value=[]
 searchError.value=''
 searching.value=Boolean(open&&value.trim())
 if(!searching.value)return
 const controller=new AbortController()
 const timer=setTimeout(async()=>{
  try{
   const r=await http.post(chatApi.value,form({action:'searchHistory',term:value.trim()}),{signal:controller.signal})
   if(key===lookup)matches.value=r.data.threads
  }catch{if(key===lookup)searchError.value='无法查询历史，请重新输入搜索词'}
  finally{if(key===lookup)searching.value=false}
 },280)
 clean(()=>{clearTimeout(timer);controller.abort()})
})
watch([mode,()=>s.user],()=>{archive.value=false;term.value='';matches.value=[]})
const managing=ref(false)
async function editThread(t:any,deleting:boolean){
 if(managing.value||loading.value||busy.value||acting.value)return
 managing.value=true
 const user=s.user
 try{
  let title=''
  if(deleting)await ElMessageBox.confirm('将永久删除「'+t.title+'」的消息和报名预览。已办理的报名和票据不受影响。','删除这段对话？',{type:'warning',confirmButtonText:'永久删除',cancelButtonText:'保留'})
  else{
   const answer=await ElMessageBox.prompt('请输入 1 至 80 字的标题','重命名对话',{inputValue:t.title,inputValidator:v=>!!v.trim()&&v.trim().length<=80||'标题限 1 至 80 字',confirmButtonText:'保存',cancelButtonText:'取消'})
   title=answer.value.trim()
   if(title===t.title)return
  }
  if(user!==s.user||!archive.value||busy.value||acting.value)return
  await http.post(chatApi.value,form({action:deleting?'deleteThread':'renameThread',thread:t.id,stamp:String(t.updated_at),revision:String(t.revision),confirmed:deleting?'yes':'no',title}))
  if(user!==s.user)return
  if(deleting){
   pins.value=pins.value.filter(x=>x!==t.id)
   try{localStorage.setItem(pinKey.value,JSON.stringify(pins.value))}catch{}
   if(t.id===tid.value){const input=q.value;fresh();q.value=input}
  }
  term.value=''
  matches.value=[]
  threads.value=threads.value.filter(x=>x.id!==t.id)
  ElMessage.success(deleting?'对话已删除':'标题已更新')
  await history()
 }catch(e){
  if(e!=='cancel'&&e!=='close'){ElMessage.error('修改未完成，请刷新会话列表后重试');term.value='';await history()}
 }finally{managing.value=false}
}
function reopen(id:string){
 if(busy.value||loading.value||acting.value)return
 archive.value=false
 term.value=''
 tid.value=id
 unpinContext()
 reset()
}
const stages=ref<string[]>([])
const elapsed=ref(0)
watch(busy,(active,_,cleanup)=>{
  elapsed.value=0
  if(!active)return
  const started=performance.now()
  const timer=window.setInterval(()=>{elapsed.value=Math.floor((performance.now()-started)/1000)},1000)
  cleanup(()=>window.clearInterval(timer))
})
const joint=(m:any)=>String(m.model_name||'').endsWith('校园联查')&&/^1 · /.test(m.reply)
function blocks(reply:string){
 return reply.split(/\n(?=[2-4] · )/).map(part=>{
  const [title,...lines]=part.split('\n')
  return {title,lines}
 })
}
function rowFact(m:any,line:string){
 const matches=m.facts?.filter((f:any)=>line.startsWith('• '+f.starts+'  '+f.title+' · '+f.place+' · '))
 return matches?.length===1?matches[0]:null
}
async function history() {
  loading.value = true
  const n = ++sequence
  try {
    const {threads:list,cloud:info} = (await http.get(chatApi.value)).data
    if (n !== sequence) return
    cloud.value=info
    threads.value = list
    if(focusId.value&&!separate.value&&!list.some((t:any)=>t.id===tid.value)&&linked.value.length)
      tid.value=linked.value[0].id
    const id = tid.value || list[0]?.id || crypto.randomUUID()
    tid.value = id
    if(focusId.value&&!list.some((t:any)=>t.id===id))tid.value=eventThread()
    if (list.some((t: any) => t.id === id)) {
      const r = await http.get(chatApi.value, { params: { thread: id } })
      if (n === sequence) {
        messages.value = r.data.turns
        revision.value = r.data.revision
      }
    }
  } catch {
    if (n === sequence) status.value = '暂时无法载入历史对话'
  } finally {
    if (n === sequence) loading.value = false
  }
}
function reset() {
  sequence++
  loading.value = false
  ctrl?.abort()
  stages.value=[]
  busy.value = false
  draft.value = ''
  status.value = ''
  messages.value = []
  hits.value = []
  sources.value = null
  question.value = ''
  workflow.value = false
  revision.value = 0
  if (mode.value === 'regular') history()
}
watch([mode, scope], reset)
onActivated(() => {
  syncClock()
  clearInterval(tick)
  tick=window.setInterval(syncClock,1000)
  if(route.path!=='/chat'){if(mode.value==='regular')history();return}
  enterRoute()
})
watch(()=>route.fullPath,()=>{
 if(route.path==='/chat'&&(route.query.event||route.query.venue||route.query.scope||route.query.memory||route.query.graph)){
  if(busy.value||acting.value){ElMessage.warning('请等待当前操作完成后再切换场次');return}
  enterRoute()
 }
})
function enterRoute(){
  focusId.value=0
  if(s.role==='student' && route.query.memory==='1'){
    graph.value=false
    mode.value='regular'
    void nextTick(()=>helpDesk.value?.showMemory())
    return
  }
  if(s.role==='student' && route.query.graph){
    graph.value=true
    mode.value='regular'
    return
  }
  if(s.role==='student' && route.query.event){
    if(q.value.trim()){ElMessage.warning('已保留原草稿，未切换活动');return}
    graph.value=false
    mode.value='regular'
    quick.value=''
    focusId.value=Number(route.query.event)
    separate.value=false
    tid.value=eventThread()
    try{
      const old=sessionStorage.getItem(threadKey())
      separate.value=old==='new'
      if(old&&!separate.value&&!old.startsWith(eventPrefix(focusId.value)))tid.value=old
    }catch{}
    revision.value=0
    messages.value=[]
    status.value=''
    history()
    void s.load(true)
  } else if (s.role==='student' && route.query.venue) {
    if(q.value.trim()){
      ElMessage.warning('已保留未发送的草稿，清空后可重新从活动进入')
      return
    }
    mode.value='regular'
    fresh()
    q.value='推荐'+String(route.query.venue).slice(0,64)+'有余位的活动'
    history()
  } else if (route.query.scope) {
    scope.value = String(route.query.scope)
    mode.value = 'hybrid'
  } else if (mode.value === 'regular') history()
}
onDeactivated(() => {
  clearInterval(tick)
  sequence++
  loading.value = false
  ctrl?.abort()
  stages.value=[]
  busy.value = false
})
import {preferences,persist,syncState} from './preferences'
const prefs=computed(()=>preferences(s.user))
const memoryOpen=ref(false)
const memorySync=computed(()=>syncState(s.user))
function updatePreference(change:{interest?:string;gap?:number;paused?:boolean;quiet?:boolean}){
 Object.assign(prefs.value,change)
 persist(s.user)
}
watch(()=>s.user,()=>{memoryOpen.value=false})
const memoryHint=ref('')
async function rememberPreference(input:string){
 const chosen=themes.find(t=>input==='记住我喜欢'+t||input==='我喜欢'+t+'，帮我记住')
 const forget=/^忘掉我(的|之前设置的)(兴趣|兴趣偏好)$/.test(input)
 if(!chosen&&!forget){memoryHint.value='可说“记住我喜欢摄影”或“忘掉我的兴趣”。一次设置一个主题。';return}
 const uid=s.user
 if(!await ElMessageBox.confirm((forget?'移除兴趣偏好？':'设置优先兴趣为“'+chosen+'”？会替换之前的兴趣。')+'开启同步时也会更新账号设置。','小知记忆',{confirmButtonText:'确认修改'}).catch(()=>false)||uid!==s.user)return
 prefs.value.interest=chosen||''
 persist(uid)
 if(q.value===input)q.value=''
 memoryHint.value=forget?'已清除本机兴趣。':'已记住你喜欢'+chosen+'。'+(prefs.value.paused?'当前已暂停使用偏好。':'')
}
const requestPlan=ref<Constraints>()
const excluded=ref<number[]>([]),locked=ref<number[]>([]),busySlots=ref<BusySlot[]>([])
const schedule=ref<HTMLElement>(),choice=ref(0),via=ref('')
const avoidSteps=ref(false)
const calendarOpen=ref(false),rememberSlots=ref(false)
const slots=ref<CalendarSlot[]>([])
const exact=ref<PreciseIntent>()
const calendarOwner=computed(()=>s.role==='student'&&s.user&&!sessionStorage.getItem('zx-grant')?s.user:'')
watch(calendarOwner,owner=>{
 calendarOpen.value=false
 exact.value=undefined
 const restored=restoreCalendar(owner)
 slots.value=restored??[]
 rememberSlots.value=!!restored
},{immediate:true,flush:'sync'})
function rememberCalendar(){
 if(!writeCalendar(calendarOwner.value,slots.value,rememberSlots.value)){
  rememberSlots.value=false
  ElMessage.warning('浏览器未能更新本标签页的日历记忆，请核对存储权限')
 }
}
function setCalendar(rows:CalendarSlot[]){
 slots.value=rows
 rememberCalendar()
 choice.value=0
}
function clearExact(){
 exact.value=undefined
 status.value='已清除精确起止条件。日历和票夹仍参与核对。'
}
const network=shallowRef<import('./geo').Geo>()
const strategy=ref<Strategy>('interest')
const blockedRoad=shallowRef<BlockedSegment>()
const beforeRoad=shallowRef<Stop[]>([])
const distance=computed(()=>network.value?meterLookup(closeRoad(network.value,blockedRoad.value),avoidSteps.value):undefined)
function restoreRoad(){
 blockedRoad.value=undefined
 beforeRoad.value=[]
 choice.value=0
}
function tryClosure(from:string,to:string){
 if(!network.value||!pickedRoute.value)return
 const segment=midpoint(network.value,from,to,avoidSteps.value)
 if(!segment)return ElMessage.warning('没有可模拟的路段')
 beforeRoad.value=pickedRoute.value.rows.map(row=>({...row}))
 blockedRoad.value=segment
 choice.value=0
}
watch([requestPlan,strategy,avoidSteps,exact,slots,()=>locked.value.join(),()=>excluded.value.join()],restoreRoad,{flush:'sync'})
async function roads(signal?:AbortSignal){
 if(distance.value)return distance.value
 const response=await fetch('/assets/campus-geo.json',{signal})
 if(!response.ok)throw Error('路网加载失败')
 const g=await response.json()
 if(!Array.isArray(g.pois)||!Array.isArray(g.roads)||!g.points)throw Error('路网数据不完整')
 network.value=g
 return distance.value!
}
const priorPlan=shallowRef<PlanSnapshot>()
const duties=shallowRef<Duty[]>([])
const patchPlan=computed(()=>localPatch(priorPlan.value,picks.value,s.events,s.tickets,at.value,requestPlan.value,excluded.value,locked.value,exact.value))
const comparison=computed(()=>priorPlan.value?changes(priorPlan.value.saved,patchPlan.value.rows):undefined)
const priorIssues=computed(()=>priorPlan.value&&requestPlan.value?
 assess(priorPlan.value,s.events,s.tickets,duties.value,at.value,requestPlan.value.gap,distance.value).filter(row=>row.reasons.length):[])
const solutions=computed(()=>requestPlan.value&&distance.value?
 candidates(s.events,s.tickets,at.value,requestPlan.value,busySlots.value,excluded.value,locked.value,
  prefs.value.paused?'':prefs.value.interest,distance.value,priorPlan.value?.saved.map(x=>x.id),duties.value,{slots:slots.value,intent:exact.value},strategy.value):undefined)
const pickedRoute=computed(()=>solutions.value?.routes[choice.value])
const picks=computed(()=>pickedRoute.value?.rows.filter(x=>!x.fixed).map(x=>s.events.find(e=>e.id===x.id)!)??[])
watch(()=>solutions.value?.routes.map(r=>r.rows.map(x=>x.id).join()).join('|'),()=>choice.value=0,{flush:'sync'})
watch([tid,mode,focusId,()=>s.user],()=>{requestPlan.value=undefined})
watch(()=>s.user,()=>{avoidSteps.value=false;strategy.value="interest";savedPlan.value=[];savedSnapshot.value=undefined;planVisible.value=false})
watch(requestPlan,v=>{if(!v){exact.value=undefined;priorPlan.value=undefined;duties.value=[];excluded.value=[];locked.value=[];busySlots.value=[];choice.value=0;via.value=''}},{flush:'sync'})
function pinStop(id:number){
 locked.value=locked.value.includes(id)?locked.value.filter(x=>x!==id):[...locked.value,id]
}
function skipStop(id:number){
 locked.value=locked.value.filter(x=>x!==id)
 excluded.value.push(id)
}
const savedSnapshot=shallowRef<PlanSnapshot>()
const savingPlan=ref(false),savedPlan=ref<SavedStop[]>([]),planVisible=ref(false)
const coach=ref<InstanceType<typeof PlanCoach>>()
const lastCheck=ref(0)
const planStale=computed(()=>!s.synced||!lastCheck.value||at.value<lastCheck.value||at.value-lastCheck.value>=300)
const planReceipt=ref('')
const pausedGoal=ref(false)
const selectionKey=computed(()=>JSON.stringify(picks.value.map(e=>[e.id,e.revision,e.starts,e.ends,e.place])))
const planContext=computed(()=>requestPlan.value&&distance.value?{
 now:at.value,distance:distance.value,gap:requestPlan.value.gap,duties:duties.value,
 busy:busySlots.value,window:{slots:slots.value,intent:exact.value}
}:undefined)
watch(requestPlan,v=>{if(!v){lastCheck.value=0;planReceipt.value='';pausedGoal.value=false}},{flush:'sync'})
async function refreshPlan(){
 if(!requestPlan.value||busy.value||savingPlan.value||acting.value||loading.value||s.role!=='student')return
 const id=++sequence,user=s.user,thread=tid.value,selected=selectionKey.value,before=s.updated
 const task=ctrl=new AbortController()
 const current=()=>!task.signal.aborted&&id===sequence&&user===s.user&&thread===tid.value&&!!requestPlan.value
 busy.value=true
 stages.value=['重新核对活动、票夹和岗位']
 try{
  const [assignments]=await Promise.all([http.get<Duty[]>('/compat/shifts',{signal:task.signal}),s.load(true)])
  if(!current())return
  if(!s.synced||s.updated<before)throw Error()
  duties.value=assignments.data
  syncClock()
  lastCheck.value=at.value
  pausedGoal.value=false
  ElMessage.info(selected===selectionKey.value?'已核对，当前建议未变化':'场次或安排有变化，请重新核对方案')
 }catch{
  if(current()){lastCheck.value=0;ElMessage.warning('暂时无法更新，原建议仅供参考')}
 }finally{if(id===sequence){busy.value=false;stages.value=[]}}
}
async function personalPlan(write=false){
 if(savingPlan.value||s.role!=='student')return
 const user=s.user,thread=tid.value,base=priorPlan.value,delta=patchPlan.value
 const items=delta.rows.map(e=>({...e}))
 const policy=()=>JSON.stringify([blockedRoad.value,strategy.value,locked.value,avoidSteps.value,exact.value,slots.value,requestPlan.value,excluded.value,patchPlan.value.preserveIds])
 const seenPolicy=policy()
 if(write&&(pausedGoal.value||planStale.value))return ElMessage.warning('请先重新核对行程')
 if(write&&blockedRoad.value)return ElMessage.warning('请恢复路网再保存实际行程')
 if(write&&delta.error)return ElMessage.warning(delta.error)
 if(write&&!items.length)return
 savingPlan.value=true
 try{
  const url='/compat/personal-plan'
  const {data}=await http.get(url,{params:{expectedOwner:user}})
  if(user!==s.user||thread!==tid.value||data.owner!==undefined&&data.owner!==user)return
  savedSnapshot.value=data
  savedPlan.value=data.saved
  if(write&&!data.preserve)return ElMessage.warning('服务尚未支持局部更新，已保留原计划')
  if(write&&!base&&data.saved.length){
   planVisible.value=true
   return ElMessage.warning('已有个人计划，点击「检查并重排」后合并，当前计划未改变')
  }
  if(write&&base&&data.revision!==base.revision){
   requestPlan.value=undefined
   planVisible.value=true
   return ElMessage.warning('其他设备已修改计划，已读取新版，请重新安排')
  }
  if(!write){
   planVisible.value=true
   requestAnimationFrame(()=>document.querySelector('.saved-plan')?.scrollIntoView({block:'nearest'}))
   return
  }
  const pref=requestPlan.value
  const journey=data.journeySupported&&pref&&!exact.value&&!slots.value.length&&!busySlots.value.length&&!excluded.value.length&&items.every(e=>e.starts>at.value)
    ?[pref.day,pref.period,pref.theme,pref.avoid,strategy.value,lastCheck.value].join('|'):undefined
  const hint=journey?'同步日期、时段、主题和路线偏好，可在今天结束前、首场开始前继续。':'仅保存场次、锁定和转场设置，不同步其他筛选、本机日历或忙碌时段。'
  const titles=(a:SavedStop[])=>a.map(e=>e.title+' · '+shanghai(e.starts)+' · '+e.place).join('；')||'无'
  const ok=await ElMessageBox.confirm('将移出：'+titles(delta.removed)+'。变更与新增：'+titles(items.filter(row=>!data.saved.some((old:SavedStop)=>old.id===row.id&&old.revision===row.revision)))+'。共保留和安排 '+items.length+' 场，锁定 '+delta.lockedIds.length+' 场。'+(delta.preserveIds.length?'未参与本次计算的 '+delta.preserveIds.length+' 场保留原记录，仍需单独核对。':'')+hint+'仅保存计划，不会报名或退票。','核对个人计划',{confirmButtonText:'确认保存计划',cancelButtonText:'取消'}).catch(()=>false)
  if(!ok||user!==s.user||thread!==tid.value)return
  const [,latestShifts]=await Promise.all([s.load(true),http.get<Duty[]>('/compat/shifts')])
  if(user!==s.user||thread!==tid.value)return
  duties.value=latestShifts.data
  syncClock()
  const fingerprint=(rows:typeof items)=>JSON.stringify(rows.map(x=>[x.id,x.revision,x.starts,x.ends,x.place]))
  if(user!==s.user||thread!==tid.value||!s.synced||policy()!==seenPolicy||fingerprint(items)!==fingerprint(patchPlan.value.rows))return ElMessage.warning('建议已变化，请重新核对')
  const result=await http.post(url,form({expectedOwner:user,journey:journey??'',revision:data.revision,preserveIds:delta.preserveIds.join(),lockedIds:delta.lockedIds.join(),avoidSteps:Number(avoidSteps.value),gap:requestPlan.value?.gap,ids:items.map(e=>e.id).join(),versions:items.map(e=>e.revision).join()}))
  if(user!==s.user)return
  const latest=await http.get(url,{params:{expectedOwner:user}})
  if(user!==s.user||thread!==tid.value||latest.data.owner!==undefined&&latest.data.owner!==user)return
  savedSnapshot.value=latest.data
  savedPlan.value=latest.data.saved
  planVisible.value=true
  if(base)requestPlan.value=undefined
  window.dispatchEvent(new Event('zx-plan-changed'))
  if(latest.data.revision!==result.data.revision||fingerprint(latest.data.saved)!==fingerprint(items))
   return ElMessage.warning('其他窗口已更新计划，请核对最新内容')
  if(requestPlan.value)planReceipt.value=fingerprint(items)
  ElMessage.success('个人计划已保存，尚未报名')
 }catch(err:any){
  if(user!==s.user||thread!==tid.value)return
  if(err.response?.status===409){
   requestPlan.value=undefined
   planVisible.value=false
   status.value='计划或场次已更新，没有覆盖。请重新查看个人计划。'
   window.dispatchEvent(new Event('zx-plan-changed'))
   return
  }
  ElMessage.warning(write?'保存结果待核实，请先查看个人计划':'个人计划未能同步，请重试')}
 finally{savingPlan.value=false}
}
function exportPlan(){
 if(pausedGoal.value||planStale.value)return ElMessage.warning('请先重新核对行程')
 if(blockedRoad.value)return ElMessage.warning('请先恢复路网')
 if(!picks.value.length)return
 const stamp=(t:number)=>new Date(t*1000).toISOString().replace(/[-:]/g,'').replace(/\.\d{3}/,'')
 const esc=(v:string)=>v.replace(/\\/g,'\\\\').replace(/[\r\n]+/g,'\\n').replace(/[,;]/g,'\\$&')
 const lines=['BEGIN:VCALENDAR','VERSION:2.0','PRODID:-//Zhixing//Campus//CN']
 for(const e of picks.value)lines.push('BEGIN:VEVENT','UID:event-'+e.id+'@'+location.hostname,'DTSTAMP:'+stamp(at.value),'DTSTART:'+stamp(e.starts),'DTEND:'+stamp(e.ends),'SUMMARY:'+esc(e.title),'LOCATION:'+esc(e.place),'STATUS:TENTATIVE','END:VEVENT')
 lines.push('END:VCALENDAR','')
 download(new Blob([lines.join('\r\n')],{type:'text/calendar;charset=utf-8'}),'校园行程建议.ics')
}
async function arrange(text:string,manual=false,revisit=false,precise?:PreciseIntent,resumeRevision?:number){
 if(busy.value||loading.value||acting.value||savingPlan.value||s.role!=='student')return
 if(!precise&&exact.value&&!revisit&&!manualBlock(text)){
  const edit=parsePreciseIntent(text,at.value,exact.value)
  if(edit.kind==='plan')precise=edit.intent
  else {status.value=edit.kind==='clarify'?edit.question:'请先清除精确时段，再更换普通筛选条件。';return}
 }
 const slot=precise?undefined:manualBlock(text)
 const restart=revisit||!!slot&&(!requestPlan.value||text.includes('之前的'))
 if(sessionStorage.getItem('zx-grant')){status.value='请切回本人学生账号规划行程。';return}
 if(!precise&&!slot&&/有课|课程表|课表|没空|有事/.test(text)){
  status.value='未接入教务课表。请一次添加一个忙碌时段，例如“周五下午有课”。';return
 }
 const announce=voice.begin()
 const serial=++sequence,session=tid.value,uid=s.user,config=cloud.value
 const online=!precise&&!restart&&!slot&&!manual&&cloudConsent.value&&config?.configured
 const task=ctrl=new AbortController()
 const revoke=watch(cloudConsent,v=>{if(online&&!v)task.abort()},{flush:'sync'})
 const current=()=>serial===sequence&&!task.signal.aborted&&session===tid.value&&uid===s.user&&(!online||cloudConsent.value)
 busy.value=true
 question.value=text
 stages.value=[online?'理解行程要求':'核对时间条件']
 status.value=''
 try{
  const base=(!restart&&requestPlan.value)||initial(prefs.value.paused?15:prefs.value.gap)
  let next=base
  if(precise){
   next={...base,day:precise.day,theme:precise.theme??base.theme,period:'',gap:precise.gap??base.gap}
  }else if(!restart&&!slot){
   let patch=explicit(text)
   if(online&&config){
    const {data}=await http.post(chatApi.value,form({action:'journey',q:text,thread:session||crypto.randomUUID(),
     requestId:crypto.randomUUID(),cloudConsent:config.provider+'/'+config.model}),{signal:task.signal,timeout:21000})
    if(!current())return
    if(data.provider!==config.provider||data.model!==config.model)throw Error()
    patch=data
   }else if(/下周|下个|小时后|之前|之后|点钟|不去|不要.*(上午|下午|晚上)|\d+点/.test(text)||
     (patch.day==='keep'&&patch.period==='keep'&&patch.theme==='keep'&&patch.avoid==='keep'&&patch.gap===-1&&
     !/^(请)?(帮我)?(排个?|规划|安排|安排一下)(活动|行程|日程)[。！]?$/.test(text))){
    status.value='规则模式可按日期、时段、主题和转场分钟数筛选。例如“明天下午帮我排阅读活动”。';return
   }
   try{next=merge(base,patch)}catch(err){status.value=String((err as Error).message);return}
  }
  stages.value.push('核对票夹与步行路网')
  const [snapshot,assignments]=await Promise.all([
   restart?http.get<PlanSnapshot>('/compat/personal-plan',{signal:task.signal,params:{expectedOwner:uid}}):undefined,
   http.get<Duty[]>('/compat/shifts',{signal:task.signal}),s.load(true),roads(task.signal)])
  if(!current())return
  if(!s.synced)throw Error()
  syncClock()
  if(snapshot){
   if(snapshot.data.owner!==undefined&&snapshot.data.owner!==uid){status.value='账号已切换，请重新打开计划。';return}
   if(resumeRevision!==undefined){
    const resumed=resumeJourney(snapshot.data,uid,resumeRevision,at.value,s.events)
    savedSnapshot.value=snapshot.data
    savedPlan.value=snapshot.data.saved
    if(!resumed){
     status.value='条件已过期，或计划与场次已有变动。请核对最新安排后重新规划。'
     ElMessage.warning(status.value)
     return
    }
    next=resumed.constraints
    strategy.value=resumed.strategy
   }
   if(!snapshot.data.eligible){status.value='请先在个人中心核对参与资格。';return}
   if(!snapshot.data.saved.length&&revisit){status.value='还没有已保存的计划。可以先说“未来七天帮我排行程”。';return}
   requestPlan.value=undefined
   planVisible.value=false
   priorPlan.value=snapshot.data.saved.length?snapshot.data:undefined
   if(priorPlan.value){
    locked.value=[...snapshot.data.lockedIds??[]]
    avoidSteps.value=!!snapshot.data.avoidSteps
    next={...next,gap:snapshot.data.gap??next.gap}
   }
  }
  if(precise){
   exact.value=precise
   avoidSteps.value=precise.avoidSteps
  }
  duties.value=assignments.data
  if(slot&&!busySlots.value.some(b=>b.day===slot.day&&b.period===slot.period))busySlots.value.push(slot)
  via.value=precise?'本机核对精确时段':online?'已理解你的行程要求':resumeRevision!==undefined?'已恢复上次条件，按本机日历和当前票夹重新计算':revisit?'根据已保存计划重排':slot?'手动避开忙碌时段':'规则筛选'
  choice.value=0
  requestPlan.value=next
  pausedGoal.value=false
  lastCheck.value=at.value
  announce(picks.value.length?'建议参加'+picks.value.length+'场活动。'+picks.value.map(e=>e.title+'，'+e.place).join('。')+'。还没有报名。':'当前没有可新增的活动，请核对时间和地点。')
  if(!manual&&q.value.trim()===text)q.value=''
  requestAnimationFrame(()=>{
   if(!current())return
   const el=schedule.value
   if(!el)return
   const feed=el.closest('.conversation')
   if(feed)feed.scrollTop+=el.getBoundingClientRect().top-feed.getBoundingClientRect().top-6
   if(window.innerWidth<=720)el.closest('.zx-full')?.querySelector('.ask-box')?.scrollIntoView({block:'nearest'})
  })
 }catch(err:any){
  if(current())status.value=err.response?.status===400?'请只输入行程偏好，勿填写个人资料或凭证。':err.response?.status===422?'请只描述日期、时段、主题或间隔，未更改原计划。':
   '行程暂未更新，输入已保留。请检查连接或稍后重试。'
 }finally{revoke();if(serial===sequence){if(task.signal.aborted)status.value='已停止，本轮条件未应用。';busy.value=false;question.value='';stages.value=[]}}
}
import {Paperclip,ChevronDown,RotateCcw,AudioLines,Square,Pause,Play} from 'lucide-vue-next'
const toolsOpen=ref(false)
const retryText=ref('')
const unavailable=ref(false)
watch([mode,tid,focusId],()=>{retryText.value='';toolsOpen.value=false;unavailable.value=false})
watch(q,v=>{if(retryText.value&&v!==retryText.value){retryText.value='';status.value=''}})
const rescuePanel=ref<HTMLElement>()
const rescue=ref<{question:string,answer:string,links:{id:number,title:string}[]}>()
watch(rescue,card=>{if(card)requestAnimationFrame(()=>rescuePanel.value?.scrollIntoView({block:'start'}))})
const recognized=ref('')
const inspected=ref<{id:number,title:string,place:string,summary:string}>()
watch([mode,tid,focusId],()=>{rescue.value=undefined;inspected.value=undefined})
async function identifyListed(text:string){
 const card=rescue.value
 const config=cloud.value
 if(!card||!config||!cloudConsent.value||!config.configured)return
 const serial=++sequence
 busy.value=true
 inspected.value=undefined
 recognized.value=''
 status.value='正在匹配列表中的活动'
 ctrl=new AbortController()
 let index=-1
 try{
  const r=await http.post(chatApi.value,form({action:'identify',listed:card.links.map(x=>x.id).join(','),q:text,thread:tid.value||crypto.randomUUID(),requestId:crypto.randomUUID(),cloudConsent:config.provider+'/'+config.model}),{signal:ctrl.signal})
  if(serial!==sequence||card!==rescue.value||!cloudConsent.value)return
  const pos=r.data.position
  if(!Number.isInteger(pos)||!card.links[pos-1]){status.value='请点选具体活动的「查余位」，或告诉我第几场。';return}
  index=pos-1
  if(q.value.trim()===text)q.value=''
 }catch{if(serial===sequence)status.value='未能匹配活动。已保留问题，可点「查余位」直接查询。'}
 finally{if(serial===sequence)busy.value=false}
 if(index>=0){
  await checkListed(index)
  if(card===rescue.value&&inspected.value)recognized.value=config.model+' 匹配第 '+(index+1)+' 场 · 数据来自校园系统'
 }
}
const tripPlan=ref<{count:number,notes:Map<number,string>}>()
const minutes=ref(10)
watch(()=>[s.user,prefs.value.gap,prefs.value.paused,prefs.value.interest],()=>{
 minutes.value=prefs.value.paused?10:prefs.value.gap
 tripPlan.value=undefined
 requestPlan.value=undefined
},{immediate:true})
watch(rescue,()=>{tripPlan.value=undefined},{flush:'sync'})
async function arrangeList(gap:number){
 if(busy.value||acting.value||loading.value)return
 const announce=voice.begin()
 const serial=++sequence
 busy.value=true
 tripPlan.value=undefined
 inspected.value=undefined
 recognized.value=''
 status.value='正在核对已确认行程'
 try{
  if(!rescue.value){
   if(!await fallback('未来七天活动',serial))throw Error()
  }else await s.load(true)
  if(serial!==sequence||!rescue.value||!s.synced)return
  const ids=rescue.value.links.map(x=>x.id)
  const rows=s.catalog.filter(e=>ids.includes(e.id))
  minutes.value=gap
  const now=(s.synced+performance.now())/1000
  const all=[...rows,...s.events.filter(x=>!ids.includes(x.id)&&s.tickets.some(t=>t.event_id===x.id))]
  const lookup=await roads()
  if(serial!==sequence||!rescue.value)return
  const routes=candidates(all,s.tickets,now,initial(gap),[],[],[],prefs.value.paused?'':prefs.value.interest,lookup,[],duties.value,{slots:slots.value,intent:exact.value})
  const selected=all.filter(x=>routes.routes[0]?.rows.some(e=>!e.fixed&&e.id===x.id))
  const notes=new Map<number,string>()
  for(const e of rows){
   const ticket=s.tickets.find(t=>t.event_id===e.id)
   const free=e.capacity-e.booked-Number(e.offered||0)
   const clash=all.find(x=>x.id!==e.id&&x.phase==='live'&&x.starts<e.ends+gap*60&&x.ends+gap*60>e.starts&&(selected.includes(x)||s.tickets.some(t=>t.event_id===x.id&&(['booked','in'].includes(t.state)||(t.state==='offered'&&Number(t.expires)>now)))))
   notes.set(e.id,selected.includes(e)?'建议参加 · 余 '+free+' 席':ticket?(['booked','in'].includes(ticket.state)?'已在行程中':'已有记录，请查看票夹'):e.phase!=='live'||e.ends<=now?'已结束或不可用':e.starts<=now?'已开始':now>=e.deadline?'报名已截止':Number(e.register_at)>now?'报名尚未开放':free<=0?'暂无余位':clash?(clash.starts<e.ends&&clash.ends>e.starts?'时间冲突 · ':'转场时间不足 · ')+clash.title:routes.reasons.get(e.id)||'本次未优先推荐')
  }
  tripPlan.value={count:selected.length,notes}
  announce(selected.length?'建议参加'+selected.map(x=>x.title).join('、')+'，尚未报名。':'暂时没有合适的组合。')
  q.value=''
  status.value=''
  requestAnimationFrame(()=>rescuePanel.value?.querySelector('.trip')?.scrollIntoView({block:'nearest'}))
 }catch{if(serial===sequence)status.value='行程同步失败，请稍后重试。'}
 finally{if(serial===sequence)busy.value=false}
}
async function checkListed(index:number){
 recognized.value=''
 const card=rescue.value
 const link=card?.links[index]
 if(!link){ElMessage.info('请先指定当前列表里的一场活动');return}
 if(busy.value||loading.value||acting.value)return
 const serial=++sequence
 busy.value=true
 inspected.value=undefined
 const announce=voice.begin()
 status.value='正在核对场次'
 try{
  await s.load(true)
  if(sequence!==serial||rescue.value!==card)return
  const e=s.catalog.find(x=>x.id===link.id)||s.events.find(x=>x.id===link.id)
  const now=(s.synced+performance.now())/1000
  if(!e||e.phase!=='live'||e.ends<=now){status.value='该活动已结束或不可见，请重新查询。';return}
  const free=Math.max(0,Number(e.capacity)-Number(e.booked)-Number(e.offered||0))
  const ticket=s.tickets.find(t=>t.event_id===e.id)
  const overlap=s.events.some(x=>x.id!==e.id&&x.phase==='live'&&x.starts<e.ends&&x.ends>e.starts&&s.tickets.some(t=>t.event_id===x.id&&['booked','in'].includes(t.state)))
  const windowState=now>=e.deadline?'报名已截止':Number(e.register_at)>now?'报名尚未开放':'资格以报名预览为准'
  const summary=[new Date(e.starts*1000).toLocaleString('zh-CN',{timeZone:'Asia/Shanghai',month:'numeric',day:'numeric',hour:'2-digit',minute:'2-digit'})+' 开始',free+' 个余位',ticket?'已有报名记录':windowState,overlap?'与已确认行程冲突':'未发现已确认行程冲突'].join(' · ')
  inspected.value={id:e.id,title:e.title,place:e.place,summary}
  announce(e.title+'，'+e.place+'。'+summary)
  status.value=''
  requestAnimationFrame(()=>rescuePanel.value?.querySelector('.selected-session')?.scrollIntoView({block:'nearest'}))
 }catch{if(sequence===serial)status.value='暂时无法核对，请稍后再试。'}
 finally{if(sequence===serial)busy.value=false}
}
type SearchWindow='今天'|'明天'|'未来七天'|'行程'
type Query={day:SearchWindow,space:boolean}
const recentKey='zx:activity-filter'
const filter=ref<Query>()
function savedFilter():Query|undefined{
 try{
  const x=JSON.parse(sessionStorage.getItem(recentKey)||'null')
  if(x&&x.user===s.user&&x.role===s.role&&Date.now()-x.time<1800000&&['今天','明天','未来七天','行程'].includes(x.day)&&typeof x.space==='boolean')return {day:x.day,space:x.space}
 }catch{}
}
const previous=ref(savedFilter())
function forgetFilter(){
 filter.value=undefined;previous.value=undefined
 try{sessionStorage.removeItem(recentKey)}catch{}
}
function parseSearch(input:string):Query|undefined{
 const text=input.replace(/[？?！!。\s]/g,'')
 if(/^(我报名了哪些活动|我的行程|已确认行程)$/.test(text))return {day:'行程',space:false}
 const day=text.match(/^(今天|今日|明天|未来七天|未来7天)(有哪些活动|有什么活动|活动|呢)?$/)
 if(day)return {day:day[1]==='今日'?'今天':day[1]==='未来7天'?'未来七天':day[1] as SearchWindow,space:!!filter.value?.space&&day[2]==='呢'}
 if(filter.value&&filter.value.day!=='行程'&&/^(只看有余位|只看有余票的|还有余票的|取消筛选|显示全部)$/.test(text))
  return {...filter.value,space:!['取消筛选','显示全部'].includes(text)}
}
function resumeSearch(){
 if(q.value.trim()||busy.value||loading.value||acting.value)return
 const v=savedFilter()
 if(!v){forgetFilter();return}
 filter.value=v
 askQuick(v.day==='行程'?'已确认行程':v.space?'只看有余位':v.day+'活动')
}
async function fallback(input:string,id:number,announce?:(text:string)=>void){
 const text=input.replace(/[？?！!。\s]/g,'')
 const links:{id:number,title:string}[]=[]
 let answer=''
 if(/^(你是谁|你叫什么|你能帮我做什么|你能做什么)$/.test(text)){
   answer='我是小知，知行校园的助手。现在可以查今天的活动、查看已确认行程，或帮你排行程。自由问答暂不可用。'
 }else{
   const query=parseSearch(input)
   if(!query)return false
   const mine=query.day==='行程'
   try{await s.load(true)}catch{return false}
   if(id!==sequence||!s.synced)return false
   const now=(s.synced+performance.now())/1000
   const midnight=Math.floor((now+28800)/86400)*86400-28800
   const start=query.day==='明天'?midnight+86400:now
   const end=query.day==='未来七天'?midnight+7*86400:query.day==='明天'?midnight+172800:midnight+86400
   const rows=(mine?s.events:s.catalog).filter(e=>e.phase==='live'&&e.ends>start&&(mine?
      s.tickets.some(t=>t.event_id===e.id&&['booked','in'].includes(t.state)):e.starts<end)&&
      (!query.space||Number(e.capacity)>Number(e.booked)+Number(e.offered||0)))
     .sort((a,b)=>a.starts-b.starts||a.id-b.id)
   filter.value=query
   previous.value=undefined
   try{sessionStorage.setItem(recentKey,JSON.stringify({...query,user:s.user,role:s.role,time:Date.now()}))}catch{}
   answer=(mine?'已确认且未结束的行程':query.day+(query.space?'有余位的活动':'的活动'))+'共 '+rows.length+' 场。'+(rows.length>5?'先列出最近五场。':'')+(query.space?'余位不代表已获报名资格。':'')
   for(const e of rows.slice(0,5))links.push({id:e.id,title:new Date(e.starts*1000).toLocaleString('zh-CN',{timeZone:'Asia/Shanghai',month:'numeric',day:'numeric',hour:'2-digit',minute:'2-digit'})+' · '+e.title+' · '+e.place})
 }
 if(id!==sequence)return false
 rescue.value={question:input,answer,links}
 announce?.(answer+links.slice(0,3).map(x=>x.title).join('。'))
 status.value=''
 return true
}
const localHelp=computed(()=>calendarOwner.value && mode.value==='regular' && !graph.value
  ?helpHandoff(q.value):null)
function transferHelp(){
  if(busy.value||loading.value||acting.value||!localHelp.value)return
  const draft=localHelp.value.text
  if(draft.length>500)return ElMessage.info('学习求助最多 500 字，请先精简问题。')
  if(helpDesk.value?.receiveDraft(calendarOwner.value,draft)){
    q.value=''
    retryText.value=''
    toolsOpen.value=false
    status.value=''
  }
}
async function send() {
  if(localHelp.value?.explicit){transferHelp();return}
  if(busy.value||acting.value||loading.value)return
  if(rescue.value&&mode.value==='regular'&&!focusId.value&&/^(?:请)?(?:帮我|给我)?(?:排个行程|安排一下行程|安排活动|规划行程|哪些能参加|哪几场能参加|怎么排|时间怎么排)[？?。！!]*$/.test(q.value.trim())){
   await arrangeList(minutes.value);return
  }
  const combined=mode.value==='regular'&&!focusId.value&&/候补|行程|日程|余位|余票|冲突/.test(q.value)&&/再查|再看|然后|顺便|同时|另外|以及|并查|还有哪些|分别|最后/.test(q.value)
  if(!combined&&rescue.value&&mode.value==='regular'&&!focusId.value){
   const text=q.value.trim().replace(/[？?。！!]/g,'')
   // A new recommendation can mention seats without referring to an item in the previous list.
   const newRecommendation=/^(?:请)?(?:帮我|给我|为我)?推荐/.test(text)
   const ref=text.match(/^(?:第([一二三四五1-5])(?:个|场|项)?|它|这场|这个)?(?:还有余票吗|还有名额吗|有空位吗|有余位吗|什么时候开始|在哪里|在哪|和我的日程冲突吗|怎么样|呢)?$/)
   const join=text.match(/^(?:请)?(?:帮我|我要|给我)?报名(?:第([一二三四五1-5])(?:个|场|项)?|这场|这个|它)?$/)
   if(join||(ref&&text)){
    const pos=(join||ref)?.[1]
    const links=rescue.value.links
    const index=pos?'一二三四五12345'.indexOf(pos)%5:links.length===1?0:links.findIndex(x=>x.id===inspected.value?.id)
    if(!links[index])return ElMessage.info('请指定当前列表中的场次，例如“第二个”。')
    if(!join){q.value='';await checkListed(index);return}
    q.value='帮我报名 #'+links[index].id
   }else if(rescue.value.links.length && !newRecommendation && !parseSearch(text) && /名额|还有位|余位|余票|空位|几点|哪个馆|在哪|地点|冲突|能参加|能赶上|什么时候开始/.test(text)&& !/签到|取消|退票|帮我报名/.test(text)){
    if(!cloudConsent.value||!cloud.value?.configured){status.value='请点选「查余位」，或在授权云端问答后描述场次。';return}
    await identifyListed(q.value.trim())
    return
   }
  }
  const nth=q.value.trim().match(/^(?:打开|查看)第([一二三四五1-5])(?:场|个)[？?。]?$/)
  if(nth&&rescue.value?.links.length){
    const index='一二三四五12345'.indexOf(nth[1])%5
    const row=rescue.value.links[index]
    if(!row)return ElMessage.info('请从当前列出的场次中选择')
    q.value=''
    await router.push('/events?id='+row.id)
    return
  }
  inspected.value=undefined
  rescue.value=undefined
  retryText.value=''
  toolsOpen.value=false
  window.dispatchEvent(new Event('zx-stop-mic'))
  const announce=voice.begin()
  const input=q.value.trim()
  const routeDecision = decideInference(input, isOnline())
  window.dispatchEvent(new CustomEvent('zx-inference-source', { detail: { text: input } }))
  // A sensitive question must never fall through to a cloud dialogue. Known
  // local handlers above can still answer it from the already synchronised
  // snapshot. Unknown sensitive questions stay as a visible, safe draft.
  if (requiresLocalOnly(input) && mode.value !== 'local' && !parseSearch(input)) {
    q.value = input
    status.value = '这类内容仅在本机核对，未上传原文。请使用“本机核对”或打开已同步资料。'
    ElMessage.info(status.value)
    return
  }
  if (!routeDecision.online && mode.value !== 'regular') {
    q.value = input
    status.value = '当前离线，仅支持已同步内容；联网后再进行复杂检索。'
    ElMessage.info(status.value)
    return
  }
  if(mode.value==='regular'&&reviewTask.value?.accept(input)){q.value='';return}
  if(s.role==='student'&&mode.value==='regular'&&!focusId.value&&!combined&&!/记住|^忘掉|待办|订阅/.test(input)){
    if(/^(?:请|帮我|请帮我)?(?:重新安排|重排|检查并重排|重新规划)(?:已保存的|之前的|我的|原来的)?(?:行程|计划)[。！]?$/.test(input)){
     await arrange(input,false,true);return
    }
    if(requestPlan.value&&/^(暂停安排|暂停行程规划|继续安排|继续行程规划)[。！]?$/.test(input)){
      if(savingPlan.value)return
      q.value=''
      if(input.startsWith('继续'))await refreshPlan()
      else pausedGoal.value=true
      return
    }
    const scenario=readScenario(input)
    if(scenario){
     if(!requestPlan.value)return ElMessage.info('请先规划行程，例如“未来七天帮我排行程”')
     if(pausedGoal.value||planStale.value)return ElMessage.info('请先重新核对行程，再查看时间变化')
     if(!coach.value?.show(scenario))return ElMessage.info('请指定建议中的场次，例如“如果第一场延长半小时呢”')
     q.value=''
     return
    }
    const parsed=parsePreciseIntent(input,at.value,exact.value?{...exact.value,avoidSteps:avoidSteps.value}:undefined)
    if(parsed.kind==='clarify'){status.value=parsed.question;announce(parsed.question);ElMessage.info(parsed.question);return}
    if(parsed.kind==='plan'){
     if(!/台阶|楼梯/.test(input))parsed.intent.avoidSteps=avoidSteps.value
     await arrange(input,true,false,parsed.intent)
     if(exact.value===parsed.intent||exact.value&&via.value==='本机核对精确时段')q.value=''
     return
    }
    const switchTo=input.match(/^(?:换成|换到|选择|看看|选)?第([一二三123])个?方案[。！]?$/)
    if(requestPlan.value&&switchTo){
     const n='一二三123'.indexOf(switchTo[1])%3
     if(!solutions.value?.routes[n])return ElMessage.info('当前没有这个方案')
     choice.value=n;q.value='';return
    }
    if(!/^(换掉|去掉|只保留|锁定|解锁)第/.test(input)&&wantsPlan(input,!!requestPlan.value)){await arrange(input);return}
  }
  if(!staffMode.value&&mode.value==='regular'&&!focusId.value&&!loading.value&&!acting.value&&parseSearch(input)){
    const serial=++sequence
    busy.value=true
    status.value='正在核对校园数据'
    try{
      if(await fallback(input,serial,announce)){
        if(q.value.trim()===input)q.value=''
        requestPlan.value=undefined
      }else if(sequence===serial)status.value='校园数据暂时无法同步，输入已保留。'
    }finally{if(sequence===serial)busy.value=false}
    return
  }
  // "查看个人计划" reads the snapshot here. "打开个人计划" navigates to the workspace.
  if(!staffMode.value&&mode.value==='regular'&&!busy.value&&!acting.value&&!loading.value&&/^(我的计划|查看个人计划|保存计划|保存行程)$/.test(input)){
    const write=input.startsWith('保存')
    if(write&&!picks.value.length)return ElMessage.info('请先告诉我怎样安排行程')
    q.value=''
    await personalPlan(write)
    return
  }
  const destination=mode.value==='regular'&&appCommand(s.role,input)
  if(destination&&!busy.value){q.value='';router.push(destination);return}
  memoryHint.value=''
  if(!staffMode.value&&mode.value==='regular'&&/记住|^忘掉/.test(input)){await rememberPreference(input);return}
  if(mode.value==='regular'&&alertsPanel.value&&/^(自动提醒|提醒设置|我的订阅)$|每周.*推荐|有.*活动.*提醒我|活动开始前.*提醒|提前.*提醒我.*(出发|参加)/.test(input)){
    void alertsPanel.value.open(input);return
  }
  if(mode.value==='regular'&&!busy.value&&!loading.value&&!acting.value&&props.todo?.(input)){q.value='';return}
  if(requestPlan.value&&mode.value==='regular'&&!busy.value&&!acting.value&&!loading.value){
    if(/^(都|全部)?(加入日历|导出日历)$/.test(input)&&picks.value.length){exportPlan();q.value='';return}
    const command=input.match(/^(换掉|去掉|只报名|报名|只保留|锁定|解锁|查看)第([一二三123])[场个]$/)
    if(command){
     const index='一二三123'.indexOf(command[2])%3
     const chosen=picks.value[index]
     if(!chosen){ElMessage.warning('当前建议没有这个序号，请核对列表');return}
     q.value=''
     if(command[1].includes('报名'))preview(chosen.id)
     else if(command[1]==='查看')router.push('/events?id='+chosen.id)
     else if(command[1]==='只保留'){locked.value=[chosen.id];excluded.value=s.catalog.filter(x=>x.id!==chosen.id).map(x=>x.id)}
     else if(['锁定','解锁'].includes(command[1])){
      if(locked.value.includes(chosen.id)!==(command[1]==='锁定'))pinStop(chosen.id)
     }else skipStop(chosen.id)
     return
    }
  }
  if(input&&!busy.value&&!acting.value&&!loading.value)requestPlan.value=undefined
  if(mode.value==='regular'&&target.value&&!busy.value&&!loading.value&&!acting.value){
    const kind=localQuestion(input)
    if(kind){q.value='';void answerEvent(kind);return}
  }
  quick.value=''
  const attach=mode.value==='regular' && target.value && !messages.value.length && !input.includes('#') && !/^(推荐|帮我|替我|我要|给我)/.test(input)
  const ask=attach&&input?'关于《'+target.value!.title+'》的活动，'+input:input
  if(ask.length>600&&mode.value==='regular')return ElMessage.warning('加上活动名称后超过 600 字，请缩短问题')
  if (!ask || busy.value || acting.value || loading.value) return
  if(staffMode.value&&mode.value==='regular'&&!cloudConsent.value)return ElMessage.warning(cloud.value?.configured?'请先勾选本次对话的云端授权':'云端问答暂不可用')
  if (!/^[\w-]{1,48}$/.test(scope.value))
    return ElMessage.warning('请先填写资料范围')
  const id = ++sequence
  ctrl = new AbortController()
  busy.value = true
  draft.value = ''
  stages.value=[]
  status.value = '正在检索'
  question.value = ask
  q.value = ''
  const regular = mode.value === 'regular'
  let ok = false
  try {
    await frames(
      regular ? chatApi.value : '/api/ai/chat/stream',
      regular
        ? form({
            cloudConsent:cloudConsent.value&&cloud.value?.configured?cloud.value.provider+'/'+cloud.value.model:'',
            ...(staffMode.value?{}:{interest:prefs.value.paused?'':prefs.value.interest,
            paused:prefs.value.paused?'1':'0',
            gap:prefs.value.paused?'0':String(prefs.value.gap)}),
            q: ask,
            thread: (tid.value ||= crypto.randomUUID()),
            requestId: crypto.randomUUID(),
            revision: revision.value,
          })
        : JSON.stringify({
            question: ask,
            mode: mode.value,
            workflow: workflow.value,
            scope: scope.value,
          }),
      ctrl.signal,
      (f) => {
        if (id !== sequence || ok || ctrl?.signal.aborted) return
        if (f.type === 'delta') draft.value += f.data
        if (f.type === 'status') {
          status.value = f.data
          if(/^正在核对 [1-4] · /.test(f.data))stages.value.push(f.data.slice(5))
        }
        if (f.type === 'done') {
          unavailable.value=false
          ok = true
          messages.value.push({
            ...(regular ? f.data : {}),
            question: ask,
            reply: f.data.reply ?? f.data.answer,
            sources: f.data.sources || [],
          })
          if(regular&&typeof (f.data.reply??f.data.answer)==='string')announce(f.data.reply??f.data.answer,messages.value.length-1)
          hits.value = (f.data.sources || []).map((x: any) => x.chunk)
          if (regular) {
            revision.value++
            if(focusId.value){separate.value=false;try{sessionStorage.setItem(threadKey(),tid.value)}catch{}}
          }
          draft.value = ''
          status.value = ''
        }
      },
      !regular,
    )
    if(!ok && id===sequence)throw new TypeError('incomplete stream')
  } catch (e) {
    if (id === sequence && !ok) {
      if(ctrl.signal.aborted){
        draft.value=''
        if(!q.value)q.value=input
        status.value='已停止。'+(q.value===input?' 输入已保留。':'')
        return
      }
      if(regular && (e as any)?.status===503)unavailable.value=true
      if(regular && !staffMode.value && [502,503,504].includes((e as any)?.status) && await fallback(input,id,announce)){
        draft.value=''
        return
      }
      if(id!==sequence)return
      status.value = (regular && !cloud.value?.configured?'云端问答暂不可用。':regular && !cloudConsent.value?'请先同意本次对话使用云端问答。':ctrl.signal.aborted?'已停止。':e instanceof TypeError?'连接中断，请检查网络。':e instanceof Error ? e.message : '请求失败。') + (!q.value?' 输入已保留。':'')
      draft.value = ''
      if (!q.value) {
        q.value = input
        if((e as any)?.status===503)retryText.value=input
      }
    }
  } finally {
    if (id === sequence) {
      stages.value=[]
  busy.value = false
      if (ok && regular) history()
    }
  }
}
watch([mode,tid],()=>{planVisible.value=false;memoryHint.value=''})
watch(()=>messages.value.length,()=>requestAnimationFrame(()=>{
 const area=document.querySelector('.conversation')
 if(area&&area.clientHeight)area.scrollTop=area.scrollHeight
}))
function fromHome(text:string){
 if(!text||q.value.trim()||busy.value||acting.value||loading.value||focusId.value||mode.value!=='regular')return false
 q.value=text
 void send()
 return true
}
defineExpose({fromHome,ready:computed(()=>!loading.value)})
</script>
<template>
  <div class="pagetitle assistant-heading">
    <h1>活动助手</h1>
    <ReviewTask v-if="!graph&&mode==='regular'&&['club','admin'].includes(s.role)" :key="s.role+s.user+tid" ref="reviewTask"/>
    <AssistantAlerts v-if="!staffMode&&mode==='regular'&&!graph" ref="alertsPanel" @saved="text=>{if(text===q.trim())q=''}"/>
    <el-button v-if="!staffMode&&mode==='regular'&&!graph" @click="memoryOpen=true" >推荐偏好</el-button>
    <el-drawer v-model="memoryOpen" title="小知的推荐偏好" size="min(430px,96vw)">
      <section class="memory-panel">
        <strong>{{prefs.paused?'个性化已暂停':memorySync.enabled?'账号同步已开启':'偏好仅保存在此浏览器'}}</strong>
        <p>查询推荐时，校园服务会按当前设置排序。普通对话仍可使用本轮指定的筛选条件。</p>
        <button class="memory-toggle" :disabled="busy||memorySync.busy" @click="updatePreference({paused:!prefs.paused})">{{prefs.paused?'恢复个性化':'暂停个性化'}}</button>
        <button class="memory-toggle" :disabled="busy||memorySync.busy" @click="updatePreference({quiet:!prefs.quiet})">{{prefs.quiet?'关闭夜间免打扰':'开启夜间免打扰'}}</button>
        <p>夜间免打扰与个人中心共用。北京时间 22:00–08:00 隐藏余位和截止提示，仍会显示冲突。站内消息请在「自动提醒」中管理。</p>
        <h3>优先兴趣</h3>
        <p>先看有余位的活动，再优先展示你喜欢的主题。选择新主题会替换旧设置。</p>
        <div class="memory-choices"><button v-for="v in themes" :key="v" :disabled="busy||memorySync.busy" :aria-pressed="v===prefs.interest" @click="updatePreference({interest:v})">{{v}}</button></div>
        <el-button link :disabled="!prefs.interest||busy||memorySync.busy" @click="rememberPreference('忘掉我的兴趣')">清除兴趣</el-button>
        <h3>活动间隔</h3>
        <div class="memory-choices"><button v-for="v in [0,15,30,60]" :key="v" :disabled="busy||memorySync.busy" :aria-pressed="v===prefs.gap" @click="updatePreference({gap:v})">{{v}} 分钟</button></div>
        <p>暂停后，新推荐不使用兴趣、历史报名偏好和转场设置。仍会排除与已确认或有效预留席位重叠的场次。历史回答保留原内容。</p>
        <small role="status">{{memorySync.busy?'正在同步…':memorySync.message}}</small>
        <el-button type="primary" :disabled="!!q.trim()||busy||acting||loading||!!focusId" @click="memoryOpen=false;askQuick('推荐适合我的活动')">按当前设置推荐</el-button>
      </section>
    </el-drawer>
    <el-button text @click="toggleGuide">{{showGuide?'隐藏形象':'显示小知'}}</el-button>
    <el-button @click="graph = !graph">{{
      graph ? '返回问答' : '知识图谱'
    }}</el-button>
  </div>
  <section class="panel assistant-shell">
    <div class="filters">
      <div class="segmented" aria-label="问答模式">
        <button
          v-for="o in choices"
          :key="o.v"
          :disabled="busy"
          :aria-pressed="mode === o.v"
          @click="mode = o.v"
        >
          {{ o.n }}
        </button>
      </div>
      <el-checkbox
        v-if="mode !== 'regular' && mode!=='work' && !graph"
        :disabled="busy"
        v-model="workflow"
        >允许将问题与引用发送至 Dify</el-checkbox
      ><el-input
        v-if="(mode !== 'regular' && mode!=='work') || graph"
        v-model.lazy="scope"
        placeholder="资料范围"
      /><el-button v-else-if="mode==='regular'" :disabled="busy||loading||acting" @click="archive=true">历史对话</el-button>
      <HelpDesk ref="helpDesk" v-if="calendarOwner&&mode==='regular'&&!graph" :key="calendarOwner"/>
      <el-drawer v-model="archive" title="历史对话" direction="ltr" size="min(420px,94vw)">
        <el-input v-model="term" clearable maxlength="80" placeholder="搜索标题、问题或回答" />
        <p role="status">{{searching?'正在搜索…':searchError||(term.trim()?'最近匹配 · 最多 50 条':'全部对话 · 置顶优先')}}</p>
        <div v-if="!searching&&!searchError" class="archive-list">
          <p v-if="!(term.trim()?matches:recentThreads).length">{{term.trim()?'没有匹配的对话，换个关键词试试。':'暂时没有保存的对话。'}}</p>
          <div class="thread-line" v-for="t in term.trim()?matches:recentThreads" :key="t.id"><button :disabled="managing" :aria-current="tid===t.id" @click="reopen(t.id)">
            <b>{{t.title||'未命名对话'}}</b>
            <small>{{pins.includes(t.id)?'置顶 · ':''}}{{new Date(Number(t.updated_at)).toLocaleDateString('zh-CN')}} · {{t.revision}} 轮</small>
          </button>
          <div class="thread-actions">
            <button :disabled="managing||loading" @click="editThread(t,false)">重命名</button>
            <button :disabled="managing||loading" @click="editThread(t,true)">删除</button>
          </div></div>
        </div>
      </el-drawer>
      <el-button
        v-if="mode === 'regular' && !graph"
        :disabled="busy || acting || loading"
        @click="fresh"
        >新对话</el-button><el-button v-if="mode==='regular'&&threads.some(x=>x.id===tid)" :disabled="loading || busy" @click="pinThread">{{pins.includes(tid)?'取消置顶':'本机置顶'}}</el-button
      >
    </div>
    <Graph
      v-if="graph" 
      :scope="scope"
      :hits="hits"
      :question="s.catalog.find(e=>e.id===Number(route.query.event))?.title || question"
    /><WorkQueue v-else-if="mode==='work'" :key="s.user+s.role"/><template v-else
      ><div class="conversation">
        <section v-if="focusId && mode==='regular'" class="consult">
          <header><strong>当前场次</strong><el-button link @click="unpinContext">移除场次</el-button></header>
          <template v-if="target">
            <h3>{{ displayCopy(target.title) }}</h3>
            <div v-if="linked.length" class="event-trail">
              <label>本场记录
                <select aria-label="本场记录" :value="tid" :disabled="busy||loading||acting||!!q" @change="resumeEvent(($event.target as HTMLSelectElement).value)">
                  <option v-if="!linked.some(t=>t.id===tid)" :value="tid" disabled>新对话</option>
                  <option v-for="(t,i) in linked" :key="t.id" :value="t.id">{{i===0?'最近 · ':''}}{{shanghai(Number(t.updated_at)/1000)}} · {{t.revision}} 轮 · {{t.title}}</option>
                </select>
              </label>
            </div>
            <p>{{shanghai(target.starts)}} · {{ displayCopy(target.place) }}</p>
            <p>{{mySeat?'已有参与记录':at<Number(target.register_at||0)?'报名尚未开放':at>=target.deadline?'报名已截止':seats?'剩余 '+seats+' 席':'名额已满'}} · 报名截止 {{shanghai(target.deadline)}}</p>
            <div class="fact-picker" aria-label="查本场活动">
              <button v-for="key in ['时间','地点','截止','余位','冲突']" :key="key" :aria-pressed="quick===key" @click="answerEvent(key)">{{key}}</button>
            </div>
            <p v-if="factAnswer" class="fact-answer" aria-live="polite">场次 #{{target.id}} · {{factAnswer}}</p>
            <p v-else-if="overlaps.length"  class="conflict-note">行程重叠 · {{overlaps.map(o=>o.title).join('、')}}</p>
            <p v-else>与已报名和有效预留的活动时间无冲突。</p>
            <div class="consult-actions">
              <el-button v-if="messages.length" :disabled="busy||acting||loading||!!q" @click="newEventChat()">本场新对话</el-button>
              <el-button v-if="!mySeat&&seats&&at>=Number(target.register_at||0)&&at<target.deadline&&!overlaps.length" type="primary" :disabled="busy||acting||loading||s.busy" @click="preview(target.id)">预览报名</el-button>
              <el-button @click="router.push('/events?id='+target.id)">查看活动详情</el-button>
              <el-button @click="router.push({path:'/map',query:{venue:target.place}})">查看路线</el-button>
              <el-button :disabled="busy||acting||loading" @click="askQuick('推荐'+target.place+'有余位的活动')">同场馆推荐</el-button>
            </div>
          </template>
          <p v-else>{{s.busy?'正在同步活动…':'当前活动已结束或暂不可用'}}</p>
        </section>
        <div v-if="!requestPlan && !messages.length && !busy && !(focusId&&mode==='regular')" class="greeting">
          <span v-if="showGuide" class="campus-guide" aria-hidden="true"></span>
          <h2>{{mode==='regular'?(staffMode?roleGuide[0]+' · 需要什么帮助？':'今天想参加什么活动？'):'想从资料里了解什么？'}}</h2>
          <p v-if="mode!=='regular'">范围 · {{scope==='personal'?'个人资料':scope}}</p>
        </div>
        <div v-if="busy && !draft" class="asking" role="status"><span v-if="showGuide" class="campus-guide thinking"></span>正在处理你的问题…</div>
        <div
          class="suggestions"
          v-if="mode === 'regular' && !busy && !messages.length && !q && !focusId && !requestPlan"
        >
          <el-button
            v-for="prompt in staffMode ? roleGuide.slice(1) : [
              '未来七天帮我排行程',
              '推荐有余位的活动',
              '推荐周末的运动活动',
              '推荐阅读活动',
            ]"
            :key="prompt"
            :disabled="loading"
            @click="staffMode?q=prompt:askQuick(prompt)"
            >{{ prompt }}</el-button
          >
        </div>
        <el-button v-if="mode==='regular'&&s.role==='student'&&!focusId&&!requestPlan&&!planVisible" :loading="savingPlan" :disabled="busy||loading||acting" @click="personalPlan(false)">查看并继续上次行程</el-button>
        <article v-for="(m, i) in messages" :key="i">
          <p class="bubble">{{ m.question }}</p>
          <small v-if="staffMode&&mode==='regular'">{{roleGuide[0]}} · {{m.facts?.[0]?.reviewPlan?'办理指引':'只读建议'}}</small>
          <span v-if="showGuide && m.booking" class="campus-guide miniature" :class="m.booking.status==='booked'?'celebrate':'notice'"></span><div v-if="joint(m)" class="reply joint">
            <section v-for="part in blocks(m.reply)" :key="part.title">
              <strong>{{part.title}}</strong>
              <div v-for="(line,k) in part.lines" :key="k" class="joint-row">
                <span>{{line.replace(/^• /,'')}}</span>
                <template v-if="rowFact(m,line)">
                  <button @click="router.push('/events?id='+rowFact(m,line).id)">详情</button>
                  <button v-if="part.title.includes('可选活动')" :disabled="busy||acting||loading" @click="preview(rowFact(m,line).id)">核对报名</button>
                </template>
              </div>
            </section>
          </div><ChatMarkdown v-else :text="m.reply" />
          <div v-if="staffMode&&mode==='regular'&&m.facts?.[0]?.reviewPlan&&['club','admin'].includes(s.role)" class="review-link">
            <strong>{{s.role==='club'?'社团送审':'校方审批'}} · {{m.facts[0].reviewPlan.target||'选择申请'}}</strong>
            <el-button type="primary" :disabled="busy||loading" @click="reviewTask?.follow(m.facts[0].reviewPlan)">查看匹配申请</el-button>
          </div>
          <WorkEvidence v-if="staffMode && mode==='regular' && m.reply" :role="s.role" :snapshot="m.facts?.[0]?.workSnapshot"/>
          <div v-if="!staffMode && m.nextAction && m.nextAction.type !== 'none'" class="agent-next-action" aria-live="polite">
            <span>{{ m.nextAction.requiresConfirmation ? '请核对后再继续' : '下一步' }}</span>
            <el-button
              v-if="m.nextAction.type === 'openRecommendations'"
              type="primary" link
              :disabled="busy || loading"
              @click="askQuick('请解释刚才推荐的活动依据')"
            >{{ m.nextAction.label }}</el-button>
            <el-button
              v-else-if="m.nextAction.type === 'openSchedule'"
              type="primary" link
              @click="router.push('/events?wallet=1&calendar=1')"
            >{{ m.nextAction.label }}</el-button>
          </div>
          <ActionCards v-if="!staffMode && mode==='regular'" :cards="normalizedCards(m)" @action="runActionCard" />
          <el-button link v-if="m.reply" @click="speak(m.reply,i)">{{reading===i?'停止朗读':'朗读回答'}}</el-button>
          <el-button link v-if="m.reply"  @click="copyReply(m.reply)">复制回答</el-button>
          <el-button link v-if="m.question" :disabled="busy||!!q" @click="q=m.question">重新编辑</el-button>
          <template v-if="!staffMode && mode === 'regular'">
            <div
              v-for="fact in joint(m)?[]:m.facts?.filter((f: any) => f.id && f.title)"
              :key="fact.id"
              class="assistant-event"
            >
              <div>
                <strong>{{ displayCopy(fact.title) }}</strong>
                <el-button v-if="fact.place" type="primary" link @click.stop="router.push({path:'/map',query:{venue:fact.place}})">查看位置</el-button>
                <el-button v-if="fact.place" type="primary" link @click.stop="openVenueRoute3D(fact.place, fact.from)">3D 路线</el-button>
                <template v-if="fact.reason">
                  <p>{{ fact.reason }} · {{ fact.schedule }}</p>
                  <p>
                    {{
                      fact.registered
                        ? '已有报名记录'
                        : !fact.open
                          ? '不在报名时间内'
                          : fact.free
                            ? '余位 ' + fact.free + ' 个'
                            : '正式席位已满'
                    }}
                    · {{ fact.checked }} 核对
                  </p>
                </template>
                <p>
                  {{ displayCopy(fact.place) }} · {{ fact.starts }}
                  <span v-if="fact.ends">至 {{ fact.ends }}</span>
                </p>
              </div>
              <el-button @click="router.push('/events?id=' + fact.id)"
                >活动详情</el-button
              >
              <el-button
                v-if="
                  (!m.booking &&
                    (!fact.reason ||
                      (fact.open &&
                        fact.free > 0 &&
                        !fact.conflict &&
                        !fact.registered))) ||
                  [
                    'expired',
                    'changed',
                    'dismissed',
                    'full',
                    'conflict',
                  ].includes(m.booking?.status)
                "
                :disabled="busy || acting || loading"
                @click="preview(fact.id)"
                >核对报名</el-button
              >
              <div
                v-if="m.booking?.event === fact.id"
                class="assistant-receipt"
                aria-live="polite"
              >
                <template v-if="m.booking.status === 'pending'">
                  <p>
                    请在
                    {{
                      new Date(m.booking.expires * 1000).toLocaleString(
                        'zh-CN',
                        { hour12: false },
                      )
                    }}
                    前确认。仅申请正式席位，不自动候补。同一对话再次申请会替换这张待确认卡。
                  </p>
                  <el-button
                    type="primary"
                    :disabled="busy || acting || loading"
                    @click="decide(m, false)"
                    >确认报名</el-button
                  >
                  <el-button
                    :disabled="busy || acting || loading"
                    @click="decide(m, true)"
                    >暂不报名</el-button
                  >
                </template>
                <strong v-else
                  >本次办理结果 ·
                  {{ states[m.booking.status] || '请查看活动详情' }}</strong
                >
              </div>
            </div>
            <div
              class="suggestions"
              v-if="m.filters && i === messages.length - 1 && !busy"
            >
              <el-button
                v-for="text in [
                  '只看有余位的',
                  '换成明天',
                  '不限时间',
                  '不限场馆',
                  '不限主题',
                ]"
                :key="text"
                :disabled="loading || acting"
                @click="askQuick(text)"
                >{{ text }}</el-button
              >
            </div>
          </template>
          <el-button
            v-for="c in m.sources"
            :key="c.ref"
            link
            type="primary"
            @click="sources = c"
            >[{{ c.ref }}] {{ c.heading || c.location }}</el-button
          >
        </article>
        <section v-if="planVisible&&mode==='regular'" class="consult saved-plan">
          <header>已保存的计划 · 不代表报名<el-button link @click="planVisible=false">收起计划</el-button></header>
          <template v-if="savedSnapshot?.journey && savedSnapshot.journey.expires>at">
            <p>{{savedSnapshot.journey.label}} · {{savedSnapshot.gap}} 分钟转场 · {{shanghai(savedSnapshot.journey.expires)}} 前可继续</p>
            <el-button type="primary" :disabled="busy||!!q||savingPlan" @click="arrange('继续上次行程',true,true,undefined,savedSnapshot.revision)">按上次条件继续</el-button>
          </template>
          <p v-else-if="savedSnapshot?.journeyExpired||savedSnapshot?.journey">上次条件已失效，仍可查看原安排。</p>
          <el-button v-if="savedPlan.length" :disabled="busy||!!q||savingPlan" @click="arrange('重排已保存的计划',true,true)">检查并重排</el-button>
          <p v-if="!savedPlan.length">还没有保存的活动计划。</p>
          <p v-for="e in savedPlan" :key="e.id">{{ displayCopy(e.title) }} · {{shanghai(e.starts)}} · {{ displayCopy(e.place) }}
            <small v-if="!s.catalog.some(x=>x.id===e.id&&x.revision===e.revision&&x.phase==='live'&&x.starts>at)">（已变化或已开始，请重新核对）</small>
          </p>
        </section>
        <section v-if="requestPlan" ref="schedule" class="consult itinerary-chat" :aria-busy="busy">
          <header><strong>我的行程建议</strong><el-button link :disabled="busy" @click="requestPlan=undefined">收起建议</el-button></header>
          <div v-if="pausedGoal" class="consult-actions">
            <span>本轮条件暂存于当前对话，重新核对后继续。</span>
            <el-button :disabled="busy||savingPlan||loading||acting" @click="refreshPlan">继续安排</el-button>
          </div>
          <template v-else>
          <PlanCoach v-if="planContext" ref="coach" :rows="pickedRoute?.rows??[]" :picks="picks" :context="planContext"
            :disabled="busy||savingPlan||acting||loading" :quiet="prefs.quiet" :locked="locked" :stale="planStale"
            :interest="prefs.paused||requestPlan.theme?'':prefs.interest" :saved="!!planReceipt&&planReceipt===selectionKey"
            @pause="pausedGoal=true" @preferences="memoryOpen=true" @refresh="refreshPlan" @reminder="alertsPanel?.open()" @skip="skipStop"/>
          <small>{{via}} · 校园系统核对余位与步行路线</small>
          <p>{{days[requestPlan.day]}} · {{requestPlan.period||'全天'}} · {{requestPlan.theme||'不限主题'}}{{requestPlan.avoid?'，排除'+requestPlan.avoid:''}} · 间隔 {{requestPlan.gap}} 分钟</p>
          <p v-if="!prefs.paused&&prefs.interest&&!requestPlan.theme">优先安排{{prefs.interest}}活动。</p>
          <div v-if="exact" class="window-line" aria-label="精确时段">
            <strong>可用时间 · 北京时间</strong>
            <span v-if="exact.departAt">{{shanghai(exact.departAt)}} {{exact.from||''}}出发</span>
            <span v-if="exact.arriveBy">{{shanghai(exact.arriveBy)}} 前{{exact.to?'到'+exact.to:'结束'}}</span>
            <el-button link :disabled="busy||savingPlan" @click="clearExact">清除精确时段</el-button>
          </div>
          <small v-if="slots.length">已核对 {{slots.length}} 条本机日程。无场馆的时段只核对时间。</small>
          <label><input type="checkbox" :disabled="busy||savingPlan" v-model="avoidSteps"> 避开已标注台阶</label>
          <small v-if="avoidSteps">路径中断时不安排连续转场。入口及现场通行条件仍需核实。</small>
          <div class="plan-diff" v-if="priorPlan&&comparison">
            <strong>以已保存的第 {{priorPlan.revision}} 版为基础</strong>
            <p v-for="row in priorIssues" :key="row.old.id">{{row.old.title}} · {{row.reasons.join('，')}}</p>
            <template v-if="picks.length">
             <p v-if="comparison.kept.length">保留 · {{comparison.kept.map(e=>e.title).join('、')}}</p>
             <p v-if="comparison.updated.length">按最新信息调整 · {{comparison.updated.map(e=>e.title).join('、')}}</p>
             <p v-if="comparison.added.length">新增 · {{comparison.added.map(e=>e.title).join('、')}}</p>
             <p v-if="comparison.removed.length">移出计划 · {{comparison.removed.map(e=>e.title).join('、')}}</p>
            </template>
            <small>保留能衔接的原场次，最多新增三场。日期范围外的安排保留原记录。确认前不修改计划。</small>
          </div>
          <p v-if="patchPlan.preserveIds.length">另有 {{patchPlan.preserveIds.length}} 场保留原记录，未计入本次建议，请核对票夹和变更。</p>
          <p v-if="patchPlan.error" role="alert">{{patchPlan.error}}</p>
          <div v-if="locked.length" class="consult-actions">
            <el-button v-for="id in locked" :key="id" :disabled="savingPlan||busy" @click="pinStop(id)">解锁 · {{s.events.find(e=>e.id===id)?.title||priorPlan?.saved.find(e=>e.id===id)?.title||'场次 '+id}}</el-button>
          </div>
          <p v-if="solutions?.conflicts.length" role="alert">忙碌时段与已有票据冲突，请到票夹核对：{{solutions.conflicts.join('、')}}。未自动退票。</p>
          <p v-if="solutions?.disconnected">部分场馆之间缺少可核对的步行路线，已分开推荐。</p>
          <div class="strategy179" role="group" aria-label="安排偏好">
            <button v-for="(label,key) in {interest:'兴趣优先',walk:'少走路',margin:'转场从容'}" :key="key" type="button" :disabled="savingPlan||busy" :aria-pressed="strategy===key" @click="strategy=key">{{label}}</button>
          </div>
          <small>{{strategy==='interest'?'保留原安排，优先选择感兴趣的活动。':strategy==='walk'?'优先保留原安排，场次数相同时缩短步行。':'优先保留原安排，场次数相同时减少余量不足五分钟的转场。'}}</small>
          <TransferReview v-if="distance" :rows="pickedRoute?.rows??[]" :distance="distance" :gap="requestPlan.gap" :before="beforeRoad" :blocked="blockedRoad" @simulate="tryClosure" @restore="restoreRoad"/>
          <div class="route-options" v-if="solutions?.routes.length">
            <button v-for="(r,n) in solutions.routes" :key="n" :aria-pressed="n===choice" :disabled="busy" @click="choice=n">
              <strong>{{n===0?(priorPlan?'优先保留原安排':'首选行程'):'备选 '+n}} · {{r.count}} 场</strong>
              <span class="route-titles">{{r.rows.filter(x=>!x.fixed).map(x=>x.title).join(' → ')}}</span>
              <span>{{r.rows.length>1?'转场约 '+Math.ceil(r.walk/60)+' 分钟':'无需转场'}}</span>
            </button>
          </div>
          <div v-if="pickedRoute && solutions?.fixed" class="fixed-line">
            已避开报名及有效预留
            <span v-for="e in pickedRoute.rows.filter(x=>x.fixed)" :key="e.id">{{shanghai(e.starts)}} · {{ displayCopy(e.title) }}</span>
          </div>
          <p v-if="!picks.length" role="status">暂无符合条件的场次。{{solutions?.error}}</p>
          <div v-for="(e,index) in picks" :key="e.id" class="pick">
            <small>第 {{index+1}} 场 · 余 {{e.capacity-e.booked-Number(e.offered||0)}} 席</small>
            <h3><strong>{{ displayCopy(e.title) }}</strong></h3><p>{{shanghai(e.starts)}} — {{shanghai(e.ends)}} · {{ displayCopy(e.place) }}</p>
            <div class="consult-actions">
              <el-button type="primary" :disabled="!!q||s.busy||loading||acting||busy" @click="preview(e.id)">预览报名</el-button>
              <el-button @click="router.push('/events?id='+e.id)">查看详情</el-button>
              <el-button link :disabled="busy" @click="pinStop(e.id)">{{locked.includes(e.id)?'解除锁定':'锁定这场'}}</el-button>
              <el-button link :disabled="busy" @click="skipStop(e.id)">换掉这场</el-button>
            </div>
          </div>
          <div class="consult-actions">
            <el-button v-if="picks.length" type="primary" plain :disabled="busy||!!blockedRoad||planStale" :loading="savingPlan" @click="personalPlan(true)">保存计划</el-button>
            <el-button v-if="picks.length&&!blockedRoad&&!planStale" link @click="exportPlan">导出日历</el-button>
            <el-button link @click="personalPlan(false)">查看个人计划</el-button>
          </div>
          <small>已避开接受的岗位时段。仅在确认后更新个人计划，不报名、不占座。未接入教务课表。</small>
          <div class="consult-actions">
            <el-button v-for="(slot,i) in busySlots" :key="slot.day+slot.period" :disabled="busy" @click="busySlots.splice(i,1)">{{days[slot.day]}}{{slot.period}}忙碌 ×</el-button>
            <el-button v-if="locked.length" link :disabled="busy" @click="locked=[]">解除全部锁定</el-button>
            <el-button v-if="excluded.length" link :disabled="busy" @click="excluded=[]">恢复已排除活动</el-button>
            <el-button v-for="x in ['换成明天','不限时段','不限主题','未来七天']" :key="x" size="small" :disabled="busy||!!q" @click="arrange(x,true)">{{x}}</el-button>
          </div>
          <details class="route-note" :open="!picks.length"><summary>筛选说明与限制</summary>
            <p v-for="[label,count] in solutions?.counts" :key="label">{{label}} · {{count}} 场</p>
            <p>按北京时间的开始时段筛选，最多新增三场。间隔为步行之外的缓冲。跨日相隔至少四小时按重新出发计算。以每秒 1.2 米估算步行，入口或路径未核实时不拼接跨馆行程。已报名与有效预留作为固定日程，不替你取消。</p>
          </details>
          <small>可以追问“改成下午”“间隔半小时”“周五下午有课”或“如果第一场延长半小时呢”。</small>
          </template>
        </section>
        <div class="runlog" v-if="busy" data-testid="chat-progress">
          <strong role="status">{{draft?'正在整理回答':stages.at(-1)||'正在处理问题'}}</strong>
          <small aria-hidden="true">已用 {{elapsed}} 秒</small>
          <details v-if="stages.length>1"><summary>查看查询步骤</summary>
            <ol><li v-for="(step,k) in stages" :key="k">{{step}}</li></ol>
          </details>
          <span v-if="elapsed>=8&&!draft" role="status">等待时间较长，可停止后重试。</span>
        </div>
        <p v-if="busy" class="bubble">{{ question }}</p>
        <p class="reply" aria-live="polite">{{ draft }}</p>
        <section ref="rescuePanel" v-if="rescue" class="rescue" role="status">
          <small>本次仅查询校园信息</small>
          <h3>{{rescue.question}}</h3>
          <p>{{rescue.answer}}</p>
          <div class="trip" v-if="rescue.links.length">
            <el-button :disabled="busy" @click="arrangeList(minutes)">{{tripPlan?'重新核对':'帮我排行程'}}</el-button>
            <template v-if="tripPlan">
              <b>建议新增 {{tripPlan.count}} 场</b>
              <span>转场预留</span><button type="button" class="gap-choice" v-for="m in [0,10,15,20,30,60]" :key="m" :aria-pressed="m===minutes" :disabled="busy" @click="arrangeList(m)">{{m}} 分钟</button>
              <small>只排当前列表，优先保留已确认活动，结合偏好推荐最多三场。未提交报名，资格以预览为准。</small>
            </template>
          </div>
          <div class="result-row" v-for="(e,i) in rescue.links" :key="e.id">
            <button @click="router.push('/events?id='+e.id)">{{i+1}}. {{ displayCopy(e.title) }}&nbsp;→<span v-if="tripPlan" class="trip-note">{{tripPlan.notes.get(e.id)||"已不可见，请重新查询"}}</span></button>
            <button :disabled="busy" @click="checkListed(i)">查余位</button>
          </div>
          <section v-if="inspected" class="selected-session">
            <small v-if="recognized">{{recognized}}</small><strong>{{ displayCopy(inspected.title) }} · {{ displayCopy(inspected.place) }}</strong>
            <p>{{ displayCopy(inspected.summary) }}</p>
            <el-button @click="router.push('/events?id='+inspected.id)">活动详情</el-button>
            <el-button type="primary" @click="preview(inspected.id)">报名预览</el-button>
            <small>预览不会提交报名</small>
          </section>
          <div class="refine" v-if="filter && !busy && !rescue.answer.startsWith('我是')">
            <button v-for="d in ['今天','明天','未来七天']" :key="d" :aria-pressed="filter.day===d" @click="askQuick(d+'呢')">{{d}}</button>
            <button v-if="filter.day!=='行程'" :aria-pressed="filter.space" @click="askQuick(filter.space?'取消筛选':'只看有余位')">只看有余位</button>
          </div>
          <el-button @click="router.push('/events')">浏览活动</el-button>
          <el-button @click="router.push('/events?wallet=1')">我的票夹</el-button>
        </section>
        <small v-if="!retryText" role="status">{{ status }}</small>
      </div>
      <small v-if="memoryHint" role="status">{{memoryHint}}</small>
      <div class="refine" v-if="!staffMode && previous && !rescue && mode==='regular'&&!focusId&&!busy">
        <button @click="resumeSearch" :disabled="loading||acting||!!q.trim()">继续查询 · {{previous.day}}{{previous.space?' · 有余位':''}}</button>
        <button @click="forgetFilter">清除</button>
      </div>
      <details v-if="mode==='regular'&&cloud" class="cloud-status" :open="cloud.configured&&!cloudConsent">
        <summary>{{cloud.configured?(cloudConsent?'已授权本会话':'等待授权'):'云端问答暂不可用'}}</summary>
        <div class="cloud-check">
          <span>{{cloud.lastSuccess?'上次成功回答 · '+new Date(cloud.lastSuccess).toLocaleString('zh-CN'):cloud.configured?'尚无回答记录':'基础查询可用'}}</span>
          <el-button link type="primary" :loading="checkingCloud" :disabled="busy" @click="refreshCloud">刷新配置</el-button>
        </div>
        <p v-if="!cloud.configured">{{staffMode?'可先前往业务页面查询。':'仍可输入“今天有哪些活动”或“我的行程”。'}}</p>
        <label v-else><input type="checkbox" v-model="cloudConsent" /> 同意将本次问题、最近五轮对话和{{staffMode?'当前角色的工作汇总':'相关校园查询结果'}}发送至 {{cloud.provider}}。请勿输入敏感资料。取消勾选后不再发送新问题。{{staffMode?'':'行程解析仅发送当轮要求。'}}</label>
      </details>
      <div class="ask-box"  @keydown.esc.stop="toolsOpen=false">
        <div v-if="retryText" class="recovery" role="status">
          <span>{{status}}</span>
          <button type="button" @click="send" :disabled="busy||loading||acting"><RotateCcw :size="14"/>重新发送</button>
        </div>
        <div class="ask-tools">
          <button type="button" :aria-expanded="toolsOpen" @click="toolsOpen=!toolsOpen"><Paperclip :size="15"/>图片与资料<ChevronDown :size="14"/></button>
          <button v-if="calendarOwner&&mode==='regular'&&!focusId" type="button" :disabled="busy||savingPlan" @click="calendarOpen=true">我的日历{{slots.length?' · '+slots.length:''}}</button>
          <span v-if="unavailable" class="degraded">自由问答暂不可用</span>
          <Dictation :key="mode+scope+tid" v-model="q" :limit="mode==='regular'?600:1200" :disabled="busy||loading||acting"/>
        </div>
        <div v-show="toolsOpen" class="extra-tools">
          <ImageReader v-model="q" :limit="mode==='regular'?600:1200"/>
          <el-button link @click="router.push('/knowledge')">打开资料库</el-button>
        </div>
        <section class="read-aloud" aria-label="小知的声音">
          <button v-if="mode==='regular'" type="button" role="switch" aria-label="自动语音回答" :aria-checked="auto" @click="voice.toggle">
            <i aria-hidden="true"></i>自动语音回答
          </button>
          <button type="button" :aria-expanded="voicePanel" @click="voice.refresh();voicePanel=!voicePanel"><AudioLines :size="16"/>音色</button>
          <template v-if="reading!==-1">
            <button type="button" @click="voice.pause"><component :is="paused?Play:Pause" :size="14"/>{{paused?'继续':'暂停'}}</button>
            <button type="button" @click="stopReading"><Square :size="13"/>停止播放</button>
          </template>
          <small v-if="auto&&mode==='regular'&&!voicePanel&&reading===-1">仅播新回答</small>
          <div v-if="voicePanel" class="voice-options">
            <template v-if="available">
              <button type="button" @click="voice.girl">内置少女音</button>
              <select aria-label="朗读速度" :value="rate" @change="voice.configure('',Number(($event.target as HTMLSelectElement).value))">
                <option v-for="(name,speed) in {'0.85':'舒缓','1':'常速','1.15':'轻快','1.3':'快速'}" :key="speed" :value="speed">{{name}}</option>
              </select>
              <button type="button" @click="sampleVoice"><Play :size="14"/>试听</button>
              <small>使用项目内置中文少女音。自动播放仅在本次使用小知时生效，资料问答需手动播放。公共场合建议戴耳机。</small>
            </template>
            <small v-else>{{voice.unavailable}} <button type="button" @click="voice.refresh">重新检查</button></small>
          </div>
        </section>
      <aside v-if="localHelp" class="help-transfer">
        <span>{{localHelp.explicit?'发送只会打开求助草稿':'想找人一起弄懂这道题？'}}</span>
        <button type="button" :disabled="busy||loading||acting" @click="transferHelp">转为私密求助草稿</button>
      </aside>
      <form class="composer" style="scroll-margin-bottom:96px" @submit.prevent="send">
        <el-input
          v-model="q"
          :disabled="loading||acting"
          type="textarea"
          :autosize="{minRows:2,maxRows:5}"
          :maxlength="mode === 'regular' ? 600 : 1200"
          :placeholder="staffMode&&mode==='regular'?'询问工作进度，或请小知起草建议':'问小知，或输入「今天有哪些活动」'"  aria-label="给小知发消息"
          @keydown="inputKey"
        /><el-button v-if="busy" @click="ctrl?.abort()">停止</el-button
        ><el-button
          v-else
          type="primary"
          native-type="submit"
          :disabled="!q.trim() || loading || acting"
          >发送</el-button
        >
      </form></div></template
    >
  </section>
  <el-dialog v-if="calendarOwner" v-model="calendarOpen" append-to-body title="日历与空闲时间" width="min(640px,94vw)" destroy-on-close>
    <CalendarImport :key="calendarOwner" :slots="slots" @change="setCalendar"/>
    <label><input type="checkbox" v-model="rememberSlots" @change="rememberCalendar">在本标签页保留忙碌时段，供首页核对行程，退出账号时清除</label>
    <p>只用于小知当前行程建议，不会发给云端助手或同步到手机。</p>
    <template #footer><el-button type="primary" @click="calendarOpen=false">完成核对</el-button></template>
  </el-dialog>
  <el-dialog :model-value="!!sources" @close="sources = null" title="引用依据"
    ><template v-if="sources"
      ><h3>{{ sources.heading || sources.document }}</h3>
      <p>{{ sources.location }} · 版本 {{ sources.version }}</p>
      <blockquote>{{ sources.text }}</blockquote><el-button v-if="sources.document" @click="router.push({path:'/knowledge',query:{scope,id:sources.document}});sources=null">打开引用文件</el-button><el-button v-if="props.todo" @click="draftSource">从原文起草待办</el-button></template>
    ></el-dialog
  >
</template>

<style scoped>
.help-transfer{display:flex;gap:8px;flex-wrap:wrap;align-items:center;font-size:14px;color:var(--el-text-color-regular)}
.help-transfer button{min-height:44px;background:var(--el-fill-color-light);border:1px solid var(--el-border-color);border-radius:10px;color:var(--el-color-primary);padding:0 12px;font:inherit;cursor:pointer}
.review-link{display:flex;align-items:center;flex-wrap:wrap;gap:10px;overflow-wrap:anywhere;margin-block:12px}
.pick{border-top:1px solid var(--line);margin:16px 0;padding-top:12px}
.plan-diff{border-left:3px solid var(--el-color-primary);background:var(--el-fill-color-light);padding:12px 16px;margin:12px 0;font-size:14px}
.assistant-heading.pagetitle{justify-content:flex-start;flex-wrap:wrap;gap:8px}
.assistant-heading h1{white-space:nowrap;margin-right:auto}
.assistant-heading :deep(.el-button){margin-left:0}
.assistant-shell .itinerary-chat{max-width:920px;margin-inline:auto}
.route-options .route-titles{font-weight:600;font-size:14px;line-height:1.45;overflow-wrap:anywhere}
.strategy179{display:flex;gap:4px;flex-wrap:wrap;border-bottom:1px solid var(--line);margin:14px 0 6px}
.strategy179 button{font:inherit;background:none;border:0;padding:9px 12px;border-bottom:2px solid transparent;color:var(--muted);cursor:pointer}
.strategy179 [aria-pressed=true]{border-color:currentColor;color:var(--el-color-primary);font-weight:650}
.window-line{display:flex;gap:8px 14px;align-items:center;flex-wrap:wrap;padding:12px 0;border-block:1px solid var(--line);margin:12px 0;font-size:14px}
.route-options button{min-width:0}
@media(max-width:720px){
 .assistant-heading.pagetitle{gap:5px;margin-bottom:10px}
 .assistant-heading h1{flex-basis:100%;font-size:20px;line-height:1.4;margin-bottom:4px}
 .assistant-heading :deep(.el-button){font-size:13px;padding-inline:7px;flex:auto}
 .assistant-shell .filters{gap:6px;margin-bottom:0;min-width:0}
 .assistant-shell .segmented{display:flex;flex:1 1 100%;gap:0;justify-content:space-between}
 .assistant-shell .segmented button{font-size:13px;padding:7px 3px;flex:auto}
 .assistant-shell .itinerary-chat{padding:12px}
 .assistant-shell .pick{margin:10px 0;padding-top:8px}
 .assistant-shell .consult-actions{margin-top:8px;gap:7px}
 .assistant-shell .consult-actions :deep(.el-button){padding-inline:6px}
 :global(.learner .zx-full .assistant-shell .conversation){max-height:clamp(165px,calc(100dvh - 505px),46dvh)}
}
.route-options{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(130px,100%),1fr));gap:8px;margin:12px 0}
.route-options button{background:var(--surface);border:1px solid var(--line);font:inherit;font-size:14px;border-radius:12px;color:inherit;text-align:left;padding:12px;cursor:pointer}
.route-options button[aria-pressed=true]{border-color:var(--el-color-primary);color:var(--el-color-primary);background:var(--el-color-primary-light-9)}
.route-options span,.fixed-line span{display:block;font-size:13px;margin-top:5px}
.route-note,.fixed-line{font-size:13px;color:var(--muted);margin:12px 0;line-height:1.6}
.route-note summary{cursor:pointer}
.itinerary-chat small{color:var(--muted);line-height:1.6}

.event-trail label{display:grid;grid-template-columns:auto minmax(0,1fr);align-items:center;gap:10px;font-size:13px}
.event-trail select{width:100%;background:var(--surface);color:inherit;border:1px solid var(--line);border-radius:8px;padding:8px 6px}

.fact-picker{display:flex;gap:5px;flex-wrap:wrap;margin:12px 0}
.fact-picker button{flex:auto;min-height:36px;background:var(--el-fill-color-light);color:inherit;border:1px solid var(--line);border-radius:9px;font:inherit;font-size:13px;cursor:pointer}
.fact-picker button[aria-pressed=true]{background:var(--el-color-primary);color:white}
.consult .fact-answer{padding:10px;border-left:3px solid var(--el-color-primary);background:var(--el-fill-color-light)}

.consult{padding:16px;border:1px solid var(--line);border-radius:16px;background:var(--surface);margin-bottom:16px;overflow-wrap:anywhere}
.consult header,.consult-actions{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
.consult header{justify-content:space-between;color:var(--el-color-primary);font-size:14px}
.consult p{font-size:14px;line-height:1.6;margin:6px 0}
.consult h3{margin:8px 0}
.consult-actions{margin-top:14px}
.consult-actions .el-button{margin:0}
.conflict-note{color:var(--el-color-danger)}

.suggestions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin: 14px 0;
}
.suggestions .el-button {
  margin: 0;
}
.assistant-event {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 12px;
  padding: 16px 0;
  border-top: 1px solid var(--el-border-color);
}
.assistant-event > div:first-child {
  flex: 1 1 240px;
}
.assistant-event p {
  font-size: 14px;
  margin: 5px 0;
  color: var(--el-text-color-regular);
}
.assistant-event .el-button {
  margin: 0;
}
.assistant-receipt {
  width: 100%;
  background: var(--el-fill-color-light);
  border-radius: 10px;
  padding: 12px;
}
.assistant-receipt .el-button {
  margin: 6px 8px 0 0;
}
.agent-next-action{display:flex;align-items:center;gap:10px;flex-wrap:wrap;margin:8px 0;padding:8px 10px;border:1px solid var(--line);border-radius:10px;background:var(--el-fill-color-lighter);font-size:13px;color:var(--muted)}
.agent-next-action .el-button{margin:0}


.rescue{padding:16px;margin:12px 0;background:var(--surface);border:1px solid var(--line);border-radius:16px;line-height:1.65;overflow-wrap:anywhere}
.rescue h3{font-size:16px;margin:8px 0}
.rescue button:not(.el-button){display:block;scroll-margin-block:90px;background:none;color:var(--el-color-primary);border:0;padding:8px 0;text-align:left;cursor:pointer}


.read-aloud,.voice-options{display:flex;gap:5px 10px;flex-wrap:wrap;align-items:center;min-width:0;font-size:13px}
.read-aloud{margin:3px 0 6px}
.read-aloud button,.voice-options select{display:inline-flex;align-items:center;gap:5px;border:0;border-radius:8px;background:transparent;color:inherit;font:inherit;cursor:pointer;min-height:44px;padding:3px}
.read-aloud button:hover,.read-aloud button[aria-expanded=true]{background:var(--el-fill-color-light)}
.read-aloud button[role=switch] i{display:block;border-radius:16px;width:30px;height:18px;background:var(--el-text-color-secondary);padding:3px;box-sizing:border-box}
.read-aloud button[role=switch] i:after{content:'';display:block;background:#fff;border-radius:50%;width:12px;height:12px}
.read-aloud button[aria-checked=true] i{background:var(--el-color-primary)}
.read-aloud button[aria-checked=true] i:after{transform:translateX(12px)}
.read-aloud small{font-size:12px;line-height:1.6;color:var(--muted)}
.voice-options{flex-basis:100%;padding:9px;background:var(--el-fill-color-lighter);border-radius:10px}
.voice-options select{min-width:0;max-width:100%;background:var(--surface);border:1px solid var(--line)}
.voice-options select:first-child{flex:1 1 94px;width:94px;max-width:235px}
.voice-options small{flex-basis:100%}
.ask-box{margin-top:12px;padding:10px 12px;border-radius:18px;background:var(--surface);border:1px solid var(--line);box-shadow:0 4px 16px #25294609;min-width:0}
.ask-box:focus-within{border-color:#8b89c3}
.ask-tools,.recovery,.extra-tools{display:flex;align-items:center;flex-wrap:wrap;gap:6px 12px;font-size:13px}
.ask-tools>button,.recovery button{display:inline-flex;align-items:center;gap:5px;padding:7px 3px;border:0;background:transparent;color:inherit;cursor:pointer;font:inherit}
.ask-tools>button:hover,.recovery button{color:var(--el-color-primary)}
.ask-tools :deep(.dictation){margin:0;gap:5px}
.ask-tools :deep(.dictation button),.ask-tools :deep(.dictation select){font-size:13px;min-height:32px;padding:4px 6px}
.ask-box .composer{display:flex;gap:8px;align-items:flex-end;margin:8px 0 0;padding:0;border:0}
.ask-box :deep(.el-textarea__inner){box-shadow:none;padding:6px 3px;background:transparent;resize:none}
.extra-tools,.recovery{padding:8px;border-radius:10px;background:var(--el-fill-color-light);margin:6px 0}
.recovery{justify-content:space-between}
.degraded{color:var(--muted);font-size:12px}


@media(max-width:800px){
 :global(.learner .zx-full .ask-box){position:relative;background:var(--surface);scroll-margin-bottom:90px}
 :global(.learner .zx-full .conversation){min-height:110px;max-height:48dvh;scroll-padding-block:12px}
 .ask-box .composer .el-textarea{min-width:0}
 .ask-box .composer .el-button{flex:none;padding-inline:12px}
 .ask-box{padding:7px 9px}
}


.refine{display:flex;gap:6px;flex-wrap:wrap;margin:10px 0}
.refine button,.rescue .refine button:not(.el-button){border:1px solid var(--line);color:inherit;padding:7px 10px;background:var(--surface);border-radius:12px;font-size:13px;cursor:pointer}
.rescue .refine button[aria-pressed=true]:not(.el-button){background:#514983;color:white}


.cloud-status{font-size:13px;color:var(--muted);line-height:1.65;overflow-wrap:anywhere;margin:8px 0}
.cloud-check{display:flex;align-items:center;flex-wrap:wrap;gap:10px;justify-content:space-between;padding:6px 0}
.cloud-status summary{cursor:pointer;font-weight:600}
.cloud-status p{margin:5px 0}


.trip{display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin:14px 0}.trip button.gap-choice{padding:6px 12px;border:1px solid var(--line);border-radius:8px}.trip button.gap-choice[aria-pressed=true]{color:white;background:#275ac1}.trip small{width:100%}.trip-note{display:block;font-weight:600;margin-top:5px;color:var(--el-color-primary)}
.result-row{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:12px;align-items:center;border-bottom:1px solid var(--line)}
.selected-session{padding:14px;margin:12px 0;background:var(--el-fill-color-light);border-radius:14px;scroll-margin-block:80px}
.selected-session small{display:block;margin-top:8px}


.archive-list{display:grid;gap:8px;grid-template-columns:minmax(0,1fr)}
.thread-line{border-bottom:1px solid var(--line);padding-bottom:6px}
.thread-line>button{width:100%}
.thread-actions{display:flex;justify-content:flex-end}
.archive-list .thread-actions button{font-size:13px;padding:6px 10px;color:var(--muted)}
.archive-list .thread-actions button:last-child{color:var(--el-color-danger)}
.archive-list button{background:transparent;color:inherit;border:1px solid transparent;border-radius:12px;padding:14px;text-align:left;display:grid;gap:6px;cursor:pointer;overflow-wrap:anywhere}
.archive-list button:hover,.archive-list button[aria-current=true]{background:var(--el-color-primary-light-9);border-color:var(--el-color-primary-light-7)}
.archive-list small,.runlog{color:var(--muted)}
.runlog{display:grid;grid-template-columns:1fr auto;align-items:center;gap:6px 12px;font-size:14px;padding:12px 14px;background:var(--soft);border-radius:12px}
.runlog strong{color:var(--ink)}.runlog small{font-variant-numeric:tabular-nums}.runlog details,.runlog span{grid-column:1/-1}.runlog summary{cursor:pointer;line-height:44px}
.reply.joint{white-space:normal;display:grid;gap:16px;max-width:880px}
.joint section{border-left:3px solid var(--el-color-primary);padding-left:14px}
.joint strong{font-size:15px}
.joint-row{display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin-top:6px}
.joint-row span{flex:1 1 260px;overflow-wrap:anywhere}
.joint-row button{font:inherit;cursor:pointer;background:transparent;color:var(--el-color-primary);border:1px solid var(--line);border-radius:8px;padding:5px 12px}
.joint-row button:hover{background:var(--el-color-primary-light-9)}


.memory-panel{display:grid;gap:14px;line-height:1.7}
.memory-panel :is(p,h3){margin:0}
.memory-panel p{color:var(--muted);font-size:14px}
.memory-panel h3{font-size:16px;margin-top:10px}
.memory-choices{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:7px}
.memory-choices button,.memory-toggle{border-radius:10px;background:transparent;color:inherit;border:1px solid var(--line);padding:10px 0;cursor:pointer}
.memory-choices button[aria-pressed=true]{background:var(--el-color-primary);color:white;font-weight:600}
.memory-panel .el-button{margin:0}
</style>
