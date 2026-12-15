<script setup lang="ts">
import {computed} from 'vue'
const props=defineProps<{role:string,snapshot?:Record<string,string|number>}>()
const targets:Record<string,[string,string,Record<string,string>]> = {
 club:['查看我的申请','/events?tasks=1&from=assistant',{'草稿':'draft','待审核':'pending','退回修改':'rejected'}],
 admin:['进入审批中心','/events?tasks=1&from=assistant',{'待审核':'pending'}],
 gate:['进入现场核验','/events?gate=1&from=assistant',{'当前可核验场次':'active','待开放场次':'later'}],
 system:['查看运维指标','/ops',{}],
 auditor:['查看权限审计','/audit',{}]
}
const target=computed(()=>targets[props.role])
const items=computed(()=>Object.entries(props.snapshot||{}).filter(([k])=>k!=='核对时间').map(([key,value])=>{
 const status=target.value?.[2][key]
 return {key,value,link:status?target.value[1]+'&status='+status:''}
}))
</script>
<template>
<section v-if="target" class="work-proof">
 <details v-if="items.length" open>
  <summary>回答时的系统记录 · {{snapshot?.核对时间}}</summary>
  <div class="metrics">
   <template v-for="m in items" :key="m.key">
    <RouterLink v-if="m.link" :to="m.link">{{m.key}} <b>{{m.value}}</b> ↗</RouterLink>
    <span v-else>{{m.key}} <b>{{m.value}}</b></span>
   </template>
  </div>
 </details>
 <RouterLink :to="target[1]">{{target[0]}} →</RouterLink>
</section>
</template>
<style scoped>
.work-proof{margin:12px 0;font-size:14px;line-height:1.6;color:var(--el-text-color-regular)}
summary{cursor:pointer;font-size:13px}
.metrics{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(145px,100%),1fr));gap:6px;margin:9px 0}
.metrics>*{padding:7px 10px;background:var(--el-fill-color-light);border-radius:8px;overflow-wrap:anywhere}
b{font-variant-numeric:tabular-nums}
a{color:var(--el-color-primary);text-decoration:none}
a:hover,a:focus-visible{text-decoration:underline}
</style>
