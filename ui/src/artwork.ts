import { ref, onActivated, onDeactivated, onUnmounted } from 'vue'
import { sessionHeaders, http } from './http'
import { ElMessage, ElMessageBox } from 'element-plus'
export function useArtwork() {
  const versions = ref<Record<number, string>>({}),
    ready = ref(false),
    saving = ref(false)
  let generation = 0
  async function refresh() {
    const seq = ++generation
    try {
      const r = await fetch('/compat/event-desk?op=covers', {
        headers: await sessionHeaders(),
        cache: 'no-store',
      })
      if (!r.ok) throw Error()
      const items = await r.json()
      if (seq !== generation) return
      versions.value = Object.fromEntries(
        items.map((row: any) => [row.event_id, row.version]),
      )
      ready.value = true
    } catch {
      if (seq === generation) ready.value = false
    }
  }
  onActivated(refresh)
  function clear() {
    generation++
    versions.value = {}
    ready.value = false
  }
  onDeactivated(clear)
  onUnmounted(clear)
  async function upload(event: Event, id: number) {
    const input = event.target as HTMLInputElement,
      file = input.files?.[0]
    input.value = ''
    if (!file || saving.value || !ready.value) return
    if (!['image/jpeg', 'image/png'].includes(file.type) || file.size > 900000)
      return ElMessage.warning('请选择不超过 900 KB 的 JPEG 或 PNG 图片')
    const version = versions.value[id] || ''
    if (
      version &&
      !(await ElMessageBox.confirm(
        '确认替换当前活动的封面？',
        '更换封面',
      ).catch(() => false))
    )
      return
    saving.value = true
    try {
      const r = await http.post('/compat/event-desk', file, {
        params: { op: 'upload', id, version },
        headers: { 'Content-Type': file.type },
      })
      versions.value[id] = r.data.version
      ElMessage.success('封面已保存')
    } catch {
      await refresh()
    } finally {
      saving.value = false
    }
  }
  return { versions, ready, saving, upload, refresh }
}
