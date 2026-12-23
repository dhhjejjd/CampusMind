<script setup lang="ts">
import { displayCopy } from "../services/campusProfile"
import {badgeFor,pocketFor,pocketTabs,pocketAliases,indexTickets,ticketDays} from '../services/ticketView'
import ArrivalView from '../components/ArrivalView.vue'
import {preferences} from '../services/preferences'
import EventServices from '../components/EventServices.vue'
import EventCover from '../components/EventCover.vue'
import {useArtwork} from '../services/artwork'
const art=useArtwork()
const {versions}=art
import { useWebSocket } from '../services/useWebSocket'
import ReviewActions from '../components/ReviewActions.vue'
import RoundPanel from '../components/RoundPanel.vue'
import Collaboration from '../components/Collaboration.vue'
import {
  computed,
  ref,
  watch,
  onActivated,
  onDeactivated,
  onUnmounted,
} from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Search, Download, Calendar, Location } from '@element-plus/icons-vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import QRCode from 'qrcode'
import { attendance } from '../services/attendance'
import { useCampus, type EventRow } from '../services/store'
import { download, form, http } from '../services/http'
import { Bookmark, MapPin, CalendarRange, MessagesSquare } from 'lucide-vue-next'
const s = useCampus(),
  route = useRoute(),
  router = useRouter(),
  collaboration = ref<InstanceType<typeof Collaboration>>(),
  q = ref(''),
  venue = ref(''),
  phase = ref(''),
  page = ref(1),
  current = ref<EventRow>(),
  drawer = ref(false),
  busy = ref(false)
const queue=computed(()=>route.query.tasks==='1'&&['club','admin'].includes(s.role))
const phases: Record<string, string> = {
  live: '已发布',
  ended: '已结束',
  draft: '草稿',
  pending: '待审核',
  rejected: '已退回',
  cancelled: '已取消',
}
const wallet = computed(
  () => route.query.wallet === '1' && s.role === 'student',
)
const gate = computed(() => s.role === 'gate' && route.query.gate === '1')
const { freshness, refresh } = useWebSocket(
  async () => {
    await s.load(true)
    await collaboration.value?.refresh()
  },
  () => route.path === '/events' && !!s.user,
)
const now = ref(0)
let clock = 0
function gateWait(seconds:number){
 const mins=Math.ceil(seconds/60)
 return [Math.floor(mins/1440)?Math.floor(mins/1440)+' 天':'',Math.floor(mins%1440/60)?Math.floor(mins%1440/60)+' 小时':'',mins%60?mins%60+' 分钟':''].filter(Boolean).join(' ')
}
function tick() {
  now.value = Math.floor((s.synced + performance.now()) / 1000)
}
onActivated(() => {
  tick()
  clock = window.setInterval(tick, 1000)
  refresh()
})
onDeactivated(() => clearInterval(clock))
onUnmounted(() => clearInterval(clock))
const ticketIndex = computed(() => indexTickets(s.tickets))
function ticket(e: EventRow) {
  return ticketIndex.value.get(e.id)
}
const fileInput=ref<HTMLInputElement>()
const media=window.matchMedia('(max-width: 760px)')
const small=ref(media.matches)
const moreFilters=ref(false)
function resize(){small.value=media.matches}
media.addEventListener('change',resize)
onUnmounted(()=>media.removeEventListener('change',resize))
const archive=ref(false)
const archived=computed(()=>s.events.filter(e=>Number(e.public_catalog)===0 && ticket(e)))
const terminal=(e:EventRow)=>['ended','cancelled'].includes(e.phase)||e.ends<=now.value
const full=(e:EventRow)=>Number(e.booked)+Number(e.offered||0)>=e.capacity
const available=(e:EventRow)=>e.phase==='live'&&!terminal(e)&&now.value>=Number(e.register_at||0)&&now.value<e.deadline
function shiftMatch(e:EventRow){
 return e.can_checkin&&e.phase==='live'&&Number(e.gate_stop)>now.value&&dateMatch(e)&&
 (!venue.value||e.place===venue.value)&&[e.title,e.entrance,e.place].join(' ').toLowerCase().includes(q.value.trim().toLowerCase())
}
const shifts=computed(()=>s.catalog.filter(shiftMatch))
const gateActive=computed(()=>shifts.value.filter(e=>Number(e.gate_start)<=now.value).length)
const shiftTabs=computed(()=>[
 {key:'',label:'全部任务',count:shifts.value.length},
 {key:'active',label:'核验中',count:gateActive.value},
 {key:'later',label:'待开放',count:shifts.value.length-gateActive.value}
])
function group(e:EventRow){
 if(queue.value)return e.phase
 if(gate.value)return now.value<Number(e.gate_start)?'later':'active'
 if(e.phase==='cancelled')return 'cancelled'
 if(terminal(e))return 'ended'
 if(wallet.value)return ticket(e)?.state==='offered'&&ticket(e).expires<=now.value?'expired':ticket(e)?.state
 if(s.role==='student')return ticket(e)?'mine':available(e)?(full(e)?'wait':'open'):now.value<Number(e.register_at)?'scheduled':'closed'
 return e.phase
}
const options=computed<Record<string,string>>(()=>wallet.value?
 {offered:'待确认',booked:'已报名',waiting:'候补中',in:'已签到',expired:'邀请已过期',ended:'已结束',cancelled:'已取消'}:
 s.role==='student'?{open:'可报名',wait:'可候补',mine:'已参与',scheduled:'未开放',closed:'报名截止',ended:'已结束',cancelled:'已取消'}:
 queue.value?{draft:'草稿',pending:'待审核',rejected:'已退回'}:phases)
