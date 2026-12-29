import { computed, ref, watch, type Ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { useCampus, type EventRow } from './store'
import { themes, topic } from './places'
import { badgeFor, indexTickets, pocketAliases, pocketFor, pocketTabs, ticketDays } from './ticketView'
import { EVENT_PHASES, buildMonthGrid, dayIndex, dayStamp } from './eventsHelpers'

// Catalog, wallet and gate views use the same clock and indexed live tickets.
export function useEventCatalog(now: Readonly<Ref<number>>) {
  const s = useCampus()
  const route = useRoute()
  const router = useRouter()
  const moreFilters = ref(false)
  const q = ref(''),
    venue = ref(''),
    phase = ref(''),
    page = ref(1),
    archive = ref(false),
    dayFilter = ref(0),
    period = ref(''),
    theme = ref(''),
    free = ref(false),
    sortBy = ref('time'),
    exactDate = ref(''),
    month = ref(0),
    calendarOpen = ref(false),
    onlySaved = ref(false),
    saved = ref<number[]>([]),
    pocket = ref('all'),
    ticketSearch = ref(false)

  const phases = EVENT_PHASES
  const queue = computed(() => route.query.tasks === '1' && ['club', 'admin'].includes(s.role))
  const wallet = computed(() => route.query.wallet === '1' && s.role === 'student')
  const gate = computed(() => s.role === 'gate' && route.query.gate === '1')
  const ticketIndex = computed(() => indexTickets(s.tickets))
  const ticket = (e: EventRow) => ticketIndex.value.get(e.id)
  const archived = computed(() => s.events.filter((e) => Number(e.public_catalog) === 0 && ticket(e)))
  const terminal = (e: EventRow) => ['ended', 'cancelled'].includes(e.phase) || e.ends <= now.value
  const full = (e: EventRow) => Number(e.booked) + Number(e.offered || 0) >= e.capacity
  const available = (e: EventRow) => e.phase === 'live' && !terminal(e) && now.value >= Number(e.register_at || 0) && now.value < e.deadline

  function dateMatch(e: EventRow) {
    if (wallet.value || !dayFilter.value) return true
    if (dayFilter.value === 2) return !terminal(e) && dayIndex(e.starts) === dayIndex(now.value) + 1
    const offset = dayIndex(e.starts) - dayIndex(now.value)
    return !terminal(e) && offset >= 0 && offset < dayFilter.value
  }
  function shiftMatch(e: EventRow) {
    return (
      e.can_checkin &&
      e.phase === 'live' &&
      Number(e.gate_stop) > now.value &&
      dateMatch(e) &&
      (!venue.value || e.place === venue.value) &&
      [e.title, e.entrance, e.place].join(' ').toLowerCase().includes(q.value.trim().toLowerCase())
    )
  }
  const shifts = computed(() => s.catalog.filter(shiftMatch))
  const gateActive = computed(() => shifts.value.filter((e) => Number(e.gate_start) <= now.value).length)
  const shiftTabs = computed(() => [
    { key: '', label: '全部任务', count: shifts.value.length },
    { key: 'active', label: '核验中', count: gateActive.value },
    { key: 'later', label: '待开放', count: shifts.value.length - gateActive.value },
  ])
  function group(e: EventRow) {
    if (queue.value) return e.phase
    if (gate.value) return now.value < Number(e.gate_start) ? 'later' : 'active'
    if (e.phase === 'cancelled') return 'cancelled'
    if (terminal(e)) return 'ended'
    if (wallet.value) return ticket(e)?.state === 'offered' && ticket(e).expires <= now.value ? 'expired' : ticket(e)?.state
    if (s.role === 'student') return ticket(e) ? 'mine' : available(e) ? (full(e) ? 'wait' : 'open') : now.value < Number(e.register_at) ? 'scheduled' : 'closed'
    return e.phase
  }
  const options = computed<Record<string, string>>(() =>
    wallet.value
      ? { offered: '待确认', booked: '已报名', waiting: '候补中', in: '已签到', expired: '邀请已过期', ended: '已结束', cancelled: '已取消' }
      : s.role === 'student'
        ? { open: '可报名', wait: '可候补', mine: '已参与', scheduled: '未开放', closed: '报名截止', ended: '已结束', cancelled: '已取消' }
        : queue.value
          ? { draft: '草稿', pending: '待审核', rejected: '已退回' }
          : phases,
  )
  function overlap(c: EventRow, e: EventRow) {
    const t = ticket(e)
    return (
      c.id !== e.id &&
      !terminal(c) &&
      !terminal(e) &&
      e.starts < c.ends &&
      c.starts < e.ends &&
      (['booked', 'in'].includes(t?.state) || (t?.state === 'offered' && t.expires > now.value))
    )
  }
  function matches(e: EventRow) {
    if (s.role !== 'student') return true
    if (exactDate.value && dayStamp(e.starts) !== exactDate.value) return false
    if (wallet.value) return true
    const hour = Math.floor((e.starts + 28800) / 3600) % 24
    return (
      (!period.value || period.value === (hour < 12 ? '上午' : hour < 18 ? '下午' : '晚上')) &&
      (!theme.value || themes[topic(e.title)] === theme.value) &&
      (!free.value || !s.events.some((o) => overlap(e, o)))
    )
  }
  const monthStart = computed(() => {
    const d = new Date((now.value + 28800) * 1000)
    return Date.UTC(d.getUTCFullYear(), d.getUTCMonth() + month.value, 1)
  })
  const ticketCounts = computed(() => ticketDays(s.catalog, ticketIndex.value, dayStamp))
  const days = computed(() => buildMonthGrid(monthStart.value, ticketCounts.value))

  const saveKey = computed(() => 'zx:saved:' + s.user)
  watch(
    saveKey,
    (key) => {
      onlySaved.value = false; saved.value = []
      try {
        const ids = JSON.parse(localStorage.getItem(key) || '[]')
        if (Array.isArray(ids)) saved.value = ids.filter(Number.isSafeInteger)
      } catch {}
    },
    { immediate: true },
  )
  function bookmark(id: number) {
    const next = saved.value.includes(id) ? saved.value.filter((x) => x !== id) : [...saved.value, id]
    try {
      localStorage.setItem(saveKey.value, JSON.stringify(next)); saved.value = next
    } catch {
      ElMessage.error('浏览器未允许本机收藏')
    }
  }

  const hasFilters = computed(() => !!(exactDate.value || free.value || theme.value || period.value || dayFilter.value || onlySaved.value || q.value || venue.value || phase.value))
  function clearFilters() {
    exactDate.value = ''; period.value = ''; theme.value = ''; free.value = false; sortBy.value = 'time'
    dayFilter.value = 0; onlySaved.value = false; q.value = ''; venue.value = ''; phase.value = ''; page.value = 1
  }
  function toggleArchive() {
    archive.value = !archive.value; pocket.value = 'all'; clearFilters()
  }
  function state(e: EventRow) {
    if (e.phase !== 'live') return phases[e.phase]
    if (gate.value) return now.value >= Number(e.gate_stop) ? '签到已截止' : now.value < Number(e.gate_start) ? '待开放' : '核验中'
    if (e.ends <= now.value) return '已结束'
    const t = ticket(e)
    if (!t && s.role === 'student') return options.value[group(e)] || '已发布'
    if (t?.state === 'offered') {
      const left = Math.ceil(t.expires - now.value)
      if (left >= 3600) return '待确认 · 还剩 ' + Math.floor(left / 3600) + '小时' + Math.floor((left % 3600) / 60) + '分'
      return left > 0 ? '待确认 · ' + Math.floor(left / 60) + '分' + (left % 60) + '秒' : '邀请已过期'
    }
    return ({ booked: '已报名', waiting: '候补中', in: '已签到' } as Record<string, string>)[t?.state] || phases[e.phase]
  }

  const alias = computed(() => (Object.prototype.hasOwnProperty.call(pocketAliases, pocket.value) ? pocketAliases[pocket.value] : undefined))
  function belongs(e: EventRow, key: string) {
    if (key === 'all') return true
    const g = group(e)
    if (key === 'in') return ticket(e)?.state === 'in'
    if (key === 'past') return terminal(e) || g === 'expired'
    if (key === 'booked' || key === 'offered') return g === key
    return pocketFor(ticket(e)?.state, terminal(e) || g === 'expired') === key
  }
  const tone = (e: EventRow) => {
    const status = group(e)
    return badgeFor(status === 'mine' ? ticket(e)?.state : status)
  }
  const pocketRows = computed(() => s.catalog.filter((e) => ticket(e)))
  function selectPocket(key: string) {
    archive.value = false; clearFilters(); pocket.value = key
    router.replace({ query: { ...route.query, pocket: key, venue: undefined } }); page.value = 1
  }
  const filtered = computed(() =>
    (wallet.value ? (archive.value ? archived.value : pocketRows.value.filter((e) => belongs(e, pocket.value))) : s.catalog)
      .filter(
        (e) =>
          matches(e) &&
          dateMatch(e) &&
          (!onlySaved.value || wallet.value || saved.value.includes(e.id)) &&
          (!queue.value || (s.role === 'admin' ? e.phase === 'pending' : e.owner === s.user && ['draft', 'pending', 'rejected'].includes(e.phase))) &&
          (!wallet.value || ticket(e)) &&
          (gate.value ? shiftMatch(e) : (!q.value || e.title.toLowerCase().includes(q.value.trim().toLowerCase())) && (!venue.value || e.place === venue.value)) &&
          (!phase.value || group(e) === phase.value),
      )
      .sort((a, b) =>
        gate.value
          ? Number(a.gate_start) - Number(b.gate_start)
          : wallet.value
            ? Number(group(b) === 'offered') - Number(group(a) === 'offered') || Number(terminal(a)) - Number(terminal(b)) || (terminal(a) ? b.starts - a.starts : a.starts - b.starts)
            : Number(terminal(a)) - Number(terminal(b)) || (sortBy.value === 'hot' ? Number(b.booked) - Number(a.booked) : sortBy.value === 'close' ? a.deadline - b.deadline : 0) || (terminal(a) ? b.starts - a.starts : a.starts - b.starts),
      ),
  )

  watch([wallet, gate, queue], () => {
    clearFilters(); pocket.value = 'all'; ticketSearch.value = false; moreFilters.value = false; calendarOpen.value = false; month.value = 0; archive.value = false
    venue.value = String(route.query.venue || ''); q.value = ''; phase.value = ''; page.value = 1
  })
  watch([venue, q, phase, exactDate, free, theme, period, sortBy], () => (page.value = 1))
  watch(filtered, () => (page.value = Math.min(page.value, Math.max(1, Math.ceil(filtered.value.length / 10)))))
  watch(
    () => route.fullPath,
    () => {
      if (route.path !== '/events' || (!queue.value && !gate.value)) return
      const filter = String(route.query.status || '')
      const allowed = gate.value ? ['active', 'later'] : s.role === 'club' ? ['draft', 'pending', 'rejected'] : ['pending']
      if (route.query.from === 'assistant') { clearFilters(); if (allowed.includes(filter)) phase.value = filter }
    },
    { immediate: true, flush: 'post' },
  )
  watch(() => route.query.venue, (value) => { if (route.path === '/events') venue.value = String(value || '') }, { immediate: true })
  watch(
    () => [route.query.calendar, route.query.saved, route.query.wallet, route.path],
    () => {
      if (route.path !== '/events') return
      calendarOpen.value = wallet.value && route.query.calendar === '1'
      onlySaved.value = s.role === 'student' && route.query.saved === '1'
    },
    { immediate: true, flush: 'post' },
  )
  watch(
    () => [route.path, route.query.wallet, route.query.pocket],
    () => {
      if (route.path === '/events' && wallet.value) {
        const key = String(route.query.pocket || 'all')
        pocket.value = pocketTabs.some(([k]) => k === key) || Object.prototype.hasOwnProperty.call(pocketAliases, key) ? key : 'all'
      }
    },
    { immediate: true, flush: 'post' },
  )

  return {
    queue, wallet, gate, q, venue, phase, page, archive, dayFilter, period, theme,
    free, sortBy, exactDate, month, calendarOpen, onlySaved, saved, pocket, ticketSearch,
    moreFilters, ticket, archived, terminal, full, available, shiftTabs, group, options,
    overlap, monthStart, days, bookmark, hasFilters, clearFilters, toggleArchive, state,
    alias, belongs, tone, pocketRows, selectPocket, filtered,
  }
}
