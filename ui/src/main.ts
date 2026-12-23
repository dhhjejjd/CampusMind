import { createApp, defineAsyncComponent } from 'vue'
import { createPinia } from 'pinia'
import {
  ElBadge,
  ElLoading,

  ElButton,
  ElCheckbox,
  ElDialog,
  ElDrawer,
  ElEmpty,
  ElIcon,
  ElInput,
  ElSkeleton,
  ElConfigProvider,
} from 'element-plus'

import 'element-plus/es/components/badge/style/css'
import 'element-plus/es/components/button/style/css'
import 'element-plus/es/components/checkbox/style/css'
import 'element-plus/es/components/config-provider/style/css'
import 'element-plus/es/components/dialog/style/css'
import 'element-plus/es/components/drawer/style/css'
import 'element-plus/es/components/empty/style/css'
import 'element-plus/es/components/icon/style/css'
import 'element-plus/es/components/input/style/css'
import 'element-plus/es/components/skeleton/style/css'
import 'element-plus/es/components/loading/style/css'
import 'element-plus/es/components/message/style/css'
import 'element-plus/es/components/message-box/style/css'
import 'element-plus/theme-chalk/dark/css-vars.css'
import App from './App.vue'
import { router } from './services/router'
import { loadCampusProfile, profileName } from './services/campusProfile'
import './assets/styles/style.css'
document.documentElement.classList.toggle(
  'dark',
  localStorage.getItem('zx-theme') === 'dark',
)
import './assets/styles/experience.css'
import './assets/styles/shore.css'
import './assets/styles/access.css'
import './assets/styles/theme.css'
document.documentElement.classList.toggle('no-guide',localStorage.getItem('zx-guide')==='off')

async function boot() {
  await loadCampusProfile().catch(() => undefined)
  document.documentElement.dataset.campusProfile = profileName()
  const app = createApp(App).use(createPinia()).use(router)
  for (const component of [
    ElBadge,
    ElLoading,

    ElButton,
    ElCheckbox,
    ElDialog,
    ElDrawer,
    ElEmpty,
    ElIcon,
    ElInput,
    ElSkeleton,
    ElConfigProvider,
  ])
    app.use(component)
  // Pagination pulls in Select and Popper. Load it only on lists with multiple pages.
  app.component('ElPagination', defineAsyncComponent(async () => {
    const [pagination] = await Promise.all([
      import('element-plus/es/components/pagination/index.mjs'),
      import('element-plus/es/components/pagination/style/css'),
    ])
    return pagination.ElPagination
  }))
  app.mount('#app')
  router.isReady().then(() => {
    window.dispatchEvent(new Event('campus-ready'))
  }).catch(() => window.dispatchEvent(new Event('campus-entry-error')))
}

void boot()
