<script setup lang="ts">
import { onMounted, onBeforeUnmount, onActivated, onDeactivated, reactive } from 'vue'
const labels={camera:'相机',microphone:'麦克风',notifications:'浏览器通知'}
const statuses=reactive({camera:'待检查',microphone:'待检查',notifications:'待检查'})
let generation=0
const release=new Set<()=>void>()
function stop(){generation++;for(const unsubscribe of release)unsubscribe();release.clear()}
function refresh(){
  stop()
  const current=generation
  for(const name of Object.keys(labels) as (keyof typeof labels)[]){
    statuses[name]='浏览器未提供状态'
    if(!navigator.permissions?.query)continue
    navigator.permissions.query({name:name as PermissionName}).then(result=>{
      if(current!==generation)return
      function update(){
        statuses[name]=({denied:'已阻止',granted:'已允许',prompt:'每次询问'})[result.state]
      }
      update()
      result.addEventListener('change',update)
      release.add(()=>result.removeEventListener('change',update))
    }).catch(()=>{})
  }
}
onMounted(refresh)
onActivated(refresh)
onBeforeUnmount(stop)
onDeactivated(stop)
</script>
<template>
<section class="panel browser-access">
  <h2>设备权限</h2>
  <p>仅查看当前浏览器对本站的授权，不会开启相机或录音。</p>
  <dl>
    <div v-for="(label,name) in labels" :key="name">
      <dt>{{label}}</dt><dd>{{statuses[name]}}</dd>
    </div>
  </dl>
  <details>
    <summary>如何更改或撤回授权？</summary>
    <p>打开地址栏旁的站点设置，选择相应权限并改为询问或阻止。更改后重新加载页面。关闭相机权限后，已登记的人脸仍需单独移除。</p>
  </details>
</section>
</template>
<style scoped>
.browser-access dl{margin:0}
.browser-access dl div{min-height:44px;display:flex;align-items:center;justify-content:space-between;gap:12px;border-bottom:1px solid var(--line)}
.browser-access dd{margin:0;color:var(--muted);font-size:14px}
.browser-access summary{cursor:pointer;line-height:1.6;padding-block:11px;color:var(--el-color-primary)}
</style>
