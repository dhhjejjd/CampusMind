<script setup lang="ts">
import { displayCopy } from "../services/campusProfile"
import { ArrowRight, CheckCircle2, ExternalLink } from 'lucide-vue-next'
import type { ActionCard, AgentAction } from '../services/actionCards'

defineProps<{ cards: ActionCard[] }>()
const emit = defineEmits<{ action: [card: ActionCard, action: AgentAction] }>()
</script>

<template>
  <section v-if="cards.length" class="agent-action-cards" aria-label="可操作建议">
    <article v-for="card in cards" :key="card.id" class="agent-action-card">
      <div class="agent-action-card-head">
        <CheckCircle2 :size="16" aria-hidden="true" />
        <strong>{{ displayCopy(card.title) }}</strong>
      </div>
      <p>{{ displayCopy(card.summary) }}</p>
      <small v-if="['recommendation','swapComparison'].includes(card.kind)">来源 · 活动 #{{card.id.split(':')[1]}}「{{ displayCopy(card.title) }}」</small>
      <small v-else>依据 · 本轮提问，尚未修改任何记录</small>
      <div class="agent-action-card-actions">
        <button
          v-for="action in card.actions"
          :key="action.id"
          type="button"
          :class="{ confirm: action.requiresConfirmation }"
          @click="emit('action', card, action)"
        >
          {{ action.label }}
          <ExternalLink v-if="action.type === 'openEvent' || action.type === 'openGraph'" :size="13" />
          <ArrowRight v-else :size="14" />
        </button>
      </div>
      <small v-if="card.requiresConfirmation">先由你确认，助手不会静默写入业务数据。</small>
    </article>
  </section>
</template>

<style scoped>
.agent-action-cards {
  display: grid;
  gap: 10px;
  margin: 10px 0 6px;
}
.agent-action-card {
  padding: 12px;
  border: 1px solid var(--line);
  border-radius: 12px;
  background: var(--soft);
}
.agent-action-card-head {
  display: flex;
  align-items: center;
  gap: 6px;
  color: var(--el-color-primary);
}
.agent-action-card-head strong {
  color: var(--ink);
  font-size: 14px;
}
.agent-action-card p {
  margin: 6px 0 10px;
  color: var(--muted);
  font-size: 13px;
  line-height: 1.6;
}
.agent-action-card-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 7px;
}
.agent-action-card-actions button {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  min-height: 40px;
  padding: 6px 10px;
  border: 1px solid var(--line);
  border-radius: 9px;
  background: var(--surface);
  color: var(--el-color-primary);
  cursor: pointer;
  font: inherit;
  font-size: 13px;
}
.agent-action-card-actions button.confirm {
  border-color: color-mix(in srgb, var(--el-color-primary) 45%, var(--line));
}
.agent-action-card-actions button:focus-visible {
  outline: 2px solid var(--focus);
  outline-offset: 2px;
}
.agent-action-card small {
  display: block;
  margin-top: 8px;
  color: var(--muted);
  font-size: 12px;
}
</style>
