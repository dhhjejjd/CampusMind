'use strict'
// Drive the production clients with deterministic socket events and virtual timers.
const assert = require('node:assert/strict')
const fs = require('node:fs')
const vm = require('node:vm')
const { transformSync } = require('esbuild')

function fixture() {
  const sockets = [], timers = new Map(), intervals = new Map(), listeners = new Map()
  let serial = 0
  class Socket {
    static OPEN = 1
    constructor(url) {
      assert.equal(url, 'wss://demo.invalid/live?initial=refresh')
      sockets.push(this)
    }
    open() { this.readyState = 1; this.onopen?.() }
    send(message) { assert.equal(message, 'ping') }
    close(code = 1000) { this.readyState = 3; this.onclose({ code }) }
    frame(data) { this.onmessage({ data }) }
  }
  const env = {
    location: { protocol: 'https:', host: 'demo.invalid', search: '' },
    navigator: { onLine: true }, WebSocket: Socket, URLSearchParams,
    setTimeout(fn, ms) { timers.set(++serial, { fn, ms }); return serial },
    clearTimeout(id) { timers.delete(id) },
    setInterval(fn, ms) { intervals.set(++serial, { fn, ms }); return serial },
    clearInterval(id) { intervals.delete(id) },
    addEventListener(type, fn) { listeners.set(type, fn) },
    removeEventListener(type, fn) { if (listeners.get(type) === fn) listeners.delete(type) },
  }
  env.window = env
  function retry(base) {
    assert.equal(timers.size, 1, 'exactly one reconnect')
    const [id, { fn, ms }] = timers.entries().next().value
    assert(ms >= base && ms < base + 500, 'delay ' + ms + ', expected base ' + base)
    timers.delete(id)
    fn()
  }
  return { env, sockets, retry, timers, intervals, listeners }
}

async function screen() {
  const { env, sockets, retry, timers, intervals, listeners } = fixture()
  let mount, unmount, reads = 0, release, stalled = false, interrupted = false, failing = false
  const vue = {
    ref: value => ({ value }), computed: fn => ({ get value() { return fn() } }),
    onMounted(fn) { mount = fn }, onUnmounted(fn) { unmount = fn },
  }
  const source = fs.readFileSync('ui/src/useWebSocket.ts', 'utf8')
  const code = transformSync(source, { loader: 'ts', format: 'cjs' }).code
  const module = { exports: {} }
  vm.runInNewContext(code, { ...env, module, AbortController, require: id => {
    assert.equal(id, 'vue')
    return vue
  } })
  const tick = () => new Promise(resolve => setImmediate(resolve))
  const state = module.exports.useWebSocket(async (signal) => {
    reads++
    if (failing) throw Error('board unavailable')
    if (stalled) await new Promise((_, reject) => {
      signal.addEventListener('abort', () => { interrupted = true; reject(signal.reason) }, { once: true })
    })
    if (release === null) await new Promise(resolve => { release = resolve })
  })
  mount()
  await tick()
  for (const ms of [5000, 10000, 20000, 30000, 30000]) {
    const peer = sockets.at(-1)
    peer.open()
    peer.frame('ignored')
    assert.notEqual(state.status.value, '实时连接')
    peer.close(1013)
    assert.match(state.status.value, /定时同步/)
    env.navigator.onLine = false
    listeners.get('offline')()
    env.navigator.onLine = true
    listeners.get('online')()
    assert.equal(sockets.at(-1), peer, 'online must not skip a live retry')
    assert.equal(timers.size, 1, 'backoff timer must survive offline recovery')
    await tick()
    const before = reads
    Array.from(intervals.values()).find(t => t.ms === 30000).fn()
    await tick()
    assert.equal(reads, before + 1)
    retry(ms)
  }
  const active = sockets.at(-1)
  active.open()
  active.frame('pong')
  await tick()
  const before = reads
  release = null
  for (let i = 0; i < 100; i++) active.frame('refresh')
  assert.equal(reads, before + 1)
  release()
  await tick()
  assert.equal(reads, before + 2)
  failing = true
  active.frame('refresh')
  active.frame('refresh')
  await tick()
  const afterFailure = reads
  for (let i = 0; i < 100; i++) active.frame('refresh')
  await tick()
  assert.equal(reads, afterFailure)
  retry(1000)
  await tick()
  failing = false
  retry(2000)
  await tick()
  assert.equal(state.freshness.value, '数据正常')
  failing = true
  active.frame('refresh')
  await tick()
  failing = false
  retry(1000)
  await tick()
  active.close(1006)
  retry(800)
  const old = sockets.at(-1)
  old.open()
  stalled = true
  old.frame('refresh')
  env.navigator.onLine = false
  listeners.get('offline')()
  assert(interrupted, 'offline must abort an outstanding board read')
  stalled = false
  assert.equal(timers.size, 0)
  assert.match(state.status.value, /离线/)
  await tick()
  const offlineReads = reads
  env.navigator.onLine = true
  listeners.get('online')()
  assert.equal(reads, offlineReads + 1)
  const resumed = sockets.at(-1)
  assert.notEqual(old, resumed)
  resumed.open()
  resumed.frame('refresh')
  await tick()
  const resumedReads = reads
  old.frame('refresh')
  old.close(1013)
  await tick()
  assert.equal(reads, resumedReads)
  assert.equal(timers.size, 0)
  assert.equal(state.status.value, '实时连接')
  unmount()
  assert.equal(timers.size + intervals.size + listeners.size, 0)
}

function wall() {
  const { env, sockets, retry, timers, intervals } = fixture()
  vm.runInNewContext(fs.readFileSync('src/main/webapp/assets/public-overview.js', 'utf8'), env)
  let reads = 0
  const view = { ...env.PublicOverview.methods, control: new AbortController(), queueRead() { reads++ } }
  view.connectStream()
  for (const ms of [5000, 10000, 20000, 30000]) {
    const peer = sockets.at(-1)
    peer.open()
    peer.frame('ignored')
    assert(!view.streamConnected)
    peer.close(1013)
    assert.equal(view.streamConnected, false)
    view.stopStream()
    view.resume()
    assert.equal(sockets.at(-1), peer, 'visibility must not skip backoff')
    retry(ms)
  }
  const current = sockets.at(-1)
  current.open()
  const before = reads
  current.frame('refresh')
  assert(view.streamConnected)
  assert.equal(reads, before + 1)
  // A confirmed but silent half-open socket must be closed by the watchdog.
  view.streamPongAt = 0
  const pulse = Array.from(intervals.values()).find(t => t.ms === 15000)
  assert(pulse, 'public stream heartbeat is scheduled')
  pulse.fn()
  assert.equal(current.readyState, 3)
  retry(2500)
  const silent = sockets.at(-1)
  silent.open()
  silent.frame('ignored')
  retry(10000)
  assert.equal(silent.readyState, 3)
  retry(5000)
  sockets.at(-1).close(1013)
  view.control.abort()
  view.stopStream()
  assert.equal(timers.size, 0)
}

screen().then(() => {
  wall()
  console.log('PASS screen and wall: 1013 backoff, polling, coalescing, offline recovery, stale callbacks, cleanup')
}).catch(error => { console.error(error); process.exitCode = 1 })
