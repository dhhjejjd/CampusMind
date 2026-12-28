<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { http } from './http'

type Kind = 'leave' | 'space' | 'eligibility'
type Workflow = {
  id: string
  kind: Kind
  state: string
  revision: number
  title: string
  result: Record<string, any>
  citations: Array<Record<string, any>>
  trace: Array<Record<string, any>>
  sourceMode?: 'live-ai' | 'deterministic-fallback'
  expires: number
  reminderReverted?: boolean
}

const router = useRouter()
const open = ref(false)
const busy = ref(false)
const kind = ref<Kind>('leave')
const workflows = ref<Workflow[]>([])
const current = ref<Workflow>()
const course = ref('高等数学')
const starts = ref('')
const ends = ref('')
const reason = ref<'illness' | 'other'>('illness')
const exam = ref(false)
const query = ref('找一间空闲教室')
const purpose = ref<'' | 'classroom' | 'service_window'>('')
const preferredVenue = ref('')
const courses = ref('2, 92\n3, 84')
const requiredCredits = ref(20)
const grade = ref(2)
const rankPercent = ref(12)
const comprehensiveRankPercent = ref(9)
const exceptionalEvidence = ref(false)
const basicConditions = ref(true)
const selectedVenue = ref('')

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
async function refresh() {
  const { data } = await http.get('/api/agent-workflows')
  workflows.value = data.workflows || []
  if (current.value) current.value = workflows.value.find((x) => x.id === current.value?.id) || current.value
}
async function preview() {
  if (busy.value) return
  busy.value = true
  try {
    const { data } = await http.post('/api/agent-workflows', payload())
    current.value = data
    selectedVenue.value = data.result?.selected?.venue || ''
    await refresh()
    ElMessage.success('草稿已生成，请核对依据、参数和边界后确认')
  } catch (e: any) {
    ElMessage.error(e.response?.data?.error || e.message || '无法生成草稿')
  } finally { busy.value = false }
}
async function transition(action: 'confirm' | 'undo') {
  const item = current.value
  if (!item || busy.value) return
  busy.value = true
  try {
    const { data } = await http.post(`/api/agent-workflows/${action}`, { id: item.id, expectedRevision: item.revision })
    current.value = data
    await refresh()
    ElMessage.success(action === 'confirm' ? '已确认并保存个人提醒' : '已撤回该工作流的本地副作用')
  } catch (e: any) {
    ElMessage.error(e.response?.data?.error || e.message || '操作未完成')
    await refresh().catch(() => {})
  } finally { busy.value = false }
}
function openMap() {
  const path = current.value?.result?.selected?.mapPath
  if (typeof path === 'string' && path.startsWith('/map?')) void router.push(path)
}
const canConfirm = computed(() => current.value?.state === 'draft' && !current.value?.result?.confirmationBlocked)
const canUndo = computed(() => current.value?.state === 'submitted')
const selected = computed(() => {
  const candidates = current.value?.result?.candidates
  if (Array.isArray(candidates) && selectedVenue.value) {
    return candidates.find((item: any) => item.venue === selectedVenue.value) || current.value?.result?.selected || {}
  }
  return current.value?.result?.selected || {}
})
async function chooseCandidate(item: any) {
  selectedVenue.value = item.venue
  // Re-preview so the server-side draft and the map selection stay identical.
  if (kind.value === 'space' && !busy.value) {
    preferredVenue.value = item.venue
    await preview()
  }
}
onMounted(() => {
  resetWindow()
  refresh().catch(() => {})
})
</script>

