// Only the participant's own reply or the organiser's counts reach the detail view.
export type RoundStage = 'none'|'pending'|'ready'|'declined'|'withdrawn'|'expired'|'stale'|'confirmed'
export type RoundStatus = {
  eventId:number; stage:RoundStage; now:number
  starts:number; ends:number; split:number; replyUntil:number; planId:number|string
  devices?:string[]; revision?:number; version?:number; deviceKeys?:string[]
  desks?:number; extra?:number; invitedCount?:number; agreeCount?:number
  choice?:'pending'|'agree'|'decline'; round?:number
}
export type RoundDraft = {
  eventId:number; revision:number; snapshot:string; desks:number; extra:number
  devices:string[]; split:number; replyUntil:number
}
export type RoundRequest = (RoundDraft & {action:'invite'; requestId:string})
  | {eventId:number; action:'withdraw'; planId:RoundStatus['planId']; version:number}
  | {eventId:number; action:'agree'|'decline'; planId:RoundStatus['planId']}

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
