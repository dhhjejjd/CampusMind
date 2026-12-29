<script setup lang="ts">
import { displayCopy } from "./campusProfile"
import { computed, onActivated, onBeforeUnmount, onDeactivated, onMounted, ref, watch } from 'vue'
import { preferences } from './preferences'
import { exercises, isConcept } from './practice'
import { useRouter } from 'vue-router'
import { useCampus } from './store'
import { form, sessionHeaders } from './http'
import { shanghai } from './places'
import { displayVenue } from './campusProfile'
import PlanPulse from './PlanPulse.vue'
import { ArrowRight, BellRing, BookOpen, CalendarClock, CheckCircle2, ShieldAlert, Sparkles } from 'lucide-vue-next'

const props = defineProps<{ now: number }>()
const emit = defineEmits<{ review: [] }>()
const s = useCampus()
const router = useRouter()
const pick = ref<any>()
const suggestion = computed(()=>s.catalog.find(e=>e.id===pick.value?.id && e.phase==='live' &&
  e.starts===pick.value.epoch && e.starts>props.now && e.deadline>props.now &&
  e.capacity>e.booked+Number(e.offered||0) && !activeTickets.value.some(t=>t.event?.id===e.id ||
    (t.event!.starts<e.ends && e.starts<t.event!.ends))))
const memory = ref<any>(null)
const memoryFailed = ref(false)

const now = computed(() => props.now)
const activeTickets = computed(() =>
  s.tickets
    .filter((ticket) => ['booked', 'in', 'offered'].includes(ticket.state) && (ticket.state!=='offered'||Number(ticket.expires)>now.value))
    .map((ticket) => ({ ticket, event: s.events.find((event) => event.id === ticket.event_id) }))
    .filter((row) => row.event && row.event.phase === 'live' && row.event.ends > now.value),
)
const next = computed(() =>
  activeTickets.value
    .filter((row) => row.ticket.state === 'booked' || row.ticket.state === 'in')
    .sort((a, b) => a.event!.starts - b.event!.starts)[0],
)
const offered = computed(() => activeTickets.value.filter((row) => row.ticket.state === 'offered'))
const unreadNotices = computed(() => s.notices.filter((notice) => !Number(notice.is_read)).length)
const conflicts = computed(() => {
  const rows = activeTickets.value
    .filter((row) => row.ticket.state === 'booked' || row.ticket.state === 'in')
    .sort((a, b) => a.event!.starts - b.event!.starts)
  const pairs: { a: any; b: any }[] = []
  for (let i = 0; i < rows.length; i += 1) {
    for (let j = i + 1; j < rows.length; j += 1) {
      if (rows[i].event!.starts < rows[j].event!.ends && rows[j].event!.starts < rows[i].event!.ends) {
        pairs.push({ a: rows[i].event, b: rows[j].event })
      }
    }
  }
  return pairs
})
const dueMemory = computed(() => {
  const items = Array.isArray(memory.value?.items) ? memory.value.items : []
  return items.find((item: any) => Number(item.due_at) <= now.value) || items[0]
})
const cards = computed(() => {
  const nextRow = next.value
  const conflict = conflicts.value[0]
  return [
    {
      key: 'window',
      eyebrow: '时间窗推荐',
      title: suggestion.value?.title ?? (nextRow ? nextRow.event!.title : '今天还有哪些空档？'),
      text: suggestion.value ? `${shanghai(suggestion.value.starts)} · ${displayVenue(suggestion.value.place)} · ${pick.value.reason}，${pick.value.schedule}` : nextRow
        ? `${shanghai(nextRow.event!.starts)} · ${displayVenue(nextRow.event!.place)}`
        : '当前没有已确认的下一场安排，可以让小知按兴趣寻找活动。',
      action: suggestion.value ? '查看推荐' : nextRow ? '查看行程' : '让小知安排',
      route: suggestion.value ? '/events?id='+suggestion.value.id : nextRow ? `/events?id=${nextRow.event!.id}` : '',
      mapRoute: (() => {
        const dest = suggestion.value?.place || nextRow?.event?.place || ''
        if (!dest) return ''
        const from = suggestion.value && nextRow?.event?.place && nextRow.event.place !== dest ? nextRow.event.place : '北门'
        return `/map?view=3d&venue=${encodeURIComponent(dest)}&from=${encodeURIComponent(from)}&dest=${encodeURIComponent(dest)}&tour=1`
      })(),
      ask: suggestion.value || nextRow ? '' : '帮我安排今天的时间窗',
      icon: CalendarClock,
    },
    {
      key: 'conflict',
      eyebrow: '冲突预警',
      title: conflict ? '发现两场时间重叠' : '当前未发现时间冲突',
      text: conflict
        ? `${conflict.a.title} 与 ${conflict.b.title} 的时间窗重叠，请核对后再决定。`
        : '仅基于已同步的报名记录检查；未同步的日历不会被视为已核对。',
      action: conflict ? '核对两场' : '检查我的计划',
      route: conflict ? `/events?id=${conflict.a.id}` : '/events?wallet=1&calendar=1',
      ask: '',
      icon: ShieldAlert,
    },
    {
      key: 'confirm',
      eyebrow: '待确认通知',
      title: offered.value.length
        ? `${offered.value.length} 个候补席位等待确认`
        : unreadNotices.value
          ? `${unreadNotices.value} 条校园通知待查看`
          : '目前没有待确认事项',
      text: offered.value.length
        ? `${offered.value[0].event!.title} · 请在保留时间内核对席位。`
        : unreadNotices.value
          ? '通知内容可能影响时间、地点或报名状态，点开后再决定。'
          : '所有确认动作都会由你亲自点击，不会静默代操作。',
      action: offered.value.length || unreadNotices.value ? '去核对' : '打开通知',
      route: offered.value.length ? '/events?wallet=1' : '/notices',
      ask: '',
      icon: BellRing,
    },
    {
      key: 'review',
      eyebrow: '复习笔记续读',
      title: dueMemory.value ? (isConcept(dueMemory.value.concept) ? exercises[dueMemory.value.concept as keyof typeof exercises].label : '继续上次复习') : '把资料变成下一次复习',
      text: memoryFailed.value
        ? '复习本暂时未同步，可先进入隐私库整理资料。'
        : dueMemory.value
          ? `建议复习 · ${shanghai(Number(dueMemory.value.due_at))}`
          : memory.value
            ? '复习本暂无待到期记录，可以继续整理一篇笔记。'
            : '正在读取账号复习本，不会把资料正文放进首页。',
      action: dueMemory.value ? '继续复习' : '打开隐私库',
      route: dueMemory.value ? '/chat?memory=1' : '/knowledge?section=personal',
      ask: '',
      icon: BookOpen,
    },
  ]
})
const bubbles = [
  '帮我安排今天',
  '检查下一场冲突',
  '有适合我的活动吗',
  '帮我整理一段笔记',
  '处理待确认邀请',
  '继续上次复习',
]

