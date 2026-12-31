<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { AlertTriangle, CalendarClock, ChevronDown, Navigation, RefreshCw, ShieldCheck } from 'lucide-vue-next'
import { http } from './http'
import { shanghai } from './places'
import { displayCopy } from './campusProfile'

const props = defineProps<{
  owner: string
  workflowBusy: boolean
  todo?: (text: string) => boolean
}>()
const emit = defineEmits<{
  review: [target: string, type: 'workflow' | 'batch']
  prefill: [utterance: string]
}>()
const router = useRouter()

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
type RiskSeverity = 'high' | 'medium' | 'info'
type RiskCategory = 'schedule_conflict' | 'policy_redline' | 'accessible_handoff'
type RiskActionType = 'open_workflow' | 'open_3d_route' | 'dismiss'
type RiskRadarItem = {
  id: string
  severity: RiskSeverity
  category: RiskCategory
  title: string
  reason: string
  evidenceRef: string
  actionType: RiskActionType
  actionTarget: string
}
type DailyBriefing = { empty: boolean; cards: DailyActionCard[]; risks?: RiskRadarItem[] }

const UUID_RE = /^[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}$/i
const SEVERITIES = new Set<RiskSeverity>(['high', 'medium', 'info'])
const CATEGORIES = new Set<RiskCategory>(['schedule_conflict', 'policy_redline', 'accessible_handoff'])
const ACTION_TYPES = new Set<RiskActionType>(['open_workflow', 'open_3d_route', 'dismiss'])
const SEVERITY_LABELS: Record<RiskSeverity, string> = { high: '高风险', medium: '需关注', info: '通行提示' }
const CATEGORY_LABELS: Record<RiskCategory, string> = {
  schedule_conflict: '时间/场地冲突',
  policy_redline: '规章红线与材料',
  accessible_handoff: '无障碍通行交接',
}

const dailyBriefing = ref<DailyBriefing>()
const dailyBriefingOpen = ref(true)
const briefingFailure = ref(false)
const briefingLoading = ref(false)
const dismissedRiskIds = ref<string[]>([])
let dailyBriefingSeq = 0

function sanitizeRisks(raw: unknown): RiskRadarItem[] {
  if (!Array.isArray(raw)) return []
  return raw.slice(0, 6).filter((item): item is RiskRadarItem => {
    if (!item || typeof item !== 'object') return false
    const row = item as Record<string, unknown>
    return typeof row.id === 'string' && !!row.id.trim()
      && typeof row.severity === 'string' && SEVERITIES.has(row.severity as RiskSeverity)
      && typeof row.category === 'string' && CATEGORIES.has(row.category as RiskCategory)
      && typeof row.title === 'string' && !!row.title.trim()
      && typeof row.reason === 'string' && !!row.reason.trim()
      && typeof row.evidenceRef === 'string'
      && typeof row.actionType === 'string' && ACTION_TYPES.has(row.actionType as RiskActionType)
      && typeof row.actionTarget === 'string'
  })
}

const visibleRisks = computed(() =>
  (dailyBriefing.value?.risks || []).filter(item => !dismissedRiskIds.value.includes(item.id))
)

