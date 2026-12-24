<script setup lang="ts">
import {computed, onDeactivated, ref, shallowRef, onBeforeUnmount} from 'vue'
import {useCampus} from '../services/store'
import {useRouter} from 'vue-router'
import {BookOpen,ArrowRight,ChevronRight,Check,Compass} from 'lucide-vue-next'
import {lessons,workshops} from '../services/learning'
import HelpDesk from './HelpDesk.vue'
import StudyLab from './StudyLab.vue'
import {meterLookup} from '../services/agentJourney'
import type {Geo} from '../services/geo'
import {shanghai} from '../services/places'
const s=useCampus(),router=useRouter()
const props=defineProps<{now:number;draftBusy:boolean}>()
const emit=defineEmits<{draft:[text:string]}>()
const visible=ref(false),topic=ref(0),step=ref(0),answer=ref(-1),done=ref(false),helped=ref(false)
const busy=ref(false),error=ref(false),geo=shallowRef<Geo>()
const testing=ref(false)
const lesson=computed(()=>lessons[topic.value])
const question=computed(()=>lesson.value.steps[step.value])
const right=computed(()=>answer.value===question.value.correct)
const distance=computed(()=>geo.value&&meterLookup(geo.value))
const stale=computed(()=>error.value||!s.updated||Math.abs(props.now-s.updated/1000)>90)
const options=computed(()=>visible.value&&!busy.value&&!stale.value&&distance.value?
 workshops(topic.value,s.events,s.tickets,props.now,distance.value):[])
let request:AbortController|undefined
function cancel(){request?.abort();visible.value=testing.value=false}
onDeactivated(cancel)
onBeforeUnmount(cancel)
async function refresh(){
 request?.abort()
 const task=request=new AbortController()
 busy.value=true
 error.value=false
 try{
  const [data]=await Promise.all([geo.value||fetch('/assets/campus-geo.json',{signal:task.signal})
   .then(r=>{if(!r.ok)throw Error();return r.json()}),s.load(true)])
  if(task.signal.aborted)return
  if(!Array.isArray(data.pois)||!Array.isArray(data.roads)||!data.points)throw Error()
  geo.value=data
 }catch{if(!task.signal.aborted)error.value=true}
 finally{if(task===request)busy.value=false}
}
function open(){visible.value=true;void refresh()}
function pick(i:number){
 topic.value=i;step.value=0;answer.value=-1;done.value=false;helped.value=false
}
function choose(i:number){answer.value=i;if(!right.value)helped.value=true}
function advance(){
 if(!right.value)return
 if(step.value===0){step.value=1;answer.value=-1}else done.value=true
}
function ask(){
 if(props.draftBusy)return
 visible.value=false
 emit('draft','我在练习「'+lesson.value.skill+'」。请用一个新的生活例子引导我，先问一个问题，等我作答后再解释。')
}
function go(path:string){visible.value=false;void router.push(path)}
</script>
<template>
 <button class="learn-entry" type="button" @click="open">
  <BookOpen :size="19"/><strong>学习与实践</strong><span>{{done?'回看练习':step?'继续第二题':'两道题，找到一次实践机会'}}</span><ArrowRight :size="17"/>
 </button>
 <el-drawer v-model="visible" size="min(100vw, 490px)" title="学习与实践" @close="cancel" append-to-body>
  <div class="lesson">
   <div class="topics"><button v-for="(unit,i) in lessons" :key="unit.name" :aria-pressed="i===topic" @click="i!==topic&&pick(i)">{{unit.name}}</button></div>
   <p class="eyebrow">示例练习　·　{{done?'已完成':step?'02 / 02　换个情境':'01 / 02　想一想'}}</p>
   <h2>{{lesson.skill}}</h2>
   <template v-if="!done">
    <p>{{question.prompt}}</p>
    <button class="answer" v-for="(item,i) in question.answers" :key="step+'-'+i" :aria-pressed="answer===i" :disabled="right" @click="choose(i)"><b>{{'ABC'[i]}}</b>{{item}}<Check v-if="right&&answer===i" :size="18"/></button>
    <p role="status" v-if="answer!==-1" class="explain">{{right?'答对了。'+question.why:'再想想。'+question.hint}}</p>
    <button class="next" v-if="right" @click="advance">{{step?'看看怎么用':'试一道新题'}}<ArrowRight :size="16"/></button>
   </template>
   <div v-else class="explain" role="status">{{helped?'借助提示完成了两道练习。':'两题都在第一次答对了。'}}{{lesson.apply}}<button class="again" @click="pick(topic)">重新练习</button></div>
   <div class="tools">
    <button v-if="topic<2" data-testid="study-open" @click="testing=true">独立检测与次日复测</button>
    <HelpDesk :example="question.prompt"/>
    <button @click="ask" :disabled="draftBusy">请小知出题</button><button @click="go('/knowledge')">打开我的资料</button>
   </div>
   <small>{{draftBusy?'请先处理首页输入框里的草稿。':'小知的提问会先放到首页，确认后再发送。'}}示例练习只保留在本页，独立检测会记录首答。</small>
   <hr/>
   <h3><Compass :size="18"/>接下来可以去哪儿</h3>
   <p v-if="busy">正在核对活动和票夹…</p>
   <p v-else-if="stale">活动信息待核对。<button class="again" @click="refresh">重新查看</button></p>
   <template v-else-if="options.length">
    <button class="event" v-for="e in options" :key="e.id" @click="go('/events?id='+e.id)">
     <span><b>{{e.title}}</b><small>{{e.sample_intro?'体验活动 · ':''}}{{shanghai(e.starts)}} · {{e.place}}</small></span><ChevronRight :size="17"/>
    </button>
    <small>按主题匹配未来七天的活动。已对照相邻票务安排，转场预留 15 分钟。请另核对课表、岗位和到场条件，报名以详情为准。</small>
   </template>
   <p v-else>暂时没找到时间合适的同主题活动。{{lesson.apply}}</p>
   <button class="request" @click="go('/wishes?practice='+topic)">想练这一题，发起共学<ArrowRight :size="17"/></button>
   <small>先看草稿，只有你确认提交才会公开主题。不会附上作答、个人安排或资料。</small>
  </div>
 </el-drawer>
 <StudyLab v-if="visible&&testing" :topic="topic===1?'literature':step?'containment':'boundary'" @close="testing=false"/>
