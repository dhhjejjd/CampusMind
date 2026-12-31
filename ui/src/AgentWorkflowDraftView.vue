<script setup lang="ts">
import { computed, onBeforeUnmount, ref, useSlots, type VNode } from 'vue'
import { http } from './http'
import AgentTrustTimeline from './AgentTrustTimeline.vue'
import {
  FIELD_LABELS,
  KIND_LABELS,
  STATE_LABELS,
  actionDetails,
  boundary,
  collectGuards,
  draftIssue,
  editableDraft,
  localRules,
  parseModeLabel,
  selectableInBatch,
  sourceModeLabel,
  stateLabel,
  verifiedChoice,
  type BatchWorkflow,
  type Candidate,
  type ParseMeta,
  type ParsedAction,
  type PolicyGuard,
  type Workflow,
} from './agentWorkflowTypes'

const props = defineProps<{
  busy: boolean
  now: number
  current?: Workflow
  batch?: BatchWorkflow
  batchUnverified: boolean
  selectedBatchIds: string[]
  parseMeta?: ParseMeta
  parseClarification: string
  parsedMissing: string[]
  incompleteActions: ParsedAction[]
  previewFailed: boolean
  formChanged: boolean
  historyRows: Workflow[]
  mapPathFor: (item?: Workflow) => string | undefined
}>()

const emit = defineEmits<{
  'update:selectedBatchIds': [ids: string[]]
  previewCandidate: [candidate: Candidate]
  transition: [action: 'confirm' | 'undo']
  updateBatch: [undo?: Workflow]
  openMap: [item: Workflow]
  openHistory: [item: Workflow]
}>()

const slots = useSlots()
const responseArea = ref<HTMLElement>()
const checkedIds = computed({
  get: () => props.selectedBatchIds,
  set: (ids: string[]) => emit('update:selectedBatchIds', ids),
})
const selected = computed(() => verifiedChoice(props.current))
const rules = computed(() => (props.current ? localRules(props.current) : []))
const liveReferences = computed(() => props.current?.result.liveAiCitations || [])
const canEdit = computed(() => !!props.current && !props.current.batchId && editableDraft(props.current, props.now))
const canConfirm = computed(() => canEdit.value && !props.previewFailed)
const canUndo = computed(() => props.current?.state === 'submitted')
const guards = computed(() => collectGuards(props.batch?.actions || (props.current ? [props.current] : [])))
const modelConfidence = computed(() => {
  const value = props.parseMeta?.confidence
  return props.parseMeta?.parseMode === 'live-llm' && typeof value === 'number' && value >= 0 && value <= 1
    ? Math.round(value * 100)
    : undefined
})

const OCR_SHIELD_TEXT = '本地离线提取 · 已剥离 EXIF 元数据 · 预览阶段零落库'
function classHasToken(raw: unknown, token: string): boolean {
  if (typeof raw === 'string') return raw.split(/\s+/).includes(token)
  if (Array.isArray(raw)) return raw.some(item => classHasToken(item, token))
  if (raw && typeof raw === 'object') return Object.entries(raw).some(([k, v]) => v && classHasToken(k, token))
  return false
}
function nodesHaveClass(nodes: VNode[], token: string): boolean {
  return nodes.some(node => {
    if (!node || typeof node !== 'object') return false
    if (classHasToken(node.props?.class, token)) return true
    return Array.isArray(node.children) && nodesHaveClass(node.children as VNode[], token)
  })
}
function hasOcrPreview() {
  const nodes = slots.alerts?.()
  return Array.isArray(nodes) && nodesHaveClass(nodes, 'workflow-ocr')
}
function guardStatus(guard: PolicyGuard, matched: boolean): { label: string; tone: 'ok' | 'warn' | 'muted' } {
  if (matched && guard.needsProof) return { label: `已命中 ${guard.clauses.length} 条校规 · 需核验材料`, tone: 'warn' }
  if (matched) return { label: `已命中 ${guard.clauses.length} 条校规 · SHA-256 验签`, tone: 'ok' }
  if (guard.status === 'no_match') return { label: '未命中适用条款', tone: 'muted' }
  return { label: '体检暂不可用 · 安全降级', tone: 'muted' }
}
const batchLockInfo = computed(() => {
  const b = props.batch
  if (!b) return undefined
  const rev = `v${b.revision}`
  if (props.batchUnverified) return { rev, tone: 'warn' as const, summary: '状态待复核 · 已锁定防重复提交' }
  const submitted = b.actions.filter(item => item.state === 'submitted').length
  if (submitted > 0) {
    return { rev, tone: 'ok' as const, summary: `已确认 ${submitted}/${b.actions.length} 项 · 支持单笔一键可逆撤回（旧版本自动 409 拦截）` }
  }
  const withdrawn = b.actions.filter(item => item.state === 'withdrawn').length
  if (withdrawn > 0) {
    return { rev, tone: 'ok' as const, summary: `已可逆撤回 ${withdrawn} 项 · 本地占用已释放，版本号推进防重放` }
  }
  return { rev, tone: 'muted' as const, summary: '预览阶段未落库 · 支持勾选部分确认，确认后可一键可逆撤回' }
})
const singleLockInfo = computed(() => {
  const item = props.current
  if (!item) return undefined
  const rev = `v${item.revision}`
  if (item.state === 'submitted') return { rev, tone: 'ok' as const, summary: '已锁定保存 · 支持一键可逆撤回释放本地占用' }
  if (item.state === 'withdrawn') return { rev, tone: 'ok' as const, summary: '已可逆撤回 · 本地提醒与时段占用已释放' }
  if (item.state === 'draft') return { rev, tone: 'muted' as const, summary: '预览阶段未落库 · 确认携带版本号防重放，提交后可一键撤回' }
  return { rev, tone: 'muted' as const, summary: `当前状态：${stateLabel(item, props.now)} · 只读归档` }
})

