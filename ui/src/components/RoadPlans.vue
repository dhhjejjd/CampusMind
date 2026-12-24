<script setup lang="ts">
import { computed, ref, shallowRef } from 'vue'
import { useRouter } from 'vue-router'
import { useCampus } from '../services/store'
import { walk, type Geo } from '../services/geo'
import JourneyChoices from './JourneyChoices.vue'
import type { Stop } from '../services/journey'
const props = defineProps<{ now: number; day: number | null }>()
const s = useCampus(),
  router = useRouter(),
  geo = shallowRef<Geo>(),
  failed = ref(false),
  active = ref(false)
const cache = new Map<string, number | undefined>()
async function init() {
  if (geo.value || active.value) return
  active.value = true
  failed.value = false
  try {
    const r = await fetch('/assets/campus-geo.json')
    if (!r.ok) throw Error()
    const g = await r.json()
    if (!g.roads?.length || !g.pois?.length) throw Error()
    geo.value = g
  } catch {
    failed.value = true
  } finally {
    active.value = false
  }
}
function distance(a: string, b: string) {
  if (!geo.value) return
  const key = JSON.stringify([a, b])
  if (!cache.has(key)) {
    const g = geo.value,
      path = walk(g, a, b, false)
    cache.set(
      key,
      path
        ? path.meters +
            g.pois.find((p) => p.name === a)!.gap +
            g.pois.find((p) => p.name === b)!.gap
        : undefined,
    )
  }
  return cache.get(key)
}
const stops = computed<Stop[]>(() => {
  const start =
    (Math.floor((props.now + 28800) / 86400) + (props.day ?? 0)) * 86400 - 28800
  const end = start + (props.day === null ? 7 : 1) * 86400
  const rows: Stop[] = []
  for (const e of s.events) {
    if (
      e.phase !== 'live' ||
      e.ends <= props.now ||
      e.starts >= end ||
      e.ends <= start
    )
      continue
    const ticket = s.tickets.find((x) => x.event_id === e.id)
    const fixed =
      !!ticket &&
      (['booked', 'in'].includes(ticket.state) ||
        (ticket.state === 'offered' && ticket.expires > props.now))
    if (
      !fixed &&
      (ticket || Number(e.public_catalog) === 0 || e.starts <= props.now)
    )
      continue
    const blocked = fixed
      ? ''
      : props.now < Number(e.register_at || 0)
        ? '报名尚未开放'
        : props.now >= e.deadline
          ? '报名已截止'
          : e.capacity <= e.booked + Number(e.offered || 0)
            ? '当前无余位'
            : ''
    rows.push({ ...e, fixed, blocked })
  }
  return rows
})
</script>
<template>
  <details @toggle="($event.target as HTMLDetailsElement).open && init()">
    <summary>比较步行方案 · 试验功能</summary>
    <p>
      按已报名及有效预留安排相邻场次。采用 OpenStreetMap
      参考路网，含两端接驳估计，未核实实际入口。无独立锚点的地点不做跨馆衔接。资格以报名页为准。
    </p>
    <JourneyChoices
      v-if="geo"
      :items="stops"
      :distance="distance"
      :locations="[]"
      @detail="(id) => router.push('/events?id=' + id)"
    />
    <button v-else-if="failed" @click="init">路网加载失败，重试</button>
    <p v-else>正在加载步行路网…</p>
  </details>
</template>
