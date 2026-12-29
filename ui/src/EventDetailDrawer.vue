<script setup lang="ts">
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { Download } from '@element-plus/icons-vue'
import { Bookmark, CalendarRange, MapPin, MessagesSquare } from 'lucide-vue-next'
import { displayCopy } from './campusProfile'
import ArrivalView from './ArrivalView.vue'
import { preferences } from './preferences'
import EventServices from './EventServices.vue'
import EventCover from './EventCover.vue'
import ReviewActions from './ReviewActions.vue'
import RoundPanel from './RoundPanel.vue'
import Collaboration from './Collaboration.vue'
import { attendance } from './attendance'
import type { EventRow } from './store'
import { dayStamp, formatEventDate, formatGateWait, type WalletAction, type WalletTicket } from './eventsHelpers'

defineProps<{
  drawer: boolean
  wallet: boolean
  gate: boolean
  role: string
  user: string
  venue: string
  now: number
  busy: boolean
  current?: EventRow
  mine?: WalletTicket
  clashes: EventRow[]
  saved: number[]
  cancelBlock: string
  confirmBlock: string
  canAct: boolean
  artReady: boolean
  artSaving: boolean
  versions: Record<number, string>
  tickets: any[]
  tone: (e: EventRow) => string
  state: (e: EventRow) => string
  terminal: (e: EventRow) => boolean
  available: (e: EventRow) => boolean
  full: (e: EventRow) => boolean
  loadCampus: (force?: boolean) => Promise<void>
  onArtUpload: (ev: Event, id: number) => void
  onArtRefresh: () => void
  onPoster: () => Promise<void>
  onCalendar: () => void
}>()

const emit = defineEmits<{
  'update:drawer': [value: boolean]
  closeDrawer: []
  bookmark: [id: number]
  shareEvent: [e: EventRow]
  exportPurpose: [roster: boolean]
  exportReport: [fmt: string]
  manageWallet: [action: WalletAction]
  joinEvent: []
}>()

const router = useRouter()
const fileInput = ref<HTMLInputElement>()
const collaboration = ref<InstanceType<typeof Collaboration>>()

async function refreshCollaboration() {
  await collaboration.value?.refresh()
}

defineExpose({ refreshCollaboration })
</script>

