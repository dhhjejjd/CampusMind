import type {EventRow} from './store'
import {sameStop,type PlanSnapshot,type Ticket} from './planReview'
import {newDeparture,type Distance} from './journey'

export type Reviewed=PlanSnapshot & {reviewedAt?:number}
type Move={event_id:number;new_place?:string;directions?:string}
export function dayAt(seconds:number){return Math.floor((seconds+28800)/86400)}
export function dueAt(seconds:number){
 const z=new Date((seconds+28800)*1000)
 return (z.getUTCMonth()+1)+'/'+z.getUTCDate()+' '+z.toISOString().slice(11,19)
}
// Both snapshots must be recent. A fresh board alone cannot renew the plan review.
export function outdated(server:number,review?:number,stateMs?:number){
 return [review,Number(stateMs)/1000].some(t=>!t||!Number.isFinite(t)||server-t>90||server-t< -5)
}
export function todaySummary(snapshot:Reviewed,events:EventRow[],tickets:Ticket[],moves:Move[],now:number,distance?:Distance){
 const saved=new Map(snapshot.saved.map(e=>[e.id,e]))
 const mine=new Map(tickets.filter(t=>['in','booked','offered','waiting'].includes(t.state)).map(t=>[t.event_id,t]))
 const notices=new Map(moves.map(m=>[m.event_id,m]))
 const byId=new Map(events.filter(e=>e.phase==='live').map(e=>[e.id,e]))
 const rows=Array.from(new Set([...saved.keys(),...mine.keys()])).flatMap(id=>{
  const old=saved.get(id),ticket=mine.get(id),live=byId.get(id),move=notices.get(id)
  if(!old&&(!live||live.ends<=now))return []
  const event=live||old!
  const closed=!live||live.ends<=now
  const reasons:string[]=[]
  const inconsistent=!!old&&(snapshot.liveVersions?.[id] !== (live?.revision??0)||!Array.isArray(snapshot.risks?.[id]))
  if(inconsistent)reasons.push('场次数据有更新，请重新同步')
  else if(old)reasons.push(...snapshot.risks![id])
  const changed=!!(live&&old&&!sameStop(old,live))
  if(changed&&!inconsistent&&!reasons.length)reasons.push('场次内容已更新')
  if(move)reasons.push('新地点待确认')
  const held=!closed&&(ticket?.state==='booked'||ticket?.state==='in')
  const offerUntil=!closed&&ticket?.state==='offered'&&Number(ticket.expires)>now?Math.min(Number(ticket.expires),event.ends):0
  const expired=!closed&&ticket?.state==='offered'&&!offerUntil
  let status=!live?'已关闭或不可见':closed?'已结束':ticket?.state==='in'?'已签到':held?'已报名':offerUntil?'邀请待确认':expired?'邀请已过期':ticket?.state==='waiting'?'排队候补':'仅计划 · 未报名'
  if(closed||expired)reasons.push(status)
  let hint=''
  if(!closed&&!ticket&&live){
   if(live.starts<=now)hint='活动已开始，请核对参与条件'
   else if(live.deadline<=now)hint='报名已截止'
   else if(Number(live.register_at)>now)hint=dueAt(live.register_at!)+' 开放报名'
   else if(live.deadline>0)hint=dueAt(live.deadline)+' 报名截止'
  }
  if(offerUntil)hint=dueAt(offerUntil)+' 前确认'
  return [{id,event,live,old,changed,closed,expired,move,held,status,hint,offerUntil,inconsistent,
    wallet:!!ticket,reasons:[...new Set(reasons)],transfer:'',departureChange:''}]
 }).sort((a,b)=>a.event.starts-b.event.starts||a.id-b.id)
 const active=rows.filter(r=>!r.closed&&!r.expired)
 const invitations=active.filter(r=>r.offerUntil).sort((a,b)=>a.offerUntil-b.offerUntil)
 const booked=active.filter(r=>r.held)
 // Only a confirmed predecessor is a valid conditional starting point. Never infer GPS.
 const prior=events.filter(e=>e.phase==='live'&&e.ends<=now&&['booked','in'].includes(mine.get(e.id)?.state||''))
  .sort((a,b)=>b.ends-a.ends)[0]
 const buffer=snapshot.gap??15
 for(const r of active){
  const e=r.event
  if(e.starts<=now||r.inconsistent)continue
  const prev=booked.filter(b=>b.id!==r.id&&b.event.starts<=e.starts).sort((a,b)=>b.event.ends-a.event.ends)[0]
  const from=prev?.event??prior
  if(!from||prev?.inconsistent||newDeparture(from.ends,e.starts))continue
  if(from.ends>e.starts){
   r.reasons.push('与已报名的「'+from.title+'」时间冲突')
   continue
  }
  const meters=from.place===e.place?0:distance?.(from.place,e.place)
  if(meters==null||!Number.isFinite(meters)||meters<0){
   if(!r.reasons.some(x=>x.includes('路线待核实')))r.reasons.push('跨馆路线待核实')
   continue
  }
  const seconds=Math.ceil(meters/1.2)
  const leave=e.starts-seconds-buffer*60
  r.transfer='若从'+from.place+'出发，建议最晚 '+dueAt(leave)+' 离开（'+
    (meters?'步行约 '+Math.ceil(seconds/60)+' 分钟，':'同场馆，')+'预留 '+buffer+' 分钟）'
  // Compare like for like: one departure point, the current route policy and buffer.
  // This is a conditional estimate, never a claim about the student's location.
  if(r.old && r.old.place!==e.place && r.old.starts===e.starts && !prev?.changed){
   const oldMeters=from.place===r.old.place?0:distance?.(from.place,r.old.place)
   if(oldMeters!=null && Number.isFinite(oldMeters) && oldMeters>=0){
    const extra=seconds-Math.ceil(oldMeters/1.2)
    const missing=from.ends-leave
    if(missing>0){
     r.departureChange='若等上一场结束再走，按预留时间还差 '+Math.ceil(missing/60)+' 分钟。请核对两场安排。'
    }else if(now>leave){
     r.departureChange='如果还在'+from.place+'，已过建议出发时间。请核对路线。'
    }else if(extra>0){
     r.departureChange='换场后，建议比原计划提前 '+Math.ceil(extra/60)+' 分钟出发。'
    }else{
     const saved=Math.floor(-extra/60)
     r.departureChange=saved?'换场后，从同一起点预计少走 '+saved+' 分钟。':'换场后，从同一起点无需提前出发。'
    }
   }
  }
  if(from.ends>leave&&!r.reasons.some(x=>x.includes('步行与缓冲不足')))r.reasons.push('上一场结束后转场时间不足')
  else if(now>leave)r.reasons.push('已过建议出发时间，请核对路线')
 }
 const next=booked.find(r=>r.event.starts>now)||booked[0]
 const focus=next??invitations[0]??active[0]
 const flagged=rows.filter(r=>r.reasons.length)
 return {rows,flagged,focus,invitations}
}
