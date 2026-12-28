<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watchEffect } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { http } from './http'

type Kind = 'leave' | 'space' | 'eligibility' | 'todo' | 'repair'
type ParseMode = 'live-llm' | 'deterministic-parser'
type Candidate = {
  venue: string
  resourceKey: string
  label: string
  venuePick: string
  startsAt: number
  endsAt: number
  route: { from: string; to: string }
  mapPath: string
  boundary: string
}
type Citation = { clauseId: string; heading: string; article: string; text: string; sourceMode?: string }
type PolicyGuard = {
  status: 'matched' | 'no_match' | 'unavailable'
  clauses: Array<{ clauseId: string; title: string; article: string; snippet: string }>
  needsProof: boolean
  proofReason?: string
}
type Workflow = {
  id: string
  batchId?: string
  batchIndex?: number
  policyGuard?: PolicyGuard
  kind: Kind
  state: string
  revision: number
  title: string
  input: Record<string, any>
  venue: string
  resourceKey: string
  startsAt: number
  endsAt: number
  result: Record<string, any> & { candidates?: Candidate[]; selected?: Candidate; liveAiCitations?: Citation[]; policyGuard?: PolicyGuard }
  citations: Citation[]
  trace: Array<Record<string, any>>
  sourceMode?: 'live-ai' | 'deterministic-fallback'
  expires: number
  reminderReverted?: boolean
}
type ParsedAction = {
  status: 'ready' | 'needs_clarification'
  kind?: Kind
  extractedSlots?: Record<string, any>
  missingFields?: string[]
  confidence?: number
  clarification?: string
}
type BatchWorkflow = { batchId: string; revision: number; state: string; parseMode?: ParseMode; actions: Workflow[] }
type ParseMeta = { parseMode: ParseMode; sourceMode?: Workflow['sourceMode']; confidence?: number }
type ParsedWorkflow = { recognizedText?: string; parseMode: ParseMode } & (
  | (ParsedAction & { status: 'needs_clarification'; actions?: ParsedAction[] })
  | ({ status: 'draft'; workflow: Workflow } & ParseMeta)
  | ({ status: 'draft' } & BatchWorkflow)
)

const router = useRouter()
const emit = defineEmits<{ changed: [] }>()
const open = ref(false)
const busy = ref(false)
const kind = ref<Kind>('leave')
const utterance = ref('')
const responseArea = ref<HTMLElement>()
const examples = [
  '明天上午八点到十点高数课发烧请病假，并提醒我补交材料，然后报修南教楼空调漏水',
  '明天下午两点高数课发烧想去医院，帮我查下冲突并起草病假申请',
  '帮我找明天上午南教楼附近能自习的空闲教室并规划 3D 路线',
  '我大二修了 22 学分（高数 3 学分 92 分、线代 2 学分 88 分），专业排名 8%、综测 9%，帮我核对国奖申请资格',
]
const parseMeta = ref<ParseMeta>()
const parseClarification = ref('')
const parsedMissing = ref<string[]>([])
const incompleteActions = ref<ParsedAction[]>([])
const missingKind = ref(false)
const failure = ref('')
const workflows = ref<Workflow[]>([])
const current = ref<Workflow>()
const batch = ref<BatchWorkflow>()
const selectedBatchIds = ref<string[]>([])
const batchUnverified = ref(false)
const recognizedText = ref('')
const course = ref('高等数学')
const starts = ref('')
const ends = ref('')
const reason = ref<'' | 'illness' | 'other'>('illness')
const exam = ref(false)
const query = ref('找一间空闲教室')
const purpose = ref<'' | 'classroom' | 'service_window'>('')
const preferredVenue = ref('')
const courses = ref('2, 92\n3, 84')
const requiredCredits = ref<number | ''>(20)
const grade = ref<number | ''>(2)
const rankPercent = ref<number | ''>(12)
const comprehensiveRankPercent = ref<number | ''>(9)
const exceptionalEvidence = ref(false)
const basicConditions = ref(true)
const todoTitle = ref('')
const repairLocation = ref('')
const repairDescription = ref('')
const previewFailed = ref(false)
const formChanged = ref(false)
const now = ref(epoch())
let refreshVersion = 0
let disposed = false

function epoch() { return Math.floor(Date.now() / 1000) }