<template>
  <el-drawer
    :model-value="drawer"
    :title="wallet ? '票据详情' : '活动详情'"
    :class="{ 'personal-detail': role === 'student' }"
    size="min(520px,96vw)"
    @update:model-value="emit('update:drawer', $event)"
    @close="emit('closeDrawer')"
  >
    <template v-if="current">
      <header class="detail-title">
        <span class="event-state" :class="tone(current)">{{ state(current) }}</span>
        <h1>{{ displayCopy(current.title) }}</h1>
      </header>
      <section v-if="current.sample_intro" class="sample-intro">
        <strong>活动安排</strong>
        <p>{{ current.sample_intro }}</p>
        <small>体验活动 · 可在这里练习报名，不代表学校实际安排。</small>
      </section>
      <el-alert v-if="role === 'student' && clashes.length" type="warning" :closable="false" :title="'与已有日程重叠 · ' + clashes.map((e) => e.title).join('、')" />
      <div v-if="role === 'student'" class="cover-slot">
        <el-skeleton v-if="!artReady" animated :rows="3" />
        <EventCover v-else :id="current.id" :version="versions[current.id]" wide />
      </div>

      <div v-if="!gate" class="detail-facts">
        <div>
          <CalendarRange :size="18" />
          <span>{{ formatEventDate(current.starts) }} — {{ dayStamp(current.starts) === dayStamp(current.ends) ? formatEventDate(current.ends).slice(-5) : formatEventDate(current.ends) }}</span>
        </div>
        <div>
          <MapPin :size="18" />
          <span>{{ displayCopy(current.place) }} <template v-if="current.floor_no"> · {{ current.floor_no }}F {{ current.room_name }}</template></span>
        </div>
        <div class="seat-line">
          <span>已确认 <b>{{ current.booked }}</b> / {{ current.capacity }}</span>
          <span v-if="current.offered">预留 {{ current.offered }}</span>
          <span>候补 {{ current.waiting }}</span>
          <strong v-if="available(current) && !mine">{{ full(current) ? '名额已满' : '余 ' + Math.max(0, current.capacity - current.booked - Number(current.offered || 0)) + ' 席' }}</strong>
        </div>
        <progress :value="Number(current.booked) + Number(current.offered || 0)" :max="Math.max(1, current.capacity)" aria-label="已确认和预留席位"></progress>
      </div>

      <p v-if="(role === 'admin' || (role === 'club' && current.owner === user)) && ['draft', 'pending', 'rejected'].includes(current.phase)" class="next-step">
        {{
          current.phase === 'pending'
            ? role === 'admin'
              ? '请核对场地、时段和名额，再决定是否发布。'
              : '申请已提交，等待校方审核。'
            : current.phase === 'rejected'
              ? '请对照退回意见修改申请。'
              : '草稿尚未发布，请核对信息后提交审核。'
        }}
      </p>
      <p v-if="mine && terminal(current)" class="timing">
        我的记录 · {{ mine.state === 'in' ? '已签到' : mine.state === 'waiting' ? '曾加入候补' : mine.state === 'offered' ? '曾收到候补邀请' : '已报名' }}
      </p>
      <ArrivalView
        v-if="drawer && role === 'student' && current.phase === 'live' && current.starts > now"
        :key="[user, current.id, current.revision].join('/')"
        :event="current"
        :now="now"
        :gap="preferences(user).gap"
      />
      <RoundPanel
        v-if="drawer && current.phase === 'live' && !terminal(current) && ((role === 'club' && current.owner === user) || (role === 'student' && (mine?.state === 'booked' || mine?.state === 'in')))"
        :key="['workstations', user, role, current.id, current.revision].join('/')"
        :event="current"
      />
      <ReviewActions v-if="role === 'admin' || (role === 'club' && current.owner === user)" :key="current.id" :event="current" />

      <p v-if="role === 'student' && current.phase === 'live' && current.ends > now" class="timing">
        <template v-if="mine?.state === 'offered'">
          {{ mine.expires > now ? '席位已为你预留，请在 ' + formatEventDate(mine.expires) + ' 前确认。' : '邀请已过期，请刷新查看最新状态。' }}
        </template>
        <template v-else-if="mine?.state === 'booked'">已确认席位。请打开电子票查看签到时间与入口。</template>
        <template v-else-if="mine?.state === 'in'">已完成签到。</template>
        <template v-else>
          {{ Number(current.register_at) > now ? '开放报名 ' + formatEventDate(current.register_at!) : '报名截止 ' + formatEventDate(current.deadline) }}（北京时间）
          <template v-if="mine?.state === 'waiting'"> · 空出名额后按顺序递补</template>
        </template>
      </p>
      <p v-if="role === 'student' && mine && !terminal(current) && mine.state !== 'in' && cancelBlock && !(mine.state === 'offered' && mine.expires <= now)" class="timing">
        {{ cancelBlock }}
      </p>
      <p v-if="role === 'gate' && !current.can_checkin">本场签到已关闭</p>
      <section v-if="gate && current.can_checkin" class="gate-brief">
        <h3>{{ displayCopy(current.place) }} · {{ current.entrance || '授权入口' }}</h3>
        <p>核验时间 · {{ formatEventDate(current.gate_start!) }} 至 {{ formatEventDate(current.gate_stop!) }}</p>
        <strong>累计签到 {{ current.arrived }} 人</strong>
        <p v-if="now < Number(current.gate_start)" role="status">距离开放还有 {{ formatGateWait(Number(current.gate_start) - now) }}，开放后可进入核验。</p>
        <p v-else-if="now >= Number(current.gate_stop) || terminal(current)" role="status">核验已截止</p>
        <p v-else role="status">核验已开放，请确认入口后开始。</p>
      </section>

      <div class="event-links secondary-links">
        <el-button v-if="role === 'student' && current.phase === 'live' && !terminal(current) && Number(current.public_catalog) !== 0" @click="router.push({ path: '/chat', query: { event: current.id } })"><MessagesSquare :size="16" />问小知这场</el-button>
        <el-button v-if="role === 'student' && current.phase === 'live'" @click="router.push('/buddies?id=' + current.id)">找搭子</el-button>
        <el-button v-if="role === 'student'" @click="emit('bookmark', current.id)"><Bookmark :size="16" />{{ saved.includes(current.id) ? '取消收藏' : '收藏到本机' }}</el-button>
        <el-button v-if="current.place && current.phase === 'live'" @click="router.push({ path: '/screen', query: { venue: current.place } })"><MapPin :size="16" />场馆大屏</el-button>
        <el-button v-if="current.place && role === 'student'" @click="router.push({ path: '/map', query: { venue: current.place } })"><MapPin :size="16" />查看路线</el-button>
        <el-button v-if="role === 'student'" @click="router.push({ path: '/chat', query: { venue: current.place } })"><MessagesSquare :size="16" />问同场馆活动</el-button>
        <el-button v-if="role === 'admin' || (role === 'club' && current.owner === user)" @click="router.push({ path: '/planning', query: { id: current.id } })"><CalendarRange :size="16" />进入筹备</el-button>
        <el-button v-if="current.phase === 'live' && Number(current.public_catalog) !== 0" link type="primary" @click="emit('shareEvent', current)">复制活动链接</el-button>
      </div>

      <template v-if="role === 'admin' || (role === 'club' && current.owner === user)">
        <div class="cover-slot"><EventCover v-if="artReady" :id="current.id" :version="versions[current.id]" wide /></div>
        <div v-if="role === 'admin' || (role === 'club' && user === current.owner)" class="art-editor">
          <input ref="fileInput" hidden type="file" accept="image/png,image/jpeg" @change="onArtUpload($event, current!.id)" />
          <el-button v-if="artReady" :loading="artSaving" @click="fileInput?.click()">{{ versions[current.id] ? '更换封面' : '上传封面' }}</el-button>
          <el-button v-else @click="onArtRefresh">重新获取封面</el-button>
          <small>JPEG / PNG · 不超过 900 KB，长边 ≤ 2048 像素</small>
        </div>
      </template>

      <div class="actions detail-actions secondary-tools">
        <el-button :icon="Download" @click="onPoster">二维码海报</el-button>
        <el-button v-if="!terminal(current)" @click="onCalendar">加入日历</el-button>
        <template v-if="role === 'admin' || (role === 'club' && current.owner === user)">
          <el-button v-if="['live', 'ended'].includes(current.phase)" @click="emit('exportPurpose', true)">导出现场名单</el-button>
          <el-button v-if="['live', 'ended'].includes(current.phase)" @click="emit('exportPurpose', false)">导出复盘汇总</el-button>
          <el-button @click="emit('exportReport', 'plan.docx')">导出策划纪要</el-button>
          <el-button @click="emit('exportReport', 'review.xlsx')">导出报名签到表</el-button>
        </template>
        <Collaboration
          v-if="role === 'admin' || (role === 'club' && current.owner === user) || (role === 'student' && current.phase === 'live' && tickets.some((t) => t.event_id === current!.id && ['booked', 'in'].includes(t.state)))"
          :key="current.id"
          ref="collaboration"
          :event="current"
        />
        <EventServices v-if="drawer" :key="current.id" :event="current" />
      </div>
    </template>

    <template v-if="current && (gate ? current.can_checkin && current.phase === 'live' && now >= Number(current.gate_start) && now < Number(current.gate_stop) : role !== 'student' || canAct)" #footer>
      <div class="actions primary-ticket-actions" :class="{ checkpoint: role === 'gate' }">
        <template v-if="role === 'student' && mine && current.phase === 'live' && current.ends > now">
          <el-button v-if="mine.state === 'offered' && !confirmBlock" type="primary" :loading="busy" @click="emit('manageWallet', 'confirm')">确认递补席位</el-button>
          <el-button v-if="!cancelBlock" :loading="busy" @click="emit('manageWallet', 'cancel')">
            {{ mine.state === 'waiting' ? '退出候补' : mine.state === 'offered' ? '放弃席位' : '取消报名' }}
          </el-button>
        </template>
        <el-button
          v-if="(role === 'gate' && current.can_checkin && current.phase === 'live' && now >= Number(current.gate_start) && now < Number(current.gate_stop)) || (role === 'student' && !terminal(current) && ['booked', 'in'].includes(mine?.state || ''))"
          type="primary"
          @click="attendance(current, role, loadCampus, onPoster, onCalendar)"
        >{{ role === 'gate' ? '开启现场核验' : '查看电子票' }}</el-button>
        <el-button v-if="role === 'student' && !tickets.some((t) => t.event_id === current!.id) && available(current)" type="primary" :loading="busy" @click="emit('joinEvent')">
          {{ full(current) ? '申请候补' : '报名参加' }}
        </el-button>
        <el-button v-if="current.phase === 'live' && (role === 'admin' || (role === 'club' && current.owner === user))" @click="attendance(current, role, loadCampus, onPoster, onCalendar)">
          {{ role === 'admin' ? '签到规则与更正' : '设置签到规则' }}
        </el-button>
      </div>
    </template>
  </el-drawer>
