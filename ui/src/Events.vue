<script setup lang="ts">
import { computed, onActivated, onDeactivated, onUnmounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Search } from '@element-plus/icons-vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Bookmark, CalendarRange, MapPin } from 'lucide-vue-next'
import { displayCopy } from './campusProfile'
import { badgeFor, indexTickets, pocketAliases, pocketFor, pocketTabs, ticketDays } from './ticketView'
import EventCover from './EventCover.vue'
import EventDetailDrawer from './EventDetailDrawer.vue'
import { useArtwork } from './artwork'
import { useWebSocket } from './useWebSocket'
import ReviewActions from './ReviewActions.vue'
import { useCampus, type EventRow } from './store'
import { download, form, http } from './http'
import { themes, topic } from './places'
import {
  EVENT_PHASES,
  buildEventIcsBlob,
  buildMonthGrid,
  dayIndex,
  dayStamp,
  formatEventDate,
  renderEventPosterBlob,
  walletActionBlocked,
  type WalletAction,
  type WalletTicket,
} from './eventsHelpers'

const art = useArtwork()
const { versions } = art
const s = useCampus(),
  route = useRoute(),
  router = useRouter(),
  detailDrawer = ref<InstanceType<typeof EventDetailDrawer>>(),
  q = ref(''),
  venue = ref(''),
  phase = ref(''),
  page = ref(1),
  current = ref<EventRow>(),
  drawer = ref(false),
  busy = ref(false),
  now = ref(0),
  archive = ref(false),
  dayFilter = ref(0),
  period = ref(''),
  theme = ref(''),
  free = ref(false),
  sortBy = ref('time'),
  listMode = ref(false),
  exactDate = ref(''),
  month = ref(0),
  calendarOpen = ref(false),
  onlySaved = ref(false),
  saved = ref<number[]>([]),
  pocket = ref('all'),
  ticketSearch = ref(false)

const phases = EVENT_PHASES
const date = formatEventDate
const queue = computed(() => route.query.tasks === '1' && ['club', 'admin'].includes(s.role))
const wallet = computed(() => route.query.wallet === '1' && s.role === 'student')
const gate = computed(() => s.role === 'gate' && route.query.gate === '1')
const { freshness, refresh } = useWebSocket(
  async () => {
    await s.load(true)
    await detailDrawer.value?.refreshCollaboration()
  },
  () => route.path === '/events' && !!s.user,
)

let clock = 0
function tick() {
  now.value = Math.floor((s.synced + performance.now()) / 1000)
}
onActivated(() => {
  tick()
  clock = window.setInterval(tick, 1000)
  refresh()
  sync()
})
onDeactivated(() => clearInterval(clock))
onUnmounted(() => clearInterval(clock))

const ticketIndex = computed(() => indexTickets(s.tickets))
const ticket = (e: EventRow) => ticketIndex.value.get(e.id)
const media = window.matchMedia('(max-width: 760px)')
const small = ref(media.matches)
const moreFilters = ref(false)
const resize = () => (small.value = media.matches)
media.addEventListener('change', resize)
onUnmounted(() => media.removeEventListener('change', resize))

const archived = computed(() => s.events.filter((e) => Number(e.public_catalog) === 0 && ticket(e)))
const terminal = (e: EventRow) => ['ended', 'cancelled'].includes(e.phase) || e.ends <= now.value
const full = (e: EventRow) => Number(e.booked) + Number(e.offered || 0) >= e.capacity
const available = (e: EventRow) => e.phase === 'live' && !terminal(e) && now.value >= Number(e.register_at || 0) && now.value < e.deadline

