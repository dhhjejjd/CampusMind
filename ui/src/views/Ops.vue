<script setup lang="ts">
import { computed, ref, onActivated, onDeactivated, watch } from 'vue'
import { http } from '../services/http'
const release=ref<{build:string,node:string,sha256:string,ui:string,cloud?:{provider:string,model:string,configured:boolean,lastSuccess:number}}>()
async function refreshRelease(){try{release.value=(await http.get('/release.jsp')).data}catch{release.value=undefined}}
onActivated(refreshRelease)
const nodes = ref<any[]>([]),
  loading = ref(true),
  error = ref(false),
  q = ref(''),
  level = ref(''),
  node = ref(''),
  page = ref(1),
  slow = ref(false)
let timer = 0,
  seq = 0
async function load() {
  const n = ++seq
  try {
    const r = await http.get('/api/v2/ops')
    if (n === seq) {
      nodes.value = r.data
      error.value = false
    }
  } catch {
    if (n === seq) error.value = true
  } finally {
    if (n === seq) loading.value = false
  }
}
onActivated(() => {
  load()
  timer = window.setInterval(load, 15000)
})
onDeactivated(() => {
  seq++
  clearInterval(timer)
})
const sum = (key: string) =>
    nodes.value.reduce((n, x) => n + (Number(x[key]) || 0), 0),
  pct = (n: number, d: number) => (d ? ((n * 100) / d).toFixed(1) + '%' : '—')
const logs = computed(() =>
  nodes.value
    .flatMap((n) => (n.logs || []).map((l: any) => ({ ...l, node: n.node })))
    .filter(
      (l) =>
        (!level.value || l.level === level.value) &&
        (!node.value || node.value === l.node) &&
        (!q.value || l.route.includes(q.value) || l.traceId.includes(q.value)),
    )
    .sort((a, b) => (slow.value ? b.costMs - a.costMs : b.time - a.time)),
)
const ranked = computed(() => {
  const groups = new Map<string, number[]>()
  for (const item of logs.value) {
    const times = groups.get(item.route) || []
    times.push(item.costMs)
    groups.set(item.route, times)
  }
  return [...groups]
    .map(([route, times]) => {
      times.sort((a, b) => a - b)
      return {
        route,
        count: times.length,
        p95: times[Math.ceil(times.length * 0.95) - 1],
        maximum: times.at(-1),
      }
    })
    .sort((a, b) => b.p95 - a.p95)
})
watch([q, node, level, slow], () => (page.value = 1))
</script>
<template>
  <div class="pagetitle">
    <h1>运维中心</h1><small v-if="release" :title="release.sha256">{{release.node}} · {{release.build}} · {{release.ui}} · WAR {{release.sha256?.slice(0,12) || '未记录'}}</small>
    <el-button @click="refreshRelease();load()">刷新指标</el-button>
  </div>
  <section class="panel" v-if="release?.cloud">
    <h2>云端对话 · {{release.cloud.provider}}</h2>
    <p>{{release.cloud.model}} · {{release.cloud.configured?'已配置':'未配置，基础查询可用'}}</p>
    <p>{{release.cloud.lastSuccess?'本节点最近生成成功 '+new Date(release.cloud.lastSuccess).toLocaleString('zh-CN'):'本节点暂无成功生成记录'}}。刷新指标不会调用付费模型。</p>
  </section>
  <el-alert
    v-if="error"
    title="无法连接运维数据源"
    type="warning"
  /><el-skeleton v-if="loading" :rows="6" animated /><template v-else
    ><div class="stats">
      <article>
        <div>
          <small>已标记查询 · 从库占比</small
          ><strong>{{
            pct(sum('replica'), sum('primary') + sum('replica'))
          }}</strong>
        </div>
      </article>
      <article>
        <div>
          <small>详情缓存命中率</small
          ><strong>{{ pct(sum('hit'), sum('hit') + sum('miss')) }}</strong>
        </div>
      </article>
      <article>
        <div>
          <small>MQ 待投递消息</small
          ><strong>{{
            nodes.length && nodes.every((x) => x.queue != null)
              ? sum('queue')
              : '—'
          }}</strong>
        </div>
      </article>
    </div>
    <section class="panel">
      <h2>节点请求分布</h2>
      <div v-for="n in nodes" :key="n.node" class="nodebar">
        <b>{{ n.node }}</b
        ><el-progress
          :percentage="
            sum('requests')
              ? Math.round((n.requests * 100) / sum('requests')) || 0
              : 0
          "
        /><small>{{ n.offline ? '不可达' : n.requests + ' 次请求' }}</small>
      </div>
    </section>
    <section class="panel">
      <h2>访问日志</h2>
      <p class="muted">每节点保留最近 250 条脱敏 HTTP 记录，耗时单位为毫秒。</p>
      <div class="filters">
        <el-input v-model="q" placeholder="接口或 traceId" /><el-select
          clearable
          v-model="level"
          placeholder="日志级别"
          ><el-option
            v-for="v in ['INFO', 'WARN', 'ERROR']"
            :key="v"
            :value="v" /></el-select
        ><el-select clearable v-model="node" placeholder="全部节点"
          ><el-option
            v-for="n in nodes"
            :key="n.node"
            :value="n.node" /></el-select
        ><el-switch v-model="slow" active-text="慢接口排行" />
      </div>
      <el-table v-if="slow" :data="ranked.slice((page - 1) * 10, page * 10)"
        ><el-table-column prop="route" label="接口" /><el-table-column
          prop="count"
          label="样本数" /><el-table-column
          prop="p95"
          label="P95 ms" /><el-table-column
          prop="maximum"
          label="最慢 ms" /><template #empty
          ><el-empty description="暂无耗时样本" /></template></el-table
      ><el-table v-else :data="logs.slice((page - 1) * 10, page * 10)"
        ><el-table-column prop="level" label="级别" /><el-table-column
          prop="node"
          label="节点" /><el-table-column
          prop="route"
          label="接口"
          min-width="165" /><el-table-column
          prop="status"
          label="HTTP" /><el-table-column
          prop="costMs"
          label="耗时 ms" /><el-table-column
          prop="traceId"
          label="traceId"
          min-width="180"
          show-overflow-tooltip /><template #empty
          ><el-empty description="暂无匹配日志" /></template></el-table
      ><el-pagination
        v-model:current-page="page"
        :total="slow ? ranked.length : logs.length"
        layout="total,prev,pager,next"
      /></section
  ></template>
</template>
