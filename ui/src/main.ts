import { createApp } from 'vue'
import { createPinia } from 'pinia'
import {
  ElBadge,
  ElAlert,
  ElCheckboxGroup,
  ElCollapse,
  ElCollapseItem,
  ElDatePicker,
  ElDropdown,
  ElDropdownItem,
  ElDropdownMenu,
  ElForm,
  ElFormItem,
  ElInputNumber,
  ElTabPane,
  ElTabs,
  ElTag,
  ElLoading,

  ElButton,
  ElCheckbox,
  ElDialog,
  ElDivider,
  ElDrawer,
  ElEmpty,
  ElIcon,
  ElInput,
  ElOption,
  ElPagination,
  ElProgress,
  ElRadioButton,
  ElRadioGroup,
  ElResult,
  ElSelect,
  ElSkeleton,
  ElStep,
  ElSteps,
  ElSwitch,
  ElTable,
  ElTableColumn,
  ElConfigProvider,
} from 'element-plus'

import 'element-plus/dist/index.css'
import 'element-plus/theme-chalk/dark/css-vars.css'
import App from './App.vue'
import { router } from './router'
import './style.css'
document.documentElement.classList.toggle(
  'dark',
  localStorage.getItem('zx-theme') === 'dark',
)
const app = createApp(App).use(createPinia()).use(router)
for (const component of [
  ElBadge,
  ElAlert,
  ElCheckboxGroup,
  ElCollapse,
  ElCollapseItem,
  ElDatePicker,
  ElDropdown,
  ElDropdownItem,
  ElDropdownMenu,
  ElForm,
  ElFormItem,
  ElInputNumber,
  ElTabPane,
  ElTabs,
  ElTag,
  ElLoading,

  ElButton,
  ElCheckbox,
  ElDialog,
  ElDivider,
  ElDrawer,
  ElEmpty,
  ElIcon,
  ElInput,
  ElOption,
  ElPagination,
  ElProgress,
  ElRadioButton,
  ElRadioGroup,
  ElResult,
  ElSelect,
  ElSkeleton,
  ElStep,
  ElSteps,
  ElSwitch,
  ElTable,
  ElTableColumn,
  ElConfigProvider,
])
  app.use(component)
import './experience.css'
import './shore.css'
import './access.css'
import './theme.css'
document.documentElement.classList.toggle('no-guide',localStorage.getItem('zx-guide')==='off')
app.mount('#app')
