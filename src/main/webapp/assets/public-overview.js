const CAMPUS_BLIND_ALIASES={"体育馆":"示范体育馆","田径场":"示范运动场","图书馆总馆":"示范学习中心","图书馆东馆":"示范学习分馆","讲堂群":"示范讲堂","南教楼":"示范教学楼"};
const CAMPUS_BLIND_PROFILE=new URLSearchParams(location.search).get('profile')==='blind-review'||new URLSearchParams(location.search).get('profile')==='competition-demo';
window.PublicOverview={
 props:['venue','date','view','wall','canOpen','taskName'],emits:['detail','filter','work'],
  data(){return {data:null,place:this.venue||'',dayFilter:this.date||'',viewMode:this.view||'flat',expanded:0,schedulePeriod:'today',venuePage:1,wallPage:1,scheduleSearch:'',scheduleOpen:false,shareFeedback:'',shareFallback:'',error:'',pending:false,streamConnected:false,blind:CAMPUS_BLIND_PROFILE}},
 computed:{
  selectedPin(){return this.pins.find(v=>v.name===this.place)},
  campusName(){return this.blind?'示范校园':'主校区'},
  wallEvent(){return this.wall?this.events.find(e=>e.id===this.expanded):null},
  events(){return this.data?.events||[]},
  names(){return [...new Set([...this.pins.map(v=>v.name),...this.events.map(e=>e.place),...(this.place?[this.place]:[])])]},
  pins(){return CampusPlaces.filter(pin=>(this.data?.venues||[]).some(v=>v.id===pin.id && v.name===pin.name))},now(){return (this.data?.updated||0)/1000},
  today(){const start=Date.parse(this.day(this.now)+'T00:00:00+08:00')/1000;return this.events.filter(e=>e.starts<start+86400&&e.ends>start)},
  running(){return this.today.filter(e=>e.starts<=this.now&&this.now<e.ends)},
  dated(){if(!this.dayFilter || this.wall)return this.events;const start=Date.parse(this.dayFilter+'T00:00:00+08:00')/1000;return this.events.filter(e=>e.starts<start+86400&&e.ends>start)},
  selected(){return this.dated.filter(e=>!this.place||e.place===this.place).sort((a,b)=>Number(a.ends<=this.now)-Number(b.ends<=this.now)||a.starts-b.starts)},
  wallLink(){return '/display.html'+(this.place?'?'+new URLSearchParams({venue:this.place}):'')},
  scopedToday(){return this.today.filter(e=>!this.place||e.place===this.place)},
  upcoming(){return this.events.filter(e=>e.ends>this.now&&(!this.place||e.place===this.place)).sort((a,b)=>a.starts-b.starts||a.id-b.id)},
  agenda(){return this.upcoming.slice(0,5)},
  venuePages(){return Math.max(1,Math.ceil(this.selected.length/8))},wallPages(){return Math.max(1,Math.ceil(this.scheduleRows.length/8))},scheduleRows(){const query=this.scheduleSearch.trim().toLocaleLowerCase();const rows=this.schedulePeriod==='today'?this.scopedToday:this.upcoming;return rows.filter(e=>(e.title+' '+e.place).toLocaleLowerCase().includes(query)).sort((a,b)=>a.starts-b.starts||a.id-b.id)},
  ranked(){return this.scopedToday.filter(e=>e.waiting>0).sort((a,b)=>b.waiting-a.waiting).slice(0,4)},
  trend(){const last=Math.floor(this.now/300),counts=new Map((this.data?.trend||[]).map(t=>[Number(t.bucket),Number(t.n)]));return Array.from({length:12},(_,i)=>({t:(last-11+i)*300,n:counts.get((last-11+i)*300)||0}))},
  attendanceBars(){const groups=new Map();for(const e of this.today){if(this.place && e.place!==this.place)continue;const key=this.place?e.id:e.place;const row=groups.get(key)||{key,label:this.place?e.title:e.place,n:0};row.n+=Number(e.arrived)||0;groups.set(key,row)}return [...groups.values()].sort((a,b)=>b.n-a.n||a.label.localeCompare(b.label,'zh-CN')).slice(0,5)},
  peak(){return Math.max(1,...this.trend.map(t=>t.n))}
 },
 watch:{venuePages(n){this.venuePage=Math.min(this.venuePage,n)},wallPages(n){this.wallPage=Math.min(this.wallPage,n)},scheduleSearch(){this.wallPage=1},schedulePeriod(){this.wallPage=1},dayFilter(){this.venuePage=1},place(){this.venuePage=1;this.wallPage=1;if(this.wall){this.$refs.wallDetail?.close();this.$refs.schedule?.close()}},wallEvent(event){if(!event&&this.$refs.wallDetail?.open)this.$refs.wallDetail.close()},venue(v){this.place=v||''},date(v){this.dayFilter=v||''},view(v){this.viewMode=v||'flat'}},
 mounted(){
  this.control=new AbortController();this.read();
  this.timer=setInterval(()=>this.read(),15000);
  if(this.wall){window.addEventListener('popstate',this.restoreWallVenue);this.connectStream();window.addEventListener('offline',this.offline);window.addEventListener('online',this.resume);document.addEventListener('visibilitychange',this.onVisibility)}
 },
 beforeUnmount(){window.removeEventListener('popstate',this.restoreWallVenue);this.control.abort();this.stopStream();clearInterval(this.timer);clearTimeout(this.refreshTask);window.removeEventListener('offline',this.offline);window.removeEventListener('online',this.resume);document.removeEventListener('visibilitychange',this.onVisibility)},
 methods:{
  restoreWallVenue(){
   if(!this.data)return;
   const venue=new URLSearchParams(location.search).get('venue')||'';
   this.place=this.pins.some(v=>v.name===venue)||this.events.some(e=>e.place===venue)?venue:'';
   if(venue&&!this.place)history.replaceState(null,'',this.wallLink);
  },
  filter(place,date,view){this.place=place;this.dayFilter=date;this.viewMode=view;this.expanded=0;this.shareFeedback=this.shareFallback='';if(!this.wall)this.$emit('filter',{place,date,view});else if(location.pathname+location.search!==this.wallLink)history.pushState(null,'',this.wallLink)},
  async returnToCampus(event){
   if(event.ctrlKey||event.metaKey||event.shiftKey||event.altKey)return;
   event.preventDefault();
   this.filter('',this.dayFilter,this.viewMode);
   await this.$nextTick();
   this.$refs.wallHeading.focus();
  },
  async share(){const url=location.origin+location.pathname+location.hash;try{await navigator.clipboard.writeText(url);this.shareFeedback='已复制场馆和日期链接。';this.shareFallback=''}catch{this.shareFallback=url;this.shareFeedback='可复制下方链接。'}},
  openSchedule(period){
   this.schedulePeriod=period;
   this.scheduleSearch='';
   this.scheduleOpen=true;
   this.$refs.schedule.showModal();
  },
  async openWallEvent(id){
   this.expanded=id;
   await this.$nextTick();
   if(this.wallEvent&&!this.$refs.wallDetail.open)this.$refs.wallDetail.showModal();
  },
  showDetail(id){if(!this.canOpen || this.canOpen(id))this.$emit('detail',id);else this.expanded=this.expanded===id?0:id},
  day(t){return new Date((Number(t)+28800)*1000).toISOString().slice(0,10)},
  time(t){return new Date(t*1000).toLocaleString('zh-CN',{timeZone:'Asia/Shanghai',month:'numeric',day:'numeric',hour:'2-digit',minute:'2-digit',hour12:false})},
  stopStream(){
   clearTimeout(this.admissionTimer);
   clearInterval(this.streamPingTimer);
   this.streamPingTimer=null;
   if(this.control.signal.aborted){clearTimeout(this.reconnectTask);this.reconnectTask=null}
   const socket=this.socket;this.socket=null;this.streamConnected=false;if(socket)socket.close();
  },
  offline(){this.stopStream();this.error=this.data?'连接中断，显示最后一次成功同步的数据。':'连接中断，等待首次同步。';this.inflight?.abort()},
  resume(){if(this.control.signal.aborted)return;this.queueRead();this.connectStream()},
  onVisibility(){if(!document.hidden)this.resume()},
  connectStream(){
   if(this.socket || this.reconnectTask || !navigator.onLine || this.control.signal.aborted)return;
   const ws=new WebSocket((location.protocol==='https:'?'wss://':'ws://')+location.host+'/live?initial=refresh');
   this.socket=ws;
   this.admissionTimer=setTimeout(()=>{if(this.socket===ws&&!this.streamConnected)ws.close()},10000);
   ws.onopen=()=>{
    if(this.socket!==ws)return;
    this.streamPongAt=Date.now();
    clearInterval(this.streamPingTimer);
    this.streamPingTimer=setInterval(()=>{
     if(this.socket!==ws||ws.readyState!==WebSocket.OPEN)return;
     if(Date.now()-this.streamPongAt>36000){ws.close();return}
     ws.send('ping');
    },15000);
   };
   ws.onmessage=e=>{
    if(this.socket!==ws||(e.data!=='refresh'&&e.data!=='pong'))return;
    this.streamPongAt=Date.now();
    if(e.data==='pong')return;
    clearTimeout(this.admissionTimer);
    this.retryCount=0;
    this.streamConnected=true;
    this.queueRead();
   };
   ws.onclose=({code})=>{
    if(this.socket!==ws)return;
    clearTimeout(this.admissionTimer);
   clearInterval(this.streamPingTimer);
   this.streamPingTimer=null;
    this.socket=null;
    this.streamConnected=false;
    if(!navigator.onLine||this.control.signal.aborted)return;
    const attempt=this.retryCount||0;
    this.retryCount=Math.min(attempt+1,6);
    const delay=Math.min(30000,(code===1013?5000:2500)*2**attempt);
    this.reconnectTask=setTimeout(()=>{this.reconnectTask=null;this.connectStream()},delay+Math.random()*500);
   };
  },
  queueRead(){if(this.refreshTask||this.control.signal.aborted)return;this.refreshTask=setTimeout(()=>{this.refreshTask=null;this.read()},100)},
  async read(){
   if(this.control.signal.aborted)return;if(!navigator.onLine){this.offline();return}if(this.pending){this.dirty=true;return}
   this.pending=true;const request=new AbortController();this.inflight=request;const stop=()=>request.abort();this.control.signal.addEventListener('abort',stop,{once:true});const timeout=setTimeout(stop,8000);
   try{const r=await fetch('/api/board',{credentials:'omit',cache:'no-store',signal:request.signal});if(!r.ok)throw Error();const snapshot=await r.json();if(!request.signal.aborted){this.data=snapshot;if(this.wall)this.restoreWallVenue();this.error=''}}
   catch{if(!this.control.signal.aborted&&navigator.onLine)this.error='更新暂停，请重试。'}
   finally{clearTimeout(timeout);this.control.signal.removeEventListener('abort',stop);this.pending=false;this.inflight=null;if(this.dirty){this.dirty=false;this.queueRead()}}
  },
  openAttendanceRow(row){if(this.place)this.openWallEvent(row.key);else this.filter(row.key,this.dayFilter,this.viewMode)},
  venue(name){return this.blind&&CAMPUS_BLIND_ALIASES[name]?CAMPUS_BLIND_ALIASES[name]:name},
  count(name){return (this.wall?this.today:this.dated).filter(e=>e.place===name).length},
  total(key){return this.scopedToday.reduce((n,e)=>n+Number(e[key]||0),0)}
 },
 template:`<section :class="wall?'public-wall':'public-overview'"><header><div><nav v-if="wall&&place" class="wall-breadcrumb" aria-label="大屏位置"><a href="/display.html" @click="returnToCampus">全校总览</a><span aria-hidden="true"> / </span><span aria-current="page">{{venue(place)}}</span></nav><h1 ref="wallHeading" :tabindex="wall?-1:null">{{wall?(place?venue(place)+'活动总览':'校园活动运行总览'):'校园总览'}}</h1><p>{{campusName}} <span v-if="data"> · 最近同步 {{time(now)}}:{{String(new Date(now*1000).getSeconds()).padStart(2,'0')}}</span><span v-if="wall && !error" class="sync-mode">{{streamConnected?'实时连接':'定时同步'}}</span></p></div><a v-if="!wall" :href="wallLink" target="_blank" rel="noopener">打开实时大屏 ↗</a><button v-else @click="$el.requestFullscreen?.()">全屏展示</button></header><p v-if="error" role="status" class="wall-warning">{{error}} <button @click="resume">重新同步</button></p><p v-if="!data && !error">正在读取公开场次…</p>
 <template v-if="data"><div v-if="wall" class="wall-kpis"><div v-for="item in [['今日场次',scopedToday.length,'场'],['进行中',scopedToday.filter(e=>e.starts<=now&&now<e.ends).length,'场'],['今日场次已确认报名',total('booked'),'人次'],['今日场次累计签到',total('arrived'),'人次']]"><span>{{item[0]}}</span><strong>{{item[1]}} <small>{{item[2]}}</small></strong></div></div>
 <nav v-if="wall" class="wall-shortcuts" aria-label="大屏快捷操作">
  <button @click="openSchedule('today')">活动日程</button><button @click="$refs.wallMap.focus()">场馆地图</button><button @click="$refs.wallTrend.focus()">签到趋势</button>
 </nav>
 <p v-if="place && !pins.some(v=>v.name===place)">此场馆暂无地图定位，可查看场次列表。</p><div class="public-layout"><section v-if="wall" class="wall-agenda"><h2>进行中与即将开始</h2><p v-if="!agenda.length">{{place||'全校'}}暂无进行中或即将开始的公开场次</p><div v-for="e in agenda" :key="e.id"><small>{{e.starts<=now?'进行中':'即将开始'}}</small><strong><button class="wall-event-link" @click="openWallEvent(e.id)">{{e.title}}</button></strong><p>{{time(e.starts)}} · {{e.place}}</p></div><button v-if="upcoming.length>agenda.length" class="wall-list-button" @click="openSchedule('upcoming')">查看全部 {{upcoming.length}} 场</button></section>
 <section class="public-map" ref="wallMap" :tabindex="wall?-1:null"><h2 v-if="wall">场馆活动分布 <small>今日场次数</small></h2><div v-if="!wall" class="map-filters"><label>活动日期<input type="date" :value="dayFilter" @change="filter(place,$event.target.value,viewMode)"></label><button v-if="dayFilter" @click="filter(place,'',viewMode)">全部日期</button><button @click="share">分享当前视图</button><span role="status">{{shareFeedback}}</span><input v-if="shareFallback" aria-label="分享链接" readonly :value="shareFallback" @focus="$event.target.select()"><div role="group" aria-label="查看方式"><button v-for="m in [['flat','平面图'],['model','三维模型'],['list','列表']]" :aria-pressed="viewMode===m[0]" @click="filter(place,dayFilter,m[0])">{{m[1]}}</button></div></div><div v-if="viewMode==='flat' || wall" class="campus-map-image"><img src="/assets/campus-overview-map.webp" :alt="campusName+'导览图'"><button v-for="(v,index) in pins" :key="v.name" :aria-label="venue(v.name)" :aria-pressed="place===v.name" :style="{left:v.x+'%',top:v.y+'%'}" @click="filter(v.name,dayFilter,viewMode)"><span class="pin-caption">{{venue(v.name)}} · {{count(v.name)}}</span><span v-if="wall" class="pin-number">{{index+1}}</span></button></div><campus-scene v-else-if="viewMode==='model'" :events="dated" :focus="place" @select="filter($event,dayFilter,viewMode)" @open="showDetail"></campus-scene><a v-if="!blind && !wall && viewMode!=='list'" class="map-source" href="/assets/campus-cover.webp" target="_blank" rel="noopener">查看校园示意导览图 ↗</a><div v-if="wall" class="wall-map-key" role="group" aria-label="地图场馆"><button v-for="(v,index) in pins" :key="v.id" :aria-pressed="place===v.name" @click="filter(v.name,dayFilter,viewMode)"><small>{{index+1}}</small>{{venue(v.name)}}<span>{{count(v.name)}} 场</span></button></div></section>
 <aside><label>场馆<select :value="place" @change="filter($event.target.value,dayFilter,viewMode)"><option value="">全校场馆</option><option v-for="n in names" :value="n">{{venue(n)}}</option></select></label><h2>{{venue(place)||'全校'}}{{wall?'今日场次':'活动'}}</h2><figure v-if="!wall && selectedPin?.photo" class="overview-photo"><img :key="selectedPin.id" :src="'/assets/'+selectedPin.photo" :alt="venue(selectedPin.name)+'场馆实景'"><figcaption>{{venue(selectedPin.name)}} · 场馆示意</figcaption></figure><p v-if="!(wall?scopedToday:selected).length">所选场馆和日期暂无公开场次。</p><div v-for="e in (wall?scopedToday.slice(0,3):selected.slice((venuePage-1)*8,venuePage*8))" :key="e.id"><strong v-if="wall"><button class="wall-event-link" @click="openWallEvent(e.id)">{{e.title}}</button></strong><button v-else @click="showDetail(e.id)">{{e.title}}</button><p>{{time(e.starts)}} · {{venue(e.place)}}</p><button v-if="!wall && taskName?.(e.id)" @click="$emit('work',e.id)">{{taskName(e.id)}}</button><p v-if="!wall && expanded===e.id">结束 {{time(e.ends)}} · 名额 {{e.capacity}} 人 · 已确认 {{e.booked}} 人</p></div><nav class="overview-pages" aria-label="场次翻页" v-if="!wall&&venuePages>1"><button :disabled="venuePage<=1" @click="venuePage--">上一页</button><span>{{venuePage}} / {{venuePages}}</span><button :disabled="venuePage>=venuePages" @click="venuePage++">下一页</button></nav><template v-if="wall"><button class="wall-list-button" @click="openSchedule('today')">查看完整日程</button><h2>候补人数较多的场次</h2><p v-if="!ranked.length">今日场次暂无候补</p><p v-for="e in ranked">{{e.title}} · {{e.waiting}} 人</p></template></aside></div>
 <div v-if="wall" class="wall-bottom"><section class="wall-trend" ref="wallTrend" tabindex="-1"><h2>全校近一小时签到</h2><div class="buckets"><div v-for="b in trend"><strong>{{b.n}}</strong><i :style="{height:(3+36*b.n/peak)+'px'}"></i><small>{{time(b.t).split(' ').pop()}}</small></div></div><small>{{time(trend[0].t)}} 至 {{time(now)}} · 每 5 分钟签到人次</small></section><section class="venue-bars"><h2>{{place?place+' · 今日场次累计签到':'今日场次累计签到 · 按场馆'}}</h2><p v-if="!attendanceBars.length">今日暂无场次</p><small v-else>按累计人次排序，最多显示 5 项</small><div v-for="v in attendanceBars" :key="v.key" class="venue-bar"><button class="wall-event-link" @click="openAttendanceRow(v)">{{v.label}}</button><i :style="{width:(100*v.n/Math.max(1,attendanceBars[0].n))+'%'}"></i><b>{{v.n}} 人次</b></div></section></div>
 <dialog v-if="wall" ref="schedule" class="wall-detail wall-schedule" aria-labelledby="wall-schedule-title" @close="scheduleOpen=false">
  <header><h2 id="wall-schedule-title">{{place||'全校'}}活动日程</h2><button @click="$refs.schedule.close()">返回大屏</button></header>
  <div class="schedule-tools"><label>时间范围<select v-model="schedulePeriod"><option value="today">今日全部</option><option value="upcoming">进行中与即将开始</option></select></label><label>搜索场次<input type="search" v-model="scheduleSearch" placeholder="活动或场馆名称"></label></div>
  <p role="status">{{scheduleRows.length?'共 '+scheduleRows.length+' 场':'没有符合条件的场次'}}</p>
  <ol><li v-for="e in scheduleRows.slice((wallPage-1)*8,wallPage*8)" :key="e.id"><button class="wall-event-link" @click="openWallEvent(e.id)">{{e.title}}</button><small>{{time(e.starts)}} · {{e.place}} · {{e.ends<=now?'已结束':e.starts<=now?'进行中':'即将开始'}}</small></li></ol><nav class="overview-pages" aria-label="场次翻页" v-if="wallPages>1"><button :disabled="wallPage<=1" @click="wallPage--">上一页</button><span>{{wallPage}} / {{wallPages}}</span><button :disabled="wallPage>=wallPages" @click="wallPage++">下一页</button></nav>
 </dialog>
 <dialog v-if="wall" ref="wallDetail" class="wall-detail" aria-labelledby="wall-detail-title" @close="expanded=0">
  <template v-if="wallEvent"><header><h2 id="wall-detail-title">{{wallEvent.title}}</h2><button autofocus @click="$refs.wallDetail.close()">{{scheduleOpen?'返回日程':'返回大屏'}}</button></header>
  <p>{{wallEvent.place}} · {{wallEvent.ends<=now?'已结束':wallEvent.starts<=now?'进行中':'即将开始'}}</p>
  <dl><dt>开始时间</dt><dd>{{time(wallEvent.starts)}}</dd><dt>结束时间</dt><dd>{{time(wallEvent.ends)}}</dd>
  <dt>活动名额</dt><dd>{{wallEvent.capacity}} 人</dd><dt>已确认报名</dt><dd>{{wallEvent.booked}} 人</dd>
  <dt>候补人数</dt><dd>{{wallEvent.waiting}} 人</dd><dt>累计签到</dt><dd>{{wallEvent.arrived}} 人</dd></dl></template>
 </dialog></template><public-board-questions :events="events" :synced="!!data" :now="now*1000" :day="wall?day(now):dayFilter" :place="place" @locate="(p,d)=>filter(p,d,viewMode)"></public-board-questions></section>`,
 components:{PublicBoardQuestions:window.PublicBoardQuestions,CampusScene:window.CampusScene}
};
