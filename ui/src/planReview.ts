import type { EventRow } from './store'
import { newDeparture, type Distance } from './journey'

export type SavedStop = Pick<EventRow, 'id'|'title'|'place'|'starts'|'ends'|'revision'>
export interface PlanSnapshot {
 owner?:string; journeySupported?:boolean; journeyExpired?:boolean
 journey?:{day:string;period:string;theme:string;avoid:string;strategy:import('./journey').Strategy;expires:number;label:string}
 revision:number; saved:SavedStop[]; eligible:boolean; gap?:number; avoidSteps?:boolean; preserve?:boolean; lockedIds?:number[]; risks?:Record<string,string[]>; liveVersions?:Record<string,number> }
export type Duty = {stage:string; phase:string; starts:number; ends:number}
export type Ticket = {event_id:number; state:string; expires?:number}
export function accepted(shifts:Duty[]){
 return shifts.filter(x=>x.stage==='accepted'&&x.phase==='live')
}
export function overlaps(a:Pick<Duty,'starts'|'ends'>,b:Pick<Duty,'starts'|'ends'>){
 return a.starts<b.ends&&b.starts<a.ends
}
export function mandatory(t:Ticket|undefined,now:number){
 return !!t&&(t.state==='booked'||t.state==='in'||t.state==='offered'&&Number(t.expires)>now)
}
export function sameStop(a:SavedStop,b:SavedStop){
 return a.id===b.id&&a.revision===b.revision&&a.starts===b.starts&&a.ends===b.ends&&a.place===b.place&&a.title===b.title
}
export function changes(original:SavedStop[],proposal:SavedStop[]){
 const old=new Map(original.map(row=>[row.id,row]))
 const ids=new Set(proposal.map(x=>x.id))
 const added:SavedStop[]=[],kept:SavedStop[]=[],updated:SavedStop[]=[]
 for(const row of proposal){
  const prev=old.get(row.id)
  if(!prev)added.push(row)
  else if(sameStop(prev,row))kept.push(row)
  else updated.push(row)
 }
 return {kept,updated,added,removed:original.filter(row=>!ids.has(row.id))}
}
export function assess(plan:PlanSnapshot,events:EventRow[],tickets:Ticket[],shifts:Duty[],now:number,gap:number,distance?:Distance){
 const byId=new Map(events.map(e=>[e.id,e]))
 const mine=new Map(tickets.map(t=>[t.event_id,t]))
 const fixed=events.filter(e=>e.phase==='live'&&e.ends>now&&mandatory(mine.get(e.id),now))
 const duty=accepted(shifts)
 const review=plan.saved.map(old=>{
  const live=byId.get(old.id),ticket=mine.get(old.id)
  const reasons:string[]=[]
  let note='',usable=false
  if(!live||live.phase!=='live')reasons.push('已关闭或不可见')
  else if(live.ends<=now)reasons.push('已结束')
  else{
   if(!sameStop(live,old))reasons.push(live.starts!==old.starts||live.ends!==old.ends?'时间已调整':live.place!==old.place?'地点已调整':'场次已更新')
   if(mandatory(ticket,now))note=ticket!.state==='in'?'已签到':ticket!.state==='booked'?'已报名':'预留待确认'
   else if(ticket)reasons.push(ticket.state==='waiting'?'候补中':'请核对票夹')
   else if(!plan.eligible)reasons.push('请核对参与资格')
   else if(live.starts<=now)reasons.push('已开始')
   else if(now>=live.deadline)reasons.push('报名已截止')
   else if(now<Number(live.register_at||0))note='报名尚未开始'
   else if(Number(live.waiting)>0)reasons.push('需排队候补')
   else if(live.capacity<=Number(live.booked)+Number(live.offered||0))reasons.push('暂无余位')
   else {note='可报名';usable=true}
   if(duty.some(d=>overlaps(d,live)))reasons.push('与已接受岗位冲突')
  }
  return {old,live,note,reasons,usable}
 })
 // Only adjacent stops require transfer checks. Past events cannot block a new day.
 const timeline=new Map(fixed.map(e=>[e.id,e]))
 for(const row of review)if(row.live&&row.usable)timeline.set(row.live.id,row.live)
 const order=[...timeline.values()].sort((a,b)=>a.starts-b.starts||a.id-b.id)
 const indexed=new Map(review.map(row=>[row.old.id,row]))
 function warn(a:EventRow,b:EventRow,label:string){
  for(const [x,y] of [[a,b],[b,a]]){
   const row=indexed.get(x.id)
   if(row&&!row.reasons.includes(label+' · '+y.title))row.reasons.push(label+' · '+y.title)
  }
 }
 for(let i=1;i<order.length;i++){
  const b=order[i],a=order[i-1]
  for(let j=0;j<i;j++)if(overlaps(order[j],b))warn(order[j],b,'时间冲突')
  if(a.ends>b.starts||newDeparture(a.ends,b.starts))continue
  const meters=a.place===b.place?0:distance?.(a.place,b.place)
  if(meters==null)warn(a,b,'跨馆路线待核实')
  else if(a.ends+Math.ceil(meters/1.2)+gap*60>b.starts)warn(a,b,'步行与缓冲不足（约需 '+Math.ceil((Math.ceil(meters/1.2)+gap*60)/60)+' 分钟，间隔 '+Math.floor((b.starts-a.ends)/60)+' 分钟）')
 }
 return review
}
