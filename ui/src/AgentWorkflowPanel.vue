<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, watchEffect } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { http } from './http'
import AgentWorkflowDraftView from './AgentWorkflowDraftView.vue'
import {
  WORKFLOW_EXAMPLES,
  WORKFLOW_VENUES,
  applyWorkflowSlots,
  buildWorkflowPayload,
  defaultTimeWindow,
  defaultWorkflowForm,
  editableDraft,
  epoch,
  selectableInBatch,
  validateBatchPayload,
  verifiedChoice,
  type BatchWorkflow,
  type Candidate,
  type Kind,
  type ParseMeta,
  type ParsedAction,
  type ParsedWorkflow,
  type Workflow,
} from './agentWorkflowTypes'

const router = useRouter()
const emit = defineEmits<{ changed: [] }>()
const draftView = ref<InstanceType<typeof AgentWorkflowDraftView>>()
const open = ref(false)
const busy = ref(false)
const utterance = ref('')
const form = reactive(defaultWorkflowForm())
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
const previewFailed = ref(false)
const formChanged = ref(false)
const now = ref(epoch())
let refreshVersion = 0
let disposed = false

function resetWindow() {
  const window = defaultTimeWindow()
  form.starts = window.starts
  form.ends = window.ends
}
const selected = computed(() => verifiedChoice(current.value))
function mapPathFor(item?: Workflow) {
  const choice = verifiedChoice(item)
  if (!choice || typeof choice.mapPath !== 'string' || !choice.mapPath.startsWith('/map?')) return
  const { query: q } = router.resolve(choice.mapPath)
  if (q.view === '3d' && q.from === choice.route.from && q.dest === choice.venue &&
      (q.venue === undefined || q.venue === choice.venue)) return choice.mapPath
}
const canEdit = computed(() => current.value && !current.value.batchId && editableDraft(current.value, now.value))
const canConfirm = computed(() => canEdit.value && !previewFailed.value)
const canUndo = computed(() => current.value?.state === 'submitted')
const showForm = computed(() => !batch.value && !incompleteActions.value.length && !missingKind.value)
function selectable(w: Workflow, at = now.value) {
  return selectableInBatch(batch.value, batchUnverified.value, w, at)
}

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

