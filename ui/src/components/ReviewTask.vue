<script setup lang="ts">
import {computed,ref,onBeforeUnmount,onDeactivated,watch} from 'vue'
import {useRoute} from 'vue-router'
import {http,form} from '../services/http'
import {useCampus,type EventRow} from '../services/store'
const s=useCampus(),route=useRoute()
type Recent={id:number,checked_revision:number,expires:number}
const recent=ref<Recent[]>([]),historyError=ref(''),expanded=ref(false)
const records=computed(()=>recent.value.flatMap(record=>{
 const e=s.catalog.find(e=>e.id===record.id&&(s.role==='admin'||e.owner===s.user))
 return e?[{record,e}]:[]
}))
const time=ref(0)
let poll=0
const eligible=(e:EventRow)=>club.value?e.owner===s.user&&['draft','rejected'].includes(e.phase):e.phase==='pending'
function urgency(e:EventRow){
 if(!eligible(e))return ''
 const left=e.deadline-time.value
 if(left<=0)return '报名已截止'
 if(left<=86400)return '距报名截止 '+Math.ceil(left/60)+' 分钟'
 return ''
}
async function forget(record:Recent){
 if(busy.value)return
 const n=++seq
 busy.value=true
 try{
  await http.post('/api/auth/forgetReview',form({id:record.id,expires:record.expires,revision:record.checked_revision}))
  if(n===seq)recent.value=recent.value.filter(v=>v.id!==record.id)
 }catch{if(n===seq)historyError.value='移除未确认，请刷新进度。'}
 finally{if(n===seq)busy.value=false}
}
async function sync(n:number){
 const read=http.get<Recent[]>('/api/auth/reviewHistory').catch(()=>null)
 await s.load(true)
 const data=await read
 if(n!==seq)return
 time.value=Math.floor((s.synced+performance.now())/1000)
 recent.value=data?.data||[]
 historyError.value=data?'':'跨端记录暂不可用，可从申请列表重新选择。'
 synced.value=true;error.value=''
}
async function update(){
 if(!visible.value||busy.value||item.value||document.hidden)return
 const n=++seq
 try{await sync(n)}catch{if(n===seq)historyError.value='同步中断，当前显示上次记录。'}
}
const phases:Record<string,string>={draft:'待送审',rejected:'已退回',pending:'待审核',live:'已发布',cancelled:'已取消',ended:'已结束'}
const club=computed(()=>s.role==='club')
const action=computed(()=>club.value?'submit':'approve')
const label=computed(()=>club.value?'提交审核':'批准发布')
const synced=ref(false),visible=ref(false),busy=ref(false),search=ref(''),error=ref(''),item=ref<EventRow>(),outcome=ref(''),remaining=ref(0)
const choices=computed(()=>s.catalog.filter(e=>eligible(e)&&
 (!search.value||e.title.includes(search.value)||'#'+e.id===search.value)).sort((a,b)=>Number(a.deadline<=time.value)-Number(b.deadline<=time.value)||a.deadline-b.deadline))
