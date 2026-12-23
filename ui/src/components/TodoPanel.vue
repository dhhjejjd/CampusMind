<script setup lang="ts">
import {ref,onMounted,onUnmounted,computed} from 'vue'
import {sendOnce} from '../services/noticeLedger'
import {http,form} from '../services/http'
import {ElMessage,ElMessageBox} from 'element-plus'
import {shanghai} from '../services/places'
import {useCampus} from '../services/store'
const props=defineProps<{home?:boolean}>()
const s=useCampus()
const ops=ref('读取节点中')
async function metrics(){
 if(s.role!=='system'||document.hidden)return
 try{
 const {data}=await http.get('/api/v2/ops')
 const ok=data.length&&data.every((x:any)=>typeof x.queue==='number'&&x.queue>=0)
 ops.value=data.length+' 个节点上报 · '+(ok?'队列读数 '+data.map((x:any)=>x.queue).join(' / '):'队列未知')
 }catch{ops.value='节点数据暂不可用'}
}
const daily=computed(()=>{
 const list:{title:string,reason:string,path:string,time:number}[]=[]
 const current=now.value
 for(const e of s.catalog){
 let reason='',time=e.deadline
 if(s.role==='club'&&e.owner===s.user&&['draft','rejected'].includes(e.phase))reason=e.phase==='draft'?'草稿待送审':'退回待修改'
 if(s.role==='admin'&&e.phase==='pending')reason='待审批'
 if(reason)reason+=time<=current?' · 已截止，请核对时间':' · 截止 '+shanghai(time)
 if(s.role==='gate'&&e.can_checkin&&e.phase==='live'&&Number(e.gate_stop)>current){
 time=Number(e.gate_start)
 reason=time<=current?'核验中 · '+e.arrived+' 人已签到':'入口开放 '+shanghai(time)
 }
 if(s.role==='student'&&e.phase==='live'&&e.ends>current){
 const t=s.tickets.find(v=>v.event_id===e.id)
 if(t?.state==='offered'&&t.expires>current){time=t.expires;reason='候补确认截止 '+shanghai(time)}
 else if(t?.state==='booked'&&e.starts<=current+86400){time=e.starts;reason=e.starts<=current?'活动进行中':'开始 '+shanghai(time)}
 }
 if(reason)list.push({title:e.title,reason,time,path:'/events?id='+e.id+(s.role==='gate'?'&gate=1':'')})
 }
 if(s.role==='system')list.push({title:'运维中心',reason:ops.value,path:'/ops',time:0})
 if(s.role==='auditor')list.push({title:'权限审计',reason:'查看授权与操作记录',path:'/audit',time:0})
 return list.sort((a,b)=>a.time-b.time)
})
const tasks=ref<any[]>([]),now=ref(0),panel=ref(false),draft=ref(false),title=ref(''),date=ref(''),busy=ref(false),id=ref('')
const ready=ref(false)
const due=computed(()=>tasks.value.filter(t=>t.due_at<=now.value))
let timer=0,n=0
const owner=s.user, key='zx:notify:'+owner+':'+s.role
const supported=!!(window.isSecureContext&&window.Notification&&navigator.locks&&window.indexedDB)
const enabled=ref(false),problem=ref('')
function preference(){
 try{enabled.value=supported&&Notification.permission==='granted'&&localStorage.getItem(key)==='yes'}
 catch{enabled.value=false;problem.value='浏览器未允许保存设置'}
}
async function toggleNotice(){
 try{
  if(!enabled.value&&await Notification.requestPermission()!=='granted'){
   problem.value='未获通知权限，可在浏览器站点设置中开启。网页内提醒仍可用。'
   return
  }
  if(owner!==s.user)return
  localStorage.setItem(key,enabled.value?'no':'yes')
  problem.value=''
  window.dispatchEvent(new Event('zx-notice'))
 }catch{problem.value='通知不可用，请查看网页待办。'}
}
function syncPreference(){preference();if(!props.home)void load()}
function storage(e:StorageEvent){if(e.key===key)syncPreference()}
function resume(){if(!document.hidden){preference();refresh()}}
async function notify(seq:number){
 if(props.home||!enabled.value||!due.value.length)return
 try{
  await navigator.locks.request(key,async()=>{
   preference()
   if(!enabled.value||n!==seq||owner!==s.user)return
   const ids=due.value.map(t=>t.task_id+'@'+t.due_at)
   await sendOnce(key,ids,()=>{
    preference()
    return enabled.value&&n===seq&&owner===s.user
   },()=>{
   const notice=new Notification('知行校园',{body:'有待办已到提醒时间，点击查看工作清单。',tag:'zx-due'})
   notice.onclick=()=>{notice.close();window.focus();if(owner===s.user){location.hash='/home';window.dispatchEvent(new Event('zx-show-list'))}}
   notice.onerror=()=>{problem.value='系统通知发送失败，请查看网页待办。'}
   })
  })
 }catch{problem.value='系统通知不可用，请查看网页待办。'}
}
function reveal(){if(props.home)panel.value=true}
onMounted(()=>{
 preference()
 window.addEventListener('storage',storage)
 window.addEventListener('zx-notice',syncPreference)
 window.addEventListener('zx-show-list',reveal)
 document.addEventListener('visibilitychange',resume)
})
onUnmounted(()=>{
 ++n
 window.removeEventListener('storage',storage)
 window.removeEventListener('zx-notice',syncPreference)
 window.removeEventListener('zx-show-list',reveal)
 document.removeEventListener('visibilitychange',resume)
})
async function load(){
 if(busy.value||(document.hidden&&(props.home||!enabled.value)))return
 const seq=++n
 try{
 const {data}=await http.get('/todo.jsp')
 if(seq!==n)return
 ready.value=true;tasks.value=data.tasks;now.value=data.now;void notify(seq)
 }catch{if(seq===n)ready.value=false}
}
function create(value=''){
 if(draft.value)return
 title.value=value.slice(0,160);date.value='';id.value=crypto.randomUUID();panel.value=draft.value=true
}
function command(input:string){
 if(/^(今日待办|今天要做什么|帮我整理今日待办|我的待办|查看待办|查看提醒)$/.test(input)){panel.value=true;void load();return true}
 if(!input.includes('提醒我')&&!input.startsWith('新建待办'))return false
 if(draft.value)return false
 const m=input.match(/^(?:请|帮我)?(今天|明天|后天)?(上午|下午|晚上)?([0-9]{1,2}|[一二三四五六七八九十])(?:点|:)(半|[0-9]{1,2}分?)?提醒我(.+)$/)
 if(!m){create(input.replace(/^新建待办[:： ]*/,''));return true}
 create(m[5])
 let h=Number(m[3])||'零一二三四五六七八九十'.indexOf(m[3])
 if(['下午','晚上'].includes(m[2])&&h<12)h+=12
 const minute=m[4]==='半'?30:parseInt(m[4]||'0')
 if(h>=0&&h<24&&minute<60 ){
 const day=Math.floor(((now.value||Date.now()/1000)+28800)/86400)+Math.max(0,['今天','明天','后天'].indexOf(m[1]))
 date.value=new Date((day*86400+h*3600+minute*60)*1000).toISOString().slice(0,16)
 }
 return true
}
async function update(op:string,t?:any){
 if(busy.value)return
 busy.value=true
 try{
 if(op==='cancel'&&!await ElMessageBox.confirm('取消“'+t.title+'”的提醒？','取消待办').catch(()=>false))return
 n++
 const {data}=await http.post('/todo.jsp',form({op,id:t?.task_id||id.value,revision:t?.revision||0,title:title.value,due:Date.parse(date.value+'+08:00')/1000}))
 ready.value=true;tasks.value=data.tasks;now.value=data.now
 window.dispatchEvent(new Event('zx-todo-sync'))
 if(op==='create')draft.value=false
 ElMessage.success(op==='create'?'待办已保存':'待办已更新')
 }finally{busy.value=false}
}
function refresh(){void load();void metrics()}
onMounted(()=>{refresh();window.addEventListener('zx-todo-sync',load);timer=window.setInterval(refresh,30000)})

