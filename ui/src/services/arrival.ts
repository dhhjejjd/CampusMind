import type {CalendarSlot} from './calendarImport'
import type {Distance} from './journey'

type Stop = {starts:number;ends:number;place:string}
export function arrival(event:Stop, slots:CalendarSlot[], meters:Distance|undefined,
                        speed:number, buffer:number, now:number) {
 const before=slots.filter(slot=>slot.ends<=event.starts).sort((a,b)=>b.ends-a.ends)
 const overlap=slots.find(slot=>slot.starts<event.ends&&slot.ends>event.starts)
 if(overlap)return {type:'overlap' as const,slot:overlap}
 const from=before[0]
 if(!from||event.starts-from.ends>7200)return {type:'none' as const}
 if(!from.place || before.some(s=>s.ends===from.ends&&s.place!==from.place))return {type:'unknown' as const}
 const distance=from.place===event.place?0:meters?.(from.place,event.place)
 if(distance==null||!Number.isFinite(distance)||distance<0||!(speed>0))return {type:'unknown' as const}
 const walk=Math.ceil(distance/speed/60)
 const leave=event.starts-(walk+buffer)*60
 return {type:'route' as const,from:from.place,walk,leave,
   margin:Math.floor((leave-Math.max(from.ends,now))/60)}
}
