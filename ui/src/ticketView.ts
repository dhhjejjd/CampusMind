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

// Match the former Array.find lookup, including first occurrence on duplicate rows.
// Only event_id changes invalidate this index. Values retain the live ticket object.
export function indexTickets<T extends {event_id:number}>(tickets: readonly T[]) {
  const byEvent = new Map<number,T>()
  for (const ticket of tickets) {
    const id = ticket.event_id
    if (!Number.isNaN(id) && !byEvent.has(id)) byEvent.set(id, ticket)
  }
  return byEvent
}

// Count once per catalog change, independent of which month is currently visible.
export function ticketDays(
  catalog: readonly {id:number; phase:string; starts:number}[],
  tickets: ReadonlyMap<number,unknown>,
  dayStamp: (seconds:number) => string,
) {
  const counts = new Map<string,number>()
  for (const e of catalog) {
    if (e.phase === 'cancelled' || !tickets.has(e.id)) continue
    const day = dayStamp(e.starts)
    counts.set(day, (counts.get(day) ?? 0) + 1)
  }
  return counts
}