function localInput(date: Date) {
  const shifted = new Date(date.getTime() - date.getTimezoneOffset() * 60000)
  return shifted.toISOString().slice(0, 16)
}
function resetWindow() {
  const start = new Date(Date.now() + 86400_000)
  start.setMinutes(0, 0, 0)
  starts.value = localInput(start)
  ends.value = localInput(new Date(start.getTime() + 3600_000))
}
function seconds(value: string) {
  const parsed = new Date(value).getTime()
  if (!Number.isFinite(parsed)) throw new Error('请选择有效的开始和结束时间')
  return Math.floor(parsed / 1000)
}
function payload() {
  if (kind.value === 'leave') {
    const startsAt = seconds(starts.value)
    const endsAt = seconds(ends.value)
    return { kind: 'leave', course: course.value.trim(), startsAt, endsAt, reason: reason.value, exam: exam.value }
  }
  if (kind.value === 'space') {
    const startsAt = seconds(starts.value)
    const endsAt = seconds(ends.value)
    return {
      kind: 'space', query: query.value.trim(), startsAt, endsAt,
      ...(purpose.value ? { purpose: purpose.value } : {}),
      ...(preferredVenue.value ? { preferredVenue: preferredVenue.value } : {}),
    }
  }
  if (kind.value === 'todo') {
    return { kind: 'todo', title: todoTitle.value.trim(),
      ...(starts.value ? { startsAt: seconds(starts.value) } : {}),
      ...(ends.value ? { endsAt: seconds(ends.value) } : {}) }
  }
  if (kind.value === 'repair') {
    return { kind: 'repair', location: repairLocation.value.trim(), description: repairDescription.value.trim(),
      ...(starts.value ? { startsAt: seconds(starts.value) } : {}),
      ...(ends.value ? { endsAt: seconds(ends.value) } : {}) }
  }
  const parsed = courses.value.split(/\r?\n/).map((line) => line.trim()).filter(Boolean).map((line) => {
    const [credit, score, ...extra] = line.split(/[,，\s]+/)
    if (extra.length) throw new Error('每门课程只填写“学分,成绩”两项')
    return { credits: Number(credit), score: Number(score) }
  })
  if (!parsed.length || parsed.some((x) => !Number.isFinite(x.credits) || !Number.isFinite(x.score))) {
    throw new Error('请按“学分,成绩”逐行填写课程')
  }
  return {
    kind: 'eligibility', courses: parsed, requiredCredits: Number(requiredCredits.value), grade: Number(grade.value),
    rankPercent: Number(rankPercent.value), comprehensiveRankPercent: Number(comprehensiveRankPercent.value),
    exceptionalEvidence: exceptionalEvidence.value, basicConditions: basicConditions.value,
  }
}
// The confirmed resource is stored on the workflow, not in the editable form.
function verifiedChoice(w?: Workflow) {
  if (w?.kind !== 'space' || w.input?.kind !== 'space') return
  const choice = w.result.selected
  if (!choice?.venue || !choice.resourceKey || choice.venue !== w.venue || choice.resourceKey !== w.resourceKey ||
      choice.startsAt !== w.input.startsAt || choice.endsAt !== w.input.endsAt ||
      w.startsAt !== choice.startsAt || w.endsAt !== choice.endsAt || choice.route?.to !== choice.venue) return
  const candidate = w.result.candidates?.find(x => x.resourceKey === choice.resourceKey)
  if (candidate?.venue !== choice.venue || candidate.mapPath !== choice.mapPath ||
      candidate.route?.from !== choice.route.from || candidate.route?.to !== choice.venue) return
  return choice
}
const selected = computed(() => verifiedChoice(current.value))
function mapPathFor(item?: Workflow) {
  const choice = verifiedChoice(item)
  if (!choice || typeof choice.mapPath !== 'string' || !choice.mapPath.startsWith('/map?')) return
  const { query } = router.resolve(choice.mapPath)
  if (query.view === '3d' && query.from === choice.route.from && query.dest === choice.venue &&
      (query.venue === undefined || query.venue === choice.venue)) return choice.mapPath
}
function localRules(w: Workflow) {
  return w.citations.filter(c => c.sourceMode !== 'live-ai' && !c.clauseId.startsWith('live-'))
}
const rules = computed(() => current.value ? localRules(current.value) : [])
const liveReferences = computed(() => current.value?.result.liveAiCitations || [])
function draftIssue(w: Workflow, at = now.value) {
  if (w.state === 'expired' || (w.state === 'draft' && !(w.expires > at))) return '草稿已过期，请重新生成。'
  if (w.state !== 'draft') return ''
  if (w.result.confirmationBlocked !== false) return '存在冲突或尚未完成核对，暂不可确认。'
  if (w.kind === 'space' && !verifiedChoice(w)) return '地点或时段不一致，请重新生成。'
  const { startsAt, endsAt } = w.input
  if ((w.kind === 'space' || w.kind === 'leave' || startsAt || endsAt) && !(startsAt > at && endsAt > startsAt))
    return '原定时段已失效，请重新选择。'
  return ''
}
function editableDraft(w: Workflow, at = now.value) {
  return w.state === 'draft' && !draftIssue(w, at)
}
const canEdit = computed(() => current.value && !current.value.batchId && editableDraft(current.value))
const canConfirm = computed(() => canEdit.value && !previewFailed.value)
const canUndo = computed(() => current.value?.state === 'submitted')
const showForm = computed(() => !batch.value && !incompleteActions.value.length && !missingKind.value)
function selectable(w: Workflow, at = now.value) {
  return !batchUnverified.value && ['draft', 'partially_submitted'].includes(batch.value?.state || '') &&
    editableDraft(w, at)
}
// Wake up only when the next visible draft expires. Recheck elapsed time
// synchronously on submission too, in case the browser paused background timers.
watchEffect(cleanup => {
  const actions = batch.value?.actions || (current.value ? [current.value] : [])
  const at = Math.max(now.value, epoch())
  const pending = actions.filter(w => w.state === 'draft')
  const next = Math.min(...pending.flatMap(w => [w.expires, w.input.startsAt]).filter(t => t > at))
  if (Number.isFinite(next)) {
    const timer = window.setTimeout(() => { now.value = epoch() }, Math.min(next * 1000 - Date.now() + 10, 2147483647))
    cleanup(() => clearTimeout(timer))
  }
  if (selectedBatchIds.value.length) {
    const valid = selectedBatchIds.value.filter(id => actions.some(w => w.id === id && selectable(w, at)))
    if (valid.length !== selectedBatchIds.value.length) selectedBatchIds.value = valid
  }
})
const kindLabels = { leave: '请假或缓考', space: '空间与路线', eligibility: '学业与资助自检', todo: '个人待办', repair: '报修跟进' }
const stateLabels: Record<string, string> = {
  draft: '待确认', partially_submitted: '部分已确认', submitted: '已确认', expired: '已过期', withdrawn: '已撤回',
  partially_withdrawn: '部分已撤回',
}
function stateLabel(w: Workflow) {
  return w.state === 'draft' && w.expires <= now.value ? '已过期' : stateLabels[w.state] || w.state
}
function actionDetails(w: Workflow) {
  const input = w.input
  const details: string[] = []
  if (w.kind === 'repair') details.push('地点 ' + input.location, '故障 ' + input.description)
  if (w.kind === 'leave') details.push(input.course, input.reason === 'illness' ? '因病' : '其他特殊情况', input.exam ? '期末缓考' : '普通请假')
  if (w.kind === 'space' && verifiedChoice(w)) details.push('地点 ' + w.venue)
  if (w.kind === 'todo') details.push(input.title)
  if (input.startsAt && input.endsAt) {
    const format = (value: number) => new Date(value * 1000).toLocaleString('zh-CN', { hour12: false })
    details.push('本机时间 ' + format(input.startsAt) + ' 至 ' + format(input.endsAt))
  } else if (w.kind === 'todo' || w.kind === 'repair' || w.kind === 'eligibility') {
    details.push('未指定时间，默认在确认后 3 天提醒')
  }
  return details.join(' · ')
}
function boundary(w: Workflow) {
  const r = w.result
  return r.honestBoundary || r.decisionBoundary || r.reservationBoundary || r.boundary
}
// A proof is a transient local-service OCR preview, never a new command or a source of approval.
const guards = computed(() => {
  const items = batch.value?.actions || (current.value ? [current.value] : [])
  return items.flatMap(item => {
    const guard = item.policyGuard || item.result.policyGuard
    if (!guard || (!['leave', 'eligibility'].includes(item.kind) && guard.status !== 'matched')) return []
    const matched = guard.status === 'matched' && Array.isArray(guard.clauses) && guard.clauses.length > 0
    return [{ item, guard, matched }]
  })
})
const proof = ref<{ id: string; text?: string; error?: string; pending?: boolean }>()
let proofRequest: AbortController | undefined
function clearProof() {
  proofRequest?.abort()
  proofRequest = undefined
  proof.value = undefined
}
function pickProof(event: Event) {
  const picker = (event.currentTarget as HTMLButtonElement).nextElementSibling
  if (!busy.value && picker instanceof HTMLInputElement) picker.click()
}
async function readProof(event: Event, item: Workflow) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  if (!file || busy.value || disposed || !input.isConnected ||
      !guards.value.some(row => row.item === item && row.matched && row.guard.needsProof)) return
  clearProof()
  if (!['image/png', 'image/jpeg', 'image/webp'].includes(file.type) || !file.size || file.size > 5 * 1024 * 1024) {
    proof.value = { id: item.id, error: '请选择不超过 5 MiB 的 PNG、JPEG 或 WebP 证明图片。' }
    return
  }
  const controller = new AbortController()
  proofRequest = controller
  proof.value = { id: item.id, pending: true }
  try {
    const { data } = await http.post<{ recognizedText: string }>('/api/agent-workflows/proof-text', file, {
      timeout: 25000, headers: { 'Content-Type': file.type }, signal: controller.signal,
    })
    if (controller.signal.aborted || disposed) return
    if (typeof data?.recognizedText !== 'string' || !data.recognizedText.trim()) throw new Error()
    proof.value = { id: item.id, text: data.recognizedText }
  } catch {
    if (!controller.signal.aborted && !disposed) {
      proof.value = { id: item.id, error: '暂时无法识别证明。请裁剪清晰图片后重试，原草稿已保留。' }
    }
  } finally {
    if (proofRequest === controller) proofRequest = undefined
  }
}
const fieldLabels: Record<string, string> = {
  kind: '办理类型', course: '课程名称', startsAt: '开始时间', endsAt: '结束时间',
  reason: '请假原因', exam: '是否期末考试缓考', query: '具体空间需求',
  courses: '课程学分与成绩', requiredCredits: '培养方案要求学分',
  grade: '当前年级', rankPercent: '学习成绩排名百分比',
  comprehensiveRankPercent: '综合考评排名百分比',
  exceptionalEvidence: '突出表现证明', basicConditions: '基本条件',
  title: '待办标题', location: '报修地点', description: '故障描述',
}
function parseModeLabel(mode?: ParseMode) {
  return mode === 'live-llm' ? '大模型解析' : mode === 'deterministic-parser' ? '本地规则解析' : ''
}
function sourceModeLabel(w: Workflow) {
  return w.sourceMode === 'live-ai' ? '生成时检索过我的资料' : localRules(w).length ? '本地制度依据' : '按填写内容核对'
}
const modelConfidence = computed(() => {
  const value = parseMeta.value?.confidence
  return parseMeta.value?.parseMode === 'live-llm' && typeof value === 'number' && value >= 0 && value <= 1
    ? Math.round(value * 100) : undefined
})
function localInputFromSeconds(value: unknown) {
  return typeof value === 'number' && Number.isFinite(value)
    ? localInput(new Date(value * 1000)) : ''
}
function fillSlots(nextKind: Kind, slots: Record<string, any>) {
  if (nextKind === 'leave') {
    course.value = typeof slots.course === 'string' ? slots.course : ''
    reason.value = slots.reason === 'illness' || slots.reason === 'other' ? slots.reason : ''
    exam.value = typeof slots.exam === 'boolean' ? slots.exam : false
    starts.value = localInputFromSeconds(slots.startsAt)
    ends.value = localInputFromSeconds(slots.endsAt)
    return
  }
  if (nextKind === 'space') {
    query.value = typeof slots.query === 'string' ? slots.query : ''
    purpose.value = slots.purpose === 'classroom' || slots.purpose === 'service_window' ? slots.purpose : ''
    preferredVenue.value = typeof slots.preferredVenue === 'string' ? slots.preferredVenue : ''
    starts.value = localInputFromSeconds(slots.startsAt)
    ends.value = localInputFromSeconds(slots.endsAt)
    return
  }
  if (nextKind === 'todo') {
    todoTitle.value = typeof slots.title === 'string' ? slots.title : ''
    starts.value = localInputFromSeconds(slots.startsAt)
    ends.value = localInputFromSeconds(slots.endsAt)
    return
  }
  if (nextKind === 'repair') {
    repairLocation.value = typeof slots.location === 'string' ? slots.location : ''
    repairDescription.value = typeof slots.description === 'string' ? slots.description : ''
    starts.value = localInputFromSeconds(slots.startsAt)
    ends.value = localInputFromSeconds(slots.endsAt)
    return
  }
  courses.value = Array.isArray(slots.courses)
    ? slots.courses.map((item: any) => `${item?.credits ?? ''}, ${item?.score ?? ''}`).join('\n') : ''
  requiredCredits.value = typeof slots.requiredCredits === 'number' ? slots.requiredCredits : ''
  grade.value = typeof slots.grade === 'number' ? slots.grade : ''
  rankPercent.value = typeof slots.rankPercent === 'number' ? slots.rankPercent : ''
  comprehensiveRankPercent.value = typeof slots.comprehensiveRankPercent === 'number'
    ? slots.comprehensiveRankPercent : ''
  exceptionalEvidence.value = slots.exceptionalEvidence === true
  basicConditions.value = slots.basicConditions === true
}

