<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { CalendarClock, RefreshCw, AudioLines, ChevronDown, Paperclip, Pause, Play, RotateCcw, Square } from 'lucide-vue-next'
import AssistantAlerts from './AssistantAlerts.vue'
import ActionCards from './ActionCards.vue'
import { normalizedCards, type ActionCard, type AgentAction } from './actionCards'
import CalendarImport from './CalendarImport.vue'
import ImageReader from './ImageReader.vue'
import HelpDesk from './HelpDesk.vue'
import { helpHandoff } from './helpHandoff216'
import Dictation from './Dictation.vue'
import { useSpeech } from './speech'
import { useCampus } from './store'
import { download, form, frames, http } from './http'
import ReviewTask from './ReviewTask.vue'
import WorkQueue from './WorkQueue.vue'
import Graph from './Graph.vue'
import { shanghai, themes } from './places'
import { persist, preferences, syncState } from './preferences'
import ChatItineraryPanel from './ChatItineraryPanel.vue'
import ChatRescuePanel from './ChatRescuePanel.vue'
import AgentWorkflowPanel from './AgentWorkflowPanel.vue'
import ChatTurnList from './ChatTurnList.vue'
import { useChatArchive } from './useChatArchive'
import { useChatItinerary } from './useChatItinerary'
import { useChatRescue } from './useChatRescue'
import { useChatSession } from './useChatSession'
import { ROLE_GUIDES, buildModeChoices, buildSingleEventIcsBlob } from './chatHelpers'
import { isWorkflowInquiry, shouldAutoRouteWorkflow, workflowEligible } from './agentWorkflowRouting'

const props = defineProps<{ todo?: (text: string) => boolean }>()
const alertsPanel = ref<InstanceType<typeof AssistantAlerts>>()
const helpDesk = ref<InstanceType<typeof HelpDesk>>()
const reviewTask = ref<InstanceType<typeof ReviewTask>>()
const itineraryPanel = ref<InstanceType<typeof ChatItineraryPanel>>()
const rescuePanel = ref<InstanceType<typeof ChatRescuePanel>>()
const agentWorkflowPanel = ref<InstanceType<typeof AgentWorkflowPanel>>()

const s = useCampus(), router = useRouter(), route = useRoute()
const mode = ref('regular'), scope = ref('personal'), workflow = ref(false), graph = ref(false)
const q = ref(''), busy = ref(false), status = ref(''), draft = ref('')
const messages = ref<any[]>([]), hits = ref<string[]>([]), question = ref(''), sources = ref<any>()
const threads = ref<any[]>([]), tid = ref(''), revision = ref(0)
const acting = ref(false), loading = ref(false), focusId = ref(0), at = ref(0), quick = ref(''), separate = ref(false)
const stages = ref<string[]>([]), elapsed = ref(0)
const workflowImageInput = ref<HTMLInputElement>()
const workflowCameraInput = ref<HTMLInputElement>()
const touchDevice = window.matchMedia('(any-pointer: coarse)').matches
const cloud = ref<{ provider: string; model: string; configured: boolean; lastSuccess: number }>()
const cloudConsent = ref(false), checkingCloud = ref(false), toolsOpen = ref(false), retryText = ref(''), unavailable = ref(false)
let ctrl: AbortController | undefined, sequence = 0, clearSavedFilter = () => {}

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
const workflowContext = computed(() => ({
  staffMode: staffMode.value,
  mode: mode.value,
  graph: graph.value,
}))
const workflowCandidate = computed(() => workflowEligible(q.value, workflowContext.value))
const workflowIntent = computed(() => shouldAutoRouteWorkflow(q.value, workflowContext.value))
const workflowBusy = computed(() => busy.value || loading.value || acting.value || !!agentWorkflowPanel.value?.busy)
// Initial history resolution supplies the first thread ID. Later switches must
// discard transient OCR text, selections and any outstanding file picker.
const workflowThread = ref('')
watch(tid, (id, previous) => { if (previous) workflowThread.value = id }, { flush: 'sync' })
const workflowOwner = computed(() => JSON.stringify([s.user, workflowThread.value]))
type DailyActionCard = {
  id: string
  priority: number
  title: string
  reason: string
  dueAt: number
  suggestedAction: string
  policyRef: string | null
  action: { type: 'workflow' | 'batch' | 'map' | 'todo'; target: string }
}
type DailyBriefing = { empty: boolean; cards: DailyActionCard[] }
const dailyBriefing = ref<DailyBriefing>()
const dailyBriefingOpen = ref(true)
const briefingFailure = ref(false)
const briefingLoading = ref(false)
const briefingOwner = computed(() => !staffMode.value && mode.value === 'regular' && !graph.value &&
  !sessionStorage.getItem('zx-grant') ? s.user : '')
