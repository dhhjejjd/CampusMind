<script setup lang="ts">
import { ref, onMounted, onBeforeUnmount, watch, onActivated } from 'vue'
import * as echarts from 'echarts/core'
import { LineChart, PieChart, ScatterChart, GraphChart } from 'echarts/charts'
import {
  GridComponent,
  TooltipComponent,
  LegendComponent,
} from 'echarts/components'
import { CanvasRenderer } from 'echarts/renderers'
echarts.use([
  LineChart,
  PieChart,
  ScatterChart,
  GraphChart,
  GridComponent,
  TooltipComponent,
  LegendComponent,
  CanvasRenderer,
])
const p = defineProps<{ option: any }>(),
  emit = defineEmits<{ select: [any] }>(),
  el = ref<HTMLDivElement>()
let chart: echarts.ECharts | undefined, observer: ResizeObserver
onMounted(() => {
  chart = echarts.init(el.value)
  chart.on('click', (e) => emit('select', e))
  observer = new ResizeObserver(() => chart?.resize())
  observer.observe(el.value!)
  chart.setOption(p.option)
})
watch(
  () => p.option,
  (o) => chart?.setOption(o, true),
)
onActivated(() => chart?.resize())
onBeforeUnmount(() => {
  observer?.disconnect()
  chart?.dispose()
})
</script>
<template><div ref="el" class="chart" /></template>
