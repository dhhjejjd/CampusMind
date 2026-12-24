<script setup lang="ts">
import { displayCopy } from "../services/campusProfile"
import Learning from '../components/Learning.vue'
import TodoPanel from '../components/TodoPanel.vue'
import TodayCopilot from '../components/TodayCopilot.vue'
import { campusLabel } from '../services/campusProfile'
const personalDesk=!sessionStorage.getItem('zx-grant')
import RoleDesk from "../components/RoleDesk.vue"

import {selected} from '../services/applications'
import {LayoutGrid} from 'lucide-vue-next'
import Itinerary from '../components/Itinerary.vue'
import EventCover from '../components/EventCover.vue'
import {useArtwork} from '../services/artwork'
const art=useArtwork()
const homeText=ref(''),sending=ref(false),homeHint=ref('')
function submitHome(){
 if(!homeText.value.trim()||sending.value)return
 sending.value=true
 homeHint.value=''
 const text=homeText.value.trim()
 let settled=false
 function finish(ok:boolean){
  if(settled)return
  settled=true
  clearTimeout(timeout)
  sending.value=false
  if(ok)homeText.value=''
  else homeHint.value='输入已保留。请打开小知检查对话和草稿，再决定是否重试。'
 }
 const timeout=window.setTimeout(()=>finish(false),6500)
 window.dispatchEvent(new CustomEvent('zx-home-send',{detail:{text,clear:()=>finish(true),keep:()=>finish(false)}}))
}
function prepareQuestion(text:string){
 if(sending.value||homeText.value.trim())return
 homeText.value=text
 homeHint.value='已放入练习问题，你可以修改后再发送。'
}
function reviewSaved(){
 if(sending.value||homeText.value.trim()){homeHint.value='请先处理输入框中的草稿。';return}
 homeText.value='帮我重排已保存的计划'
 submitHome()
}
function launch(){window.dispatchEvent(new Event('zx-open'))}
const {versions}=art
import { computed, watch, onActivated, onDeactivated, ref } from 'vue'
import { useRouter } from 'vue-router'
import {
  ArrowRight,
  Calendar,
  ChatDotRound,
  DataAnalysis,
  DocumentChecked,
  FolderOpened,
  Monitor,
  SetUp,
} from '@element-plus/icons-vue'
import { useCampus, roleNames } from '../services/store'
const s = useCampus(),
  router = useRouter()
const now = ref(Date.now() / 1000)
let timer: number
function tick() {
  now.value = s.synced
    ? (s.synced + performance.now()) / 1000
    : Date.now() / 1000
}
onActivated(() => {
  tick()
  timer = window.setInterval(tick, 15000)
})
onDeactivated(() => clearInterval(timer))
const date = computed(() =>
  new Date(now.value * 1000).toLocaleDateString('zh-CN', {
    timeZone: 'Asia/Shanghai',
    month: 'long',
    day: 'numeric',
    weekday: 'long',
  }),
)
const tasks = computed(() =>
  s.catalog
    .filter((e) => {
      switch (s.role) {
        case 'gate':
          return (
            e.can_checkin &&
            e.phase === 'live' &&
            Number(e.gate_stop) > now.value
          )
        case 'admin':
          return e.phase === 'pending'
        case 'club':
          return (
            e.owner === s.user &&
            ['draft', 'pending', 'rejected'].includes(e.phase)
          )
        default:
          return e.phase === 'live' && e.ends > now.value
      }
    })
    .sort((a, b) =>
      s.role === 'gate'
        ? Number(a.gate_start) - Number(b.gate_start)
        : s.role === 'club'
          ? Number(b.phase === 'rejected') - Number(a.phase === 'rejected') ||
            a.starts - b.starts
          : a.starts - b.starts,
    ),
)
const nextTrip=computed(()=>s.events.filter(e=>e.phase==='live'&&e.ends>now.value&&s.tickets.some(t=>t.event_id===e.id&&['booked','in'].includes(t.state))).sort((a,b)=>a.starts-b.starts)[0])
const week=computed(()=>{
 const today=Math.floor((now.value+28800)/86400)
 return Array.from({length:7},(_,i)=>{
  const t=(today+i)*86400-28800
  const date=new Date((t+28800)*1000)
  const list=tasks.value.filter(matches).filter(e=>e.starts>=t&&e.starts<t+86400)
  return {label:'日一二三四五六'[date.getUTCDay()],day:date.getUTCDate(),list}
 })
})
const pickDay=ref<number|null>(null)
const limit=ref(5)
const search=ref('')
const mine=ref(false)
const bookings=computed(()=>new Set(s.tickets.filter(t=>['booked','in'].includes(t.state)).map(t=>t.event_id)))
watch([pickDay,search,mine],()=>limit.value=5)
const dates=computed(()=>s.role==='student'&&pickDay.value!==null?week.value[pickDay.value].list:tasks.value)
function matches(e:(typeof tasks.value)[number]){return (
 (!mine.value||bookings.value.has(e.id)) &&
 (e.title+' '+e.place).toLowerCase().includes(search.value.trim().toLowerCase()))}
