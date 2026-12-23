import {calendarPlaces, localTime, manualSlot, type CalendarSlot} from './calendarImport'

export function extractTime(text:string){
 const normalized=text.normalize('NFKC').replace(/[ \t]*([年月日:./~至到—–-])[ \t]*/g,'$1')
 const venues=calendarPlaces.filter(v=>normalized.includes(v))
 const place=venues.length===1?venues[0]:''
 const dates=[...normalized.matchAll(/(?<!\d)(20\d\d)[年./-](\d{1,2})[月./-](\d{1,2})日?(?!\d)/g)]
 const times=[...normalized.matchAll(/(?<![\d:])(\d{1,2}):(\d{2})(?!\d|:)/g)]
 const empty={start:'',end:'',place,deadline:false}
 if(dates.length!==1||!times.length||times.length>2||/(UTC|GMT|时区|夏令时|\d:\d{2}:\d|\d:\d{2}Z|\d:\d{2}\+\d|上午|下午|凌晨|晚上|中午|次日|每周|每星期|周[一二三四五六日]至|[AP]M)/i.test(normalized))return empty
 const [,y,m,d]=dates[0]
 const local=(t:RegExpMatchArray)=>y+'-'+m.padStart(2,'0')+'-'+d.padStart(2,'0')+'T'+t[1].padStart(2,'0')+':'+t[2]
 const deadline=times.length===1&&/截止|最晚|交齐/.test(normalized)
 if(!deadline&&(times.length!==2||!/^[-~至到—–]$/.test(normalized.slice(times[0].index!+times[0][0].length,times[1].index))))return empty
 const start=deadline?'':local(times[0]),end=local(times[times.length-1])
 try{if(deadline)localTime(end);else manualSlot(start,end,place)}
 catch{return empty}
 return {start,end,place,deadline}
}

export function chinaTime(ms:number){
 return new Date(ms+28800000).toISOString().slice(0,16)
}
export function reviewSlots(start:string,days:number[]){
 const base=manualSlot(start,'2099-12-31T23:59').starts
 return days.map(day=>{
  const t=base+day*86400
  return manualSlot(chinaTime(t*1000),chinaTime((t+1200)*1000))
 })
}
function fold(line:string){
 const encoder=new TextEncoder()
 let total=0,out=''
 for(const char of line){
  const bytes=encoder.encode(char).length
  if(total+bytes>75){out+='\r\n ';total=1}
  total+=bytes;out+=char
 }
 return out
}
export function agenda(title:string,rows:CalendarSlot[]){
 const clean=(s:string)=>s.replace(/[\x00-\x1f\x7f]/g,' ').replace(/[\\;,]/g,'\\$&')
 const stamp=(ms:number)=>new Date(ms).toISOString().replace(/[-:]/g,'').slice(0,15)+'Z'
 const lines=['BEGIN:VCALENDAR','VERSION:2.0','PRODID:-//CampusMind//Study//ZH']
 for(const row of rows){
  const uid=Array.from(crypto.getRandomValues(new Uint8Array(16)),n=>n.toString(16).padStart(2,'0')).join('')
  lines.push('BEGIN:VEVENT','UID:'+uid+'@campusmind','DTSTAMP:'+stamp(Date.now()),'SUMMARY:'+clean(title),
   'DTSTART:'+stamp(row.starts*1000),'DTEND:'+stamp(row.ends*1000))
  if(row.place)lines.push('LOCATION:'+clean(row.place))
  lines.push('END:VEVENT')
 }
 return [...lines,'END:VCALENDAR',''].map(fold).join('\r\n')
}
export function saveAgenda(title:string,rows:CalendarSlot[]){
 const anchor=document.createElement('a')
 const url=URL.createObjectURL(new Blob([agenda(title,rows)],{type:'text/calendar;charset=utf-8'}))
 anchor.href=url;anchor.download='学习安排.ics';anchor.click()
 setTimeout(()=>URL.revokeObjectURL(url),30000)
}
