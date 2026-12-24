import type { EventRow } from './store'

export type VenueStat = { venue: string; booked: number; capacity: number; events: number }

export function venueStats(events: EventRow[], now = Date.now() / 1000): VenueStat[] {
  const active = events.filter(e => e.phase === 'live' && e.starts <= now && now < e.ends)
  const grouped = new Map<string, VenueStat>()
  for (const event of active) {
    const stat = grouped.get(event.place) || { venue: event.place, booked: 0, capacity: 0, events: 0 }
    stat.events += 1
    stat.capacity += Math.max(0, Number(event.capacity || 0))
    stat.booked += Math.max(0, Number(event.booked || 0)) + Math.max(0, Number(event.offered || 0))
    grouped.set(event.place, stat)
  }
  return [...grouped.values()]
}