function clearResult() {
  clearProof()
  current.value = undefined
  batch.value = undefined
  batchUnverified.value = false
  selectedBatchIds.value = []
  recognizedText.value = ''
  parseMeta.value = undefined
  parseClarification.value = ''
  parsedMissing.value = []
  incompleteActions.value = []
  missingKind.value = false
  previewFailed.value = false
  formChanged.value = false
  failure.value = ''
}
function changeTab(next: Kind) {
  if (busy.value || (kind.value === next && showForm.value)) return
  clearResult()
  kind.value = next
  utterance.value = ''
  // Optional follow-up times should never inherit an unrelated leave window.
  if (next === 'todo' || next === 'repair') {
    starts.value = ''
    ends.value = ''
  } else if ((next === 'leave' || next === 'space') && !starts.value && !ends.value) resetWindow()
}
function showWorkflow(item: Workflow, preserveParse = false) {
  clearProof()
  if (!preserveParse) {
    clearResult()
    utterance.value = ''
  }
  now.value = epoch()
  current.value = item
  formChanged.value = false
  previewFailed.value = false
  kind.value = item.kind
  fillSlots(item.kind, item.input || {})
  preferredVenue.value = item.kind === 'space' ? (selected.value?.venue || '') : ''
}
async function refresh() {
  if (disposed) return
  const version = ++refreshVersion
  const { data } = await http.get<{ workflows: Workflow[] }>('/api/agent-workflows')
  if (disposed || version !== refreshVersion) return
  const active = current.value
  const visible = batch.value?.actions || (active ? [active] : [])
  workflows.value = data.workflows.filter(row => !visible.some(w => w.id === row.id && row.revision < w.revision))
  const saved = workflows.value.find(row => row.id === active?.id)
  // A same-version list row deliberately omits the preview's private excerpts.
  if (active && saved && (saved.revision > active.revision || (active.state === 'draft' && saved.state === 'expired'))) {
    current.value = saved
  }
}
async function refreshHistory() {
  if (!disposed) emit('changed')
  await refresh().catch(() => { if (!disposed) ElMessage.warning('最近记录暂未刷新，请稍后重新核对') })
}
async function refreshAfterSave(item: Workflow, preserveParse = false) {
  if (disposed) return
  showWorkflow(item, preserveParse)
  workflows.value = workflows.value.filter(row => row.id !== item.id)
  await refreshHistory()
}
function showBatch(item: BatchWorkflow, id = item.batchId, minRevision = 1) {
  if (!id || item.batchId !== id || !Number.isInteger(item.revision) || item.revision < minRevision ||
      !Array.isArray(item.actions) || item.actions.length < 2 || item.actions.length > 3 ||
      new Set(item.actions.map(w => w.id)).size !== item.actions.length ||
      item.actions.some(w => !w.id || (w.batchId && w.batchId !== id) || !w.input || !w.result)) {
    throw new Error('复合草稿不完整或版本已变化，请重新核对。')
  }
  now.value = epoch()
  current.value = undefined
  clearProof()
  batch.value = item
  selectedBatchIds.value = []
  batchUnverified.value = false
}
async function readBatch(id: string, minRevision = 1) {
  if (disposed) return
  const { data } = await http.get<BatchWorkflow>('/api/agent-workflows/batches/' + encodeURIComponent(id))
  if (!disposed) showBatch(data, id, minRevision)
}
const historyRows = computed(() => workflows.value.filter((w, i, rows) =>
  !w.batchId || rows.findIndex(row => row.batchId === w.batchId) === i))
