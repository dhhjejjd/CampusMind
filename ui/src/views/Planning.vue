<script setup lang="ts">
import { computed, onActivated, onDeactivated, ref, watch } from 'vue'
import {useRoute,useRouter} from 'vue-router'
import draggable from 'vuedraggable'
import { ElMessage, ElMessageBox } from 'element-plus'
import { http, form } from '../services/http'
import { useCampus } from '../services/store'
const s = useCampus(),
  id = ref<number>(),
  view = ref('canvas'),
  q = ref(''),
  stageFilter = ref(''),
  page = ref(1),
  busy = ref(false),
  editable = ref(false),
  error = ref(''),
  objects = ref<any[]>([]),
  papers = ref<any[]>([]),
  stages = ['待办', '进行中', '完成', '归档'],
  drawer = ref(false),
  step = ref(0),
  draft = ref<any>({}),
  slot = ref(0),
  moving = ref(false)
const event = computed(() => s.events.find((e) => e.id === id.value)),
  projectEvents = computed(() =>
    s.events.filter(
      (e: any) =>
        s.role === 'admin' ||
        e.owner === s.user ||
        s.grants.some((g) => g.scope_id === e.owner),
    ),
  )
const historyRows=ref<any[]>([]), focus=ref(''), today=ref(''), saving=ref(false)
let timer=0
function clock(){today.value=new Date(s.synced+performance.now()+28800000).toISOString().slice(0,10)}
onActivated(()=>{clock();timer=window.setInterval(clock,15000)})
onDeactivated(()=>{clearInterval(timer);drawer.value=false;roomDialog.value=false;seq++})
const byId=computed(()=>new Map(objects.value.map(t=>[t.id,t])))
const activeTask=(x:any)=>['待办','进行中'].includes(x.stage)
function overdue(x:any){return !!x.due_day&&activeTask(x)&&x.due_day<today.value}
function blocked(x:any){return !!x.dependency&&byId.value.get(x.dependency)?.stage!=='完成'}
function cyclic(x:any){
 const seen=new Set([draft.value.id])
 while(x){if(seen.has(x.id))return true;seen.add(x.id);x=byId.value.get(x.dependency)}
 return false
}
const chips=computed(()=>[
 {label:'全部',key:'all',test:()=>true},
 {label:'已逾期',key:'late',test:overdue},
 {label:'今天到期',key:'today',test:(t:any)=>activeTask(t)&&t.due_day===today.value},
 {label:'待分配',key:'free',test:(t:any)=>activeTask(t)&&!t.lead?.trim()},
 {label:'等待前置',key:'blocked',test:(t:any)=>activeTask(t)&&blocked(t)}
])
const trail=computed(()=>historyRows.value.filter(h=>h.object_id===draft.value.id))
function describe(h:any){
 if(h.kind==='comment')return h.body
 try{const v=JSON.parse(h.body);return [v.title,v.stage,v.lead||'待分配',v.due_day].filter(Boolean).join(' · ')}catch{return '历史变更'}
}
let seq = 0
async function load() {
  const n = ++seq
  if (!id.value){busy.value=false;return}
  busy.value = true
  error.value = ''
  try {
    const r = await http.get(
      view.value === 'canvas' ? '/canvas.jsp' : '/forum.jsp',
      { params: { event: id.value } },
    )
    if (n !== seq) return
    editable.value = r.data.editable ?? r.data.host
    historyRows.value=r.data.history||[]
    objects.value = r.data.objects || []
    papers.value = (r.data.managed || []).filter(
      (x: any) => x.stage === 'accepted',
    )
  } catch {
    if (n === seq){editable.value=false;error.value = '当前场次的数据无法读取'}
  } finally {
    if (n === seq) busy.value = false
  }
}
const route=useRoute(),router=useRouter()
function requestedEvent(){
 if(route.path!=='/planning'||!route.query.id)return
 const selected=projectEvents.value.find(e=>e.id===Number(route.query.id))
 if(selected && selected.id!==id.value){id.value=selected.id;view.value='canvas';q.value='';stageFilter.value=''}
}
watch(()=>route.query.id,requestedEvent)
onActivated(() => {
  requestedEvent()
  if (!id.value) id.value = projectEvents.value[0]?.id
  else load()
})
watch(projectEvents, (x) => {
  if(id.value&&!x.some(e=>e.id===id.value))id.value=undefined
  if(!id.value)requestedEvent()
  if (!id.value && x[0]) id.value = x[0].id
})
watch([id, view], () => {
  q.value='';stageFilter.value='';focus.value='';roomDialog.value=false
  editable.value=false;objects.value=[];papers.value=[];historyRows.value=[]
  page.value = 1
  drawer.value = false
  load()
})
watch([q, stageFilter,focus], () => (page.value = 1))
const matched = computed(() =>
    (view.value === 'canvas' ? objects.value : papers.value).filter(
      (x) =>
        [x.title,x.lead,x.category,x.author].join(' ').toLowerCase().includes(q.value.trim().toLowerCase()) &&
        (!stageFilter.value || x.stage === stageFilter.value),
    ),
  ),
  filtered=computed(()=>matched.value.filter(x=>view.value!=='canvas'||!focus.value||chips.value.find(c=>c.key===focus.value)?.test(x))),
  paged = computed(() =>
    filtered.value.slice((page.value - 1) * 24, page.value * 24),
  )
