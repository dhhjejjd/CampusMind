import { computed, watch, type Ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { useCampus } from './store'
import type { ActionCard, AgentAction } from './actionCards'
import { buildSingleEventIcsBlob } from './chatHelpers'
import { helpHandoff } from './helpHandoff'
import { download } from './http'

// Quick actions share one draft. Changes to its owner invalidate pending retries and attachments.
export function useChatComposer(options: {
  user: Readonly<Ref<string>>
  chatBusy: Readonly<Ref<boolean>>
  calendarOwner: Readonly<Ref<string>>
  focusId: Ref<number>
  mode: Ref<string>
  graph: Ref<boolean>
  q: Ref<string>
  retryText: Ref<string>
  toolsOpen: Ref<boolean>
  status: Ref<string>
  sources: Ref<{ text?: string } | null | undefined>
  send: () => void
  todo: (text: string) => boolean
  receiveDraft: (owner: string, text: string) => boolean
}) {
  const { user, chatBusy, calendarOwner, focusId, mode, graph, q, retryText,
    toolsOpen, status, sources, send, todo, receiveDraft } = options
  const s = useCampus()
  const router = useRouter()

  function clearComposer() {
    q.value = ''
    retryText.value = ''
    toolsOpen.value = false
    status.value = ''
  }
  watch(user, clearComposer)

  function inputKey(e: KeyboardEvent) {
    if (e.isComposing || e.key !== 'Enter' || e.shiftKey) return
    e.preventDefault()
    if (!e.repeat) send()
  }

  function fromHome(text: string) {
    if (!text || q.value.trim() || chatBusy.value || focusId.value || mode.value !== 'regular') return false
    q.value = text; void send(); return true
  }

  function draftSource() {
    const excerpt = String(sources.value?.text || '').trim().replace(/\s+/g, ' ').slice(0, 154)
    if (!excerpt || !todo('新建待办' + excerpt)) { ElMessage.info('请先处理正在编辑的待办'); return }
    sources.value = null
  }

  const localHelp = computed(() => (calendarOwner.value && mode.value === 'regular' && !graph.value ? helpHandoff(q.value) : null))
  function transferHelp() {
    if (chatBusy.value || !localHelp.value) return
    const draftText = localHelp.value.text
    if (draftText.length > 500) return ElMessage.info('学习求助最多 500 字，请先精简问题。')
    if (receiveDraft(calendarOwner.value, draftText)) clearComposer()
  }

  function askQuick(value: string) {
    if (q.value.trim()) return ElMessage.warning('请先发送或清空草稿')
    q.value = value; send()
  }
  function preview(id: number) {
    askQuick('帮我报名 #' + id)
  }
  function eventCalendar(id: number) {
    const event = s.events.find((row) => row.id === id && row.phase === 'live')
    if (!event) return ElMessage.warning('活动已变化，请重新核对')
    download(buildSingleEventIcsBlob(event, location.host), `活动-${event.id}.ics`)
    ElMessage.success('日历文件已生成，请在系统日历中确认导入')
  }
  function runActionCard(_card: ActionCard, action: AgentAction) {
    if (action.type === 'openEvent' || action.type === 'reviewSchedule' || action.type === 'openKnowledge') {
      void router.push(action.target)
      return
    }
    if (action.type === 'openGraph') {
      graph.value = true
      void router.replace({ path: '/chat', query: { graph: '1', event: action.target.split('event=')[1] || '' } })
      return
    }
    const id = Number(action.target.replace(/^event:/, ''))
    if (!Number.isInteger(id) || id <= 0) return
    if (action.type === 'addToCalendar') eventCalendar(id)
    if (action.type === 'reviewBooking') preview(id)
  }

  return { clearComposer, inputKey, fromHome, draftSource, localHelp, transferHelp, askQuick, preview, runActionCard }
}
