import { computed, ref, shallowRef, watch, type ComputedRef, type Ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { closeRoad, midpoint, type BlockedSegment } from './transfers'
import type { Stop, Strategy } from './journey'
import type { CalendarSlot } from './calendarImport'
import { parsePreciseIntent, type PreciseIntent } from './preciseIntent'
import { restoreCalendar, writeCalendar } from './calendarMemory'
import { localPatch } from './planPatch'
import { assess, changes, type Duty, type PlanSnapshot, type SavedStop } from './planReview'
import {
  candidates,
  explicit,
  initial,
  manualBlock,
  merge,
  meterLookup,
  resumeJourney,
  type BusySlot,
  type Constraints,
} from './agentJourney'
import { shanghai } from './places'
import { download, form, http } from './http'
import { buildItineraryIcsBlob, loadCampusGeoNetwork } from './chatHelpers'
import type { useCampus } from './store'

export function useChatItinerary(opts: {
  s: ReturnType<typeof useCampus>
  tid: Ref<string>
  mode: Ref<string>
  focusId: Ref<number>
  at: Ref<number>
  q: Ref<string>
  busy: Ref<boolean>
  loading: Ref<boolean>
  acting: Ref<boolean>
  status: Ref<string>
  question: Ref<string>
  stages: Ref<string[]>
  chatApi: ComputedRef<string>
  prefs: ComputedRef<{ paused: boolean; interest: string; gap: number; quiet: boolean }>
  cloud: Ref<{ provider: string; model: string; configured: boolean; lastSuccess: number } | undefined>
  cloudConsent: Ref<boolean>
  syncClock: () => void
  beginVoice: () => (text: string) => void
  nextSequence: () => number
  getSequence: () => number
  setController: (c: AbortController) => void
  getScheduleEl: () => HTMLElement | undefined
}) {
  const {
    s, tid, mode, focusId, at, q, busy, loading, acting, status, question, stages,
    chatApi, prefs, cloud, cloudConsent, syncClock, beginVoice, nextSequence, getSequence, setController, getScheduleEl,
  } = opts

  const requestPlan = ref<Constraints>(),
    excluded = ref<number[]>([]),
    locked = ref<number[]>([]),
    busySlots = ref<BusySlot[]>([]),
    choice = ref(0),
    via = ref(''),
    avoidSteps = ref(false),
    calendarOpen = ref(false),
    rememberSlots = ref(false),
    slots = ref<CalendarSlot[]>([]),
    exact = ref<PreciseIntent>()

  const calendarOwner = computed(() => (s.role === 'student' && s.user && !sessionStorage.getItem('zx-grant') ? s.user : ''))
  watch(
    calendarOwner,
    (owner) => {
      calendarOpen.value = false
      exact.value = undefined
      const restored = restoreCalendar(owner)
      slots.value = restored ?? []
      rememberSlots.value = !!restored
    },
    { immediate: true, flush: 'sync' },
  )
  function rememberCalendar() {
    if (!writeCalendar(calendarOwner.value, slots.value, rememberSlots.value)) {
      rememberSlots.value = false
      ElMessage.warning('浏览器未能更新本标签页的日历记忆，请核对存储权限')
    }
  }
  function setCalendar(rows: CalendarSlot[]) {
    slots.value = rows
    rememberCalendar()
    choice.value = 0
  }
  function clearExact() {
    exact.value = undefined
    status.value = '已清除精确起止条件。日历和票夹仍参与核对。'
  }

  const network = shallowRef<import('./geo').Geo>()
  const strategy = ref<Strategy>('interest')
  const blockedRoad = shallowRef<BlockedSegment>()
  const beforeRoad = shallowRef<Stop[]>([])
  const distance = computed(() => (network.value ? meterLookup(closeRoad(network.value, blockedRoad.value), avoidSteps.value) : undefined))

  function restoreRoad() {
    blockedRoad.value = undefined
    beforeRoad.value = []
    choice.value = 0
  }
  function tryClosure(from: string, to: string) {
    if (!network.value || !pickedRoute.value) return
    const segment = midpoint(network.value, from, to, avoidSteps.value)
    if (!segment) return ElMessage.warning('没有可模拟的路段')
    beforeRoad.value = pickedRoute.value.rows.map((row) => ({ ...row }))
    blockedRoad.value = segment
    choice.value = 0
  }
  watch([requestPlan, strategy, avoidSteps, exact, slots, () => locked.value.join(), () => excluded.value.join()], restoreRoad, {
    flush: 'sync',
  })
  async function roads(signal?: AbortSignal) {
    if (distance.value) return distance.value
    network.value = await loadCampusGeoNetwork(signal)
    return distance.value!
  }

  const priorPlan = shallowRef<PlanSnapshot>()
  const duties = shallowRef<Duty[]>([])
  const savedSnapshot = shallowRef<PlanSnapshot>()
  const savingPlan = ref(false),
    savedPlan = ref<SavedStop[]>([]),
    planVisible = ref(false),
    lastCheck = ref(0),
    planReceipt = ref(''),
    pausedGoal = ref(false)

  const solutions = computed(() =>
    requestPlan.value && distance.value
      ? candidates(
          s.events, s.tickets, at.value, requestPlan.value, busySlots.value, excluded.value, locked.value,
          prefs.value.paused ? '' : prefs.value.interest, distance.value,
          priorPlan.value?.saved.map((x) => x.id), duties.value, { slots: slots.value, intent: exact.value }, strategy.value,
        )
      : undefined,
  )
  const pickedRoute = computed(() => solutions.value?.routes[choice.value])
  const picks = computed(() => pickedRoute.value?.rows.filter((x) => !x.fixed).map((x) => s.events.find((e) => e.id === x.id)!) ?? [])
  const patchPlan = computed(() =>
    localPatch(priorPlan.value, picks.value, s.events, s.tickets, at.value, requestPlan.value, excluded.value, locked.value, exact.value),
  )
  const comparison = computed(() => (priorPlan.value ? changes(priorPlan.value.saved, patchPlan.value.rows) : undefined))
  const priorIssues = computed(() =>
    priorPlan.value && requestPlan.value
      ? assess(priorPlan.value, s.events, s.tickets, duties.value, at.value, requestPlan.value.gap, distance.value).filter((row) => row.reasons.length)
      : [],
  )

  watch(() => solutions.value?.routes.map((r) => r.rows.map((x) => x.id).join()).join('|'), () => (choice.value = 0), { flush: 'sync' })
  watch([tid, mode, focusId, () => s.user], () => (requestPlan.value = undefined))
  watch(() => s.user, () => {
    avoidSteps.value = false; strategy.value = 'interest'; savedPlan.value = []; savedSnapshot.value = undefined; planVisible.value = false
  })
  watch(
    requestPlan,
    (v) => {
      if (!v) {
        exact.value = undefined; priorPlan.value = undefined; duties.value = []; excluded.value = []; locked.value = []
        busySlots.value = []; choice.value = 0; via.value = ''; lastCheck.value = 0; planReceipt.value = ''; pausedGoal.value = false
      }
    },
    { flush: 'sync' },
  )

  function pinStop(id: number) {
    locked.value = locked.value.includes(id) ? locked.value.filter((x) => x !== id) : [...locked.value, id]
  }
  function skipStop(id: number) {
    locked.value = locked.value.filter((x) => x !== id)
    excluded.value.push(id)
  }

  const planStale = computed(() => !s.synced || !lastCheck.value || at.value < lastCheck.value || at.value - lastCheck.value >= 300)
  const selectionKey = computed(() => JSON.stringify(picks.value.map((e) => [e.id, e.revision, e.starts, e.ends, e.place])))
  const planContext = computed(() =>
    requestPlan.value && distance.value
      ? { now: at.value, distance: distance.value, gap: requestPlan.value.gap, duties: duties.value, busy: busySlots.value, window: { slots: slots.value, intent: exact.value } }
      : undefined,
  )

  async function refreshPlan() {
    if (!requestPlan.value || busy.value || savingPlan.value || acting.value || loading.value || s.role !== 'student') return
    const id = nextSequence(), user = s.user, thread = tid.value, selected = selectionKey.value, before = s.updated
    const task = new AbortController()
    setController(task)
    const current = () => !task.signal.aborted && id === getSequence() && user === s.user && thread === tid.value && !!requestPlan.value
    busy.value = true; stages.value = ['重新核对活动、票夹和岗位']
    try {
      const [assignments] = await Promise.all([http.get<Duty[]>('/compat/shifts', { signal: task.signal }), s.load(true)])
      if (!current()) return
      if (!s.synced || s.updated < before) throw Error()
      duties.value = assignments.data; syncClock(); lastCheck.value = at.value; pausedGoal.value = false
      ElMessage.info(selected === selectionKey.value ? '已核对，当前建议未变化' : '场次或安排有变化，请重新核对方案')
    } catch {
      if (current()) { lastCheck.value = 0; ElMessage.warning('暂时无法更新，原建议仅供参考') }
    } finally {
      if (id === getSequence()) { busy.value = false; stages.value = [] }
    }
  }

  async function personalPlan(write = false) {
    if (savingPlan.value || s.role !== 'student') return
    const user = s.user, thread = tid.value, base = priorPlan.value, delta = patchPlan.value
    const items = delta.rows.map((e) => ({ ...e }))
    const policy = () => JSON.stringify([blockedRoad.value, strategy.value, locked.value, avoidSteps.value, exact.value, slots.value, requestPlan.value, excluded.value, patchPlan.value.preserveIds])
    const seenPolicy = policy()
    if (write && (pausedGoal.value || planStale.value)) return ElMessage.warning('请先重新核对行程')
    if (write && blockedRoad.value) return ElMessage.warning('请恢复路网再保存实际行程')
    if (write && delta.error) return ElMessage.warning(delta.error)
    if (write && !items.length) return
    savingPlan.value = true
    try {
      const url = '/compat/personal-plan'
      const { data } = await http.get(url, { params: { expectedOwner: user } })
      if (user !== s.user || thread !== tid.value || (data.owner !== undefined && data.owner !== user)) return
      savedSnapshot.value = data; savedPlan.value = data.saved
      if (write && !data.preserve) return ElMessage.warning('服务尚未支持局部更新，已保留原计划')
      if (write && !base && data.saved.length) { planVisible.value = true; return ElMessage.warning('已有个人计划，点击「检查并重排」后合并，当前计划未改变') }
      if (write && base && data.revision !== base.revision) { requestPlan.value = undefined; planVisible.value = true; return ElMessage.warning('其他设备已修改计划，已读取新版，请重新安排') }
      if (!write) { planVisible.value = true; requestAnimationFrame(() => document.querySelector('.saved-plan')?.scrollIntoView({ block: 'nearest' })); return }
      const pref = requestPlan.value
      const journey = data.journeySupported && pref && !exact.value && !slots.value.length && !busySlots.value.length && !excluded.value.length && items.every((e) => e.starts > at.value)
        ? [pref.day, pref.period, pref.theme, pref.avoid, strategy.value, lastCheck.value].join('|')
        : undefined
      const hint = journey ? '同步日期、时段、主题和路线偏好，可在今天结束前、首场开始前继续。' : '仅保存场次、锁定和转场设置，不同步其他筛选、本机日历或忙碌时段。'
      const titles = (a: SavedStop[]) => a.map((e) => e.title + ' · ' + shanghai(e.starts) + ' · ' + e.place).join('；') || '无'
      const ok = await ElMessageBox.confirm(
        '将移出：' + titles(delta.removed) + '。变更与新增：' + titles(items.filter((row) => !data.saved.some((old: SavedStop) => old.id === row.id && old.revision === row.revision))) +
        '。共保留和安排 ' + items.length + ' 场，锁定 ' + delta.lockedIds.length + ' 场。' + (delta.preserveIds.length ? '未参与本次计算的 ' + delta.preserveIds.length + ' 场保留原记录，仍需单独核对。' : '') + hint + '仅保存计划，不会报名或退票。',
        '核对个人计划', { confirmButtonText: '确认保存计划', cancelButtonText: '取消' },
      ).catch(() => false)
      if (!ok || user !== s.user || thread !== tid.value) return
      const [, latestShifts] = await Promise.all([s.load(true), http.get<Duty[]>('/compat/shifts')])
      if (user !== s.user || thread !== tid.value) return
      duties.value = latestShifts.data; syncClock()
      const fingerprint = (rows: typeof items) => JSON.stringify(rows.map((x) => [x.id, x.revision, x.starts, x.ends, x.place]))
      if (user !== s.user || thread !== tid.value || !s.synced || policy() !== seenPolicy || fingerprint(items) !== fingerprint(patchPlan.value.rows))
        return ElMessage.warning('建议已变化，请重新核对')
      const result = await http.post(url, form({
        expectedOwner: user, journey: journey ?? '', revision: data.revision, preserveIds: delta.preserveIds.join(), lockedIds: delta.lockedIds.join(),
        avoidSteps: Number(avoidSteps.value), gap: requestPlan.value?.gap, ids: items.map((e) => e.id).join(), versions: items.map((e) => e.revision).join(),
      }))
      if (user !== s.user) return
      const latest = await http.get(url, { params: { expectedOwner: user } })
      if (user !== s.user || thread !== tid.value || (latest.data.owner !== undefined && latest.data.owner !== user)) return
      savedSnapshot.value = latest.data; savedPlan.value = latest.data.saved; planVisible.value = true
      if (base) requestPlan.value = undefined
      window.dispatchEvent(new Event('zx-plan-changed'))
      if (latest.data.revision !== result.data.revision || fingerprint(latest.data.saved) !== fingerprint(items))
        return ElMessage.warning('其他窗口已更新计划，请核对最新内容')
      if (requestPlan.value) planReceipt.value = fingerprint(items)
      ElMessage.success('个人计划已保存，尚未报名')
    } catch (err: any) {
      if (user !== s.user || thread !== tid.value) return
      if (err.response?.status === 409) {
        requestPlan.value = undefined; planVisible.value = false
        status.value = '计划或场次已更新，没有覆盖。请重新查看个人计划。'
        window.dispatchEvent(new Event('zx-plan-changed')); return
      }
      ElMessage.warning(write ? '保存结果待核实，请先查看个人计划' : '个人计划未能同步，请重试')
    } finally { savingPlan.value = false }
  }

  function exportPlan() {
    if (pausedGoal.value || planStale.value) return ElMessage.warning('请先重新核对行程')
    if (blockedRoad.value) return ElMessage.warning('请先恢复路网')
    if (!picks.value.length) return
    download(buildItineraryIcsBlob(picks.value, location.hostname, at.value), '校园行程建议.ics')
  }

  async function arrange(text: string, manual = false, revisit = false, precise?: PreciseIntent, resumeRevision?: number) {
    if (busy.value || loading.value || acting.value || savingPlan.value || s.role !== 'student') return
    if (!precise && exact.value && !revisit && !manualBlock(text)) {
      const edit = parsePreciseIntent(text, at.value, exact.value)
      if (edit.kind === 'plan') precise = edit.intent
      else { status.value = edit.kind === 'clarify' ? edit.question : '请先清除精确时段，再更换普通筛选条件。'; return }
    }
    const slot = precise ? undefined : manualBlock(text)
    const restart = revisit || (!!slot && (!requestPlan.value || text.includes('之前的')))
    if (sessionStorage.getItem('zx-grant')) { status.value = '请切回本人学生账号规划行程。'; return }
    if (!precise && !slot && /有课|课程表|课表|没空|有事/.test(text)) { status.value = '未接入教务课表。请一次添加一个忙碌时段，例如“周五下午有课”。'; return }
    const announce = beginVoice()
    const serial = nextSequence(), session = tid.value, uid = s.user, config = cloud.value
    const online = !precise && !restart && !slot && !manual && cloudConsent.value && config?.configured
    const task = new AbortController()
    setController(task)
    const revoke = watch(cloudConsent, (v) => { if (online && !v) task.abort() }, { flush: 'sync' })
    const current = () => serial === getSequence() && !task.signal.aborted && session === tid.value && uid === s.user && (!online || cloudConsent.value)
    busy.value = true; question.value = text; stages.value = [online ? '理解行程要求' : '核对时间条件']; status.value = ''
    try {
      const base = (!restart && requestPlan.value) || initial(prefs.value.paused ? 15 : prefs.value.gap)
      let next = base
      if (precise) {
        next = { ...base, day: precise.day, theme: precise.theme ?? base.theme, period: '', gap: precise.gap ?? base.gap }
      } else if (!restart && !slot) {
        let patch = explicit(text)
        if (online && config) {
          const { data } = await http.post(chatApi.value, form({ action: 'journey', q: text, thread: session || crypto.randomUUID(), requestId: crypto.randomUUID(), cloudConsent: config.provider + '/' + config.model }), { signal: task.signal, timeout: 21000 })
          if (!current()) return
          if (data.provider !== config.provider || data.model !== config.model) throw Error()
          patch = data
        } else if (/下周|下个|小时后|之前|之后|点钟|不去|不要.*(上午|下午|晚上)|\d+点/.test(text) || (patch.day === 'keep' && patch.period === 'keep' && patch.theme === 'keep' && patch.avoid === 'keep' && patch.gap === -1 && !/^(请)?(帮我)?(排个?|规划|安排|安排一下)(活动|行程|日程)[。！]?$/.test(text))) {
          status.value = '规则模式可按日期、时段、主题和转场分钟数筛选。例如“明天下午帮我排阅读活动”。'; return
        }
        try { next = merge(base, patch) } catch (err) { status.value = String((err as Error).message); return }
      }
      stages.value.push('核对票夹与步行路网')
      const [snapshot, assignments] = await Promise.all([
        restart ? http.get<PlanSnapshot>('/compat/personal-plan', { signal: task.signal, params: { expectedOwner: uid } }) : undefined,
        http.get<Duty[]>('/compat/shifts', { signal: task.signal }), s.load(true), roads(task.signal),
      ])
      if (!current()) return
      if (!s.synced) throw Error()
      syncClock()
      if (snapshot) {
        if (snapshot.data.owner !== undefined && snapshot.data.owner !== uid) { status.value = '账号已切换，请重新打开计划。'; return }
        if (resumeRevision !== undefined) {
          const resumed = resumeJourney(snapshot.data, uid, resumeRevision, at.value, s.events)
          savedSnapshot.value = snapshot.data; savedPlan.value = snapshot.data.saved
          if (!resumed) { status.value = '条件已过期，或计划与场次已有变动。请核对最新安排后重新规划。'; ElMessage.warning(status.value); return }
          next = resumed.constraints; strategy.value = resumed.strategy
        }
        if (!snapshot.data.eligible) { status.value = '请先在个人中心核对参与资格。'; return }
        if (!snapshot.data.saved.length && revisit) { status.value = '还没有已保存的计划。可以先说“未来七天帮我排行程”。'; return }
        requestPlan.value = undefined; planVisible.value = false; priorPlan.value = snapshot.data.saved.length ? snapshot.data : undefined
        if (priorPlan.value) {
          locked.value = [...(snapshot.data.lockedIds ?? [])]; avoidSteps.value = !!snapshot.data.avoidSteps; next = { ...next, gap: snapshot.data.gap ?? next.gap }
        }
      }
      if (precise) { exact.value = precise; avoidSteps.value = precise.avoidSteps }
      duties.value = assignments.data
      if (slot && !busySlots.value.some((b) => b.day === slot.day && b.period === slot.period)) busySlots.value.push(slot)
      via.value = precise ? '本机核对精确时段' : online ? '已理解你的行程要求' : resumeRevision !== undefined ? '已恢复上次条件，按本机日历和当前票夹重新计算' : revisit ? '根据已保存计划重排' : slot ? '手动避开忙碌时段' : '规则筛选'
      choice.value = 0; requestPlan.value = next; pausedGoal.value = false; lastCheck.value = at.value
      announce(picks.value.length ? '建议参加' + picks.value.length + '场活动。' + picks.value.map((e) => e.title + '，' + e.place).join('。') + '。还没有报名。' : '当前没有可新增的活动，请核对时间和地点。')
      if (!manual && q.value.trim() === text) q.value = ''
      requestAnimationFrame(() => {
        if (!current()) return
        const el = getScheduleEl()
        if (!el) return
        const feed = el.closest('.conversation')
        if (feed) feed.scrollTop += el.getBoundingClientRect().top - feed.getBoundingClientRect().top - 6
        if (window.innerWidth <= 720) el.closest('.zx-full')?.querySelector('.ask-box')?.scrollIntoView({ block: 'nearest' })
      })
    } catch (err: any) {
      if (current()) status.value = err.response?.status === 400 ? '请只输入行程偏好，勿填写个人资料或凭证。' : err.response?.status === 422 ? '请只描述日期、时段、主题或间隔，未更改原计划。' : '行程暂未更新，输入已保留。请检查连接或稍后重试。'
    } finally {
      revoke()
      if (serial === getSequence()) {
        if (task.signal.aborted) status.value = '已停止，本轮条件未应用。'
        busy.value = false; question.value = ''; stages.value = []
      }
    }
  }

  return {
    requestPlan, excluded, locked, busySlots, choice, via, avoidSteps, calendarOpen, rememberSlots, slots, exact,
    calendarOwner, rememberCalendar, setCalendar, clearExact, strategy, blockedRoad, beforeRoad, distance,
    restoreRoad, tryClosure, roads, priorPlan, duties, savedSnapshot, savingPlan, savedPlan, planVisible,
    planReceipt, pausedGoal, solutions, pickedRoute, picks, patchPlan, comparison, priorIssues,
    pinStop, skipStop, planStale, selectionKey, planContext, refreshPlan, personalPlan, exportPlan, arrange,
  }
}
