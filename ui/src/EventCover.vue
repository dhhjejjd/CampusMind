<script setup lang="ts">
import {sessionHeaders} from './http'
import {useCampus} from './store'
import {computed,ref,watch} from 'vue'
import {topic} from './places'
import first from './activities.webp'
import second from './scenes.webp'
const props=defineProps<{id:number;version?:string;wide?:boolean}>()
const s=useCampus()
const title=computed(()=>s.events.find(e=>e.id===props.id)?.title||'')
const idx=computed(()=>topic(title.value))
const pitch=computed(()=>/足球/.test(title.value))
const pool=computed(()=>/游泳|泳池/.test(title.value))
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
<svg v-else-if="pitch||pool" class="event-cover" :class="{wide}" aria-hidden="true" viewBox="0 0 450 200" preserveAspectRatio="xMidYMid slice">
 <rect width="450" height="200" :fill="pitch?'#247858':'#087caa'"/>
 <g v-if="pitch">
  <path v-for="x in 5" :key="x" :d="'M'+(x*88-70)+' 0v200'" stroke="#309164" stroke-width="44"/>
  <g fill="none" stroke="#fff" opacity=".84" stroke-width="3">
   <path d="M225 0v200M0 26h64v148H0M450 26h-64v148h64"/><circle cx="225" cy="100" r="56"/>
  </g>
  <circle cx="225" cy="100" r="6" fill="white"/>
  <g transform="translate(299 124) rotate(-21)">
   <circle cy="6" r="33" fill="#133849" opacity=".45"/><circle r="32" fill="#fff"/>
   <path d="M0-14 14-4 9 12H-9L-14-4ZM-13-29Q0-35 13-29L0-23ZM30-12Q35 3 29 14L23 1ZM18 26Q6 34-5 31L5 25ZM-17 27Q-30 18-30 9L-19 15ZM-31-8Q-29-21-18-26L-20-14Z" fill="#163247"/>
  </g>
 </g>
 <g v-else transform="rotate(-18 225 100)">
  <path v-for="i in 7" :key="i" :d="'M-55 '+(i*60-135)+'h560'" stroke="#53c7da" stroke-width="45"/>
  <path v-for="i in 7" :key="'l'+i" :d="'M-55 '+(i*60-105)+'h560'" stroke="#fff4c2" stroke-width="6" stroke-dasharray="15 4"/>
  <path v-for="i in 6" :key="'w'+i" :d="'M'+(i*65-35)+' '+(i%2?16:92)+'q8 -9 16 0t16 0t16 0'" fill="none" stroke="white" stroke-width="4"/>
  <circle cx="310" cy="105" r="29" stroke="#fafafa" stroke-width="15" fill="none"/><circle cx="310" cy="105" r="29" stroke="#fa774c" stroke-width="16" stroke-dasharray="22.78 22.78" fill="none"/>
 </g>
</svg>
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
