import { isCalendarSlot, MAX_SLOTS, type CalendarSlot } from './calendarImport'
const key='zx:private-calendar:v1'
// Explicit opt-in, same tab only. Do not serialize event titles, filenames or model input.
export function restoreCalendar(owner:string){
 try{
  const raw=sessionStorage.getItem(key)
  if(owner&&raw){
   const saved=JSON.parse(raw)
   if(saved.owner===owner&&Array.isArray(saved.slots)&&saved.slots.length<=MAX_SLOTS&&saved.slots.every(isCalendarSlot))
    return saved.slots as CalendarSlot[]
   sessionStorage.removeItem(key)
  }
 }catch{ /* storage disabled: memory only */ }
 return null
}
export function writeCalendar(owner:string,slots:CalendarSlot[],remember:boolean){
 try{
  if(!owner||!remember||!slots.length)sessionStorage.removeItem(key)
  else if(slots.length<=MAX_SLOTS&&slots.every(isCalendarSlot))sessionStorage.setItem(key,JSON.stringify({owner,slots}))
  else return false
  if(typeof window!=='undefined')window.dispatchEvent(new Event('zx-calendar-update'))
  return true
 }catch{return false}
}
