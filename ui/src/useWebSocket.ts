import { onMounted, onUnmounted, ref, computed } from 'vue'
export function useWebSocket(
  snapshot: (signal: AbortSignal) => Promise<void>,
  enabled: () => boolean = () => true,
) {
  const status = ref('连接中'),
    last = ref(0)
  const failed = ref(false),
    clock = ref(Date.now())
  const freshness = computed(() =>
    failed.value
      ? '数据同步失败'
      : !last.value
        ? '等待数据'
        : clock.value - last.value > 45000
          ? '数据已过期'
          : '数据正常',
  )
  let clockTimer = 0
  let ws: WebSocket | undefined,
    retry = 0,
    snapshotRetry = 0,
    snapshotFailures = 0,
    ping = 0,
    poll = 0,
    attempt = 0,
    pong = 0,
    active = false,
    running = false,
    dirty = false,
    abort: AbortController | undefined
  function scheduleSnapshotRetry() {
    if (!active || failed.value === false || snapshotRetry) return
    const delay = Math.min(30000, 1000 * 2 ** Math.min(snapshotFailures++, 5))
    snapshotRetry = window.setTimeout(() => {
      snapshotRetry = 0
      refresh()
    }, delay)
  }
  async function refresh() {
    if (!enabled()) return
    if (snapshotRetry) {
      clearTimeout(snapshotRetry)
      snapshotRetry = 0
    }
    dirty = true
    if (running || !active) return
    running = true
    try {
      while (dirty && active) {
        dirty = false
        abort = new AbortController()
        try {
          await snapshot(abort.signal)
          if (active) {
            last.value = Date.now()
            failed.value = false
            snapshotFailures = 0
          }
        } catch {
          if (active) failed.value = true
        }
      }
    } finally {
      running = false
      scheduleSnapshotRetry()
    }
  }
  function connect() {
    if (!active) return
    ws = new WebSocket(
      (location.protocol === 'https:' ? 'wss://' : 'ws://') +
        location.host +
        '/live',
    )
    ws.onopen = () => {
      attempt = 0
      status.value = '实时连接'
      pong = Date.now()
      refresh()
      ping = window.setInterval(() => {
        if (Date.now() - pong > 36000) ws?.close()
        else ws?.send('ping')
      }, 15000)
    }
    ws.onmessage = (e) => {
      if (e.data === 'pong') {
        pong = Date.now()
        status.value = '实时连接'
      } else if (e.data === 'refresh') refresh()
    }
    ws.onclose = () => {
      clearInterval(ping)
      if (!active) return
      status.value = '重连中'
      retry = window.setTimeout(
        connect,
        Math.min(30000, 800 * 2 ** attempt++) + Math.random() * 500,
      )
    }
    ws.onerror = () => ws?.close()
  }
  onMounted(() => {
    clockTimer = window.setInterval(() => (clock.value = Date.now()), 1000)
    active = true
    refresh()
    connect()
    poll = window.setInterval(refresh, 30000)
  })
  onUnmounted(() => {
    active = false
    clearInterval(clockTimer)
    abort?.abort()
    clearInterval(ping)
    clearInterval(poll)
    clearTimeout(retry)
    clearTimeout(snapshotRetry)
    ws?.close()
  })
  return { status, last, refresh, freshness }
}
