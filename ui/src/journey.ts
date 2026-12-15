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
export type Strategy='interest'|'walk'|'margin'
export type Route = {
  tight?:number
  retained?:number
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
// Reset after an overnight break, never at midnight alone.
export function newDeparture(end:number,start:number) {
  return start-end>=14400 && Math.floor((end+28800)/86400)!==Math.floor((start+28800)/86400)
}
export function journeys(
  input: Stop[],
  distance: Distance,
  gap: number,
  locked: number[] = [],
  k = 3,
  existing: ReadonlySet<number> = new Set(),
  strategy:Strategy='interest',
  indexed=true,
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
  // All three orders are additive. For equal end stop and remaining budget,
  // extending two prefixes by the same suffix cannot reverse the first differing score.
  const order=(a:Route,b:Route)=>(b.retained??0)-(a.retained??0)||
    (strategy==='interest'?0:b.count-a.count)||
    (strategy==='margin'?(a.tight??0)-(b.tight??0):0)||
    (strategy==='walk'?a.walk-b.walk:0)||rank(a,b)
  const must = (x: Stop) => x.fixed || locked.includes(x.id)
  const empty: Route = { rows: [], benefit: 0, meters: 0, walk: 0, count: 0 }
  const allowance = Math.min(3,Math.max(0,20-existing.size))
  // Group prefixes by new stops. Existing entries never spend a suggestion.
  const used = new WeakMap<Route,number>([[empty,0]])
  // Same-day fast path. For each (source, destination), move a cursor through
  // end times as departure windows grow. Extend only the best k reachable
  // prefixes per budget at each source. Overnight resets and margin penalties
  // depend on the exact predecessor, so those use the reference scan.
  const byPlace=new Map<string,Stop[]>()
  for(const e of list){
    if(!byPlace.has(e.place))byPlace.set(e.place,[])
    byPlace.get(e.place)!.push(e)
  }
  const day=(t:number)=>Math.floor((t+28800)/86400)
  const fast=indexed&&list.length>=48&&strategy!=='margin'&&byPlace.size<=12&&list.every(e=>day(e.ends)===day(list[0].starts))
  if(fast)for(const group of byPlace.values())group.sort((a,b)=>a.ends-b.ends)
  const cursors=new Map<string,{index:number,best:Route[][],seconds:number}>()
  const reached=new Map<number,Route[]>()
  function eligible(to:Stop):Route[]{
    if(!fast)return frontier
    const result:Route[]=frontier[0]===empty?[empty]:[]
    for(const [place,group] of byPlace){
      const key=JSON.stringify([place,to.place])
      let cursor=cursors.get(key)
      if(!cursor){
        const meters=place===to.place?0:distance(place,to.place)
        cursor={index:0,best:[[],[],[],[]],seconds:meters!=null&&meters>=0?Math.ceil(meters/1.2)+gap:Infinity}
        cursors.set(key,cursor)
      }
      while(cursor.index<group.length&&group[cursor.index].ends+cursor.seconds<=to.starts){
        const prior=group[cursor.index++]
        for(const path of reached.get(prior.id)??[]){
          const best=cursor.best[used.get(path)!]
          best.push(path)
          best.sort(order)
          if(best.length>k)best.pop()
        }
      }
      for(const bucket of cursor.best)result.push(...bucket)
    }
    return result
  }
  let frontier = [empty]
  for (const e of list) {
    if (e.blocked) {
      if (must(e)) return fail(e.title + ' · ' + e.blocked)
      continue
    }
    const byLength: Route[][] = [[], [], [], []]
    let reason = '时间冲突或计划已达上限'
    for (const prev of eligible(e)) {
      const count = prev.count + Number(!e.fixed)
      const added = used.get(prev)! + Number(!e.fixed && !existing.has(e.id))
      if (added > allowance) continue
      const last = prev.rows.at(-1)
      if (last && last.ends > e.starts) continue
      const reset = last && newDeparture(last.ends,e.starts)
      const meters =
        !last || reset || last.place === e.place ? 0 : distance(last.place, e.place)
      if (meters == null || !Number.isFinite(meters) || meters < 0) {
        reason = '缺少可核对的步行路线'
        continue
      }
      const walk = Math.ceil(meters / 1.2)
      if (last && !reset && last.ends + walk + gap > e.starts) {
        reason = '步行和缓冲时间不足'
        continue
      }
      const bucket=byLength[added]
      const nextRoute = {
        retained:(prev.retained??0)+Number(!e.fixed&&existing.has(e.id)),
        tight:(prev.tight??0)+Number(!!last&&!reset&&e.starts-last.ends-walk-gap<300),
        rows: [...prev.rows, e],
        count,
        benefit: prev.benefit + (e.fixed ? 0 : (e.points ?? 1)),
        meters: prev.meters + meters,
        walk: prev.walk + walk,
      }
      if(bucket.length===k&&order(nextRoute,bucket[k-1])>=0)continue
      used.set(nextRoute,added)
      const insert=bucket.findIndex(r=>order(nextRoute,r)<0)
      if(insert===-1)bucket.push(nextRoute)
      else bucket.splice(insert,0,nextRoute)
      if(bucket.length>k)bucket.pop()
    }
    const next = byLength.flat()
    if (!next.length) {
      reasons.set(e.id, reason)
      if (must(e)) return fail('无法衔接「' + e.title + '」 · ' + reason)
    }
    if(must(e)){
      reached.clear()
      cursors.clear()
      frontier=[...next]
    }else frontier.push(...next)
    if(fast)reached.set(e.id,next)
  }
  const routes = frontier
    .filter((r) => r.count)
    .sort(order)
    .slice(0, k)
  return {
    routes,
    error: routes.length
      ? ''
      : '没有可行组合，请核对必到日程、锁定项和缓冲时间',
    reasons,
  }
}
