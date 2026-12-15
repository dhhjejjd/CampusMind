// Executed only in run_spring_checks.py's disposable two-node environment.
const { chromium } = require('playwright-core')
const fs = require('node:fs'),
  assert = require('node:assert/strict')
;(async () => {
  const url = process.env.CAMPUS_UI_URL,
    pw = JSON.parse(fs.readFileSync(process.env.CAMPUS_UI_ACCOUNTS)).club
  const writer = process.env.CAMPUS_SECOND_URL
  assert(
    writer && writer !== url,
    'test requires separate writer and viewer nodes',
  )
  const board = async () => await (await fetch(url + '/api/board')).json()
  const event = () =>
    board().then((b) => b.events.find((e) => e.title === '讲堂群空间导航验收'))
  const row = await event()
  assert(row, 'missing integration-test event')
  const auth = await fetch(url + '/api/auth/login', {
    method: 'POST',
    body: new URLSearchParams({ user: 'club', password: pw }),
  })
  const { token } = await auth.json()
  async function save(floor) {
    const res = await fetch(writer + '/api/v2/events/' + row.id + '/room', {
      method: 'PUT',
      headers: {
        Authorization: 'Bearer ' + token,
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({
        venue: row.place,
        revision: (await event()).revision,
        floor,
        room: floor ? '现场教室验证' : '',
      }),
    })
    assert.equal(res.status, 200)
  }
  const browser = await chromium.launch({
    executablePath: process.env.CAMPUS_BROWSER,
    headless: true,
  })
  try {
    const page = await browser.newPage()
    let updates = 0
    page.on('websocket', (socket) => {
      if (new URL(socket.url()).pathname === '/live')
        socket.on('framereceived', ({ payload }) => {
          if (payload === 'refresh') updates++
        })
    })
    await page.goto(url + '/screen')
    await page.getByText(/实时连接 · 最近同步/).waitFor()
    const twin = page.locator('.geoview')
    await page.locator('.tw-locations button').filter({hasText:row.title}).first().click()
    await twin.getByLabel('活动楼层').selectOption('2')
    const before = updates
    await save(2)
    await twin
      .locator('.matches button')
      .filter({ hasText: '现场教室验证' })
      .waitFor({ timeout: 8000 })
    assert(updates > before, 'missing WebSocket after room assignment')
    const assigned = updates
    await save(0)
    await twin
      .locator('.matches button')
      .filter({ hasText: '现场教室验证' })
      .waitFor({ state: 'detached', timeout: 8000 })
    assert(updates > assigned, 'missing WebSocket after room clear')
    console.log(
      'PASS node B assigns and clears classroom, node A receives both WebSocket frames and updates its floor view',
    )
  } finally {
    await browser.close()
  }
})().catch((e) => {
  console.error(e.message)
  process.exitCode = 1
})
