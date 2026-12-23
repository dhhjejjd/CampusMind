<script setup lang="ts">
import { onBeforeUnmount, onDeactivated, ref, watch } from 'vue'
import { BookOpen } from 'lucide-vue-next'
import { sessionHeaders } from '../services/http'

const props=defineProps<{owner:string}>()
type Doc={scope:string;id:string;name:string;state:string;version:number}
type Passage={document:string;version:number;location:string;text:string}
const opened=ref(false),busy=ref(false),note=ref('')
const docs=ref<Doc[]>([]),selected=ref<Doc>(),passages=ref<Passage[]>([]),excerpt=ref<Passage>()
let request:AbortController|undefined

function clear(){
  request?.abort()
  request=undefined
  docs.value=[]
  passages.value=[]
  selected.value=excerpt.value=undefined
  opened.value=busy.value=false
  note.value=''
}
watch(()=>props.owner,clear,{flush:'sync'})
onBeforeUnmount(clear)
onDeactivated(clear)

// No emits, shared store writes, draft access or search terms. Fetch only on an explicit click.
async function load(doc?:Doc){
  if(!props.owner||busy.value)return
  opened.value=busy.value=true
  note.value=''
  selected.value=doc
  passages.value=[]
  excerpt.value=undefined
  const task=request=new AbortController()
  const alarm=window.setTimeout(()=>task.abort(),12000)
  try{
    const headers=await sessionHeaders()
    if(request!==task||task.signal.aborted)throw Error()
    const path=doc?'/'+encodeURIComponent(doc.scope)+'/'+encodeURIComponent(doc.id)+'/preview':''
    const r=await fetch('/api/knowledge'+path,{headers,signal:task.signal,cache:'no-store'})
    if(!r.ok)throw r.status
    const data=await r.json()
    if(task!==request)return
    if(doc){
      passages.value=data.sources.filter((p:Passage)=>p.document===doc.id&&p.version===doc.version&&p.text?.trim())
      if(!passages.value.length)note.value='没有可用段落，或文档版本已更新，请重新选资料。'
    }else{
      docs.value=data.filter((d:Doc)=>d.scope!=='demo'&&d.state==='ready')
      if(!docs.value.length)note.value='还没有可检索的个人资料，也可以直接填写问题。'
    }
  }catch(code){
    if(request===task)note.value=code===404?'资料已失效，请重新选择。':'暂时读不到资料，请稍后重试。'
  }finally{
    clearTimeout(alarm)
    if(request===task){request=undefined;busy.value=false}
  }
}
function use(p:Passage){
  excerpt.value=p
  docs.value=[]
  passages.value=[]
}
</script>
<template>
  <button v-if="!opened" type="button" class="pick" data-testid="help-ref-open" @click="load()">
    <BookOpen :size="16"/> 对照我的个人资料
  </button>
  <div v-else class="reference" data-testid="help-ref">
    <header>
      <strong>{{excerpt?'仅本页对照':selected?'选择一段原文':'选择个人资料'}}</strong>
      <button type="button" data-testid="help-ref-clear" @click="clear">{{excerpt?'撤回引用':'关闭'}}</button>
    </header>
    <small>原文不写入草稿，不随分析、求助或问答发送。离开草稿即清除。</small>
    <p v-if="selected">{{selected.name}} · v{{selected.version}} {{excerpt?.location}}</p>
    <p v-if="busy||note" role="status">{{busy?'读取中…':note}}</p>
    <blockquote v-if="excerpt" data-testid="help-ref-excerpt">{{excerpt.text}}</blockquote>
    <div class="options" v-else-if="selected">
      <button type="button" v-for="(p,i) in passages" :key="i" data-testid="help-ref-passage" @click="use(p)">
        <small>{{p.location||'段落 '+(i+1)}}</small>{{p.text}}
      </button>
    </div>
    <div class="options" v-else>
      <button type="button" v-for="doc in docs" :key="doc.scope+doc.id" data-testid="help-ref-doc" @click="load(doc)">
        {{doc.name}}<small>v{{doc.version}}</small>
      </button>
    </div>
    <button type="button" v-if="!busy&&(selected||note)" @click="load()">重新选资料</button>
  </div>
</template>
<style scoped>
button{cursor:pointer;background:transparent;border:0;color:var(--el-color-primary);font:inherit;font-size:14px;padding:6px;min-height:38px}
.pick,.reference header{display:flex;align-items:center;gap:6px}
.reference{padding:6px 12px 10px;border:1px solid var(--line);border-radius:12px;margin:8px 0}
.reference header{justify-content:space-between}
.reference small{display:block;font-size:13px;color:var(--muted)}
.reference p{font-size:14px;margin:6px 0}
.options,blockquote{max-height:220px;overflow:auto;overscroll-behavior:contain}
.options button,blockquote{display:block;background:var(--soft);border-radius:8px;margin:6px 0 0;padding:10px;white-space:pre-wrap;text-align:left;color:var(--ink);font-size:14px}
.options button{width:100%;overflow-wrap:anywhere}
.options button:hover{color:var(--el-color-primary)}
</style>
