export type Kind = 'leave' | 'space' | 'eligibility' | 'todo' | 'repair'
export type ParseMode = 'live-llm' | 'deterministic-parser'

export type Candidate = {
  venue: string
  resourceKey: string
  label: string
  venuePick: string
  startsAt: number
  endsAt: number
  route: { from: string; to: string }
  mapPath: string
  boundary: string
}

export type Citation = {
  clauseId: string
  heading: string
  article: string
  text: string
  sourceMode?: string
}

export type PolicyGuard = {
  status: 'matched' | 'no_match' | 'unavailable'
  clauses: Array<{ clauseId: string; title: string; article: string; snippet: string }>
  needsProof: boolean
  proofReason?: string
}

export type Workflow = {
  id: string
  batchId?: string
  batchIndex?: number
  policyGuard?: PolicyGuard
  kind: Kind
  state: string
  revision: number
  title: string
  input: Record<string, any>
  venue: string
  resourceKey: string
  startsAt: number
  endsAt: number
  result: Record<string, any> & {
    candidates?: Candidate[]
    selected?: Candidate
    liveAiCitations?: Citation[]
    policyGuard?: PolicyGuard
  }
  citations: Citation[]
  trace: Array<Record<string, any>>
  sourceMode?: 'live-ai' | 'deterministic-fallback'
  expires: number
  reminderReverted?: boolean
}

export type GuardItem = { item: Workflow; guard: PolicyGuard; matched: boolean }

export type ParsedAction = {
  status: 'ready' | 'needs_clarification'
  kind?: Kind
  extractedSlots?: Record<string, any>
  missingFields?: string[]
  confidence?: number
  clarification?: string
}

export type BatchWorkflow = {
  batchId: string
  revision: number
  state: string
  parseMode?: ParseMode
  actions: Workflow[]
}

export type ParseMeta = {
  parseMode: ParseMode
  sourceMode?: Workflow['sourceMode']
  confidence?: number
}

export type ParsedWorkflow = { recognizedText?: string; parseMode: ParseMode } & (
  | (ParsedAction & { status: 'needs_clarification'; actions?: ParsedAction[] })
  | ({ status: 'draft'; workflow: Workflow } & ParseMeta)
  | ({ status: 'draft' } & BatchWorkflow)
)

export type WorkflowFormValues = {
  kind: Kind
  course: string
  starts: string
  ends: string
  reason: '' | 'illness' | 'other'
  exam: boolean
  query: string
  purpose: '' | 'classroom' | 'service_window'
  preferredVenue: string
  courses: string
  requiredCredits: number | ''
  grade: number | ''
  rankPercent: number | ''
  comprehensiveRankPercent: number | ''
  exceptionalEvidence: boolean
  basicConditions: boolean
  todoTitle: string
  repairLocation: string
  repairDescription: string
}

export const WORKFLOW_EXAMPLES = [
  '明天上午八点到十点高数课发烧请病假，并提醒我补交材料，然后报修南教楼空调漏水',
  '明天下午两点高数课发烧想去医院，帮我查下冲突并起草病假申请',
  '帮我找明天上午南教楼附近能自习的空闲教室并规划 3D 路线',
  '我大二修了 22 学分（高数 3 学分 92 分、线代 2 学分 88 分），专业排名 8%、综测 9%，帮我核对国奖申请资格',
]

export const WORKFLOW_VENUES = ['体育馆', '田径场', '图书馆总馆', '图书馆东馆', '讲堂群', '南教楼'] as const

export const KIND_LABELS: Record<Kind, string> = {
  leave: '请假或缓考', space: '空间与路线', eligibility: '学业与资助自检', todo: '个人待办', repair: '报修跟进',
}

export const STATE_LABELS: Record<string, string> = {
  draft: '待确认', partially_submitted: '部分已确认', submitted: '已确认',
  expired: '已过期', withdrawn: '已撤回', partially_withdrawn: '部分已撤回',
}

export const FIELD_LABELS: Record<string, string> = {
  kind: '办理类型', course: '课程名称', startsAt: '开始时间', endsAt: '结束时间',
  reason: '请假原因', exam: '是否期末考试缓考', query: '具体空间需求',
  courses: '课程学分与成绩', requiredCredits: '培养方案要求学分', grade: '当前年级',
  rankPercent: '学习成绩排名百分比', comprehensiveRankPercent: '综合考评排名百分比',
  exceptionalEvidence: '突出表现证明', basicConditions: '基本条件',
  title: '待办标题', location: '报修地点', description: '故障描述',
}

export function epoch() { return Math.floor(Date.now() / 1000) }

export function localInput(date: Date) {
  return new Date(date.getTime() - date.getTimezoneOffset() * 60000).toISOString().slice(0, 16)
}

export function defaultTimeWindow() {
  const start = new Date(Date.now() + 86400_000)
  start.setMinutes(0, 0, 0)
  return { starts: localInput(start), ends: localInput(new Date(start.getTime() + 3600_000)) }
}

