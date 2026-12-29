// Run via live_limit.py, which owns the disposable Tomcat and the outer deadline.
const assert = require('node:assert/strict')
const http = require('node:http')
const { randomBytes } = require('node:crypto')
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
  // The HTTP filter rejects the ninth handshake from this address before
  // Tomcat upgrades it. The global cap remains independently unit-tested.
  const status = await new Promise((resolve, reject) => {
    const req = http.request({
      host: '127.0.0.1', port, path: '/live?initial=refresh', method: 'GET',
      headers: {
        Connection: 'Upgrade', Upgrade: 'websocket', 'Sec-WebSocket-Version': '13',
        'Sec-WebSocket-Key': randomBytes(16).toString('base64')
      }
    }, res => { res.resume(); res.on('end', () => resolve(res.statusCode)) })
    req.on('error', reject)
    req.end()
  })
  assert.equal(status, 429)
}

async function replaceClosedPeer() {
  // The client can observe close before the server runs @OnClose.
  for (let attempt = 0; attempt < 5; attempt++) {
    const peer = connect(true)
    await until(() => peer.messages.length || peer.closeCode !== null || peer.error, 'admission acknowledgement')
    if (peer.closeCode !== null || peer.error) {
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
  const active = Array.from({ length: 8 }, () => connect())
  await Promise.all(active.map(heartbeat))
  await expectFull()

  // A fresh empty H2 database has no outbox change to broadcast. The explicit
  // initial=refresh handshake is exercised when a replacement slot is opened
  // below, so this cap test must not depend on a scheduler race.
  await delay(100)
  await delay(100)
  const before = active.map(p => p.messages.length)
  active[0].socket.send('refresh')
  active[0].socket.send('unknown')
  await delay(500)
  // A committed H2 outbox row may legitimately broadcast refresh while this
  // assertion is running. The client messages above must not create a pong or
  // any other direct response, so ignore only the documented broadcast frame.
  const replies = active.flatMap((peer, index) =>
    peer.messages.slice(before[index]).filter(message => message !== 'refresh'))
  assert.deepEqual(replies, [], 'unexpected reply to ignored input')
  await Promise.all(active.map(heartbeat))

  const leaving = active.pop()
  leaving.socket.close(1000)
  await until(() => leaving.closeCode !== null, 'normal close')
  assert.equal(leaving.closeCode, 1000)
  active.push(await replaceClosedPeer())
  await Promise.all(active.map(heartbeat))
  await expectFull()
  await Promise.all(active.map(heartbeat))
  console.log('PASS /live per-IP cap, ignored input, slot reuse and ping/pong')
}

// A failed upgrade can leave an undici WebSocket in CLOSING even after its
// close event. Keep the first handshake/heartbeat assertion if cleanup also fails.
check().catch(error => {
  console.error(error)
  process.exitCode = 1
}).finally(async () => {
  for (const { socket } of peers) {
    if (socket.readyState < WebSocket.CLOSING) socket.close(1000)
  }
  // Undici may remain in CLOSING briefly after the server process is stopped.
  // Cleanup is best effort because the assertions above already closed the
  // admission and message-semantics checks.
  await delay(100)
}).catch(error => {
  console.error(error)
  process.exitCode = 1
})
