<script>
import CampusList from './CampusList.vue'
const shiftStages = {pending:'待回应',accepted:'已确认',declined:'已婉拒',left:'已退出'};
const shiftTime = seconds => new Date(seconds*1000).toLocaleString('zh-CN',{timeZone:'Asia/Shanghai',month:'numeric',day:'numeric',hour:'2-digit',minute:'2-digit',hour12:false});
export default {
components:{CampusList},
 props:['event','auth','displayTitle'],emits:['detail'],
 data:()=>({rows:[],person:'',duty:'',error:'',readError:'',message:'',busy:false,loaded:false,history:false,editing:false,serial:0,clock:Date.now()}),
 computed:{
  owner(){return Boolean(this.event)},
  active(){return this.rows.filter(s=>this.available(s)&&['pending','accepted'].includes(s.stage))},
  archived(){return this.rows.filter(s=>!this.active.includes(s))},
  canInvite(){return this.owner&&this.event.phase==='live'&&this.event.starts*1000>this.clock}
 },
 mounted(){this.load();this.timer=setInterval(()=>{this.clock=Date.now();if(!document.hidden&&!this.busy)this.load()},10000);window.addEventListener('focus',this.refresh)},
 beforeUnmount(){clearInterval(this.timer);this.serial++;window.removeEventListener('focus',this.refresh)},
 methods:{
  refresh(){if(!this.busy)this.load()},
  available(s){return (this.event?.phase||s.phase)==='live'&&(s.stage==='pending'?s.starts:s.ends)*1000>this.clock},
  status(s){if(!this.available(s)&&['pending','accepted'].includes(s.stage))return (this.event?.phase||s.phase)==='cancelled'?'场次已取消':s.stage==='pending'?'邀请已截止':'岗位已结束';return shiftStages[s.stage]},
  time:shiftTime,
  async request(form){const path='/compat/shifts'+(this.owner?'?event='+this.event.id:'');const res=await fetch(path,{headers:this.auth,...(form?{method:'POST',body:new URLSearchParams(form)}:{})});const data=await res.json();if(!res.ok)throw Error(data.error||'暂时无法读取岗位');return data},
  async load(){const seq=++this.serial;try{const rows=await this.request();if(seq===this.serial){this.rows=rows;this.loaded=true;this.clock=Date.now();this.readError=''}}catch(e){if(seq===this.serial)this.readError=e.message}},
  async submit(action,s){if(this.busy)return;this.busy=true;this.error='';this.message='';try{
   const f=action==='invite'?{event:this.event.id,id:crypto.randomUUID(),student:this.person.trim(),duty:this.duty.trim(),starts:this.event.starts,ends:this.event.ends}:{event:s.event_id,id:s.id,revision:s.revision};
   await this.request({...f,action});this.message={invite:'邀请已发送。',accept:'已接受岗位。',decline:'已婉拒邀请。',leave:'已退出岗位。'}[action];if(action==='invite'){this.editing=false;this.person='';this.duty=''}
  }catch(e){this.error=e.message}finally{await this.load();this.busy=false}}
 },
 
}
</script>
<template>
<section class="shift-desk" aria-label="现场岗位"><header><div><h3>{{owner?'现场岗位安排':'我的现场岗位'}}</h3><p v-if="owner">{{time(event.starts)}} 至 {{time(event.ends)}} · {{event.place}}</p></div><button v-if="canInvite" @click="editing=!editing" :aria-expanded="editing">{{editing?'收起表单':'邀请学生值班'}}</button></header>
 <el-dialog v-if="canInvite" v-model="editing" title="邀请学生值班" width="min(460px,94vw)"><form @submit.prevent="submit('invite')"><label>学生账号<input required maxlength="64" v-model.trim="person" autocomplete="off"></label><label>岗位职责<input required maxlength="80" v-model.trim="duty" placeholder="例如：引导观众入场"></label><button class="primary" :disabled="busy || !person || !duty">发送岗位邀请</button></form><p role="alert" v-if="error">{{error}}</p></el-dialog>
 <p v-if="error || readError" role="alert">{{error || readError}} <button v-if="readError" @click="load">重试</button></p><p v-if="message" role="status">{{message}}</p>
 <el-skeleton v-if="!loaded && !readError" :rows="3" animated aria-label="正在读取岗位"></el-skeleton><p v-if="loaded && !active.length">{{owner?'本场暂无待回应或已确认的岗位。':'目前没有待回应或正在安排的岗位。'}}</p>
 <campus-list :rows="active" :fields="['duty','title','student']" facet="stage" facet-label="岗位状态" v-if="active.length" v-slot="{items}"><div class="shift-item" v-for="s in items" :key="s.id"><div><small>{{status(s)}}</small><h4>{{s.duty}}</h4><p v-if="owner">{{s.student}}</p><button v-else class="shift-link" @click="$emit('detail',s.event_id)">{{displayTitle(s.title)}}</button><p>{{time(s.starts)}} 至 {{time(s.ends)}}</p></div><div v-if="!owner" class="actions"><template v-if="s.stage==='pending'"><button class="primary" :disabled="busy" @click="submit('accept',s)">接受岗位</button><button :disabled="busy" @click="submit('decline',s)">婉拒邀请</button></template><button v-else :disabled="busy" @click="submit('leave',s)">退出岗位</button></div></div></campus-list>
 <details v-if="archived.length"><summary>历史岗位（{{archived.length}}）</summary><p v-for="s in archived" :key="s.id">{{owner?s.student:displayTitle(s.title)}} · {{s.duty}} · {{status(s)}}</p></details></section>
</template>
