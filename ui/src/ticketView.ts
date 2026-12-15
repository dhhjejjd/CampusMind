export const pocketTabs = [
  ['all', '全部'],
  ['upcoming', '待参加'],
  ['waiting', '候补中'],
  ['done', '已完成'],
] as const

// The profile summary links retain their narrower filters.
export const pocketAliases: Record<string, [string, string]> = {
  booked: ['upcoming', '已报名'],
  offered: ['waiting', '待确认'],
  in: ['done', '已签到'],
  past: ['all', '历史'],
}

export function pocketFor(state: string, ended: boolean) {
  if (state === 'in') return 'done'
  if (ended) return 'all'
  if (state === 'booked') return 'upcoming'
  if (state === 'waiting' || state === 'offered') return 'waiting'
  return 'all'
}

export function badgeFor(state: string) {
  if (['booked', 'in', 'active', 'open', 'live'].includes(state)) return 'positive'
  if (['offered', 'pending', 'wait', 'waiting'].includes(state)) return 'attention'
  if (['cancelled', 'rejected', 'expired'].includes(state)) return 'negative'
  return 'neutral'
}