watch(filtered,rows=>page.value=Math.min(page.value,Math.max(1,Math.ceil(rows.length/24))))
function edit(x?: any) {
  draft.value = x
    ? { ...x }
    : {
        id: crypto.randomUUID(),
        revision: 0,
        title: '',
        category: '任务',
        stage: '待办',
        lead: '',
        due_day: '',
        dependency: '',
      }
  step.value = 0
  drawer.value = true
}
async function save(x: any) {
  if(x.stage==='完成'&&blocked(x)){ElMessage.warning('请先完成前置任务');return}
  await http.post(
    '/canvas.jsp',
    form({
      ...x,
      event: id.value,
      action: 'save',
      dependency: x.dependency || '',
    }),
  )
  await load()
  ElMessage.success('画布已保存')
}
async function drop(stage: string, e: any) {
  const item = e.added?.element
  if (!item || !editable.value) return
  moving.value = true
  try {
    await save({ ...item, stage })
  } finally {
    moving.value = false
  }
}
const slotPage = ref(0)
watch(id, () => (slotPage.value = 0))
const slotDays = computed(() =>
  event.value ? Math.ceil((event.value.ends - event.value.starts) / 43200) : 1,
)
const slots = computed(() => {
  const e = event.value
  if (!e) return []
  return Array.from(
    {
      length: Math.min(
        24,
        Math.max(
          0,
          Math.ceil((e.ends - e.starts) / 1800) - slotPage.value * 24,
        ),
      ),
    },
    (_, i) => e.starts + (i + slotPage.value * 24) * 1800,
  )
})
function clash(p: any, from: number) {
  const end = from + (p.ends && p.starts ? p.ends - p.starts : 1800),
    pad = Number(p.buffer_min || 0) * 60
  return (
    !event.value ||
    from - pad < event.value.starts ||
    end + pad > event.value.ends ||
    papers.value.some(
      (o) =>
        o.id !== p.id &&
        o.starts &&
        (o.place === p.place || o.author === p.author) &&
        from - pad < o.ends + o.buffer_min * 60 &&
        end + pad > o.starts - o.buffer_min * 60,
    )
  )
}
async function movePaper(e: any, from: number) {
  const p = e.added?.element
  if (!p || moving.value) return
  draft.value = { ...p, place: p.place || event.value!.place }
  slot.value = from
  step.value = 0
  drawer.value = true
}
async function commit(){
 if(saving.value||!editable.value)return
 saving.value=true
 try{await persist()}finally{saving.value=false}
}
async function persist() {
  if (view.value === 'canvas') {
    await save(draft.value)
  } else {
    const p = draft.value
    if (clash(p, slot.value)) return
    if(!await ElMessageBox.confirm('保存后将更新此议题的场馆和时间。', '确认排期').catch(()=>false))return
    await http.post(
      '/forum.jsp',
      form({
        event: id.value,
        action: 'schedule',
        id: p.id,
        revision: p.revision,
        starts: slot.value,
        ends: slot.value + (p.ends && p.starts ? p.ends - p.starts : 1800),
        place: p.place,
        buffer: p.buffer_min || 0,
      }),
    )
    await load()
    ElMessage.success('议题排期已保存')
  }
  drawer.value = false
}
const dragging = ref<any>(),
  time = (n: number) =>
    new Date(n * 1000).toLocaleString('zh-CN', {
      timeZone:'Asia/Shanghai',month: 'numeric',
      day: 'numeric',
      hour: '2-digit',
      minute: '2-digit',
    })
