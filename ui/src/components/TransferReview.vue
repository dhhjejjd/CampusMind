<script setup lang="ts">
import {computed} from 'vue'
import {ArrowRight,Footprints} from 'lucide-vue-next'
import {duration,legs,compareRows,type BlockedSegment} from '../services/transfers'
import type {Distance,Stop} from '../services/journey'
const p=defineProps<{rows:Stop[],before:Stop[],distance:Distance,gap:number,blocked?:BlockedSegment}>()
defineEmits<{simulate:[from:string,to:string],restore:[]}>()
const steps=computed(()=>legs(p.blocked?p.before:p.rows,p.distance,p.gap))
const diff=computed(()=>compareRows(p.before,p.rows))
</script>
<template>
 <section v-if="steps.length||blocked" class="transfer" aria-label="转场核算">
  <header><Footprints :size="17"/><strong>{{blocked?'原路线 · 断路模拟':'能赶上下一场吗？'}}</strong>
   <button v-if="blocked" type="button" @click="$emit('restore')">恢复路网</button></header>
  <p v-if="blocked" role="status">模拟「{{blocked.label}}」最短路中段关闭，仅影响本次试算。未发布路况，也未修改计划。</p>
  <div v-for="leg in steps" :key="leg.to.id" class="leg">
   <div class="places"><span>{{leg.from.place}}</span><ArrowRight :size="14"/><span>{{leg.to.place}}</span>
    <b v-if="leg.reset">次日重新出发</b>
    <b v-else-if="leg.span<0" class="warn">时间重叠 {{duration(-leg.span)}}</b>
    <b v-else-if="leg.slack==null" class="warn">无已核实路径</b>
    <b v-else :class="{warn:leg.slack<300}">{{leg.slack<0?'还差':'余量'}} {{duration(leg.slack)}}</b>
   </div>
   <span v-if="!leg.reset&&leg.seconds!=null">间隔 {{duration(leg.span)}} · 步行约 {{leg.meters}} 米 / {{duration(leg.seconds)}} · 缓冲 {{gap}} 分钟</span>
   <button v-if="!blocked&&leg.meters" type="button" @click="$emit('simulate',leg.from.place,leg.to.place)">模拟路段关闭</button>
  </div>
  <div v-if="blocked" aria-live="polite">
   <strong v-if="!rows.length">暂时无解。请核对锁定场次或恢复路网。</strong>
   <template v-else>
    <p v-if="diff.lost.length">原建议不再包含 {{diff.lost.map(e=>e.title).join('、')}}</p>
    <p v-if="diff.added.length">改选 {{diff.added.map(e=>e.title).join('、')}}</p>
    <p v-if="!diff.lost.length&&!diff.added.length">现有选择仍可衔接，保持原场次。</p>
   </template>
  </div>
 </section>
</template>
<style scoped>
.transfer{margin:14px 0;padding:14px 16px;border:1px solid var(--line);border-radius:14px;background:var(--surface);font-size:13px;line-height:1.65;overflow-wrap:anywhere}
header,.places{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
header{font-size:15px}
.leg{border-top:1px solid var(--line);margin-top:9px;padding-top:9px}
.leg>span{color:var(--muted)}
b,header button{margin-left:auto;color:var(--el-color-primary)}
b.warn{color:var(--el-color-warning-dark-2)}
button{font:inherit;background:none;border:0;cursor:pointer;text-decoration:underline;text-underline-offset:3px;color:var(--el-color-primary);padding:4px 6px}
</style>