window.StudentChatPanel={
 props:['auth'],emits:['open','map','booked'],
 data(){return {threads:[],id:'',turns:[],q:'',busy:false,ready:false,status:'',partial:'',error:'',retry:null,controller:null,alive:true,bookingBusy:false}},
 async mounted(){
   try{
     let tab=sessionStorage.getItem('campus-chat-tab')||crypto.randomUUID();
     sessionStorage.setItem('campus-chat-tab',tab);
     const bound=await fetch('/compat/student-resume',{method:'POST',headers:{...this.auth,'X-Campus-Tab':tab}});
     if(!bound.ok)throw Error('未能启用刷新恢复，请重新登录');
     await this.list();
     if(this.threads.length)await this.select(this.threads.find(t=>t.id===sessionStorage.getItem('campus-chat-thread'))?.id||this.threads[0].id);
     else this.fresh();
     this.ready=true;
   }catch(e){this.error=e.message}
 },
 beforeUnmount(){this.alive=false;this.controller?.abort()},
 methods:{
   async read(path){const r=await fetch('/compat/student-chat'+path,{headers:this.auth,cache:'no-store'});const x=await r.json();if(!r.ok)throw Error(x.error);return x},
   async list(){this.threads=(await this.read('')).threads},
   fresh(){if(this.busy||this.bookingBusy)return;this.id=crypto.randomUUID();this.turns=[];this.q='';this.retry=null;this.error='';sessionStorage.setItem('campus-chat-thread',this.id)},
   async select(id){if(this.busy||this.bookingBusy)return;this.id=id;this.error='';this.retry=null;this.q='';try{const x=await this.read('?thread='+id);if(this.id===id){this.turns=x.turns;this.$nextTick(()=>{if(this.$refs.timeline)this.$refs.timeline.scrollTop=this.$refs.timeline.scrollHeight});sessionStorage.setItem('campus-chat-thread',id)}}catch(e){this.error=e.message}},
   async reserve(id){this.q='帮我报名 #'+id;await this.send()},
   bookingText(b){return {pending:'待本人确认',booked:'报名成功 · 正式席位，回执票号 '+b.ticket,expired:'确认已过期，请重新预览',dismissed:'已放弃本次报名',changed:'场次已变更，请重新核对',full:'正式席位已满，未加入候补',already:'已有报名记录，请查看我的行程',conflict:'与已有行程冲突，请查看我的行程'}[b.status]},
   async decide(t,dismiss){
     if(this.bookingBusy||this.busy)return;
     this.bookingBusy=true;this.error='';
     try{
       const r=await fetch('/api/'+(dismiss?'chatDismiss':'chatJoin'),{method:'POST',headers:this.auth,body:new URLSearchParams({thread:this.id,seq:t.seq,id:t.booking.event})});
       const x=await r.json();if(!r.ok)throw Error(x.error);t.booking=x;if(x.status==='booked')this.$emit('booked');
     }catch(e){this.error=e instanceof TypeError?'连接中断，结果待确认。重新载入对话可核对回执。':e.message}
     finally{this.bookingBusy=false}
   },
   async send(){
     const q=this.q.trim();if(!q||this.busy||this.bookingBusy||!this.ready)return;
     this.busy=true;this.error='';this.partial='';this.status='正在理解问题';this.controller=new AbortController();
     const requestId=this.retry?.q===q?this.retry.id:crypto.randomUUID();this.retry={q,id:requestId};
     try{
       const r=await fetch('/compat/student-chat',{method:'POST',headers:this.auth,signal:this.controller.signal,body:new URLSearchParams({q,thread:this.id,requestId,revision:this.turns.length})});
       if(!r.ok)throw Error((await r.json()).error);
       const reader=r.body.getReader(), decoder=new TextDecoder();let buffer='',complete=false;
       for(;;){const {value,done}=await reader.read();if(done)break;buffer+=decoder.decode(value,{stream:true});
         let n;while((n=buffer.indexOf('\n'))>=0){const f=JSON.parse(buffer.slice(0,n));buffer=buffer.slice(n+1);
           if(f.type==='delta')this.partial+=f.data;
           if(f.type==='status')this.status=f.data;
           if(f.type==='error')throw Error(f.data);
           if(f.type==='done'){if(!this.turns.some(t=>t.seq===f.data.seq))this.turns.push(f.data);complete=true}
         }
       }
       if(!complete)throw Error('连接中断，重新载入可查看已保存的回复');
       this.q='';this.retry=null;await this.list();this.$nextTick(()=>this.$refs.timeline && (this.$refs.timeline.scrollTop=this.$refs.timeline.scrollHeight));
     }catch(e){if(this.alive)this.error=e.message}
     finally{this.busy=false;this.partial='';this.status=''}
   }
 },
 template:`<section class="campus-chat" aria-label="校园助手">
 <aside><button :disabled="busy||!ready" @click="fresh">＋ 新对话</button><h3>最近对话</h3><button v-for="t in threads" :key="t.id" :aria-current="id===t.id?'page':null" :disabled="busy" @click="select(t.id)">{{t.title}}</button></aside>
 <main><div class="chat-timeline" ref="timeline"><div v-if="!turns.length&&!busy" class="chat-intro"><h2>想参加什么活动？</h2><p>查场次、看自己的行程，也可以接着问某一场的时间和地点。</p><button v-for="s in ['有哪些即将举行的活动？','推荐适合我的活动','看看我的行程']" :disabled="!ready" @click="q=s;send()">{{s}}</button></div>
 <article v-for="t in turns" :key="t.seq"><h3 class="chat-question">{{t.question}}</h3><small>校园助手 · {{t.model_name}}</small><p v-if="!t.booking||t.booking.status==='pending'">{{t.reply}}</p>
 <div class="chat-criteria" v-if="t.filters"><span v-for="v in [t.filters.topic,t.filters.place,t.filters.date,t.filters.period,t.filters.seat?'仅有余位':''].filter(Boolean)">{{v}}</span></div>
 <ol v-if="t.facts.length"><li v-for="f in t.facts" :key="f.id"><button @click="$emit('open',f.id)">{{f.title}}</button><span>{{f.starts}} · {{f.place}}</span><button @click="$emit('map',f.place,f.epoch||0)">查看地图</button><button v-if="!t.booking&&!f.state" :disabled="busy||bookingBusy" @click="reserve(f.id)">预览报名</button><div v-if="f.reason" class="chat-basis"><b>{{f.open?(f.free?'剩余 '+f.free+' 席':'已满，可候补'):'报名已关闭'}}</b> · {{f.reason}}<br>{{f.schedule}}<small>依据：场次、票据与本人行程 · {{f.checked}} 核对</small></div></li></ol><section v-if="t.booking" class="chat-basis" aria-label="报名确认"><strong role="status">{{bookingText(t.booking)}}</strong><template v-if="t.booking.status==='pending'"><p>确认截止 {{new Date(t.booking.expires*1000).toLocaleTimeString('zh-CN',{timeZone:'Asia/Shanghai'})}}（北京时间）</p><button class="primary" :disabled="bookingBusy||busy" @click="decide(t,false)">确认报名 · 仅正式席位</button> <button :disabled="bookingBusy||busy" @click="decide(t,true)">放弃本次报名</button></template></section></article>
 <div v-if="busy" class="chat-stream"><strong>{{q}}</strong><p role="status">{{status}}</p><p>{{partial}}</p></div></div>
 <p v-if="error" role="alert">{{error}} <button v-if="threads.some(t=>t.id===id)" @click="select(id)">重新载入对话</button></p>
 <form @submit.prevent="send"><label for="campus-chat-message">给校园助手发消息</label><textarea id="campus-chat-message" v-model="q" maxlength="600" rows="2" :disabled="busy" placeholder="例如：第二场在哪里？" @keydown.enter.exact.prevent="send"></textarea><div><small>报名需本人确认 · 北京时间</small><button class="primary" :disabled="busy||!ready||!q.trim()">发送</button></div></form></main></section>`
};
