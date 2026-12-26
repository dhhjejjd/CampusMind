<script setup lang="ts">
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { displayCopy } from './campusProfile'
import ChatMarkdown from './ChatMarkdown.vue'
import WorkEvidence from './WorkEvidence.vue'
import { shanghai } from './places'
import { useCampus, type EventRow } from './store'
import {
  BOOKING_STATES,
  computeDefaultRouteOrigin,
  findJointRowFact,
  isJointReply,
  splitJointBlocks,
} from './chatHelpers'

const props = defineProps<{
  mode: string
  scope: string
  focusId: number
  tid: string
  at: number
  quick: string
  target?: EventRow
  seats: number
  mySeat?: any
  overlaps: EventRow[]
  factAnswer: string
  linked: any[]
  messages: any[]
  draft: string
  busy: boolean
  loading: boolean
  acting: boolean
  hasDraft: boolean
  hasPlan: boolean
  planVisible: boolean
  savingPlan: boolean
  showGuide: boolean
  staffMode: boolean
  roleGuide: string[]
  reading: number
}>()

const emit = defineEmits<{
  unpinContext: []
  resumeEvent: [id: string]
  answerEvent: [kind: string]
  newEventChat: []
  preview: [id: number]
  askQuick: [text: string]
  setDraft: [text: string]
  openPersonalPlan: []
  followReview: [plan: any]
  explainRecommendations: []
  speak: [reply: string, index: number]
  decide: [turn: any, dismiss: boolean]
  selectSource: [source: any]
}>()

const s = useCampus()
const router = useRouter()

async function copyReply(text: string) {
  try {
    await navigator.clipboard.writeText(text)
    ElMessage.success('已复制回答')
  } catch {
    ElMessage.warning('请手动选中回答复制')
  }
}

function openVenueRoute3D(dest: string, explicitFrom?: unknown) {
  if (!dest) return
  const candidate = typeof explicitFrom === 'string' ? explicitFrom.trim() : ''
  const now = props.at || Math.floor((s.synced + performance.now()) / 1000)
  const from = candidate && candidate !== dest ? candidate : computeDefaultRouteOrigin(dest, now, s.tickets, s.events)
  router.push({ path: '/map', query: { view: '3d', venue: dest, from, dest, tour: '1' } })
}
</script>

