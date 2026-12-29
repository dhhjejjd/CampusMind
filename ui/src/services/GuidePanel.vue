<script>
import CampusList from './CampusList.vue'
export default {
components:{CampusList},
 props:['auth'],data:()=>({q:'',busy:false,hits:null,error:'',asOf:''}),
 beforeUnmount(){this.abort?.abort()},
 methods:{async search(){this.abort?.abort();const controller=new AbortController();this.abort=controller;this.busy=true;this.hits=null;this.error='';
 try{const r=await fetch('/compat/guides',{method:'POST',headers:this.auth,body:new URLSearchParams({q:this.q}),signal:controller.signal});const out=await r.json();if(!r.ok)throw Error(out.error);if(controller===this.abort){this.hits=out.results;this.asOf=out.asOf}}catch(e){if(!controller.signal.aborted)this.error=e.message}finally{if(this.abort===controller)this.busy=false}}},
}
</script>
<template>
<details open class="panel"><summary>查阅办事指南</summary><form class="actions" @submit.prevent="search"><label>想了解什么？<input required maxlength="120" v-model.trim="q" placeholder="例如：怎样确认候补邀请"></label><button>查指南</button></form><p v-if="busy" role="status">正在检索…</p><p v-if="error" role="alert">{{error}} <button @click="search">重试</button></p><p v-if="hits&&!hits.length">当前身份可查的有效指南中没有找到依据。</p><campus-list :rows="hits" :fields="['title','text']" facet="source" facet-label="指南来源" v-if="hits&&hits.length" v-slot="{items}"><article v-for="r in items" :key="r.id"><h3>{{r.title}}</h3><p>{{r.text}}</p><details><summary>查看引用来源</summary>{{r.source}} · 版本 {{r.version}} · 生效 {{r.from}}，截至 {{r.until}}（不含） · 工程依据 {{r.basis}}</details></article></campus-list></details>
</template>
