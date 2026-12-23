/** Local-only reader. Never return titles, text, participants, UIDs, URLs or arbitrary locations. */
import venueExtensions from '../assets/data/venueExtensions.json'
export type CalendarSlot = {starts:number; ends:number; place?:string; source:'ics'|'manual'}
export const MAX_SLOTS=500
export const MAX_ICS_BYTES=1024*1024
export const calendarPlaces:readonly string[] = Object.freeze(['体育馆','田径场','图书馆总馆','图书馆东馆','讲堂群','南教楼',...venueExtensions.map(v=>v.name)])
const day=86400,zone=8*3600
const minTime=Date.UTC(1992,0,1)/1000-zone,maxTime=Date.UTC(2100,0,1)/1000-zone
function requireValid(ok:unknown,reason:string):asserts ok {
 if(!ok)throw new Error(reason)
}
export function isCalendarSlot(x:unknown):x is CalendarSlot{
 if(!x||typeof x!=='object'||Array.isArray(x))return false
 const s=x as CalendarSlot
 return Number.isSafeInteger(s.starts)&&Number.isSafeInteger(s.ends)&&s.starts>=minTime&&s.starts<s.ends&&s.ends<=maxTime&&
  (s.source==='ics'||s.source==='manual')&&(s.place===undefined||calendarPlaces.includes(s.place))&&
  Object.keys(s).every(k=>['starts','ends','source','place'].includes(k))
}
function slot(starts:number,ends:number,source:CalendarSlot['source'],place?:string):CalendarSlot{
 const s:CalendarSlot={starts,ends,source}
 if(place)s.place=place
 requireValid(starts<ends,'结束时间应晚于开始时间。')
 requireValid(isCalendarSlot(s),'请使用 1992 至 2099 年间的有效时间和列表中的校内场馆。')
 return s
}
export function slotKey(s:CalendarSlot){return [s.starts,s.ends,s.place||''].join('/')}
export function mergeSlots(current:readonly CalendarSlot[],added:readonly CalendarSlot[]):CalendarSlot[]{
 const unique=new Map<string,CalendarSlot>()
 for(const s of [...current,...added]){
  requireValid(isCalendarSlot(s),'时段数据异常，未修改现有日历。')
  const key=slotKey(s)
  if(!unique.has(key))unique.set(key,slot(s.starts,s.ends,s.source,s.place))
  requireValid(unique.size<=MAX_SLOTS,'最多可保留 500 个时段。请先移除不需要的安排。')
 }
 return Array.from(unique.values()).sort((a,b)=>a.starts-b.starts||a.ends-b.ends)
}
type Stamp={at:number,kind:'date'|'local'|'shanghai'|'utc'}
type Field={value:string,params:string}
const weekdays=['MO','TU','WE','TH','FR','SA','SU']
function timestamp({value,params}:Field):Stamp{
 const parts=/^(\d{4})(\d{2})(\d{2})(?:T(\d{2})(\d{2})(\d{2})(Z)?)?$/.exec(value)
 requireValid(parts,'时间格式不支持。请选择完整的日历日期或带秒的日历时间。')
 const date=!parts[4],z=!!parts[7]
 let tz='',type=''
 if(params)for(const raw of params.split(';')){
  const param=/^(TZID|VALUE)=(?:"([^"]+)"|([^"]+))$/i.exec(raw)
  requireValid(param,'日历时间参数不支持。请导出 UTC 或北京时间。')
  const paramValue=(param[2]||param[3]).toUpperCase()
  if(param[1].toUpperCase()==='TZID'){
   requireValid(!tz&&!z&&!date&&['ASIA/SHANGHAI','UTC','ETC/UTC'].includes(paramValue),'时区无法核实，请转换为 UTC 或 Asia/Shanghai 再导入。')
   tz=paramValue
  }else{
   requireValid(!type&&paramValue===(date?'DATE':'DATE-TIME'),'全天日期与时分秒类型不一致。')
   type=paramValue
  }
 }
 const [year,month,d,h=0,m=0,s=0]=parts.slice(1,7).map(v=>Number(v||0))
 const check=new Date(Date.UTC(year,month-1,d,h,m,s))
 requireValid(year>=1992&&year<=2100&&check.getUTCFullYear()===year&&check.getUTCMonth()+1===month&&check.getUTCDate()===d&&
  check.getUTCHours()===h&&check.getUTCMinutes()===m&&check.getUTCSeconds()===s,'日期或时间无效。请检查日历中的年月日和时分秒。')
 const kind=date?'date':z||tz.endsWith('UTC')?'utc':tz?'shanghai':'local'
 return {kind,at:check.getTime()/1000-(kind==='utc'?0:zone)}
}
export function localTime(v:string){
  const m=/^(\d{4})-(\d\d)-(\d\d)T(\d\d):(\d\d)(?::(\d\d))?$/.exec(v)
  requireValid(m,'请填写完整的开始和结束时间。')
  return timestamp({value:m[1]+m[2]+m[3]+'T'+m[4]+m[5]+(m[6]||'00'),params:''}).at
 }