async function openHistory(item: Workflow) {
  if (busy.value) return
  if (!item.batchId) return showWorkflow(item)
  clearResult()
  utterance.value = ''
  busy.value = true
  try {
    await readBatch(item.batchId)
  } catch {
    failure.value = '无法读取这组事项，请从最近记录重新打开。'
  } finally {
    busy.value = false
  }
}
async function reviewBriefing(id: string, type: 'batch' | 'workflow') {
  if (busy.value || disposed) return
  if (formChanged.value) {
    ElMessage.warning('请先处理当前表单的改动，再查看今日事项。')
    return
  }
  busy.value = true
  open.value = true
  clearResult()
  utterance.value = ''
  try {
    if (type === 'batch') await readBatch(id)
    else {
      await refresh()
      if (disposed) return
      const item = workflows.value.find(row => row.id === id && !row.batchId)
      if (!item) throw new Error()
      showWorkflow(item)
    }
  } catch {
    if (!disposed) failure.value = '未找到这项记录，请刷新今日行动卡后再试。'
  } finally {
    busy.value = false
    await nextTick()
    if (!disposed) responseArea.value?.scrollIntoView({ block: 'start' })
  }
}
async function displayParsed(data: ParsedWorkflow, image: boolean) {
  if (image) {
    if (!data.recognizedText?.trim()) throw new Error('未收到识别原文，请重试。')
    recognizedText.value = data.recognizedText
  }
  if (data.status === 'needs_clarification') {
    parseMeta.value = { parseMode: data.parseMode }
    incompleteActions.value = data.actions || []
    missingKind.value = !data.kind
    parseClarification.value = data.clarification || (data.actions?.length
      ? '请补全整句话再解析。这组事项尚未生成草稿。' : '请补充信息后再生成草稿。')
    parsedMissing.value = data.missingFields || []
    if (data.kind) {
      kind.value = data.kind
      fillSlots(data.kind, data.extractedSlots || {})
    }
  } else if ('batchId' in data) {
    showBatch(data)
    await refreshHistory()
  } else if (data.workflow && !data.workflow.batchId) {
    parseMeta.value = { parseMode: data.parseMode, sourceMode: data.sourceMode, confidence: data.confidence }
    await refreshAfterSave(data.workflow, true)
  } else throw new Error('未收到可核对的草稿，请重试。')
}
async function parseInput(input: string | File): Promise<boolean> {
  if (busy.value || disposed) return false
  clearResult()
  open.value = true
  busy.value = true
  utterance.value = typeof input === 'string' ? input.trim() : ''
  try {
    if (typeof input === 'string') {
      if (utterance.value.length < 2 || utterance.value.length > 300) throw new Error('请用 2 至 300 字描述要办理的事务')
    } else {
      if (!['image/png', 'image/jpeg', 'image/webp'].includes(input.type)) throw new Error('仅支持 PNG、JPEG 或 WebP 图片')
      if (input.size <= 0 || input.size > 5 * 1024 * 1024) throw new Error('图片大小须在 1 字节至 5 MiB 之间')
    }
    const { data } = typeof input === 'string'
      ? await http.post<ParsedWorkflow>('/api/agent-workflows/parse', { utterance: utterance.value }, { timeout: 30000 })
      : await http.post<ParsedWorkflow>('/api/agent-workflows/parse-image', input, { timeout: 25000, headers: { 'Content-Type': input.type } })
    if (disposed) return false
    await displayParsed(data, typeof input !== 'string')
    return !disposed
  } catch (e: any) {
    clearResult()
    failure.value = e.response?.data?.error || e.message || '暂时无法解析，请稍后重试。'
    return false
  } finally {
    busy.value = false
    await nextTick()
    if (!disposed) responseArea.value?.scrollIntoView({ block: 'start' })
  }
}
function parseUtterance(text = utterance.value) { return parseInput(text) }
function parseImage(file: File) { return parseInput(file) }

