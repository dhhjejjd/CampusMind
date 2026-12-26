import { computed, nextTick, onActivated, onDeactivated, type ComputedRef, type Ref, watch } from 'vue'
import type { RouteLocationNormalizedLoaded, Router } from 'vue-router'
import { ElMessage } from 'element-plus'
import { form, http } from './http'
import type { useCampus } from './store'
import {
  BOOKING_STATES,
  createEventThreadId,
  eventPrefix,
  formatEventFactAnswer,
} from './chatHelpers'

export function useChatSession(opts: {
  s: ReturnType<typeof useCampus>
  route: RouteLocationNormalizedLoaded
  router: Router
  mode: Ref<string>
  scope: Ref<string>
  workflow: Ref<boolean>
  graph: Ref<boolean>
  q: Ref<string>
  busy: Ref<boolean>
  loading: Ref<boolean>
  acting: Ref<boolean>
  status: Ref<string>
  draft: Ref<string>
  messages: Ref<any[]>
  hits: Ref<string[]>
  question: Ref<string>
  sources: Ref<any>
  threads: Ref<any[]>
  tid: Ref<string>
  revision: Ref<number>
  focusId: Ref<number>
  at: Ref<number>
  quick: Ref<string>
  separate: Ref<boolean>
  stages: Ref<string[]>
  elapsed: Ref<number>
  cloud: Ref<{ provider: string; model: string; configured: boolean; lastSuccess: number } | undefined>
  cloudConsent: Ref<boolean>
  checkingCloud: Ref<boolean>
  toolsOpen: Ref<boolean>
  retryText: Ref<string>
  unavailable: Ref<boolean>
  chatApi: ComputedRef<string>
  beginVoice: () => (text: string) => void
  showMemory: () => void
  onFresh: () => void
  nextSequence: () => number
  getSequence: () => number
  abortController: () => void
}) {
  const {
    s, route, router, mode, scope, workflow, graph, q, busy, loading, acting, status, draft,
    messages, hits, question, sources, threads, tid, revision, focusId, at, quick, separate,
    stages, elapsed, cloud, cloudConsent, checkingCloud, toolsOpen, retryText, unavailable,
    chatApi, beginVoice, showMemory, onFresh, nextSequence, getSequence, abortController,
  } = opts

  let tick = 0

  function syncClock() {
    at.value = Math.floor((s.synced + performance.now()) / 1000)
  }

  const target = computed(() => s.catalog.find((e) => e.id === focusId.value && e.phase === 'live' && e.ends > at.value))
  const seats = computed(() =>
    target.value ? Math.max(0, target.value.capacity - Number(target.value.booked) - Number(target.value.offered || 0)) : 0,
  )
  const mySeat = computed(() => s.tickets.find((t) => t.event_id === focusId.value))
  const overlaps = computed(() => {
    const e = target.value
    if (!e) return []
    return s.events.filter(
      (o) =>
        o.id !== e.id &&
        o.phase === 'live' &&
        o.starts < e.ends &&
        e.starts < o.ends &&
        s.tickets.some(
          (t) => t.event_id === o.id && (['booked', 'in'].includes(t.state) || (t.state === 'offered' && t.expires > at.value)),
        ),
    )
  })
  const threadKey = () => 'zx:event-thread:' + s.user + ':' + focusId.value
  const factAnswer = computed(() => formatEventFactAnswer(target.value, quick.value, seats.value, overlaps.value))
  const linked = computed(() =>
    threads.value.filter((t) => eventPrefix(focusId.value) && t.id.startsWith(eventPrefix(focusId.value)) && Number(t.revision) > 0),
  )

  function unpinContext() {
    quick.value = ''
    focusId.value = 0
    if (route.path === '/chat' && route.query.event) router.replace('/chat')
  }

  function fresh() {
    onFresh()
    unpinContext()
    nextSequence()
    tid.value = crypto.randomUUID()
    revision.value = 0
    messages.value = []
    status.value = ''
    q.value = ''
  }

  function resumeEvent(id: string) {
    if (q.value.trim() || !linked.value.some((t) => t.id === id)) return
    separate.value = false
    tid.value = id
    messages.value = []
    revision.value = 0
    quick.value = ''
    try { sessionStorage.removeItem(threadKey()) } catch {}
    void history()
  }

  function newEventChat() {
    separate.value = true
    tid.value = createEventThreadId(focusId.value)
    messages.value = []
    revision.value = 0
    quick.value = ''
    status.value = ''
    try { sessionStorage.setItem(threadKey(), 'new') } catch {}
  }

  async function answerEvent(kind: string) {
    const announce = beginVoice()
    quick.value = kind
    try {
      await s.load(true)
      if (quick.value === kind && factAnswer.value) announce(factAnswer.value)
    } catch {
      ElMessage.warning('暂时无法核对最新场次信息')
    }
  }

  async function decide(turn: any, dismiss: boolean) {
    if (acting.value || busy.value || loading.value || turn.booking.status !== 'pending') return
    acting.value = true
    try {
      const r = await http.post(
        dismiss ? '/api/chatDismiss' : '/api/chatJoin',
        form({ thread: tid.value, seq: turn.seq, id: turn.booking.event }),
      )
      turn.booking = r.data
      if (r.data.status === 'booked') {
        ElMessage.success('正式席位已确认')
        await s.load(true)
      } else if (!dismiss) {
        ElMessage.warning(BOOKING_STATES[r.data.status] || '请核对最新报名记录')
      }
    } catch {
      status.value = '请核对最新报名记录'
      await history()
    } finally {
      acting.value = false
    }
  }

  async function refreshCloud() {
    if (checkingCloud.value) return
    checkingCloud.value = true
    try {
      const r = await http.get(chatApi.value + '?cloud=status')
      cloud.value = r.data
      if (!r.data.configured) cloudConsent.value = false
      unavailable.value = false
      retryText.value = ''
      status.value = ''
    } catch {
      ElMessage.warning('暂时无法检查服务，请稍后再试')
    } finally {
      checkingCloud.value = false
    }
  }

  watch([tid, mode, () => cloud.value?.model, () => cloud.value?.provider], () => (cloudConsent.value = false))
  watch(busy, (active, _, cleanup) => {
    elapsed.value = 0
    if (!active) return
    const started = performance.now()
    const timer = window.setInterval(() => {
      elapsed.value = Math.floor((performance.now() - started) / 1000)
    }, 1000)
    cleanup(() => window.clearInterval(timer))
  })

  async function history() {
    loading.value = true
    const n = nextSequence()
    try {
      const { threads: list, cloud: info } = (await http.get(chatApi.value)).data
      if (n !== getSequence()) return
      cloud.value = info
      threads.value = list
      if (focusId.value && !separate.value && !list.some((t: any) => t.id === tid.value) && linked.value.length) {
        tid.value = linked.value[0].id
      }
      const id = tid.value || list[0]?.id || crypto.randomUUID()
      tid.value = id
      if (focusId.value && !list.some((t: any) => t.id === id)) tid.value = createEventThreadId(focusId.value)
      if (list.some((t: any) => t.id === id)) {
        const r = await http.get(chatApi.value, { params: { thread: id } })
        if (n === getSequence()) {
          messages.value = r.data.turns
          revision.value = r.data.revision
        }
      }
    } catch {
      if (n === getSequence()) status.value = '暂时无法载入历史对话'
    } finally {
      if (n === getSequence()) loading.value = false
    }
  }

  function reset() {
    nextSequence()
    loading.value = false
    abortController()
    stages.value = []
    busy.value = false
    draft.value = ''
    status.value = ''
    messages.value = []
    hits.value = []
    sources.value = null
    question.value = ''
    workflow.value = false
    revision.value = 0
    if (mode.value === 'regular') void history()
  }

  function enterRoute() {
    focusId.value = 0
    if (s.role === 'student' && route.query.memory === '1') {
      graph.value = false
      mode.value = 'regular'
      void nextTick(showMemory)
      return
    }
    if (s.role === 'student' && route.query.graph) {
      graph.value = true
      mode.value = 'regular'
      return
    }
    if (s.role === 'student' && route.query.event) {
      if (q.value.trim()) { ElMessage.warning('已保留原草稿，未切换活动'); return }
      graph.value = false
      mode.value = 'regular'
      quick.value = ''
      focusId.value = Number(route.query.event)
      separate.value = false
      tid.value = createEventThreadId(focusId.value)
      try {
        const old = sessionStorage.getItem(threadKey())
        separate.value = old === 'new'
        if (old && !separate.value && !old.startsWith(eventPrefix(focusId.value))) tid.value = old
      } catch {}
      revision.value = 0
      messages.value = []
      status.value = ''
      void history()
      void s.load(true)
    } else if (s.role === 'student' && route.query.venue) {
      if (q.value.trim()) { ElMessage.warning('已保留未发送的草稿，清空后可重新从活动进入'); return }
      mode.value = 'regular'
      fresh()
      q.value = '推荐' + String(route.query.venue).slice(0, 64) + '有余位的活动'
      void history()
    } else if (route.query.scope) {
      scope.value = String(route.query.scope)
      mode.value = 'hybrid'
    } else if (mode.value === 'regular') {
      void history()
    }
  }

  watch([mode, scope], reset)
  onActivated(() => {
    syncClock()
    clearInterval(tick)
    tick = window.setInterval(syncClock, 1000)
    if (route.path !== '/chat') {
      if (mode.value === 'regular') void history()
      return
    }
    enterRoute()
  })
  watch(() => route.fullPath, () => {
    if (route.path === '/chat' && (route.query.event || route.query.venue || route.query.scope || route.query.memory || route.query.graph)) {
      if (busy.value || acting.value) { ElMessage.warning('请等待当前操作完成后再切换场次'); return }
      enterRoute()
    }
  })
  onDeactivated(() => {
    clearInterval(tick)
    nextSequence()
    loading.value = false
    abortController()
    stages.value = []
    busy.value = false
  })

  watch([mode, tid, focusId], () => {
    retryText.value = ''
    toolsOpen.value = false
    unavailable.value = false
  })
  watch(q, (v) => {
    if (retryText.value && v !== retryText.value) {
      retryText.value = ''
      status.value = ''
    }
  })

  function recordRegularTurn() {
    revision.value++
    if (focusId.value) {
      separate.value = false
      try { sessionStorage.setItem(threadKey(), tid.value) } catch {}
    }
  }

  return {
    syncClock, target, seats, mySeat, overlaps, factAnswer, linked,
    unpinContext, fresh, resumeEvent, newEventChat, answerEvent, decide,
    refreshCloud, history, reset, recordRegularTurn,
  }
}
