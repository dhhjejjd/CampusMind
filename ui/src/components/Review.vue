<script setup lang="ts">
import {ref,computed} from 'vue'
import {chinaTime,reviewSlots,saveAgenda} from '../services/noticeTime'
const when=ref(chinaTime(Date.now()+3600000)),mode=ref('unsure'),done=ref('')
const sessions=computed(()=>{
 try{return reviewSlots(when.value,mode.value==='unsure'?[0,1,3]:[0,7])}
 catch{return []}
})
function download(){
 if(done.value)return
 if(!sessions.value.length||sessions.value[0].starts<=Date.now()/1000){when.value='';return}
 saveAgenda('资料复习',sessions.value)
 done.value='已生成文件，请在系统日历确认导入。'
}
</script>
<template>
<details class="review" @change="done=''">
 <summary>安排复习</summary>
 <p>合上资料，试着用一句话讲清重点。你能独立复述吗？</p>
 <label>掌握程度<select v-model="mode"><option value="unsure">还不熟悉 · 当天、第 2 天和第 4 天</option><option value="clear">可以复述 · 当天和一周后</option></select></label>
 <label>首次复习时间（北京）<input type="datetime-local" v-model="when"/></label>
 <p v-if="!sessions.length||sessions[0].starts<=Date.now()/1000" role="status">请填写未来的时间。</p>
 <template v-else>
  <ol><li v-for="r in sessions" :key="r.starts">{{chinaTime(r.starts*1000).replace('T',' ')}} · 20 分钟</li></ol>
  <p>日历标题固定为「资料复习」，不包含文件名或正文。导入前请检查时间冲突。</p>
  <el-button :disabled="!!done" @click="download">下载复习日历</el-button>
  <p role="status">{{done}}</p>
 </template>
</details>
</template>
<style scoped>
.review{margin:1rem 0;line-height:1.6}
summary{cursor:pointer;min-height:44px;line-height:44px;font-weight:600}
label{display:grid;gap:.3rem;margin:.6rem 0}
select,input{font:inherit;min-height:44px;border:1px solid var(--el-border-color);border-radius:9px;background:var(--el-bg-color);color:inherit;padding:0 .4rem;min-width:0;width:100%;box-sizing:border-box}
</style>