function dateMatch(e: EventRow) {
  if (wallet.value || !dayFilter.value) return true
  if (dayFilter.value === 2) return !terminal(e) && dayIndex(e.starts) === dayIndex(now.value) + 1
  const offset = dayIndex(e.starts) - dayIndex(now.value)
  return !terminal(e) && offset >= 0 && offset < dayFilter.value
}
function shiftMatch(e: EventRow) {
  return (
    e.can_checkin &&
    e.phase === 'live' &&
    Number(e.gate_stop) > now.value &&
    dateMatch(e) &&
    (!venue.value || e.place === venue.value) &&
    [e.title, e.entrance, e.place].join(' ').toLowerCase().includes(q.value.trim().toLowerCase())
  )
}
const shifts = computed(() => s.catalog.filter(shiftMatch))
const gateActive = computed(() => shifts.value.filter((e) => Number(e.gate_start) <= now.value).length)
const shiftTabs = computed(() => [
  { key: '', label: '全部任务', count: shifts.value.length },
  { key: 'active', label: '核验中', count: gateActive.value },
  { key: 'later', label: '待开放', count: shifts.value.length - gateActive.value },
])
function group(e: EventRow) {
  if (queue.value) return e.phase
  if (gate.value) return now.value < Number(e.gate_start) ? 'later' : 'active'
  if (e.phase === 'cancelled') return 'cancelled'
  if (terminal(e)) return 'ended'
  if (wallet.value) return ticket(e)?.state === 'offered' && ticket(e).expires <= now.value ? 'expired' : ticket(e)?.state
  if (s.role === 'student') return ticket(e) ? 'mine' : available(e) ? (full(e) ? 'wait' : 'open') : now.value < Number(e.register_at) ? 'scheduled' : 'closed'
  return e.phase
}
const options = computed<Record<string, string>>(() =>
  wallet.value
    ? { offered: '待确认', booked: '已报名', waiting: '候补中', in: '已签到', expired: '邀请已过期', ended: '已结束', cancelled: '已取消' }
    : s.role === 'student'
      ? { open: '可报名', wait: '可候补', mine: '已参与', scheduled: '未开放', closed: '报名截止', ended: '已结束', cancelled: '已取消' }
      : queue.value
        ? { draft: '草稿', pending: '待审核', rejected: '已退回' }
        : phases,
)
function overlap(c: EventRow, e: EventRow) {
  const t = ticket(e)
  return (
    c.id !== e.id &&
    !terminal(c) &&
    !terminal(e) &&
    e.starts < c.ends &&
    c.starts < e.ends &&
    (['booked', 'in'].includes(t?.state) || (t?.state === 'offered' && t.expires > now.value))
  )
}
function matches(e: EventRow) {
  if (s.role !== 'student') return true
  if (exactDate.value && dayStamp(e.starts) !== exactDate.value) return false
  if (wallet.value) return true
  const hour = Math.floor((e.starts + 28800) / 3600) % 24
  return (
    (!period.value || period.value === (hour < 12 ? '上午' : hour < 18 ? '下午' : '晚上')) &&
    (!theme.value || themes[topic(e.title)] === theme.value) &&
    (!free.value || !s.events.some((o) => overlap(e, o)))
  )
}
const monthStart = computed(() => {
  const d = new Date((now.value + 28800) * 1000)
  return Date.UTC(d.getUTCFullYear(), d.getUTCMonth() + month.value, 1)
})
const ticketCounts = computed(() => ticketDays(s.catalog, ticketIndex.value, dayStamp))
const days = computed(() => buildMonthGrid(monthStart.value, ticketCounts.value))

async function shareEvent(e: EventRow) {
  try {
    await navigator.clipboard.writeText(location.origin + location.pathname + '#/events?id=' + e.id)
    ElMessage.success('活动链接已复制')
  } catch {
    ElMessage.warning('请从地址栏复制链接')
  }
}
const saveKey = computed(() => 'zx:saved:' + s.user)
watch(
  saveKey,
  (key) => {
    onlySaved.value = false; saved.value = []
    try {
      const ids = JSON.parse(localStorage.getItem(key) || '[]')
      if (Array.isArray(ids)) saved.value = ids.filter(Number.isSafeInteger)
    } catch {}
  },
  { immediate: true },
)
function bookmark(id: number) {
  const next = saved.value.includes(id) ? saved.value.filter((x) => x !== id) : [...saved.value, id]
  try {
    localStorage.setItem(saveKey.value, JSON.stringify(next)); saved.value = next
  } catch {
    ElMessage.error('浏览器未允许本机收藏')
  }
}

