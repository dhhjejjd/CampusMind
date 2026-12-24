<script setup lang="ts">
import { displayCopy } from "./campusProfile"
import {computed,ref,watch,onActivated} from 'vue'
import {useRouter} from 'vue-router'
import {useCampus} from './store'
import RoadPlans from './RoadPlans.vue'
import {plan} from './itinerary'
import {shanghai,themes,topic} from './places'
const p=defineProps<{now:number;day:number|null}>()
const s=useCampus(),router=useRouter(),gap=ref(15),interest=ref(''),skip=ref<number[]>([])
import {preferences,persist} from './preferences'
const prefs=preferences(s.user)
watch(()=>[prefs.interest,prefs.paused,prefs.gap],()=>{interest.value=prefs.paused?'':prefs.interest;gap.value=prefs.paused?15:prefs.gap})
const key=()=> 'zx:interest:'+s.user
watch(()=>s.user,()=>{skip.value=[];interest.value='';try{const v=localStorage.getItem(key());if(v&&themes.includes(v))interest.value=v}catch{}},{immediate:true})
onActivated(()=>{interest.value=prefs.paused?'':prefs.interest;gap.value=prefs.paused?15:prefs.gap})
function save(){try{if(!prefs.paused){prefs.interest=interest.value;persist(s.user)}}catch{}}
watch([interest,gap,()=>p.day],()=>skip.value=[])
const list=computed(()=>plan(s.events,s.tickets,p.now,p.day,gap.value,interest.value,skip.value))
</script>
<template>
<details class="itinerary">
 <summary>帮我排行程 <span>{{day===null?'未来七天':'所选日期'}} · {{list.length}} 场建议</span></summary>
 <RoadPlans :day="day" :now="now"/>
 <h4>按固定间隔推荐</h4>
 <div class="prefs">
 <label>优先兴趣<select v-model="interest" @change="save"><option value="">不限主题</option><option v-for="v in themes" :key="v">{{v}}</option></select></label>
 <label>跨场馆间隔<select v-model.number="gap"><option v-for="n in [0,15,30,60]" :key="n" :value="n">{{n}} 分钟</option></select></label>
 </div>
 <p>已避开已报名、有效预留和建议之间的时间冲突。间隔为预留时间，未计算实际路程。可在个人中心管理偏好同步。</p>
 <article v-for="(e, idx) in list" :key="e.id">
 <time>{{shanghai(e.starts)}} — {{shanghai(e.ends)}}</time>
 <strong>{{ displayCopy(e.title) }}</strong>
 <span>{{ displayCopy(e.place) }} · {{interest===themes[topic(e.title)]?'符合兴趣 · ':''}}余 {{e.capacity-e.booked-Number(e.offered||0)}} 席</span>
 <div><el-button link type="primary" @click="router.push('/events?id='+e.id)">查看详情</el-button>
 <el-button link type="primary" @click="router.push('/chat?event='+e.id)">问小知</el-button>
 <el-button v-if="e.place" link type="primary" @click="router.push({path:'/map',query:{view:'3d',venue:e.place,from:idx>0&&list[idx-1].place&&list[idx-1].place!==e.place?list[idx-1].place:'北门',dest:e.place,tour:'1'}})">3D 路线</el-button>
 <el-button link @click="skip.push(e.id)">换掉这场</el-button></div>
 </article>
 <p v-if="!list.length">暂无满足条件的可报名活动。可切换日期或调整间隔。</p>
 <el-button v-if="skip.length" link @click="skip=[]">恢复已排除的活动</el-button>
 </details>
</template>
<style scoped>
.itinerary{border:1px solid var(--line);border-radius:14px;margin:14px 0;padding:12px 14px;background:var(--surface)}
summary{cursor:pointer;font-weight:600;line-height:1.8}
summary span,article span,p{font-weight:400;font-size:13px;color:var(--muted);line-height:1.6}
summary span{margin-left:8px;display:inline-block}
.prefs{display:grid;grid-template-columns:1fr 1fr;gap:10px;margin-top:12px}
label{display:grid;gap:6px;font-size:13px}
select{border:1px solid var(--line);background:var(--surface);color:inherit;padding:8px;border-radius:8px;min-width:0;width:100%}
article{display:grid;gap:6px;border-top:1px solid var(--line);padding:14px 0 6px;overflow-wrap:anywhere}
time{color:var(--el-color-primary);font-size:13px}
article .el-button{min-height:36px;margin:0 10px 0 0}
</style>
