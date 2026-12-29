<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { deviceKey, exercises, isConcept, readReview, shanghaiDay, type Review } from './practice'

const props=defineProps<{owner:string;concept?:string}>()
const saved=ref<Review>(), today=ref(shanghaiDay(Date.now()))
const question=computed(()=>saved.value&&today.value>saved.value.day ? exercises[saved.value.concept] : undefined)
const selected=computed(()=>isConcept(props.concept)?exercises[props.concept]:undefined)
const picked=ref<number>(), note=ref(''), ready=ref(false)
let key='', generation=0, timer:number|undefined

function refresh(){
  if(!key)return
  try{
    today.value=shanghaiDay(Date.now())
    const next=readReview(key,Date.now())
    if(next?.concept!==saved.value?.concept || next?.day!==saved.value?.day) picked.value=undefined
    saved.value=next
    ready.value=true
  }catch{
    ready.value=false
    saved.value=undefined
    note.value='暂时无法读取本机复习。仍可直接练习。'
  }
}

watch(()=>props.owner,async owner=>{
  const active=++generation
  key=''
  saved.value=picked.value=undefined
  note.value=''
  ready.value=false
  if(!owner)return
  try{
    const id=await deviceKey(owner)
    if(active!==generation)return
    key=id
    refresh()
  }catch{
    if(active===generation) note.value='当前浏览器无法保存复习。仍可直接练习。'
  }
},{immediate:true})

function save(){
  if(!isConcept(props.concept)||!key||!ready.value)return
  refresh()
  if(saved.value||!ready.value)return
  try{
    localStorage.setItem(key,JSON.stringify({concept:props.concept,day:today.value}))
    note.value=''
    refresh()
  }catch{
    note.value='未能保存，请检查浏览器存储设置。'
  }
}
function clear(){
  try{
    localStorage.removeItem(key)
    saved.value=picked.value=undefined
    note.value='已删除这条复习记录。'
  }catch{note.value='删除未成功，请检查浏览器存储设置。'}
}
function answer(i:number){
  const current=question.value
  refresh()
  if(current&&current===question.value&&picked.value===undefined)picked.value=i
}
function changed(event:StorageEvent){
  if(event.key===key||event.key===null){note.value='';refresh()}
}
onMounted(()=>{
  window.addEventListener('storage',changed)
  document.addEventListener('visibilitychange',refresh)
  timer=window.setInterval(refresh,60000)
})
onBeforeUnmount(()=>{
  generation++
  window.clearInterval(timer)
  window.removeEventListener('storage',changed)
  document.removeEventListener('visibilitychange',refresh)
})
</script>
<template>
  <section v-if="owner&&(saved||selected||note)" class="practice-review" aria-label="隔日复习">
    <template v-if="saved">
      <strong>{{question?'换题复测':'明日复习'}} · {{exercises[saved.concept].label}}</strong>
      <p v-if="!question">明天按北京时间回到这里，试试另一道题。一次只保留一项。</p>
      <template v-else>
        <p>{{question.question}}</p>
        <button v-for="(option,i) in question.options" :key="i" :disabled="picked!==undefined"
          :aria-pressed="picked===i" @click="answer(i)">{{option}}</button>
        <p v-if="picked!==undefined" role="status">
          <b>{{picked===question.correct?'这次答对了':'再想想'}}。</b>{{question.why}} 本次答案不保存。
        </p>
      </template>
      <button @click="clear">撤回并删除本机复习</button>
    </template>
    <template v-else-if="selected&&ready">
      <strong>明天再练一次「{{selected.label}}」？</strong>
      <p>只在本浏览器保存知识点和日期，退出后仍保留。次日起可练 7 天，过期下次读取时删除。不上传，共用设备请勿保存。</p>
      <button @click="save">同意在本机保留并换题复习</button>
    </template>
    <p v-if="note" role="status">{{note}}</p>
  </section>
</template>
<style scoped>
.practice-review{margin:14px 0;padding:14px;border:1px solid var(--line);border-radius:12px;overflow-wrap:anywhere}
.practice-review p{margin:6px 0;color:var(--ink);font-size:14px;line-height:1.6}
.practice-review button{min-height:44px;background:var(--surface);border:1px solid var(--line);border-radius:10px;margin:4px 0;width:100%;padding:8px;color:var(--ink);font:inherit;cursor:pointer}
.practice-review button[aria-pressed=true]{border-color:var(--el-color-primary);font-weight:bold}
</style>
