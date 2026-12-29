const studentTopics={
 '阅读':['阅读','读书','书评','文学'],'摄影':['摄影','影像','相机','拍摄'],'运动':['运动','体育','跑步','篮球','田径'],'科技':['科普','科学','工程','人工智能','编程','机器人'],'艺术':['艺术','绘画','音乐','舞蹈','展览'],'公益':['志愿','公益','服务']
};
const studentOps={join:'报名',cancel:'取消报名',confirm:'确认候补席位',ticket:'查看电子票',detail:'查看详情'};
function studentPlan(q){
 if(/不要|别帮|怎么|如何|如果|假如|能不能|不要执行/.test(q))return 'unknown';
 if(/退票|取消报名|退出候补|撤销报名/.test(q))return 'cancel';
 if(/确认.{0,6}(候补|邀请|席位)|接受邀请/.test(q))return 'confirm';
 if(/我的待确认|待确认邀请|我的邀请/.test(q))return 'invites';
 if(/我的候补|我的排队/.test(q))return 'waiting';
 if(/我的.{0,3}(日程|安排|报名|活动)/.test(q))return 'mine';
 if(/查看.{0,4}票|电子票|打开票/.test(q))return 'ticket';
 if(/详情|介绍一下|打开/.test(q))return 'detail';
 if(/帮我报|替我报|我要报名|^报名|参加第|加入候补/.test(q))return 'join';
 if(/推荐|适合我|猜你喜欢/.test(q))return 'recommend';
 return 'find';
}
window.PersonalEventAgent={
 props:['events','mine','states','request','auth','catalog','refreshAll','joinFlow','displayTitle'],emits:['open','journey'],
 data:()=>({question:'',rows:[],recommendSeatsOnly:false,recommendQuery:'',interests:[],availableTopics:Object.keys(studentTopics),message:'',latest:'',busy:false,pending:null,action:'',useModel:false,prior:[],selected:0,lastAsk:'',receipt:null,controller:null}),
 beforeUnmount(){this.controller?.abort();this.closed=true},
 methods:{
 async assess(id){
   if(this.busy)return;this.busy=true;this.receipt=null;this.recommendQuery='';this.rows=[];this.action='';this.prior=[];this.latest='这场活动适合我的日程吗？';this.lastAsk='按当前报名与日程核对';
   try{await this.discard();const s=await this.snapshot(),e=s.events.find(x=>x.id===id);if(!e)throw Error('当前账号无法查看此活动');
    const overlaps=this.conflicts(e,s).filter(x=>x.id!==id),t=s.mine[id];
    const availability=t?(this.states[t.state]||t.state):this.openFor(e)?(this.free(e)?'可报名，剩余 '+this.free(e)+' 席':'名额已满，可加入候补'):'当前未开放报名';
    this.rows=[{e,reason:availability+' · '+(overlaps.length?'与以下行程重叠：'+overlaps.map(x=>this.displayTitle(x.title)).join('、'):'与已占用日程无重叠')}];this.prior=[id];this.selected=id;this.message='已核对这场活动。';
   }catch(error){this.message=error.message}finally{this.busy=false}
 },
 opLabel(op){return studentOps[op]},
 async discard(){const old=this.pending;this.pending=null;if(old?.intent)await this.json('auth/discardAction',{method:'POST',body:new URLSearchParams({intent:old.intent})});},
 async json(path,opts){return (await this.request(path,opts)).json()},
 async snapshot(){const s=await this.json('state');return {now:s.updated,events:s.events,mine:Object.fromEntries(s.mine.map(t=>[t.event_id,t]))}},
 pickInterest(t){this.interests=this.interests.includes(t)?this.interests.filter(v=>v!==t):[...this.interests,t]},
 conflicts(e,s){return CampusCatalog.conflicts(this.catalog,e,s.events,s.mine)},
 free(e){return Math.max(0,e.capacity-Number(e.booked||0)-Number(e.offered||0))},
 openFor(e){return e.registration_state==='open'},
 topic(e,t){return studentTopics[t].some(k=>e.title.includes(k))},
 async find(q,tool,word,s){
   const today=new Date(s.now).toLocaleDateString('sv-SE',{timeZone:'Asia/Shanghai'});
   const tomorrow=new Date(s.now+86400000).toLocaleDateString('sv-SE',{timeZone:'Asia/Shanghai'});
   const day=/明天/.test(q)?tomorrow:/今天|今晚/.test(q)?today:null;
   const typed=Object.keys(studentTopics).filter(t=>q.includes(t)||studentTopics[t].some(k=>q.includes(k)));
   const place=s.events.map(e=>e.place).filter(Boolean).sort((a,b)=>b.length-a.length).find(p=>q.includes(p));
   let enabled=false,graph=new Set(),graphFailed=false;
   if(tool==='recommend'){const me=await this.json('auth/me');enabled=Number(me.profile.personalized)===1;
    if(enabled){try{graph=new Set((await this.json('recommend')).map(x=>Number(x.id)))}catch{graphFailed=true}}}
   const history=enabled?s.events.filter(e=>['booked','in'].includes(s.mine[e.id]?.state)):[];
   const scored=[];
   for(const e of s.events){const t=s.mine[e.id],reason=[];let score=0;
     if((tool==='mine'&&!t)||(tool==='waiting'&&t?.state!=='waiting')||(tool==='invites'&&t?.state!=='offered'))continue;
     if(['recommend','find'].includes(tool)&&e.phase!=='live')continue;
     if(tool==='recommend'&&(!this.openFor(e)||t||this.conflicts(e,s).length))continue;
     if(day&&new Date(e.starts*1000).toLocaleDateString('sv-SE',{timeZone:'Asia/Shanghai'})!==day)continue;
     const hour=Number(new Intl.DateTimeFormat('en-GB',{timeZone:'Asia/Shanghai',hour:'2-digit',hourCycle:'h23'}).format(e.starts*1000));
     if((/下午/.test(q)&&(hour<12||hour>=18))||(/晚上|今晚/.test(q)&&hour<18))continue;
     if(place&&e.place!==place)continue;
     if(typed.length&&!typed.some(k=>this.topic(e,k)))continue;
     if(word&&!e.title.includes(word)&&!e.place.includes(word)&&!typed.length&&!place)continue;
     if(((tool==='recommend'&&this.recommendSeatsOnly)||/空位|有名额|不用候补/.test(q))&&(!this.free(e)||!this.openFor(e)||t))continue;
     if(tool==='recommend'){
       const tags=this.interests.filter(k=>this.topic(e,k));if(tags.length){score+=8;reason.push('本次选择：'+tags.join('、'))}
       if(enabled){
         const affinities=Object.keys(studentTopics).filter(tag=>this.topic(e,tag))
           .map(tag=>({tag,count:history.filter(prev=>this.topic(prev,tag)).length}))
           .sort((a,b)=>b.count-a.count);
         const liked=affinities[0];
         if(liked?.count){score+=3+Math.min(3,liked.count-1);reason.push('与你已报名或参加的'+liked.tag+'活动同主题（'+liked.count+' 场）')}
         if(graph.has(e.id)){score+=6;reason.push('你的参与记录与此活动有图谱关联')}}
       if(this.free(e)){score+=2;reason.push('还有 '+this.free(e)+' 个可报名名额')}else reason.push('已满，可候补');
       reason.push('与已占用日程无重叠');
     }else if(t)reason.push(this.states[t.state]||t.state);
     scored.push({e,reason:reason.join(' · '),score});
   }
   scored.sort((a,b)=>b.score-a.score||a.e.starts-b.e.starts||a.e.id-b.e.id);
   this.rows=scored.slice(0,5);this.prior=this.rows.map(r=>r.e.id);this.selected=0;
   this.message=scored.length?'找到 '+scored.length+' 场，显示前 '+this.rows.length+' 场。':'没有匹配场次，可更换日期、兴趣或场馆。';
   if(tool==='recommend')this.recommendQuery={text:q,word};
   if(tool==='recommend')this.message+=(enabled?(graphFailed?' 图谱暂不可用，已按本人参与记录、本次兴趣与实时名额排序。':' 已排除你的已有票和冲突场次。'):' 个性化已关闭，仅参考本次选择、实时名额和时间。');
 },
 async changeRecommendationScope(seatsOnly){
   if(this.busy||!this.recommendQuery||this.recommendSeatsOnly===seatsOnly)return;
   const query=this.recommendQuery;this.busy=true;this.recommendSeatsOnly=seatsOnly;
   try{await this.find(query.text,'recommend',query.word,await this.snapshot())}
   catch(error){this.recommendSeatsOnly=!seatsOnly;this.message=error.message}
   finally{this.busy=false}
 },
 async ask(text,model=false){
   const q=text.trim();if(/[A-Za-z0-9_-]{43,}/.test(q)){this.question='';this.message='请勿向助手发送票码或登录凭证。';return;}if(!q||this.busy)return;if(q==='确认办理'&&this.pending){await this.execute();return}
   if(/^(算了|不用了|取消操作)$/.test(q)){await this.discard();this.action='';this.message='已取消本次操作。';return}
   this.busy=true;this.receipt=null;this.recommendQuery='';this.rows=[];this.action='';this.latest=q;this.question='';this.message='正在查询…';
   try{await this.discard();let tool=studentPlan(q),word='';
    if(model){this.controller=new AbortController();const r=await fetch('/compat/student-intent',{method:'POST',headers:this.auth,body:new URLSearchParams({q}),signal:this.controller.signal});const x=await r.json();if(!r.ok){
       if(r.status!==503||studentOps[tool]||tool==='unknown')throw Error(x.error);
       this.lastAsk='模型不可用 · 快捷查询';
     }else{tool=x.tool;word=x.keyword;this.lastAsk=x.model}}else this.lastAsk='快捷解析';
    if(this.closed)return;
    if(tool==='unknown'){this.message='请说明你想找什么活动，或选择下方的快捷操作。';return}
    const s=await this.snapshot();
    if(studentOps[tool]){
      const index=q.match(/第([一二三四五1-5])(?:个|场|项)?/),idMatch=q.match(/#(\d+)/);
      let id=idMatch?Number(idMatch[1]):index?this.prior[('一二三四五'.indexOf(index[1])+1||Number(index[1]))-1]:null;
      const exact=s.events.filter(e=>q.includes(e.title));if(!id&&!index&&!idMatch&&exact.length===1)id=exact[0].id;
      if(!id&&!index&&!idMatch&&/这场|这个|它/.test(q))id=this.selected;
      if(id){await this.prepare(tool,s.events.find(e=>e.id===id),s);return}
      if(index||idMatch){this.message='没有找到这个编号或序号，请先查询活动。';return}
      const matches=s.events.filter(e=>this.allowed(tool,e,s)&&(!word||e.title.includes(word)||e.place.includes(word)));
      const terms=q.replace(/帮我|替我|我要|请|取消报名|确认候补席位|查看电子票|查看详情|报名|参加|加入候补|打开|活动|这场|[\s，。！？]/g,'').trim();
      const narrowed=(!model&&terms)?matches.filter(e=>e.title.includes(terms)||e.place.includes(terms)):matches;
      if(narrowed.length===1){await this.prepare(tool,narrowed[0],s);return}
      this.rows=narrowed.slice(0,5).map(e=>({e,reason:this.states[s.mine[e.id]?.state]||''}));this.prior=this.rows.map(r=>r.e.id);this.action=tool;
      this.message=this.rows.length?'请选择要'+studentOps[tool]+'的具体场次。':'当前没有可办理的匹配场次。';return;
    }
    if(tool==='find'&&!word){word=q.replace(/帮我|找一找|查询|查找|看看|活动|有没有|还有名额|有名额|空位|今天|明天|下午|晚上|全校|的|[\s，。！？]/g,'').trim()}
    await this.find(q,tool,word,s)
   }catch(e){if(!this.closed)this.message=e.message||'读取失败，请重试。'}finally{this.busy=false}
 },
 allowed(op,e,s){if(!e)return false;const t=s.mine[e.id];return op==='join'?this.openFor(e)&&!t:op==='confirm'?t?.actionVersion===1&&t.canConfirm&&t.expires*1000>s.now&&e.ends*1000>s.now:op==='cancel'?t?.actionVersion===1&&t.canCancel&&e.ends*1000>s.now&&(t.state!=='offered'||t.expires*1000>s.now):op==='ticket'?t?.state==='booked':true},
 async prepare(op,e,s){if(!this.allowed(op,e,s)){this.message='该场次目前不满足办理条件，请重新查询。';return}this.selected=e.id;this.action='';if(op==='detail'){this.$emit('open',e.id);this.message='已打开活动详情。';return}if(op==='ticket'){this.$emit('journey',e.id);this.message='已定位到这次行程，可自行出示电子票。';return}
 const t=s.mine[e.id],snapshot=op==='join'?{}:{ticketId:t.ticket_id,ticketState:t.state,expires:t.expires,revision:t.revision,actionVersion:t.actionVersion};
 const intent=await this.json('auth/prepareAction',{method:'POST',body:new URLSearchParams({id:e.id,action:op,...snapshot})});if(this.closed)return;
 this.pending={intent:intent.code,snapshot,op,id:e.id,title:this.displayTitle(e.title),revision:e.revision,ticket:s.mine[e.id]?.ticket_id,place:e.place,starts:e.starts};this.message=op==='cancel'?'取消会释放席位或放弃候补顺位。':op==='join'?(this.free(e)?'将按实时名额提交报名。':'当前已满，提交后将加入候补。'):'确认后将占用预留席位。'},
 async choose(op,e){if(this.busy)return;this.busy=true;this.receipt=null;try{await this.discard();const s=await this.snapshot();await this.prepare(op,s.events.find(x=>x.id===e.id),s)}catch(x){this.message=x.message}finally{this.busy=false}},
 async execute(){if(!this.pending||this.busy)return;const a=this.pending;this.pending=null;this.busy=true;try{const s=await this.snapshot(),e=s.events.find(x=>x.id===a.id);if(!this.allowed(a.op,e,s)||e.revision!==a.revision||s.mine[a.id]?.ticket_id!==a.ticket){this.rows=[];this.prior=[];this.message=a.op==='join'&&(!e||!this.openFor(e))?'该场次当前未开放报名，本次未提交。':'场次或票据状态已变，本次未提交，请重新选择。';return}
 if(a.op==='join'){const result=await this.joinFlow(a.id,false,a.intent);if(result!=='done'){this.message=result||'请先处理日程冲突提示。';return}}
 else{await this.request(a.op+'?id='+a.id,{method:'POST',body:new URLSearchParams({intent:a.intent,...a.snapshot})});await this.refreshAll()}
 const t=(await this.snapshot()).mine[a.id];if(!t&&a.op!=='cancel'){this.message='已提交，暂未查到票据，请在我的行程核对。';return}this.message='「'+this.displayTitle(e.title)+'」'+(t?(this.states[t.state]||t.state):'已取消报名')+'。';this.receipt={id:e.id,booked:!!t,title:this.displayTitle(e.title),place:e.place,state:t?.state};this.rows=[];this.prior=[];
 }catch(e){this.message=e.message+'；可查询我的日程核对当前状态。'}finally{this.busy=false}}
 },
 template:`<section class="panel student-concierge assistant-work"><h2>活动助手</h2>
 <form @submit.prevent="ask(question,useModel)" class="concierge-form"><label>你想参加什么活动？<input aria-label="给活动助手发消息" v-model="question" required maxlength="160" placeholder="例如：找明天下午有名额的摄影活动"></label><button class="primary" :disabled="busy">发送</button></form>
 <div class="assistant-shortcuts"><button v-for="q in ['给我推荐活动','还有名额的活动','我的待确认邀请']" :disabled="busy" @click="ask(q)">{{q}}</button></div>
 <wb-dialog title="本次兴趣与查询设置" class="assistant-settings"><div class="actions"><button v-for="t in availableTopics" :aria-pressed="interests.includes(t)" @click="pickInterest(t)">{{interests.includes(t)?'✓ ':''}}{{t}}</button></div><label><input type="checkbox" v-model="useModel">使用 AI 理解输入的问题</label><p v-if="useModel">仅发送本次问题，请勿输入密码或票码。</p></wb-dialog>
 <p v-if="latest" class="asked">你的问题 · {{latest}}</p><p v-if="message && !receipt" role="status">{{message}}</p><small v-if="lastAsk">{{lastAsk}}</small>
 <section v-if="pending" class="agent-confirm"><h3>{{({join:'确认报名信息',cancel:'确认取消报名',confirm:'确认候补信息'})[pending.op]}}</h3><strong>{{pending.title}}</strong><p>{{pending.place}} · {{new Date(pending.starts*1000).toLocaleString()}}</p><p>{{pending.op==='cancel'?'提交后会释放席位或放弃当前候补顺位。':pending.op==='confirm'?'提交后会占用本次预留的席位。':'以提交时的实时余位为准，名额已满时将进入候补。'}}</p><div class="actions"><button class="primary" :disabled="busy" @click="execute">确认办理</button><button :disabled="busy" @click="discard().then(()=>message='已撤回本次操作。').catch(()=>message='网络中断，请核对状态。')">先不办理</button></div></section>
 <section v-if="receipt" class="assistant-receipt" role="status"><h3>{{receipt.state==='waiting'?'已加入候补':receipt.state==='booked'?'席位已确认':message}}</h3><p>{{receipt.title}} · {{receipt.place}}</p><p v-if="receipt.state==='waiting'">可在我的行程查看候补状态。</p><button @click="receipt.booked?$emit('journey',receipt.id):$emit('open',receipt.id)">{{receipt.booked?'查看这次行程':'返回活动详情'}}</button></section>
 <div v-if="recommendQuery && !pending && !receipt" class="assistant-shortcuts" role="group" aria-label="推荐名额范围"><button :aria-pressed="!recommendSeatsOnly" :disabled="busy" @click="changeRecommendationScope(false)">包含候补</button><button :aria-pressed="recommendSeatsOnly" :disabled="busy" @click="changeRecommendationScope(true)">仅看有余位</button></div>
 <ol v-if="rows.length && !pending" class="agent-matches"><li v-for="r in rows" :key="r.e.id"><small>{{r.e.place}} · {{new Date(r.e.starts*1000).toLocaleString()}}</small><h3><button :disabled="busy" @click="choose('detail',r.e)">{{displayTitle(r.e.title)}}</button></h3><p v-if="r.reason">{{r.reason}}</p><button v-if="action && action!=='detail'" :disabled="busy" @click="choose(action,r.e)">{{opLabel(action)}}</button><button v-else-if="!mine[r.e.id] && openFor(r.e)" :disabled="busy" @click="choose('join',r.e)">{{free(r.e)?'办理报名':'加入候补'}}</button><button v-else-if="mine[r.e.id]" @click="$emit('journey',r.e.id)">查看这次行程</button></li></ol></section>`
};