async function refreshDailyBriefing() {
  const owner = props.owner
  const seq = ++dailyBriefingSeq
  if (!owner) return
  briefingLoading.value = true
  try {
    const { data } = await http.get<DailyBriefing>('/api/agent-workflows/daily-briefing', { timeout: 8000 })
    if (seq !== dailyBriefingSeq || owner !== props.owner) return
    if (!Array.isArray(data?.cards) || data.cards.length > 3 || data.empty !== !data.cards.length ||
        data.cards.some(card => !card?.id || !card.title || !card.reason)) throw new Error()
    dailyBriefing.value = { ...data, risks: sanitizeRisks(data.risks) }
    dismissedRiskIds.value = []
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

watch(() => props.owner, () => {
  dailyBriefing.value = undefined
  dismissedRiskIds.value = []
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

// Only allow the route shape produced by the verified space planner or risk radar.
function parseMapRoute(path: string, requireAccessible: boolean) {
  if (!/^\/map\?view=3d(?:&avoid=1)?&from=(?:%[A-F\d]{2})+&dest=(?:%[A-F\d]{2})+$/i.test(path)) return
  const params = new URLSearchParams(path.slice(5))
  const from = params.get('from'), dest = params.get('dest')
  if (!from || !dest || from === dest || ![from, dest].every(value => /^[\u3400-\u9fff]{1,24}$/.test(value))) return
  return {
    path: '/map',
    query: requireAccessible ? { view: '3d', avoid: '1', from, dest } : { view: '3d', from, dest },
  }
}
function dailyActionLabel(card: DailyActionCard) {
  const action = card.action
  if (typeof action?.target !== 'string') return ''
  if (action.type === 'todo') return '查看待办'
  if (action.type === 'map') return parseMapRoute(action.target, false) ? '查看 3D 路线' : ''
  if (!UUID_RE.test(action.target)) return ''
  if (action.type === 'workflow') return '查看工作流'
  if (action.type === 'batch') return card.suggestedAction === '核对这组事项' ? '核对这组事项' : '查看这组事项'
  return ''
}
function runDailyAction(card: DailyActionCard) {
  if (!props.owner || props.workflowBusy || !dailyBriefing.value?.cards.includes(card) || !dailyActionLabel(card)) return
  const { type, target } = card.action
  if (type === 'todo') {
    if (!props.todo?.('查看待办')) ElMessage.warning('待办面板暂不可用，请稍后重试。')
  } else if (type === 'map') {
    const route = parseMapRoute(target, false)
    if (route) void router.push(route)
  } else if (type === 'batch' || type === 'workflow') {
    emit('review', target, type)
  }
}

function parseWorkflowTarget(target: string):
  | { kind: 'review'; type: 'batch' | 'workflow'; id: string }
  | { kind: 'prefill'; text: string }
  | undefined {
  if (target.startsWith('batch:') && UUID_RE.test(target.slice(6))) {
    return { kind: 'review', type: 'batch', id: target.slice(6) }
  }
  if (target.startsWith('workflow:') && UUID_RE.test(target.slice(9))) {
    return { kind: 'review', type: 'workflow', id: target.slice(9) }
  }
  if (target.startsWith('prefill:')) {
    const text = target.slice(8).trim()
    if (text.length >= 2 && text.length <= 300) return { kind: 'prefill', text }
  }
  return undefined
}
function riskActionLabel(item: RiskRadarItem) {
  if (item.actionType === 'open_3d_route') return parseMapRoute(item.actionTarget, true) ? '3D 无障碍步行路线' : ''
  if (item.actionType === 'open_workflow') {
    const parsed = parseWorkflowTarget(item.actionTarget)
    if (!parsed) return ''
    return parsed.kind === 'prefill' ? '带入工作流草稿预填' : '带入工作流核对'
  }
  return ''
}
function dismissRisk(id: string) {
  if (!dismissedRiskIds.value.includes(id)) dismissedRiskIds.value = [...dismissedRiskIds.value, id]
}
function runRiskAction(item: RiskRadarItem) {
  if (!props.owner || props.workflowBusy || !visibleRisks.value.includes(item)) return
  if (item.actionType === 'dismiss') {
    dismissRisk(item.id)
    return
  }
  if (item.actionType === 'open_3d_route') {
    const route = parseMapRoute(item.actionTarget, true)
    if (route) void router.push(route)
    return
  }
  const parsed = parseWorkflowTarget(item.actionTarget)
  if (!parsed) return
  if (parsed.kind === 'prefill') emit('prefill', parsed.text)
  else emit('review', parsed.id, parsed.type)
}

defineExpose({ refresh: refreshDailyBriefing })
</script>

<template>
  <section class="daily-briefing" aria-label="今日行动卡">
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
      <div v-if="dailyBriefing && !briefingFailure" class="risk-radar" aria-label="主动风险雷达">
        <p v-if="!visibleRisks.length" class="risk-radar-clear" role="status">
          <ShieldCheck :size="16" aria-hidden="true" />
          <span>当前 48 小时零冲突 · 规章前置体检通过</span>
        </p>
        <template v-else>
          <div class="risk-radar-head">
            <AlertTriangle :size="15" aria-hidden="true" />
            <b>主动风险雷达</b>
            <small>未来 48 小时实时体检 · {{ visibleRisks.length }} 项</small>
          </div>
          <ul class="risk-radar-list">
            <li v-for="item in visibleRisks" :key="item.id" class="risk-radar-item" :class="'risk-' + item.severity">
              <div class="risk-radar-copy">
                <div class="risk-radar-meta">
                  <span class="risk-pill">{{ SEVERITY_LABELS[item.severity] }}</span>
                  <small>{{ CATEGORY_LABELS[item.category] }}</small>
                </div>
                <strong>{{ displayCopy(item.title) }}</strong>
                <p>{{ displayCopy(item.reason) }}</p>
                <small v-if="item.evidenceRef" class="risk-evidence">依据：{{ displayCopy(item.evidenceRef) }}</small>
              </div>
              <div class="risk-radar-actions">
                <button v-if="riskActionLabel(item)" type="button" class="risk-action-primary"
                  :disabled="workflowBusy" @click="runRiskAction(item)">
                  <Navigation v-if="item.actionType === 'open_3d_route'" :size="14" aria-hidden="true" />
                  <span>{{ riskActionLabel(item) }}</span>
                </button>
                <button type="button" class="risk-action-dismiss" :disabled="workflowBusy" @click="dismissRisk(item.id)">
                  忽略
                </button>
              </div>
            </li>
          </ul>
        </template>
      </div>
      <p v-if="!dailyBriefing && briefingLoading" role="status">正在核对你的事项…</p>
      <p v-else-if="briefingFailure" role="status">暂时无法读取事项，请稍后刷新。聊天和办事仍可使用。</p>
      <p v-else-if="dailyBriefing?.empty">未来 24 小时暂无待处理事项。</p>
      <article v-for="card in dailyBriefing?.cards" :key="card.id" class="daily-briefing-card">
        <div>
          <b>{{ displayCopy(card.title) }}</b>
          <time v-if="Number.isSafeInteger(card.dueAt) && card.dueAt > 0">
            {{ card.priority === 10 ? '确认截止' : '提醒时间' }} · {{ shanghai(card.dueAt) }} 北京时间
          </time>
          <p>{{ displayCopy(card.reason) }}</p>
          <small v-if="card.policyRef"><span>{{ card.policyRef }}</span></small>
        </div>
        <button v-if="dailyActionLabel(card)" type="button" :disabled="workflowBusy" @click="runDailyAction(card)">
          {{ dailyActionLabel(card) }}
        </button>
      </article>
    </div>
  </section>
</template>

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
.risk-radar{grid-column:1/-1;min-width:0}
.risk-radar-clear{display:flex;align-items:center;gap:7px;margin:0;padding:8px 11px;border-radius:10px;border:1px solid var(--el-color-success-light-7);background:var(--el-color-success-light-9);color:var(--el-color-success-dark-2);font-size:13px;font-weight:600;line-height:1.45}
.risk-radar-head{display:flex;align-items:center;gap:6px;flex-wrap:wrap;margin:0 0 7px;color:var(--ink);font-size:13px}
.risk-radar-head small{color:var(--muted);font-weight:400}
.risk-radar-list{list-style:none;margin:0;padding:0;display:grid;gap:7px}
.risk-radar-item{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:8px 12px;min-width:0;padding:9px 11px;border-radius:10px;border:1px solid var(--el-border-color-lighter);border-inline-start-width:3px;background:var(--el-fill-color-lighter)}
.risk-high{border-inline-start-color:var(--el-color-danger);background:var(--el-color-danger-light-9)}
.risk-medium{border-inline-start-color:var(--el-color-warning);background:var(--el-color-warning-light-9)}
.risk-info{border-inline-start-color:var(--el-color-primary);background:var(--el-color-primary-light-9)}
.risk-radar-copy{flex:1 1 220px;min-width:0;display:grid;gap:2px}
.risk-radar-meta{display:flex;align-items:center;gap:6px;flex-wrap:wrap;font-size:12px}
.risk-pill{display:inline-flex;align-items:center;padding:1px 7px;border-radius:999px;font-weight:700;font-size:11px;line-height:1.4;border:1px solid currentColor}
.risk-high .risk-pill{color:var(--el-color-danger-dark-2)}
.risk-medium .risk-pill{color:var(--el-color-warning-dark-2)}
.risk-info .risk-pill{color:var(--el-color-primary-dark-2)}
.risk-radar-copy strong{font-size:13.5px;line-height:1.4;color:var(--ink)}
.risk-radar-copy p{margin:0;font-size:12.5px;line-height:1.5;color:var(--muted)}
.risk-evidence{font-size:11.5px;line-height:1.4;color:var(--el-text-color-secondary)}
.risk-radar-actions{display:flex;align-items:center;gap:6px;flex-wrap:wrap}
.risk-radar-actions button{min-height:36px;padding:0 10px;border-radius:8px;font-size:12.5px;font-weight:600;gap:4px}
.risk-action-primary{border:1px solid var(--el-color-primary-light-5)!important;background:var(--surface)!important;color:var(--el-color-primary-dark-2)!important}
.risk-action-dismiss{color:var(--muted)!important;font-weight:500!important}
.daily-briefing-card{min-width:0;justify-content:space-between;padding:8px 10px;border-radius:10px;background:var(--el-fill-color-lighter);font-size:14px}
.daily-briefing-card time{display:block;margin-top:2px;font-size:12px;color:var(--muted)}
.daily-briefing-card small{display:block;line-height:1.45;color:var(--el-color-primary-dark-2)}
.daily-briefing p{margin:2px 0;line-height:1.55;font-size:13px;color:var(--muted)}
.daily-briefing-card button{flex:none;font-size:13px;padding:0 8px;color:var(--el-color-primary-dark-2);font-weight:600}
@media(max-width:640px){.risk-radar-actions button{min-height:44px}}
</style>
