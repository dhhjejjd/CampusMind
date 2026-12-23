<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { journeys, type Stop, type Distance } from '../services/journey'
const p = defineProps<{
  items: Stop[]
  distance: Distance
  locations: string[]
  demo?: boolean
}>()
defineEmits<{ detail: [number] }>()
const gap = ref(5),
  locks = ref<number[]>([]),
  skip = ref<number[]>([]),
  index = ref(0),
  interest = ref('')
const inputs = computed(() =>
  p.items.map((e) =>
    e.fixed
      ? e
      : {
          ...e,
          points:
            1 + (interest.value && e.title.includes(interest.value) ? 3 : 0),
          blocked: e.blocked || (skip.value.includes(e.id) ? '已排除' : ''),
        },
  ),
)
const options = computed(() =>
  journeys(inputs.value, p.distance, 60 * gap.value, locks.value),
)
watch(options, () => (index.value = 0))
const best = computed(
  () => options.value.routes[index.value] ?? options.value.routes[0],
)
function flip(ids: number[], id: number) {
  return ids.includes(id) ? ids.filter((v) => v !== id) : [...ids, id]
}
const fmt = (n: number) =>
  new Date(n * 1000).toLocaleString('zh-CN', {
    timeZone: 'Asia/Shanghai',
    month: 'numeric',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
  })
const legs = computed(() =>
  best.value?.rows.map((e, i, all) => {
    const next = all[i + 1]
    if (!next) return ''
    const m = e.place === next.place ? 0 : p.distance(e.place, next.place)!
    return (
      '步行约 ' +
      Math.ceil(m / 72) +
      ' 分钟 · 扣除缓冲后余 ' +
      Math.floor((next.starts - e.ends - Math.ceil(m / 1.2)) / 60 - gap.value) +
      ' 分钟'
    )
  }),
)
const explain = ref(false)
const excluded = computed(() =>
  inputs.value.filter(
    (e) => !e.fixed && !best.value?.rows.some((r) => r.id === e.id),
  ),
)
function why(e: Stop) {
  if (e.blocked) return e.blocked
  if (inputs.value.length > 40)
    return options.value.reasons.get(e.id) || '未入选，可尝试锁定'
  const r = journeys(inputs.value, p.distance, 60 * gap.value, [
    ...locks.value,
    e.id,
  ])
  return r.routes.length ? '另有可行组合，按偏好与步行时间排序' : r.error
}
function reset() {
  locks.value = []
  skip.value = []
}
</script>
<template>
  <section class="journey">
    <div class="parameters">
      <label
        >优先主题<input
          v-model.trim="interest"
          maxlength="24"
          placeholder="如：摄影"
      /></label>
      <label
        >每段缓冲<select v-model.number="gap">
          <option v-for="v in [0, 5, 10, 15, 30]" :key="v" :value="v">
            {{ v }} 分钟
          </option>
        </select></label
      >
      <button v-if="locks.length || skip.length" @click="reset">
        清空锁定与排除
      </button>
    </div>
    <p class="note">
      最多选三场。标题命中主题计 4 分，其余计 1 分。同分优先少走路。路程按 1.2
      米/秒估算，未计入从家出发的时间。
    </p>
    <div class="variants" v-if="best">
      <button
        v-for="(r, i) in options.routes"
        :key="i"
        :aria-pressed="best === r"
        @click="index = i"
      >
        <b>方案 {{ i + 1 }}</b
        ><span>{{ r.count }} 场 · {{ Math.ceil(r.walk / 60) }} 分钟步行</span>
      </button>
    </div>
    <p role="status" v-if="options.error">{{ options.error }}</p>
    <template v-if="best">
      <div class="line" v-for="(e, i) in best.rows" :key="e.id">
        <div>
          <small
            >{{ fmt(e.starts) }} – {{ fmt(e.ends).slice(-5) }} ·
            {{ e.place }}</small
          >
          <h3>
            {{ e.title }}
            <small>{{
              e.fixed ? '必到' : e.points === 4 ? '兴趣匹配' : ''
            }}</small>
          </h3>
        </div>
        <div v-if="!e.fixed" class="actions">
          <button
            :aria-pressed="locks.includes(e.id)"
            @click="locks = flip(locks, e.id)"
          >
            {{ locks.includes(e.id) ? '解除锁定' : '锁定' }}
          </button>
          <button v-if="!locks.includes(e.id)" @click="skip = flip(skip, e.id)">
            换掉
          </button>
          <button v-if="!demo" @click="$emit('detail', e.id)">
            查看详情 →
          </button>
        </div>
        <small class="leg" v-if="legs?.[i]">{{ legs[i] }}</small>
      </div>
    </template>
    <details
      v-if="excluded.length"
      @toggle="explain = ($event.target as HTMLDetailsElement).open"
    >
      <summary>还有 {{ excluded.length }} 场未选</summary>
      <div class="row" v-for="e in explain ? excluded : []" :key="e.id">
        <b>{{ e.title }}</b> · {{ why(e) }}
        <button v-if="!e.blocked" @click="locks = flip(locks, e.id)">
          {{ locks.includes(e.id) ? '解除锁定' : '尝试锁定' }}
        </button>
      </div>
    </details>
  </section>
</template>
<style scoped>
.journey {
  line-height: 1.6;
  font-size: 15px;
  color: inherit;
  overflow-wrap: anywhere;
}
.parameters,
.actions,
.variants,
.line {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
  align-items: center;
}
.parameters label {
  flex: 1;
  min-width: 106px;
  font-size: 14px;
}
input,
select,
button {
  font: inherit;
  border: 1px solid #91897d88;
  background: transparent;
  border-radius: 9px;
  padding: 8px;
  color: inherit;
}
input,
select {
  display: block;
  width: 100%;
  box-sizing: border-box;
  margin-top: 5px;
}
button,
summary {
  cursor: pointer;
}
.variants button {
  display: grid;
  gap: 2px;
  flex: 1;
  text-align: left;
  min-width: 90px;
}
button:hover {
  border-color: #bd4b2b;
}
button[aria-pressed='true'] {
  background: #82321f;
  color: #fff;
  border-color: #82321f;
}
small,
.note,
.variants span {
  font-size: 13px;
  opacity: 0.88;
}
.line {
  justify-content: space-between;
  padding: 14px 0;
  border-bottom: 1px solid #978f812e;
}
h3 {
  font-size: 17px;
  margin: 1px 0;
}
.actions button {
  font-size: 14px;
}
.leg {
  width: 100%;
  border-left: 2px solid #ce6546;
  padding-left: 10px;
}
details {
  padding: 14px 0;
}
.row {
  padding: 8px 0;
}
</style>
