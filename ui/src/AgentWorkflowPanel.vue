<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { http } from './http'

type Kind = 'leave' | 'space' | 'eligibility'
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
type Workflow = {
  id: string
  kind: Kind
  state: string
  revision: number
  title: string
  input: Record<string, any>
  venue: string
  resourceKey: string
  startsAt: number
  endsAt: number
  result: Record<string, any> & { candidates?: Candidate[]; selected?: Candidate; liveAiCitations?: Citation[] }
  citations: Citation[]
  trace: Array<Record<string, any>>
  sourceMode?: 'live-ai' | 'deterministic-fallback'
  expires: number
  reminderReverted?: boolean
}
type ParsedWorkflow = {
  parseMode: ParseMode
  status: 'draft' | 'needs_clarification'
  kind?: Kind
  extractedSlots: Record<string, any>
  missingFields: string[]
  confidence: number
  clarification?: string
  workflow?: Workflow
  sourceMode?: 'live-ai' | 'deterministic-fallback'
}
type ParseMeta = { parseMode: ParseMode; sourceMode?: 'live-ai' | 'deterministic-fallback'; confidence: number }

const router = useRouter()
const open = ref(false)
const busy = ref(false)
const kind = ref<Kind>('leave')
const utterance = ref('')
const examples = [
  '明天下午两点高数课发烧想去医院，帮我查下冲突并起草病假申请',
  '帮我找明天上午南教楼附近能自习的空闲教室并规划 3D 路线',
  '我大二修了 22 学分（高数 3 学分 92 分、线代 2 学分 88 分），专业排名 8%、综测 9%，帮我核对国奖申请资格',
]
const parseMeta = ref<ParseMeta>()
const parseClarification = ref('')
const parsedMissing = ref<string[]>([])
const workflows = ref<Workflow[]>([])
const current = ref<Workflow>()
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
const previewFailed = ref(false)
let refreshVersion = 0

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
const selected = computed(() => {
  const w = current.value
  if (w?.kind !== 'space' || w.input?.kind !== 'space') return
  const choice = w.result.selected
  if (!choice?.venue || !choice.resourceKey || choice.venue !== w.venue || choice.resourceKey !== w.resourceKey ||
      choice.startsAt !== w.input.startsAt || choice.endsAt !== w.input.endsAt ||
      w.startsAt !== choice.startsAt || w.endsAt !== choice.endsAt || choice.route?.to !== choice.venue) return
  const candidate = w.result.candidates?.find(x => x.resourceKey === choice.resourceKey)
  if (candidate?.venue !== choice.venue || candidate.mapPath !== choice.mapPath ||
      candidate.route?.from !== choice.route.from || candidate.route?.to !== choice.venue) return
  return choice
})
const mapPath = computed(() => {
  const choice = selected.value
  if (!choice || typeof choice.mapPath !== 'string' || !choice.mapPath.startsWith('/map?')) return
  const { query } = router.resolve(choice.mapPath)
  if (query.view === '3d' && query.from === choice.route.from && query.dest === choice.venue &&
      (query.venue === undefined || query.venue === choice.venue)) return choice.mapPath
})
const rules = computed(() => current.value?.citations.filter(c =>
  c.sourceMode !== 'live-ai' && !c.clauseId.startsWith('live-')) || [])
const liveReferences = computed(() => current.value?.result.liveAiCitations || [])
function editableDraft(w: Workflow) {
  return w.state === 'draft' && w.expires >= Math.floor(Date.now() / 1000) &&
    w.result.confirmationBlocked === false && (w.kind !== 'space' || !!selected.value)
}
const canEdit = computed(() => current.value && editableDraft(current.value))
const canConfirm = computed(() => canEdit.value && !previewFailed.value)
const canUndo = computed(() => current.value?.state === 'submitted')
const fieldLabels: Record<string, string> = {
  kind: '办理类型', course: '课程名称', startsAt: '开始时间', endsAt: '结束时间',
  reason: '请假原因', exam: '是否期末考试缓考', query: '具体空间需求',
  courses: '课程学分与成绩', requiredCredits: '培养方案要求学分',
  grade: '当前年级', rankPercent: '学习成绩排名百分比',
  comprehensiveRankPercent: '综合考评排名百分比',
  exceptionalEvidence: '突出表现证明', basicConditions: '基本条件',
}
function parseModeLabel(mode?: ParseMode) {
  return mode === 'live-llm' ? '大模型解析' : '本地兜底解析'
}
function sourceModeLabel(mode?: string) {
  return mode === 'live-ai' ? '生成时检索过我的资料' : '本地制度依据'
}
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

