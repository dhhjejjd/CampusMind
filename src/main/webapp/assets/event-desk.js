window.EventDeskUI={
 props:['event','auth','states'],emits:['close'],
 data:()=>({rows:[],overall:null,total:0,page:0,input:'',student:'',state:'',tab:'list',error:'',busy:false,serial:0,controller:null}),
 computed:{
  labels(){return {booked:'已报名未签到',in:'已签到',waiting:'候补中',offered:'待确认席位'}},
  confirmed(){return (this.overall.booked||0)+(this.overall.in||0)},
  percent(){return this.confirmed?((this.overall.in||0)*100/this.confirmed).toFixed(1)+'%':'—'}
 },
 mounted(){this.$refs.dialog.showModal();this.load(0)},
 beforeUnmount(){this.serial++;this.controller?.abort()},
 methods:{
 async load(page){
  this.controller?.abort();this.controller=new AbortController();const serial=++this.serial;this.busy=true;this.error='';
  try{const query=new URLSearchParams({op:'report',id:this.event.id,page,student:this.student,state:this.state});
   const r=await fetch('/compat/event-desk?'+query,{headers:this.auth,signal:this.controller.signal,cache:'no-store'});
   if(!r.ok)throw Error(r.status===403?'当前身份没有查看这份名单的权限。':'名单暂时无法读取，请重试。');
   const d=await r.json();if(serial!==this.serial)return;
   this.rows=d.rows;this.total=d.total;this.overall=Object.fromEntries(d.overall.map(x=>[x.state,Number(x.n)]));this.page=d.page;
  }catch(e){if(serial===this.serial)this.error=e.message}finally{if(serial===this.serial)this.busy=false}
 },
 filter(){this.student=this.input.trim();this.load(0)},reset(){this.student=this.input=this.state='';this.load(0)}
 },
 template:`<dialog ref="dialog" class="inspection data-desk roster" @close="$emit('close')"><header><div><small>{{event.place}}</small><h2>{{event.title.replace(/^QA-[0-9a-f]{32}-/,'')}}</h2></div><button @click="$refs.dialog.close()">返回活动</button></header>
 <nav aria-label="名单与复盘"><button v-for="x in [['list','现场名单'],['summary','到场复盘']]" :aria-pressed="tab===x[0]" @click="tab=x[0]">{{x[1]}}</button></nav>
 <p v-if="error" role="alert">{{error}} <button @click="load(page)">重试</button></p>
 <template v-if="tab==='list'"><form class="roster-filters" @submit.prevent="filter"><label>学生账号<input v-model="input" maxlength="64" placeholder="输入完整账号"></label><label>参与状态<select v-model="state" @change="filter"><option value="">全部状态</option><option v-for="(name,k) in labels" :value="k">{{name}}</option></select></label><button class="primary">查询</button><button v-if="student||input||state" type="button" @click="reset">清除筛选</button></form>
 <el-skeleton v-if="busy" :rows="4" animated aria-label="正在读取名单"></el-skeleton><template v-else-if="!error"><p>匹配 {{total}} 人</p><table v-if="rows.length"><thead><tr><th>学生账号</th><th>参与状态</th></tr></thead><tbody><tr v-for="r in rows" :key="r.student"><td>{{r.student}}</td><td>{{labels[r.state]||r.state}}</td></tr></tbody></table><el-empty v-else :description="student||state?'没有匹配记录，请核对完整账号或清除筛选。':'本场暂无参与记录。'" :image-size="64"></el-empty>
 <div class="actions" v-if="total>30"><button :disabled="page===0" @click="load(page-1)">上一页</button><span>{{page+1}} / {{Math.ceil(total/30)}}</span><button :disabled="(page+1)*30>=total" @click="load(page+1)">下一页</button></div></template></template>
 <section v-else-if="overall&&!error"><h3>全场签到情况</h3><dl class="roster-summary"><div><dt>累计签到</dt><dd>{{overall.in||0}} 人</dd></div><div><dt>已确认名额</dt><dd>{{confirmed}} 人</dd></div><div><dt>到场率</dt><dd>{{percent}}</dd></div></dl><p>{{confirmed?'到场率按累计签到人数除以已确认名额计算。':'暂无已确认名额，暂不计算到场率。'}}候补和待确认席位单独统计。</p><p>已报名未签到 {{overall.booked||0}} 人 · 候补 {{overall.waiting||0}} 人 · 待确认席位 {{overall.offered||0}} 人</p><button :disabled="busy" @click="load(page)">刷新全场统计</button></section></dialog>`
};
window.CoverStudio={
 props:['event','title','version','image','auth'],emits:['close','saved'],
 data(){return {originalVersion:this.version,fileName:'',source:null,preview:'',zoom:1,x:50,y:50,busy:false,loading:false,error:'',remove:false,seq:0}},
 mounted(){this.$refs.dialog.showModal()},
 beforeUnmount(){this.seq++;this.source?.close()},
 methods:{
 async select(event){
  const file=event.target.files[0];event.target.value='';if(!file)return;
  const seq=++this.seq;this.loading=true;this.error='';this.remove=false;
  try{if(!['image/jpeg','image/png','image/webp'].includes(file.type)||file.size>12*1024*1024)throw Error('请选择 12 MB 以内的 JPG、PNG 或 WebP 图片。');
   const bitmap=await createImageBitmap(file);if(seq!==this.seq){bitmap.close();return}
   this.source?.close();this.source=Vue.markRaw(bitmap);this.fileName=file.name;this.x=this.y=50;this.zoom=1;this.draw()
  }catch(err){if(seq===this.seq)this.error=err.message||'图片无法读取。'}finally{if(seq===this.seq)this.loading=false}
 },
 draw(){const img=this.source;if(!img)return;
  const ratio=16/9,cw=Math.min(img.width,img.height*ratio)/this.zoom,ch=cw/ratio;
  const canvas=this.$refs.canvas;canvas.width=Math.max(16,Math.min(1200,Math.round(cw)));canvas.height=Math.round(canvas.width/ratio);
  const ctx=canvas.getContext('2d');ctx.fillStyle='#fff';ctx.fillRect(0,0,canvas.width,canvas.height);
  ctx.drawImage(img,(img.width-cw)*this.x/100,(img.height-ch)*this.y/100,cw,ch,0,0,canvas.width,canvas.height);
  this.preview=canvas.toDataURL('image/jpeg',.83)
 },
 async save(remove=false){if(this.busy||this.loading||(!remove&&!this.preview))return;this.busy=true;this.error='';
  try{const body=remove?undefined:await new Promise(resolve=>this.$refs.canvas.toBlob(resolve,'image/jpeg',.83));
   if(!remove&&(!body||body.size>900000))throw Error('图片压缩后仍过大，请选择更小的图片。');
   const params=new URLSearchParams({op:remove?'remove':'upload',id:this.event.id,version:this.originalVersion});
   const r=await fetch('/compat/event-desk?'+params,{method:'POST',headers:remove?this.auth:{...this.auth,'Content-Type':'image/jpeg'},body});
   if(r.status===409)throw Error('封面已被其他人更新。请关闭编辑器并刷新页面，核对最新封面后再修改。');
   if(!r.ok)throw Error('封面未保存，请检查权限和网络。');this.$emit('saved',await r.json())
  }catch(e){this.error=e.message}finally{this.busy=false}
 }
 },
 template:`<dialog ref="dialog" class="inspection cover-studio" @cancel="busy&&$event.preventDefault()" @close="$emit('close')"><header><div><small>{{title}}</small><h2>活动封面</h2></div><button :disabled="busy" @click="$refs.dialog.close()">关闭</button></header>
 <p v-if="!originalVersion && !preview">{{image?'当前使用场馆或主题配图。':'当前使用文字列表。'}}</p>
 <label class="cover-file"><span>{{source?'重新选择图片':'选择图片'}}</span><input type="file" accept="image/jpeg,image/png,image/webp" :disabled="busy" @change="select"></label><small>{{fileName || 'JPG、PNG 或 WebP，最大 12 MB'}}</small>
 <template v-if="preview || image"><figure><figcaption>活动详情</figcaption><img class="wide-preview" :src="preview||image.url" :alt="title+'详情预览'"></figure>
 <figure class="list-preview"><img :src="preview||image.url" alt="活动列表缩略图"><figcaption>活动列表<strong>{{title}}</strong><small>{{event.place}}</small></figcaption></figure></template>
 <div v-if="source" class="crop-controls"><label v-for="c in [['zoom','放大',1,3,.05],['x','水平位置',0,100,1],['y','垂直位置',0,100,1]]">{{c[1]}}<input type="range" :min="c[2]" :max="c[3]" :step="c[4]" :value="$data[c[0]]" :disabled="busy" @input="$data[c[0]]=Number($event.target.value);draw()"></label></div>
 <canvas hidden ref="canvas"></canvas><p v-if="error" role="alert">{{error}}</p><div class="actions"><button class="primary" v-if="preview" :disabled="busy||loading" @click="save(false)">保存封面</button><button v-if="originalVersion && !remove" :disabled="busy" @click="remove=true">移除自定义封面</button></div>
 <div v-if="remove"><p>移除后将使用匹配的场馆或主题配图，缺少配图时显示文字列表。</p><button :disabled="busy" @click="save(true)">确认移除</button><button :disabled="busy" @click="remove=false">保留封面</button></div></dialog>`
};
