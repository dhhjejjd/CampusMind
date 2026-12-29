<script setup lang="ts">
import { ref } from 'vue'
import { displayCopy } from './campusProfile'
import PlanCoach from './PlanCoach.vue'
import type { Context, Scenario } from './planCoach'
import TransferReview from './TransferReview.vue'
import type { BlockedSegment } from './transfers'
import type { Stop, Strategy } from './journey'
import type { BusySlot, Constraints } from './agentJourney'
import { days } from './agentJourney'
import type { PreciseIntent } from './preciseIntent'
import type { PlanSnapshot, SavedStop } from './planReview'
import { shanghai } from './places'
import type { EventRow } from './store'

defineProps<{
  planVisible: boolean
  mode: string
  savedSnapshot?: PlanSnapshot
  savedPlan: SavedStop[]
  catalog: EventRow[]
  events: EventRow[]
  at: number
  busy: boolean
  savingPlan: boolean
  acting: boolean
  loading: boolean
  hasDraft: boolean
  requestPlan?: Constraints
  pausedGoal: boolean
  planContext?: Context
  pickedRoute?: { rows: Stop[]; count: number; walk: number }
  picks: EventRow[]
  prefs: { paused: boolean; interest: string; gap: number; quiet: boolean }
  locked: number[]
  excluded: number[]
  busySlots: BusySlot[]
  planStale: boolean
  planSaved: boolean
  via: string
  exact?: PreciseIntent
  slotsCount: number
  avoidSteps: boolean
  priorPlan?: PlanSnapshot
  comparison?: { kept: SavedStop[]; updated: SavedStop[]; added: SavedStop[]; removed: SavedStop[] }
  priorIssues: { old: SavedStop; reasons: string[] }[]
  patchPlan: { preserveIds: number[]; error?: string }
  solutions?: {
    conflicts: string[]
    disconnected?: boolean
    routes: { rows: Stop[]; count: number; walk: number }[]
    fixed?: number
    error?: string
    counts?: Iterable<[string, number]>
  }
  strategy: Strategy
  choice: number
  distance?: (from: string, to: string) => number | undefined
  beforeRoad: Stop[]
  blockedRoad?: BlockedSegment
}>()

const emit = defineEmits<{
  'update:planVisible': [value: boolean]
  'update:avoidSteps': [value: boolean]
  'update:strategy': [value: Strategy]
  'update:choice': [value: number]
  closePlan: []
  pauseGoal: []
  refreshPlan: []
  openPreferences: []
  openReminder: []
  clearExact: []
  pinStop: [id: number]
  skipStop: [id: number]
  clearLocked: []
  clearExcluded: []
  removeBusySlot: [index: number]
  simulateRoad: [from: string, to: string]
  restoreRoad: []
  previewEvent: [id: number]
  openEvent: [id: number]
  savePersonalPlan: [write: boolean]
  exportPlan: []
  arrangeQuick: [text: string, revisit?: boolean, resumeRevision?: number]
}>()

const scheduleEl = ref<HTMLElement>()
const coach = ref<InstanceType<typeof PlanCoach>>()

function showScenario(scenario: Scenario): boolean {
  return !!coach.value?.show(scenario)
}

defineExpose({ scheduleEl, showScenario })
</script>

