<script setup lang="ts">
import {sessionHeaders} from './http'
import {useCampus} from './store'
import {computed,ref,watch} from 'vue'
import {topic} from './places'
import first from './activities.webp'
import second from './scenes.webp'
const props=defineProps<{id:number;version?:string;wide?:boolean}>()
const s=useCampus()
const idx=computed(()=>topic(s.events.find(e=>e.id===props.id)?.title||''))
const demoHashes=new Set(["0142db318533008fe0c762267bf2c2885313d8fad069a1508265b0c47f7db838", "b83a0e2466f98434f0b64e254da34b62c39af904f85075aad2c9e11bd953b549", "a5a404e6b4cfcb6cf1681a2ef8f3de0ca13670ee4ff7455146bd157ea5d68197", "8838e3faaf53b2a2f3b6efc81fc7199f91fc3fc3a31c58e5a3b2a908a7bc94fe", "6a50d5f74279a8880bb29cc0da15f9cd763d620bbc3e3e3d1ffdcfda73ff3d0a", "278a078f016be25f7b1c02eb70adc22837c763dbd9cf65605b0996b3619b5858"])
async function isSeed(data:Blob){
 if(!crypto.subtle)return false
 const bytes=await crypto.subtle.digest('SHA-256',await data.arrayBuffer())
 return demoHashes.has([...new Uint8Array(bytes)].map(n=>n.toString(16).padStart(2,'0')).join(''))
}
const src = ref('')
watch(
  () => [props.id, props.version],
  async (_, __, cleanup) => {
    src.value = ''
    if (!props.version) return
    const id = props.id,
      controller = new AbortController()
    let url = ''
    cleanup(() => {
      controller.abort()
      if (url) URL.revokeObjectURL(url)
    })
    try {
      const r = await fetch('/compat/event-desk?op=image&id=' + id, {
        headers: await sessionHeaders(),
        signal: controller.signal,
        cache: 'no-store',
      })
      if (!r.ok || !r.headers.get('Content-Type')?.startsWith('image/')) return
      const data = await r.blob()
      if(s.events.find(e=>e.id===id)?.title.endsWith(' · 演示')&&await isSeed(data))return
      if (!controller.signal.aborted)
        src.value = url = URL.createObjectURL(data)
    } catch {
      /* Keep title and schedule available even when offline. */
    }
  },
  { immediate: true },
)
</script>
<template>
  <img
    v-if="src"
    :src="src"
    alt=""
    class="event-cover"
    :class="{ wide }"
    @error="src = ''"
  />
<span v-else class="event-cover print-cover" :class="{wide}" aria-hidden="true">
 <img :src="idx<6?first:second" alt="" decoding="async" loading="lazy" :style="{left:idx%2?'-101%':'-1%',top:-(Math.floor(idx%6/2)*101+1)+'%'}"/>
 </span>
</template>
<style scoped>
.event-cover {
  display: block;
  width: 110px;
  aspect-ratio: 2.08;
  object-fit: cover;
  border-radius: 7px;
  flex: none;
}
.event-cover.wide {
  width: 100%;
  max-height: 245px;
  object-fit: contain;
  margin: 0 auto 14px;
  background: var(--el-fill-color-light);
}
@media (max-width: 650px) {
  .event-cover:not(.wide) {
    width: 80px;
  }
}
.event-cover.print-cover{position:relative;overflow:hidden;aspect-ratio:2.25;isolation:isolate}
.print-cover img{position:absolute;width:202%;height:303%;max-width:none;max-height:none;pointer-events:none}
</style>
