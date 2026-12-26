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
    if (!active || !navigator.onLine || failed.value === false || snapshotRetry) return
    const delay = Math.min(30000, 1000 * 2 ** Math.min(snapshotFailures++, 5))
    snapshotRetry = window.setTimeout(() => {
      snapshotRetry = 0
      refresh()
    }, delay)
  }
  async function refresh() {
    if (!enabled() || !navigator.onLine) return
    if (snapshotRetry) return
    dirty = true
    if (running || !active) return
    running = true
    try {
      while (dirty && active && navigator.onLine) {
        dirty = false
        abort = new AbortController()
        try {
          await snapshot(abort.signal)
          if (active && !abort.signal.aborted) {
            last.value = Date.now()
            failed.value = false
            snapshotFailures = 0
          }
        } catch {
          if (active && !abort.signal.aborted) failed.value = true
          // A burst of hints must not defeat the HTTP retry deadline.
          if (!abort.signal.aborted) {
            dirty = false
            break
          }
        }
      }
    } finally {
      running = false
      scheduleSnapshotRetry()
    }
  }
  function connect() {
    if (!active || ws || retry || !navigator.onLine) return
    const socket = new WebSocket(
      (location.protocol === 'https:' ? 'wss://' : 'ws://') +
        location.host +
        '/live?initial=refresh',
    )
    ws = socket
    socket.onopen = () => {
      if (!active || ws !== socket) return
      // An upgraded socket can still be closed with 1013. Only a valid
      // application frame proves admission and resets the retry counter.
      status.value = '连接中'
      pong = Date.now()
      ping = window.setInterval(() => {
        if (ws !== socket || socket.readyState !== WebSocket.OPEN) return
        if (Date.now() - pong > 36000) socket.close()
        else socket.send('ping')
      }, 15000)
    }
    socket.onmessage = (e) => {
      if (!active || ws !== socket || (e.data !== 'pong' && e.data !== 'refresh')) return
      attempt = 0
      status.value = '实时连接'
      if (e.data === 'pong') {
        pong = Date.now()
      } else refresh()
    }
    socket.onclose = (event) => {
      if (ws !== socket) return
      ws = undefined
      clearInterval(ping)
      if (!active || !navigator.onLine) return
      const full = event.code === 1013
      status.value = full ? '连接已满，定时同步' : '重连中'
      const delay = Math.min(30000, (full ? 5000 : 800) * 2 ** Math.min(attempt++, 6))
      retry = window.setTimeout(() => {
        retry = 0
        connect()
      }, delay + Math.random() * 500)
    }
    socket.onerror = () => socket.close()
  }
  function disconnect(cancelRetry = false) {
    clearInterval(ping)
    if (cancelRetry) {
      clearTimeout(retry)
      retry = 0
    }
    const socket = ws
    ws = undefined
    socket?.close()
  }
  function offline() {
    abort?.abort()
    clearTimeout(snapshotRetry)
    snapshotRetry = 0
    dirty = false
    disconnect()
    status.value = '离线，等待联网'
  }
  function online() {
    if (!active) return
    // Preserve a scheduled retry after a transient offline event. The retry
    // callback clears its handle before attempting the connection.
    if (retry) return
    refresh()
    connect()
  }
  onMounted(() => {
    clockTimer = window.setInterval(() => (clock.value = Date.now()), 1000)
    active = true
    window.addEventListener('offline', offline)
    window.addEventListener('online', online)
    if (navigator.onLine) online()
    else offline()
    poll = window.setInterval(refresh, 30000)
  })
  onUnmounted(() => {
    active = false
    window.removeEventListener('offline', offline)
    window.removeEventListener('online', online)
    clearInterval(clockTimer)
    abort?.abort()
    clearInterval(poll)
    clearTimeout(retry)
    clearTimeout(snapshotRetry)
    disconnect(true)
  })
  return { status, last, refresh, freshness }
}
