import { ref, type ComputedRef, type Ref, watch } from 'vue'
import type { Router } from 'vue-router'
import { ElMessage } from 'element-plus'
import { command as appCommand } from './applications'
import { readScenario, type Scenario } from './planCoach'
import { parsePreciseIntent, type PreciseIntent } from './preciseIntent'
import { candidates, initial, wantsPlan, type Constraints } from './agentJourney'
import { decideInference, isOnline, requiresLocalOnly } from './edgeRoute'
import type { CalendarSlot } from './calendarImport'
import type { Distance } from './journey'
import type { Duty } from './planReview'
import { form, http } from './http'
import type { EventRow, useCampus } from './store'
import {
  clearSavedActivityFilter, matchLocalEventQuestion, parseActivitySearch,
  persistActivityFilter, readSavedActivityFilter, type ActivityQuery,
} from './chatHelpers'

export interface ChatRescueOptions {
  s: ReturnType<typeof useCampus>; router: Router
  mode: Ref<string>; tid: Ref<string>; focusId: Ref<number>; at: Ref<number>
  q: Ref<string>; busy: Ref<boolean>; loading: Ref<boolean>; acting: Ref<boolean>
  status: Ref<string>; quick: Ref<string>; staffMode: ComputedRef<boolean>; chatApi: ComputedRef<string>
  prefs: ComputedRef<{ paused: boolean; interest: string; gap: number; quiet: boolean }>
  cloud: Ref<{ provider: string; model: string; configured: boolean; lastSuccess: number } | undefined>
  cloudConsent: Ref<boolean>; target: ComputedRef<EventRow | undefined>
  requestPlan: Ref<Constraints | undefined>; savingPlan: Ref<boolean>; pausedGoal: Ref<boolean>
  planStale: ComputedRef<boolean>; exact: Ref<PreciseIntent | undefined>; avoidSteps: Ref<boolean>
  via: Ref<string>; choice: Ref<number>; solutions: ComputedRef<{ routes: any[] } | undefined>
  picks: ComputedRef<EventRow[]>; locked: Ref<number[]>; excluded: Ref<number[]>
  duties: Ref<Duty[]>; slots: Ref<CalendarSlot[]>; memoryHint: Ref<string>
  clashLabels: { overlap: string; transit: string; closed: string }
  roads: () => Promise<Distance>
  arrange: (text: string, silent?: boolean, reviewSaved?: boolean, precise?: PreciseIntent) => Promise<void>
  refreshPlan: () => Promise<void>; personalPlan: (write?: boolean) => Promise<unknown>; exportPlan: () => void
  pinStop: (id: number) => void; skipStop: (id: number) => void; preview: (id: number) => void
  answerEvent: (kind: string) => Promise<void>; rememberPreference: (input: string) => Promise<void>
  acceptReviewTask: (input: string) => boolean; showScenario: (scenario: Scenario) => boolean
  openAlerts: (input: string) => void; hasAlertsPanel: () => boolean; todo?: (text: string) => boolean
  beginVoice: () => (text: string) => void; getRescueRoot: () => HTMLElement | undefined
  nextSequence: () => number; getSequence: () => number; setController: (c: AbortController) => void
}

