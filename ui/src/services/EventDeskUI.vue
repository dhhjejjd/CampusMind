<script>
export default {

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
 
}
</script>
<template>
<dialog ref="dialog" class="inspection data-desk roster" @close="$emit('close')"><header><div><small>{{event.place}}</small><h2>{{event.title.replace(/^QA-[0-9a-f]{32}-/,'')}}</h2></div><button @click="$refs.dialog.close()">返回活动</button></header>
 <nav aria-label="名单与复盘"><button v-for="x in [['list','现场名单'],['summary','到场复盘']]" :aria-pressed="tab===x[0]" @click="tab=x[0]">{{x[1]}}</button></nav>
 <p v-if="error" role="alert">{{error}} <button @click="load(page)">重试</button></p>
 <template v-if="tab==='list'"><form class="roster-filters" @submit.prevent="filter"><label>学生账号<input v-model="input" maxlength="64" placeholder="输入完整账号"></label><label>参与状态<select v-model="state" @change="filter"><option value="">全部状态</option><option v-for="(name,k) in labels" :value="k">{{name}}</option></select></label><button class="primary">查询</button><button v-if="student||input||state" type="button" @click="reset">清除筛选</button></form>
 <el-skeleton v-if="busy" :rows="4" animated aria-label="正在读取名单"></el-skeleton><template v-else-if="!error"><p>匹配 {{total}} 人</p><table v-if="rows.length"><thead><tr><th>学生账号</th><th>参与状态</th></tr></thead><tbody><tr v-for="r in rows" :key="r.student"><td>{{r.student}}</td><td>{{labels[r.state]||r.state}}</td></tr></tbody></table><el-empty v-else :description="student||state?'没有匹配记录，请核对完整账号或清除筛选。':'本场暂无参与记录。'" :image-size="64"></el-empty>
 <div class="actions" v-if="total>30"><button :disabled="page===0" @click="load(page-1)">上一页</button><span>{{page+1}} / {{Math.ceil(total/30)}}</span><button :disabled="(page+1)*30>=total" @click="load(page+1)">下一页</button></div></template></template>
 <section v-else-if="overall&&!error"><h3>全场签到情况</h3><dl class="roster-summary"><div><dt>累计签到</dt><dd>{{overall.in||0}} 人</dd></div><div><dt>已确认名额</dt><dd>{{confirmed}} 人</dd></div><div><dt>到场率</dt><dd>{{percent}}</dd></div></dl><p>{{confirmed?'到场率按累计签到人数除以已确认名额计算。':'暂无已确认名额，暂不计算到场率。'}}候补和待确认席位单独统计。</p><p>已报名未签到 {{overall.booked||0}} 人 · 候补 {{overall.waiting||0}} 人 · 待确认席位 {{overall.offered||0}} 人</p><button :disabled="busy" @click="load(page)">刷新全场统计</button></section></dialog>
</template>
