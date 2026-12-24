<script setup lang="ts">
import AssistantDock from './components/AssistantDock.vue'
import zhCn from 'element-plus/es/locale/lang/zh-cn'
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  ClipboardCheck as DocumentChecked, LayoutDashboard as House, CalendarDays as Calendar,
  SlidersHorizontal as SetUp, Library as FolderOpened, MessagesSquare as ChatDotRound,
  ChartNoAxesCombined as DataAnalysis, Monitor, CircleUserRound as User
} from 'lucide-vue-next'
import {
  Fold,
  Expand,
  Search,
  Bell,
  Sunny,
  Moon,
  SwitchButton,
  Close,
  Reading,
  ArrowRight,
} from '@element-plus/icons-vue'
import { pages } from './services/router'
import { roleNames, useCampus } from './services/store'
import { form, http, sessionHeaders } from './services/http'
import {available,remember} from './services/applications'
import {MapPin,LayoutGrid} from 'lucide-vue-next'
import { brandName } from './services/campusProfile'
import InferenceBadge from './components/InferenceBadge.vue'
const icons = {MapPin,LayoutGrid,
  DocumentChecked,
  House,
  Calendar,
  SetUp,
  FolderOpened,
  ChatDotRound,
  DataAnalysis,
  Monitor,
  User,
} as Record<string, any>
const productName = computed(() => brandName())
const s = useCampus(),
  r = useRoute(),
  router = useRouter(),
  collapsed = ref(localStorage.getItem('zx-compact') === '1'),
  mobile = ref(false),
  night = ref(document.documentElement.classList.contains('dark')),
  search = ref(false),
  term = ref(''),
  docs = ref<any[]>([]),
  notice = ref(false),
  tabs = ref<{ path: string; title: string; to: string }[]>([]),
  input = ref(),
  identity = ref(0)
