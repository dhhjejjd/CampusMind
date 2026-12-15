<script>
export default {

 props:['title'],emits:['open','close'],
 methods:{show(){this.$refs.box.showModal();this.$emit('open')}},
 
}
</script>
<template>
<div class="wb-dialog-entry"><button type="button" @click="show">{{title}}</button><dialog ref="box" class="wb-dialog" :aria-label="title" @close="$emit('close')"><header><h2>{{title}}</h2><button type="button" aria-label="关闭窗口" @click="$refs.box.close()">关闭</button></header><slot></slot></dialog></div>
</template>
