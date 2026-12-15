<script setup lang="ts">
import SeatInvite from "./SeatInvite.vue"
import { computed,ref, onActivated, onDeactivated } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { useCampus, roleNames } from './store'
import { http } from './http'
import {useRouter} from 'vue-router'
import {CalendarDays,BookOpen,MessagesSquare,MapPin,ShieldCheck} from 'lucide-vue-next'
import {shanghai,themes} from './places'
import DeviceKey from './DeviceKey.vue'
import Camera from './Camera.vue'
const s = useCampus(),
  online = ref(false),
  state = ref('读取中'),
  enrolled = ref(false),
  show = ref(false),
  busy = ref(false),
  consent = ref(false)
async function load() {
  online.value = false
  state.value = '读取中'
  try {
    const { data } = await http.get('/api/face/manage',{timeout:6000})
    if(data.available===false){state.value="当前环境未启用独立人脸服务";return}
    online.value = true
    enrolled.value = !!data.enrolled
    state.value = enrolled.value ? '已登记' : '未登记'
  } catch {
    state.value = '暂时无法获取。仍可使用账号密码登录。'
  }
}
async function save(blob: Blob) {
  if (!consent.value) return
  busy.value = true
  try {
    await http.post('/api/face/register', blob, {
      headers: {
        'Content-Type': 'image/jpeg',
        'X-Consent': 'face-enrollment-v1',
      },
    })
    show.value = false
    await load()
    ElMessage.success('人脸登记已更新')
  } finally {
    busy.value = false
  }
}
async function remove() {
  const confirmed = await ElMessageBox.confirm(
    '确认删除独立摄像头登记？',
    '注销人脸登记',
  ).catch(() => false)
  if (!confirmed) return
  await http.delete('/api/face/manage')
  await load()
  ElMessage.success('已注销')
}
function beginCapture() {
  consent.value = false
  show.value = true
}
function sessionGrant() {
  return sessionStorage.getItem('zx-grant') || ''
}
function changeGrant(v: string) {
  sessionStorage.setItem('zx-grant', v)
  location.hash = '/home'
  location.reload()
}
const dockKey='zx:dock:'+s.user+':'+s.role+':hide'
const floating=ref(localStorage.getItem(dockKey)!=='1')
function floatPref(){localStorage.setItem(dockKey,floating.value?'0':'1');window.dispatchEvent(new Event('zx-pref'))}
const router=useRouter()
const now=ref(0),interest=ref('')
const student=computed(()=>s.role==='student')
const trips=computed(()=>s.catalog.filter(e=>e.phase==='live'&&e.ends>now.value&&s.tickets.some(t=>t.event_id===e.id&&t.state==='booked')).sort((a,b)=>a.starts-b.starts))
const attended=computed(()=>s.tickets.filter(t=>t.state==='in'&&s.catalog.some(e=>e.id===t.event_id)))
const distribution=computed(()=>{
 const result=new Map<string,number>()
 for(const t of attended.value){
  const event=s.events.find(e=>e.id===t.event_id)
  if(event)result.set(event.place,(result.get(event.place)||0)+1)
 }
 return [...result].sort((a,b)=>b[1]-a[1]).slice(0,3)
})
const waiting=computed(()=>s.tickets.filter(t=>t.state==='waiting'&&s.catalog.some(e=>e.id===t.event_id&&e.phase==='live'&&e.ends>now.value)).length)
const next=computed(()=>trips.value[0])
import {preferences,persist,syncState,pull,push,stopSync} from './preferences'
const prefs=preferences(s.user)
const sync=syncState(s.user)
async function forgetPrefs(){
 if(!await ElMessageBox.confirm('清除兴趣和活动间隔？开启同步时同时更新账号设置。不会删除历史对话。','清除行程偏好').catch(()=>false))return
 prefs.interest='';prefs.gap=15;interest.value='';persist(s.user)
}
const interestKey=()=> 'zx:interest:'+s.user
function preference(){
 try{prefs.interest=interest.value;persist(s.user);ElMessage.success('已更新本机行程偏好')}catch{ElMessage.warning('本机无法保存偏好')}
}
let timer=0
function tick(){now.value=(s.synced+performance.now())/1000}
onActivated(()=>{
 tick();timer=window.setInterval(tick,15000)
 try{interest.value=localStorage.getItem(interestKey())||''}catch{interest.value=''}
 load()
})
onDeactivated(() => {
  clearInterval(timer)
  show.value = false
  consent.value = false
})
</script>
<template>
  <main class="account-page">
    <h1>个人中心</h1>
    <header class="identity">
      <div class="monogram">{{(s.name||s.user).slice(0,1).toUpperCase()}}</div>
      <div><h2>{{s.name||s.user}}</h2><span>{{roleNames[s.role]}}<template v-if="s.name&&s.name!==s.user"> · {{s.user}}</template></span></div>
    </header>
    <SeatInvite v-if="student" :now="now"/>
    <section v-if="student" class="activity-summary">
      <button @click="router.push('/events?wallet=1&pocket=booked')"><strong>{{trips.length}}</strong> 即将参加</button>
      <button @click="router.push('/events?wallet=1&pocket=waiting')"><strong>{{waiting}}</strong> 候补中</button>
      <button @click="router.push('/events?wallet=1&pocket=in')"><strong>{{attended.length}}</strong> 已签到</button>
      <div v-if="distribution.length"><small>签到场馆</small><p v-for="[name,n] in distribution">{{name}} · {{n}} 次</p></div>
    </section>
    <div class="profile-grid">
    <section class="panel daily">
      <h2>{{student?'我的行程':'我的工作'}}</h2>
      <template v-if="student">
        <button v-if="next" class="trip" @click="router.push('/events?id='+next.id)">
          <small>{{next.starts>now?'下一场':'进行中'}}</small>
          <strong>{{next.title}}</strong><span>{{shanghai(next.starts)}} · {{next.place}}</span>
        </button>
        <p v-else>暂时没有已确认的近期活动。</p>
      </template>
      <label>悬浮小知 <el-switch v-model="floating" @change="floatPref"/></label>
      <nav>
        <button @click="router.push('/events')"><CalendarDays/>活动中心</button>
        <button @click="router.push('/knowledge')"><BookOpen/>我的隐私库</button>
        <button @click="router.push('/chat')"><MessagesSquare/>活动助手</button>
        <button v-if="!sessionGrant()" @click="router.push('/security')"><ShieldCheck/>账号安全</button>
        <button @click="router.push('/map')"><MapPin/>校园地图</button>
      </nav>
      <details v-if="student" class="pref-fold"><summary>行程与推荐偏好 · {{prefs.paused?'已暂停':prefs.interest||'不限主题'}}</summary>
      <label v-if="student" class="pref">行程优先兴趣 · {{sync.enabled?'账号同步':'仅本机'}}
        <el-select placeholder="不限主题" v-model="prefs.interest" @change="persist(s.user)"><el-option label="不限主题" value=""/><el-option v-for="v in themes" :key="v" :value="v"/></el-select>
      </label>
      <div v-if="student" class="pref">
        <label>默认间隔 <select v-model.number="prefs.gap" @change="persist(s.user)"><option v-for="n in [0,15,30,60]" :value="n" :key="n">{{n}} 分钟</option></select></label>
        <label>暂停使用行程偏好 <el-switch v-model="prefs.paused" @change="persist(s.user)"/></label>
        <label>小知夜间免打扰（22:00–08:00）<el-switch v-model="prefs.quiet" @change="persist(s.user)"/></label>
        <small aria-live="polite">{{sync.busy?'正在同步…':sync.message||(sync.pending?'有未同步的修改':'')}}</small>
        <div>
          <el-button :disabled="sync.busy" @click="pull(s.user,true)">{{sync.enabled?'重新读取账号设置':'开启跨设备同步'}}</el-button>
          <el-button v-if="sync.pending" :disabled="sync.busy" @click="push(s.user)">重试保存</el-button>
          <el-button v-if="sync.enabled" link :disabled="sync.busy" @click="stopSync(s.user)">关闭本机同步</el-button>
        </div>
        <el-button link @click="forgetPrefs">清除行程偏好</el-button>
      </div>
    </details>
    <label v-if="s.grants.length" 
      >工作身份
      <el-select :model-value="sessionGrant()" @change="changeGrant"
        ><el-option label="本人身份" value="" /><el-option
          v-for="g in s.grants"
          :key="g.gid"
          :value="g.gid"
          :label="roleNames[g.role_name] + ' ' + g.scope_id" /></el-select
    ></label>
    </section>
  <div class="security">
  <DeviceKey :key="s.user" :user="s.user"/>
  <section class="panel">
    <h2><ShieldCheck :size="19"/> 摄像头人脸核验</h2>
    <p>系统面容免密登录请使用设备通行密钥。删除摄像头登记不会移除通行密钥。</p>
    <p>登记状态　{{ state }}</p>
    <el-button v-if="!online && state !== '读取中'" @click="load"
      >重新连接</el-button
    >
    <el-button v-if="online" type="primary" @click="beginCapture">{{
      enrolled ? '更新面孔' : '采集面孔'
    }}</el-button
    ><el-button v-if="online && enrolled" @click="remove">注销登记</el-button>
  </section>
  </div></div></main>
  <el-dialog
    v-model="show"
    title="本人面孔采集"
    destroy-on-close
    width="min(440px,94vw)"
    ><el-checkbox v-model="consent"
      >我同意采集本人面孔，用于本账号身份核验</el-checkbox
    ><Camera v-if="consent && show" :busy="busy" @capture="save"
  /></el-dialog>
