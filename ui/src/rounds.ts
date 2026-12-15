// Only the participant's own reply or the organiser's counts reach the detail view.
export type RoundStage = 'none'|'pending'|'ready'|'declined'|'withdrawn'|'expired'|'stale'|'confirmed'
export type RoundPlan = {
  stage:Exclude<RoundStage,'none'>; planId:string
  starts:number; ends:number; split:number; replyUntil:number
  checkinStart:number; checkinStop:number; confirmIssue?:string
  version?:number; deviceKeys?:string[]
  desks?:number; extra?:number; invitedCount?:number; agreeCount?:number
  choice?:'pending'|'agree'|'decline'|'kept'; round?:1|2
  confirmedAt?:number; receiptCount?:number; deviceKey?:string; receiptId?:string
}
export type RoundStatus = {
  eventId:number; now:number; devices?:string[]; revision?:number
} & ({stage:'none'}|RoundPlan)
export type RoundDraft = {
  eventId:number; revision:number; snapshot:string; desks:number; extra:number
  devices:string[]; split:number; replyUntil:number
}
export type RoundRequest = (RoundDraft & {action:'invite'; requestId:string})
  | {eventId:number; action:'withdraw'|'confirm'; planId:string; version:number}
  | {eventId:number; action:'agree'|'decline'; planId:string}

// Secure contexts have randomUUID. HTTP on the local campus network still has getRandomValues.
export function roundRequestId(source:Crypto=crypto){
  if(typeof source.randomUUID==='function')return source.randomUUID()
  const bytes=source.getRandomValues(new Uint8Array(16))
  bytes[6]=(bytes[6]&15)|64
  bytes[8]=(bytes[8]&63)|128
  return Array.from(bytes,(b,i)=>([4,6,8,10].includes(i)?'-':'')+b.toString(16).padStart(2,'0')).join('')
}

export function countdown(remaining:number){
  if(remaining<=0)return '已截止'
  const hours=Math.floor(remaining/3600)
  return (hours?hours+' 小时 ':'')+Math.floor(remaining%3600/60)+' 分 '+remaining%60+' 秒'
}

// datetime-local has no zone. Never interpret the campus time in the browser's own zone.
export function campusInput(seconds:number) {
  const stamp = new Date((seconds+8*3600)*1000).toISOString()
  return stamp.slice(0,seconds%60 ? 19 : 16)
}
export const campusSeconds=(stamp:string)=>Date.parse(stamp+'+08:00')/1000
export const roundTime=(seconds:number)=>campusInput(seconds).replace('T',' ')
export function roundRange(from:number,to:number){
  const end=roundTime(to)
  return roundTime(from)+' – '+(roundTime(from).slice(0,10)===end.slice(0,10)?end.slice(11):end)
}
export const accepting=(s:RoundStage)=>s==='pending'||s==='ready'
export function defaultWindow(starts:number, ends:number, now:number){
  const mid=Math.round((starts+ends)/120)*60
  const split=Math.min(ends-300,Math.max(starts+300,mid))
  const replyUntil=Math.min(starts,Math.ceil((now+86400)/60)*60)
  return {split,replyUntil}
}
