import {parseNotice} from './notice186'
import {calendarPlaces, type CalendarSlot} from './calendarImport'
import {arrival} from './arrival230'

export type Official = {
  id:number; revision:number; title:string; starts:number; ends:number; place:string
  peer_topic?:string; phase?:string
}
export type Source = 'text'|'voice'|'image'|'mixed'
export type Evidence = {
  field:string; value:string|number|null; source:Source|'published'|'calendar'|'peer'|'ticket'
  span:[number,number]|null; at:number; eventId:number; revision:number
}
export type PeerWindow = {id:string;topic:string;starts:number;mine:boolean;available:number}
export type Snapshot = {
  now:number; slots:PeerWindow[]
  bookings:{state:string;topic:string;starts:number;mentor:boolean}[]
}
type Reading = 'away'|'busy'|'decline'|'ambiguous'
type Choice = 'askDate'|'askMeaning'|'askOnline'|'skip'|'offer'|'otherTime'|'keep'|'check'|'expired'
export type Facts = {
  evidence:Evidence[]; readings:Reading[]; uncertainDate:boolean; differentPlace:boolean
  needsAccess:boolean; version:string
}
export type BusySlot = CalendarSlot & {activity?:{id:number;revision:number}}
type Context = {
  event:Official; facts:Facts; calendar:BusySlot[]; route:ReturnType<typeof arrival>
  now:number; snapshot?:Snapshot; calendarAt?:number; reserved?:boolean; skipped?:boolean; confirmedDate?:boolean
  meaning?:'away'|'busy'; online?:'yes'|'no'
}

export const versionOf=(e:Official)=>JSON.stringify([e.id,e.revision,e.starts,e.ends,e.place,e.title,e.phase,e.peer_topic])
export const stamp=(seconds:number)=>new Date((seconds+28800)*1000).toISOString().slice(0,16).replace('T',' ')

