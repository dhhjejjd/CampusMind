<script setup lang="ts">
import { displayCopy } from "./campusProfile"
import { computed, ref, watch, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { FullScreen, Back, Connection } from '@element-plus/icons-vue'
import Chart from './Chart.vue'
import CampusMap from './CampusMap.vue'
import { useWebSocket } from './useWebSocket'
import { token } from './http'
import type { EventRow } from './store'
import { campusLabel } from './campusProfile'
const clock=new Intl.DateTimeFormat('zh-CN',{timeZone:'Asia/Shanghai',hourCycle:'h23',hour:'2-digit',minute:'2-digit',second:'2-digit'})
const router = useRouter(),
  data = ref<any>({ events: [], entries: [], trend: [], recent: [] }),
  focus = ref(String(router.currentRoute.value.query.venue||'').slice(0,64)),
  venueQuery = computed(()=>String(router.currentRoute.value.query.venue||'').slice(0,64))
watch(venueQuery,v=>{focus.value=v})
function locate(v:string){
  focus.value=v
  router.replace({query:{...router.currentRoute.value.query,venue:v||undefined}})
}
const mapPanel=ref<HTMLElement>()
onMounted(()=>{
 if(focus.value) mapPanel.value?.scrollIntoView({block:'start'})
})
const { status, last, freshness } = useWebSocket(async (signal) => {
  const r = await fetch('/api/board', { cache: 'no-store', signal })
  if (!r.ok) throw Error()
  const b = await r.json()
  // A dual-node deployment can return a snapshot a few milliseconds behind
  // the previous response. Reject only materially stale data, otherwise a
  // healthy node would keep the screen in the error state after recovery.
  if(!Number.isFinite(b.updated)||!Array.isArray(b.events)||b.updated + 120000 < data.value.updated)throw Error('快照无效或已过期')
  data.value=b
})
const visible = computed<EventRow[]>(() =>
    data.value.events.filter(
      (e: EventRow) => !focus.value || e.place === focus.value,
    ),
  ),
  total = (k: keyof EventRow) =>
    visible.value.reduce((a, e) => a + Number(e[k] || 0), 0)
const rank = computed(() =>
  Object.entries(
    (data.value.events as EventRow[]).reduce(
      (a, e) => {
        a[e.place] = (a[e.place] || 0) + Number(e.booked)
        return a
      },
      {} as Record<string, number>,
    ),
  )
    .filter(([,count])=>count>0)
    .sort((a, b) => b[1] - a[1])
    .slice(0, 7),
)
const buckets = computed(() => {
  if (!data.value.updated) return []
  const end = Math.floor(data.value.updated / 300000) * 300
  const m = new Map(
    (data.value.trend||[]).map((t: any) => [Number(t.bucket), Number(t.n)]),
  )
  return Array.from({ length: 12 }, (_, i) => {
    const bucket = end - (11 - i) * 300
    return { bucket, n: Number(m.get(bucket) || 0) }
  })
})
const trend = computed(() => ({
  grid: { left: 32, right: 15, top: 18, bottom: 25 },
  tooltip: { trigger: 'axis' },
  xAxis: {
    type: 'category',
    data: buckets.value.map((t: any) =>
      new Date(t.bucket * 1000).toLocaleTimeString('zh-CN', {
        timeZone:'Asia/Shanghai',hourCycle:'h23',hour: '2-digit',
        minute: '2-digit',
      }),
    ),
    axisLabel: { color: '#93b1c3' },
  },
  yAxis: {
    type: 'value',
    minInterval: 1,
    axisLabel: { color: '#93b1c3' },
    splitLine: { lineStyle: { color: '#24455a' } },
  },
  series: [
    {
      type: 'line',
      smooth: true,
      areaStyle: { color: '#344d95' },
      lineStyle: { color: '#82afff' },
      data: buckets.value.map((x: any) => x.n),
    },
  ],
}))
const donut = computed(() => ({
  tooltip: { trigger: 'item' },
  legend: { bottom: 0, textStyle: { color: '#bcdae3' } },
  color: ['#83aaff', '#777bdb', '#e9af66'],
  series: [
    {
      type: 'pie',stillShowZeroSum:false,
      radius: ['45%', '72%'],
      center: ['50%', '42%'],
      label: { show: false },
      data: [
        { name: '已签到', value: total('arrived') },
        {
          name: '已确认未签到',
          value: Math.max(0, total('booked') - total('arrived')),
        },
        { name: '候补', value: total('waiting') },
      ],
    },
  ],
}))
const recent = computed(
  () =>
    data.value.recent?.filter(
      (x: any) => !focus.value || x.place === focus.value,
    ) || [],
)
function select(v: string) {
  locate(focus.value===v?'':v)
}
async function toggleFull() {
  if (document.fullscreenElement) await document.exitFullscreen()
  else await document.documentElement.requestFullscreen()
}
</script>
<template>
  <div class="screen">
    <header>
      <button @click="router.push(token() ? '/home' : '/login')">
        <Back /> 返回
      </button>
      <div>
        <small>知行校园</small>
        <h1>{{ campusLabel() }} · 活动概览</h1>
      </div>
      <button aria-label="切换全屏" @click="toggleFull"><FullScreen /></button>
    </header>
    <div class="screenstatus">
      <span v-if="freshness!=='数据正常'" role="alert">{{ freshness }} · </span><Connection /> {{ status }} ·
      {{
        last ? '最近同步 ' + clock.format(last) : '等待数据'
      }}
      <button v-if="focus" @click="select(focus)">{{ focus }} ×</button>
    </div>
    <div class="skpis">
      <article
        v-for="m in [
          { n: '活动场次', v: visible.length },
          { n: '确认报名', v: total('booked') },
          { n: '累计签到人数', v: total('arrived') },
          { n: '候补人数', v: total('waiting') },
        ]"
        :key="m.n"
      >
        <small>{{ m.n }}</small
        ><strong :key="m.v">{{ last ? m.v : '—' }}</strong>
      </article>
    </div>
    <div class="screenbody">
      <section class="darkpanel">
        <h2>全校场馆报名人数</h2>
        <button type="button" :aria-pressed="focus===place"
          v-for="([place, v], i) in rank"
          :key="place"
          class="rank"
          @click="select(place)"
        >
          <small>{{ i + 1 }}</small
          ><span
            >{{ place
            }}<i
              :style="{ width: (v / (rank[0]?.[1] || 1)) * 100 + '%' }" /></span
          ><b>{{ v }}</b>
        </button>
        <p v-if="!rank.length">{{last?'暂无报名数据':'等待报名数据'}}</p>
        <h3 class="tw-list-heading">{{focus?"本场馆活动":"按活动找场馆"}}</h3>
        <div class="tw-locations"><button v-for="e in visible" :key="e.id" @click="focus===e.place?router.push('/events?id='+e.id):select(e.place)">
          <b>{{ displayCopy(e.title) }}</b><small>{{ displayCopy(e.place) }}</small></button></div>
      </section>
      <section ref="mapPanel" class="darkpanel map">
        <h2>{{ focus || "校园活动分布" }}</h2>
        <CampusMap :events="data.events" :focus="focus" @select="locate" @open="router.push('/events?id='+$event)" />
      </section>
      <section class="darkpanel">
        <h2>参与状态占比</h2>
        <Chart v-if="total('booked')||total('arrived')||total('waiting')" :option="donut" />
        <p v-else class="void ring">{{last?'暂无参与数据':'等待参与数据'}}</p>
      </section>
      <section class="darkpanel trend">
        <h2>全校签到趋势 <small>近一小时 · 每五分钟</small></h2>
        <Chart v-if="buckets.some(b=>b.n>0)" :option="trend" />
        <p v-else class="void">{{last?'近一小时暂无签到记录':'等待签到数据'}}</p>
      </section>
      <section class="darkpanel stream">
        <h2>最新签到</h2>
        <div class="feed">
          <p v-for="x in recent" :key="x.place + x.at_time">
            <time>{{ clock.format(x.at_time * 1000) }}</time
            ><b>{{ x.place }}</b> {{ x.n }} 人签到
          </p>
          <p v-if="!recent.length">{{last?'暂无签到记录':'等待签到数据'}}</p>
        </div>
      </section>
    </div>
  </div>
</template>

<style scoped>
.void{min-height:145px;display:grid;place-items:center;position:relative;color:#c8d8ef;font-size:14px}
.ring:before{content:'';position:absolute;border:1px dashed #587095;border-radius:50%;width:136px;height:136px}
.screen .map :deep(.geoview:not(.illustrated) svg.space){background:#101d36}
.screen .map :deep(.geoview:not(.illustrated) path[fill="#cbdcc7"]){fill:#223858;stroke:#506994}
.screen .map :deep(.geoview:not(.illustrated) path[fill="#93c6a8"]){fill:#28515b}
.screen .map :deep(.geoview:not(.illustrated) path[stroke="#fffdf3"]){stroke:#607697}
.screen .map :deep(.geoview:not(.illustrated) .footprint){stroke:#7588ab;fill:#485f86}
.screen .map :deep(.geoview .footprint[fill="#e68743"]){fill:#e68743!important}
.screen .map :deep(.geoview polyline){stroke:#89c7ff}
.screen .map :deep(.geoview .plate){stroke:#98b6ed;stroke-width:1}
.screen .map :deep(.geoview .place-note){background:#243552;color:#ecf2fb}
</style>
