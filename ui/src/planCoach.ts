import {newDeparture, type Distance, type Stop} from './journey'
import {accepted, overlaps, type Duty} from './planReview'
import {dayRange, type BusySlot} from './agentJourney'
import {conflict, type WindowRules} from './timeWindow'

export type Scenario = {index:number; minutes:number}

/** Only match complete what-if questions. A real booking instruction must never be swallowed. */
export function readScenario(text:string):Scenario|undefined {
  const m=text.trim().match(/^(?:如果|假如|假设|要是)?第([一二三123])场(?:活动)?(?:延长|晚结束|延迟|拖堂|延后结束)(半小时|一小时|[1-9]\d{0,2}分钟)(?:结束)?(?:会怎样|怎么办|呢|还能赶上吗|有什么影响)?[？?。]?$/)
  if(!m)return
  const minutes=m[2]==='半小时'?30:m[2]==='一小时'?60:parseInt(m[2])
  if(minutes>120)return
  return {index:'一二三123'.indexOf(m[1])%3,minutes}
}

export interface Context {
  now:number
  distance:Distance
  gap:number
  duties:Duty[]
  busy:BusySlot[]
  window:WindowRules
}

/** Keep original starts, attendance, travel mode and other events fixed. No mutations or I/O. */
export function delayImpact(rows:Stop[], id:number, minutes:number, ctx:Context) {
  const index=rows.findIndex(e=>e.id===id)
  if(index<0||rows[index].fixed||!Number.isInteger(minutes)||minutes<1||minutes>120)return
  const original=rows[index], next=rows[index+1]
  const later={...original,ends:original.ends+minutes*60}
  const issues:string[]=[]
  const condition=conflict(later,ctx.window,ctx.distance,ctx.gap)
  if(condition)issues.push(condition)
  if(accepted(ctx.duties).some(d=>overlaps(d,later)))issues.push('与已接受的岗位重叠')
  for(const slot of ctx.busy){
    const day=dayRange(slot.day,ctx.now)[0]
    const [a,b]=slot.period==='上午'?[0,12]:slot.period==='下午'?[12,18]:[18,24]
    if(later.starts<day+b*3600&&later.ends>day+a*3600)issues.push('与标记的忙碌时段重叠')
  }
  function margin(end:number){
    if(!next||newDeparture(end,next.starts))return
    const meters=next.place===original.place?0:ctx.distance(original.place,next.place)
    if(meters==null||meters<0||!Number.isFinite(meters))return
    return Math.floor((next.starts-end-Math.ceil(meters/1.2)-ctx.gap*60)/60)
  }
  const after=margin(later.ends)
  if(next&&!newDeparture(later.ends,next.starts)){
    if(after==null)issues.push('下一段步行路线待核实')
    else if(after<0)issues.push('赶往「'+next.title+'」还差 '+(-after)+' 分钟')
  }
  return {original,later,next,before:margin(original.ends),after,issues:[...new Set(issues)]}
}

export function cue(rows:{title:string;starts:number;deadline:number;capacity:number;booked:number;offered?:number}[],now:number){
  const next=rows.filter(e=>e.deadline>now&&e.starts>now).sort((a,b)=>a.deadline-b.deadline)[0]
  if(next&&next.deadline-now<=3600)return '「'+next.title+'」将在 '+Math.ceil((next.deadline-now)/60)+' 分钟内截止报名'
  const last=rows.find(e=>e.capacity-e.booked-(e.offered??0)===1)
  return last?'「'+last.title+'」仅余 1 席，预览后再确认':''
}

export function muted(now:number,quiet:boolean){
  const hour=Math.floor((now+28800)/3600)%24
  return quiet&&(hour>=22||hour<8)
}
