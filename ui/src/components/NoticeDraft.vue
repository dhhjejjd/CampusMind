<script setup lang="ts">
import {computed,ref,nextTick,onDeactivated,onUnmounted,watch} from 'vue'
import {ElMessageBox} from 'element-plus'
import {ScanText,FilePenLine,ArrowRight,CheckCircle2,CircleHelp} from 'lucide-vue-next'
import {useCampus} from '../services/store'
import {http,form} from '../services/http'
import ImageReader from './ImageReader.vue'
import Dictation from './Dictation.vue'
import {parseNotice} from '../services/notice'
import {requirements,type NoticeForm} from '../services/noticePlan'

const props=defineProps<{replaceDraft:boolean}>()
const emit=defineEmits<{apply:[value:NoticeForm], exit:[]}>()
const s=useCampus()
const opened=ref(false), reviewing=ref(false), busy=ref(false), text=ref(''), hint=ref('')
const excerpts=ref<Record<string,string>>({})
const audience=ref('学生')
const owner=ref(''), section=ref<HTMLElement>(), consent=ref(false)
const source=ref<Record<string,string>>({}), values=ref<Record<string,string>>({}), conflicts=ref<string[]>([])
const initial=ref<Record<string,string>>({}), perGroup=ref(false)
const labels:Record<string,string>={title:'活动名称',place:'活动地点',date:'活动日期',start:'开始时间',end:'结束时间',deadline:'报名截止',capacity:'人数上限',team:'每组最多几人',devices:'电脑（台）',assistants:'助教（人）'}
const questions:Record<string,string>={title:'活动叫什么名字？',place:'在哪个场馆举办？',date:'具体是哪一天？',start:'几点开始？',end:'几点结束？',deadline:'最晚什么时候可以报名？',capacity:'一共接收多少人？',team:'每组最多几人？',devices:'需要多少台电脑？',assistants:'需要几位助教？'}
const required=['title','place','capacity','date','start','end','deadline']
const groups=[{name:'活动信息',keys:required.slice(0,3)},{name:'时间安排 · 北京时间',keys:required.slice(3)},{name:'筹备需求 · 选填',keys:['team','devices','assistants']}]
const types:Record<string,string>={date:'date',start:'time',end:'time',deadline:'datetime-local'}
const now=()=>Math.floor((s.synced+performance.now())/1000)
const day=(offset:number)=>new Date((now()+28800+offset*86400)*1000).toISOString().slice(0,10)
const seconds=(time:string)=>Date.parse(time+'+08:00')/1000
let pending:AbortController|undefined, sequence=0
const ownAccount=()=>s.role==='club' && !sessionStorage.getItem('zx-grant')
function cancel(){
 sequence++
 pending?.abort();pending=undefined;busy.value=false
}
function reset(){
 cancel()
 text.value=hint.value=owner.value=''
 excerpts.value={};values.value={};initial.value={};source.value={};conflicts.value=[]
 consent.value=reviewing.value=perGroup.value=false
}
function close(){
 if(!opened.value)return
 opened.value=false;reset();emit('exit')
}
onDeactivated(close);onUnmounted(close)
watch(()=>[s.user,s.role],close)
function open(raw=''){
 if(!ownAccount() || opened.value)return
 reset()
 owner.value=s.user
 audience.value='学生'
 text.value=raw
 opened.value=true
}
defineExpose({open,close})
function sample(){
 text.value=['活动名称：数据库实践课','活动时间：'+day(7)+' 14:00–16:00','地点：文理楼',
 '人数：16人，每组2人，电脑8台，助教1人','报名截止：'+day(6)+' 18:00'].join('\n')
}
function top(){
 void nextTick(()=>section.value?.scrollIntoView({block:'start'}))
}
watch(text,()=>{consent.value=false;hint.value='';if(busy.value)cancel()},{flush:'sync'})
function review(cloud?:Record<string,string>){
 if(!ownAccount()||s.user!==owner.value || !opened.value)return
 window.dispatchEvent(new Event('zx-stop-mic'))
 const parsed=parseNotice(text.value,now(),s.venues.map(v=>v.name),cloud)
 excerpts.value=cloud||{}
 initial.value={...parsed.values};source.value=parsed.evidence
 values.value={...parsed.values};conflicts.value=[...parsed.conflicts]
 for(const k of conflicts.value) values.value[k]=''
 reviewing.value=true;manual.value=false;perGroup.value=false;hint.value='';top()
}
async function ask(){
 if(!consent.value||busy.value||!ownAccount()||!text.value.trim()||text.value.length>800)return
 const rev=++sequence
 pending=new AbortController()
 busy.value=true;hint.value=''
 try{
  const {data}=await http.post('/api/notice-draft',form({text:text.value,consent:'1'}),{signal:pending.signal,timeout:45000})
  if(rev===sequence)review(data.fields)
 }catch(error){
  if(rev===sequence){
   const status=(error as {response?:{status:number}}).response?.status
   hint.value=status===400?'请先去掉个人资料、联系方式、链接和凭证。':'这次没能请小知整理。原文已保留，可以在本机整理或重试。'
   consent.value=false
  }
 }finally{if(rev===sequence){pending=undefined;busy.value=false}}
}
function edited(key:string){
 manual.value=true
 if(values.value[key]?.trim())conflicts.value=conflicts.value.filter(k=>k!==key)
}
const site=computed(()=>s.venues.find(v=>v.name===values.value.place))
const output=computed<NoticeForm>(()=>{
 const v=values.value
 return {title:v.title?.trim(),place:v.place,capacity:Number(v.capacity),starts:v.date+'T'+v.start,
 ends:v.date+'T'+v.end,deadline:v.deadline,team:v.team||'',devices:v.devices||'',assistants:v.assistants||'',perGroup:perGroup.value}
})
const plan=computed(()=>requirements(output.value,output.value.capacity))
const missing=computed(()=>[...new Set([...required.filter(k=>!values.value[k]?.trim()),...conflicts.value])])
const issues=computed(()=>{
 const d=output.value
 if(missing.value.length)return questions[missing.value[0]]
 if(d.title.length>160)return '请将活动名称精简到 160 字以内。'
 if(!site.value||site.value.availability!=='open')return '请选择可用的活动地点。'
 if(!/^[1-9]\d{0,4}$/.test(values.value.capacity)||d.capacity>10000)return '人数请填 1 至 10000 的整数。'
 if(site.value.seats&&d.capacity>site.value.seats)return '这个地点最多可报 '+site.value.seats+' 人，请换地点或调整名额。'
 if(![d.starts,d.ends,d.deadline].every(t=>Number.isFinite(seconds(t))))return '请核对日期和时间。'
 if(seconds(d.starts)>=seconds(d.ends))return '结束须晚于开始。跨天活动请用手动新建。'
 if(seconds(d.deadline)>seconds(d.starts))return '报名截止不能晚于活动开始。'
 if(seconds(d.deadline)<=now())return '报名时间已过，请重新确认日期。'
 if(s.catalog.some(e=>e.phase==='live'&&e.place===d.place&&e.starts<seconds(d.ends)&&seconds(d.starts)<e.ends))
   return '这个时段场馆已有活动，请更换地点或时间。'
 return plan.value.issue
})
function explain(k:string){
 const quote=source.value[k], suggestion=excerpts.value[k]
 const modification=conflicts.value.includes(k)?'请确认 · ':values.value[k]!==initial.value[k]?'手动调整 · ':''
 if(suggestion && text.value.includes(suggestion) && (!quote || quote.includes(suggestion) || suggestion.includes(quote)))return modification+'小知摘录「'+suggestion+'」'
 return modification+(quote?'原文「'+quote+'」':'原文未指定')
}
function focusMissing(){
 const first=section.value?.querySelector<HTMLElement>('[data-key="'+missing.value[0]+'"]')
 first?.focus()
}
const manual=ref(false)
async function revise(){
 const rev=sequence
 if((manual.value||perGroup.value)&&!await ElMessageBox.confirm('重新整理会清除手动调整的字段与分组核对设置。仍要返回修改原文吗？','保留手动修改？',{confirmButtonText:'回去改原文',cancelButtonText:'保留修改'}).catch(()=>false))return
 if(sequence!==rev||!opened.value)return
 reviewing.value=false;consent.value=false;top()
}
async function accept(){
 const rev=sequence
 if(issues.value||busy.value)return
 if(props.replaceDraft && !await ElMessageBox.confirm('带入后将替换正在填写的内容，原活动记录不会改变。','替换当前表单？',{confirmButtonText:'替换表单',cancelButtonText:'继续核对'}).catch(()=>false))return
 if(sequence!==rev||!ownAccount()||!opened.value||owner.value!==s.user||issues.value)return
 emit('apply',{...output.value});close()
}
</script>
<template>
 <el-drawer :model-value="opened" @update:model-value="(v:boolean)=>{if(!v)close()}" append-to-body destroy-on-close
  size="min(610px,100vw)" :close-on-click-modal="false" class="notice-drawer" :title="reviewing?'核对活动安排':'从通知填写活动'">
  <div ref="section" class="paper">
   <template v-if="!reviewing">
    <div class="intro"><ScanText :size="28"/><div><h3>把通知发给我</h3><p>拍一张海报，粘贴文字，或说说想办的活动。</p></div></div>
    <div class="tools" v-if="!busy">
     <ImageReader :limit="800" v-model="text"/>
     <Dictation :limit="800" :disabled="busy" v-model="text"/>
    </div>
    <textarea aria-label="通知原文" :disabled="busy" v-model="text" maxlength="800" rows="8" placeholder="例如，数据库实践课，周五下午在文理楼，16 名学生，每组 2 人，需要 8 台电脑。"></textarea>
    <div class="line">
     <el-button v-if="!text" link type="primary" @click="sample">试用一份示例通知</el-button>
     <el-button v-else link :disabled="busy" @click="text=''">清空文字</el-button>
     <span>{{text.length}} / 800</span>
    </div>
    <p v-if="text.length>800" role="alert">请删减到 800 字以内再整理。</p>
    <section class="privacy">
     <h4>如何整理这份通知？</h4>
     <p>默认在本机提取文字中的时间、地点与人数。图片留在浏览器里。请先删去姓名、电话、学号和票码。</p>
     <label><input type="checkbox" v-model="consent" :disabled="busy||!text.trim()"/>允许小知将上方文字发送到云端辅助整理这一次</label>
    </section>
    <p role="status">{{busy?'正在整理通知，请稍候…':hint}}</p>
   </template>
   <template v-else>
    <details><summary>查看通知原文</summary><pre>{{text}}</pre></details>
    <button v-if="missing.length" type="button" class="ask" @click="focusMissing"><CircleHelp :size="20"/><b>还有 {{missing.length}} 项待确认 · {{issues}}</b><ArrowRight :size="16"/></button>
    <section v-for="g in groups" :key="g.name">
     <h4>{{g.name}}</h4>
     <div class="notice-fields">
      <div v-for="k in g.keys" :key="k" :class="{wide:['title'].includes(k),unresolved:missing.includes(k)}">
       <label>{{labels[k]}}
        <select v-if="k==='place'" :data-key="k" v-model="values[k]" @change="edited(k)">
         <option disabled value="">选择场馆</option>
         <option v-for="v in s.venues" :key="v.name" :disabled="v.availability!=='open'" :value="v.name">{{v.name}}{{v.seats?' · '+v.seats+' 人':''}}</option>
        </select>
        <input v-else :data-key="k" v-model="values[k]" :type="types[k]||'text'" @input="edited(k)"
         :inputmode="['capacity','team','devices','assistants'].includes(k)?'numeric':undefined"
         :placeholder="required.includes(k)?'请补充':'按需填写'"/>
       </label>
       <small>{{explain(k)}}<button type="button" v-if="conflicts.includes(k)&&!required.includes(k)" @click="manual=true;conflicts=conflicts.filter(x=>x!==k)">本次不需要</button></small>
       <small v-if="excerpts[k]&&text.includes(excerpts[k])&&!explain(k).includes('小知摘录')">小知摘录「{{excerpts[k]}}」</small>
      </div>
     </div>
    </section>
    <label class="resource"><input type="checkbox" v-model="perGroup"/>按每组一台电脑核对数量</label>
    <div class="preview">
     <h4><FilePenLine :size="16"/>带入后会发生什么</h4>
     <p v-if="plan.groups>0">按 {{output.capacity}} 人满额计算，共 {{plan.groups}} 组{{output.capacity%Number(output.team)?'，最后一组不足满组':''}}。</p>
     <div v-if="output.perGroup&&plan.groups>0&&output.devices&&output.capacity>0" class="coverage">
      <div class="line"><b>电脑需求</b><span>计划 {{output.devices}} 台 / 需要 {{plan.groups}} 台</span></div>
      <div class="bar"><i :style="{width:Math.min(100,Number(output.devices)*100/plan.groups)+'%'}"></i></div>
      <div v-if="plan.groups>Number(output.devices)&&Number(output.devices)>0&&plan.groups<=10000" class="choices">
       <button @click="values.devices=String(plan.groups);edited('devices')">按 {{plan.groups}} 台筹备</button>
       <button @click="values.capacity=String(Number(output.devices)*Number(output.team));edited('capacity')">名额调至 {{Number(output.devices)*Number(output.team)}} 人</button>
      </div>
     </div>
     <p v-if="plan.tasks.length">保存草稿时，筹备页将新增 {{plan.tasks.length}} 项待办。未自动分组、预订设备或指派人员。</p>
     <div class="views" role="group" aria-label="查看不同身份的安排">
      <button type="button" v-for="role in ['学生','筹备人','签到员']" :key="role" :aria-pressed="role===audience" @click="audience=role">{{role}}</button>
     </div>
     <div class="audience" aria-live="polite">
      <p v-if="audience==='学生'">发布后可报名「{{output.title||'名称待定'}}」 · {{output.place||'地点待定'}} · {{output.capacity||'待定'}} 个名额。报名截止 {{output.deadline?.replace('T',' ')||'待定'}}。</p>
      <p v-else-if="audience==='筹备人'">{{plan.tasks.length?'待落实 · '+plan.tasks.join('，'):'没有附加筹备项。'}} 保存草稿后可在活动详情进入筹备。</p>
      <p v-else>活动计划在{{output.place||'待定地点'}}举行，{{values.date||'日期待定'}} {{values.start||'待定'}} 至 {{values.end||'待定'}}。签到入口和开放时间需另行设置。</p>
     </div>
    </div>
   </template>
  </div>
  <template #footer>
   <div class="foot">
    <template v-if="!reviewing">
     <span>整理不会发布活动</span>
     <el-button v-if="busy" @click="cancel">停止整理</el-button>
     <el-button v-else type="primary" :disabled="!text.trim()||text.length>800" @click="consent?ask():review()">{{consent?'请小知整理':'在本机整理'}}</el-button>
    </template>
    <template v-else>
     <p class="status" role="status" :class="{ok:!issues}"><CheckCircle2 v-if="!issues" :size="16"/>{{issues||'已补齐，带入后仍需手动保存。'}}</p>
     <el-button @click="revise">改原文</el-button>
     <el-button type="primary" :disabled="!!issues" @click="accept">带入新建活动</el-button>
    </template>
   </div>
  </template>
 </el-drawer>
