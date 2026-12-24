<script setup lang="ts">
import { computed, ref, onActivated, watch } from 'vue'
import { http } from '../services/http'
const rows = ref<any[]>([]),
  loading = ref(true),
  action = ref(''),
  outcome = ref(''),
  page = ref(1),
  hasMore = ref(false),
  err = ref(false)
async function load(more = false) {
  if (more && !rows.value.length) return
  loading.value = true
  try {
    const r = await http.get('/api/auth/audit', {
      params: {
        action: action.value || undefined,
        before: more ? rows.value.at(-1).seq : undefined,
      },
    })
    rows.value = more ? [...rows.value, ...r.data] : r.data
    hasMore.value = r.data.length === 100
    err.value = false
  } catch {
    err.value = true
  } finally {
    loading.value = false
  }
}
const list = computed(() =>
  rows.value.filter((x) => !outcome.value || x.result === outcome.value),
)
const intercepts = computed(() => list.value.filter((x) => /agent|prompt|contract|越权|注入|冲突|参数/.test(String(x.action) + ' ' + String(x.summary))))
const replay = ref(false)
watch(outcome, () => (page.value = 1))
onActivated(() => load())
</script>
<template>
  <div class="pagetitle"><h1>权限审计</h1></div>
  <section class="panel">
    <div class="filters">
      <el-input v-model="action" clearable placeholder="操作名称" @keyup.enter="page = 1; load()" />
      <el-select v-model="outcome" clearable placeholder="全部结果"><el-option label="成功" value="ok" /><el-option label="拒绝" value="denied" /></el-select>
      <el-button @click="page = 1; load()">查询</el-button>
    </div>
    <el-skeleton v-if="loading" :rows="6" animated />
    <el-empty v-else-if="err" description="无法读取审计记录" />
    <template v-else>
      <div class="audit-tools">
        <el-button size="small" :type="!replay ? 'primary' : 'default'" @click="replay=false;page=1">全部记录</el-button>
        <el-button size="small" :type="replay ? 'warning' : 'default'" @click="replay=true;page=1">Agent 拦截回放（{{ intercepts.length }}）</el-button>
        <span>仅展示服务端已落库的真实拦截</span>
      </div>
      <el-table :data="(replay ? intercepts : list).slice((page - 1) * 10, page * 10)">
        <el-table-column label="发生时间" min-width="150"><template #default="{ row }">{{ new Date(row.at_time * 1000).toLocaleString('zh-CN', { hour12: false }) }}</template></el-table-column>
        <el-table-column prop="actor" label="操作者" />
        <el-table-column prop="action" label="工具 / 操作" />
        <el-table-column prop="result" label="结果" />
        <el-table-column prop="summary" label="摘要" min-width="180" />
        <el-table-column v-if="replay" label="契约判定" min-width="210"><template #default="{row}"><b>{{ row.action }}</b><br><small>{{ row.summary || '未提供摘要' }}</small></template></el-table-column>
        <template #empty><el-empty description="没有匹配的审计记录" /></template>
      </el-table>
      <el-pagination v-model:current-page="page" :total="(replay ? intercepts : list).length" layout="total,prev,pager,next" />
      <el-button v-if="hasMore && !replay" @click="load(true)">载入更早记录</el-button>
    </template>
  </section>
</template><style scoped>
.audit-tools{display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin:0 0 12px}.audit-tools span{font-size:12px;color:var(--el-text-color-secondary)}
</style>
