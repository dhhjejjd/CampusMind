<script setup lang="ts">
import { computed, onBeforeUnmount, ref } from 'vue'
import { form, sessionHeaders } from '../services/http'
const props=defineProps<{booking:string; mentor:boolean; owner:string}>()
const busy=ref(false), note=ref(''), state=ref<any>(), choice=ref(''), citation=ref(''), rev=ref(0)
let controller:AbortController|undefined
const visible=computed(()=>props.booking.length>0)
async function call(action:string, fields:Record<string,unknown>={}) {
  if(busy.value||!visible.value)return
  controller?.abort(); controller=new AbortController(); busy.value=true; note.value=''
  try {
    const headers=await sessionHeaders()
    const response=await fetch('/compat/study-card',{method:'POST',cache:'no-store',headers,signal:controller.signal,body:form({action,booking:props.booking,rev:rev.value,...fields})})
    const data=await response.json()
    if(!response.ok)throw new Error(data.error||'请求未完成')
    state.value=data; rev.value=Number(data.rev||rev.value); citation.value=String(data.citation||citation.value)
    if(action==='share') note.value='已提交这条学习卡，等待讲解者复核。'
    if(action==='withdraw') note.value='已撤回分享，仍可继续个人练习。'
  } catch(e:any) { if(e?.name!=='AbortError')note.value=e?.message||'暂时无法核对，请刷新后重试。' }
  finally { busy.value=false; controller=undefined }
}
function share(preview:any){ if(!preview||props.mentor)return; void call('share',{key:preview.key,version:preview.version,consent:1}) }
function decide(action:string){ if(!props.mentor||!state.value)return; void call(action,{section:state.value.source?.section||'',citation:citation.value}) }
function answer(){ if(!state.value||props.mentor||!choice.value)return; void call('try',{citation:citation.value,choice:choice.value}) }
function withdraw(){ void call('withdraw') }
onBeforeUnmount(()=>controller?.abort())
void call('read')
</script>
<template>
  <section v-if="visible" class="study-card" data-testid="study-card-261">
    <div class="study-card-head"><strong>{{ mentor ? '讲解卡复核' : '可选学习卡' }}</strong><button class="link" :disabled="busy" @click="call('read')">刷新</button></div>
    <p v-if="note" role="status">{{ note }}</p>
    <template v-if="state?.previews && !state?.summary">
      <p>选择一条短讲解，可选分享给本次预约的讲解者。不同意分享也能继续自己的练习。</p>
      <article v-for="item in state.previews" :key="item.key" class="study-card-item"><strong>{{ item.summary }}</strong><small>版本 {{ item.version.slice(0,8) }}</small><button :disabled="busy" @click="share(item)">分享这条</button></article>
    </template>
    <template v-if="state?.summary">
      <small>第 {{ state.source?.section }} 节 · 来源 {{ state.source?.title }}</small><h4>{{ state.summary }}</h4>
      <p v-if="state.explanation">{{ state.explanation }}</p>
      <p v-if="state.alternate">备选讲法：{{ state.alternate }}</p>
      <div v-if="mentor && state.state==='pending'" class="study-card-actions"><button :disabled="busy" @click="decide('adopt')">采用讲法</button><button :disabled="busy" @click="decide('edit')">换一种讲法</button><button :disabled="busy" @click="decide('reject')">暂不采用</button></div>
      <div v-if="state.exercise && !mentor" class="study-card-exercise"><strong>检查理解</strong><p>{{ state.exercise.prompt }}</p><label v-for="(option,index) in state.exercise.options" :key="index"><input v-model="choice" type="radio" :value="index">{{ option }}</label><button :disabled="busy||!choice" @click="answer">提交答案</button></div>
      <p v-if="state.feedback" class="study-card-feedback">{{ state.feedback.correct?'答对了。':'再想一步。' }} {{ state.feedback.why }}</p>
      <button v-if="!mentor && state.state!=='withdrawn'" class="link" :disabled="busy" @click="withdraw">撤回分享</button>
    </template>
  </section>
</template>
<style scoped>
.study-card{margin:12px 0;padding:14px;border:1px solid var(--line);border-radius:15px;background:var(--soft);line-height:1.6}.study-card-head,.study-card-actions{display:flex;align-items:center;justify-content:space-between;gap:8px}.study-card-item{display:grid;gap:5px;padding:11px;margin:9px 0;background:var(--surface);border:1px solid var(--line);border-radius:12px}.study-card button{font:inherit;border:1px solid var(--line);background:var(--surface);border-radius:9px;padding:7px 10px;min-height:38px}.study-card .link{border:0;background:transparent;color:var(--el-color-primary)}.study-card small{display:block;color:var(--muted)}.study-card h4{margin:8px 0}.study-card-exercise{margin-top:12px;padding-top:10px;border-top:1px solid var(--line)}.study-card-exercise label{display:block;padding:6px}.study-card-feedback{font-weight:600}
</style>
