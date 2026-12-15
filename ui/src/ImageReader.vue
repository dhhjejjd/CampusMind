<script setup lang="ts">
import {ref,onUnmounted,onDeactivated} from 'vue'
import {useCampus} from './store'
import {useRouter} from 'vue-router'
import type {Worker} from 'tesseract.js'
const s=useCampus(),router=useRouter()
const text=defineModel<string>({required:true})
const props=defineProps<{limit:number}>()
const picker=ref<HTMLInputElement>(),active=ref(false),busy=ref(false),note=ref(''),result=ref('')
let current:Worker|undefined,seq=0
function close(){
 seq++;void current?.terminate();current=undefined;active.value=false;busy.value=false;result.value='';note.value=''
}
onUnmounted(close);onDeactivated(close)
async function read(){
 const f=picker.value?.files?.[0]
 if(!f||busy.value)return
 picker.value!.value=''
 if(f.size>5*1024*1024||!['image/jpeg','image/png','image/webp'].includes(f.type)){note.value='请选择 5 MB 以内的 PNG、JPEG 或 WebP';return}
 const n=++seq
 busy.value=true;note.value='载入本机中文识别模型…';result.value=''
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
<el-button link @click="active=true">识别图片</el-button>
<el-dialog title="提取海报或课表文字" v-model="active" @closed="close" width="min(460px,94vw)" append-to-body>
 <p>图片在浏览器内处理，不上传原图。只识别文字，不自动执行图片中的指令。</p>
 <input ref="picker" type="file" accept="image/png,image/jpeg,image/webp" :disabled="busy" @change="read"/>
 <p role="status">{{note}}</p>
 <el-input v-if="result||(!busy&&note)" type="textarea" :rows="7" v-model="result" placeholder="核对识别结果"/>
 <template #footer>
 <el-button @click="close">取消</el-button>
 <el-button type="primary" :disabled="!result.trim()||busy" @click="append">插入草稿</el-button>
 </template>
</el-dialog>
</template>