const roomDialog=ref(false),roomFloor=ref(0),roomName=ref(''),roomSaving=ref(false)
const roomEvent=ref<{id:number,venue:string,revision:number}>()
const indoor=computed(()=>s.venues.some(v=>v.name===event.value?.place&&['tdw-library','tdw-east','tdw-halls','tdw-south','tdw-artsci','tdw-yifu'].includes(v.id)))
function editRoom(){const e=event.value;if(!e)return;roomEvent.value={id:e.id,venue:e.place,revision:e.revision};roomFloor.value=e.floor_no||0;roomName.value=e.room_name||'';roomDialog.value=true}
async function saveRoom(){if(!roomEvent.value||roomSaving.value)return;roomSaving.value=true
try{const {id,venue,revision}=roomEvent.value;await http.put('/api/v2/events/'+id+'/room',{venue,revision,floor:roomFloor.value,room:roomFloor.value?roomName.value.trim():''});roomDialog.value=false;await s.load();ElMessage.success('活动楼层已更新')}finally{roomSaving.value=false}}
</script>
<template>
  <div class="pagetitle prep-title">
    <h1>活动筹备</h1><el-button v-if="event" @click="router.push('/events?id='+event.id)">返回活动详情</el-button><el-button v-if="indoor" @click="editRoom">登记活动楼层</el-button>