function changeTab(next: Kind) {
  if (busy.value || kind.value === next) return
  kind.value = next
  current.value = undefined
  parseMeta.value = undefined
  parseClarification.value = ''
  parsedMissing.value = []
}
function showWorkflow(item: Workflow, preserveParse = false) {
  current.value = item
  previewFailed.value = false
  kind.value = item.kind
  if (!preserveParse) {
    parseMeta.value = undefined
    parseClarification.value = ''
    parsedMissing.value = []
  }
  fillSlots(item.kind, item.input || {})
  // A history row owns its confirmed resource. Never retain the previous row's venue.
  preferredVenue.value = item.kind === 'space' ? (selected.value?.venue || '') : ''
}
async function refresh() {
  const version = ++refreshVersion
  const { data } = await http.get<{ workflows: Workflow[] }>('/api/agent-workflows')
  if (version !== refreshVersion) return
  const active = current.value
  workflows.value = data.workflows.filter(row => row.id !== active?.id || row.revision >= active.revision)
  const saved = workflows.value.find(row => row.id === active?.id)
  // A same-version list row deliberately omits the preview's private excerpts.
  if (active && saved && (saved.revision > active.revision || (active.state === 'draft' && saved.state === 'expired'))) {
    current.value = saved
  }
}
async function refreshAfterSave(item: Workflow, preserveParse = false) {
  showWorkflow(item, preserveParse)
  workflows.value = workflows.value.filter(row => row.id !== item.id)
  await refresh().catch(() => ElMessage.warning('操作已保存，最近记录暂未刷新'))
}
async function parseUtterance(text = utterance.value): Promise<boolean> {
  const value = text.trim()
  if (busy.value) return false
  if (value.length < 2 || value.length > 300) {
    ElMessage.warning('请用 2 至 300 字描述要办理的事务')
    return false
  }
  open.value = true
  utterance.value = value
  busy.value = true
  previewFailed.value = false
  try {
    const { data } = await http.post<ParsedWorkflow>('/api/agent-workflows/parse', { utterance: value })
    const next = data.kind || kind.value
    kind.value = next
    fillSlots(next, data.extractedSlots || {})
    parseMeta.value = {
      parseMode: data.parseMode,
      sourceMode: data.sourceMode,
      confidence: data.confidence,
    }
    parseClarification.value = data.clarification || ''
    parsedMissing.value = data.missingFields || []
    if (data.status === 'draft' && data.workflow) {
      await refreshAfterSave(data.workflow, true)
      ElMessage.success('已生成受控草稿，请核对参数、依据和工具轨迹后确认')
    } else {
      current.value = undefined
      ElMessage.info('信息还不完整，已填入识别到的字段，请补充后再生成草稿')
    }
    return true
  } catch (e: any) {
    previewFailed.value = true
    ElMessage.error(e.response?.data?.error || e.message || '自然语言解析暂不可用')
    return false
  } finally {
    busy.value = false
  }
}
function runExample(example: string) {
  void parseUtterance(example)
}
async function preview(candidate?: Candidate) {
  if (busy.value) return
  const draft = current.value
  if (candidate && (!draft || !editableDraft(draft) || draft.kind !== 'space' ||
      !draft.result.candidates?.includes(candidate) || candidate.resourceKey === selected.value?.resourceKey)) return
  busy.value = true
  try {
    const body = candidate ? { ...draft!.input, preferredVenue: candidate.venue } : payload()
    const { data } = await http.post<Workflow>('/api/agent-workflows', body)
    parseMeta.value = undefined
    parseClarification.value = ''
    parsedMissing.value = []
    await refreshAfterSave(data)
    ElMessage.success('草稿已生成，请核对依据、参数和边界后确认')
  } catch (e: any) {
    previewFailed.value = true
    ElMessage.error(e.response?.data?.error || e.message || '无法生成草稿')
  } finally { busy.value = false }
}
async function transition(action: 'confirm' | 'undo') {
  const item = current.value
  if (!item || busy.value || (action === 'confirm' ? !canConfirm.value || !editableDraft(item) : !canUndo.value)) return
  busy.value = true
  try {
    const { data } = await http.post(`/api/agent-workflows/${action}`, { id: item.id, expectedRevision: item.revision })
    await refreshAfterSave(data)
    ElMessage.success(action === 'confirm' ? '已确认并保存个人提醒' : '已撤回该工作流的本地副作用')
  } catch (e: any) {
    ElMessage.error(e.response?.data?.error || e.message || '操作未完成')
    await refresh().catch(() => {})
  } finally { busy.value = false }
}
function openMap() {
  if (!busy.value && mapPath.value) void router.push(mapPath.value)
}
onMounted(() => {
  resetWindow()
  refresh().catch(() => {})
})
defineExpose({ parseUtterance })
</script>

