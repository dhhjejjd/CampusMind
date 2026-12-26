<script setup lang="ts">
import { computed, nextTick, onActivated, onDeactivated, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { AudioLines, ChevronDown, Paperclip, Pause, Play, RotateCcw, Square } from 'lucide-vue-next'
import { displayCopy } from './campusProfile'
import { command as appCommand } from './applications'
import { readScenario } from './planCoach'
import AssistantAlerts from './AssistantAlerts.vue'
import ChatMarkdown from './ChatMarkdown.vue'
import ActionCards from './ActionCards.vue'
import { normalizedCards, type ActionCard, type AgentAction } from './actionCards'
import CalendarImport from './CalendarImport.vue'
import { parsePreciseIntent } from './preciseIntent'
import ImageReader from './ImageReader.vue'
import HelpDesk from './HelpDesk.vue'
import { helpHandoff } from './helpHandoff216'
import Dictation from './Dictation.vue'
import { useSpeech } from './speech'
import { useCampus } from './store'
import { download, form, frames, http } from './http'
import ReviewTask from './ReviewTask.vue'
import WorkEvidence from './WorkEvidence.vue'
import WorkQueue from './WorkQueue.vue'
import Graph from './Graph.vue'
import { candidates, initial, wantsPlan } from './agentJourney'
import { shanghai, themes } from './places'
import { decideInference, isOnline, requiresLocalOnly } from './edgeRoute'
import { persist, preferences, syncState } from './preferences'
import ChatItineraryPanel from './ChatItineraryPanel.vue'
import ChatRescuePanel from './ChatRescuePanel.vue'
import { useChatArchive } from './useChatArchive'
import { useChatItinerary } from './useChatItinerary'
import {
  BOOKING_STATES,
  ROLE_GUIDES,
  buildModeChoices,
  buildSingleEventIcsBlob,
  clearSavedActivityFilter,
  computeDefaultRouteOrigin,
  createEventThreadId,
  eventPrefix,
  findJointRowFact,
  formatEventFactAnswer,
  isJointReply,
  matchLocalEventQuestion,
  parseActivitySearch,
  persistActivityFilter,
  readSavedActivityFilter,
  splitJointBlocks,
  type ActivityQuery,
} from './chatHelpers'

const props = defineProps<{ todo?: (text: string) => boolean }>()
const alertsPanel = ref<InstanceType<typeof AssistantAlerts>>()
const helpDesk = ref<InstanceType<typeof HelpDesk>>()
const reviewTask = ref<InstanceType<typeof ReviewTask>>()
const itineraryPanel = ref<InstanceType<typeof ChatItineraryPanel>>()
const rescuePanel = ref<InstanceType<typeof ChatRescuePanel>>()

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

function draftSource() {
  const excerpt = String(sources.value?.text || '').trim().replace(/\s+/g, ' ').slice(0, 154)
  if (!excerpt || !props.todo?.('新建待办' + excerpt)) { ElMessage.info('请先处理正在编辑的待办'); return }
  sources.value = null
}

const voicePanel = ref(false)
const voiceOwner = computed(() => (s.user && s.role ? JSON.stringify([s.user, s.role, sessionStorage.getItem('zx-grant') || '']) : ''))
const voice = useSpeech(voiceOwner)
const {current:reading,speak,stop:stopReading,auto,paused,available,rate}=voice
watch([mode,scope,tid,graph,()=>route.fullPath],()=>{voicePanel.value=false;stopReading()},{flush:'sync'})
function sampleVoice(){
 voice.girl()
 speak('你好，我是小知。今天下午三点，我们在图书馆见。',-2)
}
const showGuide=ref(localStorage.getItem('zx-guide')!=='off')
function toggleGuide() {
  showGuide.value = !showGuide.value
  localStorage.setItem('zx-guide', showGuide.value ? 'on' : 'off')
  document.documentElement.classList.toggle('no-guide', !showGuide.value)
}

const staffMode = computed(() => s.role !== 'student')
const chatApi = computed(() => (staffMode.value ? '/api/agent/chat/stream' : '/student-chat.jsp'))
const roleGuide = computed(() => ROLE_GUIDES[s.role] || ['工作助手', '我可以查询什么？'])
const choices = computed(() => buildModeChoices(s.role))

async function copyReply(text: string) {
  try { await navigator.clipboard.writeText(text); ElMessage.success('已复制回答') }
  catch { ElMessage.warning('请手动选中回答复制') }
}
function inputKey(e: KeyboardEvent) {
  if (e.isComposing || e.key !== 'Enter' || e.shiftKey) return
  e.preventDefault()
  if (!e.repeat) send()
}

let ctrl: AbortController | undefined, sequence = 0, tick = 0
const acting = ref(false), loading = ref(false), focusId = ref(0), at = ref(0), quick = ref(''), separate = ref(false)
const stages = ref<string[]>([]), elapsed = ref(0)
const cloud = ref<{ provider: string; model: string; configured: boolean; lastSuccess: number }>()
const cloudConsent = ref(false), checkingCloud = ref(false), toolsOpen = ref(false), retryText = ref(''), unavailable = ref(false)

function syncClock() { at.value = Math.floor((s.synced + performance.now()) / 1000) }
const target = computed(() => s.catalog.find((e) => e.id === focusId.value && e.phase === 'live' && e.ends > at.value))
const seats = computed(() => (target.value ? Math.max(0, target.value.capacity - Number(target.value.booked) - Number(target.value.offered || 0)) : 0))
const mySeat = computed(() => s.tickets.find((t) => t.event_id === focusId.value))
const overlaps = computed(() => {
  const e = target.value
  if (!e) return []
  return s.events.filter((o) => o.id !== e.id && o.phase === 'live' && o.starts < e.ends && e.starts < o.ends && s.tickets.some((t) => t.event_id === o.id && (['booked', 'in'].includes(t.state) || (t.state === 'offered' && t.expires > at.value))))
})
const threadKey = () => 'zx:event-thread:' + s.user + ':' + focusId.value
const factAnswer = computed(() => formatEventFactAnswer(target.value, quick.value, seats.value, overlaps.value))
const linked = computed(() => threads.value.filter((t) => eventPrefix(focusId.value) && t.id.startsWith(eventPrefix(focusId.value)) && Number(t.revision) > 0))

const prefs = computed(() => preferences(s.user))
const memoryOpen = ref(false)
const memorySync = computed(() => syncState(s.user))
function updatePreference(change: { interest?: string; gap?: number; paused?: boolean; quiet?: boolean }) {
  Object.assign(prefs.value, change); persist(s.user)
}
watch(() => s.user, () => (memoryOpen.value = false))
const memoryHint = ref('')
async function rememberPreference(input: string) {
  const chosen = themes.find((t) => input === '记住我喜欢' + t || input === '我喜欢' + t + '，帮我记住')
  const forget = /^忘掉我(的|之前设置的)(兴趣|兴趣偏好)$/.test(input)
  if (!chosen && !forget) { memoryHint.value = '可说“记住我喜欢摄影”或“忘掉我的兴趣”。一次设置一个主题。'; return }
  const uid = s.user
  if (!(await ElMessageBox.confirm((forget ? '移除兴趣偏好？' : '设置优先兴趣为“' + chosen + '”？会替换之前的兴趣。') + '开启同步时也会更新账号设置。', '小知记忆', { confirmButtonText: '确认修改' }).catch(() => false)) || uid !== s.user) return
  prefs.value.interest = chosen || ''; persist(uid)
  if (q.value === input) q.value = ''
  memoryHint.value = forget ? '已清除本机兴趣。' : '已记住你喜欢' + chosen + '。' + (prefs.value.paused ? '当前已暂停使用偏好。' : '')
}

function unpinContext() {
  quick.value = ''; focusId.value = 0
  if (route.path === '/chat' && route.query.event) router.replace('/chat')
}
function fresh() {
  forgetFilter(); unpinContext(); sequence++; tid.value = crypto.randomUUID()
  revision.value = 0; messages.value = []; status.value = ''; q.value = ''
}

const {
  requestPlan, excluded, locked, busySlots, choice, via, avoidSteps, calendarOpen, rememberSlots, slots, exact,
  calendarOwner, rememberCalendar, setCalendar, clearExact, strategy, blockedRoad, beforeRoad, distance,
  restoreRoad, tryClosure, roads, priorPlan, duties, savedSnapshot, savingPlan, savedPlan, planVisible,
  planReceipt, pausedGoal, solutions, pickedRoute, picks, patchPlan, comparison, priorIssues,
  pinStop, skipStop, planStale, selectionKey, planContext, refreshPlan, personalPlan, exportPlan, arrange,
} = useChatItinerary({
  s, tid, mode, focusId, at, q, busy, loading, acting, status, question, stages,
  chatApi, prefs, cloud, cloudConsent, syncClock,
  beginVoice: () => voice.begin(),
  nextSequence: () => ++sequence,
  getSequence: () => sequence,
  setController: (c) => { ctrl = c },
  getScheduleEl: () => itineraryPanel.value?.scheduleEl,
})

const {
  pins, recentThreads, pinThread, archive, term, searching, searchError, matches, managing, editThread, reopen,
} = useChatArchive({
  user: computed(() => s.user), mode, staffMode, role: computed(() => s.role), chatApi, threads, tid, q,
  busy, loading, acting, fresh, unpinContext, reset, history,
})

function resumeEvent(id: string) {
  if (q.value.trim() || !linked.value.some((t) => t.id === id)) return
  separate.value = false; tid.value = id; messages.value = []; revision.value = 0; quick.value = ''
  try { sessionStorage.removeItem(threadKey()) } catch {}
  history()
}
function newEventChat() {
  separate.value = true; tid.value = createEventThreadId(focusId.value); messages.value = []; revision.value = 0; quick.value = ''; status.value = ''
  try { sessionStorage.setItem(threadKey(), 'new') } catch {}
}
async function answerEvent(kind: string) {
  const announce = voice.begin()
  quick.value = kind
  try { await s.load(true); if (quick.value === kind && factAnswer.value) announce(factAnswer.value) }
  catch { ElMessage.warning('暂时无法核对最新场次信息') }
}
function askQuick(value: string) {
  if (q.value.trim()) return ElMessage.warning('请先发送或清空草稿')
  q.value = value; send()
}
function preview(id: number) {
  if (q.value.trim()) return ElMessage.warning('请先发送或清空草稿')
  q.value = '帮我报名 #' + id; send()
}
function eventCalendar(id: number) {
  const event = s.events.find((row) => row.id === id && row.phase === 'live')
  if (!event) return ElMessage.warning('活动已变化，请重新核对')
  download(buildSingleEventIcsBlob(event, location.host), `活动-${event.id}.ics`)
  ElMessage.success('日历文件已生成，请在系统日历中确认导入')
}
function runActionCard(_card: ActionCard, action: AgentAction) {
  if (action.type === 'openEvent' || action.type === 'reviewSchedule' || action.type === 'openKnowledge') { router.push(action.target); return }
  if (action.type === 'openGraph') { graph.value = true; router.replace({ path: '/chat', query: { graph: '1', event: action.target.split('event=')[1] || '' } }); return }
  if (action.type === 'addToCalendar') { const id = Number(action.target.replace(/^event:/, '')); if (Number.isInteger(id) && id > 0) eventCalendar(id); return }
  if (action.type === 'reviewBooking') { const id = Number(action.target.replace(/^event:/, '')); if (Number.isInteger(id) && id > 0) preview(id) }
}
function openVenueRoute3D(dest: string, explicitFrom?: unknown) {
  if (!dest) return
  const candidate = typeof explicitFrom === 'string' ? explicitFrom.trim() : ''
  const now = at.value || Math.floor((s.synced + performance.now()) / 1000)
  const from = candidate && candidate !== dest ? candidate : computeDefaultRouteOrigin(dest, now, s.tickets, s.events)
  router.push({ path: '/map', query: { view: '3d', venue: dest, from, dest, tour: '1' } })
}
async function decide(turn: any, dismiss: boolean) {
  if (acting.value || busy.value || loading.value || turn.booking.status !== 'pending') return
  acting.value = true
  try {
    const r = await http.post(dismiss ? '/api/chatDismiss' : '/api/chatJoin', form({ thread: tid.value, seq: turn.seq, id: turn.booking.event }))
    turn.booking = r.data
    if (r.data.status === 'booked') { ElMessage.success('正式席位已确认'); await s.load(true) }
    else if (!dismiss) ElMessage.warning(BOOKING_STATES[r.data.status] || '请核对最新报名记录')
  } catch { status.value = '请核对最新报名记录'; await history() }
  finally { acting.value = false }
}

async function refreshCloud() {
  if (checkingCloud.value) return
  checkingCloud.value = true
  try {
    const r = await http.get(chatApi.value + '?cloud=status')
    cloud.value = r.data; if (!r.data.configured) cloudConsent.value = false
    unavailable.value = false; retryText.value = ''; status.value = ''
  } catch { ElMessage.warning('暂时无法检查服务，请稍后再试') }
  finally { checkingCloud.value = false }
}
watch([tid, mode, () => cloud.value?.model, () => cloud.value?.provider], () => (cloudConsent.value = false))
watch(busy, (active, _, cleanup) => {
  elapsed.value = 0; if (!active) return
  const started = performance.now()
  const timer = window.setInterval(() => { elapsed.value = Math.floor((performance.now() - started) / 1000) }, 1000)
  cleanup(() => window.clearInterval(timer))
})

async function history() {
  loading.value = true
  const n = ++sequence
  try {
    const { threads: list, cloud: info } = (await http.get(chatApi.value)).data
    if (n !== sequence) return
    cloud.value = info; threads.value = list
    if (focusId.value && !separate.value && !list.some((t: any) => t.id === tid.value) && linked.value.length) tid.value = linked.value[0].id
    const id = tid.value || list[0]?.id || crypto.randomUUID()
    tid.value = id
    if (focusId.value && !list.some((t: any) => t.id === id)) tid.value = createEventThreadId(focusId.value)
    if (list.some((t: any) => t.id === id)) {
      const r = await http.get(chatApi.value, { params: { thread: id } })
      if (n === sequence) { messages.value = r.data.turns; revision.value = r.data.revision }
    }
  } catch { if (n === sequence) status.value = '暂时无法载入历史对话' }
  finally { if (n === sequence) loading.value = false }
}
function reset() {
  sequence++; loading.value = false; ctrl?.abort(); stages.value = []; busy.value = false; draft.value = ''; status.value = ''
  messages.value = []; hits.value = []; sources.value = null; question.value = ''; workflow.value = false; revision.value = 0
  if (mode.value === 'regular') history()
}
watch([mode, scope], reset)
onActivated(() => {
  syncClock(); clearInterval(tick); tick = window.setInterval(syncClock, 1000)
  if (route.path !== '/chat') { if (mode.value === 'regular') history(); return }
  enterRoute()
})
watch(() => route.fullPath, () => {
  if (route.path === '/chat' && (route.query.event || route.query.venue || route.query.scope || route.query.memory || route.query.graph)) {
    if (busy.value || acting.value) { ElMessage.warning('请等待当前操作完成后再切换场次'); return }
    enterRoute()
  }
})
function enterRoute() {
  focusId.value = 0
  if (s.role === 'student' && route.query.memory === '1') { graph.value = false; mode.value = 'regular'; void nextTick(() => helpDesk.value?.showMemory()); return }
  if (s.role === 'student' && route.query.graph) { graph.value = true; mode.value = 'regular'; return }
  if (s.role === 'student' && route.query.event) {
    if (q.value.trim()) { ElMessage.warning('已保留原草稿，未切换活动'); return }
    graph.value = false; mode.value = 'regular'; quick.value = ''; focusId.value = Number(route.query.event); separate.value = false
    tid.value = createEventThreadId(focusId.value)
    try {
      const old = sessionStorage.getItem(threadKey())
      separate.value = old === 'new'
      if (old && !separate.value && !old.startsWith(eventPrefix(focusId.value))) tid.value = old
    } catch {}
    revision.value = 0; messages.value = []; status.value = ''; history(); void s.load(true)
  } else if (s.role === 'student' && route.query.venue) {
    if (q.value.trim()) { ElMessage.warning('已保留未发送的草稿，清空后可重新从活动进入'); return }
    mode.value = 'regular'; fresh(); q.value = '推荐' + String(route.query.venue).slice(0, 64) + '有余位的活动'; history()
  } else if (route.query.scope) { scope.value = String(route.query.scope); mode.value = 'hybrid' }
  else if (mode.value === 'regular') history()
}
onDeactivated(() => { clearInterval(tick); sequence++; loading.value = false; ctrl?.abort(); stages.value = []; busy.value = false })

watch([mode, tid, focusId], () => { retryText.value = ''; toolsOpen.value = false; unavailable.value = false })
watch(q, (v) => { if (retryText.value && v !== retryText.value) { retryText.value = ''; status.value = '' } })

const rescue = ref<{ question: string; answer: string; links: { id: number; title: string }[] }>()
watch(rescue, (card) => { if (card) requestAnimationFrame(() => rescuePanel.value?.rootEl?.scrollIntoView({ block: 'start' })) })
const recognized = ref('')
const inspected = ref<{ id: number; title: string; place: string; summary: string }>()
watch([mode, tid, focusId], () => { rescue.value = undefined; inspected.value = undefined })

async function identifyListed(text: string) {
  const card = rescue.value, config = cloud.value
  if (!card || !config || !cloudConsent.value || !config.configured) return
  const serial = ++sequence
  busy.value = true; inspected.value = undefined; recognized.value = ''; status.value = '正在匹配列表中的活动'
  ctrl = new AbortController()
  let index = -1
  try {
    const r = await http.post(chatApi.value, form({ action: 'identify', listed: card.links.map((x) => x.id).join(','), q: text, thread: tid.value || crypto.randomUUID(), requestId: crypto.randomUUID(), cloudConsent: config.provider + '/' + config.model }), { signal: ctrl.signal })
    if (serial !== sequence || card !== rescue.value || !cloudConsent.value) return
    const pos = r.data.position
    if (!Number.isInteger(pos) || !card.links[pos - 1]) { status.value = '请点选具体活动的「查余位」，或告诉我第几场。'; return }
    index = pos - 1; if (q.value.trim() === text) q.value = ''
  } catch { if (serial === sequence) status.value = '未能匹配活动。已保留问题，可点「查余位」直接查询。' }
  finally { if (serial === sequence) busy.value = false }
  if (index >= 0) {
    await checkListed(index)
    if (card === rescue.value && inspected.value) recognized.value = config.model + ' 匹配第 ' + (index + 1) + ' 场 · 数据来自校园系统'
  }
}

const tripPlan = ref<{ count: number; notes: Map<number, string> }>(), minutes = ref(10)
watch(() => [s.user, prefs.value.gap, prefs.value.paused, prefs.value.interest], () => { minutes.value = prefs.value.paused ? 10 : prefs.value.gap; tripPlan.value = undefined; requestPlan.value = undefined }, { immediate: true })
watch(rescue, () => (tripPlan.value = undefined), { flush: 'sync' })

async function arrangeList(gap: number) {
  if (busy.value || acting.value || loading.value) return
  const announce = voice.begin(), serial = ++sequence
  busy.value = true; tripPlan.value = undefined; inspected.value = undefined; recognized.value = ''; status.value = '正在核对已确认行程'
  try {
    if (!rescue.value) { if (!(await fallback('未来七天活动', serial))) throw Error() }
    else await s.load(true)
    if (serial !== sequence || !rescue.value || !s.synced) return
    const ids = rescue.value.links.map((x) => x.id), rows = s.catalog.filter((e) => ids.includes(e.id))
    minutes.value = gap
    const now = (s.synced + performance.now()) / 1000
    const all = [...rows, ...s.events.filter((x) => !ids.includes(x.id) && s.tickets.some((t) => t.event_id === x.id))]
    const lookup = await roads()
    if (serial !== sequence || !rescue.value) return
    const routes = candidates(all, s.tickets, now, initial(gap), [], [], [], prefs.value.paused ? '' : prefs.value.interest, lookup, [], duties.value, { slots: slots.value, intent: exact.value })
    const selected = all.filter((x) => routes.routes[0]?.rows.some((e) => !e.fixed && e.id === x.id))
    const notes = new Map<number, string>()
    for (const e of rows) {
      const ticket = s.tickets.find((t) => t.event_id === e.id), free = e.capacity - e.booked - Number(e.offered || 0)
      const clash = all.find((x) => x.id !== e.id && x.phase === 'live' && x.starts < e.ends + gap * 60 && x.ends + gap * 60 > e.starts && (selected.includes(x) || s.tickets.some((t) => t.event_id === x.id && (['booked', 'in'].includes(t.state) || (t.state === 'offered' && Number(t.expires) > now)))))
      notes.set(e.id, selected.includes(e) ? '建议参加 · 余 ' + free + ' 席' : ticket ? (['booked', 'in'].includes(ticket.state) ? '已在行程中' : '已有记录，请查看票夹') : e.phase !== 'live' || e.ends <= now ? '已结束或不可用' : e.starts <= now ? '已开始' : now >= e.deadline ? '报名已截止' : Number(e.register_at) > now ? '报名尚未开放' : free <= 0 ? '暂无余位' : clash ? (clash.starts < e.ends && clash.ends > e.starts ? '时间冲突 · ' : '转场时间不足 · ') + clash.title : routes.reasons.get(e.id) || '本次未优先推荐')
    }
    tripPlan.value = { count: selected.length, notes }
    announce(selected.length ? '建议参加' + selected.map((x) => x.title).join('、') + '，尚未报名。' : '暂时没有合适的组合。')
    q.value = ''; status.value = ''
    requestAnimationFrame(() => rescuePanel.value?.rootEl?.querySelector('.trip')?.scrollIntoView({ block: 'nearest' }))
  } catch { if (serial === sequence) status.value = '行程同步失败，请稍后重试。' }
  finally { if (serial === sequence) busy.value = false }
}

async function checkListed(index: number) {
  recognized.value = ''
  const card = rescue.value, link = card?.links[index]
  if (!link) { ElMessage.info('请先指定当前列表里的一场活动'); return }
  if (busy.value || loading.value || acting.value) return
  const serial = ++sequence
  busy.value = true; inspected.value = undefined
  const announce = voice.begin()
  status.value = '正在核对场次'
  try {
    await s.load(true)
    if (sequence !== serial || rescue.value !== card) return
    const e = s.catalog.find((x) => x.id === link.id) || s.events.find((x) => x.id === link.id)
    const now = (s.synced + performance.now()) / 1000
    if (!e || e.phase !== 'live' || e.ends <= now) { status.value = '该活动已结束或不可见，请重新查询。'; return }
    const free = Math.max(0, Number(e.capacity) - Number(e.booked) - Number(e.offered || 0))
    const ticket = s.tickets.find((t) => t.event_id === e.id)
    const overlap = s.events.some((x) => x.id !== e.id && x.phase === 'live' && x.starts < e.ends && x.ends > e.starts && s.tickets.some((t) => t.event_id === x.id && ['booked', 'in'].includes(t.state)))
    const windowState = now >= e.deadline ? '报名已截止' : Number(e.register_at) > now ? '报名尚未开放' : '资格以报名预览为准'
    const summary = [new Date(e.starts * 1000).toLocaleString('zh-CN', { timeZone: 'Asia/Shanghai', month: 'numeric', day: 'numeric', hour: '2-digit', minute: '2-digit' }) + ' 开始', free + ' 个余位', ticket ? '已有报名记录' : windowState, overlap ? '与已确认行程冲突' : '未发现已确认行程冲突'].join(' · ')
    inspected.value = { id: e.id, title: e.title, place: e.place, summary }
    announce(e.title + '，' + e.place + '。' + summary); status.value = ''
    requestAnimationFrame(() => rescuePanel.value?.rootEl?.querySelector('.selected-session')?.scrollIntoView({ block: 'nearest' }))
  } catch { if (sequence === serial) status.value = '暂时无法核对，请稍后再试。' }
  finally { if (sequence === serial) busy.value = false }
}

const filter = ref<ActivityQuery>(), previous = ref(readSavedActivityFilter(s.user, s.role))
function forgetFilter() { filter.value = undefined; previous.value = undefined; clearSavedActivityFilter() }
function resumeSearch() {
  if (q.value.trim() || busy.value || loading.value || acting.value) return
  const v = readSavedActivityFilter(s.user, s.role)
  if (!v) { forgetFilter(); return }
  filter.value = v; askQuick(v.day === '行程' ? '已确认行程' : v.space ? '只看有余位' : v.day + '活动')
}
async function fallback(input: string, id: number, announce?: (text: string) => void) {
  const text = input.replace(/[？?！!。\s]/g, ''), links: { id: number; title: string }[] = []
  let answer = ''
  if (/^(你是谁|你叫什么|你能帮我做什么|你能做什么)$/.test(text)) {
    answer = '我是小知，校园日常助手。现在可以查今天的活动、查看已确认行程，或帮你排行程。自由问答暂不可用。'
  } else {
    const query = parseActivitySearch(input, filter.value)
    if (!query) return false
    const mine = query.day === '行程'
    try { await s.load(true) } catch { return false }
    if (id !== sequence || !s.synced) return false
    const now = (s.synced + performance.now()) / 1000, midnight = Math.floor((now + 28800) / 86400) * 86400 - 28800
    const start = query.day === '明天' ? midnight + 86400 : now
    const end = query.day === '未来七天' ? midnight + 7 * 86400 : query.day === '明天' ? midnight + 172800 : midnight + 86400
    const rows = (mine ? s.events : s.catalog).filter((e) => e.phase === 'live' && e.ends > start && (mine ? s.tickets.some((t) => t.event_id === e.id && ['booked', 'in'].includes(t.state)) : e.starts < end) && (!query.space || Number(e.capacity) > Number(e.booked) + Number(e.offered || 0))).sort((a, b) => a.starts - b.starts || a.id - b.id)
    filter.value = query; previous.value = undefined; persistActivityFilter(query, s.user, s.role)
    answer = (mine ? '已确认且未结束的行程' : query.day + (query.space ? '有余位的活动' : '的活动')) + '共 ' + rows.length + ' 场。' + (rows.length > 5 ? '先列出最近五场。' : '') + (query.space ? '余位不代表已获报名资格。' : '')
    for (const e of rows.slice(0, 5)) links.push({ id: e.id, title: new Date(e.starts * 1000).toLocaleString('zh-CN', { timeZone: 'Asia/Shanghai', month: 'numeric', day: 'numeric', hour: '2-digit', minute: '2-digit' }) + ' · ' + e.title + ' · ' + e.place })
  }
  if (id !== sequence) return false
  rescue.value = { question: input, answer, links }
  announce?.(answer + links.slice(0, 3).map((x) => x.title).join('。'))
  status.value = ''; return true
}

const localHelp = computed(() => (calendarOwner.value && mode.value === 'regular' && !graph.value ? helpHandoff(q.value) : null))
function transferHelp() {
  if (busy.value || loading.value || acting.value || !localHelp.value) return
  const draftText = localHelp.value.text
  if (draftText.length > 500) return ElMessage.info('学习求助最多 500 字，请先精简问题。')
  if (helpDesk.value?.receiveDraft(calendarOwner.value, draftText)) { q.value = ''; retryText.value = ''; toolsOpen.value = false; status.value = '' }
}

async function send() {
  if (localHelp.value?.explicit) { transferHelp(); return }
  if (busy.value || acting.value || loading.value) return
  if (rescue.value && mode.value === 'regular' && !focusId.value && /^(?:请)?(?:帮我|给我)?(?:排个行程|安排一下行程|安排活动|规划行程|哪些能参加|哪几场能参加|怎么排|时间怎么排)[？?。！!]*$/.test(q.value.trim())) { await arrangeList(minutes.value); return }
  const combined = mode.value === 'regular' && !focusId.value && /候补|行程|日程|余位|余票|冲突/.test(q.value) && /再查|再看|然后|顺便|同时|另外|以及|并查|还有哪些|分别|最后/.test(q.value)
  if (!combined && rescue.value && mode.value === 'regular' && !focusId.value) {
    const text = q.value.trim().replace(/[？?。！!]/g, ''), newRecommendation = /^(?:请)?(?:帮我|给我|为我)?推荐/.test(text)
    const refMatch = text.match(/^(?:第([一二三四五1-5])(?:个|场|项)?|它|这场|这个)?(?:还有余票吗|还有名额吗|有空位吗|有余位吗|什么时候开始|在哪里|在哪|和我的日程冲突吗|怎么样|呢)?$/)
    const join = text.match(/^(?:请)?(?:帮我|我要|给我)?报名(?:第([一二三四五1-5])(?:个|场|项)?|这场|这个|它)?$/)
    if (join || (refMatch && text)) {
      const pos = (join || refMatch)?.[1], links = rescue.value.links
      const index = pos ? '一二三四五12345'.indexOf(pos) % 5 : links.length === 1 ? 0 : links.findIndex((x) => x.id === inspected.value?.id)
      if (!links[index]) return ElMessage.info('请指定当前列表中的场次，例如“第二个”。')
      if (!join) { q.value = ''; await checkListed(index); return }
      q.value = '帮我报名 #' + links[index].id
    } else if (rescue.value.links.length && !newRecommendation && !parseActivitySearch(text, filter.value) && /名额|还有位|余位|余票|空位|几点|哪个馆|在哪|地点|冲突|能参加|能赶上|什么时候开始/.test(text) && !/签到|取消|退票|帮我报名/.test(text)) {
      if (!cloudConsent.value || !cloud.value?.configured) { status.value = '请点选「查余位」，或在授权云端问答后描述场次。'; return }
      await identifyListed(q.value.trim()); return
    }
  }
  const nth = q.value.trim().match(/^(?:打开|查看)第([一二三四五1-5])(?:场|个)[？?。]?$/)
  if (nth && rescue.value?.links.length) {
    const row = rescue.value.links['一二三四五12345'.indexOf(nth[1]) % 5]
    if (!row) return ElMessage.info('请从当前列出的场次中选择')
    q.value = ''; await router.push('/events?id=' + row.id); return
  }
  inspected.value = undefined; rescue.value = undefined; retryText.value = ''; toolsOpen.value = false
  window.dispatchEvent(new Event('zx-stop-mic'))
  const announce = voice.begin(), input = q.value.trim(), routeDecision = decideInference(input, isOnline())
  window.dispatchEvent(new CustomEvent('zx-inference-source', { detail: { text: input } }))
  if (requiresLocalOnly(input) && mode.value !== 'local' && !parseActivitySearch(input, filter.value)) { q.value = input; status.value = '这类内容仅在本机核对，未上传原文。请使用“本机核对”或打开已同步资料。'; ElMessage.info(status.value); return }
  if (!routeDecision.online && mode.value !== 'regular') { q.value = input; status.value = '当前离线，仅支持已同步内容；联网后再进行复杂检索。'; ElMessage.info(status.value); return }
  if (mode.value === 'regular' && reviewTask.value?.accept(input)) { q.value = ''; return }
  if (s.role === 'student' && mode.value === 'regular' && !focusId.value && !combined && !/记住|^忘掉|待办|订阅/.test(input)) {
    if (/^(?:请|帮我|请帮我)?(?:重新安排|重排|检查并重排|重新规划)(?:已保存的|之前的|我的|原来的)?(?:行程|计划)[。！]?$/.test(input)) { await arrange(input, false, true); return }
    if (requestPlan.value && /^(暂停安排|暂停行程规划|继续安排|继续行程规划)[。！]?$/.test(input)) {
      if (savingPlan.value) return
      q.value = ''; if (input.startsWith('继续')) await refreshPlan(); else pausedGoal.value = true; return
    }
    const scenario = readScenario(input)
    if (scenario) {
      if (!requestPlan.value) return ElMessage.info('请先规划行程，例如“未来七天帮我排行程”')
      if (pausedGoal.value || planStale.value) return ElMessage.info('请先重新核对行程，再查看时间变化')
      if (!itineraryPanel.value?.showScenario(scenario)) return ElMessage.info('请指定建议中的场次，例如“如果第一场延长半小时呢”')
      q.value = ''; return
    }
    const parsed = parsePreciseIntent(input, at.value, exact.value ? { ...exact.value, avoidSteps: avoidSteps.value } : undefined)
    if (parsed.kind === 'clarify') { status.value = parsed.question; announce(parsed.question); ElMessage.info(parsed.question); return }
    if (parsed.kind === 'plan') {
      if (!/台阶|楼梯/.test(input)) parsed.intent.avoidSteps = avoidSteps.value
      await arrange(input, true, false, parsed.intent)
      if (exact.value === parsed.intent || (exact.value && via.value === '本机核对精确时段')) q.value = ''
      return
    }
    const switchTo = input.match(/^(?:换成|换到|选择|看看|选)?第([一二三123])个?方案[。！]?$/)
    if (requestPlan.value && switchTo) {
      const n = '一二三123'.indexOf(switchTo[1]) % 3
      if (!solutions.value?.routes[n]) return ElMessage.info('当前没有这个方案')
      choice.value = n; q.value = ''; return
    }
    if (!/^(换掉|去掉|只保留|锁定|解锁)第/.test(input) && wantsPlan(input, !!requestPlan.value)) { await arrange(input); return }
  }
  if (!staffMode.value && mode.value === 'regular' && !focusId.value && !loading.value && !acting.value && parseActivitySearch(input, filter.value)) {
    const serial = ++sequence
    busy.value = true; status.value = '正在核对校园数据'
    try {
      if (await fallback(input, serial, announce)) { if (q.value.trim() === input) q.value = ''; requestPlan.value = undefined }
      else if (sequence === serial) status.value = '校园数据暂时无法同步，输入已保留。'
    } finally { if (sequence === serial) busy.value = false }
    return
  }
  if (!staffMode.value && mode.value === 'regular' && !busy.value && !acting.value && !loading.value && /^(我的计划|查看个人计划|保存计划|保存行程)$/.test(input)) {
    const write = input.startsWith('保存')
    if (write && !picks.value.length) return ElMessage.info('请先告诉我怎样安排行程')
    q.value = ''; await personalPlan(write); return
  }
  const destination = mode.value === 'regular' && appCommand(s.role, input)
  if (destination && !busy.value) { q.value = ''; router.push(destination); return }
  memoryHint.value = ''
  if (!staffMode.value && mode.value === 'regular' && /记住|^忘掉/.test(input)) { await rememberPreference(input); return }
  if (mode.value === 'regular' && alertsPanel.value && /^(自动提醒|提醒设置|我的订阅)$|每周.*推荐|有.*活动.*提醒我|活动开始前.*提醒|提前.*提醒我.*(出发|参加)/.test(input)) { void alertsPanel.value.open(input); return }
  if (mode.value === 'regular' && !busy.value && !loading.value && !acting.value && props.todo?.(input)) { q.value = ''; return }
  if (requestPlan.value && mode.value === 'regular' && !busy.value && !acting.value && !loading.value) {
    if (/^(都|全部)?(加入日历|导出日历)$/.test(input) && picks.value.length) { exportPlan(); q.value = ''; return }
    const command = input.match(/^(换掉|去掉|只报名|报名|只保留|锁定|解锁|查看)第([一二三123])[场个]$/)
    if (command) {
      const chosen = picks.value['一二三123'.indexOf(command[2]) % 3]
      if (!chosen) { ElMessage.warning('当前建议没有这个序号，请核对列表'); return }
      q.value = ''
      if (command[1].includes('报名')) preview(chosen.id)
      else if (command[1] === '查看') router.push('/events?id=' + chosen.id)
      else if (command[1] === '只保留') { locked.value = [chosen.id]; excluded.value = s.catalog.filter((x) => x.id !== chosen.id).map((x) => x.id) }
      else if (['锁定', '解锁'].includes(command[1])) { if (locked.value.includes(chosen.id) !== (command[1] === '锁定')) pinStop(chosen.id) }
      else skipStop(chosen.id)
      return
    }
  }
  if (input && !busy.value && !acting.value && !loading.value) requestPlan.value = undefined
  if (mode.value === 'regular' && target.value && !busy.value && !loading.value && !acting.value) {
    const kind = matchLocalEventQuestion(input)
    if (kind) { q.value = ''; void answerEvent(kind); return }
  }
  quick.value = ''
  const attach = mode.value === 'regular' && target.value && !messages.value.length && !input.includes('#') && !/^(推荐|帮我|替我|我要|给我)/.test(input)
  const ask = attach && input ? '关于《' + target.value!.title + '》的活动，' + input : input
  if (ask.length > 600 && mode.value === 'regular') return ElMessage.warning('加上活动名称后超过 600 字，请缩短问题')
  if (!ask || busy.value || acting.value || loading.value) return
  if (staffMode.value && mode.value === 'regular' && !cloudConsent.value) return ElMessage.warning(cloud.value?.configured ? '请先勾选本次对话的云端授权' : '云端问答暂不可用')
  if (!/^[\w-]{1,48}$/.test(scope.value)) return ElMessage.warning('请先填写资料范围')
  const id = ++sequence
  ctrl = new AbortController()
  busy.value = true; draft.value = ''; stages.value = []; status.value = '正在检索'; question.value = ask; q.value = ''
  const regular = mode.value === 'regular'
  let ok = false
  try {
    await frames(
      regular ? chatApi.value : '/api/ai/chat/stream',
      regular
        ? form({
            cloudConsent: cloudConsent.value && cloud.value?.configured ? cloud.value.provider + '/' + cloud.value.model : '',
            ...(staffMode.value ? {} : { interest: prefs.value.paused ? '' : prefs.value.interest, paused: prefs.value.paused ? '1' : '0', gap: prefs.value.paused ? '0' : String(prefs.value.gap) }),
            q: ask, thread: (tid.value ||= crypto.randomUUID()), requestId: crypto.randomUUID(), revision: revision.value,
          })
        : JSON.stringify({ question: ask, mode: mode.value, workflow: workflow.value, scope: scope.value }),
      ctrl.signal,
      (f) => {
        if (id !== sequence || ok || ctrl?.signal.aborted) return
        if (f.type === 'delta') draft.value += f.data
        if (f.type === 'status') { status.value = f.data; if (/^正在核对 [1-4] · /.test(f.data)) stages.value.push(f.data.slice(5)) }
        if (f.type === 'done') {
          unavailable.value = false; ok = true
          messages.value.push({ ...(regular ? f.data : {}), question: ask, reply: f.data.reply ?? f.data.answer, sources: f.data.sources || [] })
          if(regular&&typeof (f.data.reply??f.data.answer)==='string')announce(f.data.reply??f.data.answer,messages.value.length-1)
          hits.value = (f.data.sources || []).map((x: any) => x.chunk)
          if (regular) { revision.value++; if (focusId.value) { separate.value = false; try { sessionStorage.setItem(threadKey(), tid.value) } catch {} } }
          draft.value = ''; status.value = ''
        }
      },
      !regular,
    )
    if (!ok && id === sequence) throw new TypeError('incomplete stream')
  } catch (e) {
    if (id === sequence && !ok) {
      if (ctrl.signal.aborted) { draft.value = ''; if (!q.value) q.value = input; status.value = '已停止。' + (q.value === input ? ' 输入已保留。' : ''); return }
      if (regular && (e as any)?.status === 503) unavailable.value = true
      if (regular && !staffMode.value && [502, 503, 504].includes((e as any)?.status) && (await fallback(input, id, announce))) { draft.value = ''; return }
      if (id !== sequence) return
      status.value = (regular && !cloud.value?.configured ? '云端问答暂不可用。' : regular && !cloudConsent.value ? '请先同意本次对话使用云端问答。' : ctrl.signal.aborted ? '已停止。' : e instanceof TypeError ? '连接中断，请检查网络。' : e instanceof Error ? e.message : '请求失败。') + (!q.value ? ' 输入已保留。' : '')
      draft.value = ''; if (!q.value) { q.value = input; if ((e as any)?.status === 503) retryText.value = input }
    }
  } finally {
    if (id === sequence) { stages.value = []; busy.value = false; if (ok && regular) history() }
  }
}

watch([mode, tid], () => { planVisible.value = false; memoryHint.value = '' })
watch(() => messages.value.length, () => requestAnimationFrame(() => { const area = document.querySelector('.conversation'); if (area && area.clientHeight) area.scrollTop = area.scrollHeight }))
function fromHome(text: string) {
  if (!text || q.value.trim() || busy.value || acting.value || loading.value || focusId.value || mode.value !== 'regular') return false
  q.value = text; void send(); return true
}
defineExpose({ fromHome, ready: computed(() => !loading.value) })
</script>

<template>
  <div class="pagetitle assistant-heading">
    <h1>活动助手</h1>
    <ReviewTask v-if="!graph && mode === 'regular' && ['club', 'admin'].includes(s.role)" :key="s.role + s.user + tid" ref="reviewTask" />
    <AssistantAlerts v-if="!staffMode && mode === 'regular' && !graph" ref="alertsPanel" @saved="(text) => { if (text === q.trim()) q = '' }" />
    <el-button v-if="!staffMode && mode === 'regular' && !graph" @click="memoryOpen = true">推荐偏好</el-button>
    <el-drawer v-model="memoryOpen" title="小知的推荐偏好" size="min(430px,96vw)">
      <section class="memory-panel">
        <strong>{{ prefs.paused ? '个性化已暂停' : memorySync.enabled ? '账号同步已开启' : '偏好仅保存在此浏览器' }}</strong>
        <p>查询推荐时，校园服务会按当前设置排序。普通对话仍可使用本轮指定的筛选条件。</p>
        <button class="memory-toggle" :disabled="busy || memorySync.busy" @click="updatePreference({ paused: !prefs.paused })">{{ prefs.paused ? '恢复个性化' : '暂停个性化' }}</button>
        <button class="memory-toggle" :disabled="busy || memorySync.busy" @click="updatePreference({ quiet: !prefs.quiet })">{{ prefs.quiet ? '关闭夜间免打扰' : '开启夜间免打扰' }}</button>
        <p>夜间免打扰与个人中心共用。北京时间 22:00–08:00 隐藏余位和截止提示，仍会显示冲突。站内消息请在「自动提醒」中管理。</p>
        <h3>优先兴趣</h3>
        <p>先看有余位的活动，再优先展示你喜欢的主题。选择新主题会替换旧设置。</p>
        <div class="memory-choices"><button v-for="v in themes" :key="v" :disabled="busy || memorySync.busy" :aria-pressed="v === prefs.interest" @click="updatePreference({ interest: v })">{{ v }}</button></div>
        <el-button link :disabled="!prefs.interest || busy || memorySync.busy" @click="rememberPreference('忘掉我的兴趣')">清除兴趣</el-button>
        <h3>活动间隔</h3>
        <div class="memory-choices"><button v-for="v in [0, 15, 30, 60]" :key="v" :disabled="busy || memorySync.busy" :aria-pressed="v === prefs.gap" @click="updatePreference({ gap: v })">{{ v }} 分钟</button></div>
        <p>暂停后，新推荐不使用兴趣、历史报名偏好和转场设置。仍会排除与已确认或有效预留席位重叠的场次。历史回答保留原内容。</p>
        <small role="status">{{ memorySync.busy ? '正在同步…' : memorySync.message }}</small>
        <el-button type="primary" :disabled="!!q.trim() || busy || acting || loading || !!focusId" @click="memoryOpen = false; askQuick('推荐适合我的活动')">按当前设置推荐</el-button>
      </section>
    </el-drawer>
    <el-button text @click="toggleGuide">{{ showGuide ? '隐藏形象' : '显示小知' }}</el-button>
    <el-button @click="graph = !graph">{{ graph ? '返回问答' : '知识图谱' }}</el-button>
  </div>
  <section class="panel assistant-shell">
    <div class="filters">
      <div class="segmented" aria-label="问答模式">
        <button v-for="o in choices" :key="o.v" :disabled="busy" :aria-pressed="mode === o.v" @click="mode = o.v">{{ o.n }}</button>
      </div>
      <el-checkbox v-if="mode !== 'regular' && mode !== 'work' && !graph" v-model="workflow" :disabled="busy">允许将问题与引用发送至 Dify</el-checkbox>
      <el-input v-if="(mode !== 'regular' && mode !== 'work') || graph" v-model.lazy="scope" placeholder="资料范围" />
      <el-button v-else-if="mode === 'regular'" :disabled="busy || loading || acting" @click="archive = true">历史对话</el-button>
      <HelpDesk v-if="calendarOwner && mode === 'regular' && !graph" :key="calendarOwner" ref="helpDesk" />
      <el-drawer v-model="archive" title="历史对话" direction="ltr" size="min(420px,94vw)">
        <el-input v-model="term" clearable maxlength="80" placeholder="搜索标题、问题或回答" />
        <p role="status">{{ searching ? '正在搜索…' : searchError || (term.trim() ? '最近匹配 · 最多 50 条' : '全部对话 · 置顶优先') }}</p>
        <div v-if="!searching && !searchError" class="archive-list">
          <p v-if="!(term.trim() ? matches : recentThreads).length">{{ term.trim() ? '没有匹配的对话，换个关键词试试。' : '暂时没有保存的对话。' }}</p>
          <div v-for="t in term.trim() ? matches : recentThreads" :key="t.id" class="thread-line">
            <button :disabled="managing" :aria-current="tid === t.id" @click="reopen(t.id)">
              <b>{{ t.title || '未命名对话' }}</b>
              <small>{{ pins.includes(t.id) ? '置顶 · ' : '' }}{{ new Date(Number(t.updated_at)).toLocaleDateString('zh-CN') }} · {{ t.revision }} 轮</small>
            </button>
            <div class="thread-actions">
              <button :disabled="managing || loading" @click="editThread(t, false)">重命名</button>
              <button :disabled="managing || loading" @click="editThread(t, true)">删除</button>
            </div>
          </div>
        </div>
      </el-drawer>
      <el-button v-if="mode === 'regular' && !graph" :disabled="busy || acting || loading" @click="fresh">新对话</el-button>
      <el-button v-if="mode === 'regular' && threads.some((x) => x.id === tid)" :disabled="loading || busy" @click="pinThread">{{ pins.includes(tid) ? '取消置顶' : '本机置顶' }}</el-button>
    </div>
    <Graph v-if="graph" :scope="scope" :hits="hits" :question="s.catalog.find((e) => e.id === Number(route.query.event))?.title || question" />
    <WorkQueue v-else-if="mode === 'work'" :key="s.user + s.role" />
    <template v-else>
      <div class="conversation">
        <section v-if="focusId && mode === 'regular'" class="consult">
          <header><strong>当前场次</strong><el-button link @click="unpinContext">移除场次</el-button></header>
          <template v-if="target">
            <h3>{{ displayCopy(target.title) }}</h3>
            <div v-if="linked.length" class="event-trail">
              <label>本场记录
                <select aria-label="本场记录" :value="tid" :disabled="busy || loading || acting || !!q" @change="resumeEvent(($event.target as HTMLSelectElement).value)">
                  <option v-if="!linked.some((t) => t.id === tid)" :value="tid" disabled>新对话</option>
                  <option v-for="(t, i) in linked" :key="t.id" :value="t.id">{{ i === 0 ? '最近 · ' : '' }}{{ shanghai(Number(t.updated_at) / 1000) }} · {{ t.revision }} 轮 · {{ t.title }}</option>
                </select>
              </label>
            </div>
            <p>{{ shanghai(target.starts) }} · {{ displayCopy(target.place) }}</p>
            <p>{{ mySeat ? '已有参与记录' : at < Number(target.register_at || 0) ? '报名尚未开放' : at >= target.deadline ? '报名已截止' : seats ? '剩余 ' + seats + ' 席' : '名额已满' }} · 报名截止 {{ shanghai(target.deadline) }}</p>
            <div class="fact-picker" aria-label="查本场活动">
              <button v-for="key in ['时间', '地点', '截止', '余位', '冲突']" :key="key" :aria-pressed="quick === key" @click="answerEvent(key)">{{ key }}</button>
            </div>
            <p v-if="factAnswer" class="fact-answer" aria-live="polite">场次 #{{ target.id }} · {{ factAnswer }}</p>
            <p v-else-if="overlaps.length" class="conflict-note">行程重叠 · {{ overlaps.map((o) => o.title).join('、') }}</p>
            <p v-else>与已报名和有效预留的活动时间无冲突。</p>
            <div class="consult-actions">
              <el-button v-if="messages.length" :disabled="busy || acting || loading || !!q" @click="newEventChat()">本场新对话</el-button>
              <el-button v-if="!mySeat && seats && at >= Number(target.register_at || 0) && at < target.deadline && !overlaps.length" type="primary" :disabled="busy || acting || loading || s.busy" @click="preview(target.id)">预览报名</el-button>
              <el-button @click="router.push('/events?id=' + target.id)">查看活动详情</el-button>
              <el-button @click="router.push({ path: '/map', query: { venue: target.place } })">查看路线</el-button>
              <el-button :disabled="busy || acting || loading" @click="askQuick('推荐' + target.place + '有余位的活动')">同场馆推荐</el-button>
            </div>
          </template>
          <p v-else>{{ s.busy ? '正在同步活动…' : '当前活动已结束或暂不可用' }}</p>
        </section>
        <div v-if="!requestPlan && !messages.length && !busy && !(focusId && mode === 'regular')" class="greeting">
          <span v-if="showGuide" class="campus-guide" aria-hidden="true"></span>
          <h2>{{ mode === 'regular' ? (staffMode ? roleGuide[0] + ' · 需要什么帮助？' : '今天想参加什么活动？') : '想从资料里了解什么？' }}</h2>
          <p v-if="mode !== 'regular'">范围 · {{ scope === 'personal' ? '个人资料' : scope }}</p>
        </div>
        <div v-if="busy && !draft" class="asking" role="status"><span v-if="showGuide" class="campus-guide thinking"></span>正在处理你的问题…</div>
        <div v-if="mode === 'regular' && !busy && !messages.length && !q && !focusId && !requestPlan" class="suggestions">
          <el-button v-for="prompt in staffMode ? roleGuide.slice(1) : ['未来七天帮我排行程', '推荐有余位的活动', '推荐周末的运动活动', '推荐阅读活动']" :key="prompt" :disabled="loading" @click="staffMode ? (q = prompt) : askQuick(prompt)">{{ prompt }}</el-button>
        </div>
        <el-button v-if="mode === 'regular' && s.role === 'student' && !focusId && !requestPlan && !planVisible" :loading="savingPlan" :disabled="busy || loading || acting" @click="personalPlan(false)">查看并继续上次行程</el-button>
        <article v-for="(m, i) in messages" :key="i">
          <p class="bubble">{{ m.question }}</p>
          <small v-if="staffMode && mode === 'regular'">{{ roleGuide[0] }} · {{ m.facts?.[0]?.reviewPlan ? '办理指引' : '只读建议' }}</small>
          <span v-if="showGuide && m.booking" class="campus-guide miniature" :class="m.booking.status === 'booked' ? 'celebrate' : 'notice'"></span>
          <div v-if="isJointReply(m)" class="reply joint">
            <section v-for="part in splitJointBlocks(m.reply)" :key="part.title">
              <strong>{{ part.title }}</strong>
              <div v-for="(line, k) in part.lines" :key="k" class="joint-row">
                <span>{{ line.replace(/^• /, '') }}</span>
                <template v-if="findJointRowFact(m, line)">
                  <button @click="router.push('/events?id=' + findJointRowFact(m, line).id)">详情</button>
                  <button v-if="part.title.includes('可选活动')" :disabled="busy || acting || loading" @click="preview(findJointRowFact(m, line).id)">核对报名</button>
                </template>
              </div>
            </section>
          </div>
          <ChatMarkdown v-else :text="m.reply" />
          <div v-if="staffMode && mode === 'regular' && m.facts?.[0]?.reviewPlan && ['club', 'admin'].includes(s.role)" class="review-link">
            <strong>{{ s.role === 'club' ? '社团送审' : '校方审批' }} · {{ m.facts[0].reviewPlan.target || '选择申请' }}</strong>
            <el-button type="primary" :disabled="busy || loading" @click="reviewTask?.follow(m.facts[0].reviewPlan)">查看匹配申请</el-button>
          </div>
          <WorkEvidence v-if="staffMode && mode === 'regular' && m.reply" :role="s.role" :snapshot="m.facts?.[0]?.workSnapshot" />
          <div v-if="!staffMode && m.nextAction && m.nextAction.type !== 'none'" class="agent-next-action" aria-live="polite">
            <span>{{ m.nextAction.requiresConfirmation ? '请核对后再继续' : '下一步' }}</span>
            <el-button v-if="m.nextAction.type === 'openRecommendations'" type="primary" link :disabled="busy || loading" @click="askQuick('请解释刚才推荐的活动依据')">{{ m.nextAction.label }}</el-button>
            <el-button v-else-if="m.nextAction.type === 'openSchedule'" type="primary" link @click="router.push('/events?wallet=1&calendar=1')">{{ m.nextAction.label }}</el-button>
          </div>
          <ActionCards v-if="!staffMode && mode === 'regular'" :cards="normalizedCards(m)" @action="runActionCard" />
          <el-button v-if="m.reply" link @click="speak(m.reply, i)">{{ reading === i ? '停止朗读' : '朗读回答' }}</el-button>
          <el-button v-if="m.reply" link @click="copyReply(m.reply)">复制回答</el-button>
          <el-button v-if="m.question" link :disabled="busy || !!q" @click="q = m.question">重新编辑</el-button>
          <template v-if="!staffMode && mode === 'regular'">
            <div v-for="fact in isJointReply(m) ? [] : m.facts?.filter((f: any) => f.id && f.title)" :key="fact.id" class="assistant-event">
              <div>
                <strong>{{ displayCopy(fact.title) }}</strong>
                <el-button v-if="fact.place" type="primary" link @click.stop="router.push({ path: '/map', query: { venue: fact.place } })">查看位置</el-button>
                <el-button v-if="fact.place" type="primary" link @click.stop="openVenueRoute3D(fact.place, fact.from)">3D 路线</el-button>
                <template v-if="fact.reason">
                  <p>{{ fact.reason }} · {{ fact.schedule }}</p>
                  <p>{{ fact.registered ? '已有报名记录' : !fact.open ? '不在报名时间内' : fact.free ? '余位 ' + fact.free + ' 个' : '正式席位已满' }} · {{ fact.checked }} 核对</p>
                </template>
                <p>{{ displayCopy(fact.place) }} · {{ fact.starts }} <span v-if="fact.ends">至 {{ fact.ends }}</span></p>
              </div>
              <el-button @click="router.push('/events?id=' + fact.id)">活动详情</el-button>
              <el-button v-if="(!m.booking && (!fact.reason || (fact.open && fact.free > 0 && !fact.conflict && !fact.registered))) || ['expired', 'changed', 'dismissed', 'full', 'conflict'].includes(m.booking?.status)" :disabled="busy || acting || loading" @click="preview(fact.id)">核对报名</el-button>
              <div v-if="m.booking?.event === fact.id" class="assistant-receipt" aria-live="polite">
                <template v-if="m.booking.status === 'pending'">
                  <p>请在 {{ new Date(m.booking.expires * 1000).toLocaleString('zh-CN', { hour12: false }) }} 前确认。仅申请正式席位，不自动候补。同一对话再次申请会替换这张待确认卡。</p>
                  <el-button type="primary" :disabled="busy || acting || loading" @click="decide(m, false)">确认报名</el-button>
                  <el-button :disabled="busy || acting || loading" @click="decide(m, true)">暂不报名</el-button>
                </template>
                <strong v-else>本次办理结果 · {{ BOOKING_STATES[m.booking.status] || '请查看活动详情' }}</strong>
              </div>
            </div>
            <div v-if="m.filters && i === messages.length - 1 && !busy" class="suggestions">
              <el-button v-for="text in ['只看有余位的', '换成明天', '不限时间', '不限场馆', '不限主题']" :key="text" :disabled="loading || acting" @click="askQuick(text)">{{ text }}</el-button>
            </div>
          </template>
          <el-button v-for="c in m.sources" :key="c.ref" link type="primary" @click="sources = c">[{{ c.ref }}] {{ c.heading || c.location }}</el-button>
        </article>

        <ChatItineraryPanel
          ref="itineraryPanel"
          v-model:plan-visible="planVisible"
          v-model:avoid-steps="avoidSteps"
          v-model:strategy="strategy"
          v-model:choice="choice"
          :mode="mode"
          :saved-snapshot="savedSnapshot"
          :saved-plan="savedPlan"
          :catalog="s.catalog"
          :events="s.events"
          :at="at"
          :busy="busy"
          :saving-plan="savingPlan"
          :acting="acting"
          :loading="loading"
          :has-draft="!!q || s.busy"
          :request-plan="requestPlan"
          :paused-goal="pausedGoal"
          :plan-context="planContext"
          :picked-route="pickedRoute"
          :picks="picks"
          :prefs="prefs"
          :locked="locked"
          :excluded="excluded"
          :busy-slots="busySlots"
          :plan-stale="planStale"
          :plan-saved="!!planReceipt && planReceipt === selectionKey"
          :via="via"
          :exact="exact"
          :slots-count="slots.length"
          :prior-plan="priorPlan"
          :comparison="comparison"
          :prior-issues="priorIssues"
          :patch-plan="patchPlan"
          :solutions="solutions"
          :distance="distance"
          :before-road="beforeRoad"
          :blocked-road="blockedRoad"
          @close-plan="requestPlan = undefined"
          @pause-goal="pausedGoal = true"
          @refresh-plan="refreshPlan"
          @open-preferences="memoryOpen = true"
          @open-reminder="alertsPanel?.open()"
          @clear-exact="clearExact"
          @pin-stop="pinStop"
          @skip-stop="skipStop"
          @clear-locked="locked = []"
          @clear-excluded="excluded = []"
          @remove-busy-slot="(idx) => busySlots.splice(idx, 1)"
          @simulate-road="tryClosure"
          @restore-road="restoreRoad"
          @preview-event="preview"
          @open-event="(id) => router.push('/events?id=' + id)"
          @save-personal-plan="personalPlan"
          @export-plan="exportPlan"
          @arrange-quick="(text, rev, resumeRev) => arrange(text, true, !!rev, undefined, resumeRev)"
        />

        <div v-if="busy" class="runlog" data-testid="chat-progress">
          <strong role="status">{{ draft ? '正在整理回答' : stages.at(-1) || '正在处理问题' }}</strong>
          <small aria-hidden="true">已用 {{ elapsed }} 秒</small>
          <details v-if="stages.length > 1"><summary>查看查询步骤</summary><ol><li v-for="(step, k) in stages" :key="k">{{ step }}</li></ol></details>
          <span v-if="elapsed >= 8 && !draft" role="status">等待时间较长，可停止后重试。</span>
        </div>
        <p v-if="busy" class="bubble">{{ question }}</p>
        <p class="reply" aria-live="polite">{{ draft }}</p>
        <ChatRescuePanel
          v-if="rescue"
          ref="rescuePanel"
          :rescue="rescue"
          :busy="busy"
          :minutes="minutes"
          :trip-plan="tripPlan"
          :inspected="inspected"
          :recognized="recognized"
          :filter="filter"
          @arrange-list="arrangeList"
          @check-listed="checkListed"
          @open-event="(id) => router.push('/events?id=' + id)"
          @preview-event="preview"
          @ask-quick="askQuick"
          @open-all-events="router.push('/events')"
          @open-wallet="router.push('/events?wallet=1')"
        />
        <small v-if="!retryText" role="status">{{ status }}</small>
      </div>
      <small v-if="memoryHint" role="status">{{ memoryHint }}</small>
      <div v-if="!staffMode && previous && !rescue && mode === 'regular' && !focusId && !busy" class="refine">
        <button :disabled="loading || acting || !!q.trim()" @click="resumeSearch">继续查询 · {{ previous.day }}{{ previous.space ? ' · 有余位' : '' }}</button>
        <button @click="forgetFilter">清除</button>
      </div>
      <details v-if="mode === 'regular' && cloud" class="cloud-status" :open="cloud.configured && !cloudConsent">
        <summary>{{ cloud.configured ? (cloudConsent ? '已授权本会话' : '等待授权') : '云端问答暂不可用' }}</summary>
        <div class="cloud-check">
          <span>{{ cloud.lastSuccess ? '上次成功回答 · ' + new Date(cloud.lastSuccess).toLocaleString('zh-CN') : cloud.configured ? '尚无回答记录' : '基础查询可用' }}</span>
          <el-button link type="primary" :loading="checkingCloud" :disabled="busy" @click="refreshCloud">刷新配置</el-button>
        </div>
        <p v-if="!cloud.configured">{{ staffMode ? '可先前往业务页面查询。' : '仍可输入“今天有哪些活动”或“我的行程”。' }}</p>
        <label v-else><input v-model="cloudConsent" type="checkbox" /> 同意将本次问题、最近五轮对话和{{ staffMode ? '当前角色的工作汇总' : '相关校园查询结果' }}发送至 {{ cloud.provider }}。请勿输入敏感资料。取消勾选后不再发送新问题。{{ staffMode ? '' : '行程解析仅发送当轮要求。' }}</label>
      </details>
      <div class="ask-box" @keydown.esc.stop="toolsOpen = false">
        <div v-if="retryText" class="recovery" role="status">
          <span>{{ status }}</span>
          <button type="button" :disabled="busy || loading || acting" @click="send"><RotateCcw :size="14" />重新发送</button>
        </div>
        <div class="ask-tools">
          <button type="button" :aria-expanded="toolsOpen" @click="toolsOpen = !toolsOpen"><Paperclip :size="15" />图片与资料<ChevronDown :size="14" /></button>
          <button v-if="calendarOwner && mode === 'regular' && !focusId" type="button" :disabled="busy || savingPlan" @click="calendarOpen = true">我的日历{{ slots.length ? ' · ' + slots.length : '' }}</button>
          <span v-if="unavailable" class="degraded">自由问答暂不可用</span>
          <Dictation :key="mode + scope + tid" v-model="q" :limit="mode === 'regular' ? 600 : 1200" :disabled="busy || loading || acting" />
        </div>
        <div v-show="toolsOpen" class="extra-tools">
          <ImageReader v-model="q" :limit="mode === 'regular' ? 600 : 1200" />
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
          <span>{{ localHelp.explicit ? '发送只会打开求助草稿' : '想找人一起弄懂这道题？' }}</span>
          <button type="button" :disabled="busy || loading || acting" @click="transferHelp">转为私密求助草稿</button>
        </aside>
        <form class="composer" style="scroll-margin-bottom:96px" @submit.prevent="send">
          <el-input v-model="q" :disabled="loading || acting" type="textarea" :autosize="{ minRows: 2, maxRows: 5 }" :maxlength="mode === 'regular' ? 600 : 1200" :placeholder="staffMode && mode === 'regular' ? '询问工作进度，或请小知起草建议' : '问小知，或输入「今天有哪些活动」'" aria-label="给小知发消息" @keydown="inputKey" />
          <el-button v-if="busy" @click="ctrl?.abort()">停止</el-button>
          <el-button v-else type="primary" native-type="submit" :disabled="!q.trim() || loading || acting">发送</el-button>
        </form>
      </div>
    </template>
  </section>
  <el-dialog v-if="calendarOwner" v-model="calendarOpen" append-to-body title="日历与空闲时间" width="min(640px,94vw)" destroy-on-close>
    <CalendarImport :key="calendarOwner" :slots="slots" @change="setCalendar" />
    <label><input v-model="rememberSlots" type="checkbox" @change="rememberCalendar" />在本标签页保留忙碌时段，供首页核对行程，退出账号时清除</label>
    <p>只用于小知当前行程建议，不会发给云端助手或同步到手机。</p>
    <template #footer><el-button type="primary" @click="calendarOpen = false">完成核对</el-button></template>
  </el-dialog>
  <el-dialog :model-value="!!sources" title="引用依据" @close="sources = null">
    <template v-if="sources">
      <h3>{{ sources.heading || sources.document }}</h3>
      <p>{{ sources.location }} · 版本 {{ sources.version }}</p>
      <blockquote>{{ sources.text }}</blockquote>
      <el-button v-if="sources.document" @click="router.push({ path: '/knowledge', query: { scope, id: sources.document } }); sources = null">打开引用文件</el-button>
      <el-button v-if="props.todo" @click="draftSource">从原文起草待办</el-button>
    </template>
  </el-dialog>
</template>

<style scoped src="./chat.css"></style>
<style scoped>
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
</style>
