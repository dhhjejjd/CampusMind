<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { CalendarClock, RefreshCw, ChevronDown } from 'lucide-vue-next'
import { http } from './http'
import { shanghai } from './places'

const props = defineProps<{
  owner: string
  workflowBusy: boolean
  todo?: (text: string) => boolean
}>()
const emit = defineEmits<{ review: [target: string, type: 'workflow' | 'batch'] }>()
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
type DailyBriefing = { empty: boolean; cards: DailyActionCard[] }
const dailyBriefing = ref<DailyBriefing>()
const dailyBriefingOpen = ref(true)
const briefingFailure = ref(false)
const briefingLoading = ref(false)
let dailyBriefingSeq = 0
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
watch(() => props.owner, () => {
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
  if (!props.owner || props.workflowBusy || !dailyBriefing.value?.cards.includes(card) || !dailyActionLabel(card)) return
  const { type, target } = card.action
  if (type === 'todo') {
    if (!props.todo?.('查看待办')) ElMessage.warning('待办面板暂不可用，请稍后重试。')
  } else if (type === 'map') {
    const route = dailyMapTarget(target)
    if (route) void router.push(route)
  } else if (type === 'batch' || type === 'workflow') {
    emit('review', target, type)
  }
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
.daily-briefing-card{min-width:0;justify-content:space-between;padding:8px 10px;border-radius:10px;background:var(--el-fill-color-lighter);font-size:14px}
.daily-briefing-card time{display:block;margin-top:2px;font-size:12px;color:var(--muted)}
.daily-briefing-card small{display:block;line-height:1.45;color:var(--el-color-primary-dark-2)}
.daily-briefing p{margin:2px 0;line-height:1.55;font-size:13px;color:var(--muted)}
.daily-briefing-card button{flex:none;font-size:13px;padding:0 8px;color:var(--el-color-primary-dark-2);font-weight:600}
</style>