const section = computed(() =>
  r.path !== '/events'
    ? String(r.meta.label || '工作台')
    : r.query.wallet === '1' && s.role === 'student'
      ? '我的票夹'
      : r.query.gate === '1' && s.role === 'gate'
        ? '现场核验'
        : r.query.tasks === '1' && s.role === 'club'
          ? '我的申请'
          : r.query.tasks === '1' && s.role === 'admin'
            ? '待我审批'
            : '活动中心',
)
const allowed = computed(() =>
  pages.filter(p=>available(s.role).some(a=>a.path===p.path)&&['/home','/events','/planning','/knowledge','/chat','/map','/screen','/ops','/audit','/profile','/apps'].includes(p.path)).sort((a,b)=>Number(b.path==='/home')-Number(a.path==='/home')||Number(a.path==='/apps')-Number(b.path==='/apps')),
)
const workPages = computed(()=>allowed.value.filter(p=>['/planning','/ops','/audit'].includes(p.path)))
const primaryPages = computed(()=>allowed.value.filter(p=>!workPages.value.includes(p)))
const results = computed(() =>
  [
    ...available(s.role).filter(a=>!term.value||(a.name+a.hint).includes(term.value)).map(a=>({name:a.name,type:'导航',to:a.path})),
    ...s.catalog.map((e) => ({
      name: e.title,
      type: '活动',
      to: '/events?id=' + e.id,
    })),
    ...s.venues.map((v) => ({
      name: v.name,
      type: '场馆',
      to: '/events?venue=' + encodeURIComponent(v.name),
    })),
    ...docs.value.map((d) => ({
      name: d.name || d.id,
      type: '文档',
      to: '/knowledge?scope=' + encodeURIComponent(d.scope) + '&id=' + d.id,
    })),
  ]
    .filter(
      (x) =>
        !term.value || x.type==='导航'|| x.name.toLowerCase().includes(term.value.toLowerCase()),
    )
    .slice(0, 40),
)
function go(to: string) {
  search.value = mobile.value = false
  router.push(to)
}
const viewport=ref(window.innerWidth)
const drawer=computed(()=>viewport.value<840 || (s.role==='student' && viewport.value>=1080))
const rail=ref<HTMLElement>()
function resized(){viewport.value=window.innerWidth;if(!drawer.value) mobile.value=false}
onMounted(()=>window.addEventListener('resize',resized))
onUnmounted(()=>window.removeEventListener('resize',resized))
watch(mobile,async open=>{
  await nextTick()
  if(open!==mobile.value)return
  if(open)rail.value?.querySelector<HTMLElement>('button.selected, nav button')?.focus()
  else document.querySelector<HTMLElement>('.menu-toggle')?.focus()
})
function compact() {
  if (drawer.value) mobile.value = !mobile.value
  else {
    collapsed.value = !collapsed.value
    localStorage.setItem('zx-compact', collapsed.value ? '1' : '0')
  }
}
function theme() {
  night.value = !night.value
  document.documentElement.classList.toggle('dark', night.value)
  localStorage.setItem('zx-theme', night.value ? 'dark' : 'light')
}
function key(e: KeyboardEvent) {
  if(mobile.value && e.key==='Escape'){mobile.value=false;return}
  if(mobile.value && e.key==='Tab'){
    const links=rail.value?.querySelectorAll<HTMLElement>('a,button:not([disabled])')
    if(links?.length && document.activeElement===links[e.shiftKey?0:links.length-1]){
      e.preventDefault();links[e.shiftKey?links.length-1:0].focus()
    }
    return
  }
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k' && s.user) {
    e.preventDefault()
    mobile.value=false
    search.value = !search.value
  }
}
watch(search, async (v) => {
  if (!v) return
  term.value = ''
  await nextTick()
  input.value?.focus()
  const uid = s.user
  try {
    const res = await fetch('/api/knowledge', {
      headers: await sessionHeaders(),
      cache: 'no-store',
    })
    if (res.ok && uid === s.user) docs.value = await res.json()
  } catch {
    /* navigation and campus data remain searchable */
  }
})
watch(
  () => [s.user, s.role],
  () => {
    identity.value++
    notice.value = false
    onlyUnread.value = false
    tabs.value = []
    docs.value = []
    if (s.user) s.load().catch(() => {})
  },
)
watch(
  () => [r.fullPath, s.user, s.role],
  () => {
    if (
      !s.user ||
      !pages.some((p) => p.path === r.path && p.path !== '/screen')
    )
      return
    try{remember(s.user,s.role,r.fullPath)}catch{}
    const active = tabs.value.find((t) => t.path === r.path)
    const entry = { path: r.path, title: section.value, to: r.fullPath }
    if (active) Object.assign(active, entry)
    else tabs.value.push(entry)
    mobile.value = false
  },
  { immediate: true },
)
function closeTab(path: string) {
  tabs.value = tabs.value.filter((t) => t.path !== path)
  if (r.path === path) go(tabs.value.at(-1)?.to || '/home')
}
async function logout() {
  await s.logout().catch(() => {})
  router.replace('/login')
}
const onlyUnread = ref(false),
  reading = ref(false)
