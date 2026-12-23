<script setup lang="ts">
import { displayCopy } from "../services/campusProfile"
import {computed,ref,onActivated,onDeactivated,watch} from 'vue'
import {useRouter} from 'vue-router'
import {ScanText,CalendarDays,ArrowUpRight,RefreshCw,MapPin,Clock3,Search,ScanLine,ClipboardList,FilePenLine,MessagesSquare,Presentation,LayoutGrid,ChevronRight} from 'lucide-vue-next'
import {useCampus,type EventRow} from '../services/store'
import {shanghai} from '../services/places'
import {selected} from '../services/applications'
import PeerDesk from './PeerDesk.vue'
import { campusLabel } from '../services/campusProfile'
const s=useCampus(),router=useRouter()
const props=defineProps<{rows:EventRow[],now:number,date:string}>()
const personal=()=>!sessionStorage.getItem('zx-grant')
const club=s.role==='club',gate=s.role==='gate'
const query=ref(''),filter=ref('all'),limit=ref(8),loading=ref(false),failed=ref(false)
const title=club?'社团工作台':gate?'现场值班':'活动审核'
const queue=gate?'/events?gate=1':'/events?tasks=1'
const config=club?[['all','全部申请'],['fix','需修改'],['draft','草稿'],['pending','待审核']]:gate?[['all','授权场次'],['open','可核验'],['later','待开放']]:[['all','待审核'],['risk','需核对'],['soon','三天内开始']]
function flag(e:EventRow){
 if(gate)return Number(e.gate_start)<=props.now?'可核验':'待开放'
 if(e.phase==='rejected')return '退回待修改'
 if(e.starts<=props.now)return '开始时间已过'
 if(e.deadline<=props.now)return '报名已截止'
 if(s.catalog.some(x=>x.id!==e.id&&x.phase==='live'&&x.place===e.place&&x.starts<e.ends&&x.ends>e.starts))return '同场馆时段重叠'
 return ''
}
function hit(e:EventRow,key:string){
 switch(key){
 case 'all':return true
 case 'fix':return e.phase==='rejected'
 case 'risk':return !!flag(e)
 case 'soon':return e.starts>props.now&&e.starts<=props.now+259200
 case 'open':return Number(e.gate_start)<=props.now
 case 'later':return Number(e.gate_start)>props.now
 default:return e.phase===key
 }
}
const order=ref('priority')
const results=computed(()=>{
 const terms=query.value.trim().toLowerCase().split(/\s+/)
 const filtered=props.rows.filter(e=>{
  const text=[e.title,e.place,e.entrance,e.owner,e.room_name].join(' ').toLowerCase()
  return hit(e,filter.value)&&terms.every(t=>text.includes(t))
 })
 function priority(e:EventRow){
  if(order.value==='time')return 0
  if(gate)return hit(e,'open')?0:1
  return hit(e,club?'fix':'risk')?0:1
 }
 const start=(e:EventRow)=>gate?Number(e.gate_start):e.starts
 return filtered.sort((a,b)=>priority(a)-priority(b)||start(a)-start(b)||a.id-b.id)
})
watch([filter,query,order],()=>limit.value=8)
const links=computed(()=>{
 const base=[
  {name:gate?'核验任务':club?'我的申请':'待我审批',path:queue,icon:ClipboardList},
  ...(!gate?[{name:'活动筹备',path:'/planning',icon:CalendarDays}]:[]),
  ...(!gate?[{name:'场馆管理',path:'/venues',icon:CalendarDays}]:[]),
  {name:'实时大屏',path:'/screen',icon:Presentation},
  {name:'活动助手',path:'/chat',icon:MessagesSquare},
  {name:'全部应用',path:'/apps',icon:LayoutGrid}]
 const pins=selected(s.user,s.role).filter(a=>!base.some(b=>b.path===a.path))
 return [...pins,...base]
})
let timer=0
async function refresh(){
 if(loading.value||document.hidden)return
 loading.value=true
 try{await s.load(true);failed.value=false}catch{failed.value=true}finally{loading.value=false}
}
onActivated(()=>{void refresh();clearInterval(timer);timer=window.setInterval(refresh,30000)})
onDeactivated(()=>clearInterval(timer))
const sync=computed(()=>s.updated?new Date(s.updated).toLocaleTimeString('zh-CN',{timeZone:'Asia/Shanghai',hour12:false}):'')
function enter(e:EventRow){router.push(queue+'&id='+e.id)}
function status(e:EventRow){return gate?flag(e):e.phase==='draft'?'草稿':e.phase==='rejected'?'已退回':'待审核'}
</script>
<template>
 <div class="workbench">
  <header>
   <div><small>{{date}} · {{ campusLabel() }}</small><h1>{{title}}</h1></div>
   <div class="new-event-actions">
   <PeerDesk v-if="s.role==='admin'&&personal()"/>
   <el-button v-if="club&&personal()" plain class="start" @click="router.push('/events?create=1&notice=1')"><ScanText :size="17"/>从通知填写</el-button>
   <el-button type="primary" class="start" @click="router.push(club?'/events?create=1':queue)">
    <component :is="club?FilePenLine:gate?ScanLine:ClipboardList" :size="17"/>{{club?'新建活动':gate?'核验任务':'审批队列'}}
   </el-button>
   </div>
  </header>
  <nav aria-label="工作筛选" :class="{four:club}">
   <button v-for="[key,label] in config" :key="key" :aria-pressed="filter===key" @click="filter=key">
    <span>{{label}}</span><b>{{rows.filter(e=>hit(e,key)).length}}</b>
   </button>
  </nav>
  <div class="columns">
   <section class="panel queue">
    <div class="row"><h2>{{club?'申请进度':gate?'值班安排':'待审申请'}}</h2>
    <button class="refresh" @click="refresh" :disabled="loading"><RefreshCw :size="14"/>{{failed?'同步失败 · 重试':loading?'同步中':sync?sync+' 更新':'刷新'}}</button></div>
    <label><Search :size="17"/><input v-model="query" type="search" :placeholder="gate?'搜索活动、场馆或入口':'搜索活动、场馆或主办账号'" aria-label="搜索工作任务"/></label>
    <div class="task-order"><span aria-live="polite">{{results.length}} 项任务</span><select v-model="order" aria-label="任务排序"><option value="priority">{{gate?'可核验优先':club?'退回优先':'需核对优先'}}</option><option value="time">按开始时间</option></select></div>
    <el-skeleton v-if="loading&&!s.updated" :rows="4" animated/>
    <div v-else-if="!results.length" class="blank">
     <p>{{failed?'暂时无法确认任务，请重新同步。':query||filter!=='all'?'没有符合条件的任务':club?'目前没有申请，可从新建活动开始。':gate?'暂无未截止的授权场次。':'当前没有待审核的申请。'}}</p>
     <el-button v-if="filter!=='all'||query" @click="filter='all';query=''">显示全部</el-button>
    </div>
    <button class="task" v-for="e in results.slice(0,limit)" :key="e.id" @click="enter(e)">
      <span class="task-head"><b>{{ displayCopy(e.title) }}</b><em :class="{active:gate&&hit(e,'open')}">{{status(e)}}</em></span>
      <span class="meta"><Clock3 :size="15"/>{{gate?shanghai(Number(e.gate_start))+' 至 '+shanghai(Number(e.gate_stop)):shanghai(e.starts)+' 开始'}}</span>
      <span class="meta"><MapPin :size="15"/>{{ displayCopy(e.place) }}{{gate?' · '+(e.entrance||'未指定入口'):e.room_name?' · '+e.room_name:''}}</span>
      <span v-if="!gate&&flag(e)" class="risk">{{flag(e)}}{{e.phase==='rejected'&&s.reviews[e.id]?' · '+s.reviews[e.id]:''}}</span>
      <span class="row"><small>{{gate?'累计签到 '+e.arrived+' 人':club?'容量 '+e.capacity+' 人':'主办账号 '+e.owner+' · '+e.capacity+' 人'}}</small>
       <span class="go">{{gate?(hit(e,'open')?'进入核验':'查看安排'):club?(e.phase==='pending'?'查看申请':'编辑申请'):'审核申请'}}<ChevronRight :size="15"/></span></span>
    </button>
    <el-button v-if="results.length>limit" @click="limit+=8">继续查看</el-button>
   </section>
   <aside>
    <section class="panel services"><h2>常用服务</h2>
     <button v-for="link in links" :key="link.path" @click="router.push(link.path)"><component :is="link.icon" :size="19"/>{{link.name}}<ArrowUpRight :size="15"/></button>
    </section>
    <button class="ask" @click="$emit('ask')"><MessagesSquare :size="20"/>问小知工作安排<ChevronRight :size="16"/></button>
   </aside>
  </div>
 </div>
