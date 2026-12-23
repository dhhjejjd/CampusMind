<script setup lang="ts">
import {computed,ref,onActivated} from 'vue'
import {Star,Search,ArrowLeft,ArrowRight,GripVertical} from 'lucide-vue-next'
import {useRouter} from 'vue-router'
import {available,selected,storeApps,type Entry} from '../services/applications'
import {roleNames,useCampus} from '../services/store'
const s=useCampus(),router=useRouter(),q=ref(''),tab=ref('全部'),editing=ref(false)
const entries=computed(()=>available(s.role).filter(a=>a.group!=='导航'))
const groups=computed(()=>[...new Set(entries.value.map(a=>a.group))])
const pins=computed(()=>selected(s.user,s.role))
const recent=computed(()=>selected(s.user,s.role,'recent').filter(a=>!pins.value.includes(a)))
const filtered=computed(()=>entries.value.filter(a=>(tab.value==='全部'||a.group===tab.value)&&(a.name+a.hint+a.group).toLowerCase().includes(q.value.trim().toLowerCase())))
const quick=computed(()=>entries.value.filter(a=>({
 student:['我的票夹','我的日程','我的隐私库'],admin:['审批中心','场馆管理','活动筹备'],club:['新建活动','我的申请','活动筹备'],gate:['现场核验','消息通知'],system:['账号管理','运维中心','权限审计'],auditor:['权限审计','消息通知']
} as Record<string,string[]>)[s.role]?.includes(a.name)))
const drag=ref(-1)
function move(i:number,j:number){
 const arr=[...pins.value]
 if(i<0||j<0||i>=arr.length||j>=arr.length)return
 arr.splice(j,0,...arr.splice(i,1));storeApps(s.user,s.role,arr)
}
function pin(a:Entry){const next=pins.value.includes(a)?pins.value.filter(b=>a!==b):[...pins.value,a];if(!next.length)editing.value=false;storeApps(s.user,s.role,next)}
function badge(a:Entry){
 if(a.path==='/notices')return s.notices.filter(n=>!n.is_read&&!/QA-[a-f0-9]{32}-|个人计划验证 ·/.test(n.body)).length
 if(a.name==='审批中心')return s.events.filter(e=>e.phase==='pending').length
 if(a.name==='我的票夹')return s.tickets.filter(t=>t.state==='offered').length
 return 0
}
const failed=ref(false)
onActivated(async()=>{try{await s.load(true);failed.value=false}catch{failed.value=true}})
</script>
<template>
<div class="hub">
<header><div><small>{{roleNames[s.role]}} · {{entries.length}} 项服务</small><h1>全部应用</h1></div>
<label><Search :size="18"/><input type="search" placeholder="搜索应用或用途" v-model="q" @keydown.enter="filtered.length===1&&router.push(filtered[0].path)"/></label></header>
<el-alert v-if="failed" type="warning" title="业务数据暂未同步，角标可能滞后"/>
<section v-if="!q&&tab==='全部'">
<h2>{{pins.length?'我的常用':'快捷入口'}} <button v-if="pins.length" @click="editing=!editing">{{editing?'完成':'调整顺序'}}</button></h2>

