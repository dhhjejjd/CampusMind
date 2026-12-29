/* Search only through the current user's visible catalog and authenticated read APIs. */
window.WorkbenchSearch = {
  props:['events','places','label','auth','wishes','guides'],
  emits:['event','place','wish'],
  data:()=>({open:false,q:'',remote:[],errors:[],loading:false,doc:null}),
  computed:{
    local(){const q=this.q.trim().toLocaleLowerCase();if(!q)return [];
      return [...this.events.map(e=>({type:'活动',id:e.id,title:this.label(e.title),sub:e.place})),
        ...this.places.map(p=>({type:'场馆',id:p,title:p,sub:'校园总览'}))]
        .filter(x=>(x.title+' '+x.sub).toLocaleLowerCase().includes(q));}
  },
  watch:{q(){this.search()},open(on){if(!on){this.stop();this.q='';this.doc=null;this.remote=[]}else this.$nextTick(()=>this.$refs.query?.focus())}},
  mounted(){this.shortcut=e=>{if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='k'&&!document.querySelector('dialog[open]')){e.preventDefault();this.open=true}};window.addEventListener('keydown',this.shortcut)},
  beforeUnmount(){this.stop();window.removeEventListener('keydown',this.shortcut)},
  methods:{
    stop(){clearTimeout(this.timer);this.controller?.abort();this.loading=false},
    search(){this.stop();this.remote=[];this.errors=[];this.doc=null;const q=this.q.trim();if(!q||!this.open)return;
      const ctl=new AbortController();this.controller=ctl;this.loading=true;
      this.timer=setTimeout(async()=>{
        const read=async(url,options)=>{const r=await fetch(url,{...options,headers:this.auth,signal:ctl.signal,cache:'no-store'});if(!r.ok)throw Error();return r.json()};
        const jobs=[];
        if(this.wishes)jobs.push(['提案',read('/compat/wishes',{}).then(rows=>rows.filter(w=>w.title.includes(q)).map(w=>({type:'提案',id:w.id,title:w.title,sub:w.kind})))]);
        if(this.guides)jobs.push(['指南',read('/compat/guides',{method:'POST',body:new URLSearchParams({q})}).then(d=>d.results.map(r=>({...r,type:'指南',sub:r.source})))]);
        const res=await Promise.allSettled(jobs.map(j=>j[1]));if(ctl.signal.aborted)return;
        this.remote=res.flatMap(r=>r.status==='fulfilled'?r.value:[]);this.errors=jobs.filter((_,i)=>res[i].status==='rejected').map(j=>j[0]);this.loading=false;
      },220)},
    pick(r){if(r.type==='指南'){this.doc=r;return}this.open=false;this.$emit(({活动:'event',场馆:'place',提案:'wish'})[r.type],r.id)}
  },
  template:`<div class="wb-search"><button aria-label="全局搜索" @click="open=true">⌕ <span>全局搜索</span><kbd>Ctrl K</kbd></button><el-dialog v-model="open" title="全局搜索" width="min(560px,94vw)" append-to-body><template v-if="doc"><button @click="doc=null">← 返回结果</button><h3>{{doc.title}}</h3><p>{{doc.text}}</p><small>{{doc.source}} · {{doc.version}}</small></template><template v-else><el-input ref="query" v-model="q" maxlength="120" placeholder="输入活动、场馆、提案或指南关键词" clearable></el-input><div class="wb-results"><button v-for="r in [...local,...remote]" :key="r.type+r.id" @click="pick(r)"><small>{{r.type}}</small><b>{{r.title}}</b><span>{{r.sub}}</span></button></div><el-skeleton v-if="loading" :rows="2" animated></el-skeleton><p v-if="errors.length" role="status">{{errors.join('、')}}暂时无法检索。<button @click="search">重试</button></p><el-empty v-if="q&&!loading&&!local.length&&!remote.length" description="没有找到匹配项，试试其他关键词" :image-size="52"></el-empty></template></el-dialog></div>`
};

window.CampusFiles = {
  async poster(event,title){
    const url=new URL(location.pathname,location.origin);url.hash='event/'+Number(event.id);
    const canvas=document.createElement('canvas');canvas.width=800;canvas.height=1024;
    const ctx=canvas.getContext('2d');ctx.fillStyle='#f5f8fb';ctx.fillRect(0,0,800,1024);
    ctx.fillStyle='#12426a';ctx.fillRect(0,0,800,18);ctx.fillStyle='#21665f';ctx.font='28px sans-serif';ctx.fillText('知行校园  /  活动邀请',60,98);
    ctx.fillStyle='#142e44';ctx.font='bold 40px sans-serif';const chars=Array.from(title);
    let lines=[''];for(const c of chars){let i=lines.length-1;if(ctx.measureText(lines[i]+c).width>680)lines.push(c);else lines[i]+=c}
    lines.slice(0,3).forEach((l,i)=>ctx.fillText(l+(i===2&&lines.length>3?'…':''),60,190+i*56,680));
    ctx.font='28px sans-serif';ctx.fillText(event.place||'',60,376,680);
    ctx.fillText(new Date(event.starts*1000).toLocaleString('zh-CN',{timeZone:'Asia/Shanghai'})+'（北京时间）',60,430,680);
    const qr=document.createElement('canvas');await window.ticketQR.toCanvas(qr,url.href,{width:420,margin:4,errorCorrectionLevel:'M'});ctx.drawImage(qr,190,470);
    ctx.textAlign='center';ctx.fillText('扫码查看活动详情',400,952);
    const blob=await new Promise(resolve=>canvas.toBlob(resolve));if(!blob)throw Error('海报生成失败');
    const a=document.createElement('a');a.href=URL.createObjectURL(blob);a.download='活动海报-'+event.id+'.png';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),5000)
  }
};

