export type ActionType =
  | 'openEvent'
  | 'addToCalendar'
  | 'openGraph'
  | 'reviewBooking'
  | 'reviewSchedule'
  | 'openKnowledge'

export type AgentAction = {
  id: string
  type: ActionType
  label: string
  requiresConfirmation: boolean
  target: string
}

export type ActionCard = {
  id: string
  kind: 'recommendation' | 'swapComparison' | 'conflictReview' | 'noteOrganize'
  title: string
  summary: string
  requiresConfirmation: boolean
  actions: AgentAction[]
}

export function requiresConfirmation(
  actions: readonly Pick<AgentAction, 'requiresConfirmation'>[],
): boolean {
  return actions.some(action => action.requiresConfirmation)
}

function exact(obj: unknown, fields: string) {
  return !!obj && typeof obj === 'object' && Object.keys(obj).sort().join(',') === fields
}

// Only accept server facts. No executable targets may come from assistant prose.
export function normalizedCards(message: any): ActionCard[] {
  if (!Array.isArray(message?.actionCards) || !Array.isArray(message.facts)) return []
  const seen = new Set<string>()
  return message.actionCards.slice(0,5).filter((c: any) => {
    if (!exact(c,'actions,id,kind,requiresConfirmation,summary,title') ||
        typeof c.requiresConfirmation !== 'boolean' || typeof c.title !== 'string' || typeof c.summary !== 'string' ||
        !Array.isArray(c.actions) || seen.has(c.id)) return false
    let expected: [string,ActionType,string,boolean,string][]
    if (c.kind === 'conflictReview' && c.id === 'conflict:schedule')
      expected = [['open-schedule','reviewSchedule','打开我的行程',true,'/events?wallet=1&calendar=1']]
    else if (c.kind === 'noteOrganize' && c.id === 'note:organize')
      expected = [['open-knowledge','openKnowledge','打开隐私库',true,'/knowledge?section=personal']]
    else {
      if (!['recommendation','swapComparison'].includes(c.kind)) return false
      const fact = message.facts.find((f:any) => f && c.id === c.kind+':'+f.id && f.title === c.title)
      const n = Number(fact?.id)
      if (!Number.isSafeInteger(n) || n <= 0) return false
      expected = [
        ['open-'+n,'openEvent','查看活动',false,'/events?id='+n],
        ['calendar-'+n,'addToCalendar','加入日历',true,'event:'+n],
        ['booking-'+n,'reviewBooking','核对报名',true,'event:'+n],
        ['graph-'+n,'openGraph','查看关联',false,'/chat?graph=1&event='+n],
      ]
    }
    seen.add(c.id)
    const needsConfirmation = requiresConfirmation(
      expected.map(([, , , confirm]) => ({requiresConfirmation: confirm})),
    )
    return c.requiresConfirmation === needsConfirmation &&
      c.actions.length === expected.length && expected.every(([id,type,label,confirm,target],i) => {
      const a = c.actions[i]
      return exact(a,'id,label,requiresConfirmation,target,type') && a.id === id && a.type === type &&
        a.label === label && a.requiresConfirmation === confirm && a.target === target
    })
  })
}