const stamp=(n:number)=>new Date(n*1000).toLocaleString('zh-CN',{timeZone:'Asia/Shanghai',hour12:false})
let code='',timer=0,seq=0
function dispose(){
 clearInterval(timer)
 const intent=code
 code=''
 if(intent)void http.post('/api/auth/discardReview',form({intent})).catch(()=>{})
}
function close(){clearInterval(poll);seq++;dispose();visible.value=false;busy.value=false;item.value=undefined}
onDeactivated(close)
onBeforeUnmount(close)
watch(()=>route.fullPath,close)
async function open(query=''){
 if(busy.value)return
 dispose()
 const n=++seq
 item.value=undefined;search.value=query;error.value='';outcome.value='';visible.value=true;busy.value=true
 synced.value=false
 clearInterval(poll);expanded.value=false
 poll=window.setInterval(update,30000)
 try{await sync(n)}catch{if(n===seq)error.value='列表未同步，请关闭后重试。'}
 finally{if(n===seq)busy.value=false}
}
function accept(text:string){
 const match=text.match(club.value?/^(?:请)?(?:帮我|我要)?(?:提交审核|提交活动申请|送审|提交草稿)(?:[：: ]*(《[^》]+》|#\d+))?[。！!]*$/:/^(?:请)?(?:帮我|我要)?(?:批准发布|审核活动|审批活动)(?:[：: ]*(《[^》]+》|#\d+))?[。！!]*$/)
 if(!match)return false
 void open((match[1]||'').replace(/[《》]/g,''));return true
}
function follow(plan:{action:string,target:string}){
 if(plan.action!==action.value||typeof plan.target!=='string')return
 void open(plan.target)
}
defineExpose({accept,follow})
async function preview(e:EventRow){
 if(busy.value)return
 const n=++seq,start=performance.now()
 busy.value=true;error.value=''
 try{
  const {data}=await http.post('/api/auth/prepareReview',form({action:action.value,id:e.id,revision:e.revision}))
  if(n!==seq){void http.post('/api/auth/discardReview',form({intent:data.code})).catch(()=>{});return}
  item.value=data.event;code=data.code
  const tick=()=>{remaining.value=Math.max(0,Math.floor(data.expires-data.issued-(performance.now()-start)/1000));if(!remaining.value)dispose()}
  timer=window.setInterval(tick,500);tick()
 }catch{if(n===seq)error.value='未生成确认单，请核对权限、时间和场地占用后再试。'}
 finally{if(n===seq)busy.value=false}
}
async function commit(){
 if(!item.value||busy.value||!code||remaining.value<=0)return
 const n=++seq,e=item.value,intent=code
 busy.value=true;code='';clearInterval(timer)
 let ok=false
 try{await http.post('/api/'+action.value,form({id:e.id,revision:e.revision,intent}));ok=true}catch{}
 try{
  await s.load(true)
  if(n!==seq)return
  const current=s.catalog.find(v=>v.id===e.id)
  const verified=current?.phase===(club.value?'pending':'live')&&Number(current.revision)===Number(e.revision)+1
  outcome.value=verified?(club.value?'已核对 · 等待校方审核':'已核对 · 活动已发布'):ok?'已提交，最新状态请查看详情':'未确认成功，请先查看最新状态'
 }catch{if(n===seq)outcome.value=ok?'已提交，请稍后核对状态':'结果待确认，请先查看详情'}
 finally{if(n===seq)busy.value=false}
}
</script>
<template>
<el-button type="primary" plain @click="open()">{{club?'草稿送审':'审核活动'}}</el-button>
<el-dialog v-model="visible" append-to-body width="min(490px,94vw)" :title="label" :close-on-click-modal="false" :show-close="!busy" :close-on-press-escape="!busy" @close="close">
<section class="review-task" v-loading="busy">
 <ol class="steps" aria-label="办理进度">
  <li v-for="(step,i) in ['选择申请','核对确认','查看结果']" :key="step" :aria-current="(outcome?2:item?1:0)===i?'step':undefined">{{i+1}} {{step}}</li>
 </ol>
 <template v-if="!item">
 <div v-if="synced" class="sync-row">
  <span>近 7 天 · {{records.length}} 份核对记录</span>
  <el-button link type="primary" @click="update">刷新进度</el-button>
 </div>
 <p v-if="historyError" role="alert">{{historyError}}</p>
 <div v-if="synced&&records.length" class="recent-list">
 <div v-for="{record,e} in records.slice(0,expanded?30:1)" :key="e.id" class="resume">
  <strong>{{phases[e.phase]||'查看详情'}} · {{e.title}}</strong>
  <div v-if="record.checked_revision!==e.revision">核对后申请已更新，请以最新详情为准。</div>
  <div v-if="urgency(e)">{{urgency(e)}}</div>
  <el-button link type="primary" @click="search='#'+e.id" v-if="eligible(e)">定位申请</el-button>
  <RouterLink :to="'/events?id='+e.id" @click="close">查看详情</RouterLink>
  <el-button link @click="forget(record)">移除记录</el-button>
 </div>
 <el-button link v-if="records.length>1" @click="expanded=!expanded">{{expanded?'收起':'查看其余 '+(records.length-1)+' 份'}}</el-button>
 </div>
 <p>选择一份申请，核对后由你确认。此操作无需发送到云端。</p>
 <el-input v-model="search" clearable placeholder="活动名称或 #编号"/>
 <p v-if="error" role="alert">{{error}}</p>
 <div class="task-options">
 <button v-for="e in synced?choices:[]" :key="e.id" :disabled="busy" @click="preview(e)">
 <strong>{{e.title}}</strong><span v-if="urgency(e)">{{urgency(e)}}</span><span>#{{e.id}} · {{e.place}} · {{stamp(e.starts)}}</span>
 </button>
 <p v-if="!choices.length&&!busy&&!error">暂无匹配申请。</p>
 </div>
 </template>
 <template v-else>
 <h3>{{item.title}}</h3>
 <p>#{{item.id}} · {{item.place}} · {{item.capacity}} 人</p>
 <p>活动时间（北京时间）<br>{{stamp(item.starts)}} 至 {{stamp(item.ends)}}</p>
 <p>报名截止 · {{stamp(item.deadline)}}</p>
 <p v-if="!outcome">7 天内可在其他设备继续，须重新核对后确认。</p>
 <p v-if="outcome" role="status">{{outcome}}</p>
 <template v-else>
 <p>{{club?'提交后进入校方待审列表，尚不会对外发布。':'批准后活动将公开，学生可在报名期内报名。'}}</p>
 <p>{{remaining?'确认单剩余 '+remaining+' 秒':'确认单已过期，请重新核对'}}</p>
 <el-button :disabled="busy" @click="open()">重新选择</el-button>
 <el-button type="primary" :disabled="busy||!remaining" @click="commit">确认{{label}}</el-button>
 </template>
 <p><RouterLink :to="'/events?id='+item.id" @click="close">查看申请详情 →</RouterLink></p>
 </template>
</section>
</el-dialog>
</template>
<style scoped>
.steps{display:flex;gap:6px;padding:0;list-style:none;margin:0 0 14px}
.steps li{flex:1;padding:6px 0;border-bottom:2px solid var(--el-border-color);font-size:13px;text-align:center}
.steps [aria-current]{border-color:var(--el-color-primary);color:var(--el-color-primary);font-weight:600}
.sync-row{display:flex;justify-content:space-between;align-items:center;margin-block:8px}.recent-list{max-height:24vh;overflow:auto}.resume{margin-bottom:5px;padding:12px;background:var(--el-fill-color-light);border-radius:10px}
.resume a{margin:0 10px}
.review-task{max-height:66vh;overflow:auto;line-height:1.65;overflow-wrap:anywhere}
.task-options{max-height:43vh;overflow:auto;margin-top:10px}
.task-options button{display:grid;text-align:left;width:100%;gap:5px;padding:14px;background:var(--el-fill-color-light);border:1px solid transparent;border-radius:10px;color:inherit;margin-bottom:8px;cursor:pointer}
.task-options button:hover,.task-options button:focus-visible{border-color:var(--el-color-primary)}
.task-options strong{font-size:16px;color:var(--el-text-color-primary)}
.review-task a{color:var(--el-color-primary)}
</style>
