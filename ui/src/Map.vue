<script setup lang="ts">
import { displayCopy } from "./campusProfile"
import {ref,computed,watch,onActivated,onDeactivated,nextTick} from 'vue'
import {useRoute,useRouter} from 'vue-router'
import CampusMap from './CampusMap.vue'
import {useCampus} from './store'
import {shanghai} from './places'
import { campusLabel } from './campusProfile'
const s=useCampus(),r=useRoute(),router=useRouter(),query=ref(''),focus=ref(''),view=ref<InstanceType<typeof CampusMap>>(),active=ref(false)
const now=ref(0)
let timer=0
function tick(){now.value=Math.floor((s.synced+performance.now())/1000)}
const routeFrom=computed(()=>String(r.query.from||''))
const routeDest=computed(()=>String(r.query.dest||''))
const routeTour=computed(()=>r.query.tour==='1')
watch(()=>r.query.venue,v=>{if(active.value&&typeof v==='string')focus.value=v})
onActivated(()=>{focus.value=String(r.query.venue||r.query.dest||'');query.value='';active.value=true;tick();timer=window.setInterval(tick,15000)})
onDeactivated(()=>{active.value=false;clearInterval(timer)})
const places=computed(()=>[...new Set(s.venues.map(v=>v.name).concat(s.catalog.map(e=>e.place)))].filter(Boolean))
const events=computed(()=>s.catalog.filter(e=>e.phase==='live'&&e.ends>now.value).sort((a,b)=>a.starts-b.starts))
const choices=computed(()=>places.value.filter(name=>name.includes(query.value.trim())||events.value.some(e=>e.place===name&&e.title.includes(query.value.trim()))))
const counts=computed(()=>events.value.reduce((m,e)=>m.set(e.place,(m.get(e.place)||0)+1),new Map<string,number>()))
const selected=computed(()=>s.venues.find(v=>v.name===focus.value))
function select(place:string){
 focus.value=place
 const q:Record<string,string>={}
 if(r.query.view==='3d')q.view='3d'
 if(place)q.venue=place
 router.replace({path:'/map',query:q})
}
async function plan(){
 await nextTick()
 view.value?.beginRoute()
 document.querySelector('.atlas details')?.scrollIntoView({block:'nearest'})
}
</script>
<template>
<div class="pagetitle map-title"><h1>校园地图</h1><el-button @click="router.push('/screen')">实时大屏</el-button></div>
<div class="atlas" :class="{searching:query.trim()}">
 <aside>
  <el-input v-model="query" @input="focus && select('')" clearable placeholder="搜索场馆或近期活动"/>
  <nav aria-label="选择场馆">
   <button v-for="place in choices" :key="place" :aria-pressed="focus===place" @click="select(place)">
    <b>{{ displayCopy(place) }}</b><small v-if="counts.has(place)">{{counts.get(place)}} 场</small>
   </button>
  </nav>
  <p v-if="!choices.length">没有匹配的场馆或近期活动。</p>
  <p class="muted">{{ campusLabel() }} · 近期活动</p>
  <button v-for="e in events.filter(e=>!focus||e.place===focus).filter(e=>(e.title+e.place).includes(query.trim()))" :key="e.id" class="event" @click="router.push('/events?id='+e.id)">
    <b>{{ displayCopy(e.title) }}</b><small>{{shanghai(e.starts)}} · {{ displayCopy(e.place) }}</small>
  </button>
 </aside>
 <section>
  <div class="line"><h2>{{ displayCopy(focus||campusLabel()) }}</h2><button v-if="view?.canRoute" @click="plan">规划步行路线</button></div>
  <button v-if="s.role==='club'&&selected?.availability==='open'" class="host-here" @click="router.push({path:'/events',query:{create:'1',venue:focus}})">在{{ displayCopy(focus) }}发起活动 <span>上限 {{selected.seats}} 人 ›</span></button>
  <p v-else-if="selected?.availability==='maintenance'">此处暂不接受新活动。</p>
  <CampusMap v-if="active" ref="view" :initial-three="r.query.view==='3d'" :initial-avoid="r.query.avoid==='1'" :initial-from="routeFrom" :initial-dest="routeDest" :initial-tour="routeTour" :focus="focus" :events="events" @select="select" @open="router.push('/events?id='+$event)"/>
 </section>
</div>
</template>
<style scoped>
section .host-here{background:var(--el-fill-color-light);color:var(--el-color-primary);font-size:14px;flex-wrap:wrap}
section .host-here span{color:var(--muted)}
.map-title.pagetitle{display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:8px}
.map-title h1{white-space:nowrap;margin:0}
.map-title :deep(.el-button){width:auto;flex:none}
.atlas{display:grid;grid-template-columns:minmax(240px,28%) minmax(0,1fr);gap:20px;align-items:start}
aside,section{padding:18px;background:var(--surface);border:1px solid var(--line);border-radius:16px;min-width:0}
aside{max-height:78dvh;overflow:auto}
nav{margin:16px 0}
button,.line{display:flex;align-items:center;justify-content:space-between;gap:8px}
button{min-height:44px;padding:12px;border:0;width:100%;border-radius:9px;background:transparent;text-align:left;color:inherit;cursor:pointer}
button:hover,button[aria-pressed=true]{background:var(--soft);color:var(--el-color-primary)}
.event{display:grid;border-top:1px solid var(--line)}
small{font-size:13px;color:var(--muted)}
.line button{width:auto;background:#275edd;color:white}
.line h2{margin:0}
section :deep(.geoview .space){height:clamp(380px,60vh,820px)}
section :deep(.geoview small),section :deep(.geoview a){color:var(--muted)}
section :deep(.geoview button),section :deep(.geoview select){background:var(--soft);color:var(--ink);border-color:var(--line)}
section :deep(.geoview button[aria-pressed=true]){background:#275edd;color:white}
@media(max-width:800px){
.atlas{display:flex;flex-direction:column;gap:12px}
aside,section{width:100%;padding:12px}
aside{max-height:none}
nav{display:flex;overflow:auto;margin:8px 0 0}
nav button{white-space:nowrap}
.atlas:not(.searching) .event,.muted{display:none}.searching aside{max-height:36dvh}
section :deep(.geoview .space){height:43vh}
}
</style>
