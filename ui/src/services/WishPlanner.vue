<script setup lang="ts">
import {computed,ref,watch} from 'vue'
import {RefreshCw, Check, CalendarRange} from 'lucide-vue-next'
import {useCampus} from '../store'
import {roundRange} from '../rounds'
type Plan={unique:number;singleA:number;singleB:number;preferred:1|2;acrossA:number;acrossB:number
 gain:number;reason:'split'|'overlap'|'quorum'|'no_gain';snapshot:string;flexible:number;yesA:number;yesB:number}
type Wish={id:string;title:string;slot_a:number;slot_b:number;serverNow:number;minimum_count:number;maximum_count:number;splitPlan:Plan}
const props=defineProps<{wish:Wish;busy:boolean;now:number}>()
const emit=defineEmits<{refresh:[];save:[action:'split'|'draft',fields:Record<string,string|number>]}>()
const s=useCampus(),place=ref(''),dialog=ref(false),mode=ref<1|2|3>(1)
const p=computed(()=>props.wish.splitPlan)
const both=computed(()=>p.value.reason==='split'&&props.now<Math.min(props.wish.slot_a,props.wish.slot_b))
const slots=computed(()=>[props.wish.slot_a,props.wish.slot_b].map((at,i)=>({
 name:i===0?'A':'B',time:roundRange(at,at+3600),start:at,past:at<=props.now,
 yes:i===0?p.value.yesA:p.value.yesB,capacity:i===0?p.value.acrossA:p.value.acrossB
})))
const selected=computed(()=>slots.value.filter((_,i)=>mode.value===3||mode.value===i+1))
const seats=computed(()=>both.value&&mode.value===3?Math.max(p.value.acrossA,p.value.acrossB):props.wish.maximum_count)
const venues=computed(()=>s.venues.filter(v=>(!v.availability||v.availability==='open')&&(v.seats==null||v.seats>=seats.value)))
const valid=computed(()=>!props.busy&&selected.value.every(row=>!row.past)&&(mode.value!==3||both.value)&&venues.value.some(v=>v.name===place.value))
const headline=computed(()=>{
 if(slots.value.every(r=>r.past))return '两个候选时段均已开始'
 if(slots.value.some(r=>r.past))return '只剩一个未来时段'
 if(both.value)return '分开办，预计多容纳 '+p.value.gain+' 人'
 if(Math.max(p.value.singleA,p.value.singleB)<props.wish.minimum_count)return '先等更多同学表态'
 return p.value.singleA===p.value.singleB?'任选一场，预计覆盖人数相同':'优先考虑 '+(p.value.preferred===1?'A':'B')+' 时段'
})
const detail=computed(()=>{
 if(slots.value.some(r=>r.past))return '已开始的时段不能创建草稿。'
 if(both.value)return '一人只计一次。建议 A 场 '+p.value.acrossA+' 人，B 场 '+p.value.acrossB+' 人。'
 if(p.value.reason==='overlap')return '两场各需一小时，时段重叠，无法在同一场地连开。'
 if(p.value.reason==='no_gain')return '多开一场不能让更多人参加。'
 const gap=Math.max(props.wish.minimum_count-p.value.singleA,0)+Math.max(props.wish.minimum_count-p.value.singleB,0)
 return '两场各需至少 '+props.wish.minimum_count+' 人。还差至少 '+Math.max(gap,2*props.wish.minimum_count-p.value.unique)+' 位能匹配时段的同学。'
})
watch(()=>props.wish,()=>{
 dialog.value=false
 mode.value=both.value?3:slots.value[0].past?2:slots.value[1].past?1:p.value.preferred
},{immediate:true})
watch(()=>slots.value.map(s=>s.past).join(),()=>{
 dialog.value=false
 mode.value=slots.value[0].past?2:1
})
watch(venues,rows=>{if(!rows.some(row=>row.name===place.value))place.value=''})
function submit(){
 if(!valid.value)return
 dialog.value=false
 if(mode.value===3)emit('save','split',{place:place.value,snapshot:p.value.snapshot})
 else{
  const start=selected.value[0].start
  emit('save','draft',{title:props.wish.title,place:place.value,starts:start,ends:start+3600,deadline:start,capacity:props.wish.maximum_count})
 }
}
</script>
<template>
<section class="wish-split" aria-label="共学拼场">
  <header><b><CalendarRange :size="18"/>共学拼场</b><button type="button" @click="emit('refresh')" :disabled="busy"><RefreshCw :size="14"/>更新票数</button></header>
  <h3>{{headline}}</h3>
  <p>共 {{p.unique}} 人明确可以参加，其中 {{p.flexible}} 人两个时段都可以。待定票不计入。</p>
  <div class="choices">
   <label v-for="(row,i) in slots" :key="row.name" :class="{selected:mode===i+1}">
    <input type="radio" v-model="mode" :value="i+1" :disabled="row.past||busy">
    <span><b>{{row.name}} · {{row.yes}} 人可以</b><small>{{row.time}}</small></span>
   </label>
  </div>
  <label v-if="both" class="pair" :class="{selected:mode===3}">
    <input type="radio" v-model="mode" :value="3" :disabled="busy">
    <span><b>两场都办 · 预计覆盖 {{p.acrossA+p.acrossB}} 人</b><small>单场最多 {{Math.max(p.singleA,p.singleB)}} 人</small></span>
    <Check v-if="mode===3" :size="18"/>
  </label>
  <p>{{detail}}</p>
  <template v-if="!slots.every(row=>row.past)">
   <div class="assemble">
    <select aria-label="拼场场地" :disabled="busy" v-model="place">
     <option value="">{{venues.length?'选择场地':'暂无容量合适的场馆'}}</option>
     <option v-for="v in venues" :key="v.name" :value="v.name">{{v.name}}</option>
    </select>
    <el-button type="primary" :disabled="!valid" @click="dialog=true">{{mode===3?'核对两场草稿':'核对单场草稿'}}</el-button>
   </div>
   <small>北京时间 · 按当前意向估算。创建后结束投票，发布后仍需本人报名。</small>
  </template>
  <el-dialog v-model="dialog" title="核对活动草稿" width="min(440px,94vw)" append-to-body destroy-on-close>
   <b>{{wish.title}} · {{place}}</b>
   <p v-for="row in selected" :key="row.name">{{row.name}} 场 · {{row.time}} · {{mode===3?row.capacity:wish.maximum_count}} 人</p>
   <p>场地会在提交时再次核对。创建草稿将结束投票，不会直接发布活动、锁定场馆或替同学报名。</p>
   <template #footer><el-button @click="dialog=false">返回修改</el-button><el-button type="primary" :disabled="!valid" @click="submit">{{mode===3?'确认创建两场':'确认创建一场'}}</el-button></template>
  </el-dialog>
