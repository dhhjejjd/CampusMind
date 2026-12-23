<script setup lang="ts">
import { computed, onDeactivated, ref, shallowRef, useId, watch, watchEffect } from 'vue'
import { CalendarClock, ChevronDown, CircleCheck, TriangleAlert } from 'lucide-vue-next'
import { useCampus } from '../../services/store'
import { manualSlot } from '../../services/calendarImport'
import { restoreCalendar } from '../../services/calendarMemory'
import { checkWishTime, wishTickets, type BusyTime } from '../../services/wishTime'

const props = defineProps<{ uid: string; busy:boolean; wish: { id: number | string; slot_a: number; slot_b: number; mine: {slot_no:number;answer:string}[] } }>()
const emit = defineEmits<{vote:[slot:number,answer:string]}>()
const answers = [{value:'yes',text:'可以'},{value:'maybe',text:'待定'},{value:'no',text:'不可以'}]
const picked = (slot:number,answer:string)=>props.wish.mine.some(v=>v.slot_no===slot && v.answer===answer)
const campus = useCampus()
const panelId = useId()
const personal = computed(() => !!props.uid && campus.user === props.uid &&
  campus.role === 'student' && !sessionStorage.getItem('zx-grant'))
const open = ref(false)
const saved = shallowRef<BusyTime[]>()
const start = ref(''), end = ref('')
const before = ref<number | ''>(10), after = ref<number | ''>(10)
const tickets = shallowRef<BusyTime[]>([])

function clear() {
  saved.value = undefined
  start.value = end.value = ''
  before.value = after.value = 10
}
function close() {
  open.value = false
  clear()
}
watch([personal, () => props.uid, () => props.wish.id], close, { flush: 'sync' })
onDeactivated(close)
// Recheck the local snapshot when the next pending seat offer expires.
watchEffect(cleanup => {
  if (!open.value) { tickets.value = []; return }
  let timer: number | undefined
  function update() {
    const now = (campus.synced + performance.now()) / 1000
    tickets.value = wishTickets(campus.events, campus.tickets, now)
    let next = Infinity
    for (const ticket of campus.tickets) {
      if (ticket.state === 'offered' && ticket.expires > now) next = Math.min(next, ticket.expires)
    }
    if (Number.isFinite(next))
      timer = window.setTimeout(update, Math.min(2147483647, Math.ceil((next - now) * 1000)))
  }
  update()
  cleanup(() => window.clearTimeout(timer))
})

function readSaved() {
  if (!personal.value || sessionStorage.getItem('zx-grant')) return close()
  saved.value = (restoreCalendar(props.uid) ?? []).map(({ starts, ends }) =>
    ({ starts, ends, source: '本标签页' }))
}
const check = computed(() => {
  const a = before.value, b = after.value
  if (a === '' || b === '' || !Number.isSafeInteger(a) || !Number.isSafeInteger(b) || a < 0 || b < 0)
    return { error: '请用非负整数填写场前和场后的转场分钟数。' }
  const times = [Number(props.wish.slot_a), Number(props.wish.slot_b)]
  if (times.some(t => !Number.isSafeInteger(t) || t <= 0 || !Number.isFinite(new Date((t + 3600) * 1000).getTime())))
    return { error: '候选时间不完整，请刷新提案。' }
  const busy = [...tickets.value, ...(saved.value ?? [])]
  if (start.value || end.value) {
    try {
      busy.push({ ...manualSlot(start.value, end.value), source: '手动输入' })
    } catch (e) {
      return { error: e instanceof Error ? e.message : '请核对忙碌时间。' }
    }
  }
  return { rows: times.map(t => checkWishTime(t, a, b, busy)) }
})
const labels = { conflict: '时间冲突', tight: '转场不足', clear: '暂未发现冲突' }
function range(row: { starts: number; ends: number }) {
  const stamp = (t: number) => new Date((t + 28800) * 1000).toISOString()
    .slice(0, t % 60 ? 19 : 16).replace('T', ' ')
  const a = stamp(row.starts), b = stamp(row.ends)
  return a + ' – ' + (a.slice(0, 10) === b.slice(0, 10) ? b.slice(11) : b)
}
</script>

