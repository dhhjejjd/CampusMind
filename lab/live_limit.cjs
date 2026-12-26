// Run via live_limit.py, which owns the disposable Tomcat and the outer deadline.
const assert = require('node:assert/strict')
const { setTimeout: delay } = require('node:timers/promises')

const port = Number(process.argv[2])
assert(Number.isInteger(port) && port > 0 && port <= 65535)
const peers = []

function connect(initial = false) {
  const socket = new WebSocket(`ws://127.0.0.1:${port}/live${initial ? '?initial=refresh' : ''}`)
  const peer = { socket, messages: [], closeCode: null, error: false }
  peers.push(peer)
  socket.onmessage = ({ data }) => peer.messages.push(data)
  socket.onerror = () => { peer.error = true }
  socket.onclose = ({ code }) => { peer.closeCode = code }
  return peer
}

async function until(condition, label) {
  const end = performance.now() + 5000
  while (!condition()) {
    assert(performance.now() < end, `Timeout waiting for ${label}`)
    await delay(15)
  }
}

async function heartbeat(peer) {
  await until(() => peer.socket.readyState !== WebSocket.CONNECTING, 'handshake')
  assert.equal(peer.socket.readyState, WebSocket.OPEN)
  const start = peer.messages.length
  peer.socket.send('ping')
  await until(() => peer.messages.slice(start).includes('pong') || peer.closeCode !== null, 'pong')
  assert.equal(peer.closeCode, null)
  assert.equal(peer.error, false)
  assert.deepEqual(peer.messages.slice(start).filter(m => m !== 'refresh'), ['pong'])
}

async function expectFull() {
  // Tomcat completes the upgrade before @OnOpen evaluates the cap.
  const extra = connect(true)
  await until(() => extra.closeCode !== null, 'over-capacity close')
  assert.equal(extra.closeCode, 1013)
  assert.deepEqual(extra.messages, [])
}

async function replaceClosedPeer() {
  // The client can observe close before the server runs @OnClose.
  for (let attempt = 0; attempt < 5; attempt++) {
    const peer = connect(true)
    await until(() => peer.messages.length || peer.closeCode !== null, 'admission acknowledgement')
    if (peer.closeCode === 1013) {
      assert.deepEqual(peer.messages, [])
      await delay(100)
      continue
    }
    assert.equal(peer.messages[0], 'refresh')
    return peer
  }
  assert.fail('slot not released after close')
}

async function check() {
  const active = Array.from({ length: 16 }, () => connect())
  await Promise.all(active.map(heartbeat))
  await expectFull()

  // Local H2 sends an initial outbox snapshot on its first observation.
  await until(() => active.some(p => p.messages.includes('refresh')), 'initial refresh')
  await delay(100)
  const before = active.map(p => p.messages.length)
  active[0].socket.send('refresh')
  active[0].socket.send('unknown')
  await delay(500)
  assert.deepEqual(active.map(p => p.messages.length), before, 'unexpected reply or broadcast')
  await Promise.all(active.map(heartbeat))

  const leaving = active.pop()
  leaving.socket.close(1000)
  await until(() => leaving.closeCode !== null, 'normal close')
  assert.equal(leaving.closeCode, 1000)
  active.push(await replaceClosedPeer())
  await Promise.all(active.map(heartbeat))
  await expectFull()
  await Promise.all(active.map(heartbeat))
  console.log('PASS /live 16 peers, 1013 twice, ignored input, slot reuse and ping/pong')
}

check().finally(async () => {
  for (const { socket } of peers) {
    if (socket.readyState < WebSocket.CLOSING) socket.close(1000)
  }
  await until(() => peers.every(p => p.socket.readyState === WebSocket.CLOSED), 'cleanup')
}).catch(error => {
  console.error(error)
  process.exitCode = 1
})