import {topic,themes} from '../services/places'
const dayFilter=ref(0),period=ref(''),theme=ref(''),free=ref(false),sortBy=ref('time'),listMode=ref(false),exactDate=ref('')
const dayStamp=(n:number)=>new Date((n+28800)*1000).toISOString().slice(0,10)
function overlap(c:EventRow,e:EventRow){
 const t=ticket(e)
 return c.id!==e.id&&!terminal(c)&&!terminal(e)&&e.starts<c.ends&&c.starts<e.ends&&
 (['booked','in'].includes(t?.state)||(t?.state==='offered'&&t.expires>now.value))
}
function matches(e:EventRow){
 if(s.role!=='student')return true
 if(exactDate.value&&dayStamp(e.starts)!==exactDate.value)return false
 if(wallet.value)return true
 const hour=Math.floor((e.starts+28800)/3600)%24
 return (!period.value||period.value===(hour<12?'上午':hour<18?'下午':'晚上'))&&
  (!theme.value||themes[topic(e.title)]===theme.value)&&(!free.value||!s.events.some(o=>overlap(e,o)))
}
const month=ref(0),calendarOpen=ref(false)
const monthStart=computed(()=>{
 const d=new Date((now.value+28800)*1000)
 return Date.UTC(d.getUTCFullYear(),d.getUTCMonth()+month.value,1)
})
const ticketCounts=computed(()=>ticketDays(s.catalog,ticketIndex.value,dayStamp))
const days=computed(()=>{
 const start=monthStart.value
 const offset=(new Date(start).getUTCDay()+6)%7
 return Array.from({length:42},(_,i)=>{
 const d=new Date(start+(i-offset)*86400000),stamp=d.toISOString().slice(0,10)
 return {stamp,label:d.getUTCDate(),outside:d.getUTCMonth()!==new Date(start).getUTCMonth(),
 count:ticketCounts.value.get(stamp)??0}
 })
})
async function shareEvent(e:EventRow){
 try{await navigator.clipboard.writeText(location.origin+location.pathname+'#/events?id='+e.id);ElMessage.success('活动链接已复制')}
 catch{ElMessage.warning('请从地址栏复制链接')}
}
const day=(epoch:number)=>Math.floor((epoch+28800)/86400)
function dateMatch(e:EventRow){
 if(wallet.value||!dayFilter.value)return true
 if(dayFilter.value===2)return !terminal(e)&&day(e.starts)===day(now.value)+1
 const offset=day(e.starts)-day(now.value)
 return !terminal(e)&&offset>=0&&offset<dayFilter.value
}
const onlySaved=ref(false)
const saveKey=computed(()=>'zx:saved:'+s.user)
const saved=ref<number[]>([])
watch(saveKey,key=>{
 onlySaved.value=false
 saved.value=[]
 try{
  const ids=JSON.parse(localStorage.getItem(key)||'[]')
  if(Array.isArray(ids)) saved.value=ids.filter(Number.isSafeInteger)
 }catch{}
},{immediate:true})
function bookmark(id:number){
 const next=saved.value.includes(id)?saved.value.filter(x=>x!==id):[...saved.value,id]
 try{localStorage.setItem(saveKey.value,JSON.stringify(next));saved.value=next}
 catch{ElMessage.error('浏览器未允许本机收藏')}
}
const clashes=computed(()=>current.value?s.events.filter(e=>overlap(current.value!,e)):[])
const hasFilters=computed(()=>!!(exactDate.value||free.value||theme.value||period.value||dayFilter.value||onlySaved.value||q.value||venue.value||phase.value))
function toggleArchive(){archive.value=!archive.value;pocket.value="all";clearFilters()}
function clearFilters(){exactDate.value='';period.value='';theme.value='';free.value=false;sortBy.value='time';dayFilter.value=0;onlySaved.value=false;q.value='';venue.value='';phase.value='';page.value=1}
const mine = computed(() => current.value && ticket(current.value))
function state(e: EventRow) {
  if (e.phase !== 'live') return phases[e.phase]
  if (gate.value)
    return now.value >= Number(e.gate_stop)
      ? '签到已截止'
      : now.value < Number(e.gate_start)
        ? '待开放'
        : '核验中'
  if (e.ends <= now.value) return '已结束'
  const t = ticket(e)
  if(!t&&s.role==='student')return options.value[group(e)]||'已发布'
  if (t?.state === 'offered') {
    const left = Math.ceil(t.expires - now.value)
    if(left>=3600)return '待确认 · 还剩 '+Math.floor(left/3600)+'小时'+Math.floor(left%3600/60)+'分'
    return left > 0
      ? '待确认 · ' + Math.floor(left / 60) + '分' + (left % 60) + '秒'
      : '邀请已过期'
  }
  return (
    (
      { booked: '已报名', waiting: '候补中', in: '已签到' } as Record<
        string,
        string
      >
    )[t?.state] || phases[e.phase]
  )
}
type WalletAction = 'confirm' | 'cancel'
type WalletTicket = {
  ticket_id: number
  state: string
  expires: number
  actionVersion?: number
  revision?: number
  canCancel?: boolean
  canConfirm?: boolean
  cancelReason?: string
  confirmReason?: string
}
function blocked(action: WalletAction, e: EventRow, t: WalletTicket) {
  if (t.actionVersion !== 1) return '票夹服务需更新，请刷新后再操作'
  if (e.revision !== t.revision) return '活动信息已更新，请重新核对'
  if (e.phase !== 'live' || now.value >= e.ends) return '活动已关闭'
  if (t.state === 'offered' && now.value >= t.expires) return '邀请已过期，请刷新票夹'
  if (action === 'confirm') return t.canConfirm === true ? '' : t.confirmReason || '暂不可确认'
  return t.canCancel === true ? '' : t.cancelReason || '暂不可取消'
}
const cancelBlock = computed(() => current.value && mine.value ? blocked('cancel',current.value,mine.value) : '')
const confirmBlock = computed(() => current.value && mine.value ? blocked('confirm',current.value,mine.value) : '')
async function manage(action: WalletAction) {
  const e = current.value, t: WalletTicket | undefined = mine.value
  if (!e || !t || busy.value) return
  tick()
  const reason = blocked(action,e,t)
  if (reason) { ElMessage.warning(reason); await s.load(true); return }
  const label =
    action === 'confirm'
      ? '确认递补席位'
      : t.state === 'waiting'
        ? '退出候补'
        : t.state === 'offered'
          ? '放弃席位'
          : '取消报名'
  const consequence = action === 'confirm' ? '确认后将获得正式席位。'
    : t.state === 'waiting' ? '退出后将失去当前排队顺位。'
    : '席位可能立即递补给他人。' + (now.value >= e.deadline ? '报名已截止，取消后无法重新报名。' : '')
  const request = { id:e.id, ticketId:t.ticket_id, actionVersion:t.actionVersion,
    revision:t.revision, ticketState:t.state, expires:t.expires }
  const owner = s.user
  if (!(await ElMessageBox.confirm('「' + e.title + '」' + consequence, label + '？',
    {confirmButtonText:label, cancelButtonText:'返回'}).catch(() => false))) return
  tick()
  const latest = mine.value
  if (busy.value || s.user !== owner || !drawer.value || current.value?.id !== request.id ||
      current.value.revision !== request.revision || !latest || latest.ticket_id !== request.ticketId ||
      latest.state !== request.ticketState || latest.expires !== request.expires ||
      blocked(action,current.value,latest)) {
    ElMessage.warning('席位或场次已变化，请重新查看票夹')
    return
  }
  busy.value = true
  try {
    await http.post('/api/' + action, form(request))
    ElMessage.success(label + '成功')
  } finally {
    try { await s.load(true) } finally { busy.value = false }
  }
}
const pocket=ref('all')
const ticketSearch=ref(false)
const alias=computed(()=>Object.prototype.hasOwnProperty.call(pocketAliases,pocket.value)?pocketAliases[pocket.value]:undefined)
function belongs(e:EventRow,key:string){
 if(key==='all')return true
 const g=group(e)
 if(key==='in')return ticket(e)?.state==='in'
 if(key==='past')return terminal(e)||g==='expired'
 if(key==='booked'||key==='offered')return g===key
 return pocketFor(ticket(e)?.state,terminal(e)||g==='expired')===key
}
function tone(e:EventRow){
 const status=group(e)
 return badgeFor(status==='mine'?ticket(e)?.state:status)
}
const pocketRows=computed(()=>s.catalog.filter(e=>ticket(e)))
function selectPocket(key:string){
 archive.value=false
 clearFilters()
 pocket.value=key
 router.replace({query:{...route.query,pocket:key,venue:undefined}})
 page.value=1
}
const canAct=computed(()=>{
 const e=current.value,t=mine.value
 if(!e||terminal(e)||e.phase!=='live')return false
 return t ? ['booked','in'].includes(t.state) || !cancelBlock.value || !confirmBlock.value : available(e)
})
const filtered = computed(() =>
  (wallet.value?(archive.value?archived.value:pocketRows.value.filter(e=>belongs(e,pocket.value))):s.catalog)
    .filter(
      (e) =>
        matches(e) && dateMatch(e) && (!onlySaved.value || wallet.value || saved.value.includes(e.id)) &&
        (!queue.value || (s.role==='admin'?e.phase==='pending':e.owner===s.user&&['draft','pending','rejected'].includes(e.phase))) &&
        (!wallet.value || ticket(e)) &&
        (gate.value?shiftMatch(e):((!q.value||e.title.toLowerCase().includes(q.value.trim().toLowerCase()))&&
        (!venue.value||e.place===venue.value))) &&
        (!phase.value || group(e) === phase.value),
    )
    .sort((a, b) =>
      gate.value
        ? Number(a.gate_start) - Number(b.gate_start)
        : wallet.value
          ? Number(group(b)==='offered')-Number(group(a)==='offered') || Number(terminal(a))-Number(terminal(b)) || (terminal(a)?b.starts-a.starts:a.starts-b.starts)
          : Number(terminal(a))-Number(terminal(b)) || (sortBy.value==='hot'?Number(b.booked)-Number(a.booked):sortBy.value==='close'?a.deadline-b.deadline:0) || (terminal(a)?b.starts-a.starts:a.starts-b.starts),
    ),
)
watch([wallet, gate,queue], () => {
  clearFilters();pocket.value='all';ticketSearch.value=false;moreFilters.value=false;calendarOpen.value=false;month.value=0
  archive.value=false
  venue.value=String(route.query.venue||'')
  q.value = ''
  phase.value = ''
  page.value = 1
})
watch([venue, q, phase,exactDate,free,theme,period,sortBy], () => (page.value = 1))
watch(
  filtered,
  () =>
    (page.value = Math.min(
      page.value,
      Math.max(1, Math.ceil(filtered.value.length / 10)),
    )),
)
watch(()=>route.fullPath,()=>{
 if(route.path!=='/events'||(!queue.value&&!gate.value))return
 const filter=String(route.query.status||'')
 const allowed=gate.value?['active','later']:s.role==='club'?['draft','pending','rejected']:['pending']
 if(route.query.from==='assistant'){
   clearFilters()
   if(allowed.includes(filter))phase.value=filter
 }
},{immediate:true,flush:'post'})
function sync() {
  if (route.path != '/events') {drawer.value=false;return}
  if (route.query.id) {
    current.value = s.events.find((e) => e.id === Number(route.query.id))
    drawer.value = !!current.value
  } else drawer.value = false
}
watch(
  () => route.query.venue,
  (value) => {
    if (route.path === '/events') venue.value = String(value || '')
  },
  { immediate: true },
)
watch(() => [route.fullPath, s.events], sync, { immediate: true })
watch(()=>[route.query.calendar,route.query.saved,route.query.wallet,route.path],()=>{
 if(route.path!=='/events')return
 calendarOpen.value=wallet.value&&route.query.calendar==='1'
 onlySaved.value=s.role==='student'&&route.query.saved==='1'
},{immediate:true,flush:'post'})
watch(()=>[route.path,route.query.wallet,route.query.pocket],()=>{
 if(route.path==='/events'&&wallet.value){
   const key=String(route.query.pocket||'all')
   pocket.value=pocketTabs.some(([k])=>k===key)||Object.prototype.hasOwnProperty.call(pocketAliases,key)?key:'all'
 }
},{immediate:true,flush:'post'})
onActivated(sync)
function open(e: EventRow) {
  router.push({
    path: '/events',
    query: { ...route.query, venue: venue.value || undefined, id: e.id },
  })
}
const date = (t: number) =>
  new Date(t * 1000).toLocaleString('zh-CN', {
    timeZone:'Asia/Shanghai',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
  })
