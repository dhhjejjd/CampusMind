<script>
import ticketQR from 'qrcode'
import EventReviewPanel from './EventReviewPanel.vue'
import CampusList from './CampusList.vue'
export default {

 components:{CampusList,EventReviewPanel:EventReviewPanel},props:['event','auth'],data:()=>({opened:false,panelVersion:0,state:{questions:[],poll:[]},busy:false,error:'',body:'',prompt:'',a:'',b:'',reply:{},qr:'',minutes:[],editRevision:null,draft:'',model:''}),
 beforeUnmount(){this.opened=false;this.panelVersion++;this.cancelLoad()},
 methods:{
 cancelLoad(){clearTimeout(this.timer);this.loadingRequest?.abort();this.loadingRequest=null},
 async load(){
   this.loadingRequest?.abort();
   const request=new AbortController();this.loadingRequest=request;
   const read=async(path)=>{const r=await fetch(path+'?event='+this.event.id,{headers:this.auth,signal:request.signal});const data=await r.json();if(!r.ok)throw Error(data.error||'读取失败');return data};
   try{const state=await read('/compat/room');if(request.signal.aborted)return;this.state=state;
     const minutes=await read('/compat/room-minutes');if(request.signal.aborted)return;this.minutes=minutes;this.error='';
   }catch(e){if(!request.signal.aborted)this.error='现场数据同步未完成：'+e.message}
 },
 async toggle(){
   this.opened=!this.opened;const version=++this.panelVersion;this.cancelLoad();
   if(!this.opened)return;
   const current=()=>this.opened&&version===this.panelVersion;
   const poll=async()=>{await this.load();if(current())this.timer=setTimeout(poll,5000)};
   await poll();if(!current())return;
   const image=await ticketQR.toDataURL(location.origin+'/#/events?id='+this.event.id,{width:140});
   if(current())this.qr=image;
 },
 async note(action){if(this.busy)return;this.busy=true;this.error='';try{const r=await fetch('/compat/room-minutes',{method:'POST',headers:this.auth,body:new URLSearchParams({event:this.event.id,action,body:this.draft,revision:this.editRevision??(this.minutes[0]?.revision||0)})});const v=await r.json();if(!r.ok)throw Error(v.error);if(action==='suggest'){this.draft=v.draft;this.model=v.model;this.editRevision=this.minutes[0]?.revision||0}else{this.draft='';this.editRevision=null;await this.load()}}catch(e){this.error=e.message}finally{this.busy=false}},
 async send(action,fields={}){if(this.busy)return;this.busy=true;this.error='';try{let r=await fetch('/compat/room',{method:'POST',headers:this.auth,body:new URLSearchParams({action,event:this.event.id,...fields})});let v=await r.json();if(!r.ok)throw Error(v.error);if(action==='ask'&&this.body===fields.body)this.body='';await this.load()}catch(e){this.error=e.message}finally{this.busy=false}}},
 
}
</script>
<template>
<section><button @click="toggle">现场问答与投票</button><div v-if="opened"><p role="alert">{{error}}</p><a :href="'/room-screen.html?event='+event.id" target="_blank" rel="noopener">打开公开投影</a> <img v-if="qr" :src="qr" width="100" height="100" alt="此场次入口二维码">
 <p>公开问题隐藏作者。系统保留作者关联供撤回和审核，当前版本未设置自动删除期限。</p>
 <form v-if="state.inside&&state.interactive" @submit.prevent="send('ask',{body})"><label>现场提问 <input required maxlength="350" v-model="body"></label><button :disabled="busy">提交审核</button></form><p v-else-if="state.interactive===false">现场互动已关闭，可查阅已公开的问题和答复。</p><p v-else-if="!state.host">签到后可提交问题、赞同和投票。</p>
 <campus-list :rows="state.questions" :fields="['question']" facet="stage" facet-label="问题状态" v-if="state.questions.length" v-slot="{items}"><article v-for="q in items" :key="q.id"><strong>{{q.question}}</strong> · {{ {pending:'待审核',public:'已公开',answered:'已回答'}[q.stage] }} · {{q.votes}} 赞同
 <button v-if="q.stage==='pending'&&(state.host||state.inside)" :disabled="busy" @click="send(state.host?'publish':'withdraw',{question:q.id})">{{state.host?'审核公开':'撤回'}}</button>
 <button v-if="state.interactive&&state.inside&&q.stage==='public'" @click="send('upvote',{question:q.id})">赞同</button><p v-if="q.response_text">主持人答复：{{q.response_text}}</p>
 <form v-if="state.host&&q.stage==='public'" @submit.prevent="send('answer',{question:q.id,body:reply[q.id]})"><input required maxlength="500" aria-label="答复" v-model="reply[q.id]"><button :disabled="busy">确认并发布答复</button></form></article></campus-list>
 <form v-if="state.interactive&&state.host&&!state.poll.length" @submit.prevent="send('poll',{prompt,a,b})"><label>单选投票 <input required v-model="prompt"></label><label>选项一 <input required v-model="a"></label><label>选项二 <input required v-model="b"></label><button :disabled="busy">开始投票</button></form>
 <campus-list :rows="state.poll" :fields="['prompt','choice_a','choice_b']" facet="stage" facet-label="投票状态" v-if="state.poll.length" v-slot="{items}"><div v-for="v in items"><h4>{{v.prompt}}</h4><p>{{v.choice_a}} {{v.a_count}} 票　{{v.choice_b}} {{v.b_count}} 票</p><p>{{v.stage==='open'?'进行中，结束前可改票。':'投票已结束。'}}</p><template v-if="v.stage==='open'"><button v-if="state.inside" v-for="(text,i) in [v.choice_a,v.choice_b]" @click="send('ballot',{choice:i+1})">投给{{text}}</button><button v-if="state.host" @click="send('endpoll')">结束投票</button></template></div></campus-list><h4>会后纪要</h4><p v-for="m in minutes" style="white-space:pre-wrap">{{m.body}}</p><div v-if="state.host"><button :disabled="busy" @click="note('suggest')">用本机模型归纳已公开问题</button><p>{{model}}</p><textarea aria-label="待确认纪要" maxlength="2400" v-model="draft" @focus="editRevision??=minutes[0]?.revision||0"></textarea><button :disabled="busy||!draft.trim()||draft.length>2400" @click="note('publish')">负责人确认并发布纪要</button><event-review-panel :event="event" :auth="auth"></event-review-panel></div></div></section>
</template>