<div class="pinned"><div v-for="(a,i) in (pins.length?pins:quick)" :key="a.path" :draggable="editing" @dragstart="drag=i" @dragend="drag=-1" @dragover.prevent @drop.prevent="move(drag,i)">
<button @click="!editing&&router.push(a.path)"><GripVertical v-if="editing" :size="15"/><component :is="a.icon" :size="18"/>{{a.name}}</button>
<template v-if="editing"><button aria-label="前移" :disabled="!i" @click="move(i,i-1)"><ArrowLeft :size="16"/></button><button aria-label="后移" :disabled="i===pins.length-1" @click="move(i,i+1)"><ArrowRight :size="16"/></button></template>
</div></div>
<div class="recent" v-if="recent.length">最近使用<button v-for="a in recent" @click="router.push(a.path)">{{a.name}}</button></div></section>
<nav><button v-for="g in ['全部',...groups]" :aria-pressed="tab===g" @click="tab=g">{{g}}</button></nav>
<el-empty v-if="!filtered.length" description="没有匹配的应用"><el-button @click="q='';tab='全部'">清除筛选</el-button></el-empty>
<div class="app-index" :class="{one:tab!=='全部'||q}">
<div v-for="(g,i) in groups" :key="g" :style="{'--accent':['#5967d5','#b76430','#987046','#347967','#8056b4','#b95865'][i%6]}">
<template v-if="filtered.some(a=>a.group===g)"><h2>{{g}}</h2><div class="tiles">
<article v-for="a in filtered.filter(a=>a.group===g)" :key="a.path">
<button class="launch" @click="router.push(a.path)"><i><component :is="a.icon" :size="22"/></i><span><b>{{a.name}} <em v-if="badge(a)">{{badge(a)}}</em></b><small>{{a.hint}}</small></span></button>
<button class="pin" :aria-label="(pins.includes(a)?'取消固定':'固定')+a.name" :aria-pressed="pins.includes(a)" @click="pin(a)"><Star :size="17" :fill="pins.includes(a)?'currentColor':'none'"/></button></article>
</div></template></div></div></div>
</template>
<style scoped>
.hub .app-index:not(.one)>div,.hub .app-index:not(.one) .tiles{display:contents}
.hub .app-index:not(.one) h2{display:none}
.hub .app-index:not(.one){row-gap:13px;margin-top:16px}
.hub .app-index.one{display:block}
.hub .app-index.one .tiles{grid-template-columns:repeat(auto-fill,minmax(min(100%,280px),1fr))}
.hub section{gap:10px}

.hub .app-index{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,280px),1fr));align-items:start;column-gap:18px}
.app-index>div:empty{display:none}.hub .app-index .tiles{grid-template-columns:1fr;gap:9px}.hub .app-index .launch{padding-top:15px;padding-bottom:15px}
.hub .app-index>div:not(:has(article)){display:none}
.hub section .pinned:empty{display:none}
.hub{max-width:1220px;margin:auto;padding:12px 0 90px}.hub header,.hub section,.hub nav,.recent,.pinned,.pinned>div,.hub button,.hub label,.hub article{display:flex;align-items:center}.hub header,.hub section,.recent,.pinned{flex-wrap:wrap;gap:12px}.hub header{justify-content:space-between}.hub h1{margin:5px 0;font-size:28px}.hub small,.hub p,.recent{color:var(--muted);font-size:13px}.hub label,.hub section,.hub article{border:1px solid var(--line);background:var(--surface);border-radius:16px}.hub label{padding:13px 16px;gap:10px;width:min(100%,340px)}.hub input{border:0;background:none;color:inherit;width:100%;min-width:0;font:inherit}.hub button{border:none;cursor:pointer;background:none;color:inherit;gap:8px;font:inherit}.hub button:disabled{opacity:.35}.hub button:hover,.hub h2 button{color:var(--el-color-primary)}.hub section{margin:20px 0;padding:20px;align-items:stretch;flex-direction:column;background:linear-gradient(115deg,#8472da13,transparent),var(--surface)}.hub section>*{margin:0}.pinned>div{border:1px solid var(--line);border-radius:11px;background:var(--surface);padding:10px 6px}.hub h2{font-size:17px;display:flex;justify-content:space-between;margin:24px 0 12px}.hub h2 button{font-size:14px}.hub nav{gap:6px;overflow:auto;padding:4px 0}.hub nav button{padding:9px 15px;border-radius:18px;white-space:nowrap;font-size:14px}.hub nav button[aria-pressed=true]{background:#545dcb;color:white}.tiles{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(100%,285px),1fr));gap:14px}.hub article:hover{border-color:var(--accent);box-shadow:0 5px 18px #252d4d0a}.hub .launch{text-align:left;flex:1;padding:19px 0 19px 16px;gap:13px}.launch i{display:grid;place-items:center;color:var(--accent);background:color-mix(in srgb,var(--accent) 12%,var(--surface));border-radius:13px;width:44px;height:44px;flex:none}.launch small{display:block;margin-top:5px;line-height:1.5}.hub .pin{padding:14px;align-self:flex-start;color:var(--muted)}.hub .pin[aria-pressed=true]{color:#cf821e}.hub em{font:12px sans-serif;background:#c13c51;color:white;border-radius:12px;padding:2px 6px}
</style>