const clashes = computed(() => (current.value ? s.events.filter((e) => overlap(current.value!, e)) : []))
const hasFilters = computed(() => !!(exactDate.value || free.value || theme.value || period.value || dayFilter.value || onlySaved.value || q.value || venue.value || phase.value))
function clearFilters() {
  exactDate.value = ''; period.value = ''; theme.value = ''; free.value = false; sortBy.value = 'time'
  dayFilter.value = 0; onlySaved.value = false; q.value = ''; venue.value = ''; phase.value = ''; page.value = 1
}
function toggleArchive() {
  archive.value = !archive.value; pocket.value = 'all'; clearFilters()
}
const mine = computed(() => current.value && ticket(current.value))
function state(e: EventRow) {
  if (e.phase !== 'live') return phases[e.phase]
  if (gate.value) return now.value >= Number(e.gate_stop) ? '签到已截止' : now.value < Number(e.gate_start) ? '待开放' : '核验中'
  if (e.ends <= now.value) return '已结束'
  const t = ticket(e)
  if (!t && s.role === 'student') return options.value[group(e)] || '已发布'
  if (t?.state === 'offered') {
    const left = Math.ceil(t.expires - now.value)
    if (left >= 3600) return '待确认 · 还剩 ' + Math.floor(left / 3600) + '小时' + Math.floor((left % 3600) / 60) + '分'
    return left > 0 ? '待确认 · ' + Math.floor(left / 60) + '分' + (left % 60) + '秒' : '邀请已过期'
  }
  return ({ booked: '已报名', waiting: '候补中', in: '已签到' } as Record<string, string>)[t?.state] || phases[e.phase]
}

const cancelBlock = computed(() => (current.value && mine.value ? walletActionBlocked('cancel', current.value, mine.value, now.value) : ''))
const confirmBlock = computed(() => (current.value && mine.value ? walletActionBlocked('confirm', current.value, mine.value, now.value) : ''))
async function manage(action: WalletAction) {
  const e = current.value, t: WalletTicket | undefined = mine.value
  if (!e || !t || busy.value) return
  tick()
  const reason = walletActionBlocked(action, e, t, now.value)
  if (reason) { ElMessage.warning(reason); await s.load(true); return }
  const label = action === 'confirm' ? '确认递补席位' : t.state === 'waiting' ? '退出候补' : t.state === 'offered' ? '放弃席位' : '取消报名'
  const consequence = action === 'confirm' ? '确认后将获得正式席位。' : t.state === 'waiting' ? '退出后将失去当前排队顺位。' : '席位可能立即递补给他人。' + (now.value >= e.deadline ? '报名已截止，取消后无法重新报名。' : '')
  const request = { id: e.id, ticketId: t.ticket_id, actionVersion: t.actionVersion, revision: t.revision, ticketState: t.state, expires: t.expires }
  const owner = s.user
  if (!(await ElMessageBox.confirm('「' + e.title + '」' + consequence, label + '？', { confirmButtonText: label, cancelButtonText: '返回' }).catch(() => false))) return
  tick()
  const latest = mine.value
  if (busy.value || s.user !== owner || !drawer.value || current.value?.id !== request.id || current.value.revision !== request.revision || !latest || latest.ticket_id !== request.ticketId || latest.state !== request.ticketState || latest.expires !== request.expires || walletActionBlocked(action, current.value, latest, now.value)) {
    ElMessage.warning('席位或场次已变化，请重新查看票夹')
    return
  }
  busy.value = true
  try {
    await http.post('/api/' + action, form(request)); ElMessage.success(label + '成功')
  } finally {
    try { await s.load(true) } finally { busy.value = false }
  }
}

