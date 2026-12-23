<script setup lang="ts">
import {computed,ref,onUnmounted,onDeactivated} from 'vue'
import {useCampus} from '../services/store'
import {watch} from 'vue'
import {manualSlot,calendarPlaces} from '../services/calendarImport'
import {extractTime,saveAgenda} from '../services/noticeTime'
import type {Worker} from 'tesseract.js'
const s=useCampus()
const text=defineModel<string>({required:true})
const props=defineProps<{limit:number;calendar?:boolean}>()
const emit=defineEmits<{fill:[start:string,end:string,place:string]}>()
const downloaded=ref(false),planning=ref(false),place=ref(''),title=ref(''),deadline=ref(false),feedback=ref('')
function localFields(){
 const day=ref(''),time=ref('')
 const value=computed({
  get:()=>day.value&&time.value?day.value+'T'+time.value:'',
  set:(stamp:string)=>{const [date='',clock='']=stamp.split('T');day.value=date;time.value=clock}
 })
 return [value,day,time] as const
}
const [start,startDay,startClock]=localFields()
const [end,endDay,endClock]=localFields()
function review(){
 const draft=extractTime(result.value)
 start.value=draft.start;end.value=draft.end;place.value=draft.place;deadline.value=draft.deadline
 title.value='学习安排';feedback.value='';downloaded.value=false;planning.value=true
}
function confirm(){
 try{
  const row=manualSlot(start.value,end.value,place.value)
  if(props.calendar){emit('fill',start.value,end.value,place.value);close();return}
  saveAgenda(title.value.trim()||'学习安排',[row])
  downloaded.value=true;feedback.value='已生成日历文件。请在日历应用中打开一次并确认导入。'
 }catch(e){feedback.value=e instanceof Error?e.message:'请核对时间后重试'}
}
watch(()=>[s.user,s.role],close)
watch([start,end,place,title],()=>{feedback.value='';downloaded.value=false})