</template>
<style scoped>
.task-order{display:flex;align-items:center;justify-content:space-between;color:var(--muted);font-size:14px;gap:10px;margin:6px 0}
.task-order select{min-height:44px;border:1px solid var(--line);border-radius:var(--radius-input);padding:0 8px;font:inherit;background:var(--surface);color:var(--ink)}

.new-event-actions{display:flex;flex-wrap:wrap;gap:8px}
.new-event-actions .el-button{margin:0}
@media(max-width:550px){.workbench header:has(.new-event-actions button:nth-child(2)){flex-direction:column;align-items:flex-start}.new-event-actions .start{padding-inline:10px}}
.workbench{display:grid;gap:18px;--accent:#3355bb;--wash:#edf2ff;--rule:var(--line);color:var(--ink)}
:global(.dark) .workbench{--accent:#abc5ff;--wash:#213352}
.workbench header,.row,.task-head{display:flex;align-items:center;justify-content:space-between;gap:10px}
.workbench h1,.workbench h2{margin:0;line-height:1.4}
.workbench h1{font-size:28px;margin-top:4px}
.workbench h2{font-size:19px}
.workbench small,.meta,.refresh{color:var(--muted);font-size:14px}
.workbench button:not(.el-button){background:transparent;text-align:left;font:inherit;cursor:pointer;border:0;color:inherit;padding:0}
.workbench .start{height:42px;border-radius:11px}
.start svg{margin-right:8px}
.workbench nav{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px}
.workbench nav.four{grid-template-columns:repeat(4,minmax(0,1fr))}
.workbench nav button:not(.el-button){display:flex;align-items:center;justify-content:space-between;gap:4px;background:var(--surface);padding:18px 22px;border-radius:15px;border:1px solid var(--rule);font-size:15px}
.workbench nav b{font-size:28px;font-variant-numeric:tabular-nums}
.workbench nav button[aria-pressed=true]:not(.el-button){background:linear-gradient(120deg,#2444a7,#416ee0);color:white;border-color:transparent}
.columns{display:grid;grid-template-columns:minmax(0,1fr) minmax(260px,29%);gap:18px;align-items:start}
.columns .panel{margin:0;min-width:0}
.workbench .refresh:not(.el-button),.meta,.go,.services button,.workbench .ask:not(.el-button),.queue label{display:flex;align-items:center;gap:7px}
.workbench .refresh:not(.el-button){font-size:13px;color:var(--muted)}
.queue label{margin:16px 0 4px;padding:11px 14px;border:1px solid var(--rule);border-radius:12px;color:var(--muted)}
.queue label:focus-within{border-color:var(--accent)}
.queue input{border:none;outline:none;background:none;color:var(--ink);font:inherit;font-size:15px;width:100%;min-width:0}
.workbench .task:not(.el-button){width:100%;display:grid;gap:9px;padding:20px 0;border-bottom:1px solid var(--rule)}
.workbench .task:last-child{border:0;padding-bottom:4px}
.task-head b{font-size:18px;line-height:1.5;overflow-wrap:anywhere}
.task-head em,.risk{color:var(--accent);background:var(--wash);font-size:13px;font-style:normal;border-radius:7px;padding:5px 9px;white-space:nowrap}
.task-head em.active{color:#116643;background:#dcf8ed}
.risk{color:#924609;background:#fff1db;white-space:normal;justify-self:start;overflow-wrap:anywhere}
.go{color:var(--accent);font-size:14px;font-weight:600}
.workbench .services button:not(.el-button),.workbench .ask:not(.el-button){padding:15px 0;width:100%;border-bottom:1px solid var(--rule);font-size:15px}
.services button svg:last-child,.ask svg:last-child{margin-left:auto}
.services svg,.ask svg,.task:hover b,.services button:hover{color:var(--accent)}
.workbench .ask:not(.el-button){margin-top:14px;background:var(--wash);color:var(--accent);border:none;border-radius:14px;padding:18px}
.blank{padding:28px 0;text-align:center}
@media(max-width:920px){.columns{grid-template-columns:1fr}.workbench nav button:not(.el-button){flex-direction:column;align-items:start;padding:12px}.workbench nav{gap:7px}}
@media(max-width:600px){.workbench{gap:13px}.workbench h1{font-size:23px}.workbench small,.meta{font-size:13px}.task-head b{font-size:16px}.workbench nav button:not(.el-button){padding:11px 5px;font-size:13px;align-items:center}.workbench nav b{font-size:22px}.workbench nav{gap:5px}.workbench .start{padding:0 12px}.workbench header small{font-size:12px}}
</style>
