<script setup lang="ts">
import { displayCopy, isBlindReview } from "./campusProfile"
import {computed,ref,shallowRef,onMounted,onBeforeUnmount,watch} from 'vue'
import {walk,type Geo,type XY} from './geo'
import type {EventRow} from './store'
import {venueStats as calculateVenueStats} from './venueStats'
import { campusLabel, campusProfile } from './campusProfile'
const p=defineProps<{events:EventRow[],focus:string,initialThree?:boolean,initialAvoid?:boolean,initialFrom?:string,initialDest?:string,initialTour?:boolean}>()
const emit=defineEmits<{select:[name:string],open:[id:number]}>()
const geo=shallowRef<Geo>(),host=ref<HTMLElement>(),three=ref(!!p.initialThree),fail=ref(''),from=ref(p.initialFrom||'北门'),dest=ref(p.initialDest||''),avoid=ref(!!p.initialAvoid)
const route=computed(()=>geo.value&&walk(geo.value,from.value,dest.value,avoid.value))
const navigation=ref<HTMLDetailsElement>()
watch(()=>[p.initialThree,p.initialAvoid,p.initialFrom,p.initialDest,p.initialTour],([t,av,fr,ds,tr])=>{
 if(t&&!performanceMode.value)three.value=true
 if(typeof av==='boolean')avoid.value=av
 if(typeof fr==='string'&&fr)from.value=fr
 if(typeof ds==='string'&&ds){dest.value=ds;if(from.value===ds)from.value='东门';if(navigation.value)navigation.value.open=true}
 if(tr&&three.value&&sceneController&&!performanceMode.value)window.setTimeout(()=>sceneController?.tourRoute(),120)
})
watch(geo,g=>{
 if(!g||!dest.value)return
 if(from.value===dest.value)from.value='东门'
 if(navigation.value)navigation.value.open=true
})
function beginRoute(){
 if(!geo.value?.pois.some(v=>v.name===p.focus))return
 dest.value=p.focus
 if(dest.value===from.value)from.value='东门'
 if(navigation.value)navigation.value.open=true
}
function compareVenue(){ if(navigation.value) navigation.value.open=true }
const canRoute=computed(()=>pin.value?.anchor!=null)
const endpoint=computed(()=>geo.value?.pois.find(x=>x.name===dest.value))
defineExpose({beginRoute,canRoute})
const pin=computed(()=>geo.value?.pois.find(x=>x.name===p.focus))
const illustrated=ref(false)
const modelHint=ref('')
const performanceMode=ref(false)
const floor=ref(0)
const venueRows=computed(()=>p.events.filter(e=>p.focus&&e.place===p.focus))
const rows=computed(()=>venueRows.value.filter(e=>!floor.value||Number(e.floor_no)===floor.value))
const floorOptions=computed(()=>{ const max=Math.max(3,...venueRows.value.map(e=>Number(e.floor_no||0))); return Array.from({length:max},(_,i)=>i+1) })
const svg=ref<SVGSVGElement>()
const size=ref([480,420]),zoom=ref(1),pan=ref<XY>([0,0])
function reset(){zoom.value=1;pan.value=[0,0]}
watch([route,pin,three],reset)
watch(svg,(el,_,clean)=>{
 if(!el)return
 const observer=new ResizeObserver(([e])=>{
  const {width,height}=e.contentRect
  if(width&&height)size.value=[width,height]
 })
 observer.observe(el)
 clean(()=>observer.disconnect())
})
const frame=computed(()=>{
 const path=route.value?.path
 const points:XY[]=path?.length?path:pin.value?[pin.value.pos]:geo.value?.scene==='neutral'?geo.value.boundary:[[0,0],[1440,1560]]
 const box=([0,1] as const).map(i=>{
  const n=points.map(v=>v[i])
  return {mid:(Math.min(...n)+Math.max(...n))/2,span:Math.max(...n)-Math.min(...n)}
 })
 const extra=path?.length?300:pin.value?700:0
 const unit=Math.max(...box.map((d,i)=>(d.span+extra)/size.value[i]))/zoom.value
 const [w,h]=size.value.map(n=>n*unit)
 return {unit,w,h,x:box[0].mid+pan.value[0]-w/2,y:box[1].mid+pan.value[1]-h/2}
})
const bounds=computed(()=>{const {x,y,w,h}=frame.value;return [x,y,w,h].join(' ')})
function move(dx:number,dy:number){
 const {x,y,w,h,unit}=frame.value
 const clamp=(n:number,max:number)=>Math.min(Math.max(n,0),max)-n
 const tx=x+w/2+dx*unit,ty=y+h/2+dy*unit
 pan.value=[pan.value[0]+dx*unit+clamp(tx,1440),pan.value[1]+dy*unit+clamp(ty,1560)]
}
let drag:XY|undefined
function start(e:PointerEvent){
 if((e.target as Element).closest('[role=button]')||!e.isPrimary)return
 svg.value?.setPointerCapture(e.pointerId)
 drag=[e.clientX,e.clientY]
}
function slide(e:PointerEvent){
 if(!drag||!e.isPrimary)return
 move(drag[0]-e.clientX,drag[1]-e.clientY)
 drag=[e.clientX,e.clientY]
}
const counts=computed(()=>{
 const m=new Map<string,number>()
 for(const e of p.events)m.set(e.place,(m.get(e.place)||0)+1)
 return m
})
const venueStats=computed(()=>calculateVenueStats(p.events))
const selectedStat=computed(()=>venueStats.value.find(v=>v.venue===p.focus))
const alternatives=computed(()=>p.events.filter(e=>e.place!==p.focus&&e.ends>Date.now()/1000).sort((a,b)=>a.starts-b.starts).slice(0,3))
const night=ref(false)
function toggleNight(){night.value=!night.value;window.dispatchEvent(new CustomEvent('zx-map-night',{detail:{night:night.value}}))}
// Fit captions in screen pixels. Never move the underlying feature.
const captions=computed(()=>{
 const {x,y,w,h,unit:scale}=frame.value
 const taken:{x:number,y:number,width:number}[]=[]
 const score=(name:string)=>name===p.focus?4:name===dest.value?3:counts.value.has(name)?2:1
 const pois=[...(geo.value?.pois||[])].sort((a,b)=>score(b.name)-score(a.name))
 return pois.flatMap(v=>{
  const [a,b]=v.pos
  if(a<x||a>x+w||b<y||b>y+h)return []
  const width=Math.max(46,14*v.name.length+16)
  const left=(x-a)/scale+width/2+3,right=(x+w-a)/scale-width/2-3
  if(left>right)return []
  for(const j of [0,-1,1,-2,2,-3,3]){
   for(const i of [0,-1,1]){
    const dx=Math.max(left,Math.min(right,i*(width+6)))
    const dy=j*48-(route.value?24:0)
    const px=a/scale+dx,py=b/scale+dy
    if(py<y/scale+23||py>(y+h)/scale-23)continue
    if(taken.some(r=>Math.abs(px-r.x)<(r.width+width)/2+4&&Math.abs(py-r.y)<46))continue
    taken.push({x:px,y:py,width})
    return [{v,dx:dx*scale,dy:dy*scale,width,scale}]
   }
  }
  return []
 })
})
const line=(pts:XY[])=>'M'+pts.join('L')
const roads=computed(()=>geo.value?.roads.map(([a,b])=>line([geo.value!.points[a],geo.value!.points[b]])).join(''))
const abortController=new AbortController()
let sceneController:{focus:(name:string)=>void,setRoute:(path:XY[])=>void,updateStats:(next:ReturnType<typeof calculateVenueStats>)=>void,tourRoute:()=>void,dispose:()=>void}|undefined
onMounted(async()=>{
 if ((navigator.hardwareConcurrency || 8) <= 2 || window.matchMedia?.('(prefers-reduced-motion: reduce)').matches) { performanceMode.value=true; three.value=false; fail.value='已启用性能保护，当前设备使用清晰平面导览。可在设备性能充足时切换 3D 校园。' }
 try{
  const init={signal:abortController.signal}
  const neutral=isBlindReview()
  const r=neutral?await fetch('/assets/campus-geo-neutral.json',init):await fetch('/assets/campus-geo.json',init)
  if(!r.ok)throw Error()
  const data:Geo=await r.json()
  if(neutral&&data.scene!=='neutral')throw Error('unexpected map profile')
  geo.value=data
 }catch{fail.value='校区地理数据暂未载入'}
})
watch(()=>p.focus,v=>{if(v!==dest.value)dest.value='';floor.value=0})
watch([three,geo,host],async(_,__,cleanup)=>{
 if(!three.value||!host.value||!geo.value)return
 let active=true
 cleanup(()=>{active=false;sceneController?.dispose();sceneController=undefined;modelHint.value=''})
 try{
  const {draw}=await import('./GeoScene')
  if(active){
   sceneController=draw(host.value,geo.value,route.value?.path||[],p.focus,name=>emit("select",name),{
    stats:venueStats.value,
    onModelState:state=>{if(active)modelHint.value=state==='fallback'?'精细模型暂不可用，已保留基础建筑和步行路线。':state==='loading'?'正在加载建筑细节…':''},
   })
   if(p.initialTour&&route.value?.path?.length&&!performanceMode.value)window.setTimeout(()=>{if(active)sceneController?.tourRoute()},350)
  }
 }catch(error){if(active){console.error('campus 3D scene failed',error);three.value=false;fail.value='无法使用三维视图，已恢复平面地图'}}
},{flush:'post'})
watch([route,()=>p.focus],()=>{ if(three.value){ sceneController?.setRoute(route.value?.path||[]); if(p.focus)sceneController?.focus(p.focus) } })
watch(venueStats,next=>{ if(three.value)sceneController?.updateStats(next) })
onBeforeUnmount(()=>{ sceneController?.dispose(); abortController.abort() })
</script>
<template>
<div class="geoview" :class="{illustrated:illustrated&&!three}">
  <div class="modes">
  <button :aria-pressed="!three&&!illustrated" @click="three=false;illustrated=false">平面分布</button>
  <button :aria-pressed="illustrated&&!three" @click="three=false;illustrated=true">插画导览</button>
  <button :aria-pressed="three" :disabled="performanceMode" @click="three=true">3D 校园</button>
  <button v-if="performanceMode" aria-pressed="true" @click="performanceMode=false; three=true; fail=''">启用 3D</button>
   <button v-if="three" :aria-pressed="night" @click="toggleNight">{{night?'日间光照':'夜间光照'}}</button>
   <button v-if="three&&route" @click="sceneController?.tourRoute()">沿路线漫游</button>
  <button v-if="p.focus||dest" @click="emit('select','');dest=''">全校</button>
 </div>
 <p role="alert" v-if="fail">{{fail}}</p>
 <small v-if="three&&modelHint" role="status">{{modelHint}}</small>
 <template v-if="geo">
  <div v-if="three" class="space-stage">
   <div class="space" ref="host"></div>
   <section v-if="focus" class="venue-brief" :class="{'is-night':night}" aria-live="polite">
    <div class="venue-brief-head"><strong>{{displayCopy(focus)}}</strong><span v-if="selectedStat">{{selectedStat.events}} 场 · 余 {{Math.max(0,selectedStat.capacity-selectedStat.booked)}} 席（报名与预留估算）</span><span v-else>暂无实时场次</span></div>
    <div class="venue-actions"><button v-if="rows.length" type="button" class="primary" @click="emit('open',rows[0].id)">查看当日活动</button><button type="button" @click="compareVenue">换场比选</button></div>
    <small v-if="alternatives.length">可比较场地：{{alternatives.map(e=>displayCopy(e.place)).filter((x,i,a)=>a.indexOf(x)===i).join('、')}}</small>
   </section>
  </div>
  <svg v-if="!three" ref="svg" tabindex="0" @pointerdown="start" @pointermove="slide" @lostpointercapture="drag=undefined"
   @keydown.left.prevent="move(-48,0)" @keydown.right.prevent="move(48,0)" @keydown.up.prevent="move(0,-48)" @keydown.down.prevent="move(0,48)" :viewBox="bounds" class="space" :aria-label="campusLabel()+'道路与建筑'">
   <defs><pattern id="sea-ripple" width="90" height="65" patternUnits="userSpaceOnUse"><path d="M10 36 q10 10 20 0 t20 0" fill="none" stroke="#fff" stroke-opacity=".52" stroke-width="3"/></pattern></defs>
   <rect v-if="illustrated" x="-1200" y="-1200" width="4000" height="4000" fill="url(#sea-ripple)"/>
   <path :d="line(geo.boundary)" fill="#cbdcc7" stroke="#94b896" stroke-width="4"/>
   <path v-for="(a,i) in geo.green" :key="'g'+i" :d="line(a)" fill="#93c6a8"/>
   <path v-if="geo.track" class="track" :d="line(geo.track.outer)+'Z'+line(geo.track.inner)+'Z'" fill-rule="evenodd" :fill="focus==='田径场'?'#de7138':'#b95745'"/>
   <g v-for="group in geo.pitches" :key="group.id" :fill="pin?.id===group.id?'#e68743':'#54966c'" stroke="#f4faf7" stroke-width="1">
    <path v-for="(ring,i) in group.rings" :key="i" :d="line(ring)"/>
   </g>
   <path :d="roads" stroke="#fffdf3" stroke-width="6" fill="none"/>
   <path class="footprint" v-for="[id,pts] in geo.buildings" :key="id" :d="line(pts)" :fill="id===pin?.id?'#e68743':'#f7f2e8'" stroke="#adb3ac" stroke-width="3"/>
   <polyline v-if="route" :points="route.path.join(' ')" stroke="#404ac7" stroke-width="10" stroke-linecap="round" fill="none"/>
   <template v-if="route"><circle v-for="(pt,i) in [route.path[0],route.path.at(-1)!]" :key="'pin'+i" :cx="pt[0]" :cy="pt[1]" r="9" :fill="i?'#b34a25':'#203348'" stroke="white" stroke-width="3"/></template>
   <g v-for="{v,dx,dy,scale} in captions" :key="'lead'+v.name" :transform="'translate('+v.pos.join(' ')+')'" pointer-events="none">
    <line :x2="dx" :y2="dy" stroke="#6486bd" :stroke-width="1.5*scale"/>
    <circle :r="3*scale" fill="#345ad7"/>
   </g>
   <g v-for="{v,dx,dy,width,scale} in captions" :key="v.name" :transform="'translate('+(v.pos[0]+dx)+' '+(v.pos[1]+dy)+') scale('+scale+')'" tabindex="0" role="button" :aria-label="displayCopy(v.name)" @click="emit('select',v.name)" @keydown.space.prevent="emit('select',v.name)" @keydown.enter="emit('select',v.name)">
    <rect :x="-width/2" y="-22" :width="width" height="44" fill="transparent"/>
    <rect class="plate" :class="{chosen:v.name===focus}" :x="-width/2" y="-15" :width="width" height="30" rx="8" fill="#203348"/>
    <text text-anchor="middle" y="5" fill="white" font-size="14">{{ displayCopy(v.name) }}</text>
   </g>
  </svg>
  <div v-if="!three" class="tools">
   <button aria-label="放大地图" :disabled="zoom>=4" @click="zoom=Math.min(4,zoom*1.5)">＋</button>
   <button aria-label="缩小地图" :disabled="zoom<=0.5" @click="zoom=Math.max(0.5,zoom/1.5)">−</button>
   <button @click="reset();dest='';emit('select','')">复位</button>
   <select aria-label="定位到校园地点" :value="focus" @change="reset();dest='';emit('select',($event.target as HTMLSelectElement).value)">
    <option value="">定位地点</option><option v-for="v in geo.pois" :key="v.name" :value="v.name">{{ displayCopy(v.name) }}</option>
   </select>
  </div>
  <small v-if="!three">可拖动或按方向键平移 · 圆点为地点，连线指向名称 · 红环为跑道<span v-if="route"> · 蓝线为步行参考路线</span></small><br/>
  <div v-if="illustrated&&!three" class="guide-note"><span class="campus-guide thinking"></span>点选地点查看活动。波纹为装饰，校外区域未绘制。</div>
  <small><template v-if="campusProfile().showSourceLinks"><a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">© OpenStreetMap 贡献者 · ODbL</a> · </template><template v-if="geo.scene==='neutral'">示范路网与合成建筑 · </template>{{three?'拖动旋转 · 席位占用与余票基于实时报名与预留数据估算':'上北下南'}}</small>
  <p v-if="pin?.note" class="place-note">{{pin.note}}</p>
  <p v-if="focus&&!pin">「{{displayCopy(focus)}}」尚未确认对应建筑，暂不提供定位。</p>
  <label v-if="focus&&focus!=='田径场'&&focus!=='游泳馆'&&geo.buildings.some(([id])=>id===pin?.id)">按楼层查看 <select v-model.number="floor" aria-label="活动楼层"><option :value="0">全部楼层</option><option v-for="i in floorOptions" :key="i" :value="i">{{i}} 楼</option></select></label>
  <p v-if="focus&&!rows.length">暂无符合条件的活动</p>
  <div v-if="focus" class="matches"><button v-for="e in rows" :key="e.id" @click="emit('open',e.id)">{{ displayCopy(e.title) }} {{displayCopy(e.room_name||'')}} · 已签到 {{e.arrived}} 人 ›</button></div>
  <details ref="navigation">
   <summary @click="!dest&&pin&&(dest=pin.name)">查看步行路线</summary>
   <div class="route">
    <label>从<select v-model="from"><option v-for="v in geo.pois" :key="v.name" :value="v.name">{{ displayCopy(v.name) }}</option></select></label>
    <label>到<select v-model="dest"><option value="">选择地点</option><option v-for="v in geo.pois" :key="v.name" :value="v.name">{{ displayCopy(v.name) }}</option></select></label>
    <label class="stairs"><input type="checkbox" v-model="avoid"/>避开已标注台阶</label>
   </div>
   <p v-if="dest&&dest!==from" class="route-warning" data-testid="route-warning">此路线尚未实地核验。{{avoid?'仅避开地图中标注的台阶，不能保证全程无障碍。':'请核对实际入口、开放时间与临时封路。'}}</p>
   <p aria-live="polite" v-if="route">约 {{route.meters}} 米 · 步行 {{Math.ceil(route.meters/72)}} 分钟（按每分钟 72 米）</p>
   <p aria-live="polite" v-else-if="dest">{{from===dest?'请换一个起点':'现有地图未找到连通道路，请向场馆确认通行方式'}}</p>
   <small v-if="route">仅计算附近道路节点之间的距离。起终点距对应地物约 {{geo.pois.find(v=>v.name===from)?.gap}} / {{geo.pois.find(v=>v.name===dest)?.gap}} 米。</small>
   <p v-if="route&&endpoint?.note&&endpoint.name!==focus" class="place-note">{{endpoint.note}}</p>
   <button v-if="dest" @click="dest=''">清除路线</button>
  </details>
 </template>
