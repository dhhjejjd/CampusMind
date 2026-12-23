<script setup lang="ts">
import Dictation from './Dictation.vue'
import {useSpeech} from '../services/speech'
const {current:reading,speak,stop:stopReading}=useSpeech()
import {
  computed,
  ref,
  onMounted,
  onActivated,
  onDeactivated,
  onUnmounted,
  nextTick,
} from 'vue'
import {watch} from "vue"
import {useRoute, useRouter } from 'vue-router'
import ImageReader from './ImageReader.vue'
import ReviewActions from './ReviewActions.vue'
const ownClub=()=>s.role==='club'&&!sessionStorage.getItem('zx-grant')
const poster=ref(''),editor=ref<InstanceType<typeof ReviewActions>>()
import { useCampus } from '../services/store'
import { form, http } from '../services/http'
const s = useCampus(),
  router = useRouter(),
  input = ref(''),
  busy = ref(false),
  turns = ref<any[]>([]),
  box = ref<HTMLElement>()
const prompts = computed(() =>
  s.role === 'gate'
    ? ['已授权场次', '今天可核验', '累计签到人数']
    : s.role === 'club'
      ? ['待完善草稿', '退回待修改', '待审批场次', '已发布场次', '有候补的场次']
      : ['待审批场次', '已发布场次', '有候补的场次'],
)
const stamp = (n: number) =>
  new Date(n * 1000).toLocaleString('zh-CN', {
    timeZone: 'Asia/Shanghai',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
  })