<el-dialog v-model="roomDialog" title="活动楼层与教室" width="min(420px,94vw)">
<label>楼层<el-select v-model="roomFloor"><el-option :value="0" label="未登记"/><el-option v-for="n in 3" :key="n" :value="n" :label="n+'F'"/></el-select></label>
<label v-if="roomFloor">教室或房间（选填）<el-input v-model="roomName" maxlength="64"/></label>
<template #footer><el-button @click="roomDialog=false">取消</el-button><el-button type="primary" :loading="roomSaving" @click="saveRoom">保存位置</el-button></template></el-dialog>
    <el-button
      v-if="editable && view === 'canvas'"
      type="primary"
      @click="edit()"
      >新增任务</el-button
    >
  </div>
  <section class="panel">
    <div class="filters">
      <el-select v-model="id" :disabled="saving||moving" @change="router.replace({path:'/planning',query:{id}})" filterable placeholder="选择负责的活动"
        ><el-option
          v-for="e in projectEvents"
          :key="e.id"
          :value="e.id"
          :label="e.title" /></el-select
      ><el-input v-model="q" clearable :placeholder="view==='canvas'?'搜索任务、负责人或类型':'搜索议题或作者'"  /><el-select
        v-if="view === 'canvas'"
        v-model="stageFilter"
        clearable
        placeholder="全部状态"
        ><el-option v-for="t in stages" :key="t" :value="t"
      /></el-select>
    </div>
    <div class="segmented" aria-label="筹备视图"><button v-for="o in [{key:'canvas',label:'筹备画布'},{key:'schedule',label:'议题排期'}]" :key="o.key" :aria-pressed="view===o.key" @click="view=o.key; stageFilter=''">{{o.label}}</button></div><el-skeleton v-if="busy" :rows="5" animated /><el-empty
      v-else-if="error || !event"
      :description="error || '暂无可管理场次'"
    />
    <template v-else-if="view === 'canvas'">
    <div class="prep-head">
      <strong>{{event.place}} · {{time(event.starts)}}</strong>
      <span>{{editable?'':'只读 · '}}已完成 {{objects.filter(x=>x.stage==='完成').length}} 项 · 已归档 {{objects.filter(x=>x.stage==='归档').length}} 项</span>
    </div>
    <nav class="prep-filters" aria-label="任务筛选">
      <button v-for="c in chips" :key="c.key" :aria-pressed="(focus||'all')===c.key" @click="focus=c.key">{{c.label}} <b>{{matched.filter(c.test).length}}</b></button>
    </nav>
    <div v-if="!filtered.length" class="empty-prep">
      <span>{{!objects.length?'还没有筹备任务':'当前条件下没有任务'}}</span>
      <el-button v-if="objects.length" link type="primary" @click="focus='';q='';stageFilter=''">重置筛选</el-button>
      <el-button v-else-if="editable" link type="primary" @click="edit()">创建第一项任务</el-button>
    </div>
    <div class="kanban">
      <section v-for="st in stages" :key="st">
        <h3>{{ st }} <small>{{ filtered.filter(x=>x.stage===st).length }}</small></h3>
        <draggable
          :model-value="paged.filter((x) => x.stage === st)"
          item-key="id"
          group="canvas"
          :disabled="!editable || moving"
          @change="drop(st, $event)"
          ><template #item="{ element }"
            ><button @click="edit(element)" :class="{late:overdue(element)}">
              <small
                >{{ element.category }} · {{ element.lead || '待分配' }}</small
              ><strong>{{ element.title }}</strong>
              <small v-if="element.due_day">{{overdue(element)?'已逾期':element.due_day===today&&activeTask(element)?'今天到期':'截止'}} · {{element.due_day}}</small>
              <small v-if="blocked(element)&&activeTask(element)">等待 · {{byId.get(element.dependency)?.title}}</small>
            </button></template
          ></draggable
        >
      </section>
    </div>
    </template><div v-else>
      <p class="muted">
        将已录取议题拖到时段，确认后保存。含缓冲时间的重叠时段以红框标明。
      </p>
      <draggable
        :model-value="paged"
        item-key="id"
        :group="{ name: 'papers', pull: 'clone', put: false }"
        :sort="false"
        :disabled="!editable"
        @start="dragging = paged[$event.oldIndex]"
        @end="dragging = null"
        ><template #item="{ element }"
          ><button
            class="listrow"
            @click="draft = { ...element, place: element.place || event!.place }; slot = element.starts || event!.starts; step = 0; drawer = editable"
          >
            {{ element.title }} ·
            {{ element.starts ? time(element.starts) : '待排期' }}
          </button></template
        ></draggable
      ><el-empty v-if="!papers.length" description="尚无已录取议题" />
      <div v-else>
        <el-pagination
          v-if="slotDays > 1"
          :current-page="slotPage + 1"
          :page-count="slotDays"
          layout="prev,pager,next"
          @current-change="(n: number) => (slotPage = n - 1)"
        />
        <div class="slots">
          <section
            v-for="t in slots"
            :key="t"
            :class="{
              conflict:
                dragging &&
                clash(
                  { ...dragging, place: dragging.place || event!.place },
                  t,
                ),
            }"
          >
            <b>{{ time(t) }}</b
            ><draggable
              :model-value="[]"
              group="papers"
              item-key="id"
              @change="movePaper($event, t)"
              ><template #item="{ element }">{{
                element.title
              }}</template></draggable
            >
          </section>
        </div>
      </div>
    </div>
    <el-pagination
      v-model:current-page="page"
      :page-size="24"
      :total="filtered.length"
      layout="total,prev,pager,next"
    />
  </section>
  <el-drawer
    v-model="drawer"
    :title="view === 'canvas' ? (!editable?'任务详情':draft.revision?'编辑任务':'新增任务') : '议题排期'" 
    size="min(480px,95vw)"
    ><el-steps v-if="editable" :active="step" simple
      ><el-step title="编辑" /><el-step title="确认" /></el-steps
    ><template v-if="step === 0"
      ><label
        >标题<el-input
          v-model="draft.title"
          :readonly="!editable||view === 'schedule'" 
          maxlength="160" /></label
      ><template v-if="view === 'canvas'"
        ><label>负责人<el-input :readonly="!editable" maxlength="64" v-model="draft.lead" /></label>
        <label>截止日期（北京时间）<input class="prep-date" type="date" v-model="draft.due_day" :disabled="!editable"/></label>
        <label>类型<el-select v-model="draft.category" :disabled="!editable"><el-option v-for="t in ['目标','议程','场次','任务','场馆','设备','人员','问题','材料','决定']" :key="t" :value="t"/></el-select></label>
        <label>前置任务<el-select :disabled="!editable" v-model="draft.dependency" clearable filterable placeholder="无前置任务"><el-option v-for="t in objects.filter(x=>x.id!==draft.id)" :disabled="cyclic(t)" :key="t.id" :value="t.id" :label="t.title+' · '+t.stage"/></el-select></label
        ><label
          >状态<el-select :disabled="!editable" v-model="draft.stage"
            ><el-option
              v-for="v in stages"
              :key="v"
              :value="v" /></el-select></label></template
      ><template v-else
        ><label>场馆<el-input v-model="draft.place" /></label
        ><label
          >开始时间<el-select v-model="slot"
            ><el-option
              v-for="v in slots"
              :key="v"
              :value="v"
              :label="time(v)" /></el-select></label></template
      ><el-alert
        v-if="view === 'schedule' && clash(draft, slot)"
        type="error"
        title="时段冲突或超出主活动时间"
      /><el-alert v-if="view==='canvas'&&blocked(draft)" :closable="false" type="warning" title="前置任务尚未完成，暂不能标记完成"/>
      <el-button v-if="editable"
        type="primary"
        :disabled="!draft.title?.trim() || (view==='canvas'&&draft.stage==='完成'&&blocked(draft)) || (view === 'schedule' && clash(draft, slot))"
        @click="step = 1"
        >核对修改</el-button
      ><details v-if="view==='canvas'&&trail.length" class="trail"><summary>变更记录（{{trail.length}}）</summary><p v-for="h in trail" :key="h.revision"><small>{{h.actor}} · {{time(h.created_at)}} · 第 {{h.revision}} 版</small><br>{{describe(h)}}</p></details></template
    ><template v-else
      ><h2>{{ draft.title }}</h2>
      <p>
        {{ view === 'canvas' ? draft.stage : time(slot) + ' · ' + draft.place }}
      </p>
      <p v-if="view==='canvas'">{{draft.category}} · {{draft.lead||'待分配'}} · {{draft.due_day||'未设截止日期'}}<br>前置任务 {{byId.get(draft.dependency)?.title||'无'}}</p>
      <el-button :disabled="saving" @click="step = 0">返回</el-button
      ><el-button type="primary" :loading="saving" @click="commit">保存</el-button></template
    ></el-drawer
  >