const shown=computed(()=>dates.value.filter(matches))
function resetFilters(){pickDay.value=null;mine.value=false;search.value=''}
const roles = computed<Record<string, string[]>>(() => ({
  student: [
    '我的票夹',
    '/events?wallet=1',
    '近期活动',
    nextTrip.value?(nextTrip.value.starts<=now.value?'进行中 · '+stamp(nextTrip.value.ends)+' 结束':stamp(nextTrip.value.starts))+' · '+nextTrip.value.place:'还没有确定的行程，看看这周的校园活动。',
  ],
  club: [
    '我的申请',
    '/events?tasks=1',
    '申请进度',
    tasks.value.filter((e) => e.phase === 'rejected').length +
      ' 份退回待修改 · ' +
      tasks.value.filter((e) => e.phase === 'draft').length +
      ' 份草稿',
  ],
  admin: [
    '待我审批',
    '/events?tasks=1',
    '待审申请',
    tasks.value.length + ' 份活动申请待审核',
  ],
  gate: [
    '查看核验任务',
    '/events?gate=1',
    '授权场次',
    tasks.value.length +
      ' 场未截止 · ' +
      tasks.value.filter((e) => Number(e.gate_start) <= now.value).length +
      ' 场可核验',
  ],
  system: ['运维中心', '/ops', '运维工具', '查看服务状态、节点指标和异常记录'],
  auditor: ['权限审计', '/audit', '审计工具', '核对授权范围与操作记录'],
}))
const desk = computed(
  () =>
    roles.value[s.role] || ['活动中心', '/events', '近期活动', '查看校园活动'],
)
const empty: Record<string, string> = {
  student: '近期暂无活动。可在活动中心回看往期场次，或到票夹查看报名记录。',
  club: '没有待处理的申请。进入「我的申请」即可新建活动。',
  admin: '待审申请已处理完。新申请提交后，可在「待我审批」查看。',
  gate: '暂无可核验的场次。若已安排值班，请联系主办方核对场次授权。',
}
const staff = computed(() => ['system', 'auditor'].includes(s.role))
const links = computed(() => [
  ...(['club', 'admin'].includes(s.role)
    ? [{ title: '活动筹备', icon: SetUp, path: '/planning' }]
    : []),
  ...(['admin'].includes(s.role)
    ? [{ title: '运维中心', icon: Monitor, path: '/ops' }]
    : []),
  ...(s.role === 'system'
    ? [{ title: '权限审计', icon: DocumentChecked, path: '/audit' }]
    : []),
  ...(s.role==='student'?[]:[{ title:'活动助手', icon:ChatDotRound, path:'/chat' }]),
  { title: '实时大屏', icon: DataAnalysis, path: '/screen' },
  { title: '活动中心', icon: Calendar, path: '/events' },
  { title: '我的隐私库', icon: FolderOpened, path: '/knowledge' },
])
function stamp(n: number) {
  return new Date(n * 1000).toLocaleString('zh-CN', {
    timeZone: 'Asia/Shanghai',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
  })
}
const stages: Record<string, string> = {
  draft: '草稿',
  pending: '待审核',
  rejected: '退回待修改',
}
function deskRoute(id: number) {
  return (s.role === 'student' ? '/events?' : desk.value[1] + '&') + 'id=' + id
}
</script>
<template>
  <TodoPanel home v-if="personalDesk&&s.role!=='student'" :key="s.user+s.role"/>
  <RoleDesk v-if="['club','admin','gate'].includes(s.role)" :key="s.role" :rows="tasks" :now="now" :date="date" @ask="launch"/>
  <template v-else>
  <div v-if="s.role!=='student'" class="pagetitle">
    <div>
      <p class="kicker">{{ date }} · {{ campusLabel() }}</p>
      <h1>{{s.role==='student'?'我的校园':roleNames[s.role]}}</h1>
    </div>
  </div>
  <section v-if="s.role!=='student'" class="duty">
   <div><h2>{{({club:'活动申报',gate:'现场值班',admin:'审批队列',system:'服务运行',auditor:'授权记录'} as Record<string,string>)[s.role]}}</h2>
   <p>{{desk[3]}}</p></div>
   <el-button type="primary" @click="router.push(desk[1])">{{desk[0]}} <el-icon><ArrowRight/></el-icon></el-button>
  </section>
  <TodayCopilot v-else-if="personalDesk" :key="s.user" :now="now" @review="reviewSaved"/>
  <section v-else class="hero focus13 campus-welcome">
    <span v-if="s.role==='student'" class="campus-guide" aria-hidden="true"></span>
    <div>
      <span class="campus-date">{{date}} · {{ campusLabel() }}</span>
      <h1>{{nextTrip?.title||'今天，想去哪儿？'}}</h1>
      <p>{{ desk[3] }}</p>
      <el-button v-if="s.role==='student'" @click="router.push(nextTrip?'/events?id='+nextTrip.id:'/events')">{{nextTrip?'查看行程':'浏览活动'}}</el-button>
      <el-button @click="router.push(desk[1])"
        >{{ desk[0] }} <el-icon><ArrowRight /></el-icon
      ></el-button>
    </div>
  </section>

  <TodoPanel home v-if="personalDesk&&s.role==='student'" :key="s.user+s.role"/>
  <form class="home-ask" @submit.prevent="submitHome">
   <ChatDotRound style="width:22px"/><input v-model="homeText" maxlength="600" :disabled="sending" :placeholder="s.role==='student'?'问小知，例如“周五还有哪些活动？”':'问小知，或说“查看我的待办”'" aria-label="给小知发消息"/>
   <el-button v-if="homeText.trim()" native-type="submit" :loading="sending" type="primary">发送</el-button>
   <el-button v-else-if="s.role!=='student'" link type="primary" @click="launch">打开小知</el-button>
  </form>
  <p v-if="homeHint">{{homeHint}}</p>
  <Learning v-if="personalDesk&&s.role==='student'" :key="s.user" :now="now" :draft-busy="sending||!!homeText.trim()" @draft="prepareQuestion"/>

  <div :class="{ homegrid: !staff }">
    <section v-if="!staff" class="panel">
      <div class="panelhead">
        <h2>{{ desk[2] }}</h2>
        <small aria-live="polite">{{ shown.length }} 场</small>
      </div>
      <div class="agenda-tools">
       <el-input v-model="search" clearable aria-label="筛选活动或场馆" placeholder="筛选活动或场馆" />
       <button v-if="s.role==='student'" :aria-pressed="mine" @click="mine=!mine">仅看已报名</button>
       <button v-if="mine||search||pickDay!==null" @click="resetFilters">重置</button>
      </div>
      <div v-if="s.role==='student'" class="week campus-week">
        <button v-for="(d,i) in week" :key="d.day" :aria-pressed="pickDay===i" :aria-label="(i?'周'+d.label:'今天')+'，'+d.list.length+'场'" @click="pickDay=pickDay===i?null:i"><small>{{i?'周'+d.label:'今天'}}</small><strong>{{d.day}}</strong><span class="week-count" aria-hidden="true">{{d.list.length?d.list.length+'场':'—'}}</span></button>
      </div>
      <Itinerary v-if="s.role==='student'&&!mine&&!search.trim()" :now="now" :day="pickDay"/>
      <el-skeleton v-if="s.busy" :rows="3"  animated />
      <p v-else-if="!shown.length" class="empty-tip">{{ mine?'没有符合条件的已确认行程。':search.trim()?'未找到匹配的活动或场馆。':pickDay!==null?'当天暂无活动。再次点选日期可查看全部。':empty[s.role] }}</p>
      <button
        class="agenda"
        v-for="e in shown.slice(0, limit)"
        :key="e.id"
        @click="router.push(deskRoute(e.id))"
      >
        <EventCover :id="e.id" :version="versions[e.id]" />
        <span
          ><b>{{ displayCopy(e.title) }}</b
          ><small
            >{{ displayCopy(s.role === 'gate' ? e.entrance || e.place : e.place) }} ·
            {{
              stamp(s.role === 'gate' ? Number(e.gate_start) : e.starts)
            }}</small
          ></span
        >
        <em v-if="s.role !== 'student'">{{
          s.role === 'gate'
            ? Number(e.gate_start) <= now
              ? '核验中'
              : '待开放'
            : stages[e.phase]
        }}</em
        ><ArrowRight />
      </button>
      <button class="more-events" v-if="shown.length>limit" @click="limit+=5">继续查看 · 还有 {{shown.length-limit}} 场</button>
    </section>
    <section class="panel">
      <h2>{{s.role==='student'?'校园服务':'常用服务'}}</h2>
      <div class="shortcuts">
        <button @click="router.push('/apps')"><LayoutGrid/> 全部应用 <ArrowRight/></button>
        <button v-for="a in selected(s.user,s.role).filter(a=>!links.some(p=>p.path===a.path)&&a.path!=='/events?wallet=1'&&(s.role!=='student'||a.path!=='/chat'))" :key="a.path" @click="router.push(a.path)"><component :is="a.icon"/>{{a.name}}<ArrowRight/></button>
        <button v-for="p in links"  :key="p.path" @click="router.push(p.path)">
          <component :is="p.icon" />{{ p.title }}<ArrowRight />
        </button>
      </div>
    </section>
  </div>
