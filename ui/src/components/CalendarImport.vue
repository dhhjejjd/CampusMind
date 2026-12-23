<script setup lang="ts">
import {computed,onBeforeUnmount,onDeactivated,ref,watch} from 'vue'
import ImageReader from './ImageReader.vue'
import {CalendarPlus,FileUp,Undo2} from 'lucide-vue-next'
import {MAX_ICS_BYTES,MAX_SLOTS,calendarPlaces,manualSlot,mergeSlots,parseICS,slotKey,type CalendarSlot} from '../services/calendarImport'

const props=defineProps<{slots:CalendarSlot[]}>()
const emit=defineEmits<{change:[next:CalendarSlot[]]}>()
const picker=ref<HTMLInputElement>()
const start=ref(''),end=ref(''),place=ref(''),editing=ref(false)
const error=ref(''),feedback=ref(''),busy=ref(false)
type Preview={remove:boolean;rows:CalendarSlot[];next:CalendarSlot[];warnings:string[];base:string}
const preview=ref<Preview>()
const undo=ref<{before:CalendarSlot[];after:string}>()
const imported=computed(()=>props.slots.filter(x=>x.source==='ics'))
const page=ref(0)
const visible=computed(()=>props.slots.slice(page.value*6,page.value*6+6))
const signature=(rows:CalendarSlot[])=>rows.map(s=>slotKey(s)+'/'+s.source).join('|')
const snapshot=computed(()=>signature(props.slots))
const fmt=(t:number)=>new Date((t+28800)*1000).toISOString().slice(0,19).replace('T',' ').replace(/:00$/,(v,i)=>i===16?'':v)
function interval(row:CalendarSlot){
 const a=fmt(row.starts),b=fmt(row.ends)
 return a+' – '+(b.slice(0,10)===a.slice(0,10)?b.slice(11):b)
}
let serial=0
function reset(){
 serial++;busy.value=false;preview.value=undefined;error.value='';feedback.value=''
 if(picker.value)picker.value.value=''
}
function clearForm(){editing.value=false;start.value=end.value=place.value=''}
function forget(){reset();clearForm();undo.value=undefined;page.value=0}
onBeforeUnmount(forget)
onDeactivated(forget)
watch(snapshot,value=>{
 if(preview.value||busy.value){reset();error.value='日历已变化，请重新预览。'}
 if(undo.value&&undo.value.after!==value){undo.value=undefined;feedback.value=''}
 page.value=Math.min(page.value,Math.max(0,Math.ceil(props.slots.length/6)-1))
},{flush:'sync'})
function stage(rows:CalendarSlot[],warnings:string[]){
 const next=mergeSlots(props.slots,rows)
 const old=new Set(props.slots.map(slotKey)),fresh=next.filter(x=>!old.has(slotKey(x)))
 if(!fresh.length){feedback.value='这些时段已存在，未重复添加。';return}
 if(rows.length>fresh.length)warnings.push('已有 '+(rows.length-fresh.length)+' 个相同时段，本次跳过。')
 preview.value={remove:false,rows:fresh,next,warnings,base:snapshot.value}
}
async function readFile(event:Event){
 const input=event.target as HTMLInputElement,file=input.files?.[0]
 if(!file)return
 reset();clearForm()
 const id=serial
 if(!/\.ics$/i.test(file.name)||file.size>MAX_ICS_BYTES){error.value='请选择 1 MiB 以内的 .ics 日历文件。';return}
 busy.value=true
 try{
  const bytes=await file.arrayBuffer()
  if(id!==serial)return
  let text=''
  try{text=new TextDecoder('utf-8',{fatal:true}).decode(bytes)}
  catch{error.value='请使用 UTF-8 编码的 .ics 文件。';return}
  try{const {slots,warnings}=parseICS(text);stage(slots,warnings)}
  catch(e){error.value=e instanceof Error?e.message:'解析失败，请重新导出日历。'}
 }catch{if(id===serial)error.value='无法读取文件，请重新选择。'}
 finally{if(id===serial)busy.value=false}
}
const unusedText=ref('')
function fill(a:string,b:string,v:string){
 if(busy.value||preview.value||editing.value)return
 start.value=a;end.value=b;place.value=v;editing.value=true;manual()
}
function manual(){
 reset()
 try{stage([manualSlot(start.value,end.value,place.value)],place.value?[]:['未指定地点，通勤路线待核实。'])}
 catch(e){error.value=e instanceof Error?e.message:'请核对起止时间。'}
}
function remove(rows:CalendarSlot[]){
 reset();clearForm()
 const keys=new Set(rows.map(slotKey))
 preview.value={remove:true,rows,next:props.slots.filter(s=>!keys.has(slotKey(s))),warnings:[],base:snapshot.value}
}
function commit(){
 const p=preview.value
 if(!p||p.base!==snapshot.value||busy.value)return
 const before=props.slots.map(s=>({...s}))
 reset();clearForm()
 undo.value={before,after:signature(p.next)}
 feedback.value=(p.remove?'已移除 ':'已添加 ')+p.rows.length+' 个忙碌时段。'
 page.value=0
 emit('change',p.next)
}
function revert(){
 if(!undo.value||snapshot.value!==undo.value.after)return
 const before=undo.value.before
 undo.value=undefined;reset();clearForm();feedback.value='已撤回上次更改。'
 emit('change',before)
}
</script>

