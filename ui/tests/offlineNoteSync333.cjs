/* Run with node ui/tests/offlineNoteSync333.cjs. Exercise account-bound offline note draining. */
const assert = require('node:assert/strict')
const esbuild = require('esbuild')
const fs = require('node:fs')

const storage = new Map()
global.localStorage = {
  getItem: key => storage.has(key) ? storage.get(key) : null,
  setItem: (key, value) => storage.set(key, String(value)),
  removeItem: key => storage.delete(key),
}
const source = esbuild.buildSync({
  entryPoints: ['ui/src/services/edgeRoute.ts'],
  bundle: true,
  platform: 'node',
  format: 'cjs',
  write: false,
})
const loaded = { exports: {} }
new Function('module', 'exports', source.outputFiles[0].text)(loaded, loaded.exports)
const {
  MAX_PENDING_NOTES_PER_ACCOUNT,
  drainPendingNotes,
  pendingNotes,
  queueNote,
  removePendingNote,
} = loaded.exports

async function main() {
  assert.equal(queueNote({ id: 'alice-1', uid: 'alice', body: 'first', baseRevision: 0 }), 'queued')
  assert.equal(queueNote({ id: 'alice-2', uid: 'alice', body: 'second', baseRevision: 0 }), 'queued')
  assert.equal(queueNote({ id: 'alice-1', uid: 'bob', body: 'bob record', baseRevision: 0 }), 'queued')
  let session = { uid: 'alice', token: 'token-a', grant: 'grant-a' }
  const sent = []
  const result = await drainPendingNotes(
    'alice',
    () => session,
    async (item, headers) => {
      sent.push({ id: item.id, headers })
      session = { uid: 'bob', token: 'token-b', grant: 'grant-b' }
    },
    id => removePendingNote(id, 'alice'),
  )
  assert.equal(result, 'account-changed')
  assert.deepEqual(sent.map(item => item.id), ['alice-1'])
  assert.deepEqual(sent[0].headers, {
    Authorization: 'Bearer token-a',
    'X-Campus-Grant': 'grant-a',
  })
  assert.deepEqual(pendingNotes('alice').map(item => item.id), ['alice-2'])
  assert.deepEqual(pendingNotes('bob').map(item => item.id), ['alice-1'])

  session = { uid: 'alice', token: 'token-a', grant: 'grant-a' }
  const conflictThenSuccess = await drainPendingNotes(
    'alice',
    () => session,
    async item => {
      if (item.id === 'alice-2') throw { response: { status: 409 } }
    },
    id => removePendingNote(id, 'alice'),
  )
  assert.equal(conflictThenSuccess, 'drained')
  assert.deepEqual(pendingNotes('alice'), [])
  assert.deepEqual(pendingNotes('bob').map(item => item.id), ['alice-1'])

  let wrongAccountSent = false
  assert.equal(
    await drainPendingNotes(
      'bob',
      () => session,
      async () => { wrongAccountSent = true },
      id => removePendingNote(id, 'bob'),
    ),
    'account-changed',
  )
  assert.equal(wrongAccountSent, false)

  for (let i = 0; i < MAX_PENDING_NOTES_PER_ACCOUNT; i += 1)
    assert.equal(queueNote({ id: `carol-${i}`, uid: 'carol', body: `draft ${i}`, baseRevision: 0 }), 'queued')
  assert.equal(queueNote({ id: 'carol-overflow', uid: 'carol', body: 'must stay in editor', baseRevision: 0 }), 'full')
  assert.equal(pendingNotes('carol').length, MAX_PENDING_NOTES_PER_ACCOUNT)
  assert.equal(pendingNotes('carol')[0].id, 'carol-0')
  assert.equal(pendingNotes('carol').some(item => item.id === 'carol-overflow'), false)
  assert.equal(queueNote({ id: 'carol-0', uid: 'carol', body: 'updated at capacity', baseRevision: 0 }), 'updated')
  assert.equal(pendingNotes('carol').length, MAX_PENDING_NOTES_PER_ACCOUNT)
  assert.equal(pendingNotes('carol').find(item => item.id === 'carol-0').body, 'updated at capacity')
  assert.equal(pendingNotes('carol').some(item => item.id === `carol-${MAX_PENDING_NOTES_PER_ACCOUNT - 1}`), true)

  const setItem = localStorage.setItem
  localStorage.setItem = key => {
    if (key === 'zx-edge-note-queue:v1') throw new Error('quota exceeded')
  }
  assert.equal(queueNote({ id: 'dave-1', uid: 'dave', body: 'keep this draft', baseRevision: 0 }), 'failed')
  assert.deepEqual(pendingNotes('dave'), [])
  localStorage.setItem = setItem

  const knowledge = fs.readFileSync('ui/src/views/Knowledge.vue', 'utf8')
  const importNote = knowledge.slice(knowledge.indexOf('function importNote'), knowledge.indexOf('async function previous'))
  assert.match(importNote, /const queued=queueNote\(/)
  assert.match(importNote, /if\(queued==='queued'\|\|queued==='updated'\)\{[\s\S]*?note\.value=''/)
  assert.match(importNote, /else if\(queued==='full'\)\{[\s\S]*?当前草稿已保留/)
  assert.match(importNote, /else\{[\s\S]*?ElMessage\.error[\s\S]*?当前草稿已保留/)
  console.log('PASS offline notes stay bound to their original account and session')
}

main().catch(error => {
  console.error(error)
  process.exitCode = 1
})
