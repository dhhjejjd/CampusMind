<script setup lang="ts">
import {computed,ref,shallowRef,onActivated,onDeactivated,onMounted,onBeforeUnmount,watch} from 'vue'
import {RefreshCw,MapPin,ChevronRight,Ticket,AlertTriangle,Clock3,Route,ChevronDown} from 'lucide-vue-next'
import ArrivalView from './ArrivalView.vue'
import {useRoute,useRouter} from 'vue-router'
import {useCampus} from '../services/store'
import {http} from '../services/http'
import {meterLookup} from '../services/agentJourney'
import type {Geo} from '../services/geo'
import {dayAt,dueAt,outdated,today180,type Reviewed} from '../services/today'
import {shanghai} from '../services/places'
import { campusLabel, displayVenue } from '../services/campusProfile'
const s=useCampus(),route=useRoute(),router=useRouter()
const props=defineProps<{now:number}>()
const emit=defineEmits<{review:[]}>()
const plan=shallowRef<Reviewed>(),geo=shallowRef<Geo>()
const busy=ref(false),error=ref(false),expanded=ref(false),clock=ref(0)
const now=computed(()=>s.synced?(s.synced+clock.value)/1000:props.now)
const stale=computed(()=>error.value||!s.synced||outdated(now.value,plan.value?.reviewedAt,s.updated))
const measured=computed(()=>geo.value&&meterLookup(geo.value,plan.value?.avoidSteps))
const today=computed(()=>today180(plan.value??{revision:0,eligible:false,saved:[]},s.events,s.tickets,s.moves,now.value,measured.value))
const first=computed(()=>today.value.focus)
const warning=computed(()=>first.value?.reasons.find(note=>!first.value?.departureChange || note!=='地点已调整'))
const hour=computed(()=>new Date((now.value+28800)*1000).getUTCHours())
const period=computed(()=>hour.value<6?'夜深了':hour.value<12?'上午好':hour.value<14?'中午好':hour.value<18?'下午好':'晚上好')
const dayLabel=computed(()=>new Date(now.value*1000).toLocaleDateString('zh-CN',{timeZone:'Asia/Shanghai',month:'long',day:'numeric',weekday:'short'}))
const confirmed=computed(()=>today.value.rows.filter(r=>!r.closed&&!r.inconsistent&&r.held&&dayAt(r.event.starts)===dayAt(now.value)))
const valid=computed(()=>!stale.value&&!first.value?.inconsistent)
// Pick a single next action. Only fresh state can promote a mutation-related link.
const priority=computed(()=>{
 if(!valid.value)return 'refresh'
 if(today.value.invitations.some(i=>!i.inconsistent))return 'offer'
 if(first.value?.move)return 'move'
 if(first.value)return 'detail'
 if(today.value.flagged.length)return 'review'
 return 'discover'
})
const urgent=computed(()=>today.value.invitations.find(i=>!i.inconsistent))
const label=computed(()=>{
 const r=first.value
 if(!r)return campusLabel()
 if(!valid.value)return '上次同步 · 待核对'
 if(!r.held)return r.offerUntil?'候补邀请':r.wallet?'票夹动态':'计划提醒'
 if(r.event.starts<=now.value)return '正在进行'
 return dayAt(r.event.starts)===dayAt(now.value)?'今日下一场':'下一场预约'
})
function detail(id:number,wallet:boolean){
 return {path:'/events',query:{id:String(id),...(wallet?{wallet:'1'}:{})}}
}
const hasPin=computed(()=>geo.value?.pois.some(p=>p.name===first.value?.event.place&&!!p.anchor))
const venue=displayVenue
let serial=0,timer=0,ticker=0,active=false
let abort:AbortController|undefined
function tick(){clock.value=performance.now()}
function cancel(){serial++;abort?.abort();busy.value=false}
async function refresh(){
 if(!active||route.path!=='/home'||document.hidden||s.role!=='student'||!s.user||sessionStorage.getItem('zx-grant'))return
 cancel()
 const id=serial,user=s.user
 const task=abort=new AbortController()
 busy.value=true
 if(!geo.value)void fetch('/assets/campus-geo.json',{signal:task.signal}).then(async res=>{
  if(!res.ok)return
  const data=await res.json()
  if(id===serial&&Array.isArray(data.pois)&&Array.isArray(data.roads)&&data.points)geo.value=data
 }).catch(()=>{})
 try{
  const [{data}]=await Promise.all([http.get<Reviewed>('/compat/personal-plan?review=1',{signal:task.signal}),s.load(true)])
  if(id!==serial||s.user!==user)return
  if(plan.value?.revision!==data.revision)expanded.value=false
  plan.value=data
  tick()
  error.value=false
 }catch{if(id===serial)error.value=true}
 finally{if(id===serial)busy.value=false}
}
function offline(){cancel();error.value=true}
function resume(){
 tick()
 if(document.hidden){offline();return}
 if(!busy.value)void refresh()
}
function start(){
 if(active)return
 active=true
 window.addEventListener('focus',resume)
 window.addEventListener('online',resume)
 window.addEventListener('offline',offline)
 window.addEventListener('zx-plan-changed',refresh)
 document.addEventListener('visibilitychange',resume)
 timer=window.setInterval(()=>{if(!busy.value)void refresh()},60000)
 ticker=window.setInterval(tick,1000)
 void refresh()
}
function stop(){
 active=false
 cancel()
 error.value=true
 window.clearInterval(timer)
 window.clearInterval(ticker)
 window.removeEventListener('focus',resume)
 window.removeEventListener('online',resume)
 window.removeEventListener('offline',offline)
 window.removeEventListener('zx-plan-changed',refresh)
 document.removeEventListener('visibilitychange',resume)
}
watch(()=>[s.user,s.role],()=>{cancel();plan.value=undefined;expanded.value=false;void refresh()})
onMounted(start)
onActivated(start)
onDeactivated(stop)
onBeforeUnmount(stop)
</script>
<template>
 <section class="plan-pulse" aria-label="个人计划动态">
  <div class="dayline">
   <div><span>{{dayLabel}}</span><b>{{period}}，{{s.name || '同学'}}</b></div>
   <router-link to="/events?wallet=1&amp;calendar=1" aria-label="打开报名日历">
    <span v-if="!stale">今日剩余 <b>{{confirmed.length}}</b> 场</span><span v-else>报名日历</span><ChevronRight :size="16"/>
   </router-link>
  </div>
  <header>
   <strong>{{label}}</strong>
  </header>
  <p v-if="stale&&(!busy||plan)" role="status" class="notice">行程暂未同步，票务、地点和时间可能已变。请联网后重新同步。</p>
  <div v-if="first" class="pulse-summary">
   <div class="time"><strong>{{dueAt(first.event.starts).slice(-8,-3)}}</strong><span>{{dueAt(first.event.starts).split(' ')[0]}} 开始</span></div>
   <div class="center">
    <h2 class="pulse-event-title">{{first.event.title}}</h2>
    <p class="place"><MapPin :size="15"/>{{venue(first.event.place)}} {{first.live?.room_name||''}} · {{valid?first.status:'状态待核对'}}</p>
    <p v-if="valid&&first.hint&&!first.offerUntil">{{first.hint}}</p>
    <p v-if="valid&&first.departureChange" class="departure-change">{{first.departureChange}}</p>
    <p v-if="valid&&first.transfer" class="transfer"><Route :size="16"/>{{first.transfer}}</p>
    <p v-if="!stale&&warning" class="warn"><AlertTriangle :size="15"/>{{warning}}</p>
    <p v-if="valid&&first.changed&&first.old" class="before">原计划 · {{shanghai(first.old.starts)}} · {{venue(first.old.place)}}</p>
   </div>
   <div v-if="valid" class="actions">
    <router-link v-if="first.move" :class="{primary:priority==='move'}" to="/notices">核对新地点<ChevronRight :size="16"/></router-link>
    <router-link v-if="!first.offerUntil" :class="{primary:priority==='detail'}" :to="detail(first.id,first.wallet)">{{first.held?'查看电子票':first.wallet?'查看候补':'核对报名条件'}}<ChevronRight :size="16"/></router-link>
    <router-link v-if="hasPin" :to="{path:'/map',query:{venue:first.event.place,view:'3d',avoid:plan?.avoidSteps?'1':'0'}}">3D 校园地图</router-link>
   </div>
  </div>
  <div v-else class="empty">
   <h1>{{busy?'正在核对行程':stale?'暂时无法确认安排':today.flagged.length?today.flagged.length+' 场需要核对':'今天，想去哪儿？'}}</h1>
   <button v-if="priority==='review'" class="primary" :aria-expanded="expanded" @click="expanded=!expanded">{{expanded?'收起':'看计划'}}<ChevronDown :size="15"/></button>
   <router-link v-if="priority==='discover'" class="primary" to="/events">浏览活动 <ChevronRight :size="16"/></router-link>
  </div>
  <ArrivalView v-if="valid&&first?.held&&first.event.starts>now" :key="s.user+':'+first.id" :event="first.event" :now="now" :meters="measured" :gap="plan?.gap??15"/>
  <div v-if="!stale&&today.invitations.length" class="seat-invite">
   <button v-for="row in today.invitations" :key="row.id" :class="{primary:priority==='offer'&&urgent?.id===row.id}" :disabled="row.inconsistent" @click="router.push(detail(row.id,true))">
    <Clock3 :size="16"/>候补邀请 · <b>{{row.event.title}}</b><span>{{row.inconsistent?'需重新同步':row.hint}}</span><ChevronRight :size="16"/>
   </button>
  </div>
  <footer>
   <button @click="router.push('/events?wallet=1')"><Ticket :size="16"/>我的票夹</button>
   <router-link to="/schedule">我的日程</router-link>
   <button v-if="today.rows.length&&priority!=='review'" :aria-expanded="expanded" @click="expanded=!expanded">{{expanded?'收起':'看计划'}}<ChevronDown :size="15"/></button>
   <strong v-if="!stale&&today.flagged.length&&priority!=='review'" class="flag">{{today.flagged.length}} 场需要核对</strong>
   <button v-if="!stale&&plan?.saved.length" class="review" :disabled="busy" @click="emit('review')">小知帮我重排<ChevronRight :size="15"/></button>
   <button class="sync" :class="{primary:priority==='refresh'&&!busy}" :disabled="busy" aria-label="同步个人计划" @click="refresh">
    <RefreshCw :size="15" aria-hidden="true"/>{{busy?'同步中':stale?'重试同步' :'刷新行程'}}
   </button>
   <small v-if="plan?.reviewedAt && stale">最近核对 {{dueAt(plan.reviewedAt)}}</small>
  </footer>
  <div v-if="expanded" class="details">
   <small v-if="plan?.saved.length">第 {{plan.revision}} 版 · 已保存 {{plan.saved.length}} 场 · 缓冲 {{plan.gap??15}} 分钟{{plan.avoidSteps?' · 避开台阶':''}}。保存计划不占座。个人日历冲突请在小知对话中核对。</small>
   <ol>
    <li v-for="row in today.rows" :key="row.id">
     <time>{{shanghai(row.event.starts)}}</time>
     <div>
      <b>{{row.event.title}}{{plan?.lockedIds?.includes(row.id)?' · 已锁定':''}}</b>
      <p>{{venue(row.event.place)}} · {{stale||row.inconsistent?'待同步':row.status}}</p>
      <p v-if="row.changed&&row.old" class="before">原计划 · {{row.old.title}} · {{shanghai(row.old.starts)}} 至 {{shanghai(row.old.ends)}} · {{venue(row.old.place)}}</p>
      <p v-if="row.changed&&!stale">调整后 · {{shanghai(row.event.starts)}} 至 {{shanghai(row.event.ends)}} · {{venue(row.event.place)}}</p>
      <template v-if="!stale">
       <p v-if="row.hint&&!row.inconsistent">{{row.hint}}</p>
       <p v-if="row.departureChange" class="departure-change">{{row.departureChange}}</p>
       <p v-if="row.transfer">{{row.transfer}}</p>
       <p class="warn" v-for="reason in row.reasons" :key="reason">{{reason}}</p>
       <router-link v-if="row.move" to="/notices">核对场地通知</router-link>
      </template>
     </div>
     <router-link v-if="!stale&&!row.inconsistent&&row.live" :to="detail(row.id,row.wallet)">核对详情</router-link>
    </li>
   </ol>
   <small>时间按北京时间显示。步行估算按校区路网和 1.2 米/秒计算，起点取已报名的上一场，不使用实时定位。尚未确认的行程请自行核对转场。</small>
  </div>
 </section>
