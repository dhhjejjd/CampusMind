<script>
export default {

 props:['event','auth'],data:()=>({record:null,error:'',proposal:'',outcome:'',editRevision:0}),
 methods:{async load(){try{const r=await fetch('/compat/event-review?event='+this.event.id,{headers:this.auth}),v=await r.json();if(!r.ok)throw Error(v.error);this.record=v;this.editRevision=v.revision;this.error=''}catch(e){this.error=e.message}},
 async save(){try{const r=await fetch('/compat/event-review',{method:'POST',headers:this.auth,body:new URLSearchParams({event:this.event.id,revision:this.editRevision,proposal:this.proposal,outcome:this.outcome})}),v=await r.json();if(!r.ok)throw Error(v.error);this.proposal='';this.outcome='';await this.load()}catch(e){this.error=e.message}}},
 
}
</script>
<template>
<details @toggle="$event.target.open && load()"><summary>场次复盘与后续改进</summary><p role="alert">{{error}}</p><div v-if="record"><p>场次 #{{record.event}} · {{new Date(record.updated*1000).toLocaleString()}} 查询</p>
 <dl><dt>累计签到 / 有效票数</dt><dd>{{record.checked}} / {{record.confirmed}}</dd><dt>当前候补</dt><dd>{{record.waiting}} 人</dd><dt>已答复 / 已公开问题</dt><dd>{{record.answered}} / {{record.publicQuestions}}</dd></dl><h4>运营记录</h4><ul><li v-for="t in record.timeline">{{new Date(t.at_time*1000).toLocaleString()}} · {{ {'room.publish':'审核公开问题','room.answer':'发布答复','room.poll':'开启投票','room.endpoll':'结束投票','room.minutes.publish':'发布纪要','review.adopt':'记录改进'}[t.action] }}</li></ul>
 <h4>改进与追踪</h4><p v-for="v in record.history">第 {{v.revision}} 次记录 · {{v.owner}} · {{v.proposal}} · {{v.outcome||'后续结果待验证'}}</p>
 <form @submit.prevent="save"><label>采纳事项 <input required maxlength="450" v-model="proposal"></label><label>后续观察 <input maxlength="450" v-model="outcome"></label><button>以本人为负责人记录</button></form></div></details>
</template>
