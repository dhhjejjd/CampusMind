/* Run with node ui/tests/actionCards325.cjs. Exercise the production card validator. */
const assert = require('node:assert/strict')
const esbuild = require('esbuild')

const source = esbuild.buildSync({
  entryPoints: ['ui/src/services/actionCards.ts'],
  bundle: true,
  platform: 'node',
  format: 'cjs',
  write: false,
})
const loaded = { exports: {} }
new Function('module', 'exports', source.outputFiles[0].text)(loaded, loaded.exports)

const { normalizedCards, requiresConfirmation } = loaded.exports
assert.equal(typeof normalizedCards, 'function')
assert.equal(typeof requiresConfirmation, 'function')

function message() {
  return {
    facts: [{ id: 42, title: '晚间摄影交流' }],
    actionCards: [{
      id: 'recommendation:42',
      kind: 'recommendation',
      title: '晚间摄影交流',
      summary: '与你的摄影兴趣匹配',
      requiresConfirmation: true,
      actions: [
        { id: 'open-42', type: 'openEvent', label: '查看活动', requiresConfirmation: false, target: '/events?id=42' },
        { id: 'calendar-42', type: 'addToCalendar', label: '加入日历', requiresConfirmation: true, target: 'event:42' },
        { id: 'booking-42', type: 'reviewBooking', label: '核对报名', requiresConfirmation: true, target: 'event:42' },
        { id: 'graph-42', type: 'openGraph', label: '查看关联', requiresConfirmation: false, target: '/chat?graph=1&event=42' },
      ],
    }],
  }
}

assert.equal(normalizedCards(message()).length, 1)

const cardTampered = message()
cardTampered.actionCards[0].requiresConfirmation = false
assert.deepEqual(normalizedCards(cardTampered), [])

const actionTampered = message()
actionTampered.actionCards[0].requiresConfirmation = false
actionTampered.actionCards[0].actions[1].requiresConfirmation = false
assert.deepEqual(normalizedCards(actionTampered), [])

assert.equal(requiresConfirmation([{ requiresConfirmation: false }]), false)
assert.equal(requiresConfirmation([{ requiresConfirmation: false }, { requiresConfirmation: true }]), true)

console.log('PASS Action Card confirmation is derived, validated and tamper-rejected')
