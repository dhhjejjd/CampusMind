<script>
import { markRaw } from 'vue'
import { walk } from '../../services/geo'
import CampusList from './CampusList.vue'
const stamp=(seconds,day=true)=>new Intl.DateTimeFormat('zh-CN',{
 timeZone:'Asia/Shanghai',hourCycle:'h23',...(day?{month:'numeric',day:'numeric'}:{}),hour:'2-digit',minute:'2-digit'
}).format(seconds*1000)
const line=points=>'M'+points.join('L')
const names={current:'原安排',venue:'换场',delay:'延后 20 分钟'}
const measures=[['sample','样本'],['assessed','可判断'],['unknown','未知'],['conflicts','冲突'],['paired','共同可判'],['newConflicts','新增冲突'],['resolved','解除冲突']]
export default {
 components:{CampusList},
 props:['request','events','updated','owner','kind'],
 emits:['refresh'],
 data:()=>({event:'',needs:'',result:null,selected:0,preview:null,info:'',error:'',busy:'',serial:0,
   directory:null,geo:null,mapFail:false,avoid:false,elapsed:0,checkedAtMono:0,timer:null,controller:null,assets:null,
   names,measures}),
 computed:{
  eligible(){return this.events.filter(e=>e.phase==='live'&&e.ends>this.updated/1000&&(this.kind==='admin'||e.owner===this.owner))},
  active(){return this.eligible.find(e=>e.id===this.event)},
  fingerprint(){const e=this.active;return JSON.stringify([this.owner,this.kind,this.needs,this.event,e?.revision,e?.place,e?.starts,e?.ends,e?.capacity,e?.booked,e?.offered,e?.waiting])},
  options(){return this.result?.scenarios??[]},
  current(){return this.options.find(s=>s.kind==='current')},
  choice(){return this.options[this.selected]},
  canInspect(){
   return this.canChange(this.choice)
  },
  position(){return this.geo?.pois.find(p=>p.name===this.choice?.place&&p.anchor)},
  origin(){return this.geo?.pois.find(p=>p.name===this.current?.place&&p.anchor)},
  path(){
   if(!this.position||!this.origin||this.position===this.origin)return null
   return walk(this.geo,this.origin.name,this.position.name,this.avoid)
  },
  basePaths(){return this.geo?.roads.map(([a,b])=>line([this.geo.points[a],this.geo.points[b]])).join('')},
  overlay(){return this.path?line(this.path.path):''},
  journey(){
   if(!this.path)return ''
   const meters=this.path.meters+this.position.gap+this.origin.gap
   return '原址到备选场馆约 '+meters+' 米 · 步行约 '+Math.ceil(meters/72)+' 分钟'
  },
  bounds(){
   const pts=[this.position?.pos,this.origin?.pos,...(this.path?.path||[])].filter(Boolean)
   const x=pts.map(a=>a[0]),y=pts.map(a=>a[1])
   const left=Math.min(...x),top=Math.min(...y),width=Math.max(...x)-left,height=Math.max(...y)-top
   const h=Math.max(300,height+150,(width+150)/1.65)
   return [left+(width-h*1.65)/2,top+(height-h)/2,h*1.65,h].join(' ')
  }
 },
 watch:{
   fingerprint:{flush:'sync',handler(){
    const changed=!!this.result||!!this.busy,posting=this.busy==='submit'
    this.clear()
    if(changed)this.info=posting?'提交期间场次有变化，请核对调整记录。':'场次或条件已变化，请重新比较。'
   }}
 },
 deactivated(){this.clear()},
 beforeUnmount(){this.clear()},
 methods:{
  stamp,
  canChange(x){return !!(x&&x.kind==='venue'&&x.canPreview===true&&x.venueId&&x.venueVersion!=null&&!x.blockers?.length&&this.owner===this.active?.owner&&this.kind==='club')},
  visibleCount(s,key){
   const n=s.impact?.[key],min=Math.max(10,this.result?.threshold||10)
   if(!Number.isInteger(n)||n<0||n>0&&n<min)return '—'
   return n
  },
  clear(){
   this.serial++
   this.controller?.abort();this.assets?.abort()
   clearInterval(this.timer)
   this.result=null;this.preview=null;this.directory=null;this.busy='';this.error='';this.info='';this.selected=0
   this.elapsed=0
  },
  valid(){
   if(!this.result)return false
   this.elapsed=Math.ceil((performance.now()-this.checkedAtMono)/1000)
   const now=Math.max(this.updated/1000,this.result.checkedAt+this.elapsed)
   if(this.elapsed>=300||now>=this.result.checkedAt+300||now>=this.active?.ends||this.preview&&now>=this.preview.expires){
    this.clear();this.info='数据已过期，请重新比较场地安排。';return false
   }
   return true
  },
  async get(path,args,signal){
   return (await this.request(path+'?'+new URLSearchParams(args),{signal,cache:'no-store'})).json()
  },
  async post(path,args,signal){
   return (await this.request(path+'?id='+this.event,{method:'POST',signal,body:new URLSearchParams(args)})).json()
  },
  async run(op,fn){
   if(this.busy)return
   this.error='';this.info='';this.busy=op
   const id=++this.serial,controller=this.controller=markRaw(new AbortController())
   const same=()=>id===this.serial&&!controller.signal.aborted
   try{await fn(same,controller.signal)}
   catch(e){
    if(same()){
     if(op!=='directory')this.clear()
     this.error=op==='submit'?'提交结果待核对。请先检查场地调整记录，再决定是否重试。':e.message||'数据暂未同步，请重新尝试。'
     if(op==='submit')this.$emit('refresh')
    }
   }finally{if(same())this.busy=''}
  },
  async compare(){
   if(!this.active||this.busy)return
   this.clear()
   return this.run('compare',async(same,signal)=>{
    const e=this.active
    this.checkedAtMono=performance.now()
    const data=await this.get('venueImpact',{id:this.event,revision:e.revision,needs:this.needs},signal)
    if(!same())return
    if(data.eventId!==e.id||data.revision!==e.revision||!Number.isFinite(data.checkedAt)||!Array.isArray(data.scenarios)||!data.scenarios.some(x=>x.kind==='current')||!['owned','campus'].includes(data.scope))throw Error('结果与当前场次不一致，请刷新。')
    this.result=data
    if(!this.valid())return
    this.timer=setInterval(()=>{if(this.busy!=='submit')this.valid()},1000)
    this.selected=Math.max(0,this.options.findIndex(s=>s.kind==='venue'&&!s.blockers?.length))
    this.loadMap()
   })
  },
  async loadMap(){
   if(this.geo)return
   this.mapFail=false
   const {signal}=this.assets=markRaw(new AbortController())
   try{
    const response=await fetch('/assets/campus-geo.json',{signal})
    if(!response.ok)throw Error()
    const g=await response.json()
    if(!Array.isArray(g.pois)||!Array.isArray(g.roads)||!g.points)throw Error()
    if(!signal.aborted)this.geo=markRaw(g)
   }catch{if(!signal.aborted)this.mapFail=true}
  },
  inspect(){
   if(!this.valid()||!this.canInspect||this.preview)return
   const row=this.choice
   return this.run('inspect',async(same,signal)=>{
    const p=await this.post('venuePreview',{venue:row.venueId,needs:this.needs,revision:this.result.revision,venueVersion:row.venueVersion},signal)
    if(!same()||!this.valid())return
    if(this.choice!==row||!p.preview||p.place!==row.place||!Number.isFinite(p.expires))throw Error('场馆资料已变化，请重新比较。')
    this.preview=p;this.valid()
   })
  },
  submit(){
   if(!this.valid()||!this.canInspect||!this.preview)return
   return this.run('submit',async(same,signal)=>{
    await this.post('venueSubmit',{preview:this.preview.preview},signal)
    if(!same())return
    this.clear();this.info='已提交校方复核。批准前，原场地不变。';this.$emit('refresh')
   })
  },
  list(){
   if(!this.valid())return
   return this.run('directory',async(same,signal)=>{
    const rows=await this.get('venueCompare',{id:this.event,needs:this.needs},signal)
    if(same()&&this.valid())this.directory=rows
   })
  }
 }
}
</script>
<template>
<section class="impact" aria-label="场地调整模拟">
 <div class="head"><h2>换场前，先看影响</h2><span>只读模拟</span></div>
 <p v-if="!eligible.length">暂无可比较的场次。仅支持已发布、未结束且在管理范围内的活动。</p>
 <form v-else class="picker" @submit.prevent="compare">
  <label>待换场活动<select v-model="event" required :disabled="busy==='submit'"><option value="">选择活动</option><option v-for="e in eligible" :key="e.id" :value="e.id">{{e.title}} · {{e.place}} · {{stamp(e.starts)}}</option></select></label>
  <label>必需设施<input v-model.trim="needs" placeholder="投影，无障碍入口" maxlength="250" :disabled="busy==='submit'"></label>
  <button class="primary" :disabled="!!busy||!active">{{busy==='compare'?'正在核对…':result?'重新比较':'比较场地与时段'}}</button>
 </form>
 <p v-if="info" role="status">{{info}}</p>
 <p v-if="error" role="alert">{{error}}</p>
 <template v-if="result&&choice">
  <div class="meta"><strong>{{active?.title}}</strong><span>{{result.scope==='campus'?'校方授权范围':'仅主办范围'}} · {{stamp(result.checkedAt)}} 核对 · 北京时间</span></div>
  <div class="choices">
   <button v-for="(s,i) in options" :key="i" :disabled="!!busy" :aria-pressed="i===selected" @click="selected=i;preview=null;error=''">
    <span>{{names[s.kind]}} · {{stamp(s.starts,false)}}</span><strong>{{s.place}}</strong>
    <span>{{s.blockers?.length?'有条件未满足':s.kind==='current'?'当前基准':s.kind==='delay'?'仅模拟':canChange(s)?'可预览':'仅供比较'}}</span>
   </button>
  </div>
  <div class="compare">
   <div>
    <h3>{{choice.place}} · {{names[choice.kind]}}</h3>
    <p>{{stamp(choice.starts)}} – {{stamp(choice.ends)}}<br>开放 {{choice.capacity}} 人 · 核定 {{choice.seats>0?choice.seats+' 人':'待核实'}}</p>
    <p class="block" v-for="message in choice.blockers" :key="message">限制 · {{message}}</p>
    <p class="warning" v-for="message in choice.warnings" :key="message">注意 · {{message}}</p>
    <table v-if="current.impact||choice.impact" class="metrics">
     <caption>转场影响估计（人）</caption>
     <thead><tr><th>指标</th><th>原安排</th><th v-if="choice.kind!=='current'">所选方案</th></tr></thead>
     <tbody><tr v-for="[key,label] of measures" :key="key"><th scope="row">{{label}}</th><td>{{visibleCount(current,key)}}</td><td v-if="choice.kind!=='current'">{{visibleCount(choice,key)}}</td></tr></tbody>
    </table>
    <p v-if="!choice.impact" class="muted">此方案暂无可展示的汇总。不能据此判断没有冲突。</p>
    <small v-if="choice.impact">冲突按可判断人数计算。新增和解除只比较原安排、所选方案均可判断的参与者。</small>
    <small>“—”代表受保护或不可判断，0 代表已核对为零。最低展示样本 {{result.threshold}} 人。</small>
   </div>
   <div class="space">
    <div v-if="position" class="venue-route" aria-label="校区路网与所选场馆">
     <svg :viewBox="bounds" aria-hidden="true">
      <path :d="basePaths" stroke="currentColor" opacity=".25" stroke-width="2.2" fill="none"/>
      <path v-if="path" :d="overlay" stroke="var(--el-color-primary)" stroke-width="5" fill="none" vector-effect="non-scaling-stroke"/>
      <g v-for="(pin,i) in (origin&&origin!==position?[origin,position]:[position])" :key="pin.name" :transform="'translate('+pin.pos.join(' ')+')'">
       <circle r="26" :fill="pin===position?'var(--el-color-primary)':'#384657'" stroke="white" stroke-width="3"/>
       <text text-anchor="middle" y="9" fill="#fff" font-weight="bold" font-size="28">{{pin===position?'选':'原'}}</text>
      </g>
     </svg>
     <small><a target="_blank" rel="noopener noreferrer" href="https://www.openstreetmap.org/copyright">© OpenStreetMap 贡献者 · ODbL</a></small>
     <p v-if="origin&&origin!==position">{{current.place}} → {{choice.place}}<br>{{journey||'没有已核实的连通道路'}}</p>
     <p v-else-if="!origin">原场地定位待核实，仅展示所选地点。</p>
     <label v-if="origin&&origin!==position"><input type="checkbox" v-model="avoid">避开已标注台阶</label>
     <a :href="'#/map?venue='+encodeURIComponent(choice.place)" target="_blank" rel="noopener noreferrer">打开校园地图 ↗</a>
     <small>步行按每秒 1.2 米估计，仅供原址分流参考。避阶只影响本图，不能推断现场通行条件。</small>
    </div>
    <p v-else>{{mapFail?'路网暂未加载，可继续比较。':geo?'所选场馆位置未核实，暂不导航。':'正在读取校区路网…'}}</p>
   </div>
  </div>
  <div class="notes"><p v-for="note in result.notes" :key="note">{{note}}</p></div>

  <div v-if="canInspect" class="next">
   <button v-if="!preview" :disabled="!!busy" class="primary" @click="inspect">预览换至{{choice.place}}</button>
   <template v-else>
    <strong>核对后再提交 · {{current.place}} → {{preview.place}}</strong>
    <p>{{stamp(choice.starts)}} · 当前占位 {{preview.held}} 人，预计通知 {{preview.affected}} 人。预览最晚至 {{stamp(preview.expires,false)}}，数据变化时需重查。</p>
    <button class="primary" :disabled="!!busy" @click="submit">确认预览并提交</button>
    <button :disabled="!!busy" @click="preview=null">返回比较</button>
   </template>
  </div>
  <p v-else-if="choice.kind==='delay'">错峰方案仅用于估算，不会修改活动时间或发送通知。</p>
  <p v-else-if="kind==='admin'">校方可查看影响，在调整记录中复核主办方提交的换场申请。</p>
  <button v-if="!directory" :disabled="!!busy" @click="list">比选已建档场馆</button>
  <p v-else-if="!directory.length">暂无场馆档案，请校方先录入核定容量和设施。</p>
  <CampusList v-else :rows="directory" :fields="['name','equipment']" facet="availability" facet-label="开放状态" v-slot="{items}">
   <article v-for="row in items" :key="row.id"><strong>{{row.name}}</strong> · {{row.seats}} 人 · {{row.equipment||'设施资料待补充'}}<p>{{row.reasons.length?row.reasons.join('；'):'基础条件满足，是否可申请以本轮模拟为准。'}}</p></article>
  </CampusList>
 </template>
