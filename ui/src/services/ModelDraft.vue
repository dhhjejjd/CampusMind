<script>
import WbDialog from './WorkbenchDialog.vue'
export default {
components:{WbDialog},
 props:['event','auth','people'],emits:['apply'],
 data:()=>({theme:'阅读交流',run:'',busy:false,message:'',answer:null,source:null}),
 beforeUnmount(){if(this.busy)this.cancel()},
 methods:{
 async cancel(){if(!this.run)return;const id=this.run;try{const r=await fetch('/compat/plan-ai',{method:'POST',headers:this.auth,body:new URLSearchParams({event:this.event.id,op:'cancel',run:id})});if(!r.ok)throw Error();if(this.run===id){this.run='';this.busy=false;this.message='已取消本次生成。'}}catch{this.message='取消请求未确认，请等待结果。'}},
 async generate(){if(this.busy)return;this.answer=null;this.source={theme:this.theme,people:this.people};const id=crypto.randomUUID();this.run=id;this.busy=true;this.message='正在本机生成方案…';
 try{const r=await fetch('/compat/plan-ai',{method:'POST',headers:this.auth,body:new URLSearchParams({event:this.event.id,run:id,...this.source})});const v=await r.json();if(this.run!==id)return;if(!r.ok)throw Error(v.error||'生成失败');this.answer=v;this.message='建议已生成。请检查后再采用。'}catch(e){if(this.run===id)this.message=e.message}finally{if(this.run===id)this.busy=false}},
 apply(){if(!this.answer)return;if(this.source.people!==this.people||this.source.theme!==this.theme){this.message='主题或人数已改变，请重新生成。';return}this.$emit('apply',this.answer.draft);this.answer=null;this.message='建议已填入待编辑草稿，保存后生效。'}
 },
 
}
</script>
<template>
<wb-dialog title="生成策划草稿" class="ai-draft"><label>活动主题<select v-model="theme" :disabled="busy"><option v-for="s in ['阅读交流','校园讲座','体育体验','社团招新','摄影展览']">{{s}}</option></select></label><p>将使用主题「{{theme}}」和预计人数 {{people}} 生成草稿。请另行确认场地、设备和负责人。</p><button type="button" @click="generate" :disabled="busy||people<1||people>10000">生成并预览方案</button> <button type="button" v-if="busy" @click="cancel">取消生成</button><p role="status">{{message}}</p><template v-if="answer"><p>{{answer.model}} · {{(answer.elapsedMs/1000).toFixed(1)}} 秒 · {{answer.outputTokens}} 个输出词元</p><template v-for="(name,k) in {agenda:'建议议程',materials:'待核实物资',tasks:'建议任务'}"><strong>{{name}}</strong><ul><li v-for="s in answer.draft[k]">{{s}}</li></ul></template><button type="button" @click="apply">替换草稿的议程与物资，并追加任务</button></template></wb-dialog>
</template>
