<script setup lang="ts">
import {computed,ref,onMounted,defineAsyncComponent} from 'vue'
import {useRouter,useRoute} from 'vue-router'
import {ElMessage,ElMessageBox} from 'element-plus'
import {sessionHeaders,http,form} from './http'
import {useCampus} from './store'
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
async function acknowledge(n:any){
 if(busy.value||!await ElMessageBox.confirm('确认已了解新地点和到场说明？','确认地点变更').catch(()=>false))return
 busy.value=true
 try{await http.post('/api/ack?id='+n.event_id,form({notice:n.notice}));ElMessage.success('新地点已确认')}finally{busy.value=false;await load()}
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
<article v-for="b in items" :key="b.id"><h3>{{b.title}}</h3><p>{{b.old_place}} → {{b.new_place}}</p>
<p>{{b.status==='approved'?'已批准 · 回执 '+b.acknowledged+' / '+b.recipients:valid(b)&&b.status==='pending'?'待校方审核':'已失效'}}</p>
<button v-if="valid(b)&&((b.status==='pending'&&s.role==='admin')||(b.status==='approved'&&b.acknowledged<b.recipients))" :disabled="busy" @click="change(b)">{{b.status==='approved'?'提醒未确认人员':'复核并批准'}}</button></article>
</CampusList></template>
<template v-else-if="route.path==='/notices'">
<article v-for="m in s.moves" :key="m.notice"><h3>{{m.title}} · 场地变更</h3><p>{{m.new_place||m.place}} {{m.directions}}</p><button :disabled="busy" @click="acknowledge(m)">确认新地点</button></article>
<CampusList :rows="notices" :fields="['body']" hint="搜索通知内容" v-slot="{items}">
<article v-for="n in items" :key="n.id"><p>{{n.body}}</p><button @click="read(n)">{{n.is_read?'已读':'标为已读'}}{{s.events.some(e=>e.id===n.event_id)?' · 查看活动':''}}</button></article></CampusList></template>
<AccountDesk v-else-if="['/accounts','/security'].includes(route.path)" :request="request" :session="{user:s.user,role:s.role}" :grant="grant" :surface="route.path==='/accounts'?'accounts':''" @logout="logout" @switch="changeRole"/>
</div></section>
</template>