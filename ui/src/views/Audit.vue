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
watch(outcome, () => (page.value = 1))
onActivated(() => load())
</script>
<template>
  <div class="pagetitle"><h1>权限审计</h1></div>
  <section class="panel">
    <div class="filters">
      <el-input
        v-model="action"
        clearable
        placeholder="操作名称"
        @keyup.enter="
          page = 1; load()
        "
      /><el-select v-model="outcome" clearable placeholder="全部结果"
        ><el-option label="成功" value="ok" /><el-option
          label="拒绝"
          value="denied" /></el-select
      ><el-button
        @click="page = 1; load()"
        >查询</el-button
      >
    </div>
    <el-skeleton v-if="loading" :rows="6" animated /><el-empty
      v-else-if="err"
      description="无法读取审计记录"
    /><el-table v-else :data="list.slice((page - 1) * 10, page * 10)"
      ><el-table-column label="发生时间" min-width="150"
        ><template #default="{ row }">{{
          new Date(row.at_time * 1000).toLocaleString()
        }}</template></el-table-column
      ><el-table-column prop="actor" label="操作者" /><el-table-column
        prop="action"
        label="操作" /><el-table-column
        prop="result"
        label="结果" /><el-table-column
        prop="summary"
        label="摘要"
        min-width="160" /><template #empty
        ><el-empty description="没有匹配的审计记录" /></template></el-table
    ><el-pagination
      v-model:current-page="page"
      :total="list.length"
      layout="total,prev,pager,next"
    /><el-button v-if="hasMore" @click="load(true)">载入更早记录</el-button>
  </section>
</template>
