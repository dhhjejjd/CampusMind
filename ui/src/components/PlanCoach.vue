<script setup lang="ts">
import {computed,ref,watch} from 'vue'
import type {Stop} from '../services/journey'
import type {EventRow} from '../services/store'
import {cue,muted,delayImpact,type Context,type Scenario} from '../services/planCoach'
import {shanghai} from '../services/places'

const props=defineProps<{
  rows:Stop[]; picks:EventRow[]; context:Context; quiet:boolean; locked:number[]
  disabled:boolean; saved:boolean; stale:boolean; interest:string
}>()
const emit=defineEmits<{skip:[id:number]; pause:[]; preferences:[]; refresh:[]; reminder:[]}>()
const selected=ref(0),minutes=ref(30),panel=ref<HTMLDetailsElement>()
const signature=computed(()=>JSON.stringify(props.rows.map(e=>[e.id,e.place,e.starts,e.ends,e.fixed])))
watch(signature,()=>{
  selected.value=props.picks[0]?.id??0
  if(panel.value)panel.value.open=false
},{immediate:true,flush:'sync'})
const impact=computed(()=>delayImpact(props.rows,selected.value,minutes.value,props.context))
const note=computed(()=>muted(props.context.now,props.quiet)||props.stale?'':cue(props.picks,props.context.now))
function show(v:Scenario){
  const event=props.picks[v.index]
  if(!event||!panel.value||props.disabled||props.stale)return false
  selected.value=event.id
  minutes.value=v.minutes
  panel.value.open=true
  panel.value.scrollIntoView({block:'nearest'})
  return true
}
function margin(v?:number){
  return v==null?'未计入':v<0?'缺 '+(-v)+' 分钟':'余 '+v+' 分钟'
}
defineExpose({show})
</script>
<template>
<div class="goal275">
  <ol aria-label="行程进度">
    <li>✓ 查询场次</li>
    <li>{{stale?'需重新核对':'✓ 核对时间'}}</li>
    <li :aria-current="saved?undefined:'step'">{{saved?'✓ 已保存计划':picks.length?'待选定方案':'请调整条件'}}</li>
  </ol>
  <div class="tools275">
    <button :disabled="disabled" @click="emit('preferences')">{{interest?'优先'+interest:'推荐偏好'}}</button>
    <button :disabled="disabled" @click="emit('refresh')">重新核对</button>
    <button :disabled="disabled" @click="emit('reminder')">设置提醒</button>
    <button :disabled="disabled" @click="emit('pause')">暂停安排</button>
  </div>
  <p v-if="stale||note" role="status">{{stale?'数据需要重新核对。活动和票夹可能已变化。':note}}</p>
  <details v-if="picks.length&&!stale" ref="panel">
    <summary>如果活动晚结束，还赶得上吗？</summary>
    <div class="tools275">
      <select v-model="selected" aria-label="选择推演活动" :disabled="disabled">
        <option v-for="(e,i) in picks" :key="e.id" :value="e.id">第 {{i+1}} 场 · {{e.title}}</option>
      </select>
      <label>晚结束 <input aria-label="延长分钟" type="number" min="1" max="120" step="1" v-model.number="minutes" :disabled="disabled"> 分钟</label>
    </div>
    <div v-if="impact" aria-live="polite">
      <p>结束时间　{{shanghai(impact.original.ends)}} → {{shanghai(impact.later.ends)}}</p>
      <p v-if="impact.next">下一场「{{impact.next.title}}」{{impact.next.fixed?'· 已报名或预留':''}}<br>扣除步行及缓冲后　{{margin(impact.before)}} → {{margin(impact.after)}}</p>
      <strong>{{impact.issues.length?impact.issues.join('；'):'所列安排未发现新增冲突'}}</strong>
      <p>仅按当前方案推演，不改变时间或票据。未计算未导入的课表。</p>
      <button v-if="!locked.includes(selected)" :disabled="disabled" @click="emit('skip',selected)">改看不参加这场的方案</button>
      <small v-else>此场已锁定。解锁后可以换一场。</small>
    </div>
    <p v-else role="status">请输入 1 至 120 之间的整数分钟。</p>
  </details>
</div>
</template>
<style scoped>
.goal275{padding:12px 0;border-block:1px solid var(--line);margin:12px 0;overflow-wrap:anywhere;font-size:.93rem;line-height:1.6}
.goal275 ol,.tools275{list-style:none;display:flex;gap:6px 14px;flex-wrap:wrap;padding:0;margin:0;align-items:center}
.goal275 li[aria-current],.goal275 strong{color:var(--el-color-primary);font-weight:600}
.goal275 p{margin:6px 0}
.goal275 button,.goal275 select,.goal275 input,.goal275 summary{font:inherit;color:inherit;min-height:44px;max-width:100%;border:0;background:transparent;cursor:pointer;padding:0}
.goal275 button{color:var(--el-color-primary)}
.goal275 button:disabled{cursor:default;opacity:.55}
.goal275 summary{line-height:1.5;padding:10px 0;font-weight:600}
.goal275 select,.goal275 input{background:var(--el-bg-color);border:1px solid var(--line);padding:5px 8px;border-radius:8px}
.goal275 input{width:78px}
.goal275 label{white-space:nowrap}
</style>