const phrases:Record<Reading,RegExp>={
  busy:/整段(?:时间)?(?:都)?(?:完全)?没空|全程没空|完全没空|一整天都没空|整段都有课/,
  away:/不能到场|没法到场|无法到场|去不了现场|赶不到|来不及到场|无法去现场/,
  decline:/不能上网|没法上网|不在线上参加|无法联网|(?:不愿意?|不想|不接受|拒绝|不能|不考虑|没法|无法)(?:参加|上)?线上|线上(?:也|都)?(?:没空|不行|不方便|没时间|参加不了)/,
  ambiguous:/参加不了|去不了|来不了|不方便参加|没时间|没空/
}
// Character offsets refer to the original UTF-16 string. OCR is a lead, never a personal instruction.
export function readFacts(e:Official, raw:string, source:Source, at:number):Facts{
  const evidence:Evidence[]=[], readings:Reading[]=[]
  function add(field:string,value:Evidence['value'],part?:string,origin:Evidence['source']=source){
    const i=part&&raw.indexOf(part)===raw.lastIndexOf(part)?raw.indexOf(part):-1
    evidence.push({field,value,source:origin,span:part&&i>=0?[i,i+part.length]:null,at,eventId:e.id,revision:e.revision})
  }
  for(const f of ['place','starts','ends'] as const) add(f,e[f],undefined,'published')
  const parsed=parseNotice(raw,at,[...calendarPlaces])
  for(const f of ['place','date','start','end'] as const){
    if(parsed.evidence[f]||parsed.conflicts.includes(f))add(f,parsed.values[f]||null,parsed.evidence[f])
  }
  const date=parsed.values.date
  const explicit=/(?:^|[^\d])20\d{2}[-年./]\d{1,2}[-月./]\d{1,2}(?:日|号)?(?!\d)/.test(raw)
  const vague=raw.match(/今天|今日|明天|明日|后天|下周|这周|本周|周末|星期.|礼拜.|周[一二三四五六日天]|[上下这本]个?月|月[初中底末]|(?:[一二三四五六七八九十两\d]+)(?:个)?(?:周|天|月)(?:之)?[前后]|(?:UTC|GMT|PST|EST|CET|CST|JST|BST|EDT|PDT)\b|时区|当地时间|夏令时|\dZ\b|\d\+\d\d:\d\d|T\d\d:\d\d(?:\:\d\d)?-\d\d:\d\d/i)
  const uncertainDate=parsed.conflicts.some(k=>['start','date','end'].includes(k))||
    !!vague||
    Boolean(!explicit&&(/\d{1,2}月\d{1,2}|(?:^|\D)\d{1,2}[:：]\d{2}/.test(raw)||date||parsed.evidence.start||parsed.evidence.end))||
    Boolean(explicit&&(!date||date!==stamp(e.starts).slice(0,10)))||
    Boolean(parsed.values.start&&parsed.values.start!==stamp(e.starts).slice(11))||
    Boolean(parsed.values.end&&parsed.values.end!==stamp(e.ends).slice(11))
  if(uncertainDate)add('dateCheck',null,vague?.[0]||parsed.evidence.date||parsed.evidence.start)
  // A student's departure point is not a correction to the published destination.
  const personalOrigin=source!=='image'&&/(?:从|我在|现在在|刚离开)/.test(raw)&&
    !/(?:活动地点|地址|场馆|场地|改到|移至|地点)/.test(raw)
  const differentPlace=!personalOrigin&&(parsed.conflicts.includes('place')||
    Boolean(parsed.values.place&&parsed.values.place!==e.place))
  // Do not attribute someone's reported availability to the current student.
  const reported=/(?:同学|朋友|老师|同桌|室友|舍友|他|她|队友|同伴|别人|小[\u4e00-\u9fa5])[^，。,！？\n]{0,12}(?:说|提到|没空|有课|时间|现场|到场|线上|赶不到)/.test(raw)
  // Report markers apply across punctuation. A new clause need not change the speaker.
  const attributed=/说|转述|表示|告诉|回复|提到|留言|转发|发来|原话|转告|觉得|通知里/.test(raw)
  const indirect=reported||attributed||/不可能|没(?:有)?说|并没有|不是|并非|不一定|不确定|可能|假如|如果|是否|难道|并不|同学说|他说|她说|能不能|不(?:是|算)?完全没空|没有完全没空|只(?:有|是)前|后面可以|[“”「」？?]/.test(raw)
  for(const kind of ['busy','away','decline','ambiguous'] as const){
    if(kind==='ambiguous'&&readings.some(r=>r!=='decline'))continue
    const match=raw.match(phrases[kind])
    if(!match)continue
    const prefix=raw.slice(0,match.index).split(/[，。！？,；;\n]/).at(-1)?.trim()||''
    // An unknown subject cannot commit the student to a decision.
    const personal=/^(?:我|本人)?(?:这|那|今天|当时|这次|本次|现在|目前)?(?:我|本人)?(?:也|都|确实|真的|实在|可能)?$/.test(prefix)
    const other=kind==='busy'&&!personal||/^(?:我(?:的)?(?:爸|妈|哥|姐|弟|妹|家人)|[他她]|小.)/.test(prefix)
    const unsure=indirect||other
    add('intent',unsure||source==='image'?null:kind,match[0])
    if(source!=='image')readings.push(unsure?'ambiguous':kind)
  }
  const access=source!=='image'&&raw.match(/轮椅|无障碍|不能走楼梯|不能爬楼|避开台阶|行动不便/)
  if(access)add('access',null,access[0])
  return {evidence,readings,uncertainDate,differentPlace,needsAccess:!!access,version:versionOf(e)}
}

export function peerTopic(e:Official){
  return e.peer_topic && ['boundary','containment','travel','literature'].includes(e.peer_topic)
    && !/整场|整节|实操|上机|实习|实训|实验|考试|比赛|考核|到场|线下|必须现场|仅限现场|现场必修|现场操作|测验|签到|考勤/.test(e.title)?e.peer_topic:undefined
}

// The existing peer endpoint exposes only approved mentors with a matching active request.
// These are optional study sessions. They never replace an event or change its attendance.
export function availablePeer(e:Official, snapshot:Snapshot, now:number, calendar:CalendarSlot[]){
  const topic=peerTopic(e)
  if(!topic||!Number.isSafeInteger(snapshot.now)||now-snapshot.now>=30||now-snapshot.now< -5||
    !Array.isArray(snapshot.slots)||!Array.isArray(snapshot.bookings))return
  if(snapshot.slots.some(s=>!s||typeof s.mine!=='boolean'||!Number.isSafeInteger(s.starts))||
    snapshot.bookings.some(b=>!b||!Number.isSafeInteger(b.starts)||!['accepted','held','cancelled','declined','ended','expired'].includes(b.state)))return
  if(snapshot.slots.some(s=>s.mine&&s.starts<e.starts+900&&e.starts<s.starts+900))return
  const booked=snapshot.bookings.filter(b=>b.state==='accepted'||b.state==='held')
  if(booked.some(b=>!b.mentor&&b.topic===topic))return
  return snapshot.slots.find(slot=>slot.mine===false&&slot.topic===topic&&typeof slot.id==='string'&&!!slot.id.trim()&&
    Number.isInteger(slot.starts)&&slot.starts===e.starts&&slot.starts>Math.max(snapshot.now,now)&&
    slot.starts+900<=e.ends&&Number.isInteger(slot.available)&&slot.available>0&&
    !calendar.some(x=>x.starts<slot.starts+900&&slot.starts<x.ends)&&
    !booked.some(b=>b.starts<slot.starts+900&&slot.starts<b.starts+900))
}