export function defaultWorkflowForm(): WorkflowFormValues {
  const { starts, ends } = defaultTimeWindow()
  return {
    kind: 'leave', course: '高等数学', starts, ends, reason: 'illness', exam: false,
    query: '找一间空闲教室', purpose: '', preferredVenue: '', courses: '2, 92\n3, 84',
    requiredCredits: 20, grade: 2, rankPercent: 12, comprehensiveRankPercent: 9,
    exceptionalEvidence: false, basicConditions: true, todoTitle: '', repairLocation: '', repairDescription: '',
  }
}

export function seconds(value: string) {
  const parsed = new Date(value).getTime()
  if (!Number.isFinite(parsed)) throw new Error('请选择有效的开始和结束时间')
  return Math.floor(parsed / 1000)
}

export function localInputFromSeconds(value: unknown) {
  return typeof value === 'number' && Number.isFinite(value) ? localInput(new Date(value * 1000)) : ''
}

export function applyWorkflowSlots(form: WorkflowFormValues, nextKind: Kind, slots: Record<string, any>) {
  form.kind = nextKind
  if (nextKind === 'leave') {
    form.course = typeof slots.course === 'string' ? slots.course : ''
    form.reason = slots.reason === 'illness' || slots.reason === 'other' ? slots.reason : ''
    form.exam = typeof slots.exam === 'boolean' ? slots.exam : false
    form.starts = localInputFromSeconds(slots.startsAt)
    form.ends = localInputFromSeconds(slots.endsAt)
    return
  }
  if (nextKind === 'space') {
    form.query = typeof slots.query === 'string' ? slots.query : ''
    form.purpose = slots.purpose === 'classroom' || slots.purpose === 'service_window' ? slots.purpose : ''
    form.preferredVenue = typeof slots.preferredVenue === 'string' ? slots.preferredVenue : ''
    form.starts = localInputFromSeconds(slots.startsAt)
    form.ends = localInputFromSeconds(slots.endsAt)
    return
  }
  if (nextKind === 'todo') {
    form.todoTitle = typeof slots.title === 'string' ? slots.title : ''
    form.starts = localInputFromSeconds(slots.startsAt)
    form.ends = localInputFromSeconds(slots.endsAt)
    return
  }
  if (nextKind === 'repair') {
    form.repairLocation = typeof slots.location === 'string' ? slots.location : ''
    form.repairDescription = typeof slots.description === 'string' ? slots.description : ''
    form.starts = localInputFromSeconds(slots.startsAt)
    form.ends = localInputFromSeconds(slots.endsAt)
    return
  }
  form.courses = Array.isArray(slots.courses)
    ? slots.courses.map((item: any) => `${item?.credits ?? ''}, ${item?.score ?? ''}`).join('\n') : ''
  form.requiredCredits = typeof slots.requiredCredits === 'number' ? slots.requiredCredits : ''
  form.grade = typeof slots.grade === 'number' ? slots.grade : ''
  form.rankPercent = typeof slots.rankPercent === 'number' ? slots.rankPercent : ''
  form.comprehensiveRankPercent = typeof slots.comprehensiveRankPercent === 'number' ? slots.comprehensiveRankPercent : ''
  form.exceptionalEvidence = slots.exceptionalEvidence === true
  form.basicConditions = slots.basicConditions === true
}

export function buildWorkflowPayload(form: WorkflowFormValues): Record<string, any> {
  if (form.kind === 'leave') {
    return { kind: 'leave', course: form.course.trim(), startsAt: seconds(form.starts), endsAt: seconds(form.ends), reason: form.reason, exam: form.exam }
  }
  if (form.kind === 'space') {
    return {
      kind: 'space', query: form.query.trim(), startsAt: seconds(form.starts), endsAt: seconds(form.ends),
      ...(form.purpose ? { purpose: form.purpose } : {}),
      ...(form.preferredVenue ? { preferredVenue: form.preferredVenue } : {}),
    }
  }
  if (form.kind === 'todo') {
    return {
      kind: 'todo', title: form.todoTitle.trim(),
      ...(form.starts ? { startsAt: seconds(form.starts) } : {}),
      ...(form.ends ? { endsAt: seconds(form.ends) } : {}),
    }
  }
  if (form.kind === 'repair') {
    return {
      kind: 'repair', location: form.repairLocation.trim(), description: form.repairDescription.trim(),
      ...(form.starts ? { startsAt: seconds(form.starts) } : {}),
      ...(form.ends ? { endsAt: seconds(form.ends) } : {}),
    }
  }
  const parsed = form.courses.split(/\r?\n/).map(line => line.trim()).filter(Boolean).map(line => {
    const [credit, score, ...extra] = line.split(/[,，\s]+/)
    if (extra.length) throw new Error('每门课程只填写“学分,成绩”两项')
    return { credits: Number(credit), score: Number(score) }
  })
  if (!parsed.length || parsed.some(x => !Number.isFinite(x.credits) || !Number.isFinite(x.score))) {
    throw new Error('请按“学分,成绩”逐行填写课程')
  }
  return {
    kind: 'eligibility', courses: parsed, requiredCredits: Number(form.requiredCredits), grade: Number(form.grade),
    rankPercent: Number(form.rankPercent), comprehensiveRankPercent: Number(form.comprehensiveRankPercent),
    exceptionalEvidence: form.exceptionalEvidence, basicConditions: form.basicConditions,
  }
}

