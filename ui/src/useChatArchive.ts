import { computed, ref, watch, type ComputedRef, type Ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { form, http } from './http'

export function useChatArchive(opts: {
  user: ComputedRef<string>
  mode: Ref<string>
  staffMode: ComputedRef<boolean>
  role: ComputedRef<string>
  chatApi: ComputedRef<string>
  threads: Ref<any[]>
  tid: Ref<string>
  q: Ref<string>
  busy: Ref<boolean>
  loading: Ref<boolean>
  acting: Ref<boolean>
  fresh: () => void
  unpinContext: () => void
  reset: () => void
  history: () => Promise<void>
}) {
  const { user, mode, staffMode, role, chatApi, threads, tid, q, busy, loading, acting, fresh, unpinContext, reset, history } = opts

  const pinKey = computed(() => 'zx:pins:' + user.value + (staffMode.value ? ':' + role.value : ''))
  const pins = ref<string[]>([])
  watch(
    pinKey,
    (key) => {
      try {
        const ids = JSON.parse(localStorage.getItem(key) || '[]')
        pins.value = Array.isArray(ids) ? ids : []
      } catch {
        pins.value = []
      }
    },
    { immediate: true },
  )
  const recentThreads = computed(() =>
    [...threads.value].sort((a, b) => Number(pins.value.includes(b.id)) - Number(pins.value.includes(a.id))),
  )
  function pinThread() {
    const next = pins.value.includes(tid.value) ? pins.value.filter((t) => t !== tid.value) : [...pins.value, tid.value]
    try {
      localStorage.setItem(pinKey.value, JSON.stringify(next))
      pins.value = next
    } catch {
      ElMessage.error('无法保存本机偏好')
    }
  }

  const archive = ref(false),
    term = ref(''),
    searching = ref(false),
    searchError = ref(''),
    matches = ref<any[]>([]),
    managing = ref(false)
  let lookup = 0

  watch([term, archive], ([value, open], _, clean) => {
    const key = ++lookup
    matches.value = []
    searchError.value = ''
    searching.value = Boolean(open && value.trim())
    if (!searching.value) return
    const controller = new AbortController()
    const timer = setTimeout(async () => {
      try {
        const r = await http.post(chatApi.value, form({ action: 'searchHistory', term: value.trim() }), {
          signal: controller.signal,
        })
        if (key === lookup) matches.value = r.data.threads
      } catch {
        if (key === lookup) searchError.value = '无法查询历史，请重新输入搜索词'
      } finally {
        if (key === lookup) searching.value = false
      }
    }, 280)
    clean(() => {
      clearTimeout(timer)
      controller.abort()
    })
  })
  watch([mode, user], () => {
    archive.value = false
    term.value = ''
    matches.value = []
  })

  async function editThread(t: any, deleting: boolean) {
    if (managing.value || loading.value || busy.value || acting.value) return
    managing.value = true
    const currentUser = user.value
    try {
      let title = ''
      if (deleting) {
        await ElMessageBox.confirm(
          '将永久删除「' + t.title + '」的消息和报名预览。已办理的报名和票据不受影响。',
          '删除这段对话？',
          { type: 'warning', confirmButtonText: '永久删除', cancelButtonText: '保留' },
        )
      } else {
        const answer = await ElMessageBox.prompt('请输入 1 至 80 字的标题', '重命名对话', {
          inputValue: t.title,
          inputValidator: (v) => (!!v.trim() && v.trim().length <= 80) || '标题限 1 至 80 字',
          confirmButtonText: '保存',
          cancelButtonText: '取消',
        })
        title = answer.value.trim()
        if (title === t.title) return
      }
      if (currentUser !== user.value || !archive.value || busy.value || acting.value) return
      await http.post(
        chatApi.value,
        form({
          action: deleting ? 'deleteThread' : 'renameThread',
          thread: t.id,
          stamp: String(t.updated_at),
          revision: String(t.revision),
          confirmed: deleting ? 'yes' : 'no',
          title,
        }),
      )
      if (currentUser !== user.value) return
      if (deleting) {
        pins.value = pins.value.filter((x) => x !== t.id)
        try {
          localStorage.setItem(pinKey.value, JSON.stringify(pins.value))
        } catch {}
        if (t.id === tid.value) {
          const input = q.value
          fresh()
          q.value = input
        }
      }
      term.value = ''
      matches.value = []
      threads.value = threads.value.filter((x) => x.id !== t.id)
      ElMessage.success(deleting ? '对话已删除' : '标题已更新')
      await history()
    } catch (e) {
      if (e !== 'cancel' && e !== 'close') {
        ElMessage.error('修改未完成，请刷新会话列表后重试')
        term.value = ''
        await history()
      }
    } finally {
      managing.value = false
    }
  }

  function reopen(id: string) {
    if (busy.value || loading.value || acting.value) return
    archive.value = false
    term.value = ''
    tid.value = id
    unpinContext()
    reset()
  }

  return {
    pins,
    recentThreads,
    pinThread,
    archive,
    term,
    searching,
    searchError,
    matches,
    managing,
    editThread,
    reopen,
  }
}
