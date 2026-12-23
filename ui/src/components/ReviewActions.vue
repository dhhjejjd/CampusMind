<script setup lang="ts">
import NoticeDraft from './NoticeDraft.vue'
import {planPayload,requirements,type Needs,type NoticeForm} from '../services/noticePlan'
import { ref, computed, nextTick } from 'vue'
import {useRoute} from 'vue-router'
import {watch} from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { http, form } from '../services/http'
import { useCampus, type EventRow } from '../services/store'
const props = defineProps<{ event?: EventRow; poster?:boolean }>()
const s = useCampus(),
  router = useRouter(),
  editing = ref(false),
  busy = ref(false)
const draft = ref({
  title: '',
  place: '',
  capacity: 30,
  starts: '',
  ends: '',
  deadline: '',
  revision: 0,
})
const local = (t: number) =>
  new Date(t * 1000 + 28800000).toISOString().slice(0, 19)
const epoch = (v: string) => Date.parse(v + '+08:00') / 1000
const attempted = ref(false)
const notice=ref<InstanceType<typeof NoticeDraft>>()
const selectedNeeds=ref<Needs>()
const adjustNeeds=ref(false)
const personal=()=>s.role==='club'&&!sessionStorage.getItem('zx-grant')
const prep=computed(()=>selectedNeeds.value?requirements(selectedNeeds.value,draft.value.capacity):undefined)
const replaceDraft=computed(()=>!!checkpoint.value||!!selectedNeeds.value||editing.value&&!!(draft.value.title.trim()||draft.value.place||draft.value.capacity!==30||manualEnd.value||manualDeadline.value))
const site=computed(()=>s.venues.find(v=>v.name===draft.value.place))
const capacityWarning=computed(()=>site.value?.seats&&draft.value.capacity>site.value.seats?'这里最多可报 '+site.value.seats+' 人，请调整名额或换个地点。':'')
const errors = computed(() => {
  const d = draft.value
  return {
    title: d.title.trim() ? '' : '请填写活动名称',
    place: !site.value?'请选择场馆':site.value.availability==='maintenance'?'该场馆暂不可用，请换个地点':'',
    capacity:
      Number.isInteger(d.capacity) && d.capacity > 0 ? capacityWarning.value : '请填写正整数名额',
    time:
      !d.starts || !d.ends || !d.deadline
        ? '请补全时间'
        : epoch(d.ends) <= epoch(d.starts)
          ? '结束时间须晚于开始时间'
          : epoch(d.deadline) > epoch(d.starts)
            ? '报名截止不能晚于活动开始'
            : '',
  }
})
const manualEnd=ref(false),manualDeadline=ref(false)
function moveStart(value:string){
  draft.value.starts=value
  if(!value || props.event) return
  if(!manualEnd.value) draft.value.ends=local(epoch(value)+3600)
  if(!manualDeadline.value) draft.value.deadline=value
}
function preset(field:'deadline'|'ends',minutes:number){
  const d=draft.value
  if(!d.starts)return
  d[field]=local(epoch(d.starts)+minutes*60)
  if(field==='ends')manualEnd.value=true
  else manualDeadline.value=true
}
const duration=computed(()=>Math.round((epoch(draft.value.ends)-epoch(draft.value.starts))/60))
const stamp=(t:number)=>local(t).slice(0,16).replace('T',' ')
function overlaps(place:string,start:number,end:number,id?:number){
 return s.catalog.filter(a=>a.id!==id && a.phase==='live' && a.place===place && a.starts<end && start<a.ends)
}
const nearby=computed(()=>{
 const e=props.event,d=draft.value
 return editing.value?overlaps(d.place,epoch(d.starts),epoch(d.ends),e?.id):e?overlaps(e.place,e.starts,e.ends,e.id):[]
})
const checkpoint=ref<typeof draft.value>()
function remember(){if(!props.event&&draft.value.title.trim())checkpoint.value={...draft.value}}
const pastStart=()=>epoch(draft.value.starts)<=(s.synced+performance.now())/1000
const step=ref(0)
const basicInvalid=computed(()=>errors.value.title||errors.value.place||errors.value.capacity)
function forward(){
 attempted.value=true
 if(step.value===0?basicInvalid.value:errors.value.time)return
 attempted.value=false
 step.value=Math.min(2,step.value+1)
}
function begin() {
  step.value=0
  if(props.event||!checkpoint.value){
    manualEnd.value=manualDeadline.value=false
    selectedNeeds.value=undefined
  }
  attempted.value = false
  const e = props.event,
    t = e?.starts ?? Math.ceil((s.synced+performance.now()) / 3600000 + 24) * 3600
  draft.value = {
    revision: e?.revision ?? 0,
    title: e?.title ?? '',
    place: e?.place ?? '',
    capacity: e?.capacity ?? 30,
    starts: local(t),
    ends: local(e?.ends ?? t + 3600),
    deadline: local(e?.deadline ?? t),
  }
  const requested=!e&&route.path==='/events'&&route.query.create==='1'?s.venues.find(v=>v.name===route.query.venue&&v.availability==='open'):undefined
  if(!e&&checkpoint.value){
   draft.value={...checkpoint.value}
   if(requested&&requested.name!==draft.value.place)ElMessage.info('已保留上次草稿。若要换场，请在场馆栏重新选择。')
  }else if(requested){
   draft.value.place=requested.name
   draft.value.capacity=Math.min(30,requested.seats??30)
  }
  editing.value = true
}
function importPoster(raw=''){
 if(!props.event&&personal())notice.value?.open(raw)
}
function applyNotice(n:NoticeForm){
 const {team,devices,assistants,perGroup,...fields}=n
 adjustNeeds.value=false
 selectedNeeds.value={team,devices,assistants,perGroup}
 draft.value={...fields,revision:0}
 checkpoint.value=undefined
 manualEnd.value=manualDeadline.value=true
 attempted.value=false
 step.value=2
 editing.value=true
}
function exited(){
 if(!editing.value&&!props.poster&&route.path==='/events'&&route.query.notice==='1')router.replace('/events')
}
defineExpose({importPoster})
async function act(action: string) {
  if (busy.value) return
  const e = props.event,
    d = draft.value
  const edit = action === 'edit' || action === 'create'
  const labels: Record<string, string> = {
    submit: '提交审核',
    reject: '退回修改',
    approve: '批准发布',
    create: '保存草稿',
    edit: '保存修改',end:'结束活动',withdraw:'取消活动',
  }
  const payload: Record<string, unknown> = edit
    ? {
        ...d,
        id: e?.id,
        title: d.title.trim(),
        starts: epoch(d.starts),
        ends: epoch(d.ends),
        deadline: epoch(d.deadline),
      }
    : { id: e?.id, revision: e?.revision }
  if (edit) {
    attempted.value = true
    if (Object.values(errors.value).some(Boolean)){step.value=basicInvalid.value?0:1;return}
  }
  if(action==='create'&&selectedNeeds.value){
    if(prep.value?.issue||!personal()||epoch(d.deadline)<=(s.synced+performance.now())/1000){
     ElMessage.warning(prep.value?.issue||'请核对报名时间和当前社团身份。');return
    }
    Object.assign(payload,planPayload(selectedNeeds.value))
  }
  busy.value = true
  try {
    if (action === 'reject') {
      const result: unknown = await ElMessageBox.prompt(
        '「'+e?.title+'」请说明需要调整的内容',
        '退回修改',
        {
          inputType: 'textarea',
          inputValidator: (v) =>
            (!!v?.trim() && v.trim().length <= 400) ||
            '请填写 1 至 400 字的意见',
          confirmButtonText: '确认退回',
        },
      ).catch(() => null)
      if (
        !result ||
        typeof result !== 'object' ||
        !('value' in result) ||
        typeof result.value !== 'string'
      )
        return
      payload.reason = result.value.trim()
    } else if (!edit) {
      const ok = await ElMessageBox.confirm(
        (action==='withdraw'?'取消后现有票据将失效，已报名人员会收到通知。':action==='end'?'结束后将关闭报名和签到。':'')+'「' + e?.title + '」 · ' + e?.place + ' · ' + e?.capacity + ' 人 · '+stamp(e!.starts)+' 至 '+stamp(e!.ends)+(nearby.value.length?'。同场馆还有 '+nearby.value.length+' 场时间重叠，请核对场地。':''),
        labels[action],
        { confirmButtonText: '确认' + labels[action] },
      ).catch(() => false)
      if (!ok) return
    }
    if(!edit&&(!props.event||props.event.id!==e?.id||props.event.revision!==payload.revision||props.event.phase!==e?.phase)){
      ElMessage.warning('申请已更新，请重新核对后操作');return
    }
    const { data } = await http.post('/api/' + action, form(payload))
    checkpoint.value=undefined
    selectedNeeds.value=undefined
    editing.value = false
    ElMessage.success(labels[action] + '成功')
    await s.load(true)
    if (action === 'create') await router.push('/events?id=' + data.id)
  } catch {
    await s.load(true)
  } finally {
    busy.value = false
  }
}
const route=useRoute()
watch(editing,open=>{
 if(!open&&!props.event&&!props.poster&&route.path==='/events'&&route.query.create==='1')router.replace('/events')
})
watch(()=>route.fullPath,()=>{
 if(!props.event)notice.value?.close()
 if(route.path!=='/events'&&editing.value){remember();editing.value=false;return}
 if(!props.event&&!props.poster&&s.role==='club'&&route.path==='/events'&&route.query.create==='1'){
  if(route.query.notice==='1'&&personal())void nextTick(()=>importPoster())
  else begin()
 }
},{immediate:true})
</script>
<template>
  <el-button v-if="!event&&!poster" type="primary" @click="begin">新建活动</el-button>
  <section v-else-if="event" class="review">
    <h3 v-if="event.phase==='pending'">{{s.role==='admin'?'发布前核对':'已提交，等待校方审核'}}</h3>
    <dl class="audit-facts">
      <dt>主办账号</dt><dd>{{event.owner}}</dd>
      <dt>报名截止</dt><dd>{{stamp(event.deadline)}}</dd>
      <dt>签到账号</dt><dd>{{event.gate_user || '待配置'}}</dd>
    </dl>
    <p class="notice" v-if="!editing && ['draft','pending','rejected'].includes(event.phase)&&nearby.length">同场馆时段重叠，请核对房间或分区。{{nearby.map(a=>a.title).join('、')}}</p>
    <el-alert
      v-if="s.reviews[event.id]"
      :title="s.reviews[event.id]"
      type="warning"
      :closable="false"
    />
    <div
      class="actions"
      v-if="s.role === 'club' && ['draft', 'rejected'].includes(event.phase)"
    >
      <el-button @click="begin">修改申请</el-button
      ><el-button type="primary" :disabled="busy" @click="act('submit')"
        >提交审核</el-button
      >
    </div>
    <div
      class="actions"
      v-else-if="s.role === 'admin' && event.phase === 'pending'"
    >
      <el-button :disabled="busy" @click="act('reject')">退回修改</el-button>
      <el-button type="primary" :disabled="busy" @click="act('approve')"
        >批准发布</el-button
      >
    </div>
    <details v-if="!['ended','cancelled'].includes(event.phase)" style="margin-top:12px">
      <summary style="cursor:pointer">场次管理</summary>
      <div class="actions">
        <el-button v-if="s.role==='admin'" @click="begin">调整时间、场地与容量</el-button>
        <el-button v-if="event.phase==='live'" :disabled="busy" @click="act('end')">结束活动</el-button>
        <el-button type="danger" plain :disabled="busy" @click="act('withdraw')">取消活动</el-button>
      </div>
    </details>
  </section>
  <NoticeDraft v-if="!event&&s.role==='club'" ref="notice" :replace-draft="replaceDraft" @apply="applyNotice" @exit="exited"/>
  <el-dialog
    v-model="editing" @close="!busy&&remember()"
    append-to-body
    :title="event ? '修改申请' : '新建活动'"
    width="min(610px,94vw)" :close-on-click-modal="false" :close-on-press-escape="!busy" :show-close="!busy"
    top="6vh"
  >
    <el-form label-position="top" class="event-application" :disabled="busy" @submit.prevent>
      <ol class="apply-steps" aria-label="申请步骤">
        <li v-for="(name,i) in ['基本信息','活动时间','核对信息']" :key="name" :aria-current="step===i?'step':undefined" :class="{done:i<step}"><b>{{i<step?'✓':i+1}}</b>{{name}}</li>
      </ol>
      <div v-show="step===0">
      <el-button v-if="!event&&personal()" type="primary" plain @click="importPoster()">从通知填写</el-button>
      <p v-if="!event" class="help">
        先存草稿，再提交审核。保存后活动名称不可修改。
      </p>
      <el-form-item label="活动名称" :error="attempted ? errors.title : ''"
        ><el-input
          v-model="draft.title"
          maxlength="160"
          :disabled="!!event"
          placeholder="请输入活动名称"
      /></el-form-item>
      <div class="venue-line"><el-form-item label="场馆" :error="attempted ? errors.place : ''"
        ><el-select v-model="draft.place" filterable placeholder="选择场馆"
          ><el-option
            v-for="v in s.venues"
            :key="v.id"
            :label="v.name"
            :disabled="v.availability==='maintenance'"
            :value="v.name" /></el-select
      ></el-form-item>
      <el-form-item label="人数上限" :error="attempted ? errors.capacity : ''"
        ><el-input-number
          v-model="draft.capacity"
          :min="1"
          :max="10000"
          :precision="0"
      /></el-form-item>
      </div>
      <div v-if="site" class="site-tip" role="status">
        <span>{{site.availability==='maintenance'?'暂不可用':capacityWarning|| (site.seats?'此处报名上限 '+site.seats+' 人，实际使用请向场馆确认。':'实际使用请向场馆确认。')}}</span>
        <el-button v-if="capacityWarning" plain size="small" @click="draft.capacity=site.seats!">改为 {{site.seats}} 人</el-button>
      </div>
      </div>
      <div v-show="step===1">
      <div class="schedule">
        <strong>活动安排 · 北京时间</strong>
        <label>活动开始<input type="datetime-local" step="1" :value="draft.starts" @input="moveStart(($event.target as HTMLInputElement).value)"/></label>
        <label>活动结束<input type="datetime-local" step="1" v-model="draft.ends" @input="manualEnd=true"/></label>
        <div class="presets"><button type="button" v-for="n in [60,90,120]" :key="n" :disabled="!draft.starts" :aria-pressed="duration===n" @click="preset('ends',n)">{{n}} 分钟</button></div>
        <label>报名截止<input type="datetime-local" step="1" v-model="draft.deadline" @input="manualDeadline=true"/></label>
        <div class="presets"><button type="button" v-for="(text,i) in ['开始时','提前 1 小时','提前 1 天']" :key="text" :disabled="!draft.starts" @click="preset('deadline',-[0,60,1440][i])">{{text}}</button></div>
        <p class="notice" v-if="!errors.time&&nearby.length">同场馆另有 {{nearby.length}} 场时间重叠，请核对房间或分区。{{nearby.map(a=>a.title).join('、')}}</p>
      </div>
      <p v-if="errors.time" role="alert" class="invalid">{{errors.time}}</p>
      </div>
      <section v-if="step===2" class="final-check">
        <h3>{{draft.title}}</h3>
        <dl class="audit-facts"><dt>活动场馆</dt><dd>{{draft.place}}</dd>
        <dt>人数上限</dt><dd>{{draft.capacity}} 人</dd>
        <dt>报名截止</dt><dd>{{draft.deadline.replace('T',' ')}}</dd>
        <dt>活动开始</dt><dd>{{draft.starts.replace('T',' ')}}</dd>
        <dt>活动结束</dt><dd>{{draft.ends.replace('T',' ')}}</dd></dl>
        <div v-if="selectedNeeds&&prep" class="site-tip">
          <span v-if="prep.tasks.length">另存为筹备待办 · {{prep.tasks.join('，')}}。设备与人员尚未落实。</span>
          <span v-else>已带入核对后的通知内容。</span>
          <el-button size="small" @click="adjustNeeds=true">调整筹备</el-button>
        </div>
        <div v-if="selectedNeeds&&adjustNeeds" class="needs">
         <label>每组最多几人<input :disabled="busy" v-model="selectedNeeds.team" inputmode="numeric"/></label>
         <label>电脑（台）<input :disabled="busy" v-model="selectedNeeds.devices" inputmode="numeric"/></label>
         <label>助教（人）<input :disabled="busy" v-model="selectedNeeds.assistants" inputmode="numeric"/></label>
         <label><input type="checkbox" :disabled="busy" v-model="selectedNeeds.perGroup"/>每组一台电脑</label>
        </div>
        <p v-if="prep?.issue" class="invalid" role="alert">{{prep.issue}}</p>
        <p v-if="nearby.length" class="notice">同场馆时段重叠：{{nearby.map(e=>e.title).join('、')}}</p>
        <p v-if="pastStart()" class="notice">开始时间已过，请返回调整。</p>
        <p>以上时间均为北京时间。保存后仍需在活动详情中提交审核。</p>
      </section>
    </el-form>
    <template #footer>
      <el-button :disabled="busy" @click="step?step--:editing=false">{{step?'上一步':'取消'}}</el-button>
      <el-button v-if="step<2" type="primary" @click="forward">{{step===0?'下一步':'核对信息'}}</el-button>
      <el-button v-else type="primary" :disabled="!!prep?.issue" :loading="busy" @click="act(event ? 'edit' : 'create')">{{ event ? '保存修改' : '保存草稿' }}</el-button>
    </template>
  </el-dialog>