function clearResult() {
  draftView.value?.clearProof()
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
  if (busy.value || (form.kind === next && showForm.value)) return
  clearResult()
  form.kind = next
  utterance.value = ''
  if (next === 'todo' || next === 'repair') {
    form.starts = ''
    form.ends = ''
  } else if ((next === 'leave' || next === 'space') && !form.starts && !form.ends) resetWindow()
}
function showWorkflow(item: Workflow, preserveParse = false) {
  draftView.value?.clearProof()
  if (!preserveParse) {
    clearResult()
    utterance.value = ''
  }
  now.value = epoch()
  current.value = item
  formChanged.value = false
  previewFailed.value = false
  applyWorkflowSlots(form, item.kind, item.input || {})
  form.preferredVenue = item.kind === 'space' ? (selected.value?.venue || '') : ''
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
  validateBatchPayload(item, id, minRevision)
  now.value = epoch()
  current.value = undefined
  draftView.value?.clearProof()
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
  try { await readBatch(item.batchId) }
  catch { failure.value = '无法读取这组事项，请从最近记录重新打开。' }
  finally { busy.value = false }
}
async function reviewBriefing(id: string, type: 'batch' | 'workflow') {
  if (busy.value || disposed) return
  if (formChanged.value) { ElMessage.warning('请先处理当前表单的改动，再查看今日事项。'); return }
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
    if (!disposed) draftView.value?.scrollToResponse()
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
    if (data.kind) applyWorkflowSlots(form, data.kind, data.extractedSlots || {})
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
    if (!disposed) draftView.value?.scrollToResponse()
  }
}
function parseUtterance(text = utterance.value) { return parseInput(text) }
function parseImage(file: File) { return parseInput(file) }
async function prefillUtterance(text: string) {
  if (busy.value || disposed) return false
  const clean = text.trim()
  if (clean.length < 2 || clean.length > 300) return false
  clearResult()
  open.value = true
  utterance.value = clean
  await nextTick()
  if (!disposed) {
    const field = document.getElementById('workflow-utterance')
    if (field instanceof HTMLTextAreaElement) {
      field.scrollIntoView({ block: 'center' })
      field.focus()
    }
  }
  return true
}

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
    try { await readBatch(item.batchId, minRevision) }
    catch { failure.value += ' 暂时无法核对，请从最近记录重新打开。' }
  } finally {
    await refreshHistory()
    busy.value = false
  }
}
async function preview(candidate?: Candidate) {
  if (busy.value || disposed || !showForm.value) return
  const draft = current.value
  if (candidate && (!draft || !editableDraft(draft, epoch()) || draft.kind !== 'space' ||
      !draft.result.candidates?.includes(candidate) || candidate.resourceKey === selected.value?.resourceKey)) return
  if (!candidate) clearResult()
  busy.value = true
  try {
    const body = candidate ? { ...draft!.input, preferredVenue: candidate.venue } : buildWorkflowPayload(form)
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
onMounted(() => { resetWindow(); refresh().catch(() => {}) })
onBeforeUnmount(() => { disposed = true; refreshVersion++; draftView.value?.clearProof() })
defineExpose({ parseUtterance, parseImage, prefillUtterance, reviewBriefing, busy })
</script>

<template>
  <section class="agent-workflow-panel" aria-label="多工具校园事务闭环">
    <button class="workflow-toggle" type="button" :aria-expanded="open" @click="open = !open; draftView?.clearProof()">
      <span><b>校园办事</b><small>请假、待办、报修跟进、空间路线与学业自检</small></span>
      <span>{{ open ? '收起' : '打开' }}</span>
    </button>
    <div v-if="open" class="workflow-body">
      <form class="workflow-nlg" @submit.prevent="parseUtterance()">
        <label for="workflow-utterance"><b>一句话自然语言办事务</b></label>
        <textarea id="workflow-utterance" v-model="utterance" :disabled="busy" maxlength="300" rows="2" @input="clearResult()"
          placeholder="例如：明天下午两点到四点高数课发烧，请病假并核对冲突" />
        <div class="workflow-examples" aria-label="一句话示例">
          <button v-for="example in WORKFLOW_EXAMPLES" :key="example" type="button" :disabled="busy" @click="parseUtterance(example)">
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
      <AgentWorkflowDraftView ref="draftView" v-model:selected-batch-ids="selectedBatchIds" :busy="busy" :now="now"
        :current="current" :batch="batch" :batch-unverified="batchUnverified" :parse-meta="parseMeta"
        :parse-clarification="parseClarification" :parsed-missing="parsedMissing" :incomplete-actions="incompleteActions"
        :preview-failed="previewFailed" :form-changed="formChanged" :history-rows="historyRows" :map-path-for="mapPathFor"
        @preview-candidate="preview" @transition="transition" @update-batch="updateBatch" @open-map="openMap"
        @open-history="openHistory">
        <template #alerts>
          <p v-if="failure" role="alert" class="workflow-warning">{{ failure }}</p>
          <article v-if="recognizedText" class="workflow-result workflow-ocr" aria-live="polite">
            <details open><summary>核对图片识别原文</summary><blockquote>{{ recognizedText }}</blockquote></details>
            <small>请对照原图检查时间、地点和事项。如有误，请修改后重新生成。原文仅在本次预览中显示。</small>
          </article>
        </template>
        <small v-if="!showForm">如需改为单项办理，请选择下方表单。</small>
        <div class="workflow-tabs" role="tablist" aria-label="选择单项表单">
          <button type="button" role="tab" :disabled="busy" :aria-selected="showForm && form.kind === 'leave'" @click="changeTab('leave')">A 请假 / 缓考</button>
          <button type="button" role="tab" :disabled="busy" :aria-selected="showForm && form.kind === 'space'" @click="changeTab('space')">B 空间与预约</button>
          <button type="button" role="tab" :disabled="busy" :aria-selected="showForm && form.kind === 'eligibility'" @click="changeTab('eligibility')">C 学业 / 资助</button>
          <button type="button" role="tab" :disabled="busy" :aria-selected="showForm && form.kind === 'todo'" @click="changeTab('todo')">D 待办</button>
          <button type="button" role="tab" :disabled="busy" :aria-selected="showForm && form.kind === 'repair'" @click="changeTab('repair')">E 报修跟进</button>
        </div>
        <fieldset v-if="showForm" :disabled="busy" @input="formChanged = !!current">
          <div v-if="form.kind === 'leave'" class="workflow-form">
            <label>课程<input v-model="form.course" maxlength="100" /></label>
            <label>原因<select v-model="form.reason"><option value="">请选择</option><option value="illness">病假 / 因病缓考</option><option value="other">其他特殊情况</option></select></label>
            <label>开始<input v-model="form.starts" type="datetime-local" /></label>
            <label>结束<input v-model="form.ends" type="datetime-local" /></label>
            <label class="workflow-check"><input v-model="form.exam" type="checkbox" />这是期末考试缓考，不是普通请假</label>
          </div>
          <div v-else-if="form.kind === 'space'" class="workflow-form" :inert="busy">
            <label class="wide">自然语言需求<input v-model="form.query" maxlength="200" placeholder="例如：找空闲教室，或找办事窗口" /></label>
            <label>类型<select v-model="form.purpose"><option value="">从文字识别</option><option value="classroom">空闲教室初筛</option><option value="service_window">办事窗口演示目录</option></select></label>
            <label>优先地点<select v-model="form.preferredVenue"><option value="">不指定</option><option v-for="v in WORKFLOW_VENUES" :key="v">{{ v }}</option></select></label>
            <label>开始<input v-model="form.starts" type="datetime-local" /></label>
            <label>结束<input v-model="form.ends" type="datetime-local" /></label>
          </div>
          <div v-else-if="form.kind === 'eligibility'" class="workflow-form">
            <label class="wide">课程（每行“学分,成绩”）<textarea v-model="form.courses" rows="4" /></label>
            <label>培养方案要求学分<input v-model.number="form.requiredCredits" type="number" min="1" max="300" /></label>
            <label>当前年级<input v-model.number="form.grade" type="number" min="1" max="8" /></label>
            <label>学习成绩排名 %<input v-model.number="form.rankPercent" type="number" min="0.01" max="100" /></label>
            <label>综合考评排名 %<input v-model.number="form.comprehensiveRankPercent" type="number" min="0.01" max="100" /></label>
            <label class="workflow-check"><input v-model="form.exceptionalEvidence" type="checkbox" />已具备可审核的突出表现证明</label>
            <label class="workflow-check"><input v-model="form.basicConditions" type="checkbox" />本人声明满足基本条件</label>
          </div>
          <div v-else-if="form.kind === 'todo'" class="workflow-form">
            <label class="wide">待办标题<input v-model="form.todoTitle" maxlength="140" placeholder="例如：补交竞赛报销材料" /></label>
            <label>提醒开始<input v-model="form.starts" type="datetime-local" /></label>
            <label>提醒结束<input v-model="form.ends" type="datetime-local" /></label>
          </div>
          <div v-else class="workflow-form">
            <label>报修地点<input v-model="form.repairLocation" maxlength="120" placeholder="例如：南教楼" /></label>
            <label class="wide">故障描述<textarea v-model="form.repairDescription" maxlength="180" rows="3" placeholder="例如：空调无法启动" /></label>
            <label>跟进开始<input v-model="form.starts" type="datetime-local" /></label>
            <label>跟进结束<input v-model="form.ends" type="datetime-local" /></label>
          </div>
          <p class="workflow-boundary">生成预览会保存草稿。确认只在 CampusMind 内保存个人提醒或占用本地时段，不代表学校审批、正式预约、物业派单或最终获奖资格。</p>
          <button class="workflow-primary" type="button" :disabled="busy" @click="preview()">{{ busy ? '正在核对…' : '生成预览与工具轨迹' }}</button>
        </fieldset>
      </AgentWorkflowDraftView>
    </div>
  </section>
</template>

<style scoped src="./agentWorkflowPanel.css"></style>
