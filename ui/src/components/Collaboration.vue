<script setup lang="ts">
import { computed, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import draggable from 'vuedraggable'
import { http } from '../services/http'
import { useCampus, type EventRow } from '../services/store'
const props = defineProps<{ event: EventRow }>()
const store = useCampus()
const base = '/api/v2/events/' + props.event.id
const visible = ref(false),
  busy = ref(false),
  loaded = ref(false)
const tab = ref('polls')
type Poll = {
  id: string
  prompt: string
  kind: string
  choices: string[]
  accepting: boolean
  window: string
  totals?: Record<string, number>
  participants: number
  submissions: number
  pinned: number
  responses: { answer_text: string; n: number }[]
}
type Team = {
  id: string
  name: string
  members: number
  capacity: number
  mine: number
  captain: number
  stage: string
}
const data = ref<{ host: boolean; teams: Team[]; polls: Poll[] }>({
  host: false,
  teams: [],
  polls: [],
})
const mine = computed(() => data.value.teams.find((t) => t.mine))
const name = ref(''),
  capacity = ref(4),
  prompt = ref(''),
  kind = ref('multi'),
  options = ref('')
const answers = ref<Record<string, string[]>>({})
const venue = ref(''),
  devices = ref(''),
  duties = ref(''),
  interval = ref<Date[]>([])
const revision = ref(0)
const labels: Record<string, string> = {
  rank: '排序',
  multi: '多选',
  open: '开放题',
}
const lines = (text: string) =>
  text
    .split(/[,，\n]/)
    .map((v) => v.trim())
    .filter(Boolean)
const pollWindow = ref('live')
const scheduleChanged = ref(false)
let generation = 0
async function refresh() {
  if (visible.value && loaded.value && !busy.value) await load(false)
}
defineExpose({ refresh })
async function load(resetSchedule = true) {
  const seq = ++generation
  const result = (await http.get(base)).data.data
  if (seq !== generation || !visible.value) return
  data.value = result
  for (const poll of data.value.polls)
    answers.value[poll.id] ??=
      poll.kind === 'rank'
        ? [...poll.choices]
        : poll.kind === 'open'
          ? ['']
          : []
  if (!resetSchedule) {
    scheduleChanged.value = result.revision !== revision.value
    return
  }
  scheduleChanged.value = false
  const resources = (type: string) =>
    result.resources
      .filter((r: { kind: string }) => r.kind === type)
      .map((r: { resource_key: string }) => r.resource_key)
      .join('，')
  devices.value = resources('device')
  duties.value = resources('duty')
  venue.value = result.venue
  interval.value = [
    new Date(result.starts * 1000),
    new Date(result.ends * 1000),
  ]
  revision.value = result.revision
  loaded.value = true
}
async function show() {
  if (busy.value) return
  busy.value = true
  visible.value = true
  loaded.value = false
  try {
    await load()
  } finally {
    busy.value = false
  }
}
async function submit(path: string, body?: unknown, put = false) {
  if (busy.value) return
  busy.value = true
  try {
    await http.request({
      method: put ? 'PUT' : 'POST',
      url: base + path,
      data: body,
    })
    ElMessage.success('操作已保存')
    if (path === '/polls') {
      prompt.value = ''
      options.value = ''
    }
    if (path === '/teams') name.value = ''
    if (path === '/schedule') await store.load(true)
    await load(path === '/schedule')
  } finally {
    busy.value = false
  }
}
async function confirm(path: string, message: string) {
  if (await ElMessageBox.confirm(message, '确认操作').catch(() => false))
    await submit(path)
}
function schedule() {
  if (!interval.value?.[1] || interval.value[0] >= interval.value[1])
    return ElMessage.warning('请选择有效起止时间')
  const resources = [
    ...lines(devices.value).map((key) => ({ kind: 'device', key })),
    ...lines(duties.value).map((key) => ({ kind: 'duty', key })),
  ]
  return submit(
    '/schedule',
    {
      starts: Math.floor(+interval.value[0] / 1000),
      ends: Math.floor(+interval.value[1] / 1000),
      venue: venue.value,
      resources,
      revision: revision.value,
    },
    true,
  )
}
function matching(p: Poll) {
  return data.value.polls.filter(
    (other) =>
      other.id !== p.id &&
      p.window === other.window &&
      p.kind === other.kind &&
      JSON.stringify(other.choices) === JSON.stringify(p.choices),
  )
}
function response(text: string) {
  return JSON.parse(text).join(' · ')
}
</script>
<template>
  <el-button @click="show">现场互动与组队</el-button>
  <el-drawer
    v-model="visible"
    append-to-body
    :title="event.title"
    size="min(560px,96vw)"
  >
    <el-skeleton v-if="!loaded && busy" animated />
    <el-empty
      v-else-if="!loaded"
      description="无法读取场次，请检查报名或管理权限"
      ><el-button @click="show">重试</el-button></el-empty
    >
    <section v-else v-loading="busy">
      <el-tabs v-model="tab">
        <el-tab-pane label="现场互动" name="polls">
          <el-form v-if="data.host" label-position="top">
            <el-form-item label="发布问题"
              ><el-input
                v-model="prompt"
                maxlength="350"
                placeholder="想听听大家的什么意见？"
            /></el-form-item>
            <el-radio-group v-model="pollWindow"
              ><el-radio-button value="live"
                >现场题 · 活动中已签到</el-radio-button
              ><el-radio-button value="survey"
                >会前调查 · 开始前</el-radio-button
              ></el-radio-group
            >
            <el-radio-group v-model="kind"
              ><el-radio-button
                v-for="(label, key) in labels"
                :key="key"
                :value="key"
                >{{ label }}</el-radio-button
              ></el-radio-group
            >
            <el-input
              v-if="kind !== 'open'"
              v-model="options"
              type="textarea"
              placeholder="每行一个选项，填写 2 至 12 项"
            />
            <el-button
              type="primary"
              :disabled="
                !prompt.trim() || (kind !== 'open' && lines(options).length < 2)
              "
              @click="
                submit('/polls', {
                  prompt,
                  window: pollWindow,
                  kind,
                  choices: kind === 'open' ? [] : lines(options),
                })
              "
              >发布问题</el-button
            >
          </el-form>
          <el-empty v-if="!data.polls.length" description="尚未发布问题" />
          <article v-for="p in data.polls" :key="p.id">
            <h3>{{ p.pinned ? '置顶 · ' : '' }}{{ p.prompt }}</h3>
            <small
              >{{ labels[p.kind] }} ·
              {{
                p.window === 'closed'
                  ? '已关闭'
                  : p.window === 'survey'
                    ? '会前调查'
                    : '现场题'
              }}
              · {{ p.participants }} 人参与 · 原始回答
              {{ p.submissions }} 份</small
            >
            <p v-if="data.host && p.submissions > p.participants">
              每人计一次，优先采用目标题回答，其次采用来源题编号最小的一份。
            </p>
            <el-button
              v-if="data.host && p.window !== 'closed'"
              link
              @click="
                confirm('/polls/' + p.id + '/close', '确定停止收集回答？')
              "
              >结束答题</el-button
            >
            <template v-if="data.host">
              <el-button
                link
                type="primary"
                @click="
                  submit('/polls/' + p.id + (p.pinned ? '/unpin' : '/pin'))
                "
                >{{ p.pinned ? '取消置顶' : '置顶' }}</el-button
              >
              <el-dropdown
                v-if="matching(p).length"
                @command="
                  (target: string) =>
                    confirm(
                      '/polls/' + p.id + '/merge?target=' + target,
                      '将本题回答合入所选问题，原题将从列表移除。',
                    )
                "
                ><el-button link>归并到…</el-button
                ><template #dropdown
                  ><el-dropdown-menu
                    ><el-dropdown-item
                      v-for="item in matching(p)"
                      :key="item.id"
                      :command="item.id"
                      >{{ item.prompt }}</el-dropdown-item
                    ></el-dropdown-menu
                  ></template
                ></el-dropdown
              >
            </template>
            <p v-else-if="!p.accepting">
              {{
                p.window === 'live'
                  ? '仅活动期间已签到的同学可回答'
                  : '已停止收集回答'
              }}
            </p>
            <template v-else>
              <el-checkbox-group
                v-if="p.kind === 'multi'"
                v-model="answers[p.id]"
                ><el-checkbox v-for="o in p.choices" :key="o" :value="o">{{
                  o
                }}</el-checkbox></el-checkbox-group
              >
              <el-input
                v-else-if="p.kind === 'open'"
                v-model="answers[p.id][0]"
                type="textarea"
                maxlength="500"
                placeholder="写下你的回答"
              />
              <draggable
                v-else
                v-model="answers[p.id]"
                :item-key="(v: string) => v"
                ><template #item="{ element, index }"
                  ><div class="rank">
                    ⠿　{{ index + 1 }}　{{ element }}
                  </div></template
                ></draggable
              >
              <el-button
                type="primary"
                :disabled="!answers[p.id].some((x) => x.trim())"
                @click="
                  submit(
                    '/polls/' + p.id + '/answer',
                    { values: answers[p.id] },
                    true,
                  )
                "
                >提交回答</el-button
              >
            </template>
            <small v-if="!data.host && p.responses.length">我的回答</small>
            <div v-if="p.totals">
              <small>{{
                p.kind === 'rank'
                  ? '按名次从选项总数递减至 1 分'
                  : '每人每项计一次'
              }}</small>
              <p v-for="(total, option) in p.totals" :key="option">
                {{ option }} · {{ total
                }}{{ p.kind === 'rank' ? ' 分' : ' 人' }}
              </p>
            </div>
            <p v-for="r in p.responses" :key="r.answer_text">
              {{ response(r.answer_text) }}　{{ r.n }} 份
            </p>
          </article>
        </el-tab-pane>
        <el-tab-pane label="项目组队" name="teams">
          <el-form v-if="!mine && !data.host" label-position="top"
            ><el-form-item label="队伍名称"
              ><el-input v-model="name" maxlength="80" /></el-form-item
            ><el-form-item label="人数上限"
              ><el-input-number
                v-model="capacity"
                :min="2"
                :max="6" /></el-form-item
            ><el-button
              type="primary"
              :disabled="!name.trim()"
              @click="submit('/teams', { name, capacity })"
              >创建队伍</el-button
            ></el-form
          >
          <el-empty v-if="!data.teams.length" description="暂无队伍" />
          <article v-for="t in data.teams" :key="t.id">
            <strong>{{ t.name }}</strong
            >　{{ t.members }} / {{ t.capacity }} 人　{{
              t.mine ? '我的队伍' : ''
            }}
            <el-tag v-if="t.stage === 'ready'">已成队</el-tag>
            <el-button
              v-else-if="t.captain"
              :disabled="t.members < 2"
              @click="
                confirm(
                  '/teams/' + t.id + '/finalize',
                  '确认成队后将关闭人员调整。',
                )
              "
              >确认成队</el-button
            >
            <el-button
              v-else-if="t.mine"
              @click="confirm('/teams/' + t.id + '/leave', '确定退出队伍？')"
              >退出</el-button
            >
            <el-button
              v-else-if="!mine && !data.host"
              :disabled="t.members >= t.capacity"
              @click="submit('/teams/' + t.id + '/join')"
              >加入</el-button
            >
            <el-button
              v-if="t.captain && t.stage !== 'cancelled'"
              link
              type="danger"
              @click="
                confirm(
                  '/teams/' + t.id + '/disband',
                  '解散后所有成员将退出队伍，活动报名保留。',
                )
              "
              >解散队伍</el-button
            >
          </article></el-tab-pane
        >
        <el-tab-pane v-if="data.host" label="联合排期" name="resources">
          <p v-if="scheduleChanged" role="alert">
            场次已更新，当前草稿已保留。<el-button @click="show"
              >放弃草稿并载入最新排期</el-button
            >
          </p>
          <el-form label-position="top">
            <el-form-item label="场馆"
              ><el-select v-model="venue" :disabled="event.phase === 'live'"
                ><el-option
                  v-for="v in store.venues"
                  :key="v.id"
                  :value="v.name" /></el-select
            ></el-form-item>
            <el-form-item label="场次时间"
              ><el-date-picker v-model="interval" type="datetimerange"
            /></el-form-item>
            <el-form-item label="设备编号"
              ><el-input v-model="devices" placeholder="多个编号用逗号分隔"
            /></el-form-item>
            <el-form-item label="岗位人员账号"
              ><el-input v-model="duties" placeholder="多个账号用逗号分隔"
            /></el-form-item>
            <p v-if="event.phase === 'live' && store.role !== 'admin'">
              已发布场次由校方调整。
            </p>
            <el-button
              v-else
              type="primary"
              :disabled="scheduleChanged"
              @click="schedule"
              >检查冲突并保存排期</el-button
            >
          </el-form></el-tab-pane
        >
      </el-tabs>
    </section></el-drawer
  >
</template>
<style scoped>
article {
  padding: 18px 0;
  border-bottom: 1px solid var(--el-border-color);
  overflow-wrap: anywhere;
}
.rank {
  cursor: grab;
  padding: 10px;
  background: var(--el-fill-color-light);
  margin: 6px 0;
  border-radius: 6px;
}
.el-textarea,
.el-radio-group {
  margin-bottom: 12px;
}
</style>