async function poster() {
  const e = current.value!
  const link = new URL('/#/events?id=' + e.id, location.origin)
  const qr = await QRCode.toCanvas(link.href, { width: 320, margin: 2 })
  const c = document.createElement('canvas')
  c.width = 840
  c.height = 940
  const g = c.getContext('2d')!
  g.fillStyle = '#103347'
  g.fillRect(0, 0, 840, 940)
  g.fillStyle = '#9be1d4'
  g.font = '26px sans-serif'
  g.fillText('知行校园  /  校园活动', 60, 88)
  g.fillStyle = 'white'
  g.font = 'bold 43px sans-serif'
  const chars = Array.from(e.title)
  let line = '',
    y = 190
  for (const ch of chars) {
    if (g.measureText(line + ch).width > 720) {
      if (y >= 355) {
        line = line.slice(0, -1) + '…'
        break
      }
      g.fillText(line, 60, y)
      y += 55
      line = ''
    }
    line += ch
  }
  g.fillText(line, 60, y)
  g.font = '26px sans-serif'
  g.fillText(e.place + '  ·  ' + date(e.starts), 60, Math.min(y + 75, 450), 720)
  g.drawImage(qr, 260, 500)
  g.fillText('扫码查看活动详情', 305, 874)
  c.toBlob((b) => b && download(b, '活动-' + e.id + '-海报.png'))
}
async function byPurpose(roster:boolean){
 const e=current.value
 if(!e||busy.value)return
 const purpose=roster?'roster':s.role==='admin'?'school-review':'review'
 if(!await ElMessageBox.confirm(roster?'仅用于本人负责场次的现场核对，请妥善保管名单。':'按当前身份导出复盘汇总，本次操作会留痕。',e.title).catch(()=>false))return
 busy.value=true
 try{
 const r=await http.get('/api/export',{params:{id:e.id,purpose},responseType:'blob'})
 download(r.data,e.title+(roster?'-现场名单':'-复盘汇总')+'.xlsx')
 }finally{busy.value=false}
}
async function report(fmt: string) {
  const e = current.value!
  const r = await http.get('/api/v2/events/' + e.id + '/exports/' + fmt, {
    responseType: 'blob',
  })
  download(r.data, e.title + '-' + fmt)
}
async function join() {
  const e = current.value!
  if(!e||busy.value||!available(e))return
  const ok=await ElMessageBox.confirm(
    e.title+' · '+e.place+' · '+date(e.starts)+'。提交时有余位则直接报名，满额则加入候补。',
    '活动报名',{confirmButtonText:'确认提交',cancelButtonText:'返回'}
  ).catch(()=>false)
  if(!ok)return
  if(current.value?.id!==e.id||!available(current.value)||ticket(current.value)||current.value.revision!==e.revision){
    ElMessage.warning('场次或报名状态已变化，请重新核对')
    return
  }
  busy.value = true
  try {
    const r = await http.post('/api/join', form({ id: e.id }))
    ElMessage.success(
      r.data.ticketState === 'waiting' ? '已加入候补' : '报名成功',
    )
  } finally {
    busy.value = false
    await s.load(true)
  }
}
function calendar() {
  const e = current.value!,
    stamp = (v: number) =>
      new Date(v * 1000)
        .toISOString()
        .replace(/[-:]/g, '')
        .replace(/\.\d{3}/, ''),
    esc = (v: string) =>
      v.replace(/\\/g, '\\\\').replace(/\r?\n/g, '\\n').replace(/[,;]/g, '\\$&')
  download(
    new Blob(
      [
        [
          'BEGIN:VCALENDAR',
          'VERSION:2.0',
          'PRODID:-//Zhixing//Campus//CN',
          'BEGIN:VEVENT',
          'UID:event-' + e.id + '@' + location.host,
          'DTSTAMP:' + stamp(Date.now() / 1000),
          'DTSTART:' + stamp(e.starts),
          'DTEND:' + stamp(e.ends),
          'SUMMARY:' + esc(e.title),
          'LOCATION:' + esc(e.place),
          'END:VEVENT',
          'END:VCALENDAR',
          '',
        ].join('\r\n'),
      ],
      { type: 'text/calendar;charset=utf-8' },
    ),
    '活动-' + e.id + '.ics',
  )
}
</script>
<template>
  <div class="pagetitle">
    <h1>{{ wallet ? (archive?'测试记录':'我的票夹') : gate ? '现场核验' : queue ? (s.role==='club'?'我的申请':'待我审批') : '活动中心' }}</h1>
    <el-button
      v-if="s.role === 'student'"
      @click="router.push(wallet ? '/events' : '/events?wallet=1')"
      >{{ wallet ? '浏览全部活动' : '我的票夹' }}</el-button
    >
    <el-button v-if="freshness === '数据同步失败'" @click="refresh"
      >同步失败，点击重试</el-button
    >
    <div class="actions" v-if="['club','admin'].includes(s.role)">
      <el-button @click="router.push(queue?'/events':'/events?tasks=1')">{{queue?'全部活动':s.role==='admin'?'待我审批':'我的申请'}}</el-button>
      <ReviewActions v-if="s.role==='club'" />
    </div>
    <small>{{ filtered.length }} {{wallet?'张票':'个活动'}}</small>
  </div>
  <section class="panel">
    <el-alert v-if="route.query.id&&!drawer&&!s.busy" type="warning" title="此场次已下线或当前身份不可查看" :closable="false"/>
    <template v-if="wallet">
      <nav class="pocket-tabs" aria-label="票夹分类" v-if="!archive">
       <button v-for="[key,label] in pocketTabs" :key="key" :aria-pressed="(alias?.[0]||pocket)===key" @click="selectPocket(key)">{{alias?.[0]===key?alias[1]:label}} <b>{{pocketRows.filter(e=>belongs(e,alias?.[0]===key?pocket:key)).length}}</b></button>
      </nav>
      <div class="ticket-tools">
      <span v-if="alias">仅看{{alias[1]}} <el-button link @click="selectPocket('all')">清除</el-button></span>
      <span v-else-if="pocket==='done'">已签到的活动。取消和过期记录见「全部」。</span>
      <span v-else-if="pocket==='waiting'">含待确认的候补邀请，优先显示。</span>
      <el-button link :aria-expanded="ticketSearch" @click="ticketSearch=!ticketSearch">{{ticketSearch?'收起查询':'查找票据'}}</el-button><el-button link :aria-expanded="calendarOpen" @click="calendarOpen=!calendarOpen;exactDate=''">{{calendarOpen?'收起月历':'按月查看'}}</el-button>
      <el-button v-if="exactDate" @click="exactDate=''">清除日期 {{exactDate}}</el-button></div>
      <div v-if="calendarOpen" class="month">
        <div><button @click="month--">上月</button><b>{{new Date(monthStart).toISOString().slice(0,7)}}</b><button @click="month++">下月</button></div>
        <span v-for="d in '一二三四五六日'" :key="d">{{d}}</span>
        <button v-for="d in days" :key="d.stamp" :disabled="d.outside" :aria-pressed="exactDate===d.stamp" :aria-label="d.stamp+' '+d.count+' 场'" @click="exactDate=exactDate===d.stamp?'':d.stamp">{{d.label}}<small v-if="d.count">{{d.count}}场</small></button>
      </div></template>
    <div v-if="s.role==='student'&&!wallet" class="discovery-bar">
      <el-input v-model="q" clearable :prefix-icon="Search" placeholder="按活动名称搜索" />
      <button class="refine-btn" :aria-expanded="moreFilters" @click="moreFilters=!moreFilters">{{moreFilters?'收起筛选':'更多筛选'}}{{[onlySaved,theme,period,venue,phase,free,sortBy!=='time'].filter(Boolean).length||''}}</button>
      <el-button v-if="!small" @click="listMode=!listMode">{{listMode?'封面视图':'列表视图'}}</el-button>
    </div>
    <div v-if="!wallet" class="event-links">
      <div class="segmented" aria-label="场次日期"><button v-for="d in [0,1,2,7]" :key="d" :aria-pressed="dayFilter===d" @click="dayFilter=d;page=1">{{d===0?'全部日期':d===1?'今天':d===2?'明天':'七天内'}}</button></div>
    </div>
    <div v-show="moreFilters" v-if="s.role==='student'&&!wallet" class="event-links">
      <el-button :aria-pressed="onlySaved" :type="onlySaved?'primary':'default'" @click="onlySaved=!onlySaved;page=1"><Bookmark :size="16"/>只看本机收藏</el-button>
    </div>
    <div v-show="moreFilters" v-if="s.role==='student'&&!wallet" class="refine">
      <select aria-label="活动类型" v-model="theme"><option value="">全部类型</option><option v-for="v in themes.filter(t=>s.catalog.some(e=>themes[topic(e.title)]===t))" :key="v">{{v}}</option></select>
      <select aria-label="开始时段" v-model="period"><option value="">全部时段</option><option>上午</option><option>下午</option><option>晚上</option></select>
      <select aria-label="排序" v-model="sortBy"><option value="time">开始时间</option><option value="hot">报名人数</option><option value="close">截止时间</option></select>
      <el-checkbox v-model="free">排除行程冲突</el-checkbox>
      <el-button v-if="small" @click="listMode=!listMode">{{listMode?'封面视图':'列表视图'}}</el-button>
    </div>
    <nav v-if="gate" aria-label="核验进度" class="shift-tabs">
      <button v-for="tab in shiftTabs" type="button" :key="tab.key" :aria-pressed="phase===tab.key" @click="phase=tab.key">{{tab.label}} <b>{{tab.count}}</b></button>
    </nav>
    <div v-show="s.role!=='student'||(wallet?ticketSearch:moreFilters)" class="filters event-filters">
      <el-input v-if="s.role!=='student'||wallet"
        v-model="q"
        clearable
        :prefix-icon="Search"
        :placeholder="gate?'搜索活动、入口或场馆':'按活动名称搜索'" 
      /><el-select v-model="venue" clearable filterable placeholder="全部场馆"
        ><el-option
          v-for="v in s.venues"
          :key="v.id"
          :value="v.name" /></el-select
      ><el-select v-if="!gate && !(queue && s.role==='admin')" v-model="phase" clearable placeholder="全部状态"
        ><el-option v-for="(v, k) in options" :key="k" :value="k" :label="v"
      /></el-select>
    </div>
    <div v-if="hasFilters || (wallet && archived.length && (ticketSearch||archive))" class="filter-tools">
      <el-button v-if="hasFilters" link type="primary" @click="clearFilters">清除筛选</el-button>
      <el-button v-if="wallet && archived.length && (ticketSearch||archive)" link @click="toggleArchive">{{archive?'返回我的票夹':'测试记录（'+archived.length+'）'}}</el-button>
    </div>
    <el-skeleton v-if="s.busy" :rows="6" animated />
    <el-empty v-else-if="!filtered.length" :image-size="66" :description="hasFilters?'没有符合条件的场次':wallet?(pocket==='all'?'还没有活动票':'该分类暂无票据'):gate?'暂无核验任务':'暂无活动'">
      <el-button v-if="hasFilters" @click="clearFilters">显示全部</el-button>
      <el-button v-if="wallet&&!hasFilters&&pocket!=='all'" @click="selectPocket('all')">查看全部票据</el-button>
      <el-button v-else-if="wallet&&!hasFilters" @click="router.push('/events')">去活动中心</el-button>
    </el-empty>
    <div v-else-if="small || s.role==='student'" class="compact-events" :class="{gallery:s.role==='student'&&!wallet&&!listMode,stubs:wallet}">
      <button v-for="e in filtered.slice((page-1)*10,page*10)" :key="e.id" :aria-label="e.title" :aria-describedby="'state-'+e.id" @click="open(e)">
        <template v-if="wallet">
          <span class="pass-top" :class="group(e)"><span><CalendarRange :size="16"/> {{date(e.starts)}}</span><b :id="'state-'+e.id" class="event-state" :class="tone(e)">{{state(e).split(' · ')[0]}}</b></span>
          <span class="pass-main"><strong>{{ displayCopy(e.title) }}</strong><small><MapPin :size="15"/> {{ displayCopy(e.place) }}</small></span>
          <span class="pass-tail">
            <span v-if="group(e)==='offered'">{{date(ticket(e).expires)}} 前确认</span>
            <span v-else>{{ticket(e)?.state==='in'?'已签到':terminal(e)?'历史记录':group(e)==='waiting'?'等待空余席位':'活动详情'}}</span>
            <b>{{group(e)==='offered'?'处理邀请':group(e)==='booked'?'查看票据':'查看详情'}} →</b>
          </span>
        </template><template v-else>
        <span class="session-heading"><b>{{ displayCopy(e.title) }}</b><small :id="'state-'+e.id" class="event-state" :class="tone(e)">{{state(e)}}</small></span>
        <span><template v-if="e.sample_intro">体验活动 · </template>{{ displayCopy(e.place) }}<template v-if="!wallet"> · {{date(e.starts)}}</template></span>
        <EventCover v-if="!wallet && !gate && !queue && !listMode" :id="e.id" :version="versions[e.id]" wide />
        <span v-if="s.role==='student'&&!wallet && available(e)&&!ticket(e)&&!full(e)" class="places">余 {{Math.max(0,e.capacity-Number(e.booked)-Number(e.offered||0))}} 席</span>
        <span v-if="gate">累计签到 {{e.arrived}} 人 · {{e.entrance}} · 核验 {{date(e.gate_start!)}} 至 {{date(e.gate_stop!)}}</span>
        <span v-if="queue && s.reviews[e.id]">{{s.reviews[e.id]}}</span></template>
      </button>
    </div>
    <el-table
      v-else
      :data="filtered.slice((page - 1) * 10, page * 10)"
      @row-click="open"
      ><el-table-column label="活动" min-width="210"
        ><template #default="{ row }"
          ><div class="event-cell"><EventCover v-if="!gate" :id="row.id" :version="versions[row.id]" /><el-button link type="primary" @click.stop="open(row)">{{ displayCopy(row.title) }}</el-button></div></template
        ></el-table-column
      ><el-table-column
        prop="place"
        label="场馆"
        min-width="100" /><el-table-column label="开始时间" min-width="120"
        ><template #default="{ row }">{{
          date(row.starts)
        }}</template></el-table-column
      ><el-table-column v-if="gate" label="入口与核验时间" min-width="170"
        ><template #default="{ row }"
          >{{ row.entrance }} · {{ date(row.gate_start) }} 至
          {{ date(row.gate_stop) }}</template
        ></el-table-column
      ><el-table-column v-if="gate" label="累计签到" width="105"><template #default="{row}">{{row.arrived}} 人</template></el-table-column><el-table-column label="状态" 
        ><template #default="{ row }"><span class="event-state" :class="tone(row)">{{state(row)}}</span></template></el-table-column
      ><template #empty
        ><el-empty description="没有符合条件的活动" /></template></el-table
    ><el-pagination
      v-model:current-page="page"
      :hide-on-single-page="true" :pager-count="5" :page-size="10"
      :total="filtered.length"
      layout="total, prev, pager, next"
    />
  </section>
  <el-drawer
    v-model="drawer"
    :title="wallet?'票据详情':'活动详情'"
    :class="{'personal-detail':s.role==='student'}"
    size="min(520px,96vw)"
    @close="
      route.path === '/events' &&
      Number(route.query.id) === current?.id &&
      router.replace({
        path: '/events',
        query: { ...route.query, id: undefined, venue: venue || undefined },
      })
    "
    ><template v-if="current"
      ><header class="detail-title">
        <span class="event-state" :class="tone(current)">{{state(current)}}</span>
        <h1>{{ displayCopy(current.title) }}</h1>
      </header>
      <section v-if="current.sample_intro" class="sample-intro">
        <strong>活动安排</strong>
        <p>{{current.sample_intro}}</p>
        <small>体验活动 · 可在这里练习报名，不代表学校实际安排。</small>
      </section>
      <el-alert v-if="s.role==='student'&&clashes.length" type="warning" :closable="false" :title="'与已有日程重叠 · '+clashes.map(e=>e.title).join('、')"/>
      <div v-if="s.role==='student'" class="cover-slot"><el-skeleton v-if="!art.ready.value" animated :rows="3"/><EventCover v-else :id="current.id" :version="versions[current.id]" wide/></div>

      <div v-if="!gate" class="detail-facts">
        <div><CalendarRange :size="18"/><span>{{date(current.starts)}} — {{dayStamp(current.starts)===dayStamp(current.ends)?date(current.ends).slice(-5):date(current.ends)}}</span></div>
        <div><MapPin :size="18"/><span>{{ displayCopy(current.place) }} <template v-if="current.floor_no"> · {{current.floor_no}}F {{current.room_name}}</template></span></div>
        <div class="seat-line"><span>已确认 <b>{{current.booked}}</b> / {{current.capacity}}</span><span v-if="current.offered">预留 {{current.offered}}</span><span>候补 {{current.waiting}}</span>
          <strong v-if="available(current)&&!mine">{{full(current)?'名额已满':'余 '+Math.max(0,current.capacity-current.booked-Number(current.offered||0))+' 席'}}</strong>
        </div>
        <progress :value="Number(current.booked)+Number(current.offered||0)" :max="Math.max(1,current.capacity)" aria-label="已确认和预留席位"></progress>
      </div>
      <p class="next-step" v-if="(s.role==='admin'||(s.role==='club'&&current.owner===s.user))&&['draft','pending','rejected'].includes(current.phase)">
        {{current.phase==='pending'?(s.role==='admin'?'请核对场地、时段和名额，再决定是否发布。':'申请已提交，等待校方审核。'):current.phase==='rejected'?'请对照退回意见修改申请。':'草稿尚未发布，请核对信息后提交审核。'}}
      </p>
      <p v-if="mine && terminal(current)" class="timing">我的记录 · {{mine.state==='in'?'已签到':mine.state==='waiting'?'曾加入候补':mine.state==='offered'?'曾收到候补邀请':'已报名'}}</p>
      <ArrivalView v-if="drawer && s.role==='student' && current.phase==='live' && current.starts>now"
        :key="[s.user,current.id,current.revision].join('/')" :event="current" :now="now" :gap="preferences(s.user).gap"/>
      <RoundPanel
        v-if="drawer && current.phase==='live' && !terminal(current) && (
          (s.role==='club' && current.owner===s.user) ||
          (s.role==='student' && (mine?.state==='booked' || mine?.state==='in'))
        )"
        :key="['workstations',s.user,s.role,current.id,current.revision].join('/')"
        :event="current"
      />
      <ReviewActions v-if="s.role==='admin'||(s.role==='club'&&current.owner===s.user)" :key="current.id" :event="current"/>

      <p v-if="s.role==='student' && current.phase==='live' && current.ends>now" class="timing">
        <template v-if="mine?.state==='offered'">{{mine.expires>now?'席位已为你预留，请在 '+date(mine.expires)+' 前确认。':'邀请已过期，请刷新查看最新状态。'}}</template>
        <template v-else-if="mine?.state==='booked'">已确认席位。请打开电子票查看签到时间与入口。</template>
        <template v-else-if="mine?.state==='in'">已完成签到。</template>
        <template v-else>{{Number(current.register_at)>now?'开放报名 '+date(current.register_at!):'报名截止 '+date(current.deadline)}}（北京时间）
        <template v-if="mine?.state==='waiting'"> · 空出名额后按顺序递补</template></template>
      </p>
      <p v-if="s.role==='student' && mine && !terminal(current) && mine.state!=='in' && cancelBlock &&
        !(mine.state==='offered' && mine.expires<=now)" class="timing">{{cancelBlock}}</p>
      <p v-if="s.role === 'gate' && !current.can_checkin">本场签到已关闭</p>
      <section v-if="gate && current.can_checkin" class="gate-brief">
        <h3>{{ displayCopy(current.place) }} · {{current.entrance||'授权入口'}}</h3>
        <p>核验时间 · {{date(current.gate_start!)}} 至 {{date(current.gate_stop!)}}</p>
        <strong>累计签到 {{current.arrived}} 人</strong>
        <p role="status" v-if="now<Number(current.gate_start)">距离开放还有 {{gateWait(Number(current.gate_start)-now)}}，开放后可进入核验。</p>
        <p role="status" v-else-if="now>=Number(current.gate_stop)||terminal(current)">核验已截止</p>
        <p role="status" v-else>核验已开放，请确认入口后开始。</p>
      </section>
      <div class="event-links secondary-links">
        <el-button v-if="s.role==='student'&&current.phase==='live'&&!terminal(current)&&Number(current.public_catalog)!==0" @click="router.push({path:'/chat',query:{event:current.id}})"><MessagesSquare :size="16"/>问小知这场</el-button>

        <el-button v-if="s.role==='student'&&current.phase==='live'" @click="router.push('/buddies?id='+current.id)">找搭子</el-button>
        <el-button v-if="s.role==='student'" @click="bookmark(current.id)"><Bookmark :size="16"/>{{ saved.includes(current.id)?'取消收藏':'收藏到本机' }}</el-button>
        <el-button v-if="current.place && current.phase==='live'" @click="router.push({path:'/screen',query:{venue:current.place}})"><MapPin :size="16"/>场馆大屏</el-button>
        <el-button v-if="current.place&&s.role==='student'" @click="router.push({path:'/map',query:{venue:current.place}})"><MapPin :size="16"/>查看路线</el-button>
        <el-button v-if="s.role==='student'" @click="router.push({path:'/chat',query:{venue:current.place}})"><MessagesSquare :size="16"/>问同场馆活动</el-button>
        <el-button v-if="s.role==='admin'||(s.role==='club'&&current.owner===s.user)" @click="router.push({path:'/planning',query:{id:current.id}})"><CalendarRange :size="16"/>进入筹备</el-button>
      <el-button v-if="current.phase==='live' && Number(current.public_catalog)!==0" link type="primary" @click="shareEvent(current)">复制活动链接</el-button>
      </div>

      <template v-if="s.role==='admin'||(s.role==='club'&&current.owner===s.user)">
        <div class="cover-slot"><EventCover v-if="art.ready.value" :id="current.id" :version="versions[current.id]" wide/></div>
      <div class="art-editor" v-if="s.role==='admin'||(s.role==='club'&&s.user===current.owner)">
        <input ref="fileInput" hidden type="file" accept="image/png,image/jpeg" @change="art.upload($event,current!.id)"/>
        <el-button v-if="art.ready.value" :loading="art.saving.value" @click="fileInput?.click()">{{versions[current.id]?'更换封面':'上传封面'}}</el-button>
        <el-button v-else @click="art.refresh">重新获取封面</el-button>
        <small>JPEG / PNG · 不超过 900 KB，长边 ≤ 2048 像素</small>
      </div>
      </template>
      <div class="actions detail-actions secondary-tools">
        <el-button :icon="Download" @click="poster">二维码海报</el-button
        ><el-button v-if="!terminal(current)" @click="calendar">加入日历</el-button
        ><template v-if="s.role==='admin'||(s.role==='club'&&current.owner===s.user)"
          ><el-button v-if="['live','ended'].includes(current.phase)" @click="byPurpose(true)">导出现场名单</el-button>
          <el-button v-if="['live','ended'].includes(current.phase)" @click="byPurpose(false)">导出复盘汇总</el-button>
          <el-button @click="report('plan.docx')">导出策划纪要</el-button
          ><el-button @click="report('review.xlsx')"
            >导出报名签到表</el-button
          ></template
        ><Collaboration
          ref="collaboration"
          :key="current.id"
          :event="current"
          v-if="
            s.role === 'admin' ||
            (s.role === 'club' && current.owner === s.user) ||
            (s.role === 'student' &&
              current.phase === 'live' &&
              s.tickets.some(
                (t) =>
                  t.event_id === current!.id &&
                  ['booked', 'in'].includes(t.state),
              ))
          "
        />
        <EventServices v-if="drawer" :key="current.id" :event="current"/>
      </div></template>
    <template #footer v-if="current&&(gate?(current.can_checkin&&current.phase==='live'&&now>=Number(current.gate_start)&&now<Number(current.gate_stop)):s.role!=='student'||canAct)">
      <div class="actions primary-ticket-actions"  :class="{checkpoint:s.role==='gate'}">
        <template v-if="s.role === 'student' && mine && current.phase === 'live' && current.ends > now">
          <el-button
            v-if="mine.state === 'offered' && !confirmBlock"
            type="primary"
            :loading="busy"
            @click="manage('confirm')"
            >确认递补席位</el-button
          >
          <el-button
            v-if="!cancelBlock"
            :loading="busy"
            @click="manage('cancel')"
            >{{
              mine.state === 'waiting'
                ? '退出候补'
                : mine.state === 'offered'
                  ? '放弃席位'
                  : '取消报名'
            }}</el-button
          >
        </template>
        <el-button
          v-if="
            (s.role === 'gate' &&
              current.can_checkin &&
              current.phase === 'live' &&
              now >= Number(current.gate_start) &&
              now < Number(current.gate_stop)) ||
            (s.role === 'student' && !terminal(current) && ['booked', 'in'].includes(mine?.state))
          "
          type="primary"
          @click="attendance(current, s.role, s.load, poster, calendar)"
          >{{ s.role === 'gate' ? '开启现场核验' : '查看电子票' }}</el-button
        ><el-button
          v-if="
            s.role === 'student' &&
            !s.tickets.some((t) => t.event_id === current!.id) &&
            available(current)
          "
          type="primary"
          :loading="busy"
          @click="join"
          >{{full(current)?'申请候补':'报名参加'}}</el-button
        ><el-button v-if="current.phase==='live' && (s.role==='admin'||(s.role==='club'&&current.owner===s.user))"
          @click="attendance(current,s.role,s.load,poster,calendar)">{{s.role==='admin'?'签到规则与更正':'设置签到规则'}}</el-button>

      </div>
    </template>
    </el-drawer
  >