</template>
</template>
<style scoped>
.agenda-tools{display:flex;gap:8px;margin:14px 0;flex-wrap:wrap;align-items:center}
.agenda-tools .el-input{flex:1 1 138px;min-width:0}
.agenda-tools button,.more-events{font:inherit;font-size:14px;color:inherit;background:transparent;border:1px solid var(--line);border-radius:10px;padding:9px 12px;cursor:pointer}
.agenda-tools button[aria-pressed=true]{background:var(--action);color:white}
.agenda-tools button,.more-events,.shortcuts button,.home-ask :deep(.el-button),.home-ask input,.agenda-tools :deep(.el-input__inner){min-height:44px}
.agenda-tools :deep(.el-input__wrapper){padding-block:0}
.agenda-tools button:focus-visible,.home-ask button:focus-visible,.shortcuts button:focus-visible{outline:2px solid var(--el-color-primary);outline-offset:2px}
.campus-week{overflow-x:auto;grid-template-columns:repeat(7,minmax(44px,1fr))}
.campus-week button{min-width:44px;min-height:44px}
.more-events{width:100%;margin-top:12px}
.more-events:hover,.agenda-tools button:hover{border-color:#8078b6}

.empty-tip {
  line-height: 1.75;
  margin: 0;
  font-size: 14px;
}
.homegrid {
  align-items: start;
  row-gap: 0;
}
.focus13 .el-button {
  background: white;
  color: #192844;
  font-weight: 600;
}
.focus13 .el-button:hover {
  background: #edf0ff;
}
.focus13 p {
  color: #fff;
}

.focus13 {
  margin-bottom: 20px;
  background-image:
    linear-gradient(95deg, #121b36ed, #18284dad 45%, transparent 95%),
    url('/assets/campus-panorama.webp');
}
.agenda span {
  flex: 1;
  min-width: 0;
  overflow-wrap: anywhere;
}
.agenda small {
  margin-top: 5px;
  font-size: 13px;
}
.agenda em {
  font-style: normal;
  font-size: 13px;
  color: var(--el-color-primary);
}
.agenda:hover,
.shortcuts button:hover {
  color: var(--el-color-primary);
}
@media (max-width: 600px) {
  .focus13 {
    background-image:
      linear-gradient(95deg, #121b36ed, #18284d55),
      url('/assets/campus-panorama.webp');
  }
}

.week-count{font-size:12px;font-weight:600;line-height:18px;white-space:nowrap}
.home-ask:focus-within{outline:2px solid var(--focus);outline-offset:2px}
.home-ask{display:flex;align-items:center;gap:10px;width:100%;border:1px solid var(--line);background:var(--surface);color:inherit;padding:4px 12px;border-radius:12px;margin:12px 0;text-align:left;font:inherit;font-size:14px}
.home-ask input{min-width:0;flex:1;padding:0;color:inherit;border:0;background:transparent;font-size:16px}.home-ask span{margin-left:auto;color:var(--el-color-primary);font-size:13px}
.home-ask:hover{border-color:var(--el-color-primary)}

.campus-welcome h1{font-size:clamp(24px,3vw,36px);color:white;letter-spacing:.015em;margin:9px 0 5px;line-height:1.22}
.campus-date{font-size:14px;letter-spacing:.04em;color:#f1f6ff}
.campus-welcome .el-button:first-of-type{color:#172848;background:#fff;border-color:white}
.campus-welcome .el-button:last-child{background:#10285399;color:white;border-color:#ffffff77}
.campus-week button[aria-pressed=true]{background:#375ed5;color:white}
.campus-week button[aria-pressed=true] strong{color:white}
@media(max-width:600px){.campus-date{font-size:12px}.campus-welcome h1{font-size:21px}.campus-welcome p{font-size:13px;line-height:1.6}}
</style>
