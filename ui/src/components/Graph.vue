<script setup lang="ts">
import { computed, ref, watch, onBeforeUnmount } from 'vue'
import { useCampus } from '../services/store'
import { http } from '../services/http'
import Chart from './Chart.vue'
const p = defineProps<{ scope: string; hits: string[]; question: string }>(),
  s = useCampus(),
  graph = ref<any>({ nodes: [], links: [] }),
  q = ref(''),
  sel = ref<any>(),
  drawer = ref(false),
  busy = ref(false),
  error = ref('')
let seq = 0
async function load() {
  const id = ++seq
  busy.value = true
  error.value = ''
  try {
    const r = await http.get('/api/ai/graph', {
      params: { scope: p.scope, mode: 'hybrid', q: p.question.slice(0,1200) },
    })
    if (id === seq) graph.value = r.data
  } catch {
    if (id === seq) error.value = '无法读取此知识域的图谱'
  } finally {
    if (id === seq) busy.value = false
  }
}
watch(
  () => [s.user, p.scope, p.question],
  () => {
    graph.value = { nodes: [], links: [] }
    q.value=""
    drawer.value=false
    sel.value=undefined
    load()
  },
  { immediate: true },
)
onBeforeUnmount(() => seq++)
const opt = computed(() => {
  const hitNodes=new Set(graph.value.links.filter((e:any)=>p.hits.includes(e.chunk)).flatMap((e:any)=>[e.source,e.target]))
  const nodes = graph.value.nodes.filter(
      (x: any) => !q.value || x.label.includes(q.value),
    ),
    ids = new Set(nodes.map((x: any) => x.id))
  return {
    tooltip: { show: false },
    series: [
      {
        type: 'graph',
        layout: 'force',
        roam: true,
        draggable: true,
        force: { repulsion: 230, edgeLength: 105 },
        label: { show: true, position: 'bottom', formatter: '{b}' },
        edgeSymbol: ['none', 'arrow'],
        edgeSymbolSize: 7,
        data: nodes.map((x: any) => ({
          ...x,
          name: x.label,
          symbolSize: hitNodes.has(x.id)?32:25,
          itemStyle: { color: hitNodes.has(x.id)?'#cf8019':'#337c91' },
        })),
        links: graph.value.links
          .filter((x: any) => ids.has(x.source) && ids.has(x.target))
          .map((x: any) => ({
            ...x,
            lineStyle: {
              width: p.hits.includes(x.chunk) ? 4 : 1,
              color: p.hits.includes(x.chunk) ? '#cf8019' : '#95aeb6',
            },
          })),
      },
    ],
  }
})
</script>
<template>
  <p v-if="graph.portable">这里展示资料和原文段落的对应关系。每份资料最多列出前 6 段，点击连线查看出处。</p>
  <el-collapse v-if="graph.communities?.length"><el-collapse-item title="社区摘要"><p v-for="(c,i) in graph.communities" :key="i">{{c.summary}} · {{c.doc}}</p></el-collapse-item></el-collapse>
  <div class="filters">
    <el-input v-model="q" placeholder="筛选实体" /><el-button @click="load"
      >刷新图谱</el-button
    >
  </div>
  <el-skeleton v-if="busy" :rows="4" animated /><el-empty
    v-else-if="!graph.nodes.length"
    :description="error || '当前知识域尚无实体关系'"
  /><Chart
    v-else
    class="graphchart"
    :option="opt"
    @select="
      (e) => {
        sel = e.data
        drawer = true
      }
    "
  /><small v-if="hits.length">强调线表示本次回答所引用片段中的关系。</small
  ><el-drawer v-model="drawer" title="图谱详情" append-to-body
    ><h2>{{ sel?.label }}</h2>
    <p v-if="sel?.document">来源文档　{{ sel.document }}</p>
    <p v-if="sel?.chunk">证据片段　{{ sel.chunk }}</p>
    <p
      v-for="l in graph.links.filter(
        (e: any) => e.source === sel?.id || e.target === sel?.id,
      )"
      :key="l.chunk + l.label"
    >
      {{ graph.nodes.find((n: any) => n.id === l.source)?.label }} →
      {{ l.label }} →
      {{ graph.nodes.find((n: any) => n.id === l.target)?.label }}
    </p></el-drawer
  >
</template>