<template>
  <section v-if="planVisible && mode === 'regular'" class="consult saved-plan">
    <header>
      已保存的计划 · 不代表报名
      <el-button link @click="emit('update:planVisible', false)">收起计划</el-button>
    </header>
    <template v-if="savedSnapshot?.journey && savedSnapshot.journey.expires > at">
      <p>{{ savedSnapshot.journey.label }} · {{ savedSnapshot.gap }} 分钟转场 · {{ shanghai(savedSnapshot.journey.expires) }} 前可继续</p>
      <el-button
        type="primary"
        :disabled="busy || hasDraft || savingPlan"
        @click="emit('arrangeQuick', '继续上次行程', true, savedSnapshot.revision)"
      >按上次条件继续</el-button>
    </template>
    <p v-else-if="savedSnapshot?.journeyExpired || savedSnapshot?.journey">上次条件已失效，仍可查看原安排。</p>
    <el-button
      v-if="savedPlan.length"
      :disabled="busy || hasDraft || savingPlan"
      @click="emit('arrangeQuick', '重排已保存的计划', true)"
    >检查并重排</el-button>
    <p v-if="!savedPlan.length">还没有保存的活动计划。</p>
    <p v-for="e in savedPlan" :key="e.id">
      {{ displayCopy(e.title) }} · {{ shanghai(e.starts) }} · {{ displayCopy(e.place) }}
      <small v-if="!catalog.some((x) => x.id === e.id && x.revision === e.revision && x.phase === 'live' && x.starts > at)">
        （已变化或已开始，请重新核对）
      </small>
    </p>
  </section>

  <section v-if="requestPlan" ref="scheduleEl" class="consult itinerary-chat" :aria-busy="busy">
    <header>
      <strong>我的行程建议</strong>
      <el-button link :disabled="busy" @click="emit('closePlan')">收起建议</el-button>
    </header>
    <div v-if="pausedGoal" class="consult-actions">
      <span>本轮条件暂存于当前对话，重新核对后继续。</span>
      <el-button :disabled="busy || savingPlan || loading || acting" @click="emit('refreshPlan')">继续安排</el-button>
    </div>
    <template v-else>
      <PlanCoach
        v-if="planContext"
        ref="coach"
        :rows="pickedRoute?.rows ?? []"
        :picks="picks"
        :context="planContext"
        :disabled="busy || savingPlan || acting || loading"
        :quiet="prefs.quiet"
        :locked="locked"
        :stale="planStale"
        :interest="prefs.paused || requestPlan.theme ? '' : prefs.interest"
        :saved="planSaved"
        @pause="emit('pauseGoal')"
        @preferences="emit('openPreferences')"
        @refresh="emit('refreshPlan')"
        @reminder="emit('openReminder')"
        @skip="(id) => emit('skipStop', id)"
      />
      <small>{{ via }} · 校园系统核对余位与步行路线</small>
      <p>
        {{ days[requestPlan.day] }} · {{ requestPlan.period || '全天' }} · {{ requestPlan.theme || '不限主题' }}{{ requestPlan.avoid ? '，排除' + requestPlan.avoid : '' }} · 间隔 {{ requestPlan.gap }} 分钟
      </p>
      <p v-if="!prefs.paused && prefs.interest && !requestPlan.theme">优先安排{{ prefs.interest }}活动。</p>
      <div v-if="exact" class="window-line" aria-label="精确时段">
        <strong>可用时间 · 北京时间</strong>
        <span v-if="exact.departAt">{{ shanghai(exact.departAt) }} {{ exact.from || '' }}出发</span>
        <span v-if="exact.arriveBy">{{ shanghai(exact.arriveBy) }} 前{{ exact.to ? '到' + exact.to : '结束' }}</span>
        <el-button link :disabled="busy || savingPlan" @click="emit('clearExact')">清除精确时段</el-button>
      </div>
      <small v-if="slotsCount">已核对 {{ slotsCount }} 条本机日程。无场馆的时段只核对时间。</small>
      <label>
        <input
          type="checkbox"
          :disabled="busy || savingPlan"
          :checked="avoidSteps"
          @change="emit('update:avoidSteps', ($event.target as HTMLInputElement).checked)"
        />
        避开已标注台阶
      </label>
      <small v-if="avoidSteps">路径中断时不安排连续转场。入口及现场通行条件仍需核实。</small>
      <div v-if="priorPlan && comparison" class="plan-diff">
        <strong>以已保存的第 {{ priorPlan.revision }} 版为基础</strong>
        <p v-for="row in priorIssues" :key="row.old.id">{{ row.old.title }} · {{ row.reasons.join('，') }}</p>
        <template v-if="picks.length">
          <p v-if="comparison.kept.length">保留 · {{ comparison.kept.map((e) => e.title).join('、') }}</p>
          <p v-if="comparison.updated.length">按最新信息调整 · {{ comparison.updated.map((e) => e.title).join('、') }}</p>
          <p v-if="comparison.added.length">新增 · {{ comparison.added.map((e) => e.title).join('、') }}</p>
          <p v-if="comparison.removed.length">移出计划 · {{ comparison.removed.map((e) => e.title).join('、') }}</p>
        </template>
        <small>保留能衔接的原场次，最多新增三场。日期范围外的安排保留原记录。确认前不修改计划。</small>
      </div>
      <p v-if="patchPlan.preserveIds.length">另有 {{ patchPlan.preserveIds.length }} 场保留原记录，未计入本次建议，请核对票夹和变更。</p>
      <p v-if="patchPlan.error" role="alert">{{ patchPlan.error }}</p>
      <div v-if="locked.length" class="consult-actions">
        <el-button
          v-for="id in locked"
          :key="id"
          :disabled="savingPlan || busy"
          @click="emit('pinStop', id)"
        >解锁 · {{ events.find((e) => e.id === id)?.title || priorPlan?.saved.find((e) => e.id === id)?.title || '场次 ' + id }}</el-button>
      </div>
      <p v-if="solutions?.conflicts.length" role="alert">
        忙碌时段与已有票据冲突，请到票夹核对：{{ solutions.conflicts.join('、') }}。未自动退票。
      </p>
      <p v-if="solutions?.disconnected">部分场馆之间缺少可核对的步行路线，已分开推荐。</p>
      <div class="route-strategy" role="group" aria-label="安排偏好">
        <button
          v-for="(label, key) in { interest: '兴趣优先', walk: '少走路', margin: '转场从容' }"
          :key="key"
          type="button"
          :disabled="savingPlan || busy"
          :aria-pressed="strategy === key"
          @click="emit('update:strategy', key)"
        >{{ label }}</button>
      </div>
      <small>
        {{
          strategy === 'interest'
            ? '保留原安排，优先选择感兴趣的活动。'
            : strategy === 'walk'
              ? '优先保留原安排，场次数相同时缩短步行。'
              : '优先保留原安排，场次数相同时减少余量不足五分钟的转场。'
        }}
      </small>
      <TransferReview
        v-if="distance"
        :rows="pickedRoute?.rows ?? []"
        :distance="distance"
        :gap="requestPlan.gap"
        :before="beforeRoad"
        :blocked="blockedRoad"
        @simulate="(from, to) => emit('simulateRoad', from, to)"
        @restore="emit('restoreRoad')"
      />
      <div v-if="solutions?.routes.length" class="route-options">
        <button
          v-for="(r, n) in solutions.routes"
          :key="n"
          :aria-pressed="n === choice"
          :disabled="busy"
          @click="emit('update:choice', n)"
        >
          <strong>{{ n === 0 ? (priorPlan ? '优先保留原安排' : '首选行程') : '备选 ' + n }} · {{ r.count }} 场</strong>
          <span class="route-titles">{{ r.rows.filter((x) => !x.fixed).map((x) => x.title).join(' → ') }}</span>
          <span>{{ r.rows.length > 1 ? '转场约 ' + Math.ceil(r.walk / 60) + ' 分钟' : '无需转场' }}</span>
        </button>
      </div>
      <div v-if="pickedRoute && solutions?.fixed" class="fixed-line">
        已避开报名及有效预留
        <span v-for="e in pickedRoute.rows.filter((x) => x.fixed)" :key="e.id">{{ shanghai(e.starts) }} · {{ displayCopy(e.title) }}</span>
      </div>
      <p v-if="!picks.length" role="status">暂无符合条件的场次。{{ solutions?.error }}</p>
      <div v-for="(e, index) in picks" :key="e.id" class="pick">
        <small>第 {{ index + 1 }} 场 · 余 {{ e.capacity - e.booked - Number(e.offered || 0) }} 席</small>
        <h3><strong>{{ displayCopy(e.title) }}</strong></h3>
        <p>{{ shanghai(e.starts) }} — {{ shanghai(e.ends) }} · {{ displayCopy(e.place) }}</p>
        <div class="consult-actions">
          <el-button type="primary" :disabled="hasDraft || loading || acting || busy" @click="emit('previewEvent', e.id)">预览报名</el-button>
          <el-button @click="emit('openEvent', e.id)">查看详情</el-button>
          <el-button link :disabled="busy" @click="emit('pinStop', e.id)">{{ locked.includes(e.id) ? '解除锁定' : '锁定这场' }}</el-button>
          <el-button link :disabled="busy" @click="emit('skipStop', e.id)">换掉这场</el-button>
        </div>
      </div>
      <div class="consult-actions">
        <el-button
          v-if="picks.length"
          type="primary"
          plain
          :disabled="busy || !!blockedRoad || planStale"
          :loading="savingPlan"
          @click="emit('savePersonalPlan', true)"
        >保存计划</el-button>
        <el-button v-if="picks.length && !blockedRoad && !planStale" link @click="emit('exportPlan')">导出日历</el-button>
        <el-button link @click="emit('savePersonalPlan', false)">查看个人计划</el-button>
      </div>
      <small>已避开接受的岗位时段。仅在确认后更新个人计划，不报名、不占座。未接入教务课表。</small>
      <div class="consult-actions">
        <el-button
          v-for="(slot, i) in busySlots"
          :key="slot.day + slot.period"
          :disabled="busy"
          @click="emit('removeBusySlot', i)"
        >{{ days[slot.day] }}{{ slot.period }}忙碌 ×</el-button>
        <el-button v-if="locked.length" link :disabled="busy" @click="emit('clearLocked')">解除全部锁定</el-button>
        <el-button v-if="excluded.length" link :disabled="busy" @click="emit('clearExcluded')">恢复已排除活动</el-button>
        <el-button
          v-for="x in ['换成明天', '不限时段', '不限主题', '未来七天']"
          :key="x"
          size="small"
          :disabled="busy || hasDraft"
          @click="emit('arrangeQuick', x, false)"
        >{{ x }}</el-button>
      </div>
      <details class="route-note" :open="!picks.length">
        <summary>筛选说明与限制</summary>
        <p v-for="[label, count] in solutions?.counts" :key="label">{{ label }} · {{ count }} 场</p>
        <p>按北京时间的开始时段筛选，最多新增三场。间隔为步行之外的缓冲。跨日相隔至少四小时按重新出发计算。以每秒 1.2 米估算步行，入口或路径未核实时不拼接跨馆行程。已报名与有效预留作为固定日程，不替你取消。</p>
      </details>
      <small>可以追问“改成下午”“间隔半小时”“周五下午有课”或“如果第一场延长半小时呢”。</small>
    </template>
  </section>