<template>
  <div v-if="personal" class="time-check" data-wish-time>
    <button type="button" data-time-toggle :aria-expanded="open" :aria-controls="open ? panelId : undefined"
      @click="open ? close() : open = true">
      <CalendarClock aria-hidden="true" />核对我的时间<ChevronDown aria-hidden="true" />
    </button>
    <div v-if="open" :id="panelId" class="time-body">
      <p>每场 60 分钟，均为北京时间。仅在本机核对，不上传时段，也不会替你投票。</p>
      <p class="muted">已纳入票夹 {{ tickets.length }} 场，含有效候补邀请。未自动读取课表，安排可能不完整。</p>
      <div class="tools">
        <button type="button" data-time-read @click="readSaved">读取本标签页的忙碌时段</button>
        <button type="button" data-time-clear @click="clear">清除本次输入</button>
      </div>
      <p class="muted" role="status">
        {{ saved === undefined ? '仅可读取你在「我的日历」中勾选保留的时段。'
          : saved.length ? '已读取本标签页保留的 ' + saved.length + ' 段忙碌时间。'
          : '本标签页没有可读取的时段，可在下方手动输入。' }}
      </p>
      <details>
        <summary>补充忙碌时间或调整转场时间</summary>
      <div class="fields">
        <label>忙碌开始（可选）<input type="datetime-local" autocomplete="off" data-time-start v-model="start" /></label>
        <label>忙碌结束（可选）<input type="datetime-local" autocomplete="off" data-time-end v-model="end" /></label>
      </div>
      <div class="fields transfers">
        <label>场前转场（分钟）<input type="number" min="0" step="1" inputmode="numeric" data-time-before v-model="before" /></label>
        <label>场后转场（分钟）<input type="number" min="0" step="1" inputmode="numeric" data-time-after v-model="after" /></label>
      </div>
      </details>
      <p v-if="check.error" role="alert">{{ check.error }}</p>
      <div v-else class="results" aria-live="polite">
        <div v-for="(row, index) in check.rows" :key="index" class="result"
          :data-time-slot="index + 1" :data-state="row.state">
          <div class="heading">
            <strong>{{ index===0?'A':'B' }} 场</strong>
            <span><CircleCheck v-if="!row.hits.length" aria-hidden="true" /><TriangleAlert v-else aria-hidden="true" />
              {{ labels[row.state] }}</span>
          </div>
          <div class="range">{{ range(row) }}</div>
          <ul v-if="row.hits.length">
            <li v-for="(hit, i) in row.hits" :key="i">
              <strong>{{ hit.reason }}</strong> · {{ hit.source }}
              <div class="range">{{ range(hit) }}</div>
            </li>
          </ul>
          <p class="muted">{{ row.state === 'conflict' ? '请核对其他安排，或考虑另一场。'
            : row.state === 'tight' ? '请确认路程，按实际需要调整转场时间。'
            : '请再对照课表和其他约定后自行投票。' }}</p>
          <div class="ballot" role="group" :aria-label="(index===0?'A':'B')+' 场投票'">
            <button v-for="answer in answers" :key="answer.value" type="button"
              :data-vote="answer.value" :aria-pressed="picked(index+1,answer.value)"
              :disabled="busy || picked(index+1,answer.value)" @click="emit('vote',index+1,answer.value)">
              {{ picked(index+1,answer.value)?'✓ ':'' }}{{answer.text}}
            </button>
          </div>
        </div>
      </div>
      <p class="muted">点选即投票，✓ 为已选意向。想改票时直接选其他选项。</p>
    </div>
  </div>
</template>

<style scoped>
.time-body summary { cursor:pointer; padding:12px 0; font-weight:600; }
.time-body .ballot { display:flex; flex-wrap:wrap; gap:5px; margin-top:10px; }
.time-body .ballot button { flex:auto; margin:0; padding:6px; font-size:14px; }
.time-body .ballot button[aria-pressed=true] { opacity:1; color:#fff; background:var(--el-color-primary); border-color:transparent; }
.time-body .results + p { margin-top:10px; }
.time-check { min-width: 0; font-size: 14px; overflow-wrap: anywhere; }
.time-check [data-time-toggle], .heading span { display: inline-flex; align-items: center; gap: 7px; }
.time-check [aria-expanded=true] svg:last-child { transform: rotate(180deg); }
.time-body { margin: 6px 0 12px; padding: clamp(10px, 2vw, 18px); border-radius: 14px; background: var(--soft); }
.time-body p { margin: 3px 0; }
.muted { color: var(--muted); }
.tools, .heading { display: flex; align-items: center; flex-wrap: wrap; gap: 4px; }
.tools { margin-top: 6px; }
.time-body .tools button { margin-right: 0; white-space: normal; }
.fields, .results { display: grid; gap: 10px; margin-top: 12px; grid-template-columns: repeat(auto-fit, minmax(min(100%, 235px), 1fr)); }
.transfers { grid-template-columns: repeat(auto-fit, minmax(min(100%, 136px), 1fr)); }
.fields label { min-width: 0; grid-template-columns: minmax(0, 1fr); }
.time-body .fields input { width: 100%; min-width: 0; padding: 9px 6px; margin: 0; color: var(--ink); }
.result { min-width: 0; background: var(--surface); border: 1px solid var(--line); border-radius: 10px; padding: 12px; }
.heading { justify-content: space-between; }
.heading span { color: var(--el-color-primary); font-weight: 600; }
.heading svg { width: 16px; height: 16px; }
[data-state=conflict] .heading span { color: #b63736; }
[data-state=tight] .heading span { color: #915305; }
html.dark .result:not([data-state=clear]) .heading span { color: #ffbd84; }
.range { font-variant-numeric: tabular-nums; margin: 4px 0; }
.result ul { list-style: none; margin: 8px 0; padding: 0; max-height: 10rem; overflow: auto; }
.result li { border-top: 1px solid var(--line); padding-top: 7px; }
.result li .range { font-size: 13px; color: var(--muted); }
</style>
