<script>
import CampusList from './CampusList.vue'
import WbDialog from './WorkbenchDialog.vue'

  const fresh = () => ({venue:'',name:'',seats:30,equipment:'',directions:'',availability:'open',version:0});
  export default {
components:{WbDialog,CampusList},
    props:['request','role','kind','events','changes','updated'], emits:['refresh'],
    data:()=>({form:fresh(),venues:[],event:'',needs:'',results:null,preview:null,selection:'',members:[],issue:'',busy:false,filter:'all',serial:0}),
    computed:{
      batch(){return this.changes.find(b=>b.id===this.selection)},
      groups(){return this.members.filter(r=>this.filter==='all'||(this.filter==='pending'?r.remindable:this.receipt(r)===this.filter))},
      eligible(){return this.events.filter(e=>e.owner===this.role && e.phase==='live' && e.ends>Date.now()/1000)}
    },
    watch:{
      event(){this.reset()},needs(){this.reset()},
      updated(){if(this.selection)this.loadRoster().catch(e=>{this.issue=e.message})},
      selection(){this.members=[];this.loadRoster().catch(e=>{this.issue=e.message})}
    },
    async mounted(){if(this.kind==='admin')await this.run(async()=>{this.venues=await this.get('venueDirectory')})},
    methods:{
      receipt(r){return r.ack?'已确认':r.is_read?'已读待确认':r.seen?'已展示未读':'未展示'},
      reset(){this.serial++;this.results=null;this.preview=null},
      async run(f){if(this.busy)return;this.busy=true;this.issue='';try{await f()}catch(e){this.issue=e.message}finally{this.busy=false}},
      async get(path,args){return (await this.request(path+(args?'?'+new URLSearchParams(args):''))).json()},
      async post(path,args){return (await this.request(path,{method:'POST',body:new URLSearchParams(args)})).json()},
      async save(){await this.post('venueSave',this.form);this.venues=await this.get('venueDirectory');this.form=fresh();this.issue='场馆档案已保存'},
      edit(v){this.form={...v,venue:v.id}},
      async compare(){this.preview=null;const version=this.serial;const rows=await this.get('venueCompare',{id:this.event,needs:this.needs});if(this.serial===version)this.results=rows},
      async inspect(v){const version=this.serial;const p=await this.post('venuePreview?id='+this.event,{venue:v.id,needs:this.needs});if(this.serial===version)this.preview=p},
      async submit(){await this.post('venueSubmit?id='+this.event,{preview:this.preview.preview});this.preview=null;this.issue='已提交校方复核';this.$emit('refresh')},
      async loadRoster(){const b=this.batch;if(!b)return;const data=await this.get('venueRoster',{id:b.event_id,batch:b.id});if(this.selection===b.id)this.members=data}
    },
    
}
</script>
<template>
<div class="venue-desk"><wb-dialog title="场馆档案维护" v-if="kind==='admin'">
    <form class="actions" @submit.prevent="run(save)"><label>场馆名称<input required v-model.trim="form.name" :readonly="!!form.venue" maxlength="120"></label>
    <label>核定容量（人）<input required type="number" min="1" max="100000" v-model="form.seats"></label>
    <label>设备与设施<input placeholder="如 投影,无障碍入口" v-model="form.equipment" maxlength="250"></label>
    <label>入口指引<input v-model="form.directions" maxlength="250"></label>
    <label>开放状态<select v-model="form.availability"><option value="open">开放</option><option value="maintenance">维护中</option></select></label>
    <button :disabled="busy" class="primary">保存场馆</button><button type="button" v-if="form.venue" @click="form={venue:'',name:'',seats:30,equipment:'',directions:'',availability:'open',version:0}">新增另一场馆</button></form>
    <button v-for="v in venues" :key="v.id" @click="edit(v)">{{v.name}} · 编辑 v{{v.version}}</button></wb-dialog>
    <wb-dialog title="场馆比选与影响预览" v-if="kind==='club'">
    <form class="actions" @submit.prevent="run(compare)"><label>待换场活动<select v-model="event" required><option value="">选择活动</option><option v-for="e in eligible" :value="e.id">{{e.title}} · {{e.place}}</option></select></label>
    <label>必需设施<input v-model.trim="needs" placeholder="多个条件用逗号分隔"></label><button :disabled="busy">比选已建档场馆</button></form>
    <p v-if="results && !results.length">暂无场馆档案，请校方先录入核定容量和设施。</p>
    <campus-list :rows="results||[]" :fields="['name','equipment']" facet="availability" facet-label="开放状态" v-if="results&&results.length" v-slot="{items}"><article v-for="v in items" :key="v.id"><strong>{{v.name}}</strong> · {{v.seats}} 人 · {{v.equipment||'设施资料待补充'}}<p>{{v.reasons.length?v.reasons.join('；'):'满足所选条件，活动时段可用'}}</p><button v-if="!v.reasons.length" :disabled="busy" @click="run(()=>inspect(v))">预览换至{{v.name}}</button></article></campus-list>
    <article v-if="preview"><strong>换至{{preview.place}}</strong><p>当前占位 {{preview.held}} 人，预计通知 {{preview.affected}} 人。预览有效至 {{new Date(preview.expires*1000).toLocaleTimeString()}}。</p><button class="primary" :disabled="busy" @click="run(submit)">确认预览并提交</button></article></wb-dialog>
    <details v-if="changes.some(b=>b.status==='approved')"><summary>批次回执名单</summary><label>变更批次<select v-model="selection"><option value="">选择已批准批次</option><option v-for="b in changes.filter(x=>x.status==='approved')" :value="b.id">{{b.title}} · {{b.old_place}} → {{b.new_place}} · v{{b.revision}}</option></select></label>
    <div v-if="batch"><p>历史确认 {{members.filter(r=>r.ack).length}} / {{members.length}} 人 · 目前可提醒 {{members.filter(r=>r.remindable).length}} 人</p><label>查看<select v-model="filter"><option value="all">全部</option><option value="pending">可提醒</option><option v-for="s in ['未展示','已展示未读','已读待确认','已确认']">{{s}}</option></select></label><p v-for="r in groups" :key="r.student">{{r.student}} · {{receipt(r)}} · {{r.enrolled?'在册':'已退报'}}</p><p v-if="!groups.length">当前分组没有收件人。</p></div></details>
    <p role="status" v-if="issue">{{issue}}</p></div>
</template>
