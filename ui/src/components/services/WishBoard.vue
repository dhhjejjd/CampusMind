<script>
import {lessons} from '../../services/learning'
import {proposalWindow, priorities} from '../../services/wishPriority'
import {ElMessageBox,ElMessage} from 'element-plus'
import {roundRequestId,campusSeconds} from '../../services/rounds'
import WishTimeCheck from './WishTimeCheck.vue'
import WishPlanner from './WishPlanner.vue'
import WishMix from './WishMix.vue'
import DemandDesk from '../DemandDesk.vue'
import WbDialog from './WorkbenchDialog.vue'
export default {
components:{WbDialog,WishTimeCheck,WishPlanner,WishMix,DemandDesk},
 props:['auth','role','uid','events','visible'],emits:['refresh','open','prepare','join','manage'],
 data(){return {clock:0,syncPoint:0,tick:null,wishPage:1,query:'',items:[],following:[],links:[],candidates:{},busy:false,error:'',form:{title:'',kind:'工作坊',minimum_count:5,maximum_count:20},notes:{},filter:"all",composing:false,loaded:false,reportNotes:{}}},
 mounted(){this.tick=setInterval(()=>this.clock=performance.now(),1000)},
 beforeUnmount(){clearInterval(this.tick);this.tick=null},
 watch:{
 '$route.query.practice':{immediate:true,handler(value){
    if(this.role!=='student'||this.$route?.path!=='/wishes'||typeof value!=='string'||!/^\d{1,2}$/.test(value))return
    const lesson=lessons[Number(value)]
    if(!lesson)return
    if(this.form.title.trim()){this.error='有尚未提交的提案，请先处理原草稿。';this.composing=true;return}
    this.form.title=lesson.name+'共学 · '+lesson.skill
    this.form.kind='同伴练习'
    this.composing=true
 }},
 query(){this.wishPage=1},filter(){this.wishPage=1},visible:{immediate:true,handler(on){if(on)this.load().catch(e=>this.error=e.message)}}},
 computed:{priority(){return priorities(this.items,w=>this.now(w))},filtered(){return this.items.filter(w=>w.title.includes(this.query.trim())).filter(w=>this.filter==='all'||(this.filter==='me'&&(w.own||w.owner===this.uid))||(this.filter==='following'&&this.following.includes(w.id))||(this.filter==='published'&&(w.phase==='live'||w.second_phase==='live')))}},
 methods:{
 async claim(w){
  if(this.busy)return
  const summary=proposalWindow(w,this.now(w))
  if(!summary){ElMessage.warning('两个时段均已过期，请重新征集。');return}
  const current=this.uid
  const accepted=await ElMessageBox.confirm('「'+w.title+'」的 '+summary.slot+' 时段有 '+summary.votes+' 人表示可以参加。认领后由本社团负责筹备，其他社团不能再认领。活动需另建草稿并提交审批。','确认认领提案',{confirmButtonText:'确认认领',cancelButtonText:'暂不认领'}).catch(()=>false)
  if(!accepted||this.tick===null||this.$route?.path!=='/wishes'||this.uid!==current||this.role!=='club'||!this.visible)return
  if(summary.starts<=this.now(w)||!proposalWindow(w,this.now(w))){ElMessage.warning('候选时间已过，请刷新');return}
  await this.send('claim',w.id)
 },
 async reveal(id){try{await this.load();const w=this.items.find(x=>x.id===id);if(!w)throw Error('提案已不可见');this.filter='all';this.query=w.title;await this.$nextTick();this.wishPage=Math.floor(this.filtered.indexOf(w)/8)+1;await this.$nextTick();this.$el.querySelector('[data-wish="'+id+'"]')?.focus()}catch(e){this.error=e.message}},
 now(w){return w.serverNow+Math.max(0,(this.clock-this.syncPoint)/1000)},
 notified(w){
  const following=this.following.includes(w.id)
  if(!w.second_event_id)return w.phase==='live'&&(following||w.mine.some(v=>v.answer==='yes'))
  return [w.phase,w.second_phase].some((phase,i)=>phase==='live'&&(following||w.mine.some(v=>v.slot_no===i+1&&v.answer==='yes')))
 },
 time(v){return new Date(Number(v)*1000).toLocaleString('zh-CN',{timeZone:'Asia/Shanghai',hour12:false})},
 date(v){return campusSeconds(v)},
 stage(w){return w.closed?'已关闭':({live:'已发布',ended:'已结束',cancelled:'已取消',pending:'待审批',rejected:'待修改',draft:'筹备中'}[w.phase]||(w.owner?'已认领':'征集中'))},
 event(w){return this.events.find(e=>Number(e.id)===Number(w.event_id))},
 sessions(w){return [w.event_id,w.second_event_id].map((id,i)=>({id,slot:i?'B':'A',event:this.events.find(e=>e.id===Number(id)),phase:i?w.second_phase:w.phase})).filter(row=>row.id)},
 savePlan(w,action,fields){return this.send(action,w.id,fields)},
 async reload(){if(this.busy)return;this.busy=true;this.error='';try{await this.load()}catch{this.error='读取失败，请重新连接'}finally{this.busy=false}},
 async load(){const r=await fetch('/wishes.jsp',{headers:this.auth});const data=await r.json();if(!r.ok)throw Error(data.error);this.clock=this.syncPoint=performance.now();this.items=data;this.loaded=true;const lr=await fetch("/wish-links.jsp",{headers:this.auth});if(lr.ok)this.links=await lr.json();if(this.role==='student'){const fr=await fetch('/wish-follow.jsp',{headers:this.auth});const v=await fr.json();if(!fr.ok)throw Error(v.error);this.following=v.map(row=>row.wish_id)}},
 async follow(id){if(this.busy)return;this.busy=true;try{const r=await fetch('/wish-follow.jsp',{method:'POST',headers:this.auth,body:new URLSearchParams({id,op:this.following.includes(id)?'unfollow':'follow'})});const v=await r.json();if(!r.ok)throw Error(v.error);await this.load()}catch(e){this.error=e.message}finally{this.busy=false}},
 async pair(source,match){this.busy=true;this.error='';try{const r=await fetch('/wish-links.jsp',{method:'POST',headers:this.auth,body:new URLSearchParams(match?{action:'merge',source,target:match.id,reason:match.reason}:{action:'suggest',source})});const v=await r.json();if(!r.ok)throw Error(v.error);if(match){delete this.candidates[source];await this.load()}else this.candidates[source]=v.items}catch(e){this.error=e.message}finally{this.busy=false}},
 async send(action,id,fields={}){if(this.busy)return;this.busy=true;this.error='';try{
 const r=await fetch('/wishes.jsp',{method:'POST',headers:this.auth,body:new URLSearchParams({action,id,...fields})});const data=await r.json();if(!r.ok){if(r.status===409||(r.status===400&&['vote','draft','split','claim','short'].includes(action)))await this.load();throw Error(data.error)}
 if(action==='claim')ElMessage.success('已认领，可在「我认领的」继续筹备')
 if(action==='split'||action==='draft')ElMessage.success(action==='split'?'已创建两场草稿，请分别提交审批':'已创建活动草稿')
 if(action==='propose'){this.form.title='';this.composing=false;this.filter='me'}if(action==='comment')this.notes[id]='';if(action==='report')this.reportNotes[id]='';this.$emit('refresh');await this.load().catch(e=>{this.error='已保存，列表刷新失败：'+e.message});
 }catch(e){this.error=e.message;ElMessage.error(this.error||'操作未完成，请刷新核对')}finally{this.busy=false}},
 propose(){let f=this.form;return this.send('propose',roundRequestId(),{...f,slot_a:this.date(f.slot_a),slot_b:this.date(f.slot_b),cutoff:this.date(f.cutoff)})},
 count(w,slot,answer){return w.votes.find(v=>v.slot_no===slot&&v.answer===answer)?.total||0}
 },
 
}
</script>
<template>
<section class="panel"><div class="wish-head"><h2>活动提案</h2><DemandDesk v-if="role==='club'||role==='admin'"/><button v-if="role==='student'" @click="composing=!composing">{{composing?'收起表单':'提出活动建议'}}</button></div><div><p role="alert" v-if="error">{{error}}</p>
 <el-drawer v-if="role==='student'" v-model="composing" title="提出活动建议" size="min(520px,100vw)"><form class="wish-form" @submit.prevent="propose"><h3>新活动建议</h3><p v-if="form.kind==='同伴练习'">请核对公开主题、人数和两个可选时间。提交后其他同学可见，投票不等于报名。</p><label>主题 <input required maxlength="160" v-model="form.title"></label> <label>形式 <input required v-model="form.kind"></label>
 <label>最少人数 <input type="number" min="1" required v-model="form.minimum_count"></label><label>最多人数 <input type="number" min="1" max="5000" required v-model="form.maximum_count"></label>
 <label v-for="(label,k) in {slot_a:'第一候选时间',slot_b:'第二候选时间',cutoff:'投票截止'}">{{label}} <input type="datetime-local" required v-model="form[k]"></label><button :disabled="busy">公开提交提案</button></form></el-drawer>
 <section class="wish-priority" v-if="loaded && priority.open && ['admin','club'].includes(role) && filter==='all' && !query" aria-label="提案意向概览">
 <strong>待认领 {{priority.open}} 项 · {{priority.ready}} 项已有单个时段达到意向人数下限</strong>
 <p>各提案只取未来时段中「可以」票最多的一场。先看达到下限的，再看差距较小的。最多显示三项，意向不等于报名。</p>
 <button type="button" v-for="r in priority.rows" :key="r.id" @click="reveal(r.id)" :disabled="busy">
 <span>{{r.title}}</span><span>{{r.slot}} · {{time(r.starts)}} · {{r.votes}} 人可以 · {{r.missing?'还差 '+r.missing+' 人':'已达下限'}} ›</span>
 </button>
 </section>
 <nav class="wish-filters" aria-label="筛选提案"><button v-for="item in [['all','全部'],['me',role==='club'?'我认领的':'我提出的'],...(role==='student'?[['following','我关注的']]:[]),['published','已发布']].filter(i=>i[0]!=='me'||role!=='admin')" :aria-pressed="filter===item[0]" @click="filter=item[0]">{{item[1]}}</button></nav><label>搜索主题 <input type="search" v-model="query"></label><el-pagination v-if="filtered.length>8" v-model:current-page="wishPage" :page-size="8" :total="filtered.length" layout="prev,pager,next"></el-pagination><el-skeleton v-if="!loaded&&!error" :rows="3" animated></el-skeleton><el-empty v-if="loaded&&!filtered.length" description="没有匹配的提案"></el-empty>
 <article class="wish-item" tabindex="-1" :data-wish="w.id" v-for="w in filtered.slice((wishPage-1)*8,wishPage*8)" :key="w.id"><small class="wish-stage">{{w.second_event_id?'双场共学':stage(w)}} · {{w.kind}}</small><h3>{{w.title}}</h3><p v-if="!w.second_event_id && w.phase==='live' && event(w)">{{event(w).place}} · {{time(event(w).starts)}}</p><p v-else-if="!w.event_id&&!w.closed">每场 {{w.minimum_count}}–{{w.maximum_count}} 人 · 投票截止 {{time(w.cutoff)}}</p>
 <button v-if="!w.second_event_id && event(w) && w.phase==='live'" class="primary" @click="$emit('open',event(w))">查看已发布活动</button>
 <p v-if="!w.closed&&!w.event_id">{{now(w)<w.cutoff?'截止前可修改意向。社团建立草稿后结束投票。':'投票已截止。'}}活动发布后需单独报名。</p>
 <WishTimeCheck v-if="role==='student'&&!w.closed&&!w.event_id&&now(w)<w.cutoff" :wish="w" :uid="uid" :key="w.id+uid" :busy="busy" @vote="(slot_no,answer)=>send('vote',w.id,{slot_no,answer})"/>
 <div class="wish-actions"><wb-dialog :title="w.event_id||w.closed||now(w)>=w.cutoff?'查看投票结果':'查看候选时间与投票'"><p>北京时间 · 每场一小时，两个时段均可选。投票不占报名名额。</p><div v-for="slot in [1,2]"><strong>{{slot===1?'A':'B'}} · {{time(slot===1?w.slot_a:w.slot_b)}}</strong> <span v-for="(label,answer) in {yes:'可以',no:'不可以',maybe:'待定'}"> <button v-if="role==='student'&&!w.closed&&!w.event_id&&now(w)<w.cutoff" :disabled="busy" @click="send('vote',w.id,{slot_no:slot,answer})">{{label}} {{count(w,slot,answer)}} {{w.mine.some(v=>v.slot_no===slot&&v.answer===answer)?'✓':''}}</button><span v-else>{{label}} {{count(w,slot,answer)}}　</span></span></div></wb-dialog>
 <button v-if="role==='student'&&(!w.closed||following.includes(w.id))" :disabled="busy" @click="follow(w.id)">{{following.includes(w.id)?'取消关注':'关注需求'}}</button></div><p v-for="l in links.filter(l=>l.source_id===w.id||l.target_id===w.id)">关联需求 · {{items.find(i=>i.id===(l.source_id===w.id?l.target_id:l.source_id))?.title}} · {{l.reason}}</p>
 <div v-if="role==='admin'&&!w.closed&&!w.owner"><button :disabled="busy" @click="pair(w.id)">AI 查找相似需求</button><p v-if="candidates[w.id]?.length===0">没有建议归并的候选。</p><div v-for="m in candidates[w.id]"><strong>{{m.title}}</strong><input aria-label="归并理由" v-model="m.reason" maxlength="350"><button :disabled="busy||!m.reason.trim()" @click="pair(w.id,m)">保留原文并将此需求归入该候选</button></div></div><p v-if="notified(w)">你关注或支持的场次已经发布，可查看详情并确认报名。</p>
 <p v-for="n in w.notes">{{n.body}}</p><p v-for="n in w.reports">待核查举报 · {{n.body}}</p>
 <div v-if="!w.closed"><div class="wish-actions"><wb-dialog title="补充建议"><input :aria-label="'补充建议：'+w.title" maxlength="500" v-model="notes[w.id]" placeholder="给提案补充建议"><button :disabled="busy||!notes[w.id]" @click="send('comment',w.id,{body:notes[w.id]})">发送建议</button></wb-dialog><wb-dialog title="私下举报"><label>举报原因<input v-model="reportNotes[w.id]" maxlength="500"></label><button :disabled="busy||!reportNotes[w.id]" @click="send('report',w.id,{body:reportNotes[w.id]})">提交举报</button></wb-dialog>
 <button v-if="role==='club'&&!w.owner" :disabled="busy" @click="claim(w)">认领需求</button>
 <button v-if="(w.own||role==='admin')&&!w.event_id" :disabled="busy" @click="send('close',w.id)">关闭需求</button></div>
 <WishPlanner v-if="role==='club'&&w.owner===uid&&w.splitPlan&&!w.event_id" :wish="w" :now="now(w)" :busy="busy" @refresh="reload" @save="(action,fields)=>savePlan(w,action,fields)"/>
 <WishMix v-if="w.mixTopic&&!w.event_id&&(role==='student'||(role==='club'&&w.owner===uid))" :wish="w" :uid="uid" :busy="busy" :now="now(w)"
   @short="fields=>send('short',w.id,fields)" @online="(answer,revision)=>send('online',w.id,{answer,revision})"/>
 <div v-if="w.second_event_id" class="wish-sessions">
  <p>两场分别审批，发布后请选择合适的时段报名。</p>
  <div v-for="row in sessions(w)" :key="row.id" class="wish-session">
   <strong>{{row.slot}} 场 · {{stage({...w,phase:row.phase})}}</strong>
   <span v-if="row.event">{{time(row.event.starts)}} · {{row.event.place}} · {{row.event.capacity}} 人</span>
   <button v-if="row.phase==='live'&&row.event" @click="$emit('open',row.event)">查看{{row.slot}}场活动</button>
   <button v-if="row.phase!=='live'&&(role==='admin'||(role==='club'&&w.owner===uid))" @click="$emit('manage',row.id)">查看{{row.slot}}场草稿</button>
   <button v-if="role==='club'&&w.owner===uid&&row.event" @click="$emit('prepare',row.event)">筹备{{row.slot}}场</button>
  </div>
 </div>
 <template v-else-if="event(w)"><button v-if="w.phase!=='live' && (role==='admin'||(role==='club' && w.owner===uid))" @click="$emit('manage',w.event_id)">查看筹备进度</button><button v-if="role==='club'&&w.owner===uid" @click="$emit('prepare',event(w))">进入 AI 筹备与任务</button></template></div></article></div></section>
</template>

<style scoped>
.wish-item{padding:20px 0;border-top:1px solid var(--line);margin-top:14px}
.wish-item h3{font-size:19px;margin:4px 0}
.wish-item .wish-stage{font-size:13px;color:var(--el-color-primary)}
.wish-actions{display:flex;gap:6px;flex-wrap:wrap;align-items:center;margin-top:6px}
.wish-actions :deep(.wb-dialog-entry){display:contents}
.wish-actions :deep(button){margin:0}
.wish-actions :deep(.wb-dialog-entry)>button{font-size:14px}
.wish-sessions{margin-top:14px}

.wish-session{display:flex;gap:6px 12px;align-items:center;flex-wrap:wrap;padding:12px 0;border-top:1px solid var(--line)}
.wish-session span{flex:1 1 210px}
.wish-priority{padding:14px 0;border-block:1px solid var(--line);margin-block:14px}
.wish-priority button{display:flex;align-items:center;flex-wrap:wrap;justify-content:space-between;width:100%;min-height:44px;white-space:normal;text-align:left;gap:6px;overflow-wrap:anywhere}
.wish-priority button span:first-child{font-weight:600;max-width:100%}
.wish-priority button span:last-child{font-size:14px}
</style>