<template>
  <section v-if="focusId && mode === 'regular'" class="consult">
    <header><strong>当前场次</strong><el-button link @click="emit('unpinContext')">移除场次</el-button></header>
    <template v-if="target">
      <h3>{{ displayCopy(target.title) }}</h3>
      <div v-if="linked.length" class="event-trail">
        <label>本场记录
          <select aria-label="本场记录" :value="tid" :disabled="busy || loading || acting || hasDraft" @change="emit('resumeEvent', ($event.target as HTMLSelectElement).value)">
            <option v-if="!linked.some((t) => t.id === tid)" :value="tid" disabled>新对话</option>
            <option v-for="(t, i) in linked" :key="t.id" :value="t.id">{{ i === 0 ? '最近 · ' : '' }}{{ shanghai(Number(t.updated_at) / 1000) }} · {{ t.revision }} 轮 · {{ t.title }}</option>
          </select>
        </label>
      </div>
      <p>{{ shanghai(target.starts) }} · {{ displayCopy(target.place) }}</p>
      <p>{{ mySeat ? '已有参与记录' : at < Number(target.register_at || 0) ? '报名尚未开放' : at >= target.deadline ? '报名已截止' : seats ? '剩余 ' + seats + ' 席' : '名额已满' }} · 报名截止 {{ shanghai(target.deadline) }}</p>
      <div class="fact-picker" aria-label="查本场活动">
        <button v-for="key in ['时间', '地点', '截止', '余位', '冲突']" :key="key" :aria-pressed="quick === key" @click="emit('answerEvent', key)">{{ key }}</button>
      </div>
      <p v-if="factAnswer" class="fact-answer" aria-live="polite">场次 #{{ target.id }} · {{ factAnswer }}</p>
      <p v-else-if="overlaps.length" class="conflict-note">行程重叠 · {{ overlaps.map((o) => o.title).join('、') }}</p>
      <p v-else>与已报名和有效预留的活动时间无冲突。</p>
      <div class="consult-actions">
        <el-button v-if="messages.length" :disabled="busy || acting || loading || hasDraft" @click="emit('newEventChat')">本场新对话</el-button>
        <el-button v-if="!mySeat && seats && at >= Number(target.register_at || 0) && at < target.deadline && !overlaps.length" type="primary" :disabled="busy || acting || loading || s.busy" @click="emit('preview', target.id)">预览报名</el-button>
        <el-button @click="router.push('/events?id=' + target.id)">查看活动详情</el-button>
        <el-button @click="router.push({ path: '/map', query: { venue: target.place } })">查看路线</el-button>
        <el-button :disabled="busy || acting || loading" @click="emit('askQuick', '推荐' + target.place + '有余位的活动')">同场馆推荐</el-button>
      </div>
    </template>
    <p v-else>{{ s.busy ? '正在同步活动…' : '当前活动已结束或暂不可用' }}</p>
  </section>

  <div v-if="!hasPlan && !messages.length && !busy && !(focusId && mode === 'regular')" class="greeting">
    <span v-if="showGuide" class="campus-guide" aria-hidden="true"></span>
    <h2>{{ mode === 'regular' ? (staffMode ? roleGuide[0] + ' · 需要什么帮助？' : '今天想参加什么活动？') : '想从资料里了解什么？' }}</h2>
    <p v-if="mode !== 'regular'">范围 · {{ scope === 'personal' ? '个人资料' : scope }}</p>
  </div>
  <div v-if="busy && !draft" class="asking" role="status"><span v-if="showGuide" class="campus-guide thinking"></span>正在处理你的问题…</div>
  <div v-if="mode === 'regular' && !busy && !messages.length && !hasDraft && !focusId && !hasPlan" class="suggestions">
    <el-button v-for="prompt in staffMode ? roleGuide.slice(1) : ['未来七天帮我排行程', '推荐有余位的活动', '推荐周末的运动活动', '推荐阅读活动']" :key="prompt" :disabled="loading" @click="staffMode ? emit('setDraft', prompt) : emit('askQuick', prompt)">{{ prompt }}</el-button>
  </div>
  <el-button v-if="mode === 'regular' && s.role === 'student' && !focusId && !hasPlan && !planVisible" :loading="savingPlan" :disabled="busy || loading || acting" @click="emit('openPersonalPlan')">查看并继续上次行程</el-button>

  <article v-for="(m, i) in messages" :key="i">
    <p class="bubble">{{ m.question }}</p>
    <small v-if="staffMode && mode === 'regular'">{{ roleGuide[0] }} · {{ m.facts?.[0]?.reviewPlan ? '办理指引' : '只读建议' }}</small>
    <span v-if="showGuide && m.booking" class="campus-guide miniature" :class="m.booking.status === 'booked' ? 'celebrate' : 'notice'"></span>
    <div v-if="isJointReply(m)" class="reply joint">
      <section v-for="part in splitJointBlocks(m.reply)" :key="part.title">
        <strong>{{ part.title }}</strong>
        <div v-for="(line, k) in part.lines" :key="k" class="joint-row">
          <span>{{ line.replace(/^• /, '') }}</span>
          <template v-if="findJointRowFact(m, line)">
            <button @click="router.push('/events?id=' + findJointRowFact(m, line).id)">详情</button>
            <button v-if="part.title.includes('可选活动')" :disabled="busy || acting || loading" @click="emit('preview', findJointRowFact(m, line).id)">核对报名</button>
          </template>
        </div>
      </section>
    </div>
    <ChatMarkdown v-else :text="m.reply" />
    <div v-if="staffMode && mode === 'regular' && m.facts?.[0]?.reviewPlan && ['club', 'admin'].includes(s.role)" class="review-link">
      <strong>{{ s.role === 'club' ? '社团送审' : '校方审批' }} · {{ m.facts[0].reviewPlan.target || '选择申请' }}</strong>
      <el-button type="primary" :disabled="busy || loading" @click="emit('followReview', m.facts[0].reviewPlan)">查看匹配申请</el-button>
    </div>
    <WorkEvidence v-if="staffMode && mode === 'regular' && m.reply" :role="s.role" :snapshot="m.facts?.[0]?.workSnapshot" />
    <div v-if="!staffMode && m.nextAction && m.nextAction.type !== 'none'" class="agent-next-action" aria-live="polite">
      <span>{{ m.nextAction.requiresConfirmation ? '请核对后再继续' : '下一步' }}</span>
      <el-button v-if="m.nextAction.type === 'openRecommendations'" type="primary" link :disabled="busy || loading" @click="emit('explainRecommendations')">{{ m.nextAction.label }}</el-button>
      <el-button v-else-if="m.nextAction.type === 'openSchedule'" type="primary" link @click="router.push('/events?wallet=1&calendar=1')">{{ m.nextAction.label }}</el-button>
    </div>
    <slot name="cards" :turn="m" />
    <el-button v-if="m.reply" link @click="emit('speak', m.reply, i)">{{ reading === i ? '停止朗读' : '朗读回答' }}</el-button>
    <el-button v-if="m.reply" link @click="copyReply(m.reply)">复制回答</el-button>
    <el-button v-if="m.question" link :disabled="busy || hasDraft" @click="emit('setDraft', m.question)">重新编辑</el-button>
    <template v-if="!staffMode && mode === 'regular'">
      <div v-for="fact in isJointReply(m) ? [] : m.facts?.filter((f: any) => f.id && f.title)" :key="fact.id" class="assistant-event">
        <div>
          <strong>{{ displayCopy(fact.title) }}</strong>
          <el-button v-if="fact.place" type="primary" link @click.stop="router.push({ path: '/map', query: { venue: fact.place } })">查看位置</el-button>
          <el-button v-if="fact.place" type="primary" link @click.stop="openVenueRoute3D(fact.place, fact.from)">3D 路线</el-button>
          <template v-if="fact.reason">
            <p>{{ fact.reason }} · {{ fact.schedule }}</p>
            <p>{{ fact.registered ? '已有报名记录' : !fact.open ? '不在报名时间内' : fact.free ? '余位 ' + fact.free + ' 个' : '正式席位已满' }} · {{ fact.checked }} 核对</p>
          </template>
          <p>{{ displayCopy(fact.place) }} · {{ fact.starts }} <span v-if="fact.ends">至 {{ fact.ends }}</span></p>
        </div>
        <el-button @click="router.push('/events?id=' + fact.id)">活动详情</el-button>
        <el-button v-if="(!m.booking && (!fact.reason || (fact.open && fact.free > 0 && !fact.conflict && !fact.registered))) || ['expired', 'changed', 'dismissed', 'full', 'conflict'].includes(m.booking?.status)" :disabled="busy || acting || loading" @click="emit('preview', fact.id)">核对报名</el-button>
        <div v-if="m.booking?.event === fact.id" class="assistant-receipt" aria-live="polite">
          <template v-if="m.booking.status === 'pending'">
            <p>请在 {{ new Date(m.booking.expires * 1000).toLocaleString('zh-CN', { hour12: false }) }} 前确认。仅申请正式席位，不自动候补。同一对话再次申请会替换这张待确认卡。</p>
            <el-button type="primary" :disabled="busy || acting || loading" @click="emit('decide', m, false)">确认报名</el-button>
            <el-button :disabled="busy || acting || loading" @click="emit('decide', m, true)">暂不报名</el-button>
          </template>
          <strong v-else>本次办理结果 · {{ BOOKING_STATES[m.booking.status] || '请查看活动详情' }}</strong>
        </div>
      </div>
      <div v-if="m.filters && i === messages.length - 1 && !busy" class="suggestions">
        <el-button v-for="text in ['只看有余位的', '换成明天', '不限时间', '不限场馆', '不限主题']" :key="text" :disabled="loading || acting" @click="emit('askQuick', text)">{{ text }}</el-button>
      </div>
    </template>
    <el-button v-for="c in m.sources" :key="c.ref" link type="primary" @click="emit('selectSource', c)">[{{ c.ref }}] {{ c.heading || c.location }}</el-button>
  </article>
</template>

<style scoped src="./chat.css"></style>
<style scoped>
@media(max-width:720px){
 .consult-actions{margin-top:8px;gap:7px}
 .consult-actions :deep(.el-button){padding-inline:6px}
}
</style>
