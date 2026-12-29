<script setup lang="ts">
import {computed,ref,onMounted,onUnmounted,watch,defineAsyncComponent} from 'vue'
import {useRouter,useRoute} from 'vue-router'
import {ElMessage,ElMessageBox} from 'element-plus'
import {sessionHeaders,http,form} from './http'
import {useCampus} from './store'
import {displayCopy,displayVenue} from './campusProfile'
import {available} from './applications'
import CampusList from './services/CampusList.vue'
import './services.css'
const WishBoard=defineAsyncComponent(()=>import('./services/WishBoard.vue'))
const BuddyPanel=defineAsyncComponent(()=>import('./services/BuddyPanel.vue'))
const CampusPlan=defineAsyncComponent(()=>import('./services/CampusPlan.vue'))
const ShiftManager=defineAsyncComponent(()=>import('./services/ShiftManager.vue'))
const VenueDesk=defineAsyncComponent(()=>import('./services/VenueDesk.vue'))
const GuidePanel=defineAsyncComponent(()=>import('./services/GuidePanel.vue'))
const AccountDesk=defineAsyncComponent(()=>import('./services/AccountDesk.vue'))
const s=useCampus(),route=useRoute(),router=useRouter(),auth=ref<Record<string,string>>(),error=ref(''),busy=ref(false)
const item=computed(()=>available(s.role).find(a=>a.path===route.path))
const grant=sessionStorage.getItem('zx-grant')||''
const mine=computed(()=>Object.fromEntries(s.tickets.map(t=>[t.event_id,t])))
const notices=computed(()=>s.notices.filter(n=>!/QA-[a-f0-9]{32}-|个人计划验证 ·/.test(n.body)))
function detail(v:any){const id=Number(v?.id??v);if(id)router.push('/events?id='+id)}
async function load(){
 error.value=''
 try{await s.load(true);auth.value=await sessionHeaders()}catch{error.value='读取工作数据失败，请重新连接'}
}
onMounted(load)
async function request(path:string,opts:RequestInit={}){
 const r=await fetch('/api/'+path,{...opts,headers:await sessionHeaders()})
 if(!r.ok)throw Error((await r.json().catch(()=>({}))).error||'请求未完成')
 return r
}
function valid(b:any){const e=s.events.find(x=>x.id===b.event_id);return e?.phase==='live'&&e.ends>s.updated/1000&&e.revision===b.revision+(b.status==='approved'?1:0)}
async function change(b:any){
 const op=b.status==='approved'?'venueRemind':'venueApprove'
 if(busy.value||!await ElMessageBox.confirm(op==='venueApprove'?'复核并批准这次场地调整？':'向未确认的参与者发送提醒？','场地调整').catch(()=>false))return
 busy.value=true
 try{await http.post('/api/'+op+'?id='+b.event_id,form({batch:b.id}));ElMessage.success('已处理')}finally{busy.value=false;await load()}
}
const replies: Record<string,string>={ack:'确认新地点',decline:'无法到场，拒绝替代',help:'仍需协助'}
const awaiting=ref<any>(),feedback=ref('')
watch(()=>[s.user,s.role,route.path],()=>{awaiting.value=undefined;feedback.value=''})
function sameMove(a:any,b:any){
 return !!a&&!!b&&['event_id','notice','ticket_id','batch','revision'].every(k=>a[k]===b[k])
}
function stillHere(q:any){
 return awaiting.value===q&&s.user===q.user&&s.role==='student'&&route.path==='/notices'
}
async function checkReply(){
 const q=awaiting.value
 if(!q||!stillHere(q))return
 try{
  await s.load(true)
  if(!stillHere(q))return
  const saved=s.moveReceipts.find(m=>sameMove(m,q))
  if(saved){
   feedback.value=(saved.choice===q.choice?'已核对答复':'已保留先前答复')+' · '+replies[saved.choice]
  }else if(s.moves.some(m=>sameMove(m,q))){
   feedback.value='尚未查到答复。请核对最新安排后再决定。'
  }else feedback.value='原安排已失效，请查看最新日程。'
  awaiting.value=undefined
 }catch{
  if(stillHere(q))feedback.value='答复结果待核对。连接恢复后只查询，不会自动重发。'
 }
}
function reconnect(){if(!busy.value&&awaiting.value)void checkReply()}
onMounted(()=>window.addEventListener('online',reconnect))
onUnmounted(()=>{awaiting.value=undefined;window.removeEventListener('online',reconnect)})
async function acknowledge(n:any,choice:string){
 const user=s.user
 if(busy.value||awaiting.value||s.role!=='student'||!replies[choice])return
 if(!await ElMessageBox.confirm(displayCopy(n.title)+' · '+displayVenue(n.place)+'。仅记录这次答复，不能更改。不会退票、签到或安排替代。',replies[choice],{confirmButtonText:'发送回执',cancelButtonText:'返回'}).catch(()=>false))return
 if(busy.value||awaiting.value||s.user!==user||s.role!=='student'||route.path!=='/notices')return
 if(!s.moves.some(m=>sameMove(m,n))){feedback.value='原安排已变化，请查看最新日程。';return}
 busy.value=true
 awaiting.value={...n,user,choice}
 const q=awaiting.value,controller=new AbortController()
 const timer=window.setTimeout(()=>controller.abort(),12000)
 feedback.value='正在发送答复…'
 try{
  const headers=await sessionHeaders()
  if(!stillHere(q)||!headers.Authorization||headers['X-Campus-Grant'])return
  // A timeout is inconclusive. Resolve both success and conflict against the owner's fresh state.
  await fetch('/api/ack?id='+q.event_id,{method:'POST',cache:'no-store',headers,signal:controller.signal,
   body:form({notice:q.notice,ticket_id:q.ticket_id,batch:q.batch,revision:q.revision,choice})})
 }catch{/* Only read back below. */}
 finally{
  window.clearTimeout(timer)
  if(stillHere(q))await checkReply()
  busy.value=false
 }
}
async function read(n:any){
 if(!n.is_read){await http.post('/api/read',form({id:n.event_id,notice:n.id}));n.is_read=1}
 if(n.body.includes('岗位邀请')&&s.role==='student')router.push('/shifts')
 else if(s.events.some(e=>e.id===n.event_id))detail(n.event_id)
}
function logout(){s.clear();router.replace('/login')}
function openGuide(){window.dispatchEvent(new Event('zx-open'))}
function changeRole(gid:string){if(gid)sessionStorage.setItem('zx-grant',gid);else sessionStorage.removeItem('zx-grant');location.replace('/#/home');location.reload()}
</script>
<template>
<section v-if="item" class="business">
<header class="pagetitle"><h1>{{item.name}}</h1><el-button v-if="route.path==='/venues'" text type="primary" aria-label="打开小知助手" @click="openGuide">问小知</el-button><el-button @click="router.push('/apps')">全部应用</el-button></header>
<el-result v-if="error" icon="warning" :title="error"><template #extra><el-button @click="load">重新连接</el-button></template></el-result>
<el-skeleton v-else-if="!auth" animated/>
<div v-else class="panel service-body">
<WishBoard v-if="route.path==='/wishes'" :visible="true" :auth="auth" :role="s.role" :uid="s.user" :events="s.events" @refresh="load" @open="detail" @manage="detail" @join="detail" @prepare="(e:any)=>router.push('/planning?id='+e.id)"/>
<BuddyPanel v-else-if="route.path==='/buddies'" :initial-event="s.events.find(e=>e.id===Number(route.query.id))" :auth="auth" :visible="true"/>
<GuidePanel v-else-if="route.path==='/guides'" :auth="auth"/>
<CampusPlan v-else-if="route.path==='/schedule'" :visible="true" :auth="auth" :events="s.events" :mine="mine" :display-title="String" :updated="s.updated" @detail="detail" @journey="detail" @join="detail"/>
<ShiftManager v-else-if="route.path==='/shifts'" :auth="auth" :display-title="String" @detail="detail"/>
<template v-else-if="route.path==='/venues'">
<VenueDesk :request="request" :role="s.user" :kind="s.role" :events="s.events" :changes="s.changes" :updated="s.updated" @refresh="load"/>
<h2>场地调整记录</h2>
<CampusList :rows="s.changes" :fields="['title','old_place','new_place']" facet="status" facet-label="处理状态" v-slot="{items}">
<article v-for="b in items" :key="b.id"><h3>{{displayCopy(b.title)}}</h3><p>{{displayVenue(b.old_place)}} → {{displayVenue(b.new_place)}}</p>
<p>{{b.status==='approved'?'已批准 · 历史回执 '+b.acknowledged+' / '+b.recipients:valid(b)&&b.status==='pending'?'待校方审核':'已失效'}}</p>
<p v-if="valid(b)&&b.status==='approved'" data-testid="move-counts">待答复 {{b.pending_count}} 人 · 已知悉 {{b.accepted_count}} 人 · 拒绝替代 {{b.declined_count}} 人 · 需协助 {{b.help_count}} 人</p>
<button v-if="valid(b)&&((b.status==='pending'&&s.role==='admin')||(b.status==='approved'&&b.remindable_count>0))" :disabled="busy" @click="change(b)">{{b.status==='approved'?'提醒未确认人员':'复核并批准'}}</button></article>
</CampusList></template>
<template v-else-if="route.path==='/notices'">
<p v-if="feedback" role="status" data-testid="move-feedback">{{feedback}}</p>
<button v-if="awaiting&&!busy" @click="checkReply">重新核对答复</button>
<article v-for="m in s.moves" :key="m.notice" data-testid="move-task">
 <h3>{{displayCopy(m.title)}} · 场地变更</h3><p>{{displayVenue(m.place)}} {{displayCopy(m.directions)}}</p>
 <p>仅向组织者反馈。没有已批准的替代安排，不会代为签到或退票。</p>
 <div class="actions"><button v-for="(label,choice) in replies" :key="choice" :disabled="busy||!!awaiting" @click="acknowledge(m,String(choice))">{{label}}</button></div>
</article>
<article v-for="m in s.moveReceipts" :key="m.notice" data-testid="move-receipt">
 <h3>{{displayCopy(m.title)}} · 已答复</h3><p>{{displayVenue(m.place)}} · {{replies[m.choice]}}</p>
 <p v-if="m.choice!=='ack'">已记录反馈。原票保留，尚未安排替代。如需退票请前往活动详情。</p>
 <button @click="detail(m.event_id)">查看活动</button>
</article>
<CampusList :rows="notices" :fields="['body']" hint="搜索通知内容" v-slot="{items}">
<article v-for="n in items" :key="n.id"><p>{{displayCopy(n.body)}}</p><button @click="read(n)">{{n.is_read?'已读':'标为已读'}}{{s.events.some(e=>e.id===n.event_id)?' · 查看活动':''}}</button></article></CampusList></template>
<AccountDesk v-else-if="['/accounts','/security'].includes(route.path)" :request="request" :session="{user:s.user,role:s.role}" :grant="grant" :surface="route.path==='/accounts'?'accounts':''" @logout="logout" @switch="changeRole"/>
</div></section>
</template>