</template>

<style scoped>
.detail-title h1{font-size:clamp(21px,4vw,26px);line-height:1.35;overflow-wrap:anywhere;margin:10px 0 16px;letter-spacing:-.02em}
.detail-facts{display:grid;gap:12px;margin:16px 0;font-size:15px}
.detail-facts>div{display:flex;align-items:center;gap:10px;flex-wrap:wrap}
.detail-facts svg{color:var(--el-color-primary)}
.detail-facts .seat-line{font-size:14px;color:var(--muted)}
.seat-line strong{margin-left:auto;color:var(--el-color-primary)}
.detail-facts progress{width:100%;height:7px;accent-color:var(--el-color-primary)}
.next-step{line-height:1.65;border-left:3px solid var(--el-color-primary);padding-left:12px}
.secondary-links,.secondary-tools{border-top:1px solid var(--line);padding-top:14px;margin-top:16px}
.secondary-links :deep(.el-button){border:0;background:transparent;padding:4px;font-size:13px}

.cover-slot{aspect-ratio:2.08;max-height:245px;width:100%;margin:14px auto 20px;overflow:hidden;border-radius:14px;background:var(--el-fill-color-light)}
.event-cell :deep(img){box-shadow:0 2px 6px #16132714}
.compact-events button:hover{background:var(--el-fill-color-lighter)}

.event-cell,.art-editor{display:flex;align-items:center;gap:12px}
.art-editor{margin:12px 0;flex-wrap:wrap}
.event-cell :deep(.el-button){white-space:normal;line-height:1.5;text-align:left;height:auto}
.compact-events .event-cover.wide{margin:4px 0 0}

.filter-tools{display:flex;justify-content:space-between;margin:8px 0;gap:10px}
.compact-events button{display:grid;width:100%;padding:16px 0;gap:8px;border-top:1px solid var(--el-border-color);text-align:left;line-height:1.5;overflow-wrap:anywhere}
.compact-events span:first-child{display:flex;justify-content:space-between;gap:10px}
.compact-events b{font-size:16px}
.compact-events small{color:var(--el-color-primary);flex-shrink:0;max-width:45%;font-size:13px}
.compact-events span+span,.timing{font-size:14px;color:var(--el-text-color-regular)}
@media(max-width:760px){
.event-filters{display:grid;grid-template-columns:1fr 1fr;gap:8px}
.event-filters :deep(.el-input){grid-column:1/-1}
.event-filters :deep(.el-select:last-child:nth-child(2)){grid-column:1/-1}
.pagetitle{flex-wrap:wrap;gap:8px}
}
.shift-tabs{display:flex;gap:8px;flex-wrap:wrap;margin:0 0 16px}
.shift-tabs button{border:1px solid var(--el-border-color);border-radius:10px;color:inherit;background:var(--el-bg-color);font:inherit;font-size:14px;min-height:44px;padding:0 12px;cursor:pointer}
.shift-tabs button[aria-pressed=true]{background:var(--el-color-primary);color:white;border-color:transparent}
.shift-tabs b{margin-left:4px;font-variant-numeric:tabular-nums}
@media(max-width:540px){.shift-tabs{gap:4px}.shift-tabs button{padding:0 5px;font-size:13px;flex:auto}}
</style>
<style scoped>
.discovery-bar{display:flex;align-items:center;gap:10px;margin:0 0 12px}
.discovery-bar .el-input{flex:1;min-width:0;max-width:520px}
.refine-btn{background:var(--el-bg-color);color:inherit;border:1px solid var(--line);border-radius:10px;cursor:pointer;padding:9px 14px;font-weight:500;white-space:nowrap}
.refine-btn[aria-expanded=true]{color:var(--el-color-primary);border-color:currentColor}
.gallery .session-heading{align-items:start;flex-direction:column}
.gallery .session-heading small{max-width:100%;width:100%;font-size:13px;line-height:1.5;font-weight:600}
.gallery .session-heading .offered{color:#a7460b}
:global(.dark) .gallery .session-heading .offered{color:#ffc282}
.gallery .session-heading .closed{color:var(--muted);font-weight:400}
.gallery .session-heading b{font-size:17px;line-height:1.5}
</style>

<style scoped>
.pocket-tabs{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));border-bottom:1px solid var(--line);max-width:600px}
.pocket-tabs button{cursor:pointer;color:var(--muted);border:0;border-bottom:3px solid transparent;background:transparent;padding:4px 0;min-height:44px;font-size:14px}
.pocket-tabs button[aria-pressed=true]{color:var(--el-color-primary);font-weight:700;border-color:currentColor}
.pocket-tabs b{font-size:12px;font-variant-numeric:tabular-nums}
.ticket-tools{display:flex;gap:12px;align-items:center;flex-wrap:wrap;font-size:14px;color:var(--muted);margin-bottom:10px}
.ticket-tools .el-button.is-link{min-height:44px;margin:0;padding:4px}
@media(max-width:440px){.pocket-tabs b{display:block}}
.shell .panel .event-state,.event-state{display:inline-flex;align-items:center;justify-content:center;gap:5px;flex-shrink:0;width:fit-content;color:var(--tone);background:color-mix(in srgb,var(--tone) 10%,var(--surface));border-radius:8px;padding:4px 8px;font-size:13px;line-height:1.4;font-weight:600}
.event-state.neutral{--tone:var(--muted)}
.event-state.positive{--tone:var(--el-color-primary)}
.event-state.attention{--tone:#985003}
.event-state.negative{--tone:#ab3243}
.event-state.positive::before{content:'✓'}
.event-state.attention::before{content:'!'}
.event-state.negative::before{content:'×'}
:global(html.dark .event-state.attention){--tone:#ffcf86}
:global(html.dark .event-state.negative){--tone:#ffa7ac}
.shell .panel .compact-events.stubs>button{padding:0;gap:0;border-radius:18px;box-shadow:0 5px 16px #29375808}
.shell .panel .stubs>button>.pass-top,.shell .panel .stubs>button>.pass-tail{padding:13px 16px;display:flex;align-items:center;justify-content:space-between;gap:6px}
.pass-top{background:var(--soft);font-size:15px;font-weight:600}
.pass-top>span,.pass-main small{display:flex;align-items:center;gap:6px}

.shell .panel .stubs>button>.pass-main{padding:18px 16px;display:grid;gap:8px;flex:1}
.pass-main strong{font-size:18px;line-height:1.4}
.shell .panel .stubs>button>.pass-main small{font-size:14px;color:var(--muted)}
.pass-tail{border-top:1px dashed var(--line);font-size:13px;color:var(--muted)}
.pass-tail b{color:var(--el-color-primary)}
.secondary-tools.detail-actions{position:static;display:flex;flex-wrap:wrap;gap:8px}
.primary-ticket-actions{display:flex;gap:10px;flex-wrap:wrap;align-items:center}
.primary-ticket-actions :deep(.el-button){min-height:44px;margin:0;flex:1 1 auto}
.primary-ticket-actions :deep(.el-button--primary){order:-1;flex-grow:3}
:global(.personal-detail .el-drawer__footer){padding:12px 18px calc(12px + env(safe-area-inset-bottom));border-top:1px solid var(--line);box-shadow:0 -4px 18px #142b5010}
@media(max-width:600px){
 .pocket-tabs{display:grid;grid-template-columns:repeat(6,minmax(0,1fr));gap:4px}
 .pocket-tabs button{padding:7px 0;font-size:13px}
 .pocket-tabs b{display:block;margin:2px 0 0;font-size:16px}
}
</style>

<style scoped>
.gate-brief{border-radius:16px;padding:18px;background:var(--el-fill-color-light);line-height:1.6}
.gate-brief h3,.gate-brief p:last-child{margin:0}
.gate-brief strong{font-size:19px;color:var(--el-color-primary)}
.gate-brief p:last-child{margin-top:10px}
</style>

<style scoped>
.sample-intro{margin:10px 0 20px;line-height:1.75}.sample-intro p{margin:4px 0;font-size:15px}.sample-intro small{color:var(--muted)}
</style>