</template>
<style scoped>
.audit-facts{display:grid;grid-template-columns:6em 1fr;gap:8px}
.audit-facts dt{color:var(--el-text-color-secondary)}
.audit-facts dd{margin:0;overflow-wrap:anywhere}
.schedule{background:var(--el-fill-color-light);border-radius:14px;padding:14px;display:grid;gap:8px}
.schedule label{margin:0;color:var(--el-text-color-regular)}
.venue-line{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:14px}
.presets{display:flex;justify-content:flex-end;gap:6px;flex-wrap:wrap}
.presets button{font:inherit;font-size:13px;background:var(--el-bg-color);color:var(--el-text-color-primary);border:1px solid var(--el-border-color);padding:6px 10px;border-radius:9px;cursor:pointer}
.presets button:hover,.presets button[aria-pressed=true]{background:var(--el-color-primary-light-9);color:var(--el-color-primary);border-color:currentColor}
.notice{padding:10px;border-left:3px solid var(--el-color-warning);background:var(--el-color-warning-light-9);overflow-wrap:anywhere}
.event-application{max-height:calc(88dvh - 150px);overflow:auto;padding:0 5px 8px}
.event-application .schedule input{width:260px;min-width:0;box-sizing:border-box}
@media(max-width:520px){.venue-line{grid-template-columns:1fr;gap:0}.schedule label{grid-template-columns:minmax(0,1fr)}.presets button{padding:8px 6px}.event-application .schedule input{width:100%}}
.help {
  font-size: 13px;
  line-height: 1.6;
  margin: 0 0 12px;
}
.invalid {
  color: var(--el-color-danger);
  font-size: 14px;
  margin: 6px 0;
}
.event-application label {
  margin-bottom: 8px;
}
.event-application input {
  max-width: 100%;
  width: 225px;
}
@media (max-width: 520px) {
  .event-application label {
    display: grid;
    grid-template-columns: 1fr;
    gap: 4px;
  }
  .event-application input {
    width: 100%;
  }
  .event-application {
    max-height: calc(90dvh - 155px);
    overflow-y: auto;
    padding: 0 4px 8px;
  }
}