export function decide(ctx:Context):{choice:Choice;reason:string;evidence:Evidence[]}{
  const {facts,event:e,now,calendar,route}=ctx
  const evidence=[...facts.evidence]
  const result=(choice:Choice,reason:string)=>({choice,reason,evidence})
  if(![e.id,e.revision,e.starts,e.ends].every(Number.isSafeInteger)||!Number.isFinite(now)||now<=0||e.starts<=now||facts.version!==versionOf(e)||e.starts>=e.ends||e.phase!=='live'||
    facts.evidence.some(f=>f.eventId!==e.id||f.revision!==e.revision))return result('expired','场次信息已变化，请重新核对。')
  const overlap=calendar.filter(x=>x.starts<e.ends&&e.starts<x.ends)
  const lastEnd=Math.max(0,...calendar.filter(x=>x.ends<=e.starts).map(x=>x.ends))
  const prior=calendar.filter(x=>x.ends===lastEnd&&e.starts-x.ends<=7200)
  for(const slot of [...overlap,...prior])for(const field of ['starts','ends','place'] as const)
    evidence.push({source:slot.activity?'ticket':'calendar',at:slot.activity?facts.evidence[0].at:ctx.calendarAt??now,
      eventId:slot.activity?.id??e.id,revision:slot.activity?.revision??e.revision,field,value:slot[field]??null,span:null})
  if(ctx.skipped)return result('skip','已跳过，保留原安排。')
  if(facts.uncertainDate&&!ctx.confirmedDate)return result('askDate','你指的是上面这个时段吗？')
  const busy=ctx.meaning==='busy'||(!ctx.meaning&&facts.readings.includes('busy'))
  if(overlap.some(x=>x.activity&&x.starts<e.starts+900))
    return result('check','已有活动与开场时段冲突，无法同时预约线上互助。原安排不变。')
  if(busy||overlap.some(x=>x.starts<=e.starts&&x.ends>=e.ends))
    return result('otherTime',busy?'这段时间没有空，建议另选时段。':'日历覆盖整场，请先核对是否为同一安排。')
  const peer=ctx.snapshot&&!ctx.reserved&&ctx.online!=='no'&&!facts.readings.includes('decline')
    ?availablePeer(e,ctx.snapshot,now,calendar):undefined
  if(peer&&ctx.snapshot)for(const field of ['starts','available'] as const)
    evidence.push({source:'peer',field,value:peer[field],span:null,at:ctx.snapshot.now,eventId:e.id,revision:e.revision})
  if(facts.differentPlace)return result('check','地点与发布信息不一致。请先按活动详情核对，不会据此改动地点。')
  if(peer&&ctx.meaning===undefined&&facts.readings.includes('ambiguous'))
    return result('askMeaning','是到不了现场，还是这段时间完全没空？')
  const away=ctx.meaning==='away'||facts.readings.includes('away')
  const late=!facts.needsAccess&&route.type==='route'&&route.margin<0
  if(!peer&&!ctx.meaning&&facts.readings.includes('ambiguous'))return result('check','暂时无法判断，请核对其他时段。')
  if(away||late||overlap.length||facts.needsAccess&&(peer||ctx.online==='no')){
    if(ctx.online==='no'||facts.readings.includes('decline'))return result('otherTime','已排除线上方式，可另选时段。')
    if(ctx.reserved)return result('check','和已确认或预留的活动冲突，无法同时预约线上互助。原安排不变。')
    if(peer){
      if(ctx.online==='yes')return result('offer','可以查看同主题线上互助。须另行预约，不替代原活动。')
      return result('askOnline',stamp(peer.starts).slice(11)+'–'+stamp(peer.starts+900).slice(11)+' 有空且愿意参加线上互助吗？')
    }
    return result('check',away?'你无法到场，可核对其他时段。原安排不变。':late?'按当前路线估算来不及，请核对出发安排。':'有时间重叠，请核对已有安排。')
  }
  if(facts.needsAccess)return result('check','无障碍路线和入口尚未核实，无法保证按时到场。')
  if(route.type==='route')return result('keep','按已知路线预计可赶到，实际时间可能变化。')
  return result('keep',route.type==='unknown'?'路线还不能确认，请先核对出发地点。':'保留原安排。没有足够信息时，无法判断能否赶到。')
}