window.WorkbenchIcon={
 props:['name'],
 paths:{catalog:'M3 5h7v6H3z M14 5h7v6h-7z M3 15h7v5H3z M14 15h7v5h-7z',journeys:'M4 6h16v15H4z M8 3v6 M16 3v6 M4 12h16',chat:'M3 4h18v13H9l-6 4z M7 9h10 M7 12h6',tools:'M3 8h18v12H3z M8 8V5h8v3 M3 13h18',overview:'M3 6l6-3 6 3 6-3v15l-6 3-6-3-6 3z M9 3v15 M15 6v15',accounts:'M9 10a4 4 0 1 0 0-8 4 4 0 0 0 0 8z M2 21v-3a7 7 0 0 1 14 0v3 M17 6h5 M19.5 3.5v5',audit:'M5 3h14v18H5z M8 8h8 M8 12h8 M8 16h5',inbox:'M4 17h16l-2-3v-4a6 6 0 0 0-12 0v4z M10 20a2 2 0 0 0 4 0'},
 template:'<svg class="wb-icon" aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path :d="$options.paths[name]||$options.paths.chat"></path></svg>'
};
// A list owns its own filters and page; business requests and row actions remain in the parent.
window.CampusList={
 props:{rows:{type:Array,default:()=>[]},fields:{type:Array,required:true},facet:String,facetLabel:String,loading:Boolean,hint:String},
 data:()=>({q:'',choice:'',page:1}),
 methods:{field(r,k){return k.split('.').reduce((v,p)=>v?.[p],r)},reveal(match){if(!this.rows.some(match))return;this.q='';this.choice='';this.$nextTick(()=>{this.page=Math.floor(this.filtered.findIndex(match)/8)+1})},
    valueLabel(v){return ({active:'正常',frozen:'已冻结',pending:'待处理',accepted:'已接受',withdrawn:'已撤回',declined:'已拒绝',closed:'已关闭',open:'开放',maintenance:'维护中',public:'已公开',answered:'已回答',draft:'草稿',submitted:'已提交',reviewing:'评审中'})[v]||v}},
  computed:{choices(){return this.facet?[...new Set(this.rows.map(r=>this.field(r,this.facet)).filter(Boolean))].sort():[]},
 filtered(){const q=this.q.trim().toLocaleLowerCase();return this.rows.filter(r=>(!this.choice||this.choice===this.field(r,this.facet))&&this.fields.some(k=>String(k.split('.').reduce((v,p)=>v?.[p],r)??'').toLocaleLowerCase().includes(q)))},
 count(){return this.filtered.length},part(){return this.filtered.slice((this.page-1)*8,this.page*8)}},
 watch:{q(){this.page=1},choice(){this.page=1},count(n){this.page=Math.min(this.page,Math.ceil(n/8)||1)}},
 template:`<section class="wb-list"><div class="wb-filters"><label>关键词 <input type="search" v-model="q" :placeholder="hint||'搜索记录'"></label><label v-if="facet">{{facetLabel}} <select v-model="choice"><option value="">全部</option><option v-for="v in choices" :key="v" :value="v">{{valueLabel(v)}}</option></select></label><el-pagination v-if="count>8" v-model:current-page="page" :page-size="8" :total="count" layout="prev,pager,next" :pager-count="5"></el-pagination></div><el-skeleton v-if="loading&&!rows.length" :rows="3" animated></el-skeleton><template v-else-if="part.length"><slot :items="part"></slot></template><el-empty v-else description="暂无匹配记录" :image-size="56"><button v-if="q||choice" @click="q='';choice=''">清除筛选</button></el-empty></section>`
};

window.WorkbenchDialog={
 props:['title'],emits:['open','close'],
 methods:{show(){this.$refs.box.showModal();this.$emit('open')}},
 template:`<div class="wb-dialog-entry"><button type="button" @click="show">{{title}}</button><dialog ref="box" class="wb-dialog" :aria-label="title" @close="$emit('close')"><header><h2>{{title}}</h2><button type="button" aria-label="关闭窗口" @click="$refs.box.close()">关闭</button></header><slot></slot></dialog></div>`
};

window.campusFeedback=(message,type='success')=>{
  const boxes=[...document.querySelectorAll('dialog[open]')];
  ElementPlus.ElMessage({message,type,duration:type==='error'?6500:3300,showClose:true,grouping:true,appendTo:boxes.at(-1)||document.body});
};
