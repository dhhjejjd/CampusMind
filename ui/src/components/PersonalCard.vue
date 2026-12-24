<script setup lang="ts">
import {computed,ref,watch,onDeactivated,onBeforeUnmount} from 'vue'
import {ElMessage} from 'element-plus'
import {Camera, Pencil, RotateCcw} from 'lucide-vue-next'
import {roleNames,useCampus} from '../services/store'
const s=useCampus()
const delegated=!!sessionStorage.getItem('zx-grant')
const open=ref(false),busy=ref(false),reading=ref(false),stale=ref(false)
const pick=ref<HTMLInputElement>(),canvas=ref<HTMLCanvasElement>()
const draft=ref(''),original=ref(''),old=ref(''),base=ref(-1),owner=ref('')
const picture=ref<'keep'|'replace'|'remove'>('keep')
const zoom=ref(1),x=ref(0),y=ref(0)
const changed=computed(()=>draft.value.trim()!==original.value||picture.value!=='keep')
const valid=computed(()=>draft.value.trim()&&(draft.value.trim()===original.value||Array.from(draft.value.trim()).length<=24)&&!(/[\p{Cc}\p{Cf}\p{Zl}\p{Zp}]/u.test(draft.value)))
let image:ImageBitmap|undefined,serial=0
function release(){serial++;image?.close();image=undefined;reading.value=false}
function close(){open.value=false;release();old.value='';draft.value=original.value=owner.value='';base.value=-1}
onDeactivated(close)
onBeforeUnmount(close)
watch(()=>s.user,close)
async function edit(){
 if(delegated||busy.value)return
 const uid=s.user
 release()
 const id=serial
 busy.value=true
 try{
  await s.refreshCard()
  if(uid!==s.user||id!==serial||s.cardVersion<0)return
  owner.value=uid;old.value=s.avatar;draft.value=original.value=s.name
  base.value=s.cardVersion;picture.value='keep';stale.value=false;open.value=true
 }catch{/* shared network feedback */}finally{busy.value=false}
}
function reset(){zoom.value=1;x.value=0;y.value=0}
function draw(){
 const target=canvas.value
 if(!image||!target)return
 const side=Math.min(image.width,image.height)/zoom.value
 const ctx=target.getContext('2d')!
 ctx.fillStyle='#fff';ctx.fillRect(0,0,224,224)
 ctx.drawImage(image,(image.width-side)*(1-x.value)/2,(image.height-side)*(1-y.value)/2,side,side,0,0,224,224)
}
watch([zoom,x,y,picture,canvas],draw,{flush:'post'})
async function choose(){
 const input=pick.value,file=input?.files?.[0]
 if(!file||!input)return
 input.value=''
 if(!['image/jpeg','image/png','image/webp'].includes(file.type)||file.size>8*1024*1024){ElMessage.warning('请选 8 MB 以内的 JPG、PNG 或 WebP 照片');return}
 const id=++serial;reading.value=true
 try{
  const next=await createImageBitmap(file,{imageOrientation:'from-image'})
  if(id!==serial){next.close();return}
  if(next.width*next.height>32000000){next.close();ElMessage.warning('照片太大，请选尺寸较小的照片');return}
  image?.close();image=next;reset();picture.value='replace';draw()
 }catch{if(id===serial)ElMessage.warning('这张照片无法打开，请换一张')}
 finally{if(id===serial)reading.value=false}
}
let drag:number|undefined,clientX=0,clientY=0
function start(e:PointerEvent){
 if(!image||busy.value||reading.value)return
 drag=e.pointerId;clientX=e.clientX;clientY=e.clientY;canvas.value!.setPointerCapture(drag)
}
function move(e:PointerEvent){
 if(e.pointerId!==drag||!image||busy.value||reading.value)return
 const side=Math.min(image.width,image.height)/zoom.value
 const moveAxis=(v:number,delta:number,dim:number)=>dim===side?0:Math.min(1,Math.max(-1,v+2*delta*side/(dim-side)/canvas.value!.clientWidth))
 x.value=moveAxis(x.value,e.clientX-clientX,image.width);y.value=moveAxis(y.value,e.clientY-clientY,image.height)
 clientX=e.clientX;clientY=e.clientY
}
function nudge(e:KeyboardEvent){
 const delta:Record<string,number[]>={ArrowLeft:[-.06,0],ArrowRight:[.06,0],ArrowUp:[0,-.06],ArrowDown:[0,.06]}
 const d=delta[e.key]
 if(!d||busy.value)return
 e.preventDefault();x.value=Math.max(-1,Math.min(1,x.value+d[0]));y.value=Math.max(-1,Math.min(1,y.value+d[1]))
}
async function save(){
 if(!valid.value||!changed.value||stale.value||busy.value||reading.value||s.user!==owner.value)return
 busy.value=true
 try{
  const avatar=picture.value==='replace'?canvas.value!.toDataURL('image/jpeg',.88).split(',')[1]:''
  await s.saveCard(draft.value.trim(),base.value,picture.value,avatar)
  if(owner.value===s.user){close();ElMessage.success('头像和昵称已更新')}
 }catch(e:any){if(e.response?.status===409)stale.value=true}
 finally{busy.value=false}
}
</script>
<template>
 <header class="identity">
  <button type="button" class="monogram" :disabled="delegated||busy" aria-label="更换头像" @click="edit">
   <img v-if="s.avatar" :src="s.avatar" alt="我的头像"><span v-else>{{Array.from(s.name||s.user)[0]}}</span>
   <i v-if="!delegated"><Camera :size="15"/></i>
  </button>
  <div class="who"><h2>{{s.name||s.user}}</h2><span>{{roleNames[s.role]}} · {{s.user}}</span></div>
  <button v-if="!delegated" class="edit" :disabled="busy" @click="edit"><Pencil :size="15"/>编辑资料</button>
  <small v-else>切回本人身份即可编辑</small>
 </header>
 <el-dialog :model-value="open" title="编辑个人资料" destroy-on-close append-to-body align-center width="min(430px,94vw)" :close-on-click-modal="false" :close-on-press-escape="!busy" :show-close="!busy" @close="close">
  <form class="card-editor" @submit.prevent="save">
   <div class="preview">
    <canvas v-if="picture==='replace'" ref="canvas" width="224" height="224" tabindex="0" aria-label="拖动照片或用方向键调整位置" @pointerdown="start" @pointermove="move" @lostpointercapture="drag=undefined" @keydown="nudge"/>
    <img v-else-if="old&&picture==='keep'" :src="old" alt="原头像">
    <b v-else>{{Array.from(draft.trim()||owner)[0]}}</b>
   </div>
   <div v-if="picture==='replace'" class="adjust">
    <label>缩放 <input v-model.number="zoom" :disabled="busy" type="range" min="1" max="4" step=".02"></label>
    <button type="button" :disabled="busy" @click="reset"><RotateCcw :size="14"/>居中</button>
   </div>
   <div class="photo-actions">
    <input ref="pick" type="file" aria-label="选择头像文件" hidden accept="image/jpeg,image/png,image/webp" @change="choose">
    <button type="button" :disabled="reading||busy" @click="pick?.click()">{{reading?'正在读取…':picture==='replace'?'换一张':'选择照片'}}</button>
    <button v-if="picture!=='keep'" type="button" :disabled="reading||busy" @click="release();picture='keep'">撤销</button>
    <button v-if="old&&picture!=='remove'" type="button" :disabled="reading||busy" @click="release();picture='remove'">移除头像</button>
   </div>
   <small>{{picture==='replace'?'拖动或用方向键调整位置。保存时只上传裁好的头像。':picture==='remove'?'保存后将恢复文字头像。':'支持 JPG、PNG、WebP，大小不超过 8 MB。'}}</small>
   <label>昵称 <input v-model="draft" autocomplete="nickname" type="text" :disabled="busy" placeholder="你希望怎样被称呼？"/></label>
   <small v-if="!valid" role="alert">请填写 1 至 24 个可见字符。</small>
   <small v-else>不改变登录账号、身份和报名记录。头像不会用于刷脸登录。</small>
   <div v-if="stale" role="alert">资料已被修改。重新读取会放弃这里的编辑。<button type="button" @click="edit">重新读取</button></div>
   <footer><el-button :disabled="busy" @click="close">取消</el-button><el-button native-type="submit" type="primary" :loading="busy" :disabled="!valid||stale||!changed||reading">保存修改</el-button></footer>
  </form>
 </el-dialog>