export function manualSlot(start:string,end:string,place=''):CalendarSlot{
 return slot(localTime(start),localTime(end),'manual',place)
}
function recurrence(start:Stamp,rule:Field|undefined):number[]{
 if(!rule)return [start.at]
 const invalid='仅支持有结束日期或次数的按日、按周重复。请将其他重复规则展开为独立日程后再导入。'
 requireValid(!rule.params,invalid)
 const opts=new Map<string,string>()
 for(const p of rule.value.toUpperCase().split(';')){
  const m=/^(FREQ|INTERVAL|BYDAY|WKST|COUNT|UNTIL)=([A-Z0-9,]+)$/.exec(p)
  requireValid(m&&!opts.has(m[1]),invalid)
  opts.set(m[1],m[2])
 }
 const weekly=opts.get('FREQ')==='WEEKLY'
 requireValid((weekly||opts.get('FREQ')==='DAILY')&&opts.has('COUNT')!==opts.has('UNTIL'),invalid)
 requireValid((!opts.has('BYDAY')||weekly)&&(!opts.has('WKST')||opts.get('WKST')==='MO'),invalid)
 const interval=opts.get('INTERVAL')||'1',count=opts.get('COUNT')
 requireValid(/^[1-9]\d{0,3}$/.test(interval)&&(!count||/^[1-9]\d{0,2}$/.test(count)&&Number(count)<=MAX_SLOTS),invalid)
 let until=maxTime
 if(opts.has('UNTIL')){
  const bound=timestamp({value:opts.get('UNTIL')!,params:''})
  requireValid((start.kind==='shanghai'?'utc':start.kind)===bound.kind&&bound.at>=start.at,invalid)
  until=bound.at
 }
 const first=(new Date((start.at+(start.kind==='utc'?0:zone))*1000).getUTCDay()+6)%7
 const days=opts.get('BYDAY')?.split(',').map(d=>weekdays.indexOf(d))||[first]
 requireValid(days.includes(first)&&days.every(n=>n>=0)&&new Set(days).size===days.length,invalid)
 days.sort((a,b)=>a-b)
 const times:number[]=[]
 for(let cycle=0;cycle<=MAX_SLOTS;cycle++){
  for(const weekday of days){
   const t=start.at+day*(Number(interval)*cycle*(weekly?7:1)+weekday-first)
   if(t<start.at)continue
   if(t>until&&!count)return times
   requireValid(t<maxTime&&times.length<MAX_SLOTS,'重复日程超过 500 条或支持的时间范围，请缩小导出日期范围。')
   times.push(t)
   if(count&&times.length===Number(count))return times
  }
 }
 throw new Error(invalid)
}
type Entry=Map<string,Field[]>
function expand(fields:Entry,notes:Set<string>){
 const one=(key:string)=>fields.get(key)?.[0]
 if(one('STATUS')?.value.toUpperCase()==='CANCELLED'){notes.add('已跳过标记为取消的日程。');return []}
 if(one('TRANSP')?.value.toUpperCase()==='TRANSPARENT'){notes.add('已跳过标记为空闲的日程。');return []}
 if(one('STATUS')?.value.toUpperCase()==='TENTATIVE')notes.add('暂定日程也会作为忙碌时段。')
 const begin=one('DTSTART'),finish=one('DTEND'),duration=one('DURATION')
 requireValid(begin,'缺少开始时间。')
 const start=timestamp(begin)
 let end=start.at+day
 requireValid(!(finish&&duration),'结束时间与时长重复。')
 if(finish){
  const t=timestamp(finish)
  requireValid((start.kind==='date')===(t.kind==='date'),'开始和结束必须同时使用全天日期或精确时间。')
  if(t.kind==='local')notes.add('无时区的时间按北京时间解释。')
  end=t.at
 }else if(duration){
  const m=/^\+?P(?:(\d{1,5})W|(?:(\d{1,5})D)?(?:T(?:(\d{1,5})H)?(?:(\d{1,5})M)?(?:(\d{1,5})S)?)?)$/.exec(duration.value)
  requireValid(m&&!duration.params&&!duration.value.endsWith('T')&&(start.kind!=='date'||!duration.value.includes('T')),'日程时长无法识别。')
  end=start.at+Number(m[1]||0)*day*7+Number(m[2]||0)*day+Number(m[3]||0)*3600+Number(m[4]||0)*60+Number(m[5]||0)
 }else requireValid(start.kind==='date','缺少结束时间，请补齐时段。')
 if(start.kind==='date')notes.add('全天条目按北京时间零点起算，结束日期不占用。')
 if(start.kind==='local')notes.add('无时区的时间按北京时间解释。')
 const rawPlace=one('LOCATION')?.value.trim()
 const place=rawPlace&&calendarPlaces.includes(rawPlace)?rawPlace:undefined
 if(!place)notes.add('未找到对应的校内场馆，仅保留时段，通勤路线待核实。')
 const times=recurrence(start,one('RRULE'))
 const excluded=new Set<number>()
 for(const f of fields.get('EXDATE')||[])for(const value of f.value.split(',')){
  const t=timestamp({value,params:f.params})
  requireValid(times.includes(t.at)&&(start.kind==='date')===(t.kind==='date'),'例外日期无法与重复日程匹配，请展开后导入。')
  excluded.add(t.at)
 }
 if(excluded.size)notes.add('已扣除日历中标记的例外日期。')
 if(one('RRULE'))notes.add('重复日程已展开为独立时段，后续不会自动同步。')
 return times.filter(t=>!excluded.has(t)).map(t=>slot(t,t+end-start.at,'ics',place))
}
export function parseICS(text:string):{slots:CalendarSlot[];warnings:string[]}{
 requireValid(text.length<=MAX_ICS_BYTES&&new TextEncoder().encode(text).length<=MAX_ICS_BYTES,'日历文件请控制在 1 MiB 以内。')
 requireValid(!/[\0\uFFFD]/.test(text),'请使用 UTF-8 编码的日历。')
 const notes=new Set<string>(),rows:CalendarSlot[]=[],stack:string[]=[]
 let seen=false,n=0,fields:Entry=new Map()
 const invalid='日历结构不完整，请重新导出 .ics 文件。'
 const lines=text.replace(/^\uFEFF/,'').replace(/\r\n?/g,'\n').replace(/\n[ \t]/g,'').split('\n')
 for(const line of lines){
  if(!line)continue
  const m=/^([A-Z0-9-]+)([;:])/i.exec(line)
  requireValid(m,invalid)
  const key=m[1].toUpperCase(),parent=stack.at(-1)
  if(key==='BEGIN'||key==='END'){
   const kind=line.slice(m[0].length).toUpperCase()
   requireValid(m[2]===':'&&kind,invalid)
   if(key==='END'){
    requireValid(stack.pop()===kind,invalid)
    if(kind==='VEVENT'){
     try{rows.push(...expand(fields,notes))}
     catch(err){throw new Error('第 '+n+' 个日程未导入。'+(err instanceof Error?err.message:invalid))}
     requireValid(rows.length<=MAX_SLOTS,'日程展开后超过 500 个时段，请缩小导出范围。')
    }
   }else{
    if(!parent){requireValid(!seen&&kind==='VCALENDAR',invalid);seen=true}
    else if(parent==='VCALENDAR'){
     if(kind==='VEVENT'){fields=new Map();requireValid(++n<=MAX_SLOTS,'单次最多导入 500 条日程。')}
     else if(kind==='VTIMEZONE')notes.add('时区按 UTC 或中国标准时间核对，不采用文件自定义偏移。')
     else throw new Error('仅支持活动日程，请单独导出 VEVENT。')
    }else requireValid(parent==='VEVENT'&&kind==='VALARM'||parent==='VTIMEZONE'&&['DAYLIGHT','STANDARD'].includes(kind),invalid)
    stack.push(kind)
   }
   continue
  }
  requireValid(parent,invalid)
  if(parent==='VCALENDAR'){
   if(key==='METHOD')requireValid(/^METHOD:PUBLISH$/i.test(line),'不接受邀请、取消请求或日历更新，请导出日历副本。')
   if(key==='X-WR-TIMEZONE')requireValid(/^X-WR-TIMEZONE:Asia\/Shanghai$/i.test(line),'默认时区非北京时间，请将日历转换为北京时间后再导入。')
   continue
  }
  if(parent!=='VEVENT')continue
  requireValid(!['RECURRENCE-ID','RDATE','EXRULE','RSCALE'].includes(key),'存在未支持的重复或改期规则，请展开为独立日程后导入。')
  if(!['DTSTART','DTEND','DURATION','LOCATION','RRULE','EXDATE','STATUS','TRANSP'].includes(key))continue
  const colon=line.indexOf(':')
  requireValid(colon>=0&&!line.slice(0,colon).includes('\\'),invalid)
  const params=line.slice(m[0].length,colon),value=line.slice(colon+1)
  const existing=fields.get(key)||[]
  requireValid(key==='EXDATE'||!existing.length,'单条日程的关键字段重复，无法确定时间和地点。')
  existing.push({params,value})
  fields.set(key,existing)
 }
 requireValid(seen&&!stack.length,invalid)
 requireValid(rows.length,'没有可导入的忙碌时段，请核对已取消或空闲的条目。')
 const slots=mergeSlots([],rows)
 if(slots.length<rows.length)notes.add('相同时间和地点的重复条目已合并。')
 return {slots,warnings:[...notes]}
}