let dailyBriefingSeq = 0
async function refreshDailyBriefing() {
  const owner = briefingOwner.value
  const seq = ++dailyBriefingSeq
  if (!owner) return
  briefingLoading.value = true
  try {
    const { data } = await http.get<DailyBriefing>('/api/agent-workflows/daily-briefing', { timeout: 8000 })
    if (seq !== dailyBriefingSeq || owner !== briefingOwner.value) return
    if (!Array.isArray(data?.cards) || data.cards.length > 3 || data.empty !== !data.cards.length ||
        data.cards.some(card => !card?.id || !card.title || !card.reason)) throw new Error()
    dailyBriefing.value = data
    briefingFailure.value = false
  } catch {
    if (seq === dailyBriefingSeq) {
      dailyBriefing.value = undefined
      briefingFailure.value = true
    }
  } finally {
    if (seq === dailyBriefingSeq) briefingLoading.value = false
  }
}
watch(briefingOwner, () => {
  dailyBriefing.value = undefined
  briefingFailure.value = briefingLoading.value = false
  dailyBriefingOpen.value = true
  void refreshDailyBriefing()
}, { immediate: true, flush: 'sync' })
onMounted(() => window.addEventListener('zx-todo-sync', refreshDailyBriefing))
onBeforeUnmount(() => {
  ++dailyBriefingSeq
  window.removeEventListener('zx-todo-sync', refreshDailyBriefing)
})
function toggleBriefing() {
  dailyBriefingOpen.value = !dailyBriefingOpen.value
  if (dailyBriefingOpen.value && !briefingLoading.value) void refreshDailyBriefing()
}
// Only allow the route shape produced by the verified space planner.
function dailyMapTarget(path: string) {
  if (!/^\/map\?view=3d&from=(?:%[A-F\d]{2})+&dest=(?:%[A-F\d]{2})+$/.test(path)) return
  const params = new URLSearchParams(path.slice(5))
  const from = params.get('from'), dest = params.get('dest')
  if (!from || !dest || from === dest || ![from, dest].every(value => /^[\u3400-\u9fff]{1,24}$/.test(value))) return
  return { path: '/map', query: { view: '3d', from, dest } }
}
function dailyActionLabel(card: DailyActionCard) {
  const action = card.action
  if (typeof action?.target !== 'string') return ''
  if (action.type === 'todo') return '查看待办'
  if (action.type === 'map') return dailyMapTarget(action.target) ? '查看 3D 路线' : ''
  if (!/^[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}$/i.test(action.target)) return ''
  if (action.type === 'workflow') return '查看工作流'
  if (action.type === 'batch') return card.suggestedAction === '核对这组事项' ? '核对这组事项' : '查看这组事项'
  return ''
}
function runDailyAction(card: DailyActionCard) {
  if (!briefingOwner.value || workflowBusy.value || !dailyBriefing.value?.cards.includes(card) || !dailyActionLabel(card)) return
  const { type, target } = card.action
  if (type === 'todo') {
    if (!props.todo?.('查看待办')) ElMessage.warning('待办面板暂不可用，请稍后重试。')
  } else if (type === 'map') {
    const route = dailyMapTarget(target)
    if (route) void router.push(route)
  } else if (type === 'batch' || type === 'workflow') {
    void agentWorkflowPanel.value?.reviewBriefing(target, type)
  }
}

async function routeWorkflow(text = q.value.trim()) {
  const panel = agentWorkflowPanel.value
  if (!workflowCandidate.value || workflowBusy.value || !panel) return
  const routed = await panel.parseUtterance(text)
  if (routed && panel === agentWorkflowPanel.value && q.value.trim() === text) {
    q.value = ''
    retryText.value = ''
    toolsOpen.value = false
    status.value = ''
  }
}

function inputKey(e: KeyboardEvent) {
  if (e.isComposing || e.key !== 'Enter' || e.shiftKey) return
  e.preventDefault()
  if (!e.repeat) send()
}

function openWorkflowImagePicker(input?: HTMLInputElement) {
  if (!workflowBusy.value && agentWorkflowPanel.value) input?.click()
}
async function handleWorkflowImage(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  const panel = agentWorkflowPanel.value
  if (!file || workflowBusy.value || ![workflowImageInput.value, workflowCameraInput.value].includes(input) || !panel) return
  // The chat composer may hold an unrelated unsent message.
  if (await panel.parseImage(file) && panel === agentWorkflowPanel.value) toolsOpen.value = false
}