function selectable(w: Workflow) {
  return selectableInBatch(props.batch, props.batchUnverified, w, props.now)
}

// A proof is a transient local-service OCR preview, never a new command or a source of approval.
const proof = ref<{ id: string; text?: string; error?: string; pending?: boolean }>()
let proofRequest: AbortController | undefined
let disposed = false

function clearProof() {
  proofRequest?.abort()
  proofRequest = undefined
  proof.value = undefined
}
function pickProof(event: Event) {
  const picker = (event.currentTarget as HTMLButtonElement).nextElementSibling
  if (!props.busy && picker instanceof HTMLInputElement) picker.click()
}
async function readProof(event: Event, item: Workflow) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  if (!file || props.busy || disposed || !input.isConnected ||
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
function scrollToResponse() {
  responseArea.value?.scrollIntoView({ block: 'start' })
}

onBeforeUnmount(() => {
  disposed = true
  clearProof()
})
defineExpose({ clearProof, scrollToResponse })
</script>

<template>
  <div ref="responseArea" class="workflow-response">
    <slot name="alerts" />
    <div v-if="hasOcrPreview()" class="trust-shield workflow-ocr-shield" role="note" aria-label="离线去 EXIF 脱敏保护">
      <svg class="trust-icon" viewBox="0 0 16 16" aria-hidden="true"><path d="M8 1.5 2.5 3.6v4.1c0 3.3 2.3 5.9 5.5 6.8 3.2-.9 5.5-3.5 5.5-6.8V3.6L8 1.5Zm-.7 8.8-2-2 .9-.9 1.1 1.1 2.5-2.5.9.9-3.4 3.4Z" fill="currentColor" /></svg>
      <span>{{ OCR_SHIELD_TEXT }}</span>
    </div>
    <article v-if="parseClarification" class="workflow-result workflow-clarification" aria-live="polite">
      <header><b>还需要补充信息</b><span>{{ parseModeLabel(parseMeta?.parseMode) }}</span></header>
      <p>{{ parseClarification }}</p>
      <ul v-if="parsedMissing.length" class="workflow-missing">
        <li v-for="field in parsedMissing" :key="field">{{ FIELD_LABELS[field] || field }}</li>
      </ul>
      <ol v-if="incompleteActions.length" class="workflow-trace">
        <li v-for="(action, i) in incompleteActions" :key="i">
          <b>{{ action.kind ? KIND_LABELS[action.kind] : '待明确事项' }}</b>
          {{ action.status === 'ready' ? '信息齐全，等待补全其他事项' : action.clarification || '请补充信息' }}
          <ul v-if="action.missingFields?.length" class="workflow-missing">
            <li v-for="field in action.missingFields" :key="field">{{ FIELD_LABELS[field] || field }}</li>
          </ul>
        </li>
      </ol>
    </article>
    <section v-for="{ item, guard, matched } in guards" :key="item.id" class="workflow-policy-guard"
      :class="{ 'proof-required': matched && guard.needsProof }" aria-label="校规前置合规体检">
      <header>
        <span class="guard-heading">
          <b>校规前置合规体检</b>
          <span class="trust-badge" :class="'trust-badge-' + guardStatus(guard, matched).tone">{{ guardStatus(guard, matched).label }}</span>
        </span>
        <small>{{ item.title }}</small>
      </header>
      <template v-if="matched">
        <p v-if="guard.needsProof" class="proof-note">{{ guard.proofReason || '请核对条款要求的证明材料。' }}</p>
        <details class="guard-clauses-fold" open>
          <summary>条款摘要（{{ guard.clauses.length }} 条 · SHA-256 验签快照）</summary>
          <div v-for="clause in guard.clauses" :key="clause.clauseId" class="guard-clause">
            <strong>{{ clause.title }} · {{ clause.article }}</strong> <code>{{ clause.clauseId }}</code>
            <blockquote>{{ clause.snippet }}</blockquote>
          </div>
        </details>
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
            <template v-else>
              <p class="trust-shield proof-ocr-shield" role="note" aria-label="离线去 EXIF 脱敏保护">
                <svg class="trust-icon" viewBox="0 0 16 16" aria-hidden="true"><path d="M8 1.5 2.5 3.6v4.1c0 3.3 2.3 5.9 5.5 6.8 3.2-.9 5.5-3.5 5.5-6.8V3.6L8 1.5Zm-.7 8.8-2-2 .9-.9 1.1 1.1 2.5-2.5.9.9-3.4 3.4Z" fill="currentColor" /></svg>
                <span>{{ OCR_SHIELD_TEXT }}</span>
              </p>
              <b>核对证明原文</b><blockquote><span>{{ proof.text }}</span></blockquote>
            </template>
            <button type="button" @click="clearProof">{{ proof.pending ? '取消识别' : '清除预览' }}</button>
          </div>
        </div>
      </template>
      <p v-else-if="guard.status === 'no_match'">未命中适用条款。请向学校核实材料要求。</p>
      <p v-else>条款校验暂不可用。你可以继续核对草稿，办理前请查阅最新规定。</p>
    </section>
  </div>
  <article v-if="batch" class="workflow-result workflow-batch" aria-live="polite">
    <header>
      <b>{{ batch.actions.length }} 项校园事务</b>
      <span>{{ STATE_LABELS[batch.state] || batch.state }} · v{{ batch.revision }} {{ parseModeLabel(batch.parseMode) }}</span>
    </header>
    <div v-if="batchLockInfo" class="trust-lock-bar" :class="'trust-lock-' + batchLockInfo.tone" role="status">
      <span class="trust-lock-pill">乐观锁 {{ batchLockInfo.rev }}</span>
      <span>{{ batchLockInfo.summary }}</span>
    </div>
    <p class="workflow-boundary">只确认本次勾选的事项。任一项冲突时，本次勾选的事项都不会保存。报修仅创建个人跟进提醒，不会向物业派单。</p>
    <section v-for="item in batch.actions" :key="item.id" class="workflow-batch-item">
      <label>
        <input v-model="checkedIds" type="checkbox" :value="item.id" :disabled="busy || !selectable(item)" />
        <span><b>{{ item.title }}</b><small>{{ KIND_LABELS[item.kind] }} · {{ stateLabel(item, now) }}</small></span>
      </label>
      <span>{{ actionDetails(item) }}</span>
      <small v-if="item.kind === 'eligibility'">学分 {{ item.result.calculatedCredits }} · 平均绩点 {{ item.result.gpa }} · {{ item.result.eligibleForApplication ? '可准备申请材料，仍须学校审核' : '当前存在缺口' }}</small>
      <small>{{ boundary(item) }}</small>
      <small v-if="draftIssue(item, now)" class="workflow-warning">{{ draftIssue(item, now) }}</small>
      <details>
        <summary>{{ sourceModeLabel(item) }} · 查看核对依据</summary>
        <ul><li v-for="step in item.trace" :key="step.tool">{{ step.summary }}</li></ul>
        <ul v-if="localRules(item).length"><li v-for="rule in localRules(item)" :key="rule.clauseId"><b>{{ rule.clauseId }} · {{ rule.article }}</b> {{ rule.text }}</li></ul>
      </details>
      <details v-if="item.result.liveAiCitations?.length">
        <summary>我的资料 · 本次预览摘录，仅供参考</summary>
        <ul><li v-for="ref in item.result.liveAiCitations" :key="ref.clauseId">{{ ref.heading }} · {{ ref.text }}</li></ul>
      </details>
      <button v-if="mapPathFor(item)" type="button" :disabled="busy" @click="emit('openMap', item)">在 3D 地图查看路线</button>
      <button v-if="item.state === 'submitted'" type="button" :disabled="busy || batchUnverified" @click="emit('updateBatch', item)">撤回此项</button>
    </section>
    <AgentTrustTimeline :batch="batch" :parse-meta="parseMeta" :now="now" :batch-unverified="batchUnverified" :busy="busy" />
    <button v-if="batch.actions.some(item => item.state === 'draft')" class="workflow-primary" type="button"
      :disabled="busy || batchUnverified || !checkedIds.length" @click="emit('updateBatch')">一键确认所选事项（{{ checkedIds.length }}）</button>
  </article>
  <slot />
  <article v-if="current" :key="current.id" class="workflow-result" aria-live="polite">
    <header><b>{{ current.title }}</b><span>{{ stateLabel(current, now) }} · v{{ current.revision }}</span></header>
    <div v-if="singleLockInfo" class="trust-lock-bar" :class="'trust-lock-' + singleLockInfo.tone" role="status">
      <span class="trust-lock-pill">乐观锁 {{ singleLockInfo.rev }}</span>
      <span>{{ singleLockInfo.summary }}</span>
    </div>
    <p class="workflow-parse-meta">
      <template v-if="parseMeta">{{ parseModeLabel(parseMeta.parseMode) }} · </template>{{ sourceModeLabel(current) }}
      <template v-if="modelConfidence !== undefined"> · 模型自报置信度 {{ modelConfidence }}%</template>
    </p>
    <p>{{ actionDetails(current) }}</p>
    <p v-if="previewFailed" class="workflow-warning">新预览未生成，以下仍是原记录。请重试或从最近记录中重新打开草稿。</p>
    <p v-else-if="formChanged && current.state === 'draft'" class="workflow-warning">表单已改动，请重新生成预览后再确认。</p>
    <ol class="workflow-trace"><li v-for="item in current.trace" :key="item.tool"><b>{{ item.tool }}</b> {{ item.summary }}</li></ol>
    <p v-if="draftIssue(current, now)" class="workflow-warning">{{ draftIssue(current, now) }}</p>
    <section v-if="current.kind === 'space'">
      <h4>候选地点</h4>
      <button v-for="item in current.result.candidates" :key="item.resourceKey" type="button" class="workflow-candidate"
        :aria-pressed="selected?.resourceKey === item.resourceKey" :disabled="busy || !canEdit || selected?.resourceKey === item.resourceKey"
        @click="emit('previewCandidate', item)">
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
    <AgentTrustTimeline :current="current" :parse-meta="parseMeta" :now="now" :busy="busy" />
    <div class="workflow-actions">
      <button v-if="canConfirm" type="button" :disabled="busy || formChanged" @click="emit('transition', 'confirm')">{{ selected ? '确认并保存到个人日程 · ' + selected.venue : '确认并保存个人提醒' }}</button>
      <button v-if="canUndo" type="button" :disabled="busy" @click="emit('transition', 'undo')">一键撤回</button>
      <button v-if="mapPathFor(current)" type="button" :disabled="busy" @click="emit('openMap', current)">在 3D 地图查看路线</button>
    </div>
  </article>
  <details v-if="historyRows.length" class="workflow-history"><summary>最近 {{ historyRows.length }} 条记录</summary>
    <button v-for="item in historyRows" :key="item.batchId || item.id" type="button" :disabled="busy" @click="emit('openHistory', item)">
      <b>{{ item.title }}{{ item.kind === 'space' ? ' · ' + item.venue : '' }}</b><span>{{ item.batchId ? '查看整组' : stateLabel(item, now) + ' · v' + item.revision }}</span>
    </button>
  </details>
</template>

<style scoped src="./agentWorkflowPanel.css"></style>
