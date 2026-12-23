import type {CalendarSlot} from './calendarImport'
import type {PreciseIntent} from './preciseIntent'
import {newDeparture,type Distance,type Stop} from './journey'

export type WindowRules={slots:CalendarSlot[]; intent?:PreciseIntent}
type Interval=Pick<Stop,'place'|'starts'|'ends'>
// All bounds are epoch seconds. Unknown calendar locations constrain time only.
export function conflict(e:Interval, rules:WindowRules, distance:Distance, gap:number){
 const {intent:i,slots}=rules
 if(i?.departAt!=null&&e.starts<i.departAt)return '早于出发时间'
 if(i?.arriveBy!=null&&e.ends>i.arriveBy)return '超过最晚到达时间'
 let after=i?.departAt,before=i?.arriveBy,origin=i?.from,dest=i?.to
 for(const slot of slots){
  if(slot.starts<e.ends&&slot.ends>e.starts)return slot.source==='ics'?'与导入日程重叠':'与手动时段重叠'
  if(slot.place&&slot.ends<=e.starts&&slot.ends>=(after??0)&&!newDeparture(slot.ends,e.starts)){
   if(slot.ends===after&&origin&&slot.place!==origin)return '同一出发时间有不同地点'
   after=slot.ends;origin=slot.place
  }
  if(slot.place&&slot.starts>=e.ends&&slot.starts<=(before??Infinity)&&!newDeparture(e.ends,slot.starts)){
   if(slot.starts===before&&dest&&slot.place!==dest)return '同一到达时间有不同地点'
   before=slot.starts;dest=slot.place
  }
 }
 function check(a:string,b:string,span:number,leg:string){
  const meters=a===b?0:distance(a,b)
  if(meters==null||!Number.isFinite(meters)||meters<0)return leg+'路线待核实'
  const deficit=Math.ceil(meters/1.2)+gap*60-span
  return deficit>0?leg+'时间不足（还差 '+Math.ceil(deficit/60)+' 分钟）':''
 }
 return (origin&&after!=null&&check(origin,e.place,e.starts-after,'出发'))||
  (dest&&before!=null&&check(e.place,dest,before-e.ends,'到达'))||''
}