const prefs = computed(() => preferences(s.user))
const memoryOpen = ref(false)
const memorySync = computed(() => syncState(s.user))
function updatePreference(change: { interest?: string; gap?: number; paused?: boolean; quiet?: boolean }) {
  Object.assign(prefs.value, change); persist(s.user)
}
watch(() => s.user, () => {
  memoryOpen.value = false
  q.value = ''
  retryText.value = ''
  toolsOpen.value = false
  status.value = ''
})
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

const {
  syncClock, target, seats, mySeat, overlaps, factAnswer, linked,
  unpinContext, fresh, resumeEvent, newEventChat, answerEvent, decide,
  refreshCloud, history, reset, recordRegularTurn,
} = useChatSession({
  s, route, router, mode, scope, workflow, graph, q, busy, loading, acting, status, draft,
  messages, hits, question, sources, threads, tid, revision, focusId, at, quick, separate,
  stages, elapsed, cloud, cloudConsent, checkingCloud, toolsOpen, retryText, unavailable, chatApi,
  beginVoice: () => voice.begin(),
  showMemory: () => void helpDesk.value?.showMemory(),
  onFresh: () => clearSavedFilter(),
  nextSequence: () => ++sequence,
  getSequence: () => sequence,
  abortController: () => ctrl?.abort(),
})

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

