import {conflict,type WindowRules} from './timeWindow'
import { accepted,mandatory,overlaps,type Duty } from './planReview'
import { journeys, newDeparture, type Strategy, type Distance, type Stop } from './journey'
import { walk, type Geo } from './geo'
import { themes, topic } from './places'
import type { EventRow } from './store'

export const days:Record<string,string>={all:'未来七天',today:'今天',tomorrow:'明天',after:'后天',weekend:'本周末',mon:'周一',tue:'周二',wed:'周三',thu:'周四',fri:'周五',sat:'周六',sun:'周日'}
const weekdays=['sun','mon','tue','wed','thu','fri','sat']
const dateKeys=['今天','明天','后天','周末','周一','周二','周三','周四','周五','周六','周日','周天','未来七天','未来7天','不限日期']
const codes=['today','tomorrow','after','weekend','mon','tue','wed','thu','fri','sat','sun','sun','all','all','all']
export type Constraints={day:string;period:string;theme:string;avoid:string;gap:number}
export type BusySlot={day:string;period:string}
export const initial=(gap:number):Constraints=>({day:'all',period:'',theme:'',avoid:'',gap:Math.max(0,Math.min(120,Math.floor(gap)))})
export function merge(base:Constraints,input:Record<string,unknown>):Constraints{
 const next={...base}
 for(const key of ['day','period','theme','avoid'] as const){
  const value=input[key]
  if(value==='keep')continue
  if(value==='all'){next[key]=key==='day'?'all':'';continue}
  const allowed=key==='day'?Object.keys(days):key==='period'?['上午','下午','晚上']:themes
  if(typeof value!=='string'||!allowed.includes(value))throw Error('计划条件无效')
  next[key]=value
 }
 const n=input.gap
 if(typeof n!=='number'||!Number.isInteger(n)||n< -1||n>120)throw Error('可设置 0 到 120 分钟缓冲')
 if(n!==-1)next.gap=n
 if(next.theme&&next.avoid===next.theme)throw Error('需要和排除的主题相同，请调整')
 return next
}
export function wantsPlan(input:string,continuing:boolean){
 if(/报名|取消|退票|签到|审批|删除|保存|提醒我|#|日历|验证码|密码|密钥|手机号/.test(input))return false
 return /(?:安排|规划|^排|帮我排|重新排|计划一下).{0,24}(?:活动|行程|日程|讲座|周末|一天)|(?:活动|行程|日程).{0,12}(?:怎么排|重排|安排一下)|(?:今天|明天|后天|周末).{0,6}想.{0,10}(?:留|间隔)/.test(input)||
   (/今天|明天|后天|周末/.test(input)&&/想/.test(input)&&themes.slice(0,-1).some(t=>input.includes(t)))||
   (continuing&&/^(?:那就|再留|改成|改为|换成|换到|留|间隔|只看|不要|不看|排除|不限|今天|明天|后天|周|星期|上午|下午|晚上|未来|帮我重排|重新规划|调整|我.{0,10}有课|缓冲|避开|去掉|全天)/.test(input))
}
export function manualBlock(text:string):BusySlot|undefined{
 const m=text.trim().match(/^(?:我|避开)?(今天|明天|后天|周[一二三四五六日天])(上午|下午|晚上)(?:临时)?(?:有课|没空|有事)(?:[，, ]*(?:请|帮我)?(?:重新安排|重排|重新规划)(?:之前的)?(?:行程)?)?[。！]?$/)
 if(m)return {day:codes[dateKeys.indexOf(m[1])],period:m[2]}
}
export function explicit(text:string){
 const q=text.replace(/星期/g,'周')
 const date=dateKeys.findIndex(x=>q.includes(x))
 const period=q.match(/上午|下午|晚上/)?.[0]
 const theme=themes.slice(0,-1).find(x=>q.includes(x))
 const mins=q.match(/半小时|一小时|[0-9]+分钟/)?.[0]
 const neg=/不要|不看|排除|去掉|不想/.test(q)
 return {
  day:date<0?'keep':codes[date],
  period:/全天|不限时段/.test(q)?'all':period||'keep',
  theme:/不限主题|不限类型/.test(q)?'all':theme&&!neg?theme:'keep',
  avoid:/不限主题|不限类型/.test(q)?'all':theme&&neg?theme:'keep',
  gap:!mins?-1:mins==='半小时'?30:mins==='一小时'?60:parseInt(mins),
 }
}
const dayAt=(t:number)=>Math.floor((t+28800)/86400)
export function dayRange(key:string,now:number){
 const today=dayAt(now),wd=(today+4)%7
 const first=key==='weekend'?(wd===0?0:6-wd):weekdays.includes(key)?(weekdays.indexOf(key)-wd+7)%7:
  key==='tomorrow'?1:key==='after'?2:0
 const count=key==='all'?7:key==='weekend'&&wd!==0?2:1
 const start=(today+first)*86400-28800
 return [start,start+count*86400]
}
export function meterLookup(g:Geo,avoidSteps=false):Distance{
 const cache=new Map<string,number|undefined>()
 return (a,b)=>{
  if(a===b)return 0
  const key=a+'\u0000'+b
  if(!cache.has(key)){
   const path=walk(g,a,b,avoidSteps)
   const ma=g.pois.find(x=>x.name===a),mb=g.pois.find(x=>x.name===b)
   const d=path&&ma&&mb?path.meters+ma.gap+mb.gap:undefined
   cache.set(key,d!=null&&Number.isFinite(d)&&d>=0?d:undefined)
  }
  return cache.get(key)
 }
}
function matches(e:EventRow,theme:string){
 const tag=themes[topic(e.title)]
 return tag===theme||e.title.includes(theme)||(theme==='运动'&&tag==='羽毛球')
}
export function candidates(events:EventRow[],tickets:{event_id:number,state:string,expires?:number}[],now:number,
 filters:Constraints,blocked:BusySlot[],excluded:number[],locked:number[],interest:string,distance:Distance,preferred:number[]=[],shifts:Duty[]=[],rules?:WindowRules,strategy:Strategy='interest'){
 const duties=accepted(shifts)
 const [start,end]=dayRange(filters.day,now)
 const mine=new Map(tickets.map(t=>[t.event_id,t]))
 const stops:Stop[]=[]
 const counts=new Map<string,number>()
 const skip=(label:string)=>counts.set(label,(counts.get(label)??0)+1)
 const conflicts:string[]=[]
 const blocks=blocked.map(slot=>{
  const day=dayRange(slot.day,now)[0]
  const [first,last]=slot.period==='上午'?[0,12]:slot.period==='下午'?[12,18]:[18,24]
  return [day+first*3600,day+last*3600]
 })
 for(const e of events){
  if(e.phase!=='live'||e.ends<=now||e.starts>=end+86400||e.ends<=start-86400)continue
  const t=mine.get(e.id)
  const fixed=mandatory(t,now)
  if(fixed){
   if(e.starts<end+4*3600&&e.ends>start-4*3600){
    stops.push({...e,fixed:true})
    if(blocks.some(([a,b])=>e.starts<b&&e.ends>a)||rules&&conflict(e,{slots:rules.slots},distance,filters.gap))conflicts.push(e.title)
   }
   continue
  }
  if(t||Number(e.public_catalog)===0||e.starts<=now||e.starts<start||e.starts>=end)continue
  if(rules){
   const reason=conflict(e,rules,distance,filters.gap)
   if(reason){skip(reason);continue}
  }
  const retained=preferred.includes(e.id)
  const hour=Math.floor((e.starts+28800)/3600)%24
  if(!retained&&filters.period&&filters.period!==(hour<12?'上午':hour<18?'下午':'晚上')){skip('时段不符');continue}
  if(!retained&&(filters.theme&&!matches(e,filters.theme)||filters.avoid&&matches(e,filters.avoid))){skip('主题不符');continue}
  if(excluded.includes(e.id)){skip('手动排除');continue}
  if(blocks.some(([a,b])=>e.starts<b&&e.ends>a)){skip('与忙碌时段冲突');continue}
  if(duties.some(d=>overlaps(d,e))){skip('与已接受岗位冲突');continue}
  if(now<Number(e.register_at||0)||now>=e.deadline){skip('报名未开放或已截止');continue}
  if(Number(e.waiting)>0){skip('需排队候补');continue}
  if(e.capacity<=Number(e.booked)+Number(e.offered||0)){skip('无余位');continue}
  stops.push({...e,points:(preferred.includes(e.id)?20:0)+(interest&&matches(e,interest)?4:1)})
 }
 const result=journeys(stops,distance,filters.gap*60,locked,3,new Set(preferred),strategy)
 // Alternate suggestions must not sacrifice more retained activities just for variety.
 if(preferred.length&&result.routes.length){
  const kept=(r:typeof result.routes[number])=>r.rows.filter(x=>preferred.includes(x.id)).length
  const floor=kept(result.routes[0])
  result.routes=result.routes.filter(r=>kept(r)===floor)
 }
 for(const reason of result.reasons.values())skip(reason)
 const options=stops.filter(e=>!e.fixed)
 const disconnected=options.length>1&&result.routes[0]?.count===1&&options.some((a,i)=>options.slice(i+1).some(b=>
  a.place!==b.place&&(a.ends<=b.starts&&!newDeparture(a.ends,b.starts)||b.ends<=a.starts&&!newDeparture(b.ends,a.starts))&&distance(a.place,b.place)==null))
 return {...result,counts,conflicts,disconnected,fixed:stops.filter(x=>x.fixed).length}
}

// A continuation is a proposal, never an authorization to enroll.
export function resumeJourney(plan:import('./planReview').PlanSnapshot,owner:string,revision:number,now:number,events:EventRow[]){
 const j=plan.journey
 if(!j||!plan.eligible||!owner||plan.owner!==owner||revision!==plan.revision||!plan.saved.length||
    !(now>0&&j.expires>now)||!['interest','walk','margin'].includes(j.strategy))return
 if(plan.saved.some(e=>!events.some(live=>live.id===e.id&&live.revision===e.revision&&live.phase==='live'&&live.starts>now&&
   live.starts===e.starts&&live.ends===e.ends&&live.place===e.place)))return
 try{
  const constraints=merge(initial(15),{day:j.day,period:j.period||'all',theme:j.theme||'all',avoid:j.avoid||'all',gap:plan.gap})
  return {constraints,strategy:j.strategy}
 }catch{return}
}
