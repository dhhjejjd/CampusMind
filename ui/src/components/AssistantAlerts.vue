<script setup lang="ts">
import {ref,watch} from 'vue'
import {ElMessage} from 'element-plus'
import {http,form} from '../services/http'
import {themes,shanghai} from '../services/places'
import {useCampus} from '../services/store'
const emit=defineEmits<{saved:[draft:string]}>()
let original=''
const s=useCampus(),visible=ref(false),busy=ref(false),error=ref(''),hint=ref('')
const defaults=()=>({lead_min:0,topic:'',week_day:0,at_hour:8,quiet:1,paused:0,revision:0})
const rule=ref(defaults()),recent=ref<any[]>([])
let generation=0
watch(()=>s.user,()=>{generation++;visible.value=false;busy.value=false;rule.value=defaults();recent.value=[]})
async function open(input=''){
 if(busy.value)return
 const id=++generation
 visible.value=true;busy.value=true;error.value='';hint.value='';recent.value=[]
 try{
  const {data}=await http.get('/alerts.jsp')
  if(id!==generation)return
  rule.value={...defaults(),...data.settings}
  recent.value=data.recent
  original=input
  if(input){
   const topic=themes.find(v=>input.includes(v))
   const lead=input.match(/提前(15|30|60|120)分钟|开始前(15|30|60|120)分钟|半小时/)
   if(lead)rule.value.lead_min=Number(lead[1]||lead[2]||30)
   if(topic)rule.value.topic=topic
   const weekly=input.match(/每周([一二三四五六日天])(?:上午|早上)?(\d{1,2})?/)
   if(weekly){rule.value.week_day=Math.min(7,'一二三四五六日天'.indexOf(weekly[1])+1);rule.value.at_hour=Number(weekly[2])>=8&&Number(weekly[2])<=21?Number(weekly[2]):8}
   hint.value='请核对下方规则，保存后生效。'
  }
 }catch{if(id===generation)error.value='提醒暂不可用，请重新打开。'}
 finally{if(id===generation)busy.value=false}
}
async function save(){
 if(busy.value||error.value)return
 const id=generation
 busy.value=true
 try{
  const {lead_min,topic,week_day,at_hour,quiet,paused,revision}=rule.value
  await http.post('/alerts.jsp',form({lead_min,topic,week_day,at_hour,quiet,paused,revision}))
  if(id===generation){emit('saved',original);ElMessage.success('提醒设置已保存');visible.value=false}
 }catch{if(id===generation)error.value='未能确认保存，请重新打开核对最新设置。'}
 finally{if(id===generation)busy.value=false}
}
defineExpose({open})
</script>
<template>
<el-button @click="open()">自动提醒</el-button>
<el-drawer v-model="visible" title="自动提醒" size="min(450px,96vw)">
 <p v-if="error" role="alert">{{error}}</p>
 <div v-else-if="busy">正在同步提醒…</div>
 <div v-else class="alerts">
  <p>保存到账号，按北京时间发送到站内消息。关闭页面后仍会运行。</p>
  <b v-if="hint">{{hint}}</b>
  <label>活动开始前<select v-model.number="rule.lead_min" aria-label="行前提醒"><option :value="0">关闭</option><option v-for="n in [15,30,60,120]" :key="n" :value="n">提前 {{n}} 分钟</option></select></label>
  <label>主题订阅<select v-model="rule.topic" aria-label="主题订阅"><option value="">关闭</option><option v-for="v in themes" :key="v">{{v}}</option></select></label>
  <small>包含当前及新开放报名的匹配活动，每场一次。已报名、满员或与已确认行程冲突的活动会跳过。</small>
  <label>每周推荐<select v-model.number="rule.week_day" aria-label="每周推荐"><option :value="0">关闭</option><option v-for="(day,i) in '一二三四五六日'" :key="day" :value="i+1">周{{day}}</option></select></label>
  <label v-if="rule.week_day">推荐时间<select v-model.number="rule.at_hour" aria-label="推荐时间"><option v-for="n in 14" :key="n" :value="n+7">{{n+7}}:00</option></select></label>
  <small>每周最多一场，优先订阅主题。未来七天无合适场次时不发送。</small>
  <label>夜间静默 22:00–08:00<input type="checkbox" v-model="rule.quiet" :true-value="1" :false-value="0"></label>
  <label>暂停以上提醒<input type="checkbox" v-model="rule.paused" :true-value="1" :false-value="0"></label>
  <small>候补邀请和变更通知仍由票务系统发送，不受以上设置影响。</small>
  <el-button type="primary" @click="save">保存提醒设置</el-button>
  <strong>最近投递</strong>
  <small v-if="!recent.length">还没有投递记录</small>
  <div v-for="item in recent" :key="item.delivery_key">{{shanghai(item.sent_at)}} · {{Number(item.reasons)>1?'主题订阅与每周推荐':item.delivery_key.startsWith('topic:')?'主题订阅':item.delivery_key.startsWith('week:')?'每周推荐':'行前提醒'}} · {{item.title}}</div>
 </div>
</el-drawer>
</template>
<style scoped>
.alerts{display:grid;gap:16px;line-height:1.6}
.alerts label{display:flex;align-items:center;justify-content:space-between;gap:10px;font-weight:600}
.alerts select{padding:8px 12px;color:inherit;background:var(--el-bg-color);border:1px solid var(--line);border-radius:9px;font:inherit}
.alerts input{width:20px;height:20px;accent-color:var(--el-color-primary)}
.alerts small,.alerts p{color:var(--muted);margin:0;font-size:14px}
</style>
