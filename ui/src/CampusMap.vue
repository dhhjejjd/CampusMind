<script setup lang="ts">
import {computed,ref,shallowRef,onMounted,onBeforeUnmount,watch} from 'vue'
import {walk,type Geo,type XY} from './geo'
import type {EventRow} from './store'
const p=defineProps<{events:EventRow[],focus:string,initialThree?:boolean,initialAvoid?:boolean}>()
const emit=defineEmits<{select:[name:string],open:[id:number]}>()
const geo=shallowRef<Geo>(),host=ref<HTMLElement>(),three=ref(!!p.initialThree),fail=ref(''),from=ref('北门'),dest=ref(''),avoid=ref(!!p.initialAvoid)
const route=computed(()=>geo.value&&walk(geo.value,from.value,dest.value,avoid.value))
const navigation=ref<HTMLDetailsElement>()
function beginRoute(){
 if(!geo.value?.pois.some(v=>v.name===p.focus))return
 dest.value=p.focus
 if(dest.value===from.value)from.value='东门'
 if(navigation.value)navigation.value.open=true
}
const canRoute=computed(()=>!!pin.value?.anchor)
const endpoint=computed(()=>geo.value?.pois.find(x=>x.name===dest.value))
defineExpose({beginRoute,canRoute})
const pin=computed(()=>geo.value?.pois.find(x=>x.name===p.focus))
const illustrated=ref(false)
const floor=ref(0)
const rows=computed(()=>p.events.filter(e=>p.focus&&e.place===p.focus&&(!floor.value||Number(e.floor_no)===floor.value)))
const bounds=computed(()=>{
 const pts=route.value?.path
 if(!pts)return pin.value?[pin.value.pos[0]-350,pin.value.pos[1]-350,700,700].join(' '):'0 0 1440 1560'
 const xs=pts.map(a=>a[0]),ys=pts.map(a=>a[1])
 return [Math.min(...xs)-150,Math.min(...ys)-150,Math.max(...xs)-Math.min(...xs)+300,Math.max(...ys)-Math.min(...ys)+300].join(' ')
})
// Displace only the caption, never the mapped feature or route anchor.
const captions=computed(()=>{
 const taken:{x:number,y:number,w:number}[]=[]
 const offsets:XY[]=[[0,0],[0,-60],[0,60],[-72,0],[72,0],[0,-120],[0,120]]
 const scale=route.value ? .48 : pin.value ? .7 : 1
 return (geo.value?.pois??[]).map(v=>{
  const w=(v.name.length>3?106:70)*scale
  const [dx,dy]=offsets.find(([a,b])=>!taken.some(r=>
    Math.abs(r.x-v.pos[0]-a)<r.w+w+4&&Math.abs(r.y-v.pos[1]-b)<56*scale+3
  ))??offsets[0]
  taken.push({x:v.pos[0]+dx,y:v.pos[1]+dy,w})
  return {v,dx,dy,scale}
 })
})
const line=(pts:XY[])=>'M'+pts.join('L')
const roads=computed(()=>geo.value?.roads.map(([a,b])=>line([geo.value!.points[a],geo.value!.points[b]])).join(''))
const controller=new AbortController()
onMounted(async()=>{
 try{
  const r=await fetch('/assets/upc-geo.json',{signal:controller.signal})
  if(!r.ok)throw Error()
  geo.value=await r.json()
 }catch{fail.value='校区地理数据暂未载入'}
})
watch(()=>p.focus,()=>{dest.value='';floor.value=0})
watch([three,geo,host,route,()=>p.focus],async(_,__,cleanup)=>{
 if(!three.value||!host.value||!geo.value)return
 let active=true,dispose:(()=>void)|undefined
 cleanup(()=>{active=false;dispose?.()})
 try{
  const {draw}=await import('./GeoScene')
  if(active)dispose=draw(host.value,geo.value,route.value?.path||[],p.focus,name=>emit("select",name))
 }catch{if(active){three.value=false;fail.value='无法使用三维视图，已恢复平面地图'}}
},{flush:'post'})
onBeforeUnmount(()=>controller.abort())
</script>
<template>
<div class="geoview" :class="{illustrated:illustrated&&!three}">
 <div class="modes">
  <button :aria-pressed="!three&&!illustrated" @click="three=false;illustrated=false">平面分布</button>
  <button :aria-pressed="illustrated&&!three" @click="three=false;illustrated=true">插画导览</button>
  <button :aria-pressed="three" @click="three=true">3D 校园</button>
  <button v-if="p.focus||dest" @click="emit('select','');dest=''">全校</button>
 </div>
 <p role="alert" v-if="fail">{{fail}}</p>
 <template v-if="geo">
  <div v-if="three" class="space" ref="host"></div>
  <svg v-else :viewBox="bounds" class="space" aria-label="唐岛湾校区道路与建筑">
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
   <g v-for="{v,dx,dy,scale} in captions" :key="v.name" :transform="'translate('+v.pos.join(' ')+')'" tabindex="0" role="button" :aria-label="v.name" @click="emit('select',v.name)" @keydown.enter="emit('select',v.name)">
    <line v-if="dx||dy" x1="0" y1="0" :x2="dx" :y2="dy" stroke="#203348" stroke-width="3"/>
    <g :transform="'translate('+dx+','+(dy-(route?26:0))+') scale('+scale+')'"><rect :x="v.name.length>3?-106:-70" y="-28" :width="v.name.length>3?212:140" height="56" rx="12" :fill="v.name===focus?'#4448ad':'#203348'"/>
    <text text-anchor="middle" y="12" fill="white" font-size="33">{{v.name}}</text></g>
   </g>
  </svg>
  <div v-if="illustrated&&!three" class="guide-note"><span class="shore-guide thinking"></span>点选地点查看活动。波纹为装饰，校外区域未绘制。</div>
  <small><a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">© OpenStreetMap 贡献者 · ODbL</a> · {{three?'楼高为估算，可拖动旋转':'上北下南'}}</small>
  <p v-if="pin?.note" class="place-note">{{pin.note}}</p>
  <p v-if="focus&&!pin">「{{focus}}」尚未确认对应建筑，暂不提供定位。</p>
  <label v-if="focus&&focus!=='田径场'&&focus!=='游泳馆'&&geo.buildings.some(([id])=>id===pin?.id)">按楼层查看 <select v-model.number="floor" aria-label="活动楼层"><option :value="0">全部楼层</option><option v-for="i in 3" :key="i" :value="i">{{i}} 楼</option></select></label>
  <p v-if="focus&&!rows.length">暂无符合条件的活动</p>
  <div v-if="focus" class="matches"><button v-for="e in rows" :key="e.id" @click="emit('open',e.id)">{{e.title}} {{e.room_name}} · 已签到 {{e.arrived}} 人 ›</button></div>
  <details ref="navigation">
   <summary @click="!dest&&pin&&(dest=pin.name)">查看步行路线</summary>
   <div class="route">
    <label>从<select v-model="from"><option v-for="v in geo.pois" :key="v.name">{{v.name}}</option></select></label>
    <label>到<select v-model="dest"><option value="">选择地点</option><option v-for="v in geo.pois" :key="v.name">{{v.name}}</option></select></label>
    <label class="stairs"><input type="checkbox" v-model="avoid"/>避开已标注台阶</label>
   </div>
   <p aria-live="polite" v-if="route">约 {{route.meters}} 米 · 步行 {{Math.ceil(route.meters/72)}} 分钟（按每分钟 72 米）</p>
   <p aria-live="polite" v-else-if="dest">{{from===dest?'请换一个起点':'未找到连通道路，暂无法规划'}}</p>
   <small v-if="route">仅计算附近道路节点之间的距离。起终点距对应地物约 {{geo.pois.find(v=>v.name===from)?.gap}} / {{geo.pois.find(v=>v.name===dest)?.gap}} 米。出入口与临时封路请以现场为准。</small>
   <p v-if="route&&endpoint?.note&&endpoint.name!==focus" class="place-note">{{endpoint.note}}</p>
   <button v-if="dest" @click="dest=''">清除路线</button>
  </details>
 </template>
</div>
</template>
<style scoped>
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
.illustrated .space g rect{fill:#284c81;stroke:white;stroke-width:4}
.guide-note{display:flex;align-items:center;margin-top:8px;gap:6px}
</style>
