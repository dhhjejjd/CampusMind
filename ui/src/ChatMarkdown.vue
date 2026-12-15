<script setup lang="ts">
import {computed} from 'vue'
import MarkdownIt from 'markdown-it'
import DOMPurify from 'dompurify'
const props=defineProps<{text:string}>()
const md=new MarkdownIt({html:false,breaks:true,linkify:false}).disable(['image','link','autolink'])
const html=computed(()=>DOMPurify.sanitize(md.render(props.text||''),{
 ALLOWED_TAGS:['h1','h2','h3','h4','h5','h6','p','ul','ol','li','strong','em','s','blockquote','pre','code','hr','br','table','thead','tbody','tr','td','th'],
 ALLOWED_ATTR:['start'],ALLOW_DATA_ATTR:false
}))
</script>
<template><div class="reply prose-chat" v-html="html"></div></template>
<style scoped>
.reply.prose-chat{max-width:min(100%,78ch);min-width:0;line-height:1.8;white-space:normal;overflow-wrap:anywhere;overflow-x:auto}
.prose-chat :deep(:is(h1,h2,h3,h4,h5,h6)){font-size:1.1em;line-height:1.45;margin:1.15em 0 .45em}
.prose-chat :deep(p){margin:.5em 0}
.prose-chat :deep(:first-child){margin-top:0}
.prose-chat :deep(:is(ol,ul)){padding-inline-start:1.5em}
.prose-chat :deep(blockquote){border-left:3px solid var(--el-color-primary);margin:.8em 0;padding:0 1em;color:var(--muted)}
.prose-chat :deep(pre){background:#182238;color:#f3f6fe;border-radius:12px;padding:16px;overflow:auto;white-space:pre;line-height:1.55}
.prose-chat :deep(code){font-family:Consolas,monospace;font-size:.93em}
.prose-chat :deep(:not(pre)>code){background:var(--el-fill-color);padding:2px 5px;border-radius:4px}
.prose-chat :deep(table){display:block;overflow:auto;width:100%;border-collapse:collapse;margin:12px 0}
.prose-chat :deep(:is(th,td)){padding:8px 14px;border:1px solid var(--line);text-align:left;min-width:6em}
.prose-chat :deep(th){background:var(--el-fill-color-light)}
</style>