const {
  rescue, recognized, inspected, tripPlan, minutes, filter, previous,
  arrangeList, checkListed, forgetFilter, resumeSearch, fallback,
  handleRescueFollowup, handleLocalIntent,
} = useChatRescue({
  s, router, mode, tid, focusId, at, q, busy, loading, acting, status, quick,
  staffMode, chatApi, prefs, cloud, cloudConsent, target, requestPlan, savingPlan,
  pausedGoal, planStale, exact, avoidSteps, via, choice, solutions, picks, locked,
  excluded, duties, slots, memoryHint,
  clashLabels: { overlap: '时间冲突 · ', transit: '转场时间不足 · ', closed: '报名已截止' },
  roads, arrange, refreshPlan, personalPlan, exportPlan, pinStop, skipStop, preview,
  answerEvent, rememberPreference,
  acceptReviewTask: (input) => Boolean(reviewTask.value?.accept(input)),
  showScenario: (scenario) => Boolean(itineraryPanel.value?.showScenario(scenario)),
  openAlerts: (input) => void alertsPanel.value?.open(input),
  hasAlertsPanel: () => Boolean(alertsPanel.value),
  todo: input => input.includes('提醒我') && isWorkflowInquiry(input) ? false : !!props.todo?.(input),
  beginVoice: () => voice.begin(),
  getRescueRoot: () => rescuePanel.value?.rootEl,
  nextSequence: () => ++sequence,
  getSequence: () => sequence,
  setController: (c) => { ctrl = c },
})
clearSavedFilter = forgetFilter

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
  if (workflowIntent.value) { await routeWorkflow(); return }
  const combined = mode.value === 'regular' && !focusId.value && /候补|行程|日程|余位|余票|冲突/.test(q.value) && /再查|再看|然后|顺便|同时|另外|以及|并查|还有哪些|分别|最后/.test(q.value)
  if (await handleRescueFollowup(combined)) return
  inspected.value = undefined; rescue.value = undefined; retryText.value = ''; toolsOpen.value = false
  window.dispatchEvent(new Event('zx-stop-mic'))
  const announce = voice.begin(), input = q.value.trim()
  window.dispatchEvent(new CustomEvent('zx-inference-source', { detail: { text: input } }))
  if (await handleLocalIntent(input, combined, announce)) return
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
          if (regular) recordRegularTurn()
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
    if (id === sequence) { stages.value = []; busy.value = false; if (ok && regular) void history() }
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
      <section v-if="briefingOwner" class="daily-briefing" aria-label="今日行动卡">
        <header>
          <button type="button" class="daily-briefing-toggle" :aria-expanded="dailyBriefingOpen" @click="toggleBriefing">
            <CalendarClock :size="17" aria-hidden="true" /><b>今日行动卡</b>
            <small>未来 24 小时{{ dailyBriefing?.cards.length ? ' · ' + dailyBriefing.cards.length + ' 项' : '' }}</small>
            <ChevronDown :size="16" aria-hidden="true" />
          </button>
          <button type="button" aria-label="刷新今日行动卡" :disabled="briefingLoading" @click="refreshDailyBriefing">
            <RefreshCw :size="15" aria-hidden="true" />
          </button>
        </header>
        <div v-if="dailyBriefingOpen" class="daily-briefing-body" :aria-busy="briefingLoading">
          <p v-if="!dailyBriefing && briefingLoading" role="status">正在核对你的事项…</p>
          <p v-else-if="briefingFailure" role="status">暂时无法读取事项，请稍后刷新。聊天和办事仍可使用。</p>
          <p v-else-if="dailyBriefing?.empty">未来 24 小时暂无待处理事项。</p>
          <article v-for="card in dailyBriefing?.cards" :key="card.id" class="daily-briefing-card">
            <div>
              <b>{{ card.title }}</b>
              <time v-if="Number.isSafeInteger(card.dueAt) && card.dueAt > 0">
                {{ card.priority === 10 ? '确认截止' : '提醒时间' }} · {{ shanghai(card.dueAt) }} 北京时间
              </time>
              <p>{{ card.reason }}</p>
              <small v-if="card.policyRef"><span>{{ card.policyRef }}</span></small>
            </div>
            <button v-if="dailyActionLabel(card)" type="button" :disabled="workflowBusy" @click="runDailyAction(card)">
              {{ dailyActionLabel(card) }}
            </button>
          </article>
        </div>
      </section>
      <div class="conversation">
        <ChatTurnList
          :mode="mode" :scope="scope" :focus-id="focusId" :tid="tid" :at="at" :quick="quick"
          :target="target" :seats="seats" :my-seat="mySeat" :overlaps="overlaps" :fact-answer="factAnswer" :linked="linked"
          :messages="messages" :draft="draft" :busy="busy" :loading="loading" :acting="acting" :has-draft="!!q"
          :has-plan="!!requestPlan" :plan-visible="planVisible" :saving-plan="savingPlan"
          :show-guide="showGuide" :staff-mode="staffMode" :role-guide="roleGuide" :reading="reading"
          @unpin-context="unpinContext" @resume-event="resumeEvent" @answer-event="answerEvent" @new-event-chat="newEventChat"
          @preview="preview" @ask-quick="askQuick" @set-draft="(text) => (q = text)" @open-personal-plan="personalPlan(false)"
          @follow-review="(plan) => reviewTask?.follow(plan)" @explain-recommendations="askQuick('请解释刚才推荐的活动依据')"
          @speak="speak" @decide="decide" @select-source="(c) => (sources = c)"
        >
          <template #cards="{ turn }">
            <ActionCards v-if="!staffMode && mode === 'regular'" :cards="normalizedCards(turn)" @action="runActionCard" />
          </template>
        </ChatTurnList>

        <ChatItineraryPanel
          ref="itineraryPanel" v-model:plan-visible="planVisible" v-model:avoid-steps="avoidSteps" v-model:strategy="strategy" v-model:choice="choice"
          :mode="mode" :saved-snapshot="savedSnapshot" :saved-plan="savedPlan" :catalog="s.catalog" :events="s.events" :at="at"
          :busy="busy" :saving-plan="savingPlan" :acting="acting" :loading="loading" :has-draft="!!q || s.busy"
          :request-plan="requestPlan" :paused-goal="pausedGoal" :plan-context="planContext" :picked-route="pickedRoute" :picks="picks" :prefs="prefs"
          :locked="locked" :excluded="excluded" :busy-slots="busySlots" :plan-stale="planStale" :plan-saved="!!planReceipt && planReceipt === selectionKey"
          :via="via" :exact="exact" :slots-count="slots.length" :prior-plan="priorPlan" :comparison="comparison" :prior-issues="priorIssues"
          :patch-plan="patchPlan" :solutions="solutions" :distance="distance" :before-road="beforeRoad" :blocked-road="blockedRoad"
          @close-plan="requestPlan = undefined" @pause-goal="pausedGoal = true" @refresh-plan="refreshPlan"
          @open-preferences="memoryOpen = true" @open-reminder="alertsPanel?.open()" @clear-exact="clearExact"
          @pin-stop="pinStop" @skip-stop="skipStop" @clear-locked="locked = []" @clear-excluded="excluded = []"
          @remove-busy-slot="(idx) => busySlots.splice(idx, 1)" @simulate-road="tryClosure" @restore-road="restoreRoad"
          @preview-event="preview" @open-event="(id) => router.push('/events?id=' + id)"
          @save-personal-plan="personalPlan" @export-plan="exportPlan"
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
          v-if="rescue" ref="rescuePanel" :rescue="rescue" :busy="busy" :minutes="minutes" :trip-plan="tripPlan"
          :inspected="inspected" :recognized="recognized" :filter="filter"
          @arrange-list="arrangeList" @check-listed="checkListed" @open-event="(id) => router.push('/events?id=' + id)"
          @preview-event="preview" @ask-quick="askQuick" @open-all-events="router.push('/events')" @open-wallet="router.push('/events?wallet=1')"
        />
        <AgentWorkflowPanel v-if="!staffMode && mode === 'regular' && !graph" :key="workflowOwner" ref="agentWorkflowPanel" @changed="refreshDailyBriefing" />
        <small v-if="!retryText" role="status">{{ status }}</small>
      </div>
      <small v-if="memoryHint" role="status">{{ memoryHint }}</small>
      <div v-if="!staffMode && previous && !rescue && mode === 'regular' && !focusId && !busy" class="refine">
        <button :disabled="loading || acting || !!q.trim()" @click="resumeSearch(askQuick)">继续查询 · {{ previous.day }}{{ previous.space ? ' · 有余位' : '' }}</button>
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
          <template v-if="!staffMode && mode === 'regular' && !graph">
            <input :key="workflowOwner" ref="workflowImageInput" type="file" accept="image/png,image/jpeg,image/webp" hidden @change="handleWorkflowImage" />
            <el-button type="primary" plain :disabled="workflowBusy" @click="openWorkflowImagePicker(workflowImageInput)">
              上传图片转受控办事卡
            </el-button>
            <template v-if="touchDevice">
              <input :key="'camera-' + workflowOwner" ref="workflowCameraInput" type="file" accept="image/jpeg,image/png,image/webp" capture="environment" hidden @change="handleWorkflowImage" />
              <el-button plain :disabled="workflowBusy" @click="openWorkflowImagePicker(workflowCameraInput)">拍照办事</el-button>
            </template>
            <small>可选截图或照片。图片将上传到校园服务识别，限 PNG、JPEG、WebP，最大 5 MiB。请先遮挡敏感信息，核对识别原文后再确认。</small>
          </template>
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
        <aside v-if="workflowCandidate" class="help-transfer">
          <span>{{ workflowIntent ? '发送后先生成草稿，核对后再确认。' : '发送会继续问答。如需办理，可手动生成草稿。' }}</span>
          <button type="button" :disabled="workflowBusy" @click="routeWorkflow()">转为确认卡</button>
        </aside>
        <form class="composer" style="scroll-margin-bottom:96px" @submit.prevent="send">
          <el-input v-model="q" :disabled="loading || acting" type="textarea" :autosize="{ minRows: 2, maxRows: 5 }" :maxlength="mode === 'regular' ? 600 : 1200" :placeholder="staffMode && mode === 'regular' ? '询问工作进度，或请小知起草建议' : '问小知，或输入「今天有哪些活动」'" aria-label="给小知发消息" @keydown="inputKey" />
          <el-button v-if="busy" @click="ctrl?.abort()">停止</el-button>
          <el-button v-else type="primary" native-type="submit" :disabled="!q.trim() || loading || acting || (workflowIntent && workflowBusy)">发送</el-button>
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
.daily-briefing{margin:10px 0 14px;border:1px solid var(--line);border-radius:14px;background:var(--surface);overflow-wrap:anywhere}
.daily-briefing header,.daily-briefing button,.daily-briefing-card{display:flex;align-items:center;gap:8px}
.daily-briefing header{padding:0 6px 0 12px;color:var(--el-color-primary-dark-2)}
.daily-briefing button{min-height:44px;border:0;background:transparent;color:inherit;font:inherit;cursor:pointer;justify-content:center}
.daily-briefing button:disabled{opacity:.6;cursor:default}
.daily-briefing-toggle{flex:1;padding:0;text-align:left;flex-wrap:wrap}
.daily-briefing-toggle small{margin-right:auto;color:var(--muted)}
.daily-briefing-toggle[aria-expanded=true] svg:last-child{transform:rotate(180deg)}
.daily-briefing header button:last-child{min-width:44px}
.daily-briefing-body{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,230px),1fr));gap:8px;padding:0 12px 12px}
.daily-briefing-card{min-width:0;justify-content:space-between;padding:8px 10px;border-radius:10px;background:var(--el-fill-color-lighter);font-size:14px}
.daily-briefing-card time{display:block;margin-top:2px;font-size:12px;color:var(--muted)}
.daily-briefing-card small{display:block;line-height:1.45;color:var(--el-color-primary-dark-2)}
.daily-briefing p{margin:2px 0;line-height:1.55;font-size:13px;color:var(--muted)}
.daily-briefing-card button{flex:none;font-size:13px;padding:0 8px;color:var(--el-color-primary-dark-2);font-weight:600}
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