const alias = computed(() => (Object.prototype.hasOwnProperty.call(pocketAliases, pocket.value) ? pocketAliases[pocket.value] : undefined))
function belongs(e: EventRow, key: string) {
  if (key === 'all') return true
  const g = group(e)
  if (key === 'in') return ticket(e)?.state === 'in'
  if (key === 'past') return terminal(e) || g === 'expired'
  if (key === 'booked' || key === 'offered') return g === key
  return pocketFor(ticket(e)?.state, terminal(e) || g === 'expired') === key
}
const tone = (e: EventRow) => {
  const status = group(e)
  return badgeFor(status === 'mine' ? ticket(e)?.state : status)
}
const pocketRows = computed(() => s.catalog.filter((e) => ticket(e)))
function selectPocket(key: string) {
  archive.value = false; clearFilters(); pocket.value = key
  router.replace({ query: { ...route.query, pocket: key, venue: undefined } }); page.value = 1
}
const canAct = computed(() => {
  const e = current.value, t = mine.value
  if (!e || terminal(e) || e.phase !== 'live') return false
  return t ? ['booked', 'in'].includes(t.state) || !cancelBlock.value || !confirmBlock.value : available(e)
})
const filtered = computed(() =>
  (wallet.value ? (archive.value ? archived.value : pocketRows.value.filter((e) => belongs(e, pocket.value))) : s.catalog)
    .filter(
      (e) =>
        matches(e) &&
        dateMatch(e) &&
        (!onlySaved.value || wallet.value || saved.value.includes(e.id)) &&
        (!queue.value || (s.role === 'admin' ? e.phase === 'pending' : e.owner === s.user && ['draft', 'pending', 'rejected'].includes(e.phase))) &&
        (!wallet.value || ticket(e)) &&
        (gate.value ? shiftMatch(e) : (!q.value || e.title.toLowerCase().includes(q.value.trim().toLowerCase())) && (!venue.value || e.place === venue.value)) &&
        (!phase.value || group(e) === phase.value),
    )
    .sort((a, b) =>
      gate.value
        ? Number(a.gate_start) - Number(b.gate_start)
        : wallet.value
          ? Number(group(b) === 'offered') - Number(group(a) === 'offered') || Number(terminal(a)) - Number(terminal(b)) || (terminal(a) ? b.starts - a.starts : a.starts - b.starts)
          : Number(terminal(a)) - Number(terminal(b)) || (sortBy.value === 'hot' ? Number(b.booked) - Number(a.booked) : sortBy.value === 'close' ? a.deadline - b.deadline : 0) || (terminal(a) ? b.starts - a.starts : a.starts - b.starts),
    ),
)