export function useChatRescue(opts: ChatRescueOptions) {
  const {
    s, router, mode, tid, focusId, at, q, busy, loading, acting, status, quick,
    staffMode, chatApi, prefs, cloud, cloudConsent, target, requestPlan, savingPlan,
    pausedGoal, planStale, exact, avoidSteps, via, choice, solutions, picks, locked,
    excluded, duties, slots, memoryHint, clashLabels, roads, arrange, refreshPlan,
    personalPlan, exportPlan, pinStop, skipStop, preview, answerEvent, rememberPreference,
    acceptReviewTask, showScenario, openAlerts, hasAlertsPanel, todo, beginVoice,
    getRescueRoot, nextSequence, getSequence, setController,
  } = opts

  const rescue = ref<{ question: string; answer: string; links: { id: number; title: string }[] }>()
  watch(rescue, (card) => { if (card) requestAnimationFrame(() => getRescueRoot()?.scrollIntoView({ block: 'start' })) })
  const recognized = ref('')
  const inspected = ref<{ id: number; title: string; place: string; summary: string }>()
  watch([mode, tid, focusId], () => { rescue.value = undefined; inspected.value = undefined })

  async function identifyListed(text: string) {
    const card = rescue.value, config = cloud.value
    if (!card || !config || !cloudConsent.value || !config.configured) return
    const serial = nextSequence()
    busy.value = true; inspected.value = undefined; recognized.value = ''; status.value = '正在匹配列表中的活动'
    const ctrl = new AbortController()
    setController(ctrl)
    let index = -1
    try {
      const payload = form({
        action: 'identify', listed: card.links.map((x) => x.id).join(','), q: text,
        thread: tid.value || crypto.randomUUID(), requestId: crypto.randomUUID(),
        cloudConsent: config.provider + '/' + config.model,
      })
      const r = await http.post(chatApi.value, payload, { signal: ctrl.signal })
      if (serial !== getSequence() || card !== rescue.value || !cloudConsent.value) return
      const pos = r.data.position
      if (!Number.isInteger(pos) || !card.links[pos - 1]) { status.value = '请点选具体活动的「查余位」，或告诉我第几场。'; return }
      index = pos - 1
      if (q.value.trim() === text) q.value = ''
    } catch {
      if (serial === getSequence()) status.value = '未能匹配活动。已保留问题，可点「查余位」直接查询。'
    } finally {
      if (serial === getSequence()) busy.value = false
    }
    if (index >= 0) {
      await checkListed(index)
      if (card === rescue.value && inspected.value) recognized.value = config.model + ' 匹配第 ' + (index + 1) + ' 场 · 数据来自校园系统'
    }
  }

  const tripPlan = ref<{ count: number; notes: Map<number, string> }>(), minutes = ref(10)
  watch(
    () => [s.user, prefs.value.gap, prefs.value.paused, prefs.value.interest],
    () => { minutes.value = prefs.value.paused ? 10 : prefs.value.gap; tripPlan.value = undefined; requestPlan.value = undefined },
    { immediate: true },
  )
  watch(rescue, () => (tripPlan.value = undefined), { flush: 'sync' })

  async function arrangeList(gap: number) {
    if (busy.value || acting.value || loading.value) return
    const announce = beginVoice(), serial = nextSequence()
    busy.value = true; tripPlan.value = undefined; inspected.value = undefined; recognized.value = ''; status.value = '正在核对已确认行程'
    try {
      if (!rescue.value) { if (!(await fallback('未来七天活动', serial))) throw Error() }
      else await s.load(true)
      if (serial !== getSequence() || !rescue.value || !s.synced) return
      const ids = rescue.value.links.map((x) => x.id), rows = s.catalog.filter((e) => ids.includes(e.id))
      minutes.value = gap
      const now = (s.synced + performance.now()) / 1000
      const all = [...rows, ...s.events.filter((x) => !ids.includes(x.id) && s.tickets.some((t) => t.event_id === x.id))]
      const lookup = await roads()
      if (serial !== getSequence() || !rescue.value) return
      const routes = candidates(
        all, s.tickets, now, initial(gap), [], [], [],
        prefs.value.paused ? '' : prefs.value.interest, lookup, [], duties.value,
        { slots: slots.value, intent: exact.value },
      )
      const selected = all.filter((x) => routes.routes[0]?.rows.some((e) => !e.fixed && e.id === x.id))
      const notes = new Map<number, string>()
      for (const e of rows) {
        const ticket = s.tickets.find((t) => t.event_id === e.id), free = e.capacity - e.booked - Number(e.offered || 0)
        const clash = all.find(
          (x) => x.id !== e.id && x.phase === 'live' && x.starts < e.ends + gap * 60 && x.ends + gap * 60 > e.starts &&
            (selected.includes(x) || s.tickets.some((t) => t.event_id === x.id && (['booked', 'in'].includes(t.state) || (t.state === 'offered' && Number(t.expires) > now)))),
        )
        const clashText = clash ? (clash.starts < e.ends && clash.ends > e.starts ? clashLabels.overlap : clashLabels.transit) + clash.title : routes.reasons.get(e.id) || '本次未优先推荐'
        notes.set(
          e.id,
          selected.includes(e) ? '建议参加 · 余 ' + free + ' 席'
            : ticket ? (['booked', 'in'].includes(ticket.state) ? '已在行程中' : '已有记录，请查看票夹')
            : e.phase !== 'live' || e.ends <= now ? '已结束或不可用'
            : e.starts <= now ? '已开始'
            : now >= e.deadline ? clashLabels.closed
            : Number(e.register_at) > now ? '报名尚未开放'
            : free <= 0 ? '暂无余位' : clashText,
        )
      }
      tripPlan.value = { count: selected.length, notes }
      announce(selected.length ? '建议参加' + selected.map((x) => x.title).join('、') + '，尚未报名。' : '暂时没有合适的组合。')
      q.value = ''; status.value = ''
      requestAnimationFrame(() => getRescueRoot()?.querySelector('.trip')?.scrollIntoView({ block: 'nearest' }))
    } catch {
      if (serial === getSequence()) status.value = '行程同步失败，请稍后重试。'
    } finally {
      if (serial === getSequence()) busy.value = false
    }
  }

  async function checkListed(index: number) {
    recognized.value = ''
    const card = rescue.value, link = card?.links[index]
    if (!link) { ElMessage.info('请先指定当前列表里的一场活动'); return }
    if (busy.value || loading.value || acting.value) return
    const serial = nextSequence(), announce = beginVoice()
    busy.value = true; inspected.value = undefined; status.value = '正在核对场次'
    try {
      await s.load(true)
      if (getSequence() !== serial || rescue.value !== card) return
      const e = s.catalog.find((x) => x.id === link.id) || s.events.find((x) => x.id === link.id)
      const now = (s.synced + performance.now()) / 1000
      if (!e || e.phase !== 'live' || e.ends <= now) { status.value = '该活动已结束或不可见，请重新查询。'; return }
      const free = Math.max(0, Number(e.capacity) - Number(e.booked) - Number(e.offered || 0))
      const ticket = s.tickets.find((t) => t.event_id === e.id)
      const overlap = s.events.some((x) => x.id !== e.id && x.phase === 'live' && x.starts < e.ends && x.ends > e.starts && s.tickets.some((t) => t.event_id === x.id && ['booked', 'in'].includes(t.state)))
      const windowState = now >= e.deadline ? clashLabels.closed : Number(e.register_at) > now ? '报名尚未开放' : '资格以报名预览为准'
      const summary = [
        new Date(e.starts * 1000).toLocaleString('zh-CN', { timeZone: 'Asia/Shanghai', month: 'numeric', day: 'numeric', hour: '2-digit', minute: '2-digit' }) + ' 开始',
        free + ' 个余位', ticket ? '已有报名记录' : windowState, overlap ? '与已确认行程冲突' : '未发现已确认行程冲突',
      ].join(' · ')
      inspected.value = { id: e.id, title: e.title, place: e.place, summary }
      announce(e.title + '，' + e.place + '。' + summary); status.value = ''
      requestAnimationFrame(() => getRescueRoot()?.querySelector('.selected-session')?.scrollIntoView({ block: 'nearest' }))
    } catch {
      if (getSequence() === serial) status.value = '暂时无法核对，请稍后再试。'
    } finally {
      if (getSequence() === serial) busy.value = false
    }
  }

  const filter = ref<ActivityQuery>(), previous = ref(readSavedActivityFilter(s.user, s.role))
  function forgetFilter() { filter.value = undefined; previous.value = undefined; clearSavedActivityFilter() }
  function resumeSearch(askQuick: (v: string) => void) {
    if (q.value.trim() || busy.value || loading.value || acting.value) return
    const v = readSavedActivityFilter(s.user, s.role)
    if (!v) { forgetFilter(); return }
    filter.value = v; askQuick(v.day === '行程' ? '已确认行程' : v.space ? '只看有余位' : v.day + '活动')
  }

  async function fallback(input: string, id: number, announce?: (text: string) => void) {
    const text = input.replace(/[？?！!。\s]/g, ''), links: { id: number; title: string }[] = []
    let answer = ''
    if (/^(你是谁|你叫什么|你能帮我做什么|你能做什么)$/.test(text)) {
      answer = '我是小知，校园日常助手。现在可以查今天的活动、查看已确认行程，或帮你排行程。自由问答暂不可用。'
    } else {
      const query = parseActivitySearch(input, filter.value)
      if (!query) return false
      const mine = query.day === '行程'
      try { await s.load(true) } catch { return false }
      if (id !== getSequence() || !s.synced) return false
      const now = (s.synced + performance.now()) / 1000, midnight = Math.floor((now + 28800) / 86400) * 86400 - 28800
      const start = query.day === '明天' ? midnight + 86400 : now
      const end = query.day === '未来七天' ? midnight + 7 * 86400 : query.day === '明天' ? midnight + 172800 : midnight + 86400
      const rows = (mine ? s.events : s.catalog)
        .filter((e) => e.phase === 'live' && e.ends > start && (mine ? s.tickets.some((t) => t.event_id === e.id && ['booked', 'in'].includes(t.state)) : e.starts < end) && (!query.space || Number(e.capacity) > Number(e.booked) + Number(e.offered || 0)))
        .sort((a, b) => a.starts - b.starts || a.id - b.id)
      filter.value = query; previous.value = undefined; persistActivityFilter(query, s.user, s.role)
      answer = (mine ? '已确认且未结束的行程' : query.day + (query.space ? '有余位的活动' : '的活动')) + '共 ' + rows.length + ' 场。' + (rows.length > 5 ? '先列出最近五场。' : '') + (query.space ? '余位不代表已获报名资格。' : '')
      for (const e of rows.slice(0, 5)) {
        links.push({ id: e.id, title: new Date(e.starts * 1000).toLocaleString('zh-CN', { timeZone: 'Asia/Shanghai', month: 'numeric', day: 'numeric', hour: '2-digit', minute: '2-digit' }) + ' · ' + e.title + ' · ' + e.place })
      }
    }
    if (id !== getSequence()) return false
    rescue.value = { question: input, answer, links }
    announce?.(answer + links.slice(0, 3).map((x) => x.title).join('。'))
    status.value = ''; return true
  }

  async function handleRescueFollowup(combined: boolean): Promise<boolean> {
    if (rescue.value && mode.value === 'regular' && !focusId.value && /^(?:请)?(?:帮我|给我)?(?:排个行程|安排一下行程|安排活动|规划行程|哪些能参加|哪几场能参加|怎么排|时间怎么排)[？?。！!]*$/.test(q.value.trim())) {
      await arrangeList(minutes.value); return true
    }
    if (!combined && rescue.value && mode.value === 'regular' && !focusId.value) {
      const text = q.value.trim().replace(/[？?。！!]/g, ''), newRecommendation = /^(?:请)?(?:帮我|给我|为我)?推荐/.test(text)
      const refMatch = text.match(/^(?:第([一二三四五1-5])(?:个|场|项)?|它|这场|这个)?(?:还有余票吗|还有名额吗|有空位吗|有余位吗|什么时候开始|在哪里|在哪|和我的日程冲突吗|怎么样|呢)?$/)
      const join = text.match(/^(?:请)?(?:帮我|我要|给我)?报名(?:第([一二三四五1-5])(?:个|场|项)?|这场|这个|它)?$/)
      if (join || (refMatch && text)) {
        const pos = (join || refMatch)?.[1], links = rescue.value.links
        const index = pos ? '一二三四五12345'.indexOf(pos) % 5 : links.length === 1 ? 0 : links.findIndex((x) => x.id === inspected.value?.id)
        if (!links[index]) { ElMessage.info('请指定当前列表中的场次，例如“第二个”。'); return true }
        if (!join) { q.value = ''; await checkListed(index); return true }
        q.value = '帮我报名 #' + links[index].id
      } else if (rescue.value.links.length && !newRecommendation && !parseActivitySearch(text, filter.value) && /名额|还有位|余位|余票|空位|几点|哪个馆|在哪|地点|冲突|能参加|能赶上|什么时候开始/.test(text) && !/签到|取消|退票|帮我报名/.test(text)) {
        if (!cloudConsent.value || !cloud.value?.configured) { status.value = '请点选「查余位」，或在授权云端问答后描述场次。'; return true }
        await identifyListed(q.value.trim()); return true
      }
    }
    const nth = q.value.trim().match(/^(?:打开|查看)第([一二三四五1-5])(?:场|个)[？?。]?$/)
    if (nth && rescue.value?.links.length) {
      const row = rescue.value.links['一二三四五12345'.indexOf(nth[1]) % 5]
      if (!row) { ElMessage.info('请从当前列出的场次中选择'); return true }
      q.value = ''; await router.push('/events?id=' + row.id); return true
    }
    return false
  }

  async function handleLocalIntent(input: string, combined: boolean, announce: (text: string) => void): Promise<boolean> {
    const routeDecision = decideInference(input, isOnline())
    if (requiresLocalOnly(input) && mode.value !== 'local' && !parseActivitySearch(input, filter.value)) {
      q.value = input; status.value = '这类内容仅在本机核对，未上传原文。请使用“本机核对”或打开已同步资料。'; ElMessage.info(status.value); return true
    }
    if (!routeDecision.online && mode.value !== 'regular') {
      q.value = input; status.value = '当前离线，仅支持已同步内容；联网后再进行复杂检索。'; ElMessage.info(status.value); return true
    }
    if (mode.value === 'regular' && acceptReviewTask(input)) { q.value = ''; return true }
    if (s.role === 'student' && mode.value === 'regular' && !focusId.value && !combined && !/记住|^忘掉|待办|订阅/.test(input)) {
      if (/^(?:请|帮我|请帮我)?(?:重新安排|重排|检查并重排|重新规划)(?:已保存的|之前的|我的|原来的)?(?:行程|计划)[。！]?$/.test(input)) { await arrange(input, false, true); return true }
      if (requestPlan.value && /^(暂停安排|暂停行程规划|继续安排|继续行程规划)[。！]?$/.test(input)) {
        if (savingPlan.value) return true
        q.value = ''; if (input.startsWith('继续')) await refreshPlan(); else pausedGoal.value = true; return true
      }
      const scenario = readScenario(input)
      if (scenario) {
        if (!requestPlan.value) { ElMessage.info('请先规划行程，例如“未来七天帮我排行程”'); return true }
        if (pausedGoal.value || planStale.value) { ElMessage.info('请先重新核对行程，再查看时间变化'); return true }
        if (!showScenario(scenario)) { ElMessage.info('请指定建议中的场次，例如“如果第一场延长半小时呢”'); return true }
        q.value = ''; return true
      }
      const parsed = parsePreciseIntent(input, at.value, exact.value ? { ...exact.value, avoidSteps: avoidSteps.value } : undefined)
      if (parsed.kind === 'clarify') { status.value = parsed.question; announce(parsed.question); ElMessage.info(parsed.question); return true }
      if (parsed.kind === 'plan') {
        if (!/台阶|楼梯/.test(input)) parsed.intent.avoidSteps = avoidSteps.value
        await arrange(input, true, false, parsed.intent)
        if (exact.value === parsed.intent || (exact.value && via.value === '本机核对精确时段')) q.value = ''
        return true
      }
      const switchTo = input.match(/^(?:换成|换到|选择|看看|选)?第([一二三123])个?方案[。！]?$/)
      if (requestPlan.value && switchTo) {
        const n = '一二三123'.indexOf(switchTo[1]) % 3
        if (!solutions.value?.routes[n]) { ElMessage.info('当前没有这个方案'); return true }
        choice.value = n; q.value = ''; return true
      }
      if (!/^(换掉|去掉|只保留|锁定|解锁)第/.test(input) && wantsPlan(input, !!requestPlan.value)) { await arrange(input); return true }
    }
    if (!staffMode.value && mode.value === 'regular' && !focusId.value && !loading.value && !acting.value && parseActivitySearch(input, filter.value)) {
      const serial = nextSequence()
      busy.value = true; status.value = '正在核对校园数据'
      try {
        if (await fallback(input, serial, announce)) { if (q.value.trim() === input) q.value = ''; requestPlan.value = undefined }
        else if (getSequence() === serial) status.value = '校园数据暂时无法同步，输入已保留。'
      } finally { if (getSequence() === serial) busy.value = false }
      return true
    }
    if (!staffMode.value && mode.value === 'regular' && !busy.value && !acting.value && !loading.value && /^(我的计划|查看个人计划|保存计划|保存行程)$/.test(input)) {
      const write = input.startsWith('保存')
      if (write && !picks.value.length) { ElMessage.info('请先告诉我怎样安排行程'); return true }
      q.value = ''; await personalPlan(write); return true
    }
    const destination = mode.value === 'regular' && appCommand(s.role, input)
    if (destination && !busy.value) { q.value = ''; router.push(destination); return true }
    memoryHint.value = ''
    if (!staffMode.value && mode.value === 'regular' && /记住|^忘掉/.test(input)) { await rememberPreference(input); return true }
    if (mode.value === 'regular' && hasAlertsPanel() && /^(自动提醒|提醒设置|我的订阅)$|每周.*推荐|有.*活动.*提醒我|活动开始前.*提醒|提前.*提醒我.*(出发|参加)/.test(input)) { openAlerts(input); return true }
    if (mode.value === 'regular' && !busy.value && !loading.value && !acting.value && todo?.(input)) { q.value = ''; return true }
    if (requestPlan.value && mode.value === 'regular' && !busy.value && !acting.value && !loading.value) {
      if (/^(都|全部)?(加入日历|导出日历)$/.test(input) && picks.value.length) { exportPlan(); q.value = ''; return true }
      const command = input.match(/^(换掉|去掉|只报名|报名|只保留|锁定|解锁|查看)第([一二三123])[场个]$/)
      if (command) {
        const chosen = picks.value['一二三123'.indexOf(command[2]) % 3]
        if (!chosen) { ElMessage.warning('当前建议没有这个序号，请核对列表'); return true }
        q.value = ''
        if (command[1].includes('报名')) preview(chosen.id)
        else if (command[1] === '查看') router.push('/events?id=' + chosen.id)
        else if (command[1] === '只保留') { locked.value = [chosen.id]; excluded.value = s.catalog.filter((x) => x.id !== chosen.id).map((x) => x.id) }
        else if (['锁定', '解锁'].includes(command[1])) { if (locked.value.includes(chosen.id) !== (command[1] === '锁定')) pinStop(chosen.id) }
        else skipStop(chosen.id)
        return true
      }
    }
    if (input && !busy.value && !acting.value && !loading.value) requestPlan.value = undefined
    if (mode.value === 'regular' && target.value && !busy.value && !loading.value && !acting.value) {
      const kind = matchLocalEventQuestion(input)
      if (kind) { q.value = ''; void answerEvent(kind); return true }
    }
    quick.value = ''
    return false
  }

  return {
    rescue, recognized, inspected, tripPlan, minutes, filter, previous,
    arrangeList, checkListed, forgetFilter, resumeSearch, fallback,
    handleRescueFollowup, handleLocalIntent,
  }
}
