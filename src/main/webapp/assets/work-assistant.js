window.WorkAssistant={
 props:['role','auth'],emits:['work'],
 data:()=>({q:'',turns:[],busy:false,error:'',controller:null}),
 computed:{examples(){return {club:['哪些草稿还没提交？','哪些场次有候补？'],admin:['哪些场次待审批？','查看已发布场次'],gate:['我有哪些可核验场次？','查看累计签到人数']}[this.role]||[]}},
 beforeUnmount(){this.controller?.abort()},
 methods:{
  async ask(text){
   const q=(text||this.q).trim();if(!q||this.busy)return;
   this.busy=true;this.error='';this.controller=new AbortController();
   try{
    const refs=(this.turns.at(-1)?.rows||[]).map(r=>r.id).join(',');
    const r=await fetch('/compat/work-assistant',{method:'POST',headers:this.auth,signal:this.controller.signal,body:new URLSearchParams({q,refs})});const x=await r.json();
    if(!r.ok){if(r.status===403)this.turns=[];throw Error(x.error)}
    this.turns.push({...x,q});this.q='';this.$nextTick(()=>this.$refs.end?.scrollIntoView({block:'nearest'}));
   }catch(e){if(e.name!=='AbortError')this.error=e.message}finally{this.busy=false}
  },
  date(x){return new Date(x*1000).toLocaleString('zh-CN',{timeZone:'Asia/Shanghai',hour12:false})}
 },
 template:`<section class="work-assistant" aria-label="工作台助手"><nav aria-label="常用查询"><button v-for="s in examples" :disabled="busy" @click="ask(s)">{{s}}</button></nav>
 <article v-for="(t,i) in turns" :key="i"><h3>{{t.q}}</h3><p>{{t.summary}}</p><ol><li v-for="r in t.rows" :key="r.id"><strong>{{r.title}}</strong><span>{{r.place}} · {{date(r.starts)}}</span><span>{{({draft:'草稿',pending:'待审批',live:'已发布',ended:'已结束',cancelled:'已取消',rejected:'已退回'})[r.phase]}} · 候补 {{r.waiting}} 人 · 累计签到 {{r.arrived}} 人</span><button @click="$emit('work',r.id)">{{role==='gate'?'打开核验工作台':role==='admin'&&r.phase==='pending'?'打开审批申请':'打开场次管理'}}</button></li></ol><small>{{t.source}} <template v-if="t.asOf">· {{new Date(t.asOf).toLocaleTimeString()}} 核对</template></small></article>
 <div ref="end"></div><p v-if="error" role="alert">{{error}}</p><form @submit.prevent="ask()"><label>向工作台助手提问<input v-model="q" maxlength="300" required placeholder="输入问题，或追问上一轮的第二场"></label><button class="primary" :disabled="busy||!q.trim()">{{busy?'正在查询':'发送'}}</button></form></section>`
};
window.PublicBoardQuestions={
 props:['events','place','day','now','synced'],emits:['locate'],
 data:()=>({q:'',asked:''}),
 computed:{
  result(){
   const q=this.asked;if(!q)return null;if(!this.synced)return {text:'正在等待公开大屏首次同步。'};
   if(/票码|手机号|名单|学号|密码|签到码/.test(q))return {text:'大屏只提供公开场次的汇总数据。'};
   const matches=this.events.filter(e=>q.includes(e.place)).map(e=>e.place).sort((a,b)=>b.length-a.length);
   const place=matches[0]||this.place,day=q.includes('全部日期')?'':q.includes('明天')?new Date(this.now+32*3600000).toISOString().slice(0,10):q.includes('今天')?new Date(this.now+8*3600000).toISOString().slice(0,10):this.day;
   const start=day?Date.parse(day+'T00:00:00+08:00')/1000:0;
   const list=this.events.filter(e=>(!place||e.place===place)&&(!day||e.starts<start+86400&&e.ends>start));
   let metric=q.includes('签到')?'arrived':q.includes('候补')?'waiting':q.includes('报名')?'booked':'';
   if(!metric&&!/场次|几场|多少场|活动数/.test(q))return {text:'可查询公开场次数、报名、候补或累计签到人数。'};
   const names={arrived:'各场累计签到人数合计',waiting:'各场候补人数合计',booked:'各场已报名人数合计'};
   const n=list.reduce((a,e)=>a+(Number(e[metric])||0),0);
   return {text:(place||'全校')+' · '+(day||'全部日期')+'：'+list.length+' 个公开场次'+(metric?'，'+names[metric]+' '+n+' 人次':'')+'。',place,day};
  }
 },
 template:`<details class="board-questions"><summary>问大屏数据</summary><form @submit.prevent="asked=q.trim()"><label>公开数据问题<input v-model="q" required maxlength="120" placeholder="例如：今天有几场活动？"></label><button>查询</button></form><button v-for="s in ['今天有几场活动？','累计签到人数是多少？']" @click="q=asked=s">{{s}}</button><p v-if="result" role="status">{{result.text}} <button v-if="result.place" @click="$emit('locate',result.place,result.day)">定位场馆</button></p></details>`
};