watch([wallet, gate, queue], () => {
  clearFilters(); pocket.value = 'all'; ticketSearch.value = false; moreFilters.value = false; calendarOpen.value = false; month.value = 0; archive.value = false
  venue.value = String(route.query.venue || ''); q.value = ''; phase.value = ''; page.value = 1
})
watch([venue, q, phase, exactDate, free, theme, period, sortBy], () => (page.value = 1))
watch(filtered, () => (page.value = Math.min(page.value, Math.max(1, Math.ceil(filtered.value.length / 10)))))
watch(
  () => route.fullPath,
  () => {
    if (route.path !== '/events' || (!queue.value && !gate.value)) return
    const filter = String(route.query.status || '')
    const allowed = gate.value ? ['active', 'later'] : s.role === 'club' ? ['draft', 'pending', 'rejected'] : ['pending']
    if (route.query.from === 'assistant') { clearFilters(); if (allowed.includes(filter)) phase.value = filter }
  },
  { immediate: true, flush: 'post' },
)
function sync() {
  if (route.path !== '/events') { drawer.value = false; return }
  if (route.query.id) { current.value = s.events.find((e) => e.id === Number(route.query.id)); drawer.value = !!current.value }
  else drawer.value = false
}
watch(() => route.query.venue, (value) => { if (route.path === '/events') venue.value = String(value || '') }, { immediate: true })
watch(() => [route.fullPath, s.events], sync, { immediate: true })
watch(
  () => [route.query.calendar, route.query.saved, route.query.wallet, route.path],
  () => {
    if (route.path !== '/events') return
    calendarOpen.value = wallet.value && route.query.calendar === '1'
    onlySaved.value = s.role === 'student' && route.query.saved === '1'
  },
  { immediate: true, flush: 'post' },
)
watch(
  () => [route.path, route.query.wallet, route.query.pocket],
  () => {
    if (route.path === '/events' && wallet.value) {
      const key = String(route.query.pocket || 'all')
      pocket.value = pocketTabs.some(([k]) => k === key) || Object.prototype.hasOwnProperty.call(pocketAliases, key) ? key : 'all'
    }
  },
  { immediate: true, flush: 'post' },
)
function open(e: EventRow) {
  router.push({ path: '/events', query: { ...route.query, venue: venue.value || undefined, id: e.id } })
}
function closeDrawer() {
  if (route.path === '/events' && Number(route.query.id) === current.value?.id) {
    router.replace({ path: '/events', query: { ...route.query, id: undefined, venue: venue.value || undefined } })
  }
}
async function poster() {
  if (!current.value) return
  const blob = await renderEventPosterBlob(current.value, location.origin)
  if (blob) download(blob, '活动-' + current.value.id + '-海报.png')
}
async function byPurpose(roster: boolean) {
  const e = current.value
  if (!e || busy.value) return
  const purpose = roster ? 'roster' : s.role === 'admin' ? 'school-review' : 'review'
  if (!(await ElMessageBox.confirm(roster ? '仅用于本人负责场次的现场核对，请妥善保管名单。' : '按当前身份导出复盘汇总，本次操作会留痕。', e.title).catch(() => false))) return
  busy.value = true
  try {
    const r = await http.get('/api/export', { params: { id: e.id, purpose }, responseType: 'blob' })
    download(r.data, e.title + (roster ? '-现场名单' : '-复盘汇总') + '.xlsx')
  } finally { busy.value = false }
}
async function report(fmt: string) {
  const e = current.value!
  const r = await http.get('/api/v2/events/' + e.id + '/exports/' + fmt, { responseType: 'blob' })
  download(r.data, e.title + '-' + fmt)
}
async function join() {
  const e = current.value!
  if (!e || busy.value || !available(e)) return
  if (!(await ElMessageBox.confirm(e.title + ' · ' + e.place + ' · ' + date(e.starts) + '。提交时有余位则直接报名，满额则加入候补。', '活动报名', { confirmButtonText: '确认提交', cancelButtonText: '返回' }).catch(() => false))) return
  if (current.value?.id !== e.id || !available(current.value) || ticket(current.value) || current.value.revision !== e.revision) {
    ElMessage.warning('场次或报名状态已变化，请重新核对'); return
  }
  busy.value = true
  try {
    const r = await http.post('/api/join', form({ id: e.id }))
    ElMessage.success(r.data.ticketState === 'waiting' ? '已加入候补' : '报名成功')
  } finally { busy.value = false; await s.load(true) }
}
function calendar() {
  if (!current.value) return
  download(buildEventIcsBlob(current.value, location.host), '活动-' + current.value.id + '.ics')
}
</script>

