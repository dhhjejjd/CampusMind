<script setup lang="ts">
import { computed, ref } from 'vue'
import { ChevronDown, Download, ShieldCheck } from 'lucide-vue-next'
import type { BatchWorkflow, ParseMeta, Workflow } from './agentWorkflowTypes'
import {
  POLICY_SNAPSHOT_SHA256_PREFIX,
  buildTrustNodes,
  downloadAuditReport,
} from './trustAuditExport'

const props = defineProps<{
  batch?: BatchWorkflow
  current?: Workflow
  parseMeta?: ParseMeta
  now: number
  batchUnverified?: boolean
  busy?: boolean
}>()

const expanded = ref(false)
const exportNotice = ref('')

const nodes = computed(() =>
  buildTrustNodes({
    batch: props.batch,
    current: props.current,
    parseMeta: props.parseMeta,
    now: props.now,
    batchUnverified: props.batchUnverified,
  })
)
const revision = computed(() => props.batch?.revision ?? props.current?.revision ?? 1)

function handleExport(format: 'json' | 'md') {
  if (props.busy) return
  const result = downloadAuditReport(format, {
    batch: props.batch,
    current: props.current,
    parseMeta: props.parseMeta,
    now: props.now,
    batchUnverified: props.batchUnverified,
  })
  exportNotice.value = `已在本地生成脱敏审计单：${result.filename}`
}
</script>

<template>
  <section class="trust-timeline" aria-label="4 节点可解释信任时间线">
    <button
      type="button"
      class="trust-timeline-toggle"
      :aria-expanded="expanded"
      @click="expanded = !expanded"
    >
      <span class="trust-timeline-heading">
        <ShieldCheck :size="15" aria-hidden="true" />
        <b>4 节点信任时间线</b>
        <small>安全门 → 槽位核验 → 规章 {{ POLICY_SNAPSHOT_SHA256_PREFIX.slice(0, 8) }} → 人工确认 v{{ revision }}</small>
      </span>
      <ChevronDown :size="15" class="trust-chevron" aria-hidden="true" />
    </button>
    <div v-if="expanded" class="trust-timeline-body">
      <ol class="trust-node-list">
        <li v-for="node in nodes" :key="node.id" class="trust-node" :class="'trust-node-' + node.status">
          <div class="trust-node-head">
            <span class="trust-node-dot" aria-hidden="true">{{ node.step }}</span>
            <strong>{{ node.title }}</strong>
          </div>
          <p class="trust-node-summary">{{ node.summary }}</p>
          <ul class="trust-node-details">
            <li v-for="(detail, idx) in node.details" :key="idx">{{ detail }}</li>
          </ul>
        </li>
      </ol>
      <div class="trust-export-row">
        <button type="button" :disabled="busy" class="trust-export-btn" @click="handleExport('json')">
          <Download :size="14" aria-hidden="true" />
          <span>导出脱敏审计单 (JSON)</span>
        </button>
        <button type="button" :disabled="busy" class="trust-export-btn" @click="handleExport('md')">
          <Download :size="14" aria-hidden="true" />
          <span>导出脱敏审计单 (MD)</span>
        </button>
      </div>
      <small class="trust-export-hint">纯浏览器本地脱敏生成（剥离手机号、邮箱、学号与姓名），零后端落库。</small>
      <small v-if="exportNotice" role="status" class="trust-export-hint">{{ exportNotice }}</small>
    </div>
  </section>
</template>

<style scoped>
.trust-timeline{margin:8px 0;border:1px solid var(--el-border-color-lighter);border-radius:10px;background:var(--el-fill-color-lighter);overflow-wrap:anywhere}
.trust-timeline-toggle{width:100%;min-height:42px;border:0;background:transparent;color:inherit;display:flex;align-items:center;justify-content:space-between;gap:8px;padding:7px 10px;text-align:left;cursor:pointer;font:inherit;font-size:12.5px}
.trust-timeline-heading{display:flex;align-items:center;gap:6px;flex-wrap:wrap;min-width:0;color:var(--el-color-primary-dark-2)}
.trust-timeline-heading small{color:var(--el-text-color-secondary);font-weight:400;font-size:11.5px}
.trust-chevron{flex:none;color:var(--el-text-color-secondary)}
.trust-timeline-toggle[aria-expanded=true] .trust-chevron{transform:rotate(180deg)}
.trust-timeline-body{padding:6px 10px 10px;border-top:1px solid var(--el-border-color-lighter);display:grid;gap:8px}
.trust-node-list{list-style:none;margin:0;padding:0;display:grid;gap:8px}
.trust-node{padding:7px 9px;border-radius:8px;border:1px solid var(--el-border-color-lighter);background:var(--surface,var(--el-bg-color));display:grid;gap:3px;min-width:0}
.trust-node-head{display:flex;align-items:center;gap:7px;font-size:12.5px;min-width:0}
.trust-node-dot{flex:none;width:19px;height:19px;border-radius:999px;display:inline-flex;align-items:center;justify-content:center;font-size:11px;font-weight:700;background:var(--el-fill-color);color:var(--el-text-color-secondary)}
.trust-node-pass .trust-node-dot{background:var(--el-color-success-light-9);color:var(--el-color-success-dark-2)}
.trust-node-warn .trust-node-dot{background:var(--el-color-warning-light-9);color:var(--el-color-warning-dark-2)}
.trust-node-blocked .trust-node-dot{background:var(--el-color-danger-light-9);color:var(--el-color-danger-dark-2)}
.trust-node-summary{margin:0;font-size:12px;line-height:1.45;color:var(--el-text-color-primary)}
.trust-node-details{margin:0;padding-left:20px;font-size:11.5px;line-height:1.45;color:var(--el-text-color-secondary)}
.trust-export-row{display:flex;flex-wrap:wrap;gap:6px}
.trust-export-btn{display:inline-flex;align-items:center;gap:5px;min-height:36px;padding:0 10px;border-radius:8px;border:1px solid var(--el-border-color);background:var(--surface,var(--el-bg-color));color:var(--el-color-primary-dark-2);font:inherit;font-size:12px;font-weight:600;cursor:pointer}
.trust-export-btn:disabled{opacity:.6;cursor:default}
.trust-export-hint{display:block;font-size:11.5px;line-height:1.4;color:var(--el-text-color-secondary)}
@media(max-width:640px){.trust-export-btn{min-height:44px}}
</style>
