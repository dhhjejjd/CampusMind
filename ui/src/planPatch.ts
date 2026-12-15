import { mandatory, sameStop, type SavedStop, type PlanSnapshot, type Ticket } from './planReview'
import type { EventRow } from './store'
import type {PreciseIntent} from './preciseIntent'
import { dayRange, type Constraints } from './agentJourney'

// Never interpret a date filter, a held ticket or a temporarily hidden event as a deletion.
export function localPatch(snapshot:PlanSnapshot|undefined,picks:SavedStop[],events:EventRow[],tickets:Ticket[],now:number,scope:Constraints|undefined,skipped:number[],locks:number[],intent?:PreciseIntent){
 const saved=snapshot?.saved??[]
 const selected=new Map<number,SavedStop>(picks.map(e=>[e.id,e]))
 const current=new Map(events.map(e=>[e.id,e]))
 const held=new Map(tickets.map(t=>[t.event_id,t]))
 const [start,end]=dayRange(scope?.day??'all',now)
 const preserveIds:number[]=[]
 const rows:SavedStop[]=[]
 const removed:SavedStop[]=[]
 for(const prev of saved){
  const pick=selected.get(prev.id)
  const live=current.get(prev.id)
  if(pick){
   rows.push(pick)
   selected.delete(prev.id)
   continue
  }
  const outside=!live||live.phase!=='live'||live.starts<start||live.starts>=end||live.starts<=now||live.starts<(intent?.departAt??0)||live.ends>(intent?.arriveBy??Infinity)
  if(!skipped.includes(prev.id)&&(outside||held.has(prev.id)||locks.includes(prev.id)||!sameStop(prev,live!))){
   preserveIds.push(prev.id)
   rows.push(prev)
  }else removed.push(prev)
 }
 rows.push(...selected.values())
 const lockedIds=locks.filter(id=>rows.some(e=>e.id===id))
 const staleLocks=locks.some(id=>!selected.has(id)&&!picks.some(p=>p.id===id)&&!mandatory(held.get(id),now))
 const error=staleLocks?'锁定场次不在可行范围，请先核对或解锁。':rows.length>20?'计划已超过 20 场，请先移除不需要的活动。':''
 return {rows,preserveIds,lockedIds,removed,error}
}
