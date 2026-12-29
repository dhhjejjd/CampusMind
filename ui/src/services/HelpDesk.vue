<script>
export default {

 props:['event','auth','staff'],emits:['close'],
 data:()=>({cases:[],target:'',stage:'new',rev:0,items:[],category:'其他',note:'',action:'open',error:'',status:'',busy:false,ready:false,key:'',signature:'',states:{new:'尚未提交',open:'处理中',resolved:'已解决',closed:'已关闭'},labels:{open:'提交问题',message:'公开回复',internal:'内部备注',resolve:'标记解决',reopen:'重新打开',close:'关闭工单'}}),
 computed:{choices(){if(this.stage==='new')return this.staff?[]:['open'];if(this.stage==='open')return this.staff?['message','internal','resolve']:['message'];if(this.stage==='resolved')return this.staff?['close']:['reopen'];return []}},
 mounted(){this.$refs.box.showModal();this.load()},
 methods:{
 async api(params={},write=false){const url='/compat/help?'+new URLSearchParams({event:this.event.id,requester:this.target});const r=await fetch(url,{method:write?'POST':'GET',headers:{...this.auth,...(write?{'Idempotency-Key':this.key}:{})},body:write?new URLSearchParams(params):undefined});const data=await r.json();if(!r.ok)throw Error(data.error||'请求失败');return data},
 async load(){this.busy=true;this.ready=false;this.error='';try{const data=await this.api();if(data.cases){this.cases=data.cases}else{this.items=data.items;this.stage=data.stage;this.rev=data.revision;this.action=this.choices[0]||''}this.ready=true}catch(e){this.error=e.message}finally{this.busy=false}},
 suggest(){const s=this.note.trim();if(!s){this.status='先描述遇到的问题，再选择建议分类。';return}this.category=/票|核验|扫码/.test(s)?'票据':/报名|候补|名额/.test(s)?'报名':/场馆|场地|教室/.test(s)?'场馆':'其他';this.status='已按问题关键词建议分类，可手动更改。'},
 async send(){if(this.busy||!this.note.trim())return;const data={action:this.action,note:this.note.trim(),category:this.category,revision:this.rev};const signature=JSON.stringify([this.target,data]);if(signature!==this.signature){this.key=crypto.randomUUID();this.signature=signature}this.busy=true;this.error='';try{await this.api(data,true);this.note='';this.status='已保存，可在下方记录中核对。';await this.load()}catch(e){this.error=e.message}finally{this.busy=false}},
 async choose(who){this.target=who;this.note='';this.status='';this.items=[];await this.load()}
 },
 
}
</script>
<template>
<dialog class="inspection prep-desk" ref="box" aria-labelledby="help-title" @close="$emit('close')"><h2 id="help-title">场次问题与回复</h2><p>{{event.title}} · 场次 #{{event.id}} · {{event.place}}</p><div v-if="busy" role="status">正在读取或保存…</div><p v-if="error" role="alert">{{error}} <button :disabled="busy" @click="load">刷新记录</button></p>
 <template v-if="staff&&!target"><p v-if="ready&&!cases.length">本场暂无工单。</p><button v-for="c in cases" @click="choose(c.requester)">{{c.requester}} · {{c.category}}</button></template>
 <template v-else-if="ready"><button v-if="staff" @click="choose('')">返回本场工单</button><h3>{{states[stage]}}</h3><p v-if="!items.length">说明问题后，校方可在此回复。请勿填写密码或完整票码。</p><ol><li v-for="(i,n) in items" :key="n"><strong>{{labels[i.kind]}}</strong> · {{new Date(i.created_at*1000).toLocaleString()}}<p style="white-space:pre-wrap;overflow-wrap:anywhere">{{i.note}}</p></li></ol>
 <form v-if="choices.length" @submit.prevent="send"><fieldset :disabled="busy"><label v-if="stage==='new'">问题分类<select v-model="category"><option v-for="c in ['报名','票据','场馆','其他']">{{c}}</option></select></label><label v-if="choices.length>1">处理方式<select v-model="action"><option v-for="a in choices" :value="a">{{labels[a]}}</option></select></label><label>{{action==='internal'?'内部备注（仅校方可见）':'问题或公开回复'}}<textarea required maxlength="1000" v-model="note"></textarea></label><button v-if="stage==='new'" type="button" @click="suggest">建议分类（本地规则）</button><button class="primary" :disabled="!note.trim()">{{labels[action]}}</button></fieldset></form></template>
 <p role="status">{{status}}</p><button @click="$refs.box.close()">返回活动</button></dialog>
</template>
