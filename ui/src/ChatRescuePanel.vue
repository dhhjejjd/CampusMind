<script setup lang="ts">
import { ref } from 'vue'
import { displayCopy } from './campusProfile'
import type { ActivityQuery } from './chatHelpers'

defineProps<{
  rescue: { question: string; answer: string; links: { id: number; title: string }[] }
  busy: boolean
  minutes: number
  tripPlan?: { count: number; notes: Map<number, string> }
  inspected?: { id: number; title: string; place: string; summary: string }
  recognized: string
  filter?: ActivityQuery
}>()

const emit = defineEmits<{
  arrangeList: [gap: number]
  checkListed: [index: number]
  openEvent: [id: number]
  previewEvent: [id: number]
  askQuick: [text: string]
  openAllEvents: []
  openWallet: []
}>()

const rootEl = ref<HTMLElement>()

defineExpose({ rootEl })
</script>

<template>
  <section ref="rootEl" class="rescue" role="status">
    <small>本次仅查询校园信息</small>
    <h3>{{ rescue.question }}</h3>
    <p>{{ rescue.answer }}</p>
    <div v-if="rescue.links.length" class="trip">
      <el-button :disabled="busy" @click="emit('arrangeList', minutes)">{{ tripPlan ? '重新核对' : '帮我排行程' }}</el-button>
      <template v-if="tripPlan">
        <b>建议新增 {{ tripPlan.count }} 场</b>
        <span>转场预留</span>
        <button
          v-for="m in [0, 10, 15, 20, 30, 60]"
          :key="m"
          type="button"
          class="gap-choice"
          :aria-pressed="m === minutes"
          :disabled="busy"
          @click="emit('arrangeList', m)"
        >{{ m }} 分钟</button>
        <small>只排当前列表，优先保留已确认活动，结合偏好推荐最多三场。未提交报名，资格以预览为准。</small>
      </template>
    </div>
    <div v-for="(e, i) in rescue.links" :key="e.id" class="result-row">
      <button @click="emit('openEvent', e.id)">
        {{ i + 1 }}. {{ displayCopy(e.title) }}&nbsp;→
        <span v-if="tripPlan" class="trip-note">{{ tripPlan.notes.get(e.id) || '已不可见，请重新查询' }}</span>
      </button>
      <button :disabled="busy" @click="emit('checkListed', i)">查余位</button>
    </div>
    <section v-if="inspected" class="selected-session">
      <small v-if="recognized">{{ recognized }}</small>
      <strong>{{ displayCopy(inspected.title) }} · {{ displayCopy(inspected.place) }}</strong>
      <p>{{ displayCopy(inspected.summary) }}</p>
      <el-button @click="emit('openEvent', inspected.id)">活动详情</el-button>
      <el-button type="primary" @click="emit('previewEvent', inspected.id)">报名预览</el-button>
      <small>预览不会提交报名</small>
    </section>
    <div v-if="filter && !busy && !rescue.answer.startsWith('我是')" class="refine">
      <button
        v-for="d in ['今天', '明天', '未来七天']"
        :key="d"
        :aria-pressed="filter.day === d"
        @click="emit('askQuick', d + '呢')"
      >{{ d }}</button>
      <button
        v-if="filter.day !== '行程'"
        :aria-pressed="filter.space"
        @click="emit('askQuick', filter.space ? '取消筛选' : '只看有余位')"
      >只看有余位</button>
    </div>
    <el-button @click="emit('openAllEvents')">浏览活动</el-button>
    <el-button @click="emit('openWallet')">我的票夹</el-button>
  </section>
</template>

<style scoped>
.rescue{padding:16px;margin:12px 0;background:var(--surface);border:1px solid var(--line);border-radius:16px;line-height:1.65;overflow-wrap:anywhere}
.rescue h3{font-size:16px;margin:8px 0}
.rescue button:not(.el-button){display:block;scroll-margin-block:90px;background:none;color:var(--el-color-primary);border:0;padding:8px 0;text-align:left;cursor:pointer}
.refine{display:flex;gap:6px;flex-wrap:wrap;margin:10px 0}
.refine button,.rescue .refine button:not(.el-button){border:1px solid var(--line);color:inherit;padding:7px 10px;background:var(--surface);border-radius:12px;font-size:13px;cursor:pointer}
.rescue .refine button[aria-pressed=true]:not(.el-button){background:#514983;color:white}
.trip{display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin:14px 0}
.trip button.gap-choice{padding:6px 12px;border:1px solid var(--line);border-radius:8px}
.trip button.gap-choice[aria-pressed=true]{color:white;background:#275ac1}
.trip small{width:100%}
.trip-note{display:block;font-weight:600;margin-top:5px;color:var(--el-color-primary)}
.result-row{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:12px;align-items:center;border-bottom:1px solid var(--line)}
.selected-session{padding:14px;margin:12px 0;background:var(--el-fill-color-light);border-radius:14px;scroll-margin-block:80px}
.selected-session small{display:block;margin-top:8px}
</style>