export function verifiedChoice(w?: Workflow): Candidate | undefined {
  if (w?.kind !== 'space' || w.input?.kind !== 'space') return
  const choice = w.result.selected
  if (!choice?.venue || !choice.resourceKey || choice.venue !== w.venue || choice.resourceKey !== w.resourceKey ||
      choice.startsAt !== w.input.startsAt || choice.endsAt !== w.input.endsAt ||
      w.startsAt !== choice.startsAt || w.endsAt !== choice.endsAt || choice.route?.to !== choice.venue) return
  const candidate = w.result.candidates?.find(x => x.resourceKey === choice.resourceKey)
  if (candidate?.venue !== choice.venue || candidate.mapPath !== choice.mapPath ||
      candidate.route?.from !== choice.route.from || candidate.route?.to !== choice.venue) return
  return choice
}

export function localRules(w: Workflow) {
  return w.citations.filter(c => c.sourceMode !== 'live-ai' && !c.clauseId.startsWith('live-'))
}

export function draftIssue(w: Workflow, at: number) {
  if (w.state === 'expired' || (w.state === 'draft' && !(w.expires > at))) return '草稿已过期，请重新生成。'
  if (w.state !== 'draft') return ''
  if (w.result.confirmationBlocked !== false) return '存在冲突或尚未完成核对，暂不可确认。'
  if (w.kind === 'space' && !verifiedChoice(w)) return '地点或时段不一致，请重新生成。'
  const { startsAt, endsAt } = w.input
  if ((w.kind === 'space' || w.kind === 'leave' || startsAt || endsAt) && !(startsAt > at && endsAt > startsAt)) {
    return '原定时段已失效，请重新选择。'
  }
  return ''
}

export function editableDraft(w: Workflow, at: number) {
  return w.state === 'draft' && !draftIssue(w, at)
}

export function selectableInBatch(batch: BatchWorkflow | undefined, batchUnverified: boolean, w: Workflow, at: number) {
  return !batchUnverified && ['draft', 'partially_submitted'].includes(batch?.state || '') && editableDraft(w, at)
}

export function stateLabel(w: Workflow, at: number) {
  return w.state === 'draft' && w.expires <= at ? '已过期' : STATE_LABELS[w.state] || w.state
}

export function actionDetails(w: Workflow) {
  const input = w.input
  const details: string[] = []
  if (w.kind === 'repair') details.push('地点 ' + input.location, '故障 ' + input.description)
  if (w.kind === 'leave') details.push(input.course, input.reason === 'illness' ? '因病' : '其他特殊情况', input.exam ? '期末缓考' : '普通请假')
  if (w.kind === 'space' && verifiedChoice(w)) details.push('地点 ' + w.venue)
  if (w.kind === 'todo') details.push(input.title)
  if (input.startsAt && input.endsAt) {
    const format = (value: number) => new Date(value * 1000).toLocaleString('zh-CN', { hour12: false })
    details.push('本机时间 ' + format(input.startsAt) + ' 至 ' + format(input.endsAt))
  } else if (w.kind === 'todo' || w.kind === 'repair' || w.kind === 'eligibility') {
    details.push('未指定时间，默认在确认后 3 天提醒')
  }
  return details.join(' · ')
}

export function boundary(w: Workflow) {
  const r = w.result
  return r.honestBoundary || r.decisionBoundary || r.reservationBoundary || r.boundary
}

export function parseModeLabel(mode?: ParseMode) {
  return mode === 'live-llm' ? '大模型解析' : mode === 'deterministic-parser' ? '本地规则解析' : ''
}

export function sourceModeLabel(w: Workflow) {
  return w.sourceMode === 'live-ai' ? '生成时检索过我的资料' : localRules(w).length ? '本地制度依据' : '按填写内容核对'
}

export function collectGuards(items: Workflow[]): GuardItem[] {
  return items.flatMap(item => {
    const guard = item.policyGuard || item.result.policyGuard
    if (!guard || (!['leave', 'eligibility'].includes(item.kind) && guard.status !== 'matched')) return []
    const matched = guard.status === 'matched' && Array.isArray(guard.clauses) && guard.clauses.length > 0
    return [{ item, guard, matched }]
  })
}

export function validateBatchPayload(item: BatchWorkflow, id = item.batchId, minRevision = 1) {
  if (!id || item.batchId !== id || !Number.isInteger(item.revision) || item.revision < minRevision ||
      !Array.isArray(item.actions) || item.actions.length < 2 || item.actions.length > 3 ||
      new Set(item.actions.map(w => w.id)).size !== item.actions.length ||
      item.actions.some(w => !w.id || (w.batchId && w.batchId !== id) || !w.input || !w.result)) {
    throw new Error('复合草稿不完整或版本已变化，请重新核对。')
  }
}
