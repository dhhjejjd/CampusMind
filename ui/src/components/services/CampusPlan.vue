<script>
const studentTopics={
 '阅读':['阅读','读书','书评','文学'],'摄影':['摄影','影像','相机','拍摄'],'运动':['运动','体育','跑步','篮球','田径'],'科技':['科普','科学','工程','人工智能','编程','机器人'],'艺术':['艺术','绘画','音乐','舞蹈','展览'],'公益':['志愿','公益','服务']
};
import CampusList from './CampusList.vue'
import 'element-plus/es/components/time-picker/style/css'
import 'element-plus/es/components/date-picker/style/css'
import {ElMessageBox,ElDatePicker,ElTimePicker} from 'element-plus'
import {http} from '../../services/http'
import WbDialog from './WorkbenchDialog.vue'
export default {
components:{WbDialog,CampusList,ElDatePicker,ElTimePicker},
 props:['auth','events','mine','visible','updated','displayTitle'],emits:['journey','detail'],
 data:()=>({editing:false,mode:0,saving:false,serial:0,clearPrompt:false,risks:{},savedLocks:[],routeGap:15,avoidSteps:false,shifts:[],ready:false,error:'',message:'',revision:0,saved:[],eligible:false,date:new Date().toLocaleDateString('sv-SE',{timeZone:'Asia/Shanghai'}),days:7,begin:'08:00',end:'22:00',duration:180,interest:'',exclude:'',place:'',wait:false,locked:[],skip:[],modes:['兴趣优先','场地优先','类型多样'],topics:Object.keys(studentTopics)}),
 beforeUnmount(){this.serial++},
 deactivated(){this.serial++},
 activated(){if(this.ready&&this.visible&&!this.saving)this.load(true)},
 watch:{visible:{immediate:true,handler(on){if(on)this.load()}},updated(){if(this.visible&&!this.saving)this.load(true)}},
 computed:{
  availability(){
   const result={pool:[],reasons:{},relax:{},warning:''};
   if(!this.ready||!this.eligible)return result;
   const start=Date.parse(this.date+'T00:00:00+08:00')/1000;
   if(!Number.isFinite(start)||!this.begin||!this.end||this.begin>=this.end||!(this.duration>0)){
    result.warning='请选定日期，填写先后有效的空闲时间和正数时长。';return result;
   }
   const busy=this.events.filter(e=>e.phase==='live'&&['booked','offered','in'].includes(this.mine[e.id]?.state)).concat(this.shifts.filter(s=>s.phase==='live'&&s.stage==='accepted'));
   const clock=new Intl.DateTimeFormat('en-GB',{timeZone:'Asia/Shanghai',hour:'2-digit',minute:'2-digit',hourCycle:'h23'});
   const now=(this.updated||Date.now())/1000;
   for(const e of this.events){
    if(e.registration_state!=='open'||this.mine[e.id]||e.starts<Math.max(start,now)||e.ends>start+86400*this.days)continue;
    const reasons=[];
    if(this.skip.includes(e.id))reasons.push('已手动排除');
    if(Math.floor((e.starts-start)/86400)!==Math.floor((e.ends-1-start)/86400)||clock.format(e.starts*1000)<this.begin||clock.format(e.ends*1000)>this.end)reasons.push('超出每日空闲');
    if(e.ends-e.starts>this.duration*60)reasons.push('超过单场时长');
    if(!this.wait&&this.free(e)<=0)reasons.push('仅可候补');
    if(this.exclude&&this.tags(e).includes(this.exclude))reasons.push('属于排除主题');
    if(busy.some(b=>e.starts<b.ends&&b.starts<e.ends))reasons.push('与报名或岗位冲突');
    if(!reasons.length){result.pool.push(e);continue;}
    for(const reason of reasons)result.reasons[reason]=(result.reasons[reason]||0)+1;
    if(reasons.length===1)result.relax[reasons[0]]=(result.relax[reasons[0]]||0)+1;
   }
   return result;
  },
  options(){if(!this.ready||!this.eligible||this.availability.warning)return [];
   const pool=this.availability.pool;
   const overlap=(a,b)=>a.starts<b.ends&&b.starts<a.ends;
   return this.modes.map((mode,i)=>{const picked=pool.filter(e=>this.locked.includes(e.id)),used=new Set(picked.flatMap(e=>this.tags(e)));
    const invalid=picked.length!==this.locked.length||picked.some((e,j)=>picked.slice(0,j).some(b=>overlap(e,b)));
    if(invalid)return {mode,items:[],invalid:true};
    const score=e=>(this.tags(e).includes(this.interest)?i===0?8:2:0)+(this.place&&e.place===this.place?(i===1?10:1):0)+(i===2&&this.tags(e).some(k=>!used.has(k))?9:0)+(this.free(e)>0?1:0);
    const remaining=pool.filter(e=>!this.locked.includes(e.id));while(remaining.length&&picked.length<6){
     remaining.sort((a,b)=>score(b)-score(a)||a.starts-b.starts||a.id-b.id);const e=remaining.shift();if(picked.some(b=>overlap(e,b)))continue;
     picked.push(e);this.tags(e).forEach(t=>used.add(t));
    }return {mode,items:picked.sort((a,b)=>a.starts-b.starts),invalid:false};
   });
  }
 },
 methods:{
  tags(e){return this.topics.filter(t=>studentTopics[t].some(k=>e.title.includes(k)))},
  free(e){return e.capacity-Number(e.booked||0)-Number(e.offered||0)},
  async call(fields){return (await (fields?http.post('/compat/personal-plan',new URLSearchParams(fields)):http.get('/compat/personal-plan?review=1'))).data},
  async load(background=false){const serial=++this.serial;try{let v=await this.call();const {data:shifts}=await http.get('/compat/shifts');if(serial!==this.serial)return;this.shifts=shifts;if(background&&this.ready&&(this.editing||this.clearPrompt)&&v.revision!==this.revision){
    this.error='另一设备已更新，请重新读取后再操作。';return
   }
   if(background&&this.ready&&(this.editing||this.clearPrompt))return;
   this.error='';this.clearPrompt=false;if(!background){this.locked=[];this.skip=[];this.editing=!v.saved.length}Object.assign(this,{revision:v.revision,risks:v.risks||{},savedLocks:v.lockedIds||[],routeGap:v.gap??15,avoidSteps:!!v.avoidSteps,eligible:v.eligible,saved:v.saved,ready:true});if(!this.saved.length)this.editing=true}catch(e){if(serial===this.serial)this.error=e.message}},

 async save(items){
   if(this.saving||this.error||!this.visible)return
   this.message=''
   this.saving=true
   const revision=this.revision, serial=++this.serial
   const rows=items.map(e=>({...e}))
   try{
    if(rows.length){
     const dropped=this.saved.filter(o=>!rows.some(e=>e.id===o.id))
     if(dropped.some(o=>this.savedLocks.includes(o.id))){this.error='已锁定的场次不能移除，请在小知重排中先解锁。';return}
     const names=dropped.map(o=>o.title).join('、')
     const list=rows.map(e=>e.title+' · '+this.stamp(e.starts)+' · '+e.place).join('；')
     const ok=await ElMessageBox.confirm(list+'。将移出：'+(names||'无')+'。保存将同步到手机并替换现有计划，不会报名或退票。','核对个人计划',
      {confirmButtonText:'确认保存计划',cancelButtonText:'取消'}).catch(()=>false)
     if(!ok||!this.visible||serial!==this.serial)return
    }
    const v=await this.call({revision,ids:rows.map(e=>e.id).join(','),versions:rows.map(e=>e.revision).join(',')})
    if(serial!==this.serial)return
    this.risks={}
    this.savedLocks=v.lockedIds||[]
    this.saved=v.saved
    this.revision=v.revision
    this.clearPrompt=false
    this.editing=!rows.length
    this.message=rows.length?'计划已保存，可逐场查看报名条件。':'个人计划已清空。'
    this.error=''
    window.dispatchEvent(new Event('zx-plan-changed'))
    await this.load(true)
   }catch(e){
    this.error=e.response?.status===409?'计划已有新版，未覆盖，请重新读取。':e.response?.data?.error||'保存结果待核对，请重新读取。'
   }finally{this.saving=false}
  },
  current(e){return this.events.find(v=>v.id===e.id)},
  stamp(t){return new Date(t*1000).toLocaleString('zh-CN',{timeZone:'Asia/Shanghai',month:'numeric',day:'numeric',hour:'2-digit',minute:'2-digit',hour12:false})},
  changed(e){const n=this.current(e);return n&&['starts','ends','place'].some(k=>e[k]!==n[k])},
  status(e){const n=this.current(e);if(!n||n.phase!=='live')return '场次已关闭';
   if(this.changed(e))return '时间或地点已变更';
   if(this.mine[e.id])return {booked:'已报名',offered:'候补待确认',waiting:'候补中',in:'已签到'}[this.mine[e.id].state];
   if(n.ends<=this.updated/1000)return '已结束';
   if(n.registration_state!=='open')return n.registration_state==='scheduled'?'报名尚未开放':'报名已截止';
   const conflicts=this.events.some(x=>x.id!==n.id && x.phase==='live' && ['booked','in','offered'].includes(this.mine[x.id]?.state) && x.starts<n.ends && n.starts<x.ends)
     ||this.shifts.some(x=>x.phase==='live' && x.stage==='accepted' && x.starts<n.ends && n.starts<x.ends);
   return conflicts?'与已有行程冲突':this.free(n)>0?'计划中 · 可报名':'计划中 · 可候补'},
  ics(){const fmt=s=>new Date(s*1000).toISOString().replace(/[-:]/g,'').replace(/\.\d+Z/,'Z');const esc=s=>String(s).replace(/\\/g,'\\\\').replace(/\r?\n/g,'\\n').replace(/[,;]/g,'\\$&');
   const lines=['BEGIN:VCALENDAR','VERSION:2.0','PRODID:-//Campus//Student plan//ZH'];for(const old of this.saved){const e=this.events.find(v=>v.id===old.id&&v.phase==='live');if(e&&e.ends>this.updated/1000)lines.push('BEGIN:VEVENT','UID:plan-'+e.id+'@campus.local','DTSTAMP:'+fmt(Date.now()/1000),'DTSTART:'+fmt(e.starts),'DTEND:'+fmt(e.ends),'SUMMARY:'+esc(this.displayTitle(e.title)),'LOCATION:'+esc(e.place),'END:VEVENT')}lines.push('END:VCALENDAR');const url=URL.createObjectURL(new Blob([lines.join('\r\n')+'\r\n'],{type:'text/calendar;charset=utf-8'}));let a=document.createElement('a');a.href=url;a.download='我的活动计划.ics';a.click();setTimeout(()=>URL.revokeObjectURL(url),3000)}
 },
 
}
</script>
<template>
<section class="panel student-plan"><header><div><h2>我的计划</h2><p>在这里比较想参加的活动，报名结果保存在“我的行程”。</p></div><button v-if="ready && saved.length" @click="editing=!editing;clearPrompt=false">{{editing?'返回已存计划':'重新安排'}}</button></header>
 <p role="alert" v-if="error">{{error}} <button @click="error='';load()">重新读取</button></p><p role="status" v-if="message">{{message}}</p><el-skeleton v-if="!ready && !error" :rows="3" animated aria-label="正在读取计划"></el-skeleton>
 <div v-if="ready && saved.length && !editing"><campus-list :rows="saved" :fields="['title','place']" facet="place" facet-label="活动场馆" v-if="saved.length" v-slot="{items}"><article v-for="e in items" :key="e.id" class="saved-plan"><small>{{status(e)}}{{savedLocks.includes(e.id)?' · 已锁定':''}}</small><p v-if="risks[e.id]?.length">{{risks[e.id].join('，')}}</p><h3>{{displayTitle(e.title)}}</h3><template v-if="changed(e)"><p>保存时：{{stamp(e.starts)}}–{{stamp(e.ends)}} · {{e.place}}</p><p>最新：{{stamp(current(e).starts)}}–{{stamp(current(e).ends)}} · {{current(e).place}}</p></template><p v-else>{{stamp(e.starts)}} · {{e.place}}</p><button v-if="mine[e.id]" @click="$emit('journey',e.id)">查看这次行程</button><button v-if="current(e)?.phase==='live'" @click="$emit('detail',e.id)">{{changed(e)?'核对最新场次':'查看活动详情'}}</button></article></campus-list>
 <details><summary>日历与计划管理</summary><button :disabled="!saved.some(e=>current(e)?.phase==='live' && current(e).ends>updated/1000)" @click="ics">导出当前有效场次日历</button><button @click="clearPrompt=true">清空计划</button><div v-if="clearPrompt"><p>清空将移除所有计划和锁定。已报名的行程仍保留。</p><button :disabled="saving||!!error" @click="save([])">确认清空</button><button @click="clearPrompt=false">保留计划</button></div></details></div>
 <div v-if="ready && editing" class="plan-builder"><h3>安排空闲时间</h3>
 <div class="plan-window">
   <label>起始日期<el-date-picker v-model="date" type="date" format="YYYY年MM月DD日" value-format="YYYY-MM-DD" aria-label="起始日期" :clearable="false"/></label>
   <label>计划周期<select aria-label="计划周期" v-model="days"><option :value="1">一天</option><option :value="7">一周</option></select></label>
   <label>每日开始<el-time-picker v-model="begin" format="HH:mm" value-format="HH:mm" :clearable="false" aria-label="每日开始"/></label>
   <label>每日结束<el-time-picker v-model="end" format="HH:mm" value-format="HH:mm" :clearable="false" aria-label="每日结束"/></label>
   <label>单场最长（分钟）<input type="number" min="1" v-model="duration"></label>
   <span>按北京时间安排，当天结束。</span>
 </div>
 <wb-dialog title="兴趣、场馆与候补偏好"><label>偏好主题 <select v-model="interest"><option value="">不限</option><option v-for="t in topics">{{t}}</option></select></label> <label>排除主题 <select v-model="exclude"><option value="">不限</option><option v-for="t in topics">{{t}}</option></select></label>
 <label>偏好场馆 <input v-model="place"></label><label><input type="checkbox" v-model="wait">接受候补</label></wb-dialog>
 <p v-if="ready&&!eligible">当前账号不具备活动参与资格。</p><p>按北京时间检查报名、预留席位、已确认岗位及方案内部的场次重叠。计划最多六场，场地偏好按地点名称匹配。</p>
 <div v-if="ready&&eligible" aria-live="polite"><p v-if="availability.warning">{{availability.warning}}</p>
 <section v-else-if="!availability.pool.length"><h3>这个时段为什么没有推荐？</h3>
 <p v-if="!Object.keys(availability.reasons).length">所选日期内没有仍开放报名的新场次，可调整起始日期或计划周期。</p>
 <ul><li v-for="(count,reason) in availability.reasons" :key="reason">{{reason}} · {{count}} 场</li></ul>
 <button v-if="availability.relax['仅可候补']" @click="wait=true">接受候补，可新增 {{availability.relax['仅可候补']}} 场</button>
 <button v-if="availability.relax['属于排除主题']" @click="exclude=''">恢复该主题，可新增 {{availability.relax['属于排除主题']}} 场</button>
 </section></div>
 <label v-if="availability.pool.length">排序方式<select v-model.number="mode"><option v-for="(name,i) in modes" :value="i">{{name}}</option></select></label><div v-for="opt in options.filter((o,i)=>i===mode && (o.invalid||o.items.length))"><h3>建议场次</h3><p>{{['先选符合兴趣的场次，再按开始时间补足。','同等条件优先选择偏好场馆。','逐场优先尚未覆盖的主题。'][mode]}}</p>
 <p v-if="opt.invalid">锁定场次与当前条件冲突。<button @click="locked=[]">解除锁定</button></p><p v-else-if="!opt.items.length">当前条件下没有可安排的场次。</p>
 <ol><li v-for="e in opt.items"><button @click="$emit('detail',e.id)">{{displayTitle(e.title)}}</button> · {{e.place}} · {{new Date(e.starts*1000).toLocaleString('zh-CN',{timeZone:'Asia/Shanghai'})}} · {{free(e)>0?'可报名':'可候补'}} <button @click="locked=locked.includes(e.id)?locked.filter(x=>x!==e.id):[...locked,e.id]">{{locked.includes(e.id)?'解锁':'锁定'}}</button> <button v-if="!locked.includes(e.id)" @click="skip.push(e.id)">换一场</button></li></ol>
 <button v-if="opt.items.length" class="primary" :disabled="saving||!!error" @click="save(opt.items)">{{saved.length?'用此方案替换已存计划':'保存此方案'}}</button></div><button v-if="skip.length" @click="skip=[]">恢复排除的场次</button></div>
</section>
</template>

<style scoped>
.student-plan .plan-builder .plan-window{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,212px),1fr));gap:16px;max-width:540px;margin:16px 0;align-items:end}
.student-plan .plan-window>label{display:grid;gap:6px;min-width:0;font-size:14px;font-weight:500}
.student-plan .plan-window>span{align-self:center;color:var(--muted);font-size:14px}
.student-plan .plan-window :deep(.el-date-editor),.student-plan .plan-window>label>select,.student-plan .plan-window>label>input{width:100%;height:44px;min-width:0;margin:0;border-radius:10px;color:var(--ink)}
.student-plan .plan-window :deep(.el-input__wrapper){padding:0 12px;border-radius:10px;background:var(--surface);min-width:0}
.student-plan .plan-window :deep(input.el-input__inner){min-width:0;height:40px;border:none;background:none;padding:0;margin:0;color:var(--ink)}
</style>