.review {
  border-top: 1px solid var(--el-border-color);
  margin: 16px 0;
  font-size: 14px;
}
.review .actions {
  margin-top: 12px;
}
label {
  display: flex;
  justify-content: space-between;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
}
input {
  padding: 8px;
  border: 1px solid var(--el-border-color);
  background: var(--el-bg-color);
  color: inherit;
  border-radius: 5px;
}
</style>

<style scoped>
.needs{display:flex;flex-wrap:wrap;gap:8px;margin-top:12px}
.needs label{display:flex;align-items:center;gap:5px}
.needs input:not([type=checkbox]){width:50px;color:inherit;background:var(--surface);border:1px solid var(--line);padding:6px;border-radius:5px}
.site-tip{display:flex;align-items:center;flex-wrap:wrap;gap:8px;font-size:14px;color:var(--muted);line-height:1.6}
.apply-steps{display:flex;list-style:none;padding:0;gap:6px;margin:0 0 20px}
.apply-steps li{flex:1;display:flex;gap:6px;align-items:center;justify-content:center;color:var(--muted);font-size:14px;border-bottom:2px solid var(--line);padding:10px 0}
.apply-steps b{display:grid;place-items:center;border-radius:50%;width:22px;height:22px;background:var(--el-fill-color)}
.apply-steps [aria-current],.apply-steps .done{color:var(--el-color-primary);border-color:currentColor;font-weight:600}
.apply-steps [aria-current] b{background:var(--el-color-primary);color:white}
.final-check{overflow-wrap:anywhere}
.final-check h3{font-size:20px;color:var(--ink)}
.audit-facts{padding:14px;background:var(--el-fill-color-light);border-radius:14px;line-height:1.6;grid-template-columns:5em minmax(0,1fr)}
@media(max-width:540px){.venue-line{grid-template-columns:1fr;gap:0}.apply-steps li{font-size:13px;gap:4px}.schedule input{width:100%;min-width:0;box-sizing:border-box}.presets button{padding:6px}.schedule{padding:10px}.audit-facts{font-size:13px;padding:10px}}
</style>

