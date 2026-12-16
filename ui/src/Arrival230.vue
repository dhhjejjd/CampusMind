<script setup lang="ts">
import {computed,ref,shallowRef,onActivated,onDeactivated,onMounted,onUnmounted} from 'vue'
import {restoreCalendar} from './calendarMemory'
import {arrival} from './arrival230'
import {dueAt} from './today180'
import type {Distance} from './journey'
import {preferences} from './preferences'
import {useCampus} from './store'
const s=useCampus()
const props=defineProps<{event:{starts:number;ends:number;place:string};now:number;meters?:Distance;gap:number}>()
const speed=ref(1.2),opened=ref(false),slots=shallowRef<ReturnType<typeof restoreCalendar>>(null)
function sync(){
 slots.value=s.role==='student'&&!sessionStorage.getItem('zx-grant')?restoreCalendar(s.user):null
 if(!slots.value)opened.value=false
}
function start(){sync();window.addEventListener('zx-calendar-update',sync)}
function stop(){window.removeEventListener('zx-calendar-update',sync);slots.value=null;opened.value=false}
onMounted(start);onActivated(start);onDeactivated(stop);onUnmounted(stop)
const result=computed(()=>arrival(props.event,slots.value??[],props.meters,speed.value,props.gap,props.now))
</script>
<template>
 <aside v-if="slots?.length&&result.type!=='none'" class="check230">
  <button type="button" :aria-expanded="opened" @click="opened=!opened">
   <b>{{!preferences(s.user).quiet&&result.type==='overlap'?'和个人日历有冲突':'从上一段安排赶得上吗？'}}</b>
   <span>{{opened?'收起':'核对时间'}}</span>
  </button>
  <template v-if="opened">
   <p v-if="result.type==='overlap'">忙碌时段 {{dueAt(result.slot.starts)}} 至 {{dueAt(result.slot.ends)}} 与本场重叠。请核实是否重复导入。</p>
   <p v-else-if="result.type==='unknown'">没有明确的起点或可用路线，暂时无法计算步行时间。</p>
   <template v-else>
    <p>从{{result.from}}去{{event.place}}，预计步行 {{result.walk}} 分钟，另留 {{gap}} 分钟。建议 {{dueAt(result.leave)}} 前出发。</p>
    <p><strong>{{result.margin<0?'时间不足，至少差 '+(-result.margin)+' 分钟':result.margin===0?'刚好赶上，没有额外余量':'还有 '+result.margin+' 分钟余量'}}</strong></p>
    <label>步行速度 <select v-model.number="speed"><option :value="0.8">慢行 · 0.8 米/秒</option><option :value="1.2">平常 · 1.2 米/秒</option><option :value="1.4">快步 · 1.4 米/秒</option></select></label>
    <router-link :to="{path:'/map',query:{venue:event.place}}">查看目的地</router-link>
   </template>
   <small>只核对此标签页保留的忙碌时段。路线为估算，未使用实时定位。</small>
  </template>
 </aside>
</template>
<style scoped>
.check230{background:var(--soft);padding:0 14px;margin:4px 0 12px;border-radius:12px;color:var(--ink)}
button{display:flex;justify-content:space-between;gap:10px;align-items:center;width:100%;color:inherit;background:none;border:0;text-align:left;cursor:pointer;padding:8px 0;font:inherit;min-height:46px}
a,span{color:var(--el-color-primary);white-space:nowrap}
a,select{display:inline-flex;align-items:center;min-height:44px;margin-right:10px}
select{font:inherit;background:var(--surface);color:var(--ink);border:1px solid var(--line);border-radius:8px}
small{display:block;padding:8px 0 14px;color:var(--muted)}
</style>