</template>
<style scoped>
.prep-head,.prep-filters,.empty-prep{display:flex;align-items:center;gap:10px;flex-wrap:wrap;margin:16px 0}
.prep-head{justify-content:space-between}
.prep-head span,.trail small,.empty-prep{color:var(--muted);font-size:14px}
.prep-filters button,.prep-date{border-radius:10px;border:1px solid var(--line);padding:9px 12px;background:var(--surface);color:inherit;min-height:40px;font:inherit;font-size:14px}
.prep-filters button{cursor:pointer}
.prep-filters button[aria-pressed=true]{background:var(--el-color-primary);border-color:transparent;color:white}
.prep-filters b{margin-left:5px}
.kanban section{min-width:0}
.kanban button{padding:13px;overflow-wrap:anywhere;line-height:1.6;cursor:pointer}
.kanban button:hover{border-color:var(--el-color-primary)}
.kanban strong{display:block;margin:5px 0;font-size:15px}
.kanban small{font-size:13px;color:var(--muted)}
.kanban .late{border-left:3px solid #cc593b}
.kanban .late strong+small{color:var(--el-color-danger)}
.trail{border-top:1px solid var(--line);padding:18px 0;margin-top:20px;overflow-wrap:anywhere}
.trail summary{cursor:pointer}
.prep-date{width:100%;box-sizing:border-box}
@media(max-width:760px){
.pagetitle.prep-title{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:8px;align-items:center}
.prep-title h1{grid-column:1;grid-row:1;margin:0}
.prep-title .el-button{width:100%;margin:0;min-width:0;padding:8px 4px;min-height:40px}
.prep-title .el-button--primary{grid-column:2;grid-row:1}
}
@media(max-width:580px){.kanban{grid-template-columns:1fr}.prep-filters{gap:6px}.prep-filters button{flex:auto;padding:7px}.kanban section>div:empty{min-height:10px}.kanban h3{margin:5px}}
</style>