</template>
<style scoped>
.learn-entry,.lesson button{font:inherit;color:inherit;cursor:pointer;border:0;background:transparent;text-align:left}
.learn-entry{display:flex;align-items:center;gap:10px;flex-wrap:wrap;width:100%;padding:13px 16px;margin:-2px 0 18px;background:var(--surface);border:1px solid var(--line);border-radius:14px;font-size:15px}
.learn-entry svg,.learn-entry:hover,.tools button,.lesson .again{color:var(--el-color-primary)}
.learn-entry span{color:var(--muted);font-size:13px}.learn-entry svg:last-child,.answer svg{margin-left:auto}
.lesson{line-height:1.65;font-size:15px;overflow-wrap:anywhere;padding:0 4px 26px}
.topics,.tools,.lesson h3{display:flex;align-items:center;gap:9px;flex-wrap:wrap}
.topics button,.tools button{font-size:14px;font-weight:600;padding:7px 12px;border:1px solid var(--line);border-radius:20px}
.lesson .eyebrow{font-size:13px;letter-spacing:.06em;color:var(--el-color-primary);margin:25px 0 6px}.lesson h2{font-size:22px;line-height:1.4;margin:0}
.answer,.event,.next{width:100%;display:flex;gap:14px;align-items:center}
.lesson .answer,.lesson .event{padding:12px;margin:10px 0;border:1px solid var(--line);border-radius:12px}
.lesson .answer[aria-pressed=true],.lesson button:enabled:hover{border-color:var(--el-color-primary)}
.answer b{color:var(--el-color-primary)}
.lesson .explain,.answer[aria-pressed=true]{background:var(--el-color-primary-light-9)}
.explain{padding:14px;border-radius:10px;margin:16px 0}
.lesson .next,.topics button[aria-pressed=true]{background:#344fbd;color:white}
.lesson .next{justify-content:center;padding:10px;border-radius:10px}
.lesson button:disabled{cursor:default}.tools button:disabled{opacity:.6}
.lesson small{display:block;font-size:13px;color:var(--muted);margin-top:6px}
.tools{margin:22px 0 8px}.event{justify-content:space-between}.event svg{flex:none}
.lesson .request{margin-top:15px;display:flex;align-items:center;gap:8px;color:var(--el-color-primary);padding:8px 0;font-weight:600}
.lesson hr{border:0;border-top:1px solid var(--line);margin:22px 0 16px}.lesson h3{font-size:17px;margin:0}
@media(max-width:520px){.learn-entry span{order:4;flex-basis:100%;padding-left:29px}.topics button,.tools button{padding:6px 9px}}
</style>