function ask(text: string) {
  window.dispatchEvent(new CustomEvent('zx-home-send', { detail: { text, keep: () => undefined, clear: () => undefined } }))
}

function open(card: (typeof cards.value)[number]) {
  if (card.ask) ask(card.ask)
  else if (card.route) router.push(card.route)
}

async function loadMemory() {
  const gen = ++generation, owner = s.user
  if (s.role !== 'student' || !s.user) return
  memoryFailed.value = false
  try {
    const headers = { ...(await sessionHeaders()), 'X-Study-Account': encodeURIComponent(s.user) }
    if (gen !== generation || owner !== s.user) return
    const pref = preferences(owner)
    void fetch('/compat/student-chat?view=today&paused='+(pref.paused?'1':'0')+'&gap='+Number(pref.gap),{headers,cache:'no-store'})
      .then(r=>r.ok?r.json():null).then(data=>{if(gen===generation && owner===s.user)pick.value=data?.picks?.[0]})
      .catch(()=>{if(gen===generation)pick.value=undefined})
    const response = await fetch('/compat/study-help', {
      method: 'POST',
      headers: { ...headers, 'Content-Type': 'application/x-www-form-urlencoded' },
      body: form({ action: 'memory' }),
      cache: 'no-store',
    })
    if (!response.ok) throw new Error(String(response.status))
    const data = await response.json()
    if (gen === generation && owner === s.user) memory.value = data
  } catch {
    if (gen === generation) {memory.value = null; memoryFailed.value = true}
  }
}

let generation = 0
function clearMemory(){generation++;pick.value=undefined;memory.value=null;memoryFailed.value=false}
watch(()=>[s.user,s.role],()=>{clearMemory();void loadMemory()},{flush:'sync'})
onMounted(()=>{void loadMemory()})
onActivated(()=>{void loadMemory()})
onDeactivated(clearMemory)
onBeforeUnmount(clearMemory)
</script>

<template>
  <section class="today-copilot" aria-label="今日副驾驶">
    <header class="copilot-head">
      <div>
        <p class="copilot-kicker"><Sparkles :size="14" /> 今日副驾驶 · 由已同步状态生成</p>
        <h1>{{ conflicts.length ? '先核对重叠的安排' : offered.length ? '有席位等你确认' : suggestion ? '今天有一场活动适合你的空档' : '今天，先看这几件事' }}</h1>
      </div>
      <span class="copilot-status"><CheckCircle2 :size="15" /> {{ s.synced ? '已同步' : '等待同步' }}</span>
    </header>
    <PlanPulse :now="now" @review="emit('review')" />
    <div class="copilot-grid">
      <article v-for="card in cards" :key="card.key" class="copilot-card">
        <div class="copilot-card-top">
          <component :is="card.icon" :size="18" aria-hidden="true" />
          <span>{{ card.eyebrow }}</span>
        </div>
        <h2>{{ displayCopy(card.title) }}</h2>
        <p>{{ displayCopy(card.text) }}</p>
        <div class="copilot-card-actions"><button type="button" @click="open(card)">{{ card.action }} <ArrowRight :size="15" /></button><button v-if="'mapRoute' in card && card.mapRoute" type="button" class="copilot-3d" @click="router.push(card.mapRoute)">3D 路线 <ArrowRight :size="14" /></button></div>
      </article>
    </div>
    <div class="copilot-bubbles" aria-label="情境快捷气泡">
      <span class="copilot-bubble-label">一键情境</span>
      <button v-for="text in bubbles" :key="text" type="button" @click="ask(text)">{{ text }} <ArrowRight :size="14" /></button>
    </div>
  </section>