</div>
</template>
<style scoped>
.route-warning{font-size:14px;line-height:1.65;padding-inline-start:12px;border-inline-start:3px solid currentColor}
details summary,.route select,.route .stairs{min-height:44px}
.route .stairs{display:flex;align-items:center}
.place-note{font-size:14px;line-height:1.6;padding:9px 12px;margin:8px 0;color:var(--ink);background:var(--el-fill-color-light);border-inline-start:3px solid var(--el-color-primary)}
.geoview{font-size:14px;line-height:1.6}
.space{display:block;width:100%;height:clamp(350px,48vh,620px);background:#e8eeef;border-radius:6px;overflow:hidden}
.space g,summary{cursor:pointer}
.geoview button,.geoview select{background:#293850;color:white;border:1px solid #51617b;border-radius:6px;padding:6px 10px;font-size:14px}
.modes,.route,.matches{display:flex;gap:6px;flex-wrap:wrap;margin:10px 0}
.modes button[aria-pressed=true]{background:white;color:#203348}
.geoview small,.geoview a{color:#c4d1df;display:inline-block;font-size:12px}
.matches{max-height:125px;overflow:auto}
.geoview summary{padding:8px 0}
.route label{display:flex;align-items:center;gap:5px;margin:0}
.route .stairs input{width:auto;margin:0}
.space :deep(canvas){max-width:100%}
.modes{flex-wrap:wrap}
.illustrated .space{background:#aadaef}
.illustrated .space>path:first-of-type{fill:#c6e3aa;stroke:#709e74}
.illustrated .footprint{filter:drop-shadow(5px 7px 0 #aa9474);stroke:#bd9b73}
.illustrated .space g .plate{fill:#284c81;stroke:white;stroke-width:4}
.guide-note{display:flex;align-items:center;margin-top:8px;gap:6px}
svg.space{touch-action:none;user-select:none;cursor:grab}
.space g .plate.chosen,.space g:focus .plate{fill:#315bd6;stroke:white;stroke-width:2}
.tools{display:flex;flex-wrap:wrap;gap:6px;margin:10px 0}
.space-stage{position:relative}
.geoview .venue-brief{
 position:absolute;top:12px;left:12px;z-index:20;
 width:min(320px,calc(100% - 24px));max-height:calc(100% - 76px);overflow-y:auto;
 display:grid;gap:8px;padding:12px 14px;margin:0;
 border:1px solid rgba(255,255,255,.72);border-radius:14px;
 background:rgba(255,255,255,.84);
 backdrop-filter:blur(14px) saturate(140%);-webkit-backdrop-filter:blur(14px) saturate(140%);
 box-shadow:0 10px 28px rgba(15,23,42,.16),inset 0 1px 0 rgba(255,255,255,.65);
 color:#172033;pointer-events:auto
}
:global(html.dark) .geoview .venue-brief,:global(.darkpanel) .geoview .venue-brief,.geoview .venue-brief.is-night{
 background:rgba(15,23,42,.82);border-color:rgba(255,255,255,.18);
 box-shadow:0 12px 30px rgba(0,0,0,.42),inset 0 1px 0 rgba(255,255,255,.12);
 color:#f8fafc
}
.geoview .venue-brief-head{display:grid;gap:3px}
.geoview .venue-brief strong{font-size:15px;line-height:1.3;font-weight:700;color:inherit}
.geoview .venue-brief span{font-size:12.5px;line-height:1.45;color:#3d4f6b}
.geoview .venue-brief small{display:block;font-size:12px;line-height:1.45;color:#475569}
:global(html.dark) .geoview .venue-brief span,:global(.darkpanel) .geoview .venue-brief span,.geoview .venue-brief.is-night span{color:#d3dfef}
:global(html.dark) .geoview .venue-brief small,:global(.darkpanel) .geoview .venue-brief small,.geoview .venue-brief.is-night small{color:#cbd5e1}
.geoview .venue-brief .venue-actions{display:flex;gap:8px;flex-wrap:wrap}
.geoview .venue-brief .venue-actions button{
 min-height:38px;min-width:auto;padding:6px 13px;border-radius:999px;
 font-size:13px;font-weight:600;line-height:1.25;
 background:rgba(96,75,198,.12);color:#46319f;border:1px solid rgba(96,75,198,.28);
 transition:background .16s ease,border-color .16s ease,transform .16s ease
}
.geoview .venue-brief .venue-actions button:hover{
 background:rgba(96,75,198,.2);border-color:rgba(96,75,198,.48);transform:translateY(-1px)
}
:global(html.dark) .geoview .venue-brief .venue-actions button,:global(.darkpanel) .geoview .venue-brief .venue-actions button,.geoview .venue-brief.is-night .venue-actions button{
 background:rgba(255,255,255,.12);color:#f1f5f9;border-color:rgba(255,255,255,.24)
}
:global(html.dark) .geoview .venue-brief .venue-actions button:hover,:global(.darkpanel) .geoview .venue-brief .venue-actions button:hover,.geoview .venue-brief.is-night .venue-actions button:hover{
 background:rgba(255,255,255,.22);border-color:rgba(255,255,255,.38)
}
.geoview .venue-brief .venue-actions button.primary,
:global(html.dark) .geoview .venue-brief .venue-actions button.primary,
:global(.darkpanel) .geoview .venue-brief .venue-actions button.primary,
.geoview .venue-brief.is-night .venue-actions button.primary{
 background:var(--action,#604bc6);color:#fff;border-color:transparent
}
.geoview .venue-brief .venue-actions button.primary:hover,
:global(html.dark) .geoview .venue-brief .venue-actions button.primary:hover,
:global(.darkpanel) .geoview .venue-brief .venue-actions button.primary:hover,
.geoview .venue-brief.is-night .venue-actions button.primary:hover{
 background:#4c389d;border-color:transparent
}
@media(max-width:640px){
 .geoview .venue-brief{position:static;width:auto;max-height:none;margin:10px 0 0}
 .geoview .venue-brief .venue-actions button{min-height:44px}
}
@media(prefers-reduced-motion:reduce){
 .geoview .venue-brief .venue-actions button{transition:none}
 .geoview .venue-brief .venue-actions button:hover{transform:none}
}
.geoview button,.geoview select{min-height:44px;min-width:44px;max-width:100%;border-radius:9px}
.tools button:disabled{opacity:.55}
</style>