</template>

<style scoped src="./events.css"></style>
<style scoped>
.event-state{display:inline-flex;align-items:center;justify-content:center;gap:5px;flex-shrink:0;width:fit-content;color:var(--tone);background:color-mix(in srgb,var(--tone) 10%,var(--surface));border-radius:8px;padding:4px 8px;font-size:13px;line-height:1.4;font-weight:600}
.event-state.neutral{--tone:var(--muted)}
.event-state.positive{--tone:var(--el-color-primary)}
.event-state.attention{--tone:#985003}
.event-state.negative{--tone:#ab3243}
.event-state.positive::before{content:'✓'}
.event-state.attention::before{content:'!'}
.event-state.negative::before{content:'×'}
:global(html.dark .event-state.attention){--tone:#ffcf86}
:global(html.dark .event-state.negative){--tone:#ffa7ac}
.secondary-tools.detail-actions{position:static;display:flex;flex-wrap:wrap;gap:8px}
.primary-ticket-actions{display:flex;gap:10px;flex-wrap:wrap;align-items:center}
.primary-ticket-actions :deep(.el-button){min-height:44px;margin:0;flex:1 1 auto}
.primary-ticket-actions :deep(.el-button--primary){order:-1;flex-grow:3}
:global(.personal-detail .el-drawer__footer){padding:12px 18px calc(12px + env(safe-area-inset-bottom));border-top:1px solid var(--line);box-shadow:0 -4px 18px #142b5010}
</style>
