// Times are integer seconds. A mandatory stop cuts the DAG: no edge may skip it.
export interface Stop {
  id: number
  title: string
  place: string
  starts: number
  ends: number
  fixed?: boolean
  points?: number
  blocked?: string
}
export type Distance = (a: string, b: string) => number | undefined
export type Route = {
  rows: Stop[]
  benefit: number
  meters: number
  walk: number
  count: number
}
export function rank(a: Route, b: Route) {
  return (
    b.benefit - a.benefit ||
    a.walk - b.walk ||
    a.meters - b.meters ||
    a.rows
      .map((x) => x.id)
      .join(',')
      .localeCompare(b.rows.map((x) => x.id).join(','), 'en')
  )
}
export function journeys(
  input: Stop[],
  distance: Distance,
  gap: number,
  locked: number[] = [],
  k = 3,
) {
  if (
    !Number.isInteger(gap) ||
    gap < 0 ||
    !Number.isInteger(k) ||
    k < 1 ||
    k > 10
  )
    throw Error('规划参数无效')
  const reasons = new Map<number, string>()
  const fail = (error: string) => ({ routes: [] as Route[], error, reasons })
  const seen = new Set<number>()
  const list = [...input].sort((a, b) => a.starts - b.starts || a.id - b.id)
  for (const e of list) {
    if (
      !Number.isSafeInteger(e.id) ||
      seen.has(e.id) ||
      ![e.starts, e.ends].every(Number.isSafeInteger) ||
      e.ends <= e.starts ||
      !e.place ||
      !Number.isSafeInteger(e.points ?? 1)
    )
      return fail('场次编号、时间或地点无效')
    seen.add(e.id)
    if (e.blocked) reasons.set(e.id, e.blocked)
  }
  if (locked.some((id) => !seen.has(id)))
    return fail('锁定场次已不在当前范围，请解除锁定')
  const must = (x: Stop) => x.fixed || locked.includes(x.id)
  const empty: Route = { rows: [], benefit: 0, meters: 0, walk: 0, count: 0 }
  let frontier = [empty]
  for (const e of list) {
    if (e.blocked) {
      if (must(e)) return fail(e.title + ' · ' + e.blocked)
      continue
    }
    const byLength: Route[][] = [[], [], [], []]
    let reason = '时间冲突或已达三场上限'
    for (const prev of frontier) {
      const count = prev.count + Number(!e.fixed)
      if (count > 3) continue
      const last = prev.rows.at(-1)
      if (last && last.ends > e.starts) continue
      const meters =
        !last || last.place === e.place ? 0 : distance(last.place, e.place)
      if (meters == null || !Number.isFinite(meters) || meters < 0) {
        reason = '缺少可核对的步行路线'
        continue
      }
      const walk = Math.ceil(meters / 1.2)
      if (last && last.ends + walk + gap > e.starts) {
        reason = '步行和缓冲时间不足'
        continue
      }
      byLength[count].push({
        rows: [...prev.rows, e],
        count,
        benefit: prev.benefit + (e.fixed ? 0 : (e.points ?? 1)),
        meters: prev.meters + meters,
        walk: prev.walk + walk,
      })
    }
    const next = byLength.flatMap((rows) => rows.sort(rank).slice(0, k))
    if (!next.length) {
      reasons.set(e.id, reason)
      if (must(e)) return fail('无法衔接「' + e.title + '」 · ' + reason)
    }
    frontier = must(e) ? next : frontier.concat(next)
  }
  const routes = frontier
    .filter((r) => r.count)
    .sort(rank)
    .slice(0, k)
  return {
    routes,
    error: routes.length
      ? ''
      : '没有可行组合，请核对必到日程、锁定项和缓冲时间',
    reasons,
  }
}