<template>
  <section class="agent-workflow-panel" aria-label="多工具校园事务闭环">
    <button class="workflow-toggle" type="button" :aria-expanded="open" @click="open = !open">
      <span><b>多工具事务闭环</b><small>请假/缓考、空间路线、学业资助自检</small></span>
      <span>{{ open ? '收起' : '打开' }}</span>
    </button>
    <div v-if="open" class="workflow-body">
      <form class="workflow-nlg" @submit.prevent="parseUtterance()">
        <label for="workflow-utterance"><b>一句话自然语言办事务</b></label>
        <textarea id="workflow-utterance" v-model="utterance" maxlength="300" rows="2"
          placeholder="例如：明天下午两点到四点高数课发烧，请病假并核对冲突" />
        <div class="workflow-examples" aria-label="一句话示例">
          <button v-for="example in examples" :key="example" type="button" :disabled="busy" @click="runExample(example)">
            {{ example }}
          </button>
        </div>
        <div class="workflow-nlg-actions">
          <small>云端模型仅抽取槽位；完整参数还会通过白名单、时间窗和数值边界校验。缺参时先追问，不生成草稿。</small>
          <button class="workflow-primary" type="submit" :disabled="busy || utterance.trim().length < 2">
            {{ busy ? '正在解析并核对…' : '解析为受控草稿' }}
          </button>
        </div>
      </form>
      <div class="workflow-tabs" role="tablist" aria-label="选择闭环">
        <button type="button" role="tab" :disabled="busy" :aria-selected="kind === 'leave'" @click="changeTab('leave')">A 请假 / 缓考</button>
        <button type="button" role="tab" :disabled="busy" :aria-selected="kind === 'space'" @click="changeTab('space')">B 空间与预约</button>
        <button type="button" role="tab" :disabled="busy" :aria-selected="kind === 'eligibility'" @click="changeTab('eligibility')">C 学业 / 资助</button>
      </div>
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
      <div v-else class="workflow-form">
        <label class="wide">课程（每行“学分,成绩”）<textarea v-model="courses" rows="4" /></label>
        <label>培养方案要求学分<input v-model.number="requiredCredits" type="number" min="1" max="300" /></label>
        <label>当前年级<input v-model.number="grade" type="number" min="1" max="8" /></label>
        <label>学习成绩排名 %<input v-model.number="rankPercent" type="number" min="0.01" max="100" /></label>
        <label>综合考评排名 %<input v-model.number="comprehensiveRankPercent" type="number" min="0.01" max="100" /></label>
        <label class="workflow-check"><input v-model="exceptionalEvidence" type="checkbox" />已具备可审核的突出表现证明</label>
        <label class="workflow-check"><input v-model="basicConditions" type="checkbox" />本人声明满足基本条件</label>
      </div>
      <p class="workflow-boundary">预览不会写入正式记录。确认只保存 CampusMind 内草稿、提醒或本地时段占用，不代表学校审批、正式预约或最终获奖资格。</p>
      <button class="workflow-primary" type="button" :disabled="busy" @click="preview()">{{ busy ? '正在核对…' : '生成预览与工具轨迹' }}</button>
      <article v-if="parseClarification" class="workflow-result workflow-clarification" aria-live="polite">
        <header><b>还需要补充信息</b><span>{{ parseModeLabel(parseMeta?.parseMode) }}</span></header>
        <p>{{ parseClarification }}</p>
        <ul v-if="parsedMissing.length" class="workflow-missing">
          <li v-for="field in parsedMissing" :key="field">{{ fieldLabels[field] || field }}</li>
        </ul>
      </article>
      <article v-if="current" :key="current.id" class="workflow-result" aria-live="polite">
        <header><b>{{ current.title }}</b><span>{{ current.state }} · v{{ current.revision }} · {{ current.sourceMode === 'live-ai' ? '生成时检索过我的资料' : '本地制度依据' }}</span></header>
        <p v-if="parseMeta" class="workflow-parse-meta">
          {{ parseModeLabel(parseMeta.parseMode) }} · {{ sourceModeLabel(parseMeta.sourceMode || current.sourceMode) }}
          · 置信度 {{ Math.round(parseMeta.confidence * 100) }}%
        </p>
        <p v-if="previewFailed" class="workflow-warning">新预览未生成，以下仍是原记录。请重试或从最近记录中重新打开草稿。</p>
        <ol class="workflow-trace"><li v-for="item in current.trace" :key="item.tool"><b>{{ item.tool }}</b> {{ item.summary }}</li></ol>
        <p v-if="current.result?.confirmationBlocked" class="workflow-warning">发现冲突，当前草稿不可确认。请先处理已有行程或重新选择时段。</p>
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
        <details><summary>查看 {{ rules.length }} 条制度依据</summary><ul><li v-for="item in rules" :key="item.clauseId"><b>{{ item.clauseId }} · {{ item.article }}</b> {{ item.text }}</li></ul></details>
        <details v-if="liveReferences.length">
          <summary>我的资料 · {{ liveReferences.length }} 条实时摘录，仅供参考</summary>
          <p>摘录仅在本次预览中显示，不参与规则判定。</p>
          <ul><li v-for="item in liveReferences" :key="item.clauseId"><b>{{ item.heading }} · {{ item.article }}</b> {{ item.text }}</li></ul>
        </details>
        <p class="workflow-boundary">{{ current.result.honestBoundary || current.result.decisionBoundary || current.result.reservationBoundary }}</p>
        <div class="workflow-actions">
          <button v-if="canConfirm" type="button" :disabled="busy" @click="transition('confirm')">{{ selected ? '确认并保存到个人日程 · ' + selected.venue : '确认并保存个人提醒' }}</button>
          <button v-if="canUndo" type="button" :disabled="busy" @click="transition('undo')">一键撤回</button>
          <button v-if="mapPath" type="button" :disabled="busy" @click="openMap">在 3D 地图查看路线</button>
        </div>
      </article>
      <details v-if="workflows.length" class="workflow-history"><summary>最近 {{ workflows.length }} 条工作流</summary>
        <button v-for="item in workflows.slice(0, 6)" :key="item.id" type="button" :disabled="busy" @click="!busy && showWorkflow(item)">
          <b>{{ item.title }}{{ item.kind === 'space' ? ' · ' + item.venue : '' }}</b><span>{{ item.state }} · v{{ item.revision }}</span>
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
@media(max-width:640px){.workflow-form{grid-template-columns:1fr}.workflow-form label.wide{grid-column:auto}}
</style>