</section>
</template>
<style scoped>
.impact{width:100%;min-width:0;padding:8px 0 20px;border-bottom:1px solid var(--line);font-variant-numeric:tabular-nums}
.head,.meta{display:flex;gap:8px;flex-wrap:wrap;align-items:center;justify-content:space-between}
.impact h2,.impact h3{margin:0;font-weight:650;letter-spacing:-.02em}
.impact h2{font-size:21px}.impact h3{font-size:17px}
.head span,.meta span,.impact small,.choices span{color:var(--muted);font-size:13px}
.meta,.compare{margin:18px 0 12px}
.impact p{font-size:14px;margin:7px 0}
.impact small{display:block;margin:8px 0;line-height:1.6}
.picker,.choices,.compare{display:grid;gap:12px}
.picker{grid-template-columns:minmax(0,2fr) minmax(0,1fr) auto;align-items:end}
.choices{grid-template-columns:repeat(auto-fit,minmax(min(150px,100%),1fr));gap:8px}
.impact .choices button{display:grid;align-content:start;gap:4px;color:inherit;margin:0;padding:12px;border-radius:12px}
.impact .choices button strong{font-size:16px}
.impact .choices button[aria-pressed=true]{background:var(--el-color-primary-light-9);border-color:var(--el-color-primary);color:var(--el-color-primary);box-shadow:inset 0 -3px var(--el-color-primary)}
.compare{grid-template-columns:minmax(0,1.1fr) minmax(0,1fr);gap:24px}
.space{min-width:0}
.impact .venue-route{min-width:0;padding:12px;background:var(--el-fill-color-lighter);border:1px solid var(--line);border-radius:14px;color:var(--el-text-color-primary)}
.impact .venue-route label{gap:8px;cursor:pointer;line-height:1.5;color:inherit}
.impact .venue-route input[type=checkbox]{width:17px;height:17px;min-height:0;flex:none;accent-color:var(--el-color-primary);margin:0}
.impact .picker label{display:grid;gap:8px;margin:0;min-width:0}
.impact .picker :is(input,select,button){margin:0;min-height:44px;min-width:0}
.impact .venue-route p{font-weight:550}
.venue-route svg{width:100%;border-radius:12px;background:var(--soft);display:block}
.venue-route a{color:var(--el-color-primary);text-decoration:underline;font-weight:500}
.venue-route label{display:flex;align-items:center;margin:8px 0}
.impact .metrics caption{text-align:left;font-weight:650;padding-top:8px}
.impact .metrics :is(th,td){padding:7px 4px;font-weight:500}
.metrics td,.metrics th:not(:first-child){text-align:right}
.metrics thead{color:var(--muted)}
.impact .block,.impact .warning{border-inline-start:3px solid var(--el-color-danger);padding-inline-start:8px}
.impact .warning{border-color:var(--el-color-warning)}
.notes{color:var(--muted);margin-bottom:12px}
.notes p{font-size:13px}
.next{padding:12px 0;border-top:1px solid var(--line)}
@media(max-width:760px){
 .picker,.compare{grid-template-columns:minmax(0,1fr);gap:8px}
 .choices{grid-template-columns:repeat(2,minmax(0,1fr))}
 .impact .choices button{padding:10px}
 .impact .choices button strong{font-size:15px}
 .impact .picker button{margin-inline:0;text-align:center}
 .head h2{font-size:18px}
}
</style>