</template>

<style scoped>
.today-copilot {
  margin: 0 0 20px;
}
.copilot-head {
  display: flex;
  align-items: end;
  justify-content: space-between;
  gap: 14px;
  margin: 0 0 12px;
}
.copilot-kicker {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  margin: 0 0 5px;
  color: var(--el-color-primary);
  font-size: 12.5px;
  font-weight: 650;
  letter-spacing: .04em;
}
.copilot-head h1 {
  margin: 0;
  font-size: clamp(21px, 2.5vw, 30px);
  line-height: 1.26;
  letter-spacing: -0.025em;
}
.copilot-status {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 5px 11px;
  border: 1px solid var(--line);
  border-radius: 999px;
  background: var(--surface);
  color: var(--muted);
  font-size: 12.5px;
  font-weight: 550;
  white-space: nowrap;
}
.copilot-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 12px;
  margin: 0 0 14px;
}
.copilot-card {
  display: flex;
  min-height: 184px;
  flex-direction: column;
  padding: 16px;
  border: 1px solid var(--line);
  border-radius: 16px;
  background: var(--surface);
  box-shadow: var(--elevation);
  transition: transform .18s ease, border-color .18s ease, box-shadow .18s ease;
}
.copilot-card:hover {
  transform: translateY(-2px);
  border-color: color-mix(in srgb, var(--el-color-primary) 42%, var(--line));
  box-shadow: 0 10px 26px rgba(23, 44, 87, 0.1);
}
:global(html.dark) .copilot-card:hover {
  box-shadow: 0 10px 26px rgba(0, 0, 0, 0.32);
}
.copilot-card-top {
  display: inline-flex;
  align-items: center;
  align-self: flex-start;
  gap: 6px;
  padding: 4px 9px;
  border-radius: 999px;
  background: var(--soft);
  color: var(--el-color-primary);
  font-size: 12px;
  font-weight: 650;
  letter-spacing: .03em;
}
.copilot-card h2 {
  margin: 13px 0 7px;
  font-size: 16px;
  font-weight: 700;
  line-height: 1.42;
  letter-spacing: -0.01em;
}
.copilot-card p {
  flex: 1;
  margin: 0 0 14px;
  color: var(--muted);
  font-size: 13px;
  line-height: 1.66;
}
.copilot-card-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
.copilot-card-actions button {
  flex: 1 1 auto;
}
.copilot-card button,
.copilot-bubbles button {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 5px;
  min-height: 44px;
  padding: 7px 12px;
  border: 1px solid var(--line);
  border-radius: 11px;
  background: transparent;
  color: var(--el-color-primary);
  cursor: pointer;
  font: inherit;
  font-size: 13px;
  font-weight: 600;
  transition: background .15s ease, border-color .15s ease, color .15s ease, transform .15s ease;
}
.copilot-card button.copilot-3d {
  background: var(--action);
  border-color: var(--action);
  color: #fff;
  box-shadow: 0 4px 12px rgba(96, 75, 198, 0.24);
}
.copilot-card button.copilot-3d:hover {
  background: #4c389d;
  border-color: #4c389d;
  color: #fff;
  transform: translateY(-1px);
}
.copilot-card button:hover,
.copilot-bubbles button:hover {
  background: var(--soft);
  border-color: color-mix(in srgb, var(--el-color-primary) 38%, var(--line));
}
.copilot-bubbles button:hover {
  transform: translateY(-1px);
  box-shadow: 0 4px 12px rgba(23, 44, 87, 0.08);
}
.copilot-card button:focus-visible,
.copilot-bubbles button:focus-visible {
  outline: 2px solid var(--focus);
  outline-offset: 2px;
}
.copilot-bubbles {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}
.copilot-bubble-label {
  margin-right: 4px;
  color: var(--muted);
  font-size: 12px;
  font-weight: 650;
  letter-spacing: .04em;
}
.copilot-bubbles button {
  min-height: 44px;
  padding-inline: 15px;
  border-radius: 999px;
  background: var(--surface);
  border-color: var(--line);
}
@media (max-width: 1024px) {
  .copilot-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}
@media (max-width: 640px) {
  .copilot-head {
    align-items: start;
    flex-direction: column;
    gap: 8px;
  }
  .copilot-grid {
    grid-template-columns: 1fr;
    gap: 10px;
  }
  .copilot-card {
    min-height: 0;
    padding: 15px;
  }
}
@media (prefers-reduced-motion: reduce) {
  .copilot-card,
  .copilot-card button,
  .copilot-bubbles button {
    transition: none;
  }
  .copilot-card:hover,
  .copilot-card button.copilot-3d:hover,
  .copilot-bubbles button:hover {
    transform: none;
  }
}
</style>
