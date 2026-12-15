import type { EventRow } from '../store'

type Ticket = { event_id: number; state: string; expires?: number }
export type BusyTime = { starts: number; ends: number; source: string }

export function wishTickets(events: EventRow[], tickets: Ticket[], now: number) {
  const held = new Map<number, string>()
  for (const ticket of tickets) {
    if (ticket.state === 'booked' || ticket.state === 'in')
      held.set(ticket.event_id, '票夹')
    else if (ticket.state === 'offered' && Number(ticket.expires) > now)
      held.set(ticket.event_id, '票夹 · 候补邀请')
  }
  const busy: BusyTime[] = []
  for (const event of events) {
    const kind = held.get(event.id)
    if (kind && event.phase === 'live')
      busy.push({ starts: event.starts, ends: event.ends, source: kind + ' · ' + event.title })
  }
  return busy
}

// Adjacent intervals are allowed when no transfer time is requested.
export function checkWishTime(starts: number, before: number, after: number, busy: BusyTime[]) {
  const ends = starts + 3600
  const hits = []
  for (const row of busy) {
    const prior = row.ends <= starts
    const overlap = row.starts < ends && row.ends > starts
    const gap = prior ? starts - row.ends : row.starts - ends
    const short = Math.ceil(((prior ? before : after) * 60 - gap) / 60)
    if (!overlap && short <= 0) continue
    hits.push({
      ...row,
      overlap,
      reason: overlap ? '时间重叠' : (prior ? '场前' : '场后') + '还差 ' + short + ' 分钟',
    })
  }
  hits.sort((a, b) => Number(b.overlap) - Number(a.overlap) || a.starts - b.starts)
  const state = hits.length === 0 ? 'clear' : hits[0].overlap ? 'conflict' : 'tight'
  return { starts, ends, hits, state } as const
}