const notices = computed(() =>
  s.notices.filter(
    (n) =>
      !/QA-[a-f0-9]{32}-|个人计划验证 ·/.test(n.body) &&
      !s.events.some(
        (e) => e.id === n.event_id && Number(e.public_catalog) === 0,
      ),
  ),
)
const unread = computed(() => notices.value.filter((n) => !Number(n.is_read)))
function eventName(id: number) {
  return s.catalog.find((e) => e.id === id)?.title
}
async function viewNotice(n: any) {
  if (reading.value) return
  const epoch = identity.value
  reading.value = true
  try {
    if (!Number(n.is_read)) {
      await http.post('/api/read', form({ id: n.event_id, notice: n.id }))
      if (epoch !== identity.value) return
      n.is_read = 1
    }
    if (eventName(n.event_id)) {
      notice.value = false
      go('/events?id=' + n.event_id)
    }
  } finally {
    reading.value = false
  }
}
async function inbox() {
  onlyUnread.value = false
  notice.value = true
  await s.load()
}
onMounted(() => window.addEventListener('keydown', key))
onUnmounted(() => window.removeEventListener('keydown', key))
</script>
<template>
  <el-config-provider :locale="zhCn"
    ><router-view v-if="['/login', '/screen'].includes(r.path)" />
    <div v-else class="shell" :class="{ compact: collapsed, mobile,learner:s.role==='student' }">
      <button
        v-if="mobile"
        class="veil" tabindex="-1"
        aria-label="关闭导航"
        @click="mobile = false"
      />
      <aside id="campus-nav" ref="rail" class="rail" :inert="drawer && !mobile" :aria-label="'主要导航'">
        <button v-if="mobile" class="close-nav" @click="mobile=false">关闭菜单</button>
        <a class="brand" href="#/home" @click="mobile=false"
          ><i class="brandmark"><img src="/assets/shore-mark.svg" width="38" alt=""/></i><b>{{ productName }}</b></a
        >
        <nav>
          <button
            v-for="p in primaryPages"
            :key="p.path"
            :title="p.label" :aria-label="p.label"
            :class="{ selected: r.path === p.path }"
            @click="go(p.path)"
          >
            <el-icon><component :is="icons[p.icon]" /></el-icon
            ><span>{{ p.label }}</span>
          </button>
          <details v-if="workPages.length" class="work-pages" :open="workPages.some(p=>p.path===r.path)">
            <summary aria-label="工作台"><el-icon><LayoutGrid/></el-icon><span>工作台</span></summary>
            <button v-for="p in workPages" :key="p.path" :aria-label="p.label" :class="{selected:r.path===p.path}" @click="go(p.path)">
              <el-icon><component :is="icons[p.icon]"/></el-icon><span>{{p.label}}</span>
            </button>
          </details>
        </nav>
        <div class="railfoot">
          <button aria-label="退出登录" @click="logout">
            <el-icon><SwitchButton /></el-icon><span>退出登录</span>
          </button>
        </div>
      </aside>
      <div class="workspace" :inert="mobile">
        <header class="top">
 <a class="wordmark" href="#/home"><i class="brandmark"><img src="/assets/shore-mark.svg" width="38" alt=""/></i>{{ productName }}</a>
 <nav v-if="s.role==='student'" class="coast-nav">
 <button v-for="p in allowed.filter(x=>!['/profile','/screen'].includes(x.path))" :key="p.path" :aria-current="r.path===p.path?'page':undefined" @click="go(p.path)">
 <component :is="icons[p.icon]" :size="18"/>{{({'/home':'首页','/map':'校园地图','/events':'活动','/knowledge':'资料','/chat':'小知','/apps':'应用'} as Record<string,string>)[p.path]||p.label}}
 </button></nav>
          <el-button
            text
            :icon="collapsed ? Expand : Fold"
            class="menu-toggle" aria-controls="campus-nav" :aria-expanded="drawer ? mobile : !collapsed" :aria-label="drawer ? '打开菜单' : '折叠菜单'"
            @click="compact"
          /><span class="crumb"
            >校园空间 <small>/</small> <b>{{ section }}</b></span
          ><span id="pocket-assistant"></span><InferenceBadge /><button class="quickfind" aria-label="搜索校园内容" @click="search = true">
            <el-icon><Search /></el-icon><span>搜索校园内容</span
            ><kbd>Ctrl K</kbd></button
          ><el-button
            circle
            text
            :icon="night ? Sunny : Moon"
            aria-label="切换主题"
            @click="theme"
          /><el-badge :value="unread.length" :hidden="!unread.length" :max="99">
            <el-button
              circle
              text
              :icon="Bell"
              aria-label="消息通知"
              @click="inbox" /></el-badge
          ><button
            class="avatar"
            :style="s.avatar?{padding:'0',overflow:'hidden',display:'flex',alignItems:'stretch'}:{}"
            :title="s.name+' · '+roleNames[s.role]" aria-label="进入个人中心"
            @click="go('/profile')"
          >
            <img v-if="s.avatar" :src="s.avatar" alt="" style="width:100%;height:100%;border-radius:50%;object-fit:cover">
            <template v-else>{{ Array.from(s.name || s.user || '知')[0] }}</template>
          </button>
        </header>
        <div class="tabs">
          <div
            v-for="t in tabs"
            :key="t.path"
            :class="{ active: r.path === t.path }"
          >
            <button @click="go(t.to)">{{ t.title }}</button
            ><button
              v-if="t.path != '/home'"
              aria-label="关闭标签"
              @click="closeTab(t.path)"
            >
              <Close />
            </button>
          </div>
        </div>
        <main class="content">
          <router-view v-slot="{ Component }"
            ><KeepAlive
              :key="identity"
              :max="9"
              :include="
                tabs.map(
                  (t) => t.path.charAt(1).toUpperCase() + t.path.slice(2),
                )
              "
              ><component v-if="r.path!=='/chat'" :is="Component" :key="r.path" /></KeepAlive
          ></router-view>
          <AssistantDock v-if="s.user" :key="'assistant'+identity"/>
        </main>
      </div>
      <el-dialog
        v-model="search"
        title="全局搜索"
        width="min(580px,94vw)"
        @opened="input?.focus()"
        ><el-input
          ref="input"
          v-model="term"
          size="large"
          :prefix-icon="Search"
          placeholder="搜索活动、场馆、私有文档或功能"
          @keyup.enter="results[0] && go(results[0].to)" />
        <div class="searchresults">
          <button v-for="x in results" :key="x.to" @click="go(x.to)">
            <span>{{ x.name }}</span
            ><small>{{ x.type }}</small
            ><ArrowRight /></button
          ><el-empty v-if="!results.length" description="没有匹配结果" /></div
      ></el-dialog>
      <el-drawer v-model="notice" title="消息通知" size="min(450px,95vw)">
        <div class="switcher" aria-label="通知筛选">
          <button
            :aria-pressed="!onlyUnread"
            :class="{ active: !onlyUnread }"
            @click="onlyUnread = false"
          >
            全部
          </button>
          <button
            :aria-pressed="onlyUnread"
            :class="{ active: onlyUnread }"
            @click="onlyUnread = true"
          >
            未读（{{ unread.length }}）
          </button>
        </div>
        <el-skeleton v-if="s.busy" :rows="3" animated />
        <el-empty
          v-else-if="!(onlyUnread ? unread : notices).length"
          :description="onlyUnread ? '没有未读消息' : '暂无通知'"
        />
        <template v-else>
          <button
            class="notification-item"
            v-for="n in onlyUnread ? unread : notices"
            :key="n.id"
            :disabled="
              reading || (!eventName(n.event_id) && !!Number(n.is_read))
            "
            @click="viewNotice(n)"
          >
            <b>{{ eventName(n.event_id) || '历史通知' }}</b>
            <span>{{ n.body }}</span>
            <small
              >{{ Number(n.is_read) ? '已读' : '未读' }} ·
              {{
                eventName(n.event_id)
                  ? '查看活动 →'
                  : Number(n.is_read)
                    ? '活动暂不可查看'
                    : '标为已读'
              }}</small
            >
          </button>
        </template>
      </el-drawer>
    </div></el-config-provider
  >
</template>

<style scoped>
.notification-item {
  display: grid;
  width: 100%;
  gap: 6px;
  padding: 16px 0;
  text-align: left;
  line-height: 1.6;
  border-bottom: 1px solid var(--el-border-color);
  overflow-wrap: anywhere;
}
.notification-item span {
  font-size: 14px;
  color: var(--el-text-color-regular);
}
.notification-item small {
  color: var(--el-color-primary);
}
.notification-item:hover:not(:disabled) b {
  text-decoration: underline;
}
</style>

<style scoped>
.work-pages summary{cursor:pointer;display:flex;align-items:center;gap:10px;min-height:44px;padding-inline:12px}
.work-pages summary span::after{content:' ＋'}
.work-pages[open] summary span::after{content:' −'}
.work-pages button{width:100%}
</style>