<template>
  <section class="agent-workflow-panel" aria-label="多工具校园事务闭环">
    <button class="workflow-toggle" type="button" :aria-expanded="open" @click="open = !open">
      <span><b>多工具事务闭环</b><small>请假/缓考、空间路线、学业资助自检</small></span>
      <span>{{ open ? '收起' : '打开' }}</span>
    </button>
    <div v-if="open" class="workflow-body">
      <div class="workflow-tabs" role="tablist" aria-label="选择闭环">
        <button type="button" role="tab" :aria-selected="kind === 'leave'" @click="kind = 'leave'">A 请假 / 缓考</button>
        <button type="button" role="tab" :aria-selected="kind === 'space'" @click="kind = 'space'">B 空间与预约</button>
        <button type="button" role="tab" :aria-selected="kind === 'eligibility'" @click="kind = 'eligibility'">C 学业 / 资助</button>
      </div>
      <div v-if="kind === 'leave'" class="workflow-form">
        <label>课程<input v-model="course" maxlength="100" /></label>
        <label>原因<select v-model="reason"><option value="illness">病假 / 因病缓考</option><option value="other">其他特殊情况</option></select></label>
        <label>开始<input v-model="starts" type="datetime-local" /></label>
        <label>结束<input v-model="ends" type="datetime-local" /></label>
        <label class="workflow-check"><input v-model="exam" type="checkbox" />这是期末考试缓考，不是普通请假</label>
      </div>
      <div v-else-if="kind === 'space'" class="workflow-form">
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
      <button class="workflow-primary" type="button" :disabled="busy" @click="preview">{{ busy ? '正在核对…' : '生成预览与工具轨迹' }}</button>
      <article v-if="current" class="workflow-result" aria-live="polite">
        <header><b>{{ current.title }}</b><span>{{ current.state }} · v{{ current.revision }} · {{ current.sourceMode === 'live-ai' ? '智能检索' : '本地制度依据' }}</span></header>
        <ol class="workflow-trace"><li v-for="item in current.trace" :key="item.tool"><b>{{ item.tool }}</b> {{ item.summary }}</li></ol>
        <p v-if="current.result?.confirmationBlocked" class="workflow-warning">发现冲突，当前草稿不可确认。请先处理已有行程或重新选择时段。</p>
        <section v-if="current.kind === 'space' && current.result?.candidates">
          <h4>候选地点</h4>
          <button v-for="item in current.result.candidates" :key="item.resourceKey" type="button" class="workflow-candidate" :aria-pressed="selected.venue === item.venue" @click="chooseCandidate(item)">
            <b>{{ item.label }}</b><small>{{ item.venuePick }} · {{ item.route.from }} → {{ item.route.to }}</small>
          </button>
          <p>{{ selected.boundary }}</p>
        </section>
        <section v-if="current.kind === 'eligibility'">
          <p>核算学分 {{ current.result.calculatedCredits }}，平均绩点 {{ current.result.gpa }}，初筛结果：{{ current.result.eligibleForApplication ? '可准备申请材料，仍须学校审核' : '当前存在缺口' }}</p>
          <ul><li v-for="item in current.result.checklist" :key="item.id"><b>{{ item.label }}：{{ item.status }}</b> {{ item.detail }}</li></ul>
        </section>
        <details><summary>查看 {{ current.citations.length }} 条制度依据</summary><ul><li v-for="item in current.citations" :key="item.clauseId"><b>{{ item.clauseId }} · {{ item.article }}</b> {{ item.text }}</li></ul></details>
        <p class="workflow-boundary">{{ current.result.honestBoundary || current.result.decisionBoundary || current.result.reservationBoundary }}</p>
        <div class="workflow-actions">
          <button v-if="canConfirm" type="button" :disabled="busy" @click="transition('confirm')">确认并保存本地副作用</button>
          <button v-if="canUndo" type="button" :disabled="busy" @click="transition('undo')">一键撤回</button>
          <button v-if="selected.mapPath" type="button" @click="openMap">在 3D 地图查看路线</button>
        </div>
      </article>
      <details v-if="workflows.length" class="workflow-history"><summary>最近 {{ workflows.length }} 条工作流</summary><button v-for="item in workflows.slice(0, 6)" :key="item.id" type="button" @click="current = item"><b>{{ item.title }}</b><span>{{ item.state }} · v{{ item.revision }}</span></button></details>
    </div>
  </section>
</template>

<style scoped>
.agent-workflow-panel{margin:10px 0;border:1px solid var(--el-border-color);border-radius:14px;background:var(--el-bg-color)}
.workflow-toggle{width:100%;min-height:52px;border:0;background:transparent;color:inherit;display:flex;align-items:center;justify-content:space-between;padding:9px 14px;text-align:left;cursor:pointer}
.workflow-toggle span:first-child{display:grid;gap:2px}.workflow-toggle small{color:var(--el-text-color-secondary)}
.workflow-body{padding:4px 14px 14px;border-top:1px solid var(--el-border-color-lighter)}
.workflow-tabs{display:flex;gap:6px;overflow:auto;padding:9px 0}.workflow-tabs button,.workflow-actions button,.workflow-primary,.workflow-candidate{min-height:44px;border:1px solid var(--el-border-color);border-radius:9px;background:var(--el-fill-color-blank);color:inherit;padding:8px 12px;cursor:pointer}
.workflow-tabs button[aria-selected=true]{border-color:var(--el-color-primary);color:var(--el-color-primary);font-weight:700}
.workflow-form{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:9px}.workflow-form label{display:grid;gap:4px;font-size:13px}.workflow-form label.wide{grid-column:1/-1}.workflow-form input,.workflow-form select,.workflow-form textarea{width:100%;box-sizing:border-box;border:1px solid var(--el-border-color);border-radius:8px;background:var(--el-fill-color-blank);color:inherit;padding:8px;font:inherit}.workflow-check{display:flex!important;align-items:center;gap:7px}.workflow-check input{width:auto}.workflow-primary{margin-top:10px;background:var(--el-color-primary);border-color:var(--el-color-primary);color:white}.workflow-boundary{font-size:12px;color:var(--el-text-color-secondary);line-height:1.55}.workflow-result{margin-top:12px;border-top:1px solid var(--el-border-color-lighter);padding-top:10px}.workflow-result header{display:flex;justify-content:space-between;gap:8px}.workflow-trace{padding-left:20px}.workflow-warning{padding:9px;border-radius:8px;background:var(--el-color-warning-light-9);color:var(--el-color-warning-dark-2)}.workflow-candidate{display:grid;width:100%;text-align:left;margin:5px 0}.workflow-candidate[aria-pressed=true]{border-color:var(--el-color-primary);box-shadow:0 0 0 2px color-mix(in srgb,var(--el-color-primary) 18%,transparent)}.workflow-actions{display:flex;flex-wrap:wrap;gap:7px;margin-top:9px}.workflow-history{margin-top:10px}.workflow-history button{display:flex;justify-content:space-between;width:100%;min-height:44px;border:0;background:transparent;color:inherit;text-align:left;cursor:pointer}
@media(max-width:640px){.workflow-form{grid-template-columns:1fr}.workflow-form label.wide{grid-column:auto}}
</style>