<template>
 <section class="private-calendar" aria-label="私人忙碌时段">
  <header><strong>我的忙碌时段</strong><small>{{slots.length}} / {{MAX_SLOTS}} · 北京时间</small></header>
  <p>文件仅在本机解析。确认后只使用起止时间、来源和可识别的校内场馆，不上传原文或日程标题。</p>
  <input ref="picker" hidden type="file" accept=".ics,text/calendar" @change="readFile" />
  <div v-if="!preview" class="actions">
   <button type="button" class="accent" :disabled="busy" @click="picker?.click()"><FileUp :size="16"/>导入日历</button>
   <button type="button" :disabled="busy" :aria-expanded="editing" @click="reset();editing=!editing"><CalendarPlus :size="16"/>{{editing?'收起填写':'手动添加'}}</button>
   <ImageReader v-if="!busy&&!editing" calendar v-model="unusedText" :limit="0" @fill="fill"/>
   <button v-if="imported.length" type="button" :disabled="busy" @click="remove(imported)">移除导入的 {{imported.length}} 条</button>
   <button v-if="undo&&undo.after===snapshot" type="button" :disabled="busy" @click="revert"><Undo2 :size="15"/>撤回上次更改</button>
  </div>
  <small v-if="!editing&&!preview">UTF-8 格式的 .ics 文件，最大 1 MiB。支持北京时间、UTC、全天和有界的按日或按周重复。</small>
  <div v-if="editing&&!preview" class="fields">
   <label>开始时间<input type="datetime-local" v-model="start" step="1" /></label>
   <label>结束时间<input type="datetime-local" v-model="end" step="1" /></label>
   <label>所在场馆<select v-model="place"><option value="">不确定或校外</option><option v-for="v in calendarPlaces" :key="v" :value="v">{{v}}</option></select></label>
   <button type="button" class="accent" @click="manual">预览时段</button>
  </div>
  <p v-if="error" role="alert" class="warning">{{error}} 未更改日历。</p>
  <p v-else-if="busy||feedback" role="status">{{busy?'正在本地读取…':feedback}}</p>
  <section v-if="preview" class="preview" aria-label="变更预览">
   <strong>待{{preview.remove?'移除':'添加'}} {{preview.rows.length}} 个时段</strong>
   <p v-for="w in preview.warnings" :key="w">{{w}}</p>
   <ul tabindex="0" aria-label="待确认时段">
    <li v-for="row in preview.rows" :key="slotKey(row)"><span>{{interval(row)}}</span><small>{{row.place||'地点待核实'}}</small></li>
   </ul>
   <div class="actions">
    <button type="button" class="accent" @click="commit">{{preview.remove?'确认移除':preview.rows[0]?.source==='ics'?'确认导入':'确认添加'}}</button>
    <button type="button" @click="reset">取消</button>
   </div>
  </section>
  <template v-else-if="slots.length">
   <ul aria-label="已保存时段">
    <li v-for="row in visible" :key="slotKey(row)">
     <span>{{interval(row)}}<small>{{row.place||'地点待核实'}} · {{row.source==='ics'?'日历导入':'手动添加'}}</small></span>
     <button type="button" :aria-label="'移除 '+interval(row)" @click="remove([row])">移除</button>
    </li>
   </ul>
   <div class="actions" v-if="slots.length>6">
    <button type="button" :disabled="page===0" @click="page--">上一页</button>
    <small>第 {{page+1}} / {{Math.ceil(slots.length/6)}} 页</small>
    <button type="button" :disabled="(page+1)*6>=slots.length" @click="page++">下一页</button>
   </div>
  </template>
 </section>
</template>

<style scoped>
.private-calendar{font-size:14px;line-height:1.6;overflow-wrap:anywhere;min-width:0}
header,.actions,li{display:flex;align-items:center;flex-wrap:wrap;gap:8px}
header,li{justify-content:space-between}
header strong{font-size:16px}
p,small{color:var(--muted);font-size:13px;margin:5px 0}
small{display:block}
.actions{margin:10px 0}
.fields{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,220px),1fr));gap:10px;align-items:end}
label{display:grid;gap:4px;min-width:0}
input,select,button{box-sizing:border-box;min-width:0;max-width:100%;font:inherit;font-size:14px;color:inherit;padding:8px 10px;border-radius:9px;background:var(--surface);border:1px solid var(--line);min-height:40px}
button{display:inline-flex;align-items:center;justify-content:center;gap:6px;cursor:pointer}
button:disabled{cursor:default;opacity:.55}
button.accent{background:var(--el-color-primary);color:white;border-color:transparent;font-weight:600}
button:hover:not(:disabled){border-color:var(--el-color-primary)}
.preview{margin-top:12px;padding:12px 0;border-top:1px solid var(--line)}
ul{list-style:none;margin:10px 0;padding:0}
.preview ul{max-height:15rem;overflow:auto;padding-right:5px}
li{padding:8px 0;border-bottom:1px solid var(--line);font-variant-numeric:tabular-nums}
li small{margin:0}
.warning{color:var(--el-color-danger);font-weight:600}
</style>