</template>
<style scoped>
.paper,.foot{font-size:14px;line-height:1.6;color:var(--el-text-color-primary)}
.paper{display:grid;gap:16px;min-width:0;grid-template-columns:minmax(0,1fr)}
.intro,.tools,.line,.ask,h4,.foot,.status{display:flex;align-items:center;gap:10px}
.intro svg,.preview svg{color:var(--el-color-primary);flex:none}
h3,h4,p{margin:0}
h3{font-size:19px}
h4{font-size:15px;margin-bottom:9px}
p,small,.foot span,.line{color:var(--muted)}
.tools,.foot{flex-wrap:wrap}
.tools :deep(.dictation){margin:0}
.line{justify-content:space-between;font-size:13px;margin-top:-10px}
.line .el-button{padding:0}
textarea,.notice-fields input,.notice-fields select{display:block;box-sizing:border-box;border:1px solid var(--line);border-radius:10px;background:var(--surface);color:inherit;font:inherit;padding:9px 11px;width:100%;min-width:0}
textarea{resize:vertical;line-height:1.85;font-size:15px}
textarea:focus,.notice-fields :focus-visible{outline:2px solid var(--el-color-primary);outline-offset:1px}
.privacy,.preview,.ask{background:var(--el-fill-color-light);border:0;padding:16px;border-radius:14px}
.privacy label,.resource{display:flex;align-items:flex-start;gap:7px}
.privacy label{margin-top:12px}
input[type=checkbox]{width:16px;height:16px;flex:none;margin-top:3px;accent-color:var(--el-color-primary)}
.ask{text-align:left;background:var(--el-color-primary-light-9);color:var(--el-color-primary);cursor:pointer}
.ask svg{flex:none}
.notice-fields{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px 14px}
.notice-fields input,.notice-fields select{margin-top:4px}
.notice-fields .wide{grid-column:1/-1}
.notice-fields label,.paper>section,.notice-fields>div{margin:0;padding:0;min-width:0}
.notice-fields label{display:block;font-size:13px;font-weight:500}
.notice-fields input,.notice-fields select{font-size:15px;font-weight:550}
.paper h4{color:var(--el-color-primary);letter-spacing:.02em}
.views{display:flex;gap:3px;padding:3px;border:1px solid var(--line);border-radius:10px;margin:12px 0 8px}
.views button{cursor:pointer;flex:1;color:var(--muted);background:none;border:0;padding:6px 0;line-height:1.5}
.views button[aria-pressed=true]{background:var(--surface);border-radius:7px;color:var(--el-color-primary);font-weight:600}
.audience{overflow-wrap:anywhere}
.coverage{margin:12px 0 14px}
.coverage .line{margin:0}
.bar{display:flex;background:var(--el-border-color);height:7px;border-radius:6px;overflow:hidden;margin:7px 0}
.bar i{background:var(--el-color-primary)}
.choices{display:flex;flex-wrap:wrap;gap:6px}
.choices button{padding:7px 10px;border:1px solid var(--line);background:var(--surface);color:var(--el-color-primary);border-radius:8px;cursor:pointer}
.paper>section.privacy{padding:16px}
.paper .preview p+p{margin-top:6px}
.notice-fields:has([data-key=team]){grid-template-columns:repeat(3,minmax(0,1fr))}
.notice-fields .unresolved input,.notice-fields .unresolved select{border-color:var(--el-color-warning)}
.notice-fields small{display:block;font-size:12px;overflow-wrap:anywhere;margin-top:3px}
.notice-fields small button{background:none;border:0;color:var(--el-color-primary);cursor:pointer}
summary{cursor:pointer;color:var(--el-color-primary)}
pre{white-space:pre-wrap;overflow-wrap:anywhere;font:inherit}
.foot{justify-content:flex-end;border-top:1px solid var(--line);padding-top:12px}
.foot span{margin-right:auto;font-size:13px}
.foot .el-button{margin:0;height:39px}
.status{color:var(--el-color-danger);text-align:left;flex:1 0 100%;font-size:13px}
.status.ok{color:var(--el-color-success)}
@media(max-width:430px){.notice-fields,.notice-fields:has([data-key=team]){grid-template-columns:minmax(0,1fr)}.paper{gap:12px}.foot{gap:5px}.foot .el-button{padding:0 10px}.foot span{font-size:12px}}
</style>