</template>

<style scoped>
.consult{padding:16px;border:1px solid var(--line);border-radius:16px;background:var(--surface);margin-bottom:16px;overflow-wrap:anywhere}
.consult header,.consult-actions{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
.consult header{justify-content:space-between;color:var(--el-color-primary);font-size:14px}
.consult p{font-size:14px;line-height:1.6;margin:6px 0}
.consult h3{margin:8px 0}
.consult-actions{margin-top:14px}
.consult-actions .el-button{margin:0}
.itinerary-chat{max-width:920px;margin-inline:auto}
.itinerary-chat small{color:var(--muted);line-height:1.6}
.pick{border-top:1px solid var(--line);margin:16px 0;padding-top:12px}
.plan-diff{border-left:3px solid var(--el-color-primary);background:var(--el-fill-color-light);padding:12px 16px;margin:12px 0;font-size:14px}
.route-strategy{display:flex;gap:4px;flex-wrap:wrap;border-bottom:1px solid var(--line);margin:14px 0 6px}
.route-strategy button{font:inherit;background:none;border:0;padding:9px 12px;border-bottom:2px solid transparent;color:var(--muted);cursor:pointer}
.route-strategy [aria-pressed=true]{border-color:currentColor;color:var(--el-color-primary);font-weight:650}
.window-line{display:flex;gap:8px 14px;align-items:center;flex-wrap:wrap;padding:12px 0;border-block:1px solid var(--line);margin:12px 0;font-size:14px}
.route-options{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(130px,100%),1fr));gap:8px;margin:12px 0}
.route-options button{min-width:0;background:var(--surface);border:1px solid var(--line);font:inherit;font-size:14px;border-radius:12px;color:inherit;text-align:left;padding:12px;cursor:pointer}
.route-options button[aria-pressed=true]{border-color:var(--el-color-primary);color:var(--el-color-primary);background:var(--el-color-primary-light-9)}
.route-options .route-titles{font-weight:600;font-size:14px;line-height:1.45;overflow-wrap:anywhere}
.route-options span,.fixed-line span{display:block;font-size:13px;margin-top:5px}
.route-note,.fixed-line{font-size:13px;color:var(--muted);margin:12px 0;line-height:1.6}
.route-note summary{cursor:pointer}
@media(max-width:720px){
 .itinerary-chat{padding:12px}
 .pick{margin:10px 0;padding-top:8px}
 .consult-actions{margin-top:8px;gap:7px}
 .consult-actions :deep(.el-button){padding-inline:6px}
}
</style>