</section>
</template>
<style scoped>
.wish-split{padding:16px 20px 20px;margin:16px 0;border:1px solid var(--line);border-radius:16px;background:color-mix(in srgb,var(--el-color-primary) 4%,var(--surface));font-size:15px;line-height:1.6}
.wish-split header b,.wish-split header button,.assemble{display:flex;gap:7px;align-items:center}
.wish-split header b{color:var(--el-color-primary)}
.wish-split h3{font-size:20px;margin:8px 0 4px}.wish-split p{margin:6px 0 14px}
.wish-split small{display:block;color:var(--muted);font-size:13px;line-height:1.6}
.choices{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(265px,100%),1fr));gap:10px}
.wish-split label{background:var(--surface);padding:12px;display:flex;align-items:center;gap:11px;cursor:pointer;margin:0;border:1px solid var(--line);border-radius:11px}
.wish-split label input[type=radio]{margin:0;width:16px;height:16px;flex:none;accent-color:var(--el-color-primary)}
.wish-split label.selected{border-color:var(--el-color-primary);box-shadow:inset 0 0 0 1px var(--el-color-primary)}
.wish-split label.pair{margin:10px 0}.pair svg{margin-left:auto;color:var(--el-color-primary)}
.assemble{flex-wrap:wrap;margin:12px 0 6px}.assemble select{flex:1 1 170px}.assemble .el-button{height:44px;margin:0}
@media(max-width:520px){.wish-split{padding:12px}.assemble .el-button{width:100%}.wish-split h3{font-size:18px}}
</style>