async function updateBatch(undo?: Workflow) {
  const item = batch.value
  if (!item || busy.value || batchUnverified.value || disposed) return
  now.value = epoch()
  const ids = [...selectedBatchIds.value]
  if (undo) {
    if (undo.state !== 'submitted' || !item.actions.includes(undo)) return
  } else if (!ids.length || ids.some(id => !item.actions.some(w => w.id === id && selectable(w)))) {
    selectedBatchIds.value = []
    return
  }
  busy.value = true
  failure.value = ''
  let minRevision = item.revision
  try {
    if (undo) {
      const { data } = await http.post<Workflow>('/api/agent-workflows/undo', { id: undo.id, expectedRevision: undo.revision })
      if (disposed) return
      if (data.id !== undo.id || data.state !== 'withdrawn' || data.revision <= undo.revision) throw new Error('请核对撤回结果')
      item.actions[item.actions.indexOf(undo)] = data
      if (data.reminderReverted === false) ElMessage.warning('事项已撤回，原提醒已处理，未作更改。')
      minRevision++
      await readBatch(item.batchId, minRevision)
    } else {
      const { data } = await http.post<BatchWorkflow>(`/api/agent-workflows/batches/${item.batchId}/confirm`, {
        expectedRevision: item.revision, selectedIds: ids,
      })
      if (disposed) return
      minRevision++
      showBatch({ ...data, parseMode: data.parseMode || item.parseMode }, item.batchId, minRevision)
      ElMessage.success('已确认所选 ' + ids.length + ' 项')
    }
  } catch (e: any) {
    if (disposed) return
    selectedBatchIds.value = []
    batchUnverified.value = true
    failure.value = e.response?.data?.error || '尚未核实本次操作的结果，请核对最新记录。'
    // A lost response can mean the write succeeded. Only read back, never retry a write.
    try { await readBatch(item.batchId, minRevision) }
    catch { failure.value += ' 暂时无法核对，请从最近记录重新打开。' }
  } finally {
    await refreshHistory()
    busy.value = false
  }
}
function runExample(example: string) {
  void parseUtterance(example)
}
async function preview(candidate?: Candidate) {
  if (busy.value || disposed || !showForm.value) return
  const draft = current.value
  if (candidate && (!draft || !editableDraft(draft, epoch()) || draft.kind !== 'space' ||
      !draft.result.candidates?.includes(candidate) || candidate.resourceKey === selected.value?.resourceKey)) return
  if (!candidate) clearResult()
  busy.value = true
  try {
    const body = candidate ? { ...draft!.input, preferredVenue: candidate.venue } : payload()
    const { data } = await http.post<Workflow>('/api/agent-workflows', body)
    await refreshAfterSave(data)
    if (!disposed) ElMessage.success('草稿已生成，请核对内容和作用范围后确认')
  } catch (e: any) {
    previewFailed.value = true
    failure.value = e.response?.data?.error || e.message || '无法生成草稿'
  } finally { busy.value = false }
}
async function transition(action: 'confirm' | 'undo') {
  const item = current.value
  now.value = epoch()
  if (!item || item.batchId || busy.value || disposed || (action === 'confirm' ? !canConfirm.value || formChanged.value : !canUndo.value)) return
  busy.value = true
  failure.value = ''
  try {
    const { data } = await http.post<Workflow>(`/api/agent-workflows/${action}`, { id: item.id, expectedRevision: item.revision })
    await refreshAfterSave(data, true)
    if (disposed) return
    if (action === 'undo' && data.reminderReverted === false) ElMessage.warning('事项已撤回，原提醒已处理，未作更改。')
    else ElMessage.success(action === 'confirm' ? '已确认并保存个人提醒' : '已撤回这项事务及其个人提醒')
  } catch (e: any) {
    failure.value = e.response?.data?.error || '尚未核实本次操作的结果，请核对最新记录。'
    await refreshHistory()
    if (current.value?.revision === item.revision) current.value = undefined
  } finally { busy.value = false }
}
function openMap(item: Workflow) {
  const path = mapPathFor(item)
  if (!busy.value && path) void router.push(path)
}
onMounted(() => {
  resetWindow()
  refresh().catch(() => {})
})
onBeforeUnmount(() => { disposed = true; refreshVersion++; clearProof() })
defineExpose({ parseUtterance, parseImage, reviewBriefing, busy })
</script>