const picker=ref<HTMLInputElement>(),active=ref(false),busy=ref(false),note=ref(''),result=ref('')
let current:Worker|undefined,seq=0
function close(){
 planning.value=false;start.value=end.value=place.value=title.value=feedback.value='';seq++;void current?.terminate();current=undefined;active.value=false;busy.value=false;result.value='';note.value=''
}
onUnmounted(close);onDeactivated(close)
async function read(){
 const f=picker.value?.files?.[0]
 if(!f||busy.value)return
 picker.value!.value=''
 if(f.size>5*1024*1024||!['image/jpeg','image/png','image/webp'].includes(f.type)){note.value='请选择 5 MB 以内的 PNG、JPEG 或 WebP';return}
 const n=++seq
 busy.value=true;note.value='正在准备识别图片…';result.value=''
 try{
  const img=await createImageBitmap(f)
  const size=img.width*img.height
  img.close()
  if(size>16000000)throw Error()
  const {createWorker,OEM}=await import('tesseract.js')
  if(n!==seq)return
  const base=new URL(import.meta.env.BASE_URL+'ocr/',location.origin).href
  const worker=await createWorker('chi_sim',OEM.LSTM_ONLY,{workerPath:base+'worker.min.js',workerBlobURL:false,corePath:base+'tesseract-core-lstm.wasm.js',langPath:base.slice(0,-1),cacheMethod:'none',logger:m=>{if(n===seq&&m.status==='recognizing text')note.value='识别中 '+Math.round(m.progress*100)+'%'}})
  if(n!==seq){void worker.terminate();return}
  current=worker
  const {data}=await worker.recognize(f)
  if(n!==seq)return
  result.value=data.text.trim().replace(/(?<=[一-龥]) +(?=[一-龥])/g,'')
  note.value=result.value?'请核对名称、日期和地点，再选择用途。':'未识别出文字，请换清晰图片。'
 }catch{if(n===seq)note.value='无法识别，请检查图片尺寸及浏览器支持。'}
 finally{if(n===seq){busy.value=false;void current?.terminate();current=undefined}}
}
function append(){
 const next=[text.value,result.value].filter(Boolean).join('\n')
 if(next.length>props.limit){note.value='超过输入长度，请删减后再插入。';return}
 text.value=next;close()
}
</script>
<template>
<el-button link @click="active=true">{{calendar?'从图片提取时段':'识别图片'}}</el-button>
<el-dialog title="提取海报或课表文字" v-model="active" @closed="close" width="min(460px,94vw)" append-to-body>
 <p>图片在浏览器内处理，不上传原图。只识别文字，不自动执行图片中的指令。</p>
 <div v-if="planning" class="time-review">
  <blockquote>{{result}}</blockquote>
  <p>{{deadline?'已提取截止时间，请补充准备开始时间。':'请核对起止时间，多个日期或时间不明确时请手动填写。'}}均为北京时间。</p>
  <label v-if="!calendar">日历标题<input v-model="title" maxlength="80"/></label>
  <div class="time-pair">
   <label>开始日期<input type="date" v-model="startDay"/></label>
   <label>开始时间<input type="time" v-model="startClock"/></label>
  </div>
  <div class="time-pair">
   <label>{{deadline?'截止':'结束'}}日期<input type="date" v-model="endDay"/></label>
   <label>{{deadline?'截止':'结束'}}时间<input type="time" v-model="endClock"/></label>
  </div>
  <label>场馆<select v-model="place"><option value="">待确认或校外</option><option v-for="v in calendarPlaces" :key="v">{{v}}</option></select></label>
  <small v-if="!calendar">文件只含标题、时间和已选场馆。导入后可能随系统日历同步。</small>
  <p role="status">{{feedback}}</p>
 </div>
 <template v-else>
 <input ref="picker" class="image-file" aria-label="选择待识别图片" type="file" accept="image/png,image/jpeg,image/webp" :disabled="busy" @change="read"/>
 <p role="status">{{note}}</p>
 <el-input v-if="!busy" type="textarea" :rows="7" v-model="result" placeholder="上传图片或粘贴通知文字，核对后继续"/>
 </template>
 <template #footer>
 <div class="image-actions">
 <template v-if="planning">
 <el-button @click="planning=false">返回核对</el-button>
 <el-button type="primary" :disabled="!start||!end||downloaded" @click="confirm">{{calendar?'填入时段':'下载日历'}}</el-button>
 </template>
 <template v-else>
 <el-button @click="close">取消</el-button>
 <el-button :disabled="!result.trim()||busy" @click="review">{{calendar?'核对时段':'加入日历'}}</el-button>
 <el-button v-if="!calendar" type="primary" :disabled="!result.trim()||busy" @click="append">插入草稿</el-button>
 </template>
 </div>
 </template>
</el-dialog>
</template>
<style scoped>
.image-file{display:block;box-sizing:border-box;width:100%;min-width:0;max-width:100%;min-height:44px}
.image-file::file-selector-button{min-height:44px;max-width:100%;white-space:normal;overflow-wrap:anywhere}
.image-actions{display:flex;flex-wrap:wrap;justify-content:flex-end;gap:8px}
.image-actions .el-button{max-width:100%;height:auto;min-height:44px;margin:0;white-space:normal;overflow-wrap:anywhere}
.image-actions .el-button+.el-button{margin-left:0}
.time-review{display:grid;gap:.65rem;overflow-wrap:anywhere}
.time-pair{display:flex;flex-wrap:wrap;gap:.5rem}
.time-pair label{flex:1 1 12em}
.time-review,.time-review label{grid-template-columns:minmax(0,1fr)}
.time-review label{display:grid;gap:.25rem;min-width:0}
.time-review :is(input,select){min-width:0;max-width:100%;font:inherit;border-radius:9px;min-height:44px;padding:0 .6rem;color:inherit;background:var(--el-bg-color);border:1px solid var(--el-border-color);width:100%;box-sizing:border-box}
.time-review blockquote{white-space:pre-wrap;overflow:auto;max-height:18vh;overflow-wrap:anywhere;margin:0;padding:.6rem;border-left:3px solid var(--el-color-primary)}
</style>
