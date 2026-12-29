window.BoardMetricsPanel={
 props:['places'],emits:['open','locate'],
 data:()=>({query:'本周候补最多的五场活动',period:'week',metric:'waiting',place:'',result:null,error:'',busy:false,hint:'',seq:0,
 names:{waiting:'候补人数',booked:'已确认报名人数',arrived:'累计签到人数'}}),
 mounted(){this.read()},beforeUnmount(){this.seq++;this.controller?.abort()},
 methods:{
 ask(){const q=this.query.trim();const period=q.includes('下周')?'nextWeek':q.includes('今天')?'today':q.includes('本周')?'week':null;
 const metric=/候补/.test(q)?'waiting':/已确认|报名/.test(q)?'booked':/签到|到场/.test(q)?'arrived':null;
 const place=this.places.find(v=>q.includes(v.name))?.name;
 if(!q||/删除|执行|密码|名单|学生账号| SQL |预测|在场人数/i.test(q)||(!metric&&!period&&!place&&!q.includes('全校'))){this.hint='支持已发布场次的报名、候补和累计签到统计。可直接选取下方条件。';return}
 if(period)this.period=period;if(metric)this.metric=metric;if(place||q.includes('全校'))this.place=place||'';this.hint='';this.read()},
 async read(){this.controller?.abort();const seq=++this.seq;this.controller=new AbortController();this.busy=true;this.error='';this.result=null;
 try{const r=await fetch('/compat/board-metrics?'+new URLSearchParams({period:this.period,metric:this.metric,place:this.place}),{signal:this.controller.signal});if(!r.ok)throw Error();const result=await r.json();if(seq===this.seq)this.result=result}
 catch(e){if(seq===this.seq)this.error='统计暂时无法读取。'}finally{if(seq===this.seq)this.busy=false}} },
 template:`<section class="panel metrics-desk"><h2>活动数据查询</h2><form class="actions" @submit.prevent="ask"><input aria-label="统计问题" v-model="query"><button>查询</button></form><p v-if="hint">{{hint}}</p>
 <div class="actions"><label>时段 <select v-model="period" @change="read"><option value="today">今天</option><option value="week">本周</option><option value="nextWeek">下周</option></select></label><label>指标 <select v-model="metric" @change="read"><option v-for="(n,k) in names" :value="k">{{n}}</option></select></label><label>场馆 <select v-model="place" @change="read"><option value="">全校</option><option v-for="p in places">{{p.name}}</option></select></label></div>
 <el-skeleton v-if="busy" :rows="3" animated aria-label="正在查询公开场次"></el-skeleton><p v-else-if="error" role="alert">{{error}} <button @click="read">重试</button></p><template v-else-if="result"><p>{{result.place||'全校'}} · 按场次开始日期统计，{{result.from}} 至 {{result.until}}（不含末日，北京时间）。按{{names[result.metric]}}降序取前五场。</p>
 <el-empty v-if="!result.rows.length" description="所选条件下没有已发布场次" :image-size="60"></el-empty><table v-else><thead><tr><th>场次</th><th>场馆</th><th>{{names[result.metric]}}</th></tr></thead><tbody><tr v-for="e in result.rows" :key="e.id"><td><a :href="'#event/'+e.id" @click.prevent="$emit('open',e.id)">{{e.title}}</a></td><td><button @click="$emit('locate',e.place)">{{e.place}}</button></td><td>{{e[result.metric]}} 人 <meter min="0" :max="Math.max(1,result.rows[0][result.metric])" :value="e[result.metric]"></meter></td></tr></tbody></table>
 <small>仅查询已发布的场馆活动。已确认报名含已签到；累计签到按票据计数。数据读取于 {{new Date(result.asOf).toLocaleTimeString()}}。本地规则解析，未调用生成模型。</small></template></section>`
};
