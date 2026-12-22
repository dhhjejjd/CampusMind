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
  // Compare scores before allocating a path. In a dense graph most extensions
  // cannot enter a full bucket. Keep tie keys local to this snapshot only.
  const keys = new WeakMap<Route,string>()
  function ids(route:Route) {
    let key=keys.get(route)
    if(key===undefined){
      key=route.rows.map(row=>row.id).join(',')
      keys.set(route,key)
    }
    return key
  }
  function compareScore(retained:number,count:number,tight:number,walk:number,benefit:number,meters:number,b:Route){
    return (b.retained??0)-retained ||
      (strategy==='interest'?0:b.count-count) ||
      (strategy==='margin'?tight-(b.tight??0):0) ||
      (strategy==='walk'?walk-b.walk:0) ||
      b.benefit-benefit || walk-b.walk || meters-b.meters
  }
  const order=(a:Route,b:Route)=>compareScore(a.retained??0,a.count,a.tight??0,a.walk,a.benefit,a.meters,b)
    || ids(a).localeCompare(ids(b),'en')
  function keepBest(bucket:Route[],path:Route) {
    let pos=bucket.length
    while(pos>0 && order(path,bucket[pos-1])<0)pos--
    if(pos>=k)return
    bucket.splice(pos,0,path)
    if(bucket.length>k)bucket.pop()
  }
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
    // Mandatory stops reset the index. Inspect every prefix at that boundary
    // so unreachable paths can explain why the whole plan would fail.
    if(!fast || must(to))return frontier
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
          keepBest(best,path)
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
      const retained=(prev.retained??0)+Number(!e.fixed&&existing.has(e.id))
      const tight=(prev.tight??0)+Number(!!last&&!reset&&e.starts-last.ends-walk-gap<300)
      const benefit=prev.benefit+(e.fixed?0:(e.points??1))
      const totalMeters=prev.meters+meters, totalWalk=prev.walk+walk
      if(bucket.length===k) {
        const worst=bucket[k-1]
        const cmp=compareScore(retained,count,tight,totalWalk,benefit,totalMeters,worst)
        if(cmp>0)continue
        if(cmp===0){
          const key=last?ids(prev)+','+e.id:String(e.id)
          if(key.localeCompare(ids(worst),'en')>=0)continue
        }
      }
      const nextRoute={retained,tight,rows:[...prev.rows,e],count,benefit,meters:totalMeters,walk:totalWalk}
      used.set(nextRoute,added)
      keepBest(bucket,nextRoute)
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