const phases: Record<string, string> = {
  pending: '待审核',
  draft: '草稿',
  live: '已发布',
  rejected: '已退回',
  ended: '已结束',
  cancelled: '已取消',
}
let controller: AbortController | undefined
const storageKey = 'zx-work-focus'
function remember(id: number) {
  if (!s.user || sessionStorage.getItem('zx-grant')) return
  sessionStorage.setItem(
    storageKey,
    JSON.stringify({ uid: s.user, role: s.role, id, at: Date.now() }),
  )
}
function openTask(id: number, planning: boolean) {
  remember(id)
  router.push({
    path: planning ? '/planning' : '/events',
    query: { id, gate: s.role === 'gate' ? '1' : undefined },
  })
}
function restore() {
  if (
    busy.value ||
    turns.value.length ||
    !s.user ||
    sessionStorage.getItem('zx-grant')
  )
    return
  try {
    const focus = JSON.parse(sessionStorage.getItem(storageKey) || 'null')
    if (!focus) return
    const age = Date.now() - focus.at
    if (
      focus.uid === s.user &&
      focus.role === s.role &&
      Number.isSafeInteger(focus.id) &&
      focus.id > 0 &&
      age >= 0 &&
      age < 1800000
    ) {
      void ask('查看第一场', [focus], true)
    } else sessionStorage.removeItem(storageKey)
  } catch {
    sessionStorage.removeItem(storageKey)
  }
}
const currentRoute=useRoute()
watch(()=>currentRoute.path,(path,previous)=>{
 if(path==='/chat'&&previous!=='/chat'&&!busy.value&&sessionStorage.getItem(storageKey)){
  turns.value=[]
  restore()
 }
})
onMounted(restore)
onActivated(restore)
function clear() {
  sessionStorage.removeItem(storageKey)
  reset()
}
function reset() {
  poster.value=''
  controller?.abort()
  controller = undefined
  busy.value = false
  turns.value = []
  input.value = ''
}
onDeactivated(reset)
onUnmounted(reset)
const context = computed(
  () => [...turns.value].reverse().find((t) => t.tool)?.rows ?? [],
)
const filter = computed(() =>
  [...turns.value].reverse().find((t) => t.tool && t.tool !== 'detail'),
)
async function ask(text: string, rows?: any[], restoring = false) {
  window.dispatchEvent(new Event('zx-stop-mic'))
  stopReading()
  const q = text.trim()
  if (!q || busy.value) return
  const req = new AbortController()
  controller = req
  busy.value = true
  const refs = (rows ?? context.value).map((r: any) => r.id).join(',')
  try {
    const { data } = await http.post(
      '/compat/work-assistant',
      form({
        q,
        refs,
        previous: filter.value?.tool || '',
        day: filter.value?.day || '',
        place: filter.value?.place || '',
      }),
      { signal: req.signal },
    )
    if (req.signal.aborted) return
    if (!restoring && input.value.trim() === q) input.value = ''
    if (data.tool === 'detail' && data.rows.length) remember(data.rows[0].id)
    else if (data.tool) sessionStorage.removeItem(storageKey)

    turns.value = [
      ...turns.value.slice(-9),
      { ...data, q: restoring ? '继续上次场次 · 已重新查询' : q },
    ]
    await nextTick()
    box.value?.lastElementChild?.scrollIntoView({ block: 'nearest' })
  } catch {
    if (!restoring && !req.signal.aborted && !input.value) input.value = q
  } finally {
    if (controller === req) busy.value = false
  }
}
</script>
<template>
  <section class="work">
    <header>
      <strong>{{
        s.role === 'admin'
          ? '活动审批'
          : s.role === 'gate'
            ? '现场核验'
            : '社团筹备'
      }}</strong
      ><el-button link @click="clear">清空对话</el-button>
    </header>
    <p>
      仅查询当前授权范围内的活动。审批和签到需进入对应页面办理。请勿输入票码或个人信息。
    </p>
    <p v-if="s.role === 'gate'">
      遇到扫码异常，可在核验时间内进入「开启现场核验 →
      查询记录与人工补签」，先核对原记录。
    </p>
    <div v-if="ownClub()">
      <ImageReader v-model="poster" :limit="800"/>
      <el-button v-if="poster" @click="editor?.importPoster(poster)">生成活动草稿</el-button>
      <el-button v-if="poster" link @click="poster=''">清除海报</el-button>
      <ReviewActions ref="editor" poster/>
    </div>
    <div class="quick">
      <el-button
        v-for="p in prompts"
        :key="p"
        :disabled="busy"
        @click="ask(p)"
        >{{ p }}</el-button
      >
    </div>
    <div class="thread" ref="box" aria-live="polite">
      <article v-for="(t, i) in turns" :key="i">
        <p class="bubble">{{ t.q }}</p>
        <strong>{{ t.summary }}</strong>
        <el-button link v-if="t.summary" @click="speak(t.summary,i)">{{reading===i?'停止朗读':'朗读摘要'}}</el-button>
        <p class="meta">
          {{ t.source }}
          {{ t.asOf ? new Date(t.asOf).toLocaleTimeString('zh-CN') : '' }}
        </p>
        <div class="task" v-for="(e, j) in t.rows" :key="e.id">
          <div>
            <strong>{{ Number(j) + 1 }} · {{ e.title }}</strong
            >　{{ phases[e.phase] }}
            <p>{{ e.place }} · {{ stamp(e.starts) }} 至 {{ stamp(e.ends) }}</p>
            <p v-if="e.window">
              {{ e.entrance }} · {{ e.window }} · {{ stamp(e.start) }} 至
              {{ stamp(e.stop) }}
            </p>
            <p v-if="e.phase === 'live'">
              累计签到 {{ e.arrived }} 人<span v-if="s.role !== 'gate'">
                · 候补 {{ e.waiting }} 人</span
              >
            </p>
            <p v-if="e.review">上限 {{ e.capacity }} 人 · {{ e.review }}</p>
            <p v-if="e.note">上次{{ e.note }}</p>
          </div>
          <div class="quick">
            <el-button
              v-if="t.tool !== 'detail'"
              :disabled="busy"
              @click="ask('查看第' + (Number(j) + 1) + '场', t.rows)"
              >重新核对</el-button
            >
            <el-button v-if="s.role === 'club'" @click="openTask(e.id, true)"
              >筹备画布</el-button
            >
            <el-button type="primary" @click="openTask(e.id, false)">{{
              s.role === 'gate'
                ? '查看核验入口'
                : s.role === 'admin' && e.phase === 'pending'
                  ? '去审批'
                  : e.phase === 'rejected'
                    ? '修改申请'
                    : '活动详情'
            }}</el-button>
          </div>
        </div>
      </article>
    </div>
    <el-skeleton v-if="busy" :rows="2" animated />
    <div v-if="context.length === 1" class="quick">
      <span>当前场次 · {{ context[0].title }}</span>
      <el-button :disabled="busy" @click="ask('这场最新情况如何')"
        >更新场次状态</el-button
      >
    </div>
    <div class="quick" v-if="filter && (filter.day || filter.place)">
      <span>继续筛选</span>
      <el-button
        v-for="d in ['今天', '明天', '本周']"
        :key="d"
        :disabled="busy || filter.day === d"
        @click="ask(d)"
        >{{ d }}</el-button
      >
      <el-button v-if="filter.day" :disabled="busy" @click="ask('不限日期')"
        >不限日期</el-button
      >
      <el-button v-if="filter.place" :disabled="busy" @click="ask('不限场馆')"
        >不限场馆</el-button
      >
    </div>
    <Dictation v-model="input" :limit="300" :disabled="busy"/>
    <form class="composer"  @submit.prevent="ask(input)">
      <el-input
        v-model="input"
        maxlength="300"
        placeholder="按日期或场馆查询，也可以追问“查看第一场”"
      /><el-button
        native-type="submit"
        type="primary"
        :disabled="busy || !input.trim()"
        >发送</el-button
      >
    </form>
  </section>
</template>
<style scoped>
.work {
  max-width: 960px;
  margin: 20px auto;
}
.work header,
.task,
.quick {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 10px;
  justify-content: space-between;
}
.quick {
  justify-content: flex-start;
}
.quick .el-button {
  margin: 0;
}
.thread {
  max-height: 50vh;
  overflow: auto;
  margin: 18px 0;
}
.task {
  padding: 16px 4px;
  border-top: 1px solid var(--el-border-color);
}
.work p:not(.bubble) {
  font-size: 14px;
  color: var(--el-text-color-regular);
  margin: 8px 0;
  overflow-wrap: anywhere;
}
</style>