<template>
  <div class="pagetitle">
    <h1>{{ wallet ? (archive ? '测试记录' : '我的票夹') : gate ? '现场核验' : queue ? (s.role === 'club' ? '我的申请' : '待我审批') : '活动中心' }}</h1>
    <el-button v-if="s.role === 'student'" @click="router.push(wallet ? '/events' : '/events?wallet=1')">{{ wallet ? '浏览全部活动' : '我的票夹' }}</el-button>
    <el-button v-if="freshness === '数据同步失败'" @click="refresh">同步失败，点击重试</el-button>
    <div v-if="['club', 'admin'].includes(s.role)" class="actions">
      <el-button @click="router.push(queue ? '/events' : '/events?tasks=1')">{{ queue ? '全部活动' : s.role === 'admin' ? '待我审批' : '我的申请' }}</el-button>
      <ReviewActions v-if="s.role === 'club'" />
    </div>
    <small>{{ filtered.length }} {{ wallet ? '张票' : '个活动' }}</small>
  </div>
  <section class="panel">
    <el-alert v-if="route.query.id && !drawer && !s.busy" type="warning" title="此场次已下线或当前身份不可查看" :closable="false" />
    <template v-if="wallet">
      <nav class="pocket-tabs" aria-label="票夹分类" v-if="!archive">
       <button v-for="[key,label] in pocketTabs" :key="key" :aria-pressed="(alias?.[0]||pocket)===key" @click="selectPocket(key)">{{alias?.[0]===key?alias[1]:label}} <b>{{pocketRows.filter(e=>belongs(e,alias?.[0]===key?pocket:key)).length}}</b></button>
      </nav>
      <div class="ticket-tools">
        <span v-if="alias">仅看{{ alias[1] }} <el-button link @click="selectPocket('all')">清除</el-button></span>
        <span v-else-if="pocket === 'done'">已签到的活动。取消和过期记录见「全部」。</span>
        <span v-else-if="pocket === 'waiting'">含待确认的候补邀请，优先显示。</span>
        <el-button link :aria-expanded="ticketSearch" @click="ticketSearch = !ticketSearch">{{ ticketSearch ? '收起查询' : '查找票据' }}</el-button>
        <el-button link :aria-expanded="calendarOpen" @click="calendarOpen = !calendarOpen; exactDate = ''">{{ calendarOpen ? '收起月历' : '按月查看' }}</el-button>
        <el-button v-if="exactDate" @click="exactDate = ''">清除日期 {{ exactDate }}</el-button>
      </div>
      <div v-if="calendarOpen" class="month">
        <div><button @click="month--">上月</button><b>{{ new Date(monthStart).toISOString().slice(0, 7) }}</b><button @click="month++">下月</button></div>
        <span v-for="d in '一二三四五六日'" :key="d">{{ d }}</span>
        <button v-for="d in days" :key="d.stamp" :disabled="d.outside" :aria-pressed="exactDate === d.stamp" :aria-label="d.stamp + ' ' + d.count + ' 场'" @click="exactDate = exactDate === d.stamp ? '' : d.stamp">
          {{ d.label }}<small v-if="d.count">{{ d.count }}场</small>
        </button>
      </div>
    </template>
    <div v-if="s.role === 'student' && !wallet" class="discovery-bar">
      <el-input v-model="q" clearable :prefix-icon="Search" placeholder="按活动名称搜索" />
      <button class="refine-btn" :aria-expanded="moreFilters" @click="moreFilters = !moreFilters">
        {{ moreFilters ? '收起筛选' : '更多筛选' }}{{ [onlySaved, theme, period, venue, phase, free, sortBy !== 'time'].filter(Boolean).length || '' }}
      </button>
      <el-button v-if="!small" @click="listMode = !listMode">{{ listMode ? '封面视图' : '列表视图' }}</el-button>
    </div>
    <div v-if="!wallet" class="event-links">
      <div class="segmented" aria-label="场次日期">
        <button v-for="d in [0, 1, 2, 7]" :key="d" :aria-pressed="dayFilter === d" @click="dayFilter = d; page = 1">{{ d === 0 ? '全部日期' : d === 1 ? '今天' : d === 2 ? '明天' : '七天内' }}</button>
      </div>
    </div>
    <div v-if="s.role === 'student' && !wallet" v-show="moreFilters" class="event-links">
      <el-button :aria-pressed="onlySaved" :type="onlySaved ? 'primary' : 'default'" @click="onlySaved = !onlySaved; page = 1"><Bookmark :size="16" />只看本机收藏</el-button>
    </div>
    <div v-if="s.role === 'student' && !wallet" v-show="moreFilters" class="refine">
      <select v-model="theme" aria-label="活动类型"><option value="">全部类型</option><option v-for="v in themes.filter((t) => s.catalog.some((e) => themes[topic(e.title)] === t))" :key="v">{{ v }}</option></select>
      <select v-model="period" aria-label="开始时段"><option value="">全部时段</option><option>上午</option><option>下午</option><option>晚上</option></select>
      <select v-model="sortBy" aria-label="排序"><option value="time">开始时间</option><option value="hot">报名人数</option><option value="close">截止时间</option></select>
      <el-checkbox v-model="free">排除行程冲突</el-checkbox>
      <el-button v-if="small" @click="listMode = !listMode">{{ listMode ? '封面视图' : '列表视图' }}</el-button>
    </div>
    <nav v-if="gate" aria-label="核验进度" class="shift-tabs">
      <button v-for="tab in shiftTabs" :key="tab.key" type="button" :aria-pressed="phase === tab.key" @click="phase = tab.key">{{ tab.label }} <b>{{ tab.count }}</b></button>
    </nav>
    <div v-show="s.role !== 'student' || (wallet ? ticketSearch : moreFilters)" class="filters event-filters">
      <el-input v-if="s.role !== 'student' || wallet" v-model="q" clearable :prefix-icon="Search" :placeholder="gate ? '搜索活动、入口或场馆' : '按活动名称搜索'" />
      <el-select v-model="venue" clearable filterable placeholder="全部场馆"><el-option v-for="v in s.venues" :key="v.id" :value="v.name" /></el-select>
      <el-select v-if="!gate && !(queue && s.role === 'admin')" v-model="phase" clearable placeholder="全部状态"><el-option v-for="(v, k) in options" :key="k" :value="k" :label="v" /></el-select>
    </div>
    <div v-if="hasFilters || (wallet && archived.length && (ticketSearch || archive))" class="filter-tools">
      <el-button v-if="hasFilters" link type="primary" @click="clearFilters">清除筛选</el-button>
      <el-button v-if="wallet && archived.length && (ticketSearch || archive)" link @click="toggleArchive">{{ archive ? '返回我的票夹' : '测试记录（' + archived.length + '）' }}</el-button>
    </div>
    <el-skeleton v-if="s.busy" :rows="6" animated />
    <el-empty v-else-if="!filtered.length" :image-size="66" :description="hasFilters ? '没有符合条件的场次' : wallet ? (pocket === 'all' ? '还没有活动票' : '该分类暂无票据') : gate ? '暂无核验任务' : '暂无活动'">
      <el-button v-if="hasFilters" @click="clearFilters">显示全部</el-button>
      <el-button v-if="wallet && !hasFilters && pocket !== 'all'" @click="selectPocket('all')">查看全部票据</el-button>
      <el-button v-else-if="wallet && !hasFilters" @click="router.push('/events')">去活动中心</el-button>
    </el-empty>
    <div v-else-if="small || s.role === 'student'" class="compact-events" :class="{ gallery: s.role === 'student' && !wallet && !listMode, stubs: wallet }">
      <button v-for="e in filtered.slice((page - 1) * 10, page * 10)" :key="e.id" :aria-label="e.title" :aria-describedby="'state-' + e.id" @click="open(e)">
        <template v-if="wallet">
          <span class="pass-top" :class="group(e)"><span><CalendarRange :size="16" /> {{ date(e.starts) }}</span><b :id="'state-' + e.id" class="event-state" :class="tone(e)">{{ state(e).split(' · ')[0] }}</b></span>
          <span class="pass-main"><strong>{{ displayCopy(e.title) }}</strong><small><MapPin :size="15" /> {{ displayCopy(e.place) }}</small></span>
          <span class="pass-tail">
            <span v-if="group(e) === 'offered'">{{ date(ticket(e).expires) }} 前确认</span>
            <span v-else>{{ ticket(e)?.state === 'in' ? '已签到' : terminal(e) ? '历史记录' : group(e) === 'waiting' ? '等待空余席位' : '活动详情' }}</span>
            <b>{{ group(e) === 'offered' ? '处理邀请' : group(e) === 'booked' ? '查看票据' : '查看详情' }} →</b>
          </span>
        </template>
        <template v-else>
          <span class="session-heading"><b>{{ displayCopy(e.title) }}</b><small :id="'state-' + e.id" class="event-state" :class="tone(e)">{{ state(e) }}</small></span>
          <span><template v-if="e.sample_intro">体验活动 · </template>{{ displayCopy(e.place) }}<template v-if="!wallet"> · {{ date(e.starts) }}</template></span>
          <EventCover v-if="!wallet && !gate && !queue && !listMode" :id="e.id" :version="versions[e.id]" wide />
          <span v-if="s.role === 'student' && !wallet && available(e) && !ticket(e) && !full(e)" class="places">余 {{ Math.max(0, e.capacity - Number(e.booked) - Number(e.offered || 0)) }} 席</span>
          <span v-if="gate">累计签到 {{ e.arrived }} 人 · {{ e.entrance }} · 核验 {{ date(e.gate_start!) }} 至 {{ date(e.gate_stop!) }}</span>
          <span v-if="queue && s.reviews[e.id]">{{ s.reviews[e.id] }}</span>
        </template>
      </button>
    </div>
    <el-table v-else :data="filtered.slice((page - 1) * 10, page * 10)" @row-click="open">
      <el-table-column label="活动" min-width="210">
        <template #default="{ row }">
          <div class="event-cell">
            <EventCover v-if="!gate" :id="row.id" :version="versions[row.id]" />
            <el-button link type="primary" @click.stop="open(row)">{{ displayCopy(row.title) }}</el-button>
          </div>
        </template>
      </el-table-column>
      <el-table-column prop="place" label="场馆" min-width="100" />
      <el-table-column label="开始时间" min-width="120"><template #default="{ row }">{{ date(row.starts) }}</template></el-table-column>
      <el-table-column v-if="gate" label="入口与核验时间" min-width="170"><template #default="{ row }">{{ row.entrance }} · {{ date(row.gate_start) }} 至 {{ date(row.gate_stop) }}</template></el-table-column>
      <el-table-column v-if="gate" label="累计签到" width="105"><template #default="{ row }">{{ row.arrived }} 人</template></el-table-column>
      <el-table-column label="状态"><template #default="{ row }"><span class="event-state" :class="tone(row)">{{ state(row) }}</span></template></el-table-column>
      <template #empty><el-empty description="没有符合条件的活动" /></template>
    </el-table>
    <el-pagination v-model:current-page="page" :hide-on-single-page="true" :pager-count="5" :page-size="10" :total="filtered.length" layout="total, prev, pager, next" />
  </section>

  <EventDetailDrawer
    ref="detailDrawer"
    v-model:drawer="drawer"
    :wallet="wallet"
    :gate="gate"
    :role="s.role"
    :user="s.user"
    :venue="venue"
    :now="now"
    :busy="busy"
    :current="current"
    :mine="mine"
    :clashes="clashes"
    :saved="saved"
    :cancel-block="cancelBlock"
    :confirm-block="confirmBlock"
    :can-act="canAct"
    :art-ready="art.ready.value"
    :art-saving="art.saving.value"
    :versions="versions"
    :tickets="s.tickets"
    :tone="tone"
    :state="state"
    :terminal="terminal"
    :available="available"
    :full="full"
    :load-campus="(force) => s.load(force)"
    :on-art-upload="(ev, id) => art.upload(ev, id)"
    :on-art-refresh="() => art.refresh()"
    :on-poster="poster"
    :on-calendar="calendar"
    @close-drawer="closeDrawer"
    @bookmark="bookmark"
    @share-event="shareEvent"
    @export-purpose="byPurpose"
    @export-report="report"
    @manage-wallet="manage"
    @join-event="join"
  />
</template>

<style scoped src="./events.css"></style>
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
@media(max-width:600px){
 .pocket-tabs{display:grid;grid-template-columns:repeat(6,minmax(0,1fr));gap:4px}
 .pocket-tabs button{padding:7px 0;font-size:13px}
 .pocket-tabs b{display:block;margin:2px 0 0;font-size:16px}
}
</style>