</template>
<style scoped>
.identity{margin-top:16px;display:flex;align-items:center;gap:18px;padding:26px;background:linear-gradient(90deg,#152947fa,#1b305cd9 45%,#17284038),url('../assets/images/campus-cover.webp') center 56%/cover;border-radius:20px;min-height:155px;color:white}
.who{flex:1;min-width:0;overflow-wrap:anywhere}
.identity h2{color:white;margin:0 0 6px;font-size:24px;line-height:1.32}
.monogram,.preview{display:grid;place-items:center;border-radius:50%;background:#fff;color:#223455;font-size:28px;font-weight:700}
.monogram{position:relative;padding:0;width:70px;height:70px;border:2px solid #fff;flex:none;cursor:pointer}
.identity img,.preview img,.preview canvas{display:block;object-fit:cover;width:100%;height:100%;border-radius:50%}
.monogram i{position:absolute;right:-2px;bottom:-2px;display:grid;place-items:center;width:25px;height:25px;border:2px solid white;border-radius:50%;background:#23438d;color:white}
.identity .edit,.card-editor button[type=button]:not(.el-button){display:inline-flex;align-items:center;justify-content:center;gap:6px;min-height:38px;cursor:pointer;border-radius:10px;padding:0 11px;font:inherit}
.identity .edit{background:#ffffffed;color:#173361;border:0}
.card-editor{display:grid;gap:10px;max-height:calc(94dvh - 82px);overflow:auto;padding:2px;scroll-padding-bottom:50px}.card-editor label{margin:0;min-width:0;gap:6px}.card-editor .adjust label{display:flex;align-items:center;flex-flow:row nowrap;margin:0}.card-editor input[type=range]{width:min(135px,35vw);height:26px;margin:0;padding:0}
.card-editor .preview{width:152px;height:152px;margin:auto;background:var(--el-color-primary-light-9);color:var(--el-color-primary);font-size:44px;overflow:hidden}
.preview canvas{touch-action:none;cursor:grab;max-width:152px;max-height:152px}
.adjust,.adjust label,.photo-actions{display:flex;align-items:center;justify-content:center;gap:8px;flex-wrap:wrap}
.card-editor button[type=button]:not(.el-button){border:1px solid var(--line);color:var(--el-color-primary);background:var(--surface)}
.card-editor small{line-height:1.55;color:var(--muted);font-size:13px}
.card-editor input[type=text]{display:block;margin-top:6px;width:100%;height:42px;border:1px solid var(--line);padding:0 12px;border-radius:9px;color:var(--ink);background:var(--surface);font:inherit;box-sizing:border-box}
.card-editor footer{position:sticky;bottom:0;text-align:right;padding:10px 0 2px;background:var(--el-bg-color);border-top:1px solid var(--line)}
@media(max-width:430px){.card-editor{gap:8px}.card-editor .preview{width:120px;height:120px}.preview canvas{max-width:120px;max-height:120px}.card-editor button[type=button]:not(.el-button){font-size:13px;padding:0 8px}.card-editor .photo-actions{gap:6px}}
@media(max-width:620px){.identity{padding:18px;gap:12px;flex-wrap:wrap}.monogram{width:58px;height:58px}.who{flex-basis:55%}.identity h2{font-size:21px}.identity .edit{width:100%}}
</style>
