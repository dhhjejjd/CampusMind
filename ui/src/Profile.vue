<script setup lang="ts">
import PersonalCard from './PersonalCard.vue'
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
import {enrollDevice,removeDevice} from './faceDevice'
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
    if(data.available===false){state.value="暂时不能刷脸，仍可用账号登录。";return}
    enrolled.value = !!data.enrolled
    if(!enrolled.value){
      const check=await fetch('/api/face/prepare',{method:'POST',cache:'no-store',credentials:'omit',signal:AbortSignal.timeout(8000)})
      if(!check.ok||(await check.json()).state!=='setup'){state.value="暂时不能刷脸，仍可用账号登录。";return}
    }
    online.value = true
    state.value = enrolled.value ? '已登记' : '未登记'
  } catch {
    state.value = '暂时无法获取。仍可使用账号密码登录。'
  }
}
async function save(blob: Blob) {
  if (!consent.value) return
  if(busy.value)return
  busy.value = true
  let prepared:Awaited<ReturnType<typeof enrollDevice>>|undefined
  try {
    const verified=await ElMessageBox.prompt('仅在首次设置或重新登记时需要。下次刷脸直接登录。','确认本人操作',{inputType:'password',inputPlaceholder:'当前账号密码',confirmButtonText:'确认登记',cancelButtonText:'取消'}).catch(()=>null)
    if(!verified?.value||!consent.value||!show.value)return
    prepared=await enrollDevice()
    const {data}=await http.post('/api/face/register', blob, {
      headers: {
        'Content-Type': 'image/jpeg',
        'X-Consent': 'face-enrollment-v1',
        'X-Face-Device':prepared.next.publicId,
        'X-Setup-Proof':btoa(String.fromCharCode(...new TextEncoder().encode(verified.value))),
      },
    })
    if(!data?.enrolled)throw Error()
    prepared=undefined
    show.value = false
    await load()
    ElMessage.success('已开启刷脸登录')
  } catch {
    await prepared?.undo().catch(()=>{})
    ElMessage.warning('未能完成登记，请检查当前状态后再试。')
    await load()
  } finally {
    busy.value = false
  }
}
async function remove() {
  const confirmed = await ElMessageBox.confirm(
    '移除后将不能刷脸登录，确认移除吗？',
    '注销人脸登记',
  ).catch(() => false)
  if (!confirmed) return
  await http.delete('/api/face/manage')
  await removeDevice().catch(()=>{})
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
    <PersonalCard :key="s.user"/>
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
        <button v-if="!sessionGrant()" @click="router.push('/security')"><ShieldCheck/>账号安全 · 修改密码</button>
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
  <section class="panel">
    <h2><ShieldCheck :size="19"/> 刷脸登录</h2>
    <p>在本人常用的浏览器登记后，下次可在登录页直接刷脸，无需输入账号和密码。</p>
    <p>登记状态　{{ state }}</p>
    <el-button v-if="!online && state !== '读取中'" @click="load"
      >重新连接</el-button
    >
    <el-button v-if="online&&!enrolled" type="primary" @click="beginCapture">{{
      '开启刷脸登录'
    }}</el-button
    ><el-button v-if="online && enrolled" @click="remove">移除登记</el-button><p v-if="online&&enrolled">更换浏览器或重新登记时，请先移除原登记。</p>
  </section>
  <DeviceKey :key="s.user" :user="s.user"/>
  </div></div></main>
  <el-dialog
    v-model="show"
    title="开启刷脸登录"
    destroy-on-close
    width="min(440px,94vw)"
    ><el-checkbox class="photo-consent" v-model="consent"
      >我同意保存本人的加密照片和面部特征，仅用于本人身份核验，可在个人中心删除。请只在自己的设备上登记。</el-checkbox
    ><Camera v-if="consent && show" :busy="busy" @capture="save"
  /></el-dialog>
</template>

<style scoped>
.photo-consent{height:auto;align-items:flex-start;white-space:normal;margin:10px 0 18px}
.photo-consent :deep(.el-checkbox__label){line-height:1.65;white-space:normal}
.photo-consent :deep(.el-checkbox__input){margin-top:4px}
.activity-summary{display:flex;align-items:stretch;flex-wrap:wrap;margin-top:18px;gap:12px}
.activity-summary button,.activity-summary div{flex:1 1 110px;padding:16px;border:1px solid var(--line);border-radius:14px;background:var(--surface);text-align:left;color:inherit}
.activity-summary button{cursor:pointer}.activity-summary button:hover{border-color:var(--el-color-primary)}
.activity-summary strong{font-size:26px;display:block;color:var(--el-color-primary);margin-bottom:6px}.activity-summary p{margin:3px 0;font-size:13px}

.account-page{max-width:1080px;margin:auto}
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
@media(max-width:850px){.profile-grid{grid-template-columns:1fr}.security :deep(.el-button){margin:4px 5px 4px 0}}
</style>

<style scoped>
.photo-consent{height:auto;align-items:flex-start;white-space:normal;margin:10px 0 18px}
.photo-consent :deep(.el-checkbox__label){line-height:1.65;white-space:normal}
.photo-consent :deep(.el-checkbox__input){margin-top:4px}
.identity+.seat-invite{margin-top:14px}
.pref-fold{border-top:1px solid var(--line);margin-top:12px;padding:14px 0}
.pref-fold summary{cursor:pointer;font-size:15px;font-weight:600}
.activity-summary button:hover{border-color:var(--el-color-primary)}
</style>
