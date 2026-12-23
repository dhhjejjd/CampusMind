import { createRouter, createWebHashHistory } from 'vue-router'
import { useCampus } from './store'
import { token } from './http'
import {apps,available} from './applications'
const services=apps.filter(a=>['/wishes','/buddies','/shifts','/venues','/notices','/accounts','/security','/schedule','/guides'].includes(a.path))
export const pages = [
  {path:'/apps',label:'全部应用',icon:'LayoutGrid',component:()=>import('../views/Apps.vue')},
  ...services.map(a=>({path:a.path,label:a.name,icon:'LayoutGrid',roles:a.roles,component:()=>import('../views/ServicePage.vue')})),
  {
    path: '/home',
    label: '工作台',
    icon: 'House',
    component: () => import('../views/Home.vue'),
  },
  {
    path: '/events',
    label: '活动中心',
    icon: 'Calendar',
    component: () => import('../views/Events.vue'),
  },
  {
    path: '/planning',
    label: '活动筹备',
    icon: 'SetUp',
    roles: ['club', 'admin'],
    component: () => import('../views/Planning.vue'),
  },
  {
    path: '/knowledge',
    label: '我的隐私库',
    icon: 'FolderOpened',
    component: () => import('../views/Knowledge.vue'),
  },
  {
    path: '/chat',
    label: '活动助手',
    icon: 'ChatDotRound',
    component: () => import('../views/Chat.vue'),
  },
  { path:'/map',label:'校园地图',icon:'MapPin',component:()=>import('../views/Map.vue') },
  {
    path: '/screen',
    label: '实时大屏',
    icon: 'DataAnalysis',
    component: () => import('../views/Screen.vue'),
  },
  {
    path: '/ops',
    label: '运维中心',
    icon: 'Monitor',
    roles: ['system', 'admin'],
    component: () => import('../views/Ops.vue'),
  },
  {
    path: '/audit',
    label: '权限审计',
    icon: 'DocumentChecked',
    roles: ['system', 'auditor'],
    component: () => import('../views/Audit.vue'),
  },
  {
    path: '/profile',
    label: '个人中心',
    icon: 'User',
    component: () => import('../views/Profile.vue'),
  },
]
const entryLink=/^#\/?(invite|reset)\/([A-Za-z0-9_-]{2,32})\/([A-Za-z0-9_-]{43})$/.exec(location.hash)
if(entryLink){
 window.__zxEntry=entryLink.slice(1)
 history.replaceState(null,'','/#/login')
}
declare global { interface Window { __zxEntry?:string[] } }
export const router = createRouter({
  history: createWebHashHistory(),
  routes: [
    {
      path: '/',
      redirect: () => (location.pathname === '/screen' ? '/screen' : '/home'),
    },
    { path: '/login', component: () => import('../views/Login.vue') },
    ...Object.entries({'/tickets':'/events?wallet=1','/favorites':'/events?saved=1','/approval':'/events?tasks=1','/attendance':'/events?gate=1','/assistant':'/chat','/devices':'/profile','/organization/create':'/events?create=1','/operations':'/ops','/community':'/wishes'}).map(([path,redirect])=>({path,redirect})),
    {path:'/knowledge/:id',redirect:to=>({path:'/knowledge',query:{...to.query,id:to.params.id}})},
    {path:'/events/:id',redirect:to=>({path:'/events',query:{id:to.params.id}})},
    ...pages.map((p) => ({
      path: p.path,
      component: p.component,
      meta: { label: p.label, roles: 'roles' in p ? p.roles:undefined },
    })),
    {
      path: '/:pathMatch(.*)*',
      redirect: (to) =>
        to.path.match(/^\/event\/(\d+)$/)
          ? { path: '/events', query: { id: to.path.split('/')[2] } }
          : '/home',
    },
  ],
})
router.beforeEach(async (to) => {
  if (to.path === '/screen') return true
  if (!token())
    return (
      to.path === '/login' || { path: '/login', query: { next: to.fullPath } }
    )
  const s = useCampus()
  try {
    await s.init()
  } catch (e: any) {
    if ([401, 403].includes(e.response?.status)) s.clear()
    return to.path === '/login' || '/login'
  }
  if (to.path === '/login'){delete window.__zxEntry;return '/home'}
  if(services.some(a=>a.path===to.path)&&!available(s.role).some(a=>a.path===to.path))return '/apps'
  if (to.meta.roles && !(to.meta.roles as string[]).includes(s.role))
    return '/home'
  return true
})
window.addEventListener('zx-expired', () => {
  useCampus().clear()
  router.replace('/login')
})