</template>

<style scoped>
.activity-summary{display:flex;align-items:stretch;flex-wrap:wrap;margin-top:18px;gap:12px}
.activity-summary button,.activity-summary div{flex:1 1 110px;padding:16px;border:1px solid var(--line);border-radius:14px;background:var(--surface);text-align:left;color:inherit}
.activity-summary button{cursor:pointer}.activity-summary button:hover{border-color:var(--el-color-primary)}
.activity-summary strong{font-size:26px;display:block;color:var(--el-color-primary);margin-bottom:6px}.activity-summary p{margin:3px 0;font-size:13px}

.account-page{max-width:1080px;margin:auto}
.identity{margin-top:16px;display:flex;align-items:center;gap:18px;padding:26px;background:linear-gradient(90deg,#162947ed,#1a315fc9 37%,#17284012),url('./bay.webp') center 56%/cover;border-radius:20px;min-height:155px;color:white}
.identity h2{color:white;margin:0 0 8px;font-size:25px}
.monogram{display:grid;place-items:center;border-radius:50%;width:68px;height:68px;background:#fff;color:#223455;font-size:28px;font-weight:700}
.profile-grid{display:grid;grid-template-columns:1.1fr 1fr;gap:18px;margin-top:18px;align-items:start}
.profile-grid :deep(.panel){margin:0;min-width:0}
.security{display:grid;gap:16px;min-width:0}
.security :deep(p),.daily p{font-size:14px;line-height:1.7;color:var(--muted)}
.profile-grid :deep(h2){display:flex;gap:8px;align-items:center;font-size:18px;margin:0 0 14px}
.daily button{border:0;background:transparent;color:inherit;cursor:pointer;text-align:left;font:inherit}
.daily button:hover{color:var(--el-color-primary)}
.daily .counts{display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:9px;width:100%;font-size:14px;padding:6px 0}
.counts b{font-size:23px}
.daily .trip{display:grid;gap:5px;background:var(--el-fill-color-light);padding:16px;border-radius:12px;width:100%;margin:12px 0;overflow-wrap:anywhere}
.trip small,.counts span:last-child{color:var(--el-color-primary)}
.trip span{font-size:14px}
.daily nav{display:grid;grid-template-columns:1fr 1fr;gap:8px;padding:12px 0;border-block:1px solid var(--line);margin:16px 0}
.daily nav button{display:flex;align-items:center;gap:9px;min-height:44px;font-size:14px;padding:0}
.daily nav svg{width:18px;color:var(--el-color-primary)}
.pref{display:grid;gap:9px;font-size:14px}
@media(max-width:850px){.profile-grid{grid-template-columns:1fr}.identity{padding:18px;min-height:118px}.monogram{width:54px;height:54px}.security :deep(.el-button){margin:4px 5px 4px 0}}
</style>

<style scoped>
.identity+.seat-invite{margin-top:14px}
.pref-fold{border-top:1px solid var(--line);margin-top:12px;padding:14px 0}
.pref-fold summary{cursor:pointer;font-size:15px;font-weight:600}
.activity-summary button:hover{border-color:var(--el-color-primary)}
</style>
