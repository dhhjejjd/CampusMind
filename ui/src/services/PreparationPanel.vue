<script>
import CanvasDesk from './CanvasDesk.vue'
import ModelDraft from './ModelDraft.vue'
export default {

 components:{CanvasDesk:CanvasDesk,ModelDraft:ModelDraft},props:['event','auth'],emits:['close'],
 data(){return {doc:{goal:'',people:this.event.capacity,agenda:'',materials:'',tasks:[]},rev:0,versions:[],editable:false,busy:true,error:'',message:'',key:'',fingerprint:'',diff:[],conflict:false,loaded:false}},
 mounted(){this.$refs.box.showModal();this.load()},
 methods:{
 async call(path,opts={}){const r=await fetch(path,{...opts,headers:{...this.auth,...opts.headers}});const d=await r.json();if(!r.ok){this.conflict=r.status===409;throw Error(d.error||'操作失败')}return d},
 async load(keep=false){this.busy=true;this.error='';try{const r=await this.call('/compat/preparation?id='+this.event.id);this.rev=r.revision;this.versions=r.versions;this.editable=r.editable;this.loaded=true;this.conflict=false;
 const current=r.versions.length?JSON.parse(r.versions[0].payload):null;
 if(keep&&current){this.diff=this.compare(this.doc,current);this.message='已载入最新版本号，保留你的编辑。请核对差异再保存。'}
 else if(current){this.doc=current;this.diff=[]}
 }catch(e){this.error=e.message}finally{this.busy=false}},
 compare(a,b){return Object.keys(a).filter(k=>JSON.stringify(a[k])!==JSON.stringify(b[k])).map(k=>({goal:'目标',people:'人数',agenda:'议程',materials:'物资',tasks:'任务'}[k]))},
 add(){this.doc.tasks.push({name:'',owner:'',due:'',priority:'常规',done:false})},
 suggest(){if(!this.doc.goal.trim()){this.error='请先填写活动目标。';return}this.error='';
 if(!this.doc.agenda)this.doc.agenda='签到与场次说明\n主题环节：'+this.doc.goal+'\n交流与反馈';
 if(!this.doc.materials)this.doc.materials='按预计 '+this.doc.people+' 人核对座席；设备种类、数量及开放时间待确认。';
 if(!this.doc.tasks.length)this.doc.tasks=['核对场馆容量与设备','安排签到岗位','回收反馈并核对物资'].map(name=>({name,owner:'',due:'',priority:'常规',done:false}));
 this.message='已生成可编辑建议。责任人及日期待分配，尚未预约任何资源。'},
 adopt(draft){const tasks=draft.tasks.filter(n=>!this.doc.tasks.some(t=>t.name===n));if(this.doc.tasks.length+tasks.length>40){this.error='请先整理任务，最多保存 40 项。';return}this.doc.agenda=draft.agenda.join('\n');this.doc.materials=draft.materials.join('\n');this.doc.tasks.push(...tasks.map(name=>({name,owner:'',due:'',priority:'常规',done:false})));this.error='';this.message='已填入建议，负责人及实际资源仍待确认。'},
 async save(){this.busy=true;this.error='';const body=JSON.stringify(this.doc),fingerprint=this.rev+'|'+body;if(this.fingerprint!==fingerprint){this.key=crypto.randomUUID();this.fingerprint=fingerprint}
 try{await this.call('/compat/preparation?id='+this.event.id+'&revision='+this.rev,{method:'POST',headers:{'Content-Type':'application/json','Idempotency-Key':this.key},body});await this.load();this.message='已保存筹备草稿。'}catch(e){this.error=e.message}finally{this.busy=false}}
 },
 
}
</script>
<template>
<dialog ref="box" class="inspection prep-desk" @close="$emit('close')"><h2>{{event.title}} · 筹备方案</h2><p>{{event.place}} · 草稿版本 {{rev}} · 任务完成 {{doc.tasks.filter(t=>t.done).length}} / {{doc.tasks.length}}</p>
 <p v-if="busy">正在处理…</p><p v-if="error" role="alert">{{error}} <button @click="load(true)">重新加载比较</button></p><p role="status" v-if="message">{{message}}</p><p v-if="diff.length">差异字段：{{diff.join('、')}}</p>
 <canvas-desk v-if="loaded" :event="event" :auth="auth"></canvas-desk><form v-if="loaded" @submit.prevent="save"><fieldset :disabled="!editable||busy"><label>活动目标<input v-model.trim="doc.goal" maxlength="240" required></label><label>预计人数<input type="number" v-model.number="doc.people" min="1" max="10000" required></label>
 <model-draft v-if="editable" :event="event" :auth="auth" :people="doc.people" @apply="adopt"></model-draft><button type="button" @click="suggest">按目标补全草稿（本地规则）</button><label>议程<textarea v-model="doc.agenda" maxlength="1500"></textarea></label><label>物资与待确认事项<textarea v-model="doc.materials" maxlength="700"></textarea></label>
 <h3>筹备任务</h3><p v-if="!doc.tasks.length">尚无任务</p><div class="prep-task" v-for="(t,i) in doc.tasks"><input required aria-label="任务名称" v-model.trim="t.name" maxlength="120"><input v-model.trim="t.owner" aria-label="责任岗位" placeholder="责任岗位" maxlength="64"><input aria-label="截止日期" type="date" v-model="t.due"><select aria-label="优先级" v-model="t.priority"><option>常规</option><option>紧急</option></select><label><input type="checkbox" v-model="t.done">完成</label><button type="button" @click="doc.tasks.splice(i,1)">移除</button></div>
 <button type="button" @click="add" :disabled="doc.tasks.length>=40">添加任务</button><button class="primary" :disabled="conflict">保存草稿</button></fieldset></form>
 <button v-if="versions.length>1" @click="diff=compare(JSON.parse(versions[0].payload),JSON.parse(versions[1].payload));message=diff.length?'最近两版的差异如下。':'最近两版字段相同。'">比较最近两版</button><button @click="$refs.box.close()">返回活动</button></dialog>
</template>