onUnmounted(()=>{
 n++;window.removeEventListener('zx-todo-sync',load);clearInterval(timer)})
defineExpose({command,due})
</script>
<template>
<section class="todo" :class="{brief:props.home}">
 <button v-if="home" class="lead" @click="panel=!panel;refresh()" :aria-expanded="panel">
 <b>工作清单</b><span>{{ !ready?'待办同步中，点击重试':due.length?'提醒已到 · '+due[0].title:daily.length?daily[0].reason+' · '+daily[0].title:tasks.length?'下次提醒 · '+shanghai(tasks[0].due_at):'暂无待处理事项' }}</span><b>{{panel?'收起':'展开'}}</b></button>
 <button v-if="!home" @click="panel=!panel;refresh()">我的待办 · {{tasks.length+daily.length}} {{due.length?' · 到时 '+due.length+' 项':''}}</button>
 <button v-if="!draft&&(!home||panel)" @click="create()">＋ 添加提醒</button>
 <div v-if="panel" class="day-list">
 <RouterLink v-for="e in daily" :key="e.path" :to="e.path" class="daily-row"><strong>{{e.title}}</strong><span>{{e.reason}} →</span></RouterLink>
 <small v-if="!ready">正在连接待办服务，点击待办可重试。</small>
 <button v-if="supported" class="notice-setting" :aria-pressed="enabled" @click="toggleNotice">{{enabled?'关闭浏览器提醒':'开启浏览器提醒'}}</button>
 <small role="status">{{problem||(!supported?'当前浏览器仅支持网页内提醒。':enabled?'本机已开启，通知不显示待办正文。':'仅在网页内提醒。')}}</small>
 <small>北京时间 · 仅在网页保持打开时检查个人提醒，后台休眠可能延迟。</small>
 <form v-if="draft" @submit.prevent="update('create')">
 <input v-model="title" required maxlength="160" aria-label="待办内容" placeholder="要提醒你的事"/>
 <input type="datetime-local" required v-model="date" aria-label="提醒时间"/>
 <button :disabled="busy">确认创建</button><button type="button" :disabled="busy" @click="draft=false">放弃</button>
 </form>
 <div v-for="t in tasks" :key="t.task_id" class="entry">
 <strong>{{t.title}}</strong>
 <small>{{t.due_at<=now?'已到时间 · ':''}}{{shanghai(t.due_at)}}</small>
 <button :disabled="busy" @click="update('done',t)">完成</button>
 <button v-if="t.due_at<=now" :disabled="busy" @click="update('later',t)">十分钟后提醒</button>
 <button :disabled="busy" @click="update('cancel',t)">取消待办</button>
 </div></div>
</section>
</template>
<style scoped>
.brief{border-bottom:1px solid var(--line);margin-bottom:14px;padding:5px 0}
.todo .lead{min-height:44px;display:flex;align-items:center;gap:12px;width:100%;text-align:left}
.lead span{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;color:var(--el-text-color-primary)}
.day-list{max-height:42vh;overflow:auto}
.daily-row{display:flex;flex-wrap:wrap;justify-content:space-between;gap:6px;text-decoration:none;color:var(--el-text-color-primary);padding:11px 5px;border-bottom:1px solid var(--line);overflow-wrap:anywhere}
.daily-row span{color:var(--el-color-primary);font-size:13px}
.todo{padding:5px 12px;border-bottom:1px solid var(--line);overflow-wrap:anywhere}
button{cursor:pointer;border:none;background:transparent;color:var(--el-color-primary);min-height:36px;font-size:14px}
input{width:100%;min-width:0;padding:9px;box-sizing:border-box;border:1px solid var(--line);border-radius:8px;color:inherit;background:var(--surface);margin:4px 0}
small{display:block;color:var(--muted);margin:6px 0}
.entry{border-top:1px solid var(--line);padding-top:8px}
</style>
