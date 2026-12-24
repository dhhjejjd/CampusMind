<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { decideInference, sourceHint, type InferenceSource } from '../services/edgeRoute'
const online = ref(typeof navigator === 'undefined' ? true : navigator.onLine)
const source = ref<InferenceSource>(online.value ? '本机智能助手' : '离线只读')
const hint = computed(() => sourceHint(decideInference('', online.value)))
const label = computed(() => source.value)
function sync() { online.value = navigator.onLine; if (!online.value) source.value = '离线只读' }
function change(e: Event) { const text = String((e as CustomEvent).detail?.text || ''); const d = decideInference(text, online.value); source.value = d.source }
onMounted(() => { addEventListener('online', sync); addEventListener('offline', sync); addEventListener('zx-inference-source', change) })
onBeforeUnmount(() => { removeEventListener('online', sync); removeEventListener('offline', sync); removeEventListener('zx-inference-source', change) })
</script>
<template>
  <span class="inference-badge" :class="{offline: !online}" :title="hint" role="status" aria-live="polite" :aria-label="`回答方式：${label}。${hint}`">
    <i aria-hidden="true"></i>{{ label }}<small v-if="!online"> · 仅查看</small>
  </span>
</template>
<style scoped>
.inference-badge{display:inline-flex;align-items:center;gap:6px;white-space:nowrap;border:1px solid color-mix(in srgb,var(--el-color-primary) 28%,transparent);border-radius:999px;padding:4px 9px;font-size:12px;color:var(--el-text-color-regular);background:var(--el-fill-color-light)}
.inference-badge i{width:7px;height:7px;border-radius:50%;background:#2d9b74;box-shadow:0 0 0 3px color-mix(in srgb,#2d9b74 16%,transparent)}
.inference-badge.offline i{background:#d28c32;box-shadow:0 0 0 3px color-mix(in srgb,#d28c32 16%,transparent)}
@media(max-width:600px){.inference-badge{gap:0;padding:6px;font-size:0}.inference-badge small{display:none}}
</style>
