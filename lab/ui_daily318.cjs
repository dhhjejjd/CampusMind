/* Render the built blind-review profile with deterministic API fixtures. */
const { chromium } = require('playwright-core')
const http = require('node:http')
const fs = require('node:fs')
const path = require('node:path')

const root = path.resolve(__dirname, '../src/main/webapp')
const mime = { '.html': 'text/html; charset=utf-8', '.js': 'text/javascript', '.css': 'text/css', '.json': 'application/json', '.webp': 'image/webp', '.svg': 'image/svg+xml' }
const server = http.createServer((request, response) => {
  const pathname = decodeURIComponent(new URL(request.url, 'http://127.0.0.1').pathname)
  const target = path.resolve(root, '.' + pathname)
  if (!target.startsWith(root) || !fs.existsSync(target) || fs.statSync(target).isDirectory()) {
    response.writeHead(404).end()
    return
  }
  response.writeHead(200, { 'Content-Type': mime[path.extname(target)] || 'application/octet-stream' })
  fs.createReadStream(target).pipe(response)
})

async function main() {
  await new Promise((resolve) => server.listen(0, '127.0.0.1', resolve))
  const port = server.address().port
  const now = Math.floor(Date.now() / 1000)
  const user = { user: 'demo', effective: 'demo', role: 'student', profile: { display_name: '演示同学', personalized: 1 }, grants: [] }
  const event = { id: 1, title: '晚间摄影交流', place: '图书馆东馆', phase: 'live', public_catalog: 1, starts: now + 3600, ends: now + 7200, deadline: now + 1800, register_at: now - 3600, booked: 8, arrived: 0, waiting: 0, capacity: 20, revision: 1, can_checkin: false }
  const state = { updated: Date.now(), events: [event], venues: [{ id: 'tdw-east', name: '图书馆东馆' }], mine: [{ event_id: 1, state: 'booked', expires: 0 }], notices: [], reviewNotes: [], moveTasks: [], moveReceipts: [], changes: [] }
  const browser = await chromium.launch({ executablePath: 'C:/Program Files/Google/Chrome/Application/chrome.exe', headless: true })
  try {
    const page = await browser.newPage({ viewport: { width: 1280, height: 900 } })
    await page.addInitScript(() => sessionStorage.setItem('zx-session', 'fixture-token'))
    await page.route('**/*', async (route) => {
      const url = new URL(route.request().url())
      if (!['127.0.0.1', 'localhost'].includes(url.hostname)) return route.abort()
      if (url.pathname === '/api/auth/me') return route.fulfill({ contentType: 'application/json', body: JSON.stringify(user) })
      if (url.pathname === '/api/auth/card') return route.fulfill({ contentType: 'application/json', body: JSON.stringify({ account: 'demo', revision: 1, name: '演示同学', avatar: '' }) })
      if (url.pathname === '/api/state') return route.fulfill({ contentType: 'application/json', body: JSON.stringify(state) })
      if (url.pathname === '/api/board') return route.fulfill({ contentType: 'application/json', body: JSON.stringify({ updated: state.updated, venues: state.venues, events: [event] }) })
      if (url.pathname === '/todo.jsp') return route.fulfill({ contentType: 'application/json', body: JSON.stringify({ now, tasks: [] }) })
      if (url.pathname === '/compat/personal-plan') return route.fulfill({ contentType: 'application/json', body: JSON.stringify({ revision: 1, eligible: true, preserve: true, gap: 15, avoidSteps: false, reviewedAt: now, saved: [], risks: {}, liveVersions: {} }) })
      if (url.pathname === '/study-help.jsp') return route.fulfill({ contentType: 'application/json', body: JSON.stringify({ now, revision: 1, items: [{ concept: 'hdfs', due_at: now - 10 }] }) })
      return route.continue()
    })
    await page.goto(`http://127.0.0.1:${port}/ui-dist/index.html?profile=blind-review#/home`, { waitUntil: 'networkidle' })
    await page.locator('.today-copilot').waitFor({ timeout: 15000 })
    const body = await page.locator('body').innerText()
    const title = await page.title()
    if (!body.includes('今日副驾驶') || !body.includes('时间窗推荐') || !body.includes('冲突预警') || !body.includes('复习笔记续读')) throw Error('daily copilot cards missing')
    if (!body.includes('示范学习分馆') || !body.includes('一键情境')) throw Error('blind profile venue or bubbles missing: '+body.slice(0,1200))
    const _t1 = Buffer.from('5ZSQ5bKb5rm+','base64').toString('utf8'), _t2 = Buffer.from('5Lit5Zu955+z5rK55aSn5a2m','base64').toString('utf8'); if (body.includes(_t1) || body.includes(_t2) || title.includes(_t1)) throw Error('school-specific copy leaked in blind-review')
    console.log(`PASS daily318 blind profile, title=${title}, cards=${await page.locator('.copilot-card').count()}, bubbles=${await page.locator('.copilot-bubbles button').count()}`)
  } finally {
    await browser.close()
    server.close()
  }
}

main().catch((error) => { console.error(error); server.close(); process.exit(1) })