<template>
  <section class="agent-workflow-panel" aria-label="多工具校园事务闭环">
    <button class="workflow-toggle" type="button" :aria-expanded="open" @click="open = !open; clearProof()">
      <span><b>校园办事</b><small>请假、待办、报修跟进、空间路线与学业自检</small></span>
      <span>{{ open ? '收起' : '打开' }}</span>
    </button>
    <div v-if="open" class="workflow-body">
      <form class="workflow-nlg" @submit.prevent="parseUtterance()">
        <label for="workflow-utterance"><b>一句话自然语言办事务</b></label>
        <textarea id="workflow-utterance" v-model="utterance" :disabled="busy" maxlength="300" rows="2" @input="clearResult()"
          placeholder="例如：明天下午两点到四点高数课发烧，请病假并核对冲突" />
        <div class="workflow-examples" aria-label="一句话示例">
          <button v-for="example in examples" :key="example" type="button" :disabled="busy" @click="runExample(example)">
            {{ example }}
          </button>
        </div>
        <div class="workflow-nlg-actions">
          <small>每次可写 1 至 3 项，用“并”“然后”分开。缺少信息时会先请你补充。文字解析可能使用云端模型，请勿填写敏感信息。</small>
          <button class="workflow-primary" type="submit" :disabled="busy || utterance.trim().length < 2">
            {{ busy ? '正在解析并核对…' : '解析为受控草稿' }}
          </button>
        </div>
      </form>
      <div ref="responseArea" class="workflow-response">
        <p v-if="failure" role="alert" class="workflow-warning">{{ failure }}</p>
        <article v-if="recognizedText" class="workflow-result workflow-ocr" aria-live="polite">
          <details open><summary>核对图片识别原文</summary><blockquote>{{ recognizedText }}</blockquote></details>
          <small>请对照原图检查时间、地点和事项。如有误，请修改后重新生成。原文仅在本次预览中显示。</small>
        </article>
        <article v-if="parseClarification" class="workflow-result workflow-clarification" aria-live="polite">
          <header><b>还需要补充信息</b><span>{{ parseModeLabel(parseMeta?.parseMode) }}</span></header>
          <p>{{ parseClarification }}</p>
          <ul v-if="parsedMissing.length" class="workflow-missing">
            <li v-for="field in parsedMissing" :key="field">{{ fieldLabels[field] || field }}</li>
          </ul>
          <ol v-if="incompleteActions.length" class="workflow-trace">
            <li v-for="(action, i) in incompleteActions" :key="i">
              <b>{{ action.kind ? kindLabels[action.kind] : '待明确事项' }}</b>
              {{ action.status === 'ready' ? '信息齐全，等待补全其他事项' : action.clarification || '请补充信息' }}
              <ul v-if="action.missingFields?.length" class="workflow-missing">
                <li v-for="field in action.missingFields" :key="field">{{ fieldLabels[field] || field }}</li>
              </ul>
            </li>
          </ol>
        </article>
        <section v-for="{ item, guard, matched } in guards" :key="item.id" class="workflow-policy-guard"
          :class="{ 'proof-required': matched && guard.needsProof }" aria-label="校规前置合规体检">
          <header><b>校规前置合规体检</b><small>{{ item.title }}</small></header>
          <template v-if="matched">
            <p v-if="guard.needsProof" class="proof-note">{{ guard.proofReason || '请核对条款要求的证明材料。' }}</p>
            <div v-for="clause in guard.clauses" :key="clause.clauseId" class="guard-clause">
              <strong>{{ clause.title }} · {{ clause.article }}</strong> <code>{{ clause.clauseId }}</code>
              <blockquote>{{ clause.snippet }}</blockquote>
            </div>
            <div v-if="guard.needsProof" class="proof-review">
              <small>先遮挡个人信息。图片仅发至校内 OCR 服务核对，不保存、不自动提交。</small>
              <button type="button" :disabled="busy" @click="pickProof">拍照上传证明</button>
              <input type="file" capture="environment" hidden accept="image/png,image/jpeg,image/webp"
                :disabled="busy" @change="readProof($event, item)" />
              <button type="button" :disabled="busy" @click="pickProof">选择证明图片</button>
              <input type="file" hidden accept="image/png,image/jpeg,image/webp"
                :disabled="busy" @change="readProof($event, item)" />
              <div v-if="proof?.id === item.id" role="status">
                <p v-if="proof.pending">正在识别证明…</p>
                <p v-else-if="proof.error">{{ proof.error }}</p>
                <template v-else><b>核对证明原文</b><blockquote><span>{{ proof.text }}</span></blockquote></template>
                <button type="button" @click="clearProof">{{ proof.pending ? '取消识别' : '清除预览' }}</button>
              </div>
            </div>
          </template>
          <p v-else-if="guard.status === 'no_match'">未命中适用条款。请向学校核实材料要求。</p>
          <p v-else>条款校验暂不可用。你可以继续核对草稿，办理前请查阅最新规定。</p>
        </section>
      </div>
      <article v-if="batch" class="workflow-result workflow-batch" aria-live="polite">
        <header><b>{{ batch.actions.length }} 项校园事务</b><span>{{ stateLabels[batch.state] || batch.state }} · v{{ batch.revision }} {{ parseModeLabel(batch.parseMode) }}</span></header>
        <p class="workflow-boundary">只确认本次勾选的事项。任一项冲突时，本次勾选的事项都不会保存。报修仅创建个人跟进提醒，不会向物业派单。</p>
        <section v-for="item in batch.actions" :key="item.id" class="workflow-batch-item">
          <label>
            <input v-model="selectedBatchIds" type="checkbox" :value="item.id" :disabled="busy || !selectable(item)" />
            <span><b>{{ item.title }}</b><small>{{ kindLabels[item.kind] }} · {{ stateLabel(item) }}</small></span>
          </label>
          <span>{{ actionDetails(item) }}</span>
          <small v-if="item.kind === 'eligibility'">学分 {{ item.result.calculatedCredits }} · 平均绩点 {{ item.result.gpa }} · {{ item.result.eligibleForApplication ? '可准备申请材料，仍须学校审核' : '当前存在缺口' }}</small>
          <small>{{ boundary(item) }}</small>
          <small v-if="draftIssue(item)" class="workflow-warning">{{ draftIssue(item) }}</small>
          <details>
            <summary>{{ sourceModeLabel(item) }} · 查看核对依据</summary>
            <ul><li v-for="step in item.trace" :key="step.tool">{{ step.summary }}</li></ul>
            <ul v-if="localRules(item).length"><li v-for="rule in localRules(item)" :key="rule.clauseId"><b>{{ rule.clauseId }} · {{ rule.article }}</b> {{ rule.text }}</li></ul>
          </details>
          <details v-if="item.result.liveAiCitations?.length">
            <summary>我的资料 · 本次预览摘录，仅供参考</summary>
            <ul><li v-for="ref in item.result.liveAiCitations" :key="ref.clauseId">{{ ref.heading }} · {{ ref.text }}</li></ul>
          </details>
          <button v-if="mapPathFor(item)" type="button" :disabled="busy" @click="openMap(item)">在 3D 地图查看路线</button>
          <button v-if="item.state === 'submitted'" type="button" :disabled="busy || batchUnverified" @click="updateBatch(item)">撤回此项</button>
        </section>
        <button v-if="batch.actions.some(item => item.state === 'draft')" class="workflow-primary" type="button"
          :disabled="busy || batchUnverified || !selectedBatchIds.length" @click="updateBatch()">一键确认所选事项（{{ selectedBatchIds.length }}）</button>
      </article>
      <small v-if="!showForm">如需改为单项办理，请选择下方表单。</small>
      <div class="workflow-tabs" role="tablist" aria-label="选择单项表单">
        <button type="button" role="tab" :disabled="busy" :aria-selected="showForm && kind === 'leave'" @click="changeTab('leave')">A 请假 / 缓考</button>
        <button type="button" role="tab" :disabled="busy" :aria-selected="showForm && kind === 'space'" @click="changeTab('space')">B 空间与预约</button>
        <button type="button" role="tab" :disabled="busy" :aria-selected="showForm && kind === 'eligibility'" @click="changeTab('eligibility')">C 学业 / 资助</button>
        <button type="button" role="tab" :disabled="busy" :aria-selected="showForm && kind === 'todo'" @click="changeTab('todo')">D 待办</button>
        <button type="button" role="tab" :disabled="busy" :aria-selected="showForm && kind === 'repair'" @click="changeTab('repair')">E 报修跟进</button>
      </div>
      <fieldset v-if="showForm" :disabled="busy" @input="formChanged = !!current">
      <div v-if="kind === 'leave'" class="workflow-form">
        <label>课程<input v-model="course" maxlength="100" /></label>
        <label>原因<select v-model="reason"><option value="">请选择</option><option value="illness">病假 / 因病缓考</option><option value="other">其他特殊情况</option></select></label>
        <label>开始<input v-model="starts" type="datetime-local" /></label>
        <label>结束<input v-model="ends" type="datetime-local" /></label>
        <label class="workflow-check"><input v-model="exam" type="checkbox" />这是期末考试缓考，不是普通请假</label>
      </div>
      <div v-else-if="kind === 'space'" class="workflow-form" :inert="busy">
        <label class="wide">自然语言需求<input v-model="query" maxlength="200" placeholder="例如：找空闲教室，或找办事窗口" /></label>
        <label>类型<select v-model="purpose"><option value="">从文字识别</option><option value="classroom">空闲教室初筛</option><option value="service_window">办事窗口演示目录</option></select></label>
        <label>优先地点<select v-model="preferredVenue"><option value="">不指定</option><option>体育馆</option><option>田径场</option><option>图书馆总馆</option><option>图书馆东馆</option><option>讲堂群</option><option>南教楼</option></select></label>
        <label>开始<input v-model="starts" type="datetime-local" /></label>
        <label>结束<input v-model="ends" type="datetime-local" /></label>
      </div>
      <div v-else-if="kind === 'eligibility'" class="workflow-form">
        <label class="wide">课程（每行“学分,成绩”）<textarea v-model="courses" rows="4" /></label>
        <label>培养方案要求学分<input v-model.number="requiredCredits" type="number" min="1" max="300" /></label>
        <label>当前年级<input v-model.number="grade" type="number" min="1" max="8" /></label>
        <label>学习成绩排名 %<input v-model.number="rankPercent" type="number" min="0.01" max="100" /></label>
        <label>综合考评排名 %<input v-model.number="comprehensiveRankPercent" type="number" min="0.01" max="100" /></label>
        <label class="workflow-check"><input v-model="exceptionalEvidence" type="checkbox" />已具备可审核的突出表现证明</label>
        <label class="workflow-check"><input v-model="basicConditions" type="checkbox" />本人声明满足基本条件</label>
      </div>
      <div v-else-if="kind === 'todo'" class="workflow-form">
        <label class="wide">待办标题<input v-model="todoTitle" maxlength="140" placeholder="例如：补交竞赛报销材料" /></label>
        <label>提醒开始<input v-model="starts" type="datetime-local" /></label>
        <label>提醒结束<input v-model="ends" type="datetime-local" /></label>
      </div>
      <div v-else class="workflow-form">
        <label>报修地点<input v-model="repairLocation" maxlength="120" placeholder="例如：南教楼" /></label>
        <label class="wide">故障描述<textarea v-model="repairDescription" maxlength="180" rows="3" placeholder="例如：空调无法启动" /></label>
        <label>跟进开始<input v-model="starts" type="datetime-local" /></label>
        <label>跟进结束<input v-model="ends" type="datetime-local" /></label>
      </div>
      <p class="workflow-boundary">生成预览会保存草稿。确认只在 CampusMind 内保存个人提醒或占用本地时段，不代表学校审批、正式预约、物业派单或最终获奖资格。</p>
      <button class="workflow-primary" type="button" :disabled="busy" @click="preview()">{{ busy ? '正在核对…' : '生成预览与工具轨迹' }}</button>
      </fieldset>
      <article v-if="current" :key="current.id" class="workflow-result" aria-live="polite">
        <header><b>{{ current.title }}</b><span>{{ stateLabel(current) }} · v{{ current.revision }}</span></header>
        <p class="workflow-parse-meta">
          <template v-if="parseMeta">{{ parseModeLabel(parseMeta.parseMode) }} · </template>{{ sourceModeLabel(current) }}
          <template v-if="modelConfidence !== undefined"> · 模型自报置信度 {{ modelConfidence }}%</template>
        </p>
        <p>{{ actionDetails(current) }}</p>
        <p v-if="previewFailed" class="workflow-warning">新预览未生成，以下仍是原记录。请重试或从最近记录中重新打开草稿。</p>
        <p v-else-if="formChanged && current.state === 'draft'" class="workflow-warning">表单已改动，请重新生成预览后再确认。</p>
        <ol class="workflow-trace"><li v-for="item in current.trace" :key="item.tool"><b>{{ item.tool }}</b> {{ item.summary }}</li></ol>
        <p v-if="draftIssue(current)" class="workflow-warning">{{ draftIssue(current) }}</p>
        <section v-if="current.kind === 'space'">
          <h4>候选地点</h4>
          <button v-for="item in current.result.candidates" :key="item.resourceKey" type="button" class="workflow-candidate"
            :aria-pressed="selected?.resourceKey === item.resourceKey" :disabled="busy || !canEdit || selected?.resourceKey === item.resourceKey"
            @click="preview(item)">
            <b>{{ item.label }}</b><small>{{ item.venuePick }} · {{ item.route?.from }} → {{ item.route?.to }}</small>
          </button>
          <template v-if="selected">
            <p v-if="current.input.preferredVenue && current.input.preferredVenue !== selected.venue" class="workflow-warning">优先地点 {{ current.input.preferredVenue }} 未通过初筛，请核对实际地点。</p>
            <p>已选 {{ selected.label }} · {{ new Date(selected.startsAt * 1000).toLocaleString() }} 至 {{ new Date(selected.endsAt * 1000).toLocaleString() }}</p>
            <p>{{ selected.boundary }}</p>
          </template>
          <p v-else class="workflow-warning">当前记录的地点或时段信息不一致，请重新生成预览。</p>
        </section>
        <section v-if="current.kind === 'eligibility'">
          <p>核算学分 {{ current.result.calculatedCredits }}，平均绩点 {{ current.result.gpa }}，初筛结果：{{ current.result.eligibleForApplication ? '可准备申请材料，仍须学校审核' : '当前存在缺口' }}</p>
          <ul><li v-for="item in current.result.checklist" :key="item.id"><b>{{ item.label }}：{{ item.status }}</b> {{ item.detail }}</li></ul>
        </section>
        <details v-if="rules.length"><summary>查看 {{ rules.length }} 条制度依据</summary><ul><li v-for="item in rules" :key="item.clauseId"><b>{{ item.clauseId }} · {{ item.article }}</b> {{ item.text }}</li></ul></details>
        <details v-if="liveReferences.length">
          <summary>我的资料 · {{ liveReferences.length }} 条实时摘录，仅供参考</summary>
          <p>摘录仅在本次预览中显示，不参与规则判定。</p>
          <ul><li v-for="item in liveReferences" :key="item.clauseId"><b>{{ item.heading }} · {{ item.article }}</b> {{ item.text }}</li></ul>
        </details>
        <p class="workflow-boundary">{{ boundary(current) }}</p>
        <div class="workflow-actions">
          <button v-if="canConfirm" type="button" :disabled="busy || formChanged" @click="transition('confirm')">{{ selected ? '确认并保存到个人日程 · ' + selected.venue : '确认并保存个人提醒' }}</button>
          <button v-if="canUndo" type="button" :disabled="busy" @click="transition('undo')">一键撤回</button>
          <button v-if="mapPathFor(current)" type="button" :disabled="busy" @click="openMap(current)">在 3D 地图查看路线</button>
        </div>
      </article>
      <details v-if="historyRows.length" class="workflow-history"><summary>最近 {{ historyRows.length }} 条记录</summary>
        <button v-for="item in historyRows" :key="item.batchId || item.id" type="button" :disabled="busy" @click="openHistory(item)">
          <b>{{ item.title }}{{ item.kind === 'space' ? ' · ' + item.venue : '' }}</b><span>{{ item.batchId ? '查看整组' : stateLabel(item) + ' · v' + item.revision }}</span>
        </button>
      </details>
    </div>
  </section>
