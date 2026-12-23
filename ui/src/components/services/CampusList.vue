<script>
export default {

 props:{rows:{type:Array,default:()=>[]},fields:{type:Array,required:true},facet:String,facetLabel:String,loading:Boolean,hint:String},
 data:()=>({q:'',choice:'',page:1}),
 methods:{field(r,k){return k.split('.').reduce((v,p)=>v?.[p],r)},reveal(match){if(!this.rows.some(match))return;this.q='';this.choice='';this.$nextTick(()=>{this.page=Math.floor(this.filtered.findIndex(match)/8)+1})},
    valueLabel(v){return ({active:'正常',frozen:'已冻结',pending:'待处理',accepted:'已接受',withdrawn:'已撤回',declined:'已拒绝',closed:'已关闭',open:'开放',maintenance:'维护中',public:'已公开',answered:'已回答',draft:'草稿',submitted:'已提交',reviewing:'评审中'})[v]||v}},
  computed:{choices(){return this.facet?[...new Set(this.rows.map(r=>this.field(r,this.facet)).filter(Boolean))].sort():[]},
 filtered(){const q=this.q.trim().toLocaleLowerCase();return this.rows.filter(r=>(!this.choice||this.choice===this.field(r,this.facet))&&this.fields.some(k=>String(k.split('.').reduce((v,p)=>v?.[p],r)??'').toLocaleLowerCase().includes(q)))},
 count(){return this.filtered.length},part(){return this.filtered.slice((this.page-1)*8,this.page*8)}},
 watch:{q(){this.page=1},choice(){this.page=1},count(n){this.page=Math.min(this.page,Math.ceil(n/8)||1)}},
 
}
</script>
<template>
<section class="wb-list"><div class="wb-filters"><label>关键词 <input type="search" v-model="q" :placeholder="hint||'搜索记录'"></label><label v-if="facet">{{facetLabel}} <select v-model="choice"><option value="">全部</option><option v-for="v in choices" :key="v" :value="v">{{valueLabel(v)}}</option></select></label><el-pagination v-if="count>8" v-model:current-page="page" :page-size="8" :total="count" layout="prev,pager,next" :pager-count="5"></el-pagination></div><el-skeleton v-if="loading&&!rows.length" :rows="3" animated></el-skeleton><template v-else-if="part.length"><slot :items="part"></slot></template><el-empty v-else description="暂无匹配记录" :image-size="56"><button v-if="q||choice" @click="q='';choice=''">清除筛选</button></el-empty></section>
</template>