</template>
<style scoped>
.plan-pulse .departure-change{font-weight:650;line-height:1.6;color:var(--amber);margin:6px 0}
.plan-pulse{
 --accent:var(--el-color-primary,#305fcc);--paper:var(--soft);--amber:#914710;--sand:#fff5e3;
 container-type:inline-size;background:var(--surface);border:1px solid var(--line);
 border-radius:19px;padding:12px clamp(12px,2vw,26px) 10px;margin:0 0 16px;
 overflow-wrap:anywhere;font-size:14px;line-height:1.55;font-variant-numeric:tabular-nums;
 box-shadow:0 6px 20px #25467408
}
.dark .plan-pulse{--paper:#212f48;--amber:#ffce90;--sand:#3d3023}
.plan-pulse *{box-sizing:border-box;min-width:0}
.plan-pulse :deep(svg){flex:none}
header,footer,.empty,.place,.seat-invite button,.transfer,.warn{display:flex;align-items:center;gap:6px;flex-wrap:wrap}
.dayline{display:flex;align-items:center;justify-content:space-between;gap:12px;padding:8px 0 16px;margin-bottom:16px;border-bottom:1px solid var(--line)}
.dayline>div{display:grid;gap:4px}
.dayline>div span{font-size:13px;letter-spacing:.05em;color:var(--muted)}
.dayline>div b{font-size:clamp(19px,3cqw,27px);line-height:1.35;overflow-wrap:anywhere}
.dayline a{flex:none;min-height:44px;background:var(--paper);font-size:14px}
.dayline a b{font-size:18px}
header strong{color:var(--accent);font-size:15px;letter-spacing:.05em;margin-right:auto}
header small{order:1}
footer .sync{margin-inline-start:auto;font-size:14px;color:var(--muted);min-height:44px;background:transparent}
small,.place,.before,time{color:var(--muted);font-size:13px}
p{margin:4px 0}
a,button{display:inline-flex;justify-content:center;align-items:center;gap:5px;font:inherit;color:var(--accent);
 text-decoration:none;border:0;min-height:44px;max-width:100%;cursor:pointer;padding:5px 10px;border-radius:10px;background:none}
a:hover,button:hover{background:var(--paper)}
button:disabled{opacity:.62;cursor:wait}
a:focus-visible,button:focus-visible{outline:2px solid var(--accent);outline-offset:1px}
.pulse-summary{display:grid;grid-template-columns:auto 1fr auto;align-items:center;gap:20px;padding:14px 0 22px}
.time{display:grid;text-align:center;color:var(--accent);background:var(--paper);border-radius:14px;padding:14px 20px;gap:1px;font-size:13px}
.time strong{font-size:32px;letter-spacing:-.045em;line-height:1.25}
h1{font-size:clamp(20px,2.1vw,26px);line-height:1.35;letter-spacing:.01em;margin:0 0 5px}
.place{font-size:14px}
.transfer{margin-top:8px}
.transfer,.warn{flex-wrap:nowrap;align-items:flex-start}
.transfer svg,.warn svg{margin-top:3px}
.actions{display:grid;gap:2px;margin:0}
.plan-pulse .primary{color:#fff;background:var(--action,#45439a);font-weight:600;padding-inline:16px}
.plan-pulse .primary:hover{background:color-mix(in srgb,var(--action,#45439a),#000 10%)}
.plan-pulse .primary span{color:inherit}
.warn,.flag,.notice{color:var(--amber)}
.notice,.seat-invite{background:var(--sand);border-radius:12px;padding:10px 14px;margin:4px 0 12px}
.seat-invite{padding:4px}
.seat-invite button{width:100%;justify-content:flex-start;color:var(--amber);text-align:left;min-height:44px}
.seat-invite button:hover{background:#d38f3015}
.seat-invite button span{margin-left:auto}
.empty{justify-content:space-between;padding:12px 0 18px}
footer{padding-top:9px;border-top:1px solid var(--line)}
footer>a,footer button{color:inherit}
footer .review{font-weight:500;margin-left:auto}
.details{margin-top:12px}
ol{list-style:none;margin:14px 0 0;padding:0 0 0 5px}
li{display:grid;grid-template-columns:98px 1fr auto;gap:10px;position:relative;
 padding:0 0 17px 20px;border-left:1px solid var(--line);align-items:start}
li:last-child{border-color:transparent}
li::before{content:"";position:absolute;width:7px;height:7px;background:var(--surface);border:2px solid var(--accent);border-radius:50%;left:-6px;top:5px}
li p{font-size:13px;margin:3px 0}
@container (max-width:640px){
 .pulse-summary{grid-template-columns:auto 1fr;gap:13px;align-items:start}
 .time{padding:10px;font-size:12px}
 .time strong{font-size:24px}
 .actions{display:flex;flex-wrap:wrap;grid-column:1/-1;gap:6px}
 footer{gap:2px}
 footer button,footer a{padding:4px 8px;min-height:44px}
 li{grid-template-columns:1fr;gap:2px}
 li a{justify-self:start;padding:0 4px}
 .seat-invite button span{margin-left:0}
}
@container (max-width:390px){
 header small{order:3;flex-basis:100%}
 .pulse-summary{grid-template-columns:1fr;gap:9px;padding-block:10px}
 .time{display:flex;align-items:center;gap:8px;justify-self:start;padding:5px 10px}
 .time strong{font-size:20px}
 .flag{padding-inline:6px}
 footer .review{margin-left:0}
}
</style>
