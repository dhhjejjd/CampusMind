import { computed, ref, watch, type Ref } from 'vue'
import { ElMessageBox } from 'element-plus'
import { themes } from './places'
import { persist, preferences, syncState } from './preferences'

export function useChatPreferences(user: Readonly<Ref<string>>, q: Ref<string>) {
  const prefs = computed(() => preferences(user.value))
  const memoryOpen = ref(false)
  const memorySync = computed(() => syncState(user.value))
  function updatePreference(change: { interest?: string; gap?: number; paused?: boolean; quiet?: boolean }) {
    Object.assign(prefs.value, change); persist(user.value)
  }
  watch(user, () => { memoryOpen.value = false })
  const memoryHint = ref('')
  async function rememberPreference(input: string) {
    const chosen = themes.find((t) => input === '记住我喜欢' + t || input === '我喜欢' + t + '，帮我记住')
    const forget = /^忘掉我(的|之前设置的)(兴趣|兴趣偏好)$/.test(input)
    if (!chosen && !forget) { memoryHint.value = '可说“记住我喜欢摄影”或“忘掉我的兴趣”。一次设置一个主题。'; return }
    const uid = user.value
    if (!(await ElMessageBox.confirm((forget ? '移除兴趣偏好？' : '设置优先兴趣为“' + chosen + '”？会替换之前的兴趣。') + '开启同步时也会更新账号设置。', '小知记忆', { confirmButtonText: '确认修改' }).catch(() => false)) || uid !== user.value) return
    prefs.value.interest = chosen || ''; persist(uid)
    if (q.value === input) q.value = ''
    memoryHint.value = forget ? '已清除本机兴趣。' : '已记住你喜欢' + chosen + '。' + (prefs.value.paused ? '当前已暂停使用偏好。' : '')
  }

  return { prefs, memoryOpen, memorySync, memoryHint, updatePreference, rememberPreference }
}
