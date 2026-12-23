<script setup lang="ts">
import { computed, onBeforeUnmount, onDeactivated, ref, watch } from 'vue'
import { form, sessionHeaders } from '../services/http'
import { roundRequestId } from '../services/rounds'
import { useCampus } from '../services/store'

type Id={id:string}
type Entry=Id&{topic:string;text:string}
const states={pending:'待审核',approved:'已收录',rejected:'未通过',withdrawn:'已撤回'}
const reasons={ambiguous:'题干有歧义',wrong:'参考答案有误',unclear:'解析不清'}
type Hints={choices:string[];mine:(Entry&{state:keyof typeof states})[];library:string[]}
type Review={cases:(Id&{topic:string;prompt:string;options:string[];why:string;answer:number;reason:keyof typeof reasons})[];hints:Entry[]}
type Action='review'|'hints'|'contribute'|'retract'|'moderate'|'resolve'
const props=defineProps<{topic?:string;labels:Record<string,string[]>}>()
const s=useCampus()
const admin=computed(()=>!props.topic)
const owner=computed(()=>!sessionStorage.getItem('zx-grant')&&s.role===(admin.value?'admin':'student')?s.user:'')
const open=ref(false),busy=ref(false),note=ref('')
const hints=ref<Hints>(),review=ref<Review>()
const choice=ref(-1),consented=ref(false),verified=ref<string[]>([])
const contribution=computed(()=>hints.value?.mine.find(m=>m.state!=='withdrawn'))
const retry=new Map<number,string>()
let controller:AbortController|undefined
function close(){
  controller?.abort()
  controller=undefined
  hints.value=review.value=undefined
  open.value=busy.value=consented.value=false
  note.value=''
  choice.value=-1
  verified.value=[]
}
watch([owner,()=>props.topic],()=>{close();retry.clear()},{flush:'sync'})
onDeactivated(close)
onBeforeUnmount(close)
watch(choice,()=>{consented.value=false},{flush:'sync'})
function contribute(){
  const i=choice.value
  if(i<0||!consented.value||contribution.value||!hints.value?.choices[i])return
  if(!retry.has(i))retry.set(i,roundRequestId())
  void send('contribute',{id:retry.get(i),choice:i,consent:1})
}
function decide(action:'resolve'|'moderate',id:string,decision:string){
  if(action==='moderate'&&!verified.value.includes(id))return
  const question=({confirmed:'确认此题存在问题',dismissed:'认定本题无需更改',approved:'公开这条提示',rejected:'退回这条提示'} as Record<string,string>)[decision]
  if(window.confirm('确定要'+question+'吗？'))void send(action,{id,decision,...(action==='moderate'?{checked:1}:{})})
}
async function send(action:Action=admin.value?'review':'hints',fields:Record<string,unknown>={}){
  if(!owner.value||busy.value||sessionStorage.getItem('zx-grant'))return
  open.value=busy.value=true
  note.value=''
  const task=controller=new AbortController()
  const timeout=window.setTimeout(()=>task.abort(),15000)
  try{
    const headers=await sessionHeaders()
    if(controller!==task||headers['X-Campus-Grant'])throw 403
    const reply=await fetch('/study-lab.jsp',{method:'POST',cache:'no-store',headers,signal:task.signal,
      body:form({action,topic:props.topic,...fields})})
    if(!reply.ok)throw reply.status
    const result=await reply.json()
    if(controller!==task)return
    if(admin.value){
      review.value=result
      verified.value=[]
      if(action!=='review')note.value='已完成复核。'
    }else{
      hints.value=result
      choice.value=-1
      if(contribution.value||action==='retract')retry.clear()
      if(action==='contribute')note.value='已提交，待校方复核。'
      if(action==='retract')note.value='已撤回本人投稿。'
    }
  }catch(code){
    if(controller!==task)return
    hints.value=review.value=undefined
    verified.value=[]
    choice.value=-1
    note.value=code===401||code===403?'请核对本人身份和权限。':code===409?'状态已变化，请刷新核对。':'暂时无法确认，请刷新后核对。'
  }finally{
    clearTimeout(timeout)
    if(controller===task){controller=undefined;busy.value=false}
  }
}
</script>
<template>
  <section v-if="owner" class="hints">
    <div class="line">
      <button data-testid="study-hints" :aria-expanded="open" :disabled="busy" @click="open?close():send()">
        {{admin?'题目复核与提示审核':'同学提示库 · '+labels[topic!][0]}} {{open?'−':'＋'}}
      </button>
      <button v-if="open" data-testid="study-hints-refresh" :disabled="busy" @click="send()">刷新</button>
    </div>
    <p v-if="note||busy" role="status">{{busy?'正在核对…':note}}</p>
    <template v-if="open&&hints">
      <p v-if="!hints.library.length">暂时还没有通过审核的提示。</p>
      <p v-for="(item,i) in hints.library" :key="i" class="tile" data-testid="study-library-hint">{{item}}</p>
      <div v-if="contribution" class="tile" data-testid="study-my-hint">
        <b>我的投稿 · {{states[contribution.state]}}</b>
        <p>{{contribution.text}}</p>
        <button :disabled="busy" data-testid="study-retract" @click="send('retract',{id:contribution.id})">撤回我的投稿</button>
      </div>
      <template v-else>
        <strong>自愿推荐一句有帮助的提示</strong>
        <small>只可推荐下方预设短句。每个主题限一条，可撤回再选。不会附上身份、题目或作答。</small>
        <button v-for="(item,i) in hints.choices" class="choice" :key="i" :data-testid="'study-hint-'+i"
          :disabled="busy" :aria-pressed="choice===i" @click="choice=i">{{item}}</button>
        <label><input type="checkbox" v-model="consented" data-testid="study-consent" :disabled="busy||choice<0"/>同意校方审核后向其他同学展示这句话</label>
        <button class="primary" :disabled="busy||choice<0||!consented" data-testid="study-contribute" @click="contribute">提交所选提示</button>
      </template>
    </template>
    <template v-if="open&&review">
      <small>只复核题目和提示，不显示学生身份与作答。处理意见不改写首答记录。</small>
      <p v-if="!review.cases.length&&!review.hints.length" data-testid="study-reviewed">暂无待复核内容。</p>
      <div v-for="row in review.cases" :key="row.id" class="tile" data-testid="study-case">
        <strong>{{labels[row.topic][0]}} · {{reasons[row.reason]}}</strong>
        <p>{{row.prompt}}</p>
        <ol><li v-for="(item,i) in row.options" :key="i">{{item}}</li></ol>
        <p>参考答案 · {{row.options[row.answer]}}</p>
        <p>{{row.why}}</p>
        <div class="line">
          <button :disabled="busy" data-testid="study-confirmed" @click="decide('resolve',row.id,'confirmed')">确认存在问题</button>
          <button :disabled="busy" data-testid="study-dismissed" @click="decide('resolve',row.id,'dismissed')">无需更改</button>
        </div>
      </div>
      <div v-for="row in review.hints" :key="row.id" class="tile" data-testid="study-submission">
        <strong>{{labels[row.topic][0]}} · 提示投稿</strong>
        <p>{{row.text}}</p>
        <label><input type="checkbox" data-testid="study-verified" :value="row.id" v-model="verified" :disabled="busy"/>已人工核对去标识情况和提示质量</label>
        <div class="line">
          <button :disabled="busy||!verified.includes(row.id)" data-testid="study-approved" @click="decide('moderate',row.id,'approved')">通过并收录</button>
          <button :disabled="busy||!verified.includes(row.id)" data-testid="study-rejected" @click="decide('moderate',row.id,'rejected')">退回</button>
        </div>
      </div>
    </template>
  </section>
</template>
<style scoped>
.hints{border-block:1px solid var(--line);padding:12px 0;margin:14px 0;line-height:1.65;overflow-wrap:anywhere}
button{min-height:40px;background:var(--surface);color:var(--el-color-primary);border:1px solid var(--line);font:inherit;font-size:14px;padding:7px 10px;border-radius:10px;text-align:left}
button:disabled{opacity:.55;cursor:default}
.line,label{display:flex;align-items:center;gap:8px}
.line{flex-wrap:wrap;justify-content:space-between}
label{font-size:14px;margin:12px 0;min-height:40px}
input[type=checkbox]{width:18px;height:18px;flex:none;accent-color:var(--action)}
small{display:block;margin:8px 0;color:var(--muted)}
.tile{background:var(--soft);padding:12px;border-radius:12px;margin:10px 0}
p{white-space:pre-line;margin:8px 0}
.primary,.choice{width:100%}
.primary{background:var(--action);color:white;text-align:center}
.choice{margin:4px 0;color:var(--ink)}
.choice[aria-pressed=true]{border-color:var(--el-color-primary);background:var(--soft);color:var(--el-color-primary)}
</style>
