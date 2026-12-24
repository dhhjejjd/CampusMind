<script setup lang="ts">
import { displayCopy } from "./campusProfile"
import { ArrowRight, CheckCircle2, ExternalLink } from 'lucide-vue-next'
import type { ActionCard, AgentAction } from './actionCards'

defineProps<{ cards: ActionCard[] }>()
const emit = defineEmits<{ action: [card: ActionCard, action: AgentAction] }>()
</script>

<template>
  <section v-if="cards.length" class="agent-action-cards" aria-label="可操作建议">
    <article
      v-for="card in cards"
      :key="card.id"
      class="agent-action-card"
      :class="card.requiresConfirmation ? 'needs-confirm' : 'is-readonly'"
      data-testid="action-card"
    >
      <div class="agent-action-card-head">
        <span class="agent-action-title">
          <CheckCircle2 :size="16" aria-hidden="true" />
          <strong>{{ displayCopy(card.title) }}</strong>
        </span>
        <span class="agent-action-badge" :class="card.requiresConfirmation ? 'is-confirm' : 'is-readonly'">
          {{ card.requiresConfirmation ? '需确认' : '只读' }}
        </span>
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
  padding: 13px 14px;
  border: 1px solid var(--line);
  border-inline-start: 3px solid var(--line);
  border-radius: 13px;
  background: var(--soft);
  transition: border-color .16s ease, box-shadow .16s ease;
}
.agent-action-card.needs-confirm {
  border-inline-start-color: var(--action);
}
.agent-action-card:hover {
  border-color: color-mix(in srgb, var(--el-color-primary) 34%, var(--line));
  box-shadow: 0 4px 14px rgba(15, 23, 42, 0.06);
}
.agent-action-card.needs-confirm:hover {
  border-inline-start-color: var(--action);
}
.agent-action-card-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}
.agent-action-title {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
  color: var(--el-color-primary);
}
.agent-action-card-head strong {
  color: var(--ink);
  font-size: 14px;
  line-height: 1.4;
}
.agent-action-badge {
  flex: none;
  display: inline-flex;
  align-items: center;
  padding: 2px 8px;
  border-radius: 999px;
  font-size: 11px;
  font-weight: 650;
  line-height: 1.4;
  letter-spacing: .02em;
  white-space: nowrap;
}
.agent-action-badge.is-confirm {
  color: var(--el-color-primary);
  background: color-mix(in srgb, var(--el-color-primary) 13%, var(--surface));
  border: 1px solid color-mix(in srgb, var(--el-color-primary) 34%, var(--line));
}
.agent-action-badge.is-readonly {
  color: var(--muted);
  background: var(--surface);
  border: 1px solid var(--line);
}
.agent-action-card p {
  margin: 7px 0 10px;
  color: var(--muted);
  font-size: 13px;
  line-height: 1.62;
}
.agent-action-card-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
.agent-action-card-actions button {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  min-height: 40px;
  padding: 6px 12px;
  border: 1px solid var(--line);
  border-radius: 10px;
  background: var(--surface);
  color: var(--ink);
  cursor: pointer;
  font: inherit;
  font-size: 13px;
  font-weight: 550;
  transition: background .15s ease, border-color .15s ease, color .15s ease, transform .15s ease;
}
.agent-action-card-actions button:hover {
  border-color: color-mix(in srgb, var(--el-color-primary) 42%, var(--line));
  color: var(--el-color-primary);
  transform: translateY(-1px);
}
.agent-action-card-actions button.confirm {
  color: var(--el-color-primary);
  background: color-mix(in srgb, var(--el-color-primary) 9%, var(--surface));
  border-color: color-mix(in srgb, var(--el-color-primary) 45%, var(--line));
  font-weight: 650;
}
.agent-action-card-actions button.confirm:hover {
  background: var(--action);
  border-color: var(--action);
  color: #fff;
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
  line-height: 1.5;
}
@media (prefers-reduced-motion: reduce) {
  .agent-action-card,
  .agent-action-card-actions button {
    transition: none;
  }
  .agent-action-card-actions button:hover {
    transform: none;
  }
}
</style>