</template>

<style scoped>
.agent-workflow-panel{margin:10px 0;border:1px solid var(--el-border-color);border-radius:14px;background:var(--el-bg-color)}
.workflow-toggle{width:100%;min-height:52px;border:0;background:transparent;color:inherit;display:flex;align-items:center;justify-content:space-between;padding:9px 14px;text-align:left;cursor:pointer}
.workflow-toggle span:first-child{display:grid;gap:2px}.workflow-toggle small{color:var(--el-text-color-secondary)}
.workflow-body{padding:4px 14px 14px;border-top:1px solid var(--el-border-color-lighter)}
.workflow-nlg{display:grid;gap:8px;padding:12px 0 4px}.workflow-nlg textarea{width:100%;box-sizing:border-box;border:1px solid var(--el-border-color);border-radius:10px;background:var(--el-fill-color-blank);color:inherit;padding:10px;font:inherit;resize:vertical}
.workflow-nlg-actions{display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap}.workflow-nlg-actions small{flex:1 1 260px;color:var(--el-text-color-secondary);line-height:1.55}.workflow-nlg-actions .workflow-primary{margin:0}
.workflow-examples{display:flex;gap:6px;overflow:auto;padding-bottom:2px}.workflow-examples button{flex:0 0 auto;max-width:320px;min-height:44px;border:1px solid var(--el-border-color-lighter);border-radius:999px;background:var(--el-fill-color-lighter);color:inherit;padding:7px 11px;text-align:left;cursor:pointer}
.workflow-tabs{display:flex;gap:6px;overflow:auto;padding:9px 0}.workflow-tabs button,.workflow-actions button,.workflow-primary,.workflow-candidate{min-height:44px;border:1px solid var(--el-border-color);border-radius:9px;background:var(--el-fill-color-blank);color:inherit;padding:8px 12px;cursor:pointer}
.workflow-tabs button[aria-selected=true]{border-color:var(--el-color-primary);color:var(--el-color-primary);font-weight:700}
.workflow-body button:disabled{cursor:default}.workflow-result{overflow-wrap:anywhere}
.workflow-form{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:9px}.workflow-form label{display:grid;gap:4px;font-size:13px}.workflow-form label.wide{grid-column:1/-1}.workflow-form input,.workflow-form select,.workflow-form textarea{width:100%;box-sizing:border-box;border:1px solid var(--el-border-color);border-radius:8px;background:var(--el-fill-color-blank);color:inherit;padding:8px;font:inherit}.workflow-check{display:flex!important;align-items:center;gap:7px}.workflow-check input{width:auto}.workflow-primary{margin-top:10px;background:var(--el-color-primary);border-color:var(--el-color-primary);color:white}.workflow-boundary{font-size:12px;color:var(--el-text-color-secondary);line-height:1.55}.workflow-result{margin-top:12px;border-top:1px solid var(--el-border-color-lighter);padding-top:10px}.workflow-result header{display:flex;justify-content:space-between;gap:8px}.workflow-trace{padding-left:20px}.workflow-warning{padding:9px;border-radius:8px;background:var(--el-color-warning-light-9);color:var(--el-color-warning-dark-2)}.workflow-parse-meta{font-size:12px;color:var(--el-text-color-secondary)}.workflow-clarification{border-color:var(--el-color-primary-light-7)}.workflow-missing{display:flex;gap:6px;flex-wrap:wrap;padding:0;list-style:none}.workflow-missing li{padding:4px 8px;border-radius:999px;background:var(--el-color-warning-light-9);color:var(--el-color-warning-dark-2);font-size:12px}.workflow-candidate{display:grid;width:100%;text-align:left;margin:5px 0}.workflow-candidate[aria-pressed=true]{border-color:var(--el-color-primary);box-shadow:0 0 0 2px color-mix(in srgb,var(--el-color-primary) 18%,transparent)}.workflow-actions{display:flex;flex-wrap:wrap;gap:7px;margin-top:9px}.workflow-history{margin-top:10px}.workflow-history button{display:flex;justify-content:space-between;width:100%;min-height:44px;border:0;background:transparent;color:inherit;text-align:left;cursor:pointer}
.workflow-body fieldset{border:0;min-width:0;margin:0;padding:0}
.workflow-response{scroll-margin-top:48px;overflow-wrap:anywhere}
.workflow-batch{display:grid;gap:10px}
.workflow-batch-item{display:grid;min-width:0;gap:6px;border:1px solid var(--el-border-color);border-radius:10px;padding:10px}
.workflow-batch-item:has(:checked){border-color:var(--el-color-primary);background:var(--el-color-primary-light-9)}
.workflow-batch-item label{display:flex;align-items:center;gap:10px;min-height:44px;cursor:pointer}
.workflow-batch-item input{flex:none;width:18px;height:18px;accent-color:var(--el-color-primary)}
.workflow-batch-item span{display:grid;gap:3px}
.workflow-batch-item small,.workflow-ocr small{line-height:1.55}
.workflow-batch-item button{min-height:44px;border:1px solid var(--el-border-color);border-radius:8px;background:var(--el-fill-color-blank);color:inherit;cursor:pointer}
.workflow-batch-item summary,.workflow-ocr summary{cursor:pointer;padding:6px 0;color:var(--el-color-primary)}
.workflow-batch-item ul{padding-left:20px}
.workflow-body button:disabled{opacity:.65}
.workflow-result header,.workflow-history button{flex-wrap:wrap;overflow-wrap:anywhere}
.workflow-ocr blockquote{margin:8px 0;padding:10px;border-radius:8px;background:var(--el-fill-color-light);white-space:pre-wrap}
.workflow-policy-guard{margin-top:12px;padding:12px 14px;border:1px solid var(--el-color-primary-light-7);border-radius:12px;background:var(--el-color-primary-light-9)}
.workflow-policy-guard.proof-required{background:var(--el-color-warning-light-9);border-color:var(--el-color-warning-light-5)}
.workflow-policy-guard header{display:flex;flex-wrap:wrap;justify-content:space-between;align-items:baseline;gap:4px 12px}
.workflow-policy-guard p{margin:8px 0 0}
.workflow-policy-guard .proof-note{font-weight:600;color:var(--el-color-warning-dark-2)}
.guard-clause{font-size:13px;margin-top:10px}
.guard-clause strong,.guard-clause code{color:var(--el-color-primary-dark-2)}
.workflow-policy-guard blockquote{margin:5px 0 0;border-left:3px solid var(--el-color-primary-light-5);padding-left:10px;line-height:1.65;white-space:pre-wrap}
.proof-review{display:flex;flex-wrap:wrap;gap:6px 10px;align-items:center;margin-top:10px}
.proof-review small,.proof-review div{flex-basis:100%;min-width:0;line-height:1.6}
.proof-review button{box-sizing:border-box;display:inline-flex;align-items:center;min-height:44px;font:inherit;font-size:13px;color:var(--el-color-primary-dark-2);border:1px solid var(--el-border-color);background:var(--surface,var(--el-bg-color));border-radius:8px;padding:5px 10px;cursor:pointer}
@media(max-width:640px){.workflow-form{grid-template-columns:1fr}.workflow-form label.wide{grid-column:auto}}
</style>
