'use strict'

// Capture 6 real rendered 1280x800 blind-review UI keyframes from an isolated local stack.
const assert = require('node:assert/strict')
const { randomUUID } = require('node:crypto')
const fs = require('node:fs')
const path = require('node:path')
const { chromium } = require('playwright-core')

const pause = ms => new Promise(resolve => setTimeout(resolve, ms))

async function seedKnowledge(page, base, token, evidence) {
  const headers = { Authorization: 'Bearer ' + token }
  for (const c of evidence) {
    const url = base + '/api/knowledge/personal/' + randomUUID()
    const reply = await page.request.put(url, {
      params: { format: 'txt', expectedVersion: 0, name: c.clauseId + ' · ' + c.heading + ' · ' + c.article },
      headers,
      data: Buffer.from(c.text),
    })
    assert.equal(reply.status(), 202, 'seed document upload')
    let ready = false
    for (let i = 0; i < 60; ++i) {
      const state = await page.request.get(url, { headers })
      assert.equal(state.status(), 200)
      if ((await state.json()).state === 'ready') { ready = true; break }
      await pause(200)
    }
    assert.ok(ready, 'portable knowledge index ready')
  }
}

async function main() {
  const context = JSON.parse(fs.readFileSync(0, 'utf8'))
  const { base, user, authSecret, evidence, question, outDir } = context
  assert.match(base, /^http:\/\/127\.0\.0\.1:\d+$/)
  fs.mkdirSync(outDir, { recursive: true })

  const executablePath = [
    process.env.CAMPUS_BROWSER,
    process.env.CHROME_PATH,
    '/usr/bin/google-chrome',
    '/usr/bin/chromium',
    'C:/Program Files/Google/Chrome/Application/chrome.exe',
    'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',
  ].find(x => x && fs.existsSync(x))

  const browser = await chromium.launch({
    executablePath,
    headless: true,
    args: ['--enable-webgl', '--ignore-gpu-blocklist', '--use-angle=swiftshader'],
  })

  try {
    const page = await browser.newPage({
      viewport: { width: 1280, height: 800 },
      deviceScaleFactor: 1,
      locale: 'zh-CN',
      serviceWorkers: 'block',
    })
    page.setDefaultTimeout(20000)

    // Render synthetic notice PNG for real offline EXIF-stripped OCR
    const notice = await browser.newPage({ viewport: { width: 640, height: 200 } })
    await notice.setContent(
      '<meta charset="utf-8"><style>body{margin:0}p{display:inline-block;margin:0;background:white;padding:32px;font:52px "Microsoft YaHei","Noto Sans CJK SC",sans-serif}</style><p>提醒我提交实验报告</p>'
    )
    const ocrImage = {
      name: 'synthetic-notice.png',
      mimeType: 'image/png',
      buffer: await notice.locator('p').screenshot(),
    }
    await notice.close()

    const login = await page.request.post(base + '/api/auth/login', {
      form: { user, password: authSecret },
    })
    assert.equal(login.status(), 200)
    const { token } = await login.json()
    assert.ok(token)
    await seedKnowledge(page, base, token, evidence)

    await page.addInitScript(value => {
      localStorage.setItem('campus-profile', 'blind-review')
      localStorage.setItem('zx-guide', 'off')
      sessionStorage.setItem('zx-session', value)
    }, token)
    await page.route('**/*', r => (new URL(r.request().url()).origin === base ? r.continue() : r.abort()))

    const api = '/api/agent-workflows'
    const btn = name => page.getByRole('button', { name, exact: true })
    const panel = page.locator('.agent-workflow-panel')
    const group = panel.locator('.workflow-batch')
    const composer = page.locator('.composer textarea')

    async function waitJson(method, pathname, trigger) {
      const [reply] = await Promise.all([
        page.waitForResponse(r => r.request().method() === method && new URL(r.url()).pathname === pathname),
        trigger(),
      ])
      assert.equal(reply.status(), 200, method + ' ' + pathname)
      return reply.json()
    }
    async function send(text) {
      await composer.fill(text)
      await page.locator('.composer button[type=submit]').click()
    }
    async function snap(filename, view = page) {
      await pause(250)
      await view.screenshot({ path: path.join(outDir, filename), fullPage: false })
      console.log('CAPTURED', filename)
    }

    async function scrollBelowNav(locator) {
      await page.locator('.el-message').first().waitFor({state:'hidden'})
      await pause(500)
      await locator.evaluate(el => {
        el.scrollIntoView({ block: 'start', behavior: 'instant' })
        for (let box = el.parentElement; box; box = box.parentElement) {
          if (box.scrollTop > 0) box.scrollBy({top: -76, behavior: 'instant'})
        }
      })
      await pause(400)
      const pos = await locator.boundingBox()
      assert.ok(pos.y >= 0 && pos.y < 400, JSON.stringify(pos))
    }

    await page.goto(base + '/?profile=blind-review#/chat', { waitUntil: 'domcontentloaded' })
    await page.locator('.daily-briefing').waitFor()
    // Ensure blind-review neutral profile is active
    const profileAttr = await page.evaluate(() => document.documentElement.dataset.campusProfile)
    assert.equal(profileAttr, 'blind-review')

    // Frame 03: Pure grounded Q&A without workflow hijacking
    assert.equal(await btn('问校园').getAttribute('aria-pressed'), 'true')
    const writes = []
    page.on('request', req => {
      if (req.method() === 'POST' && new URL(req.url()).pathname.startsWith(api)) writes.push(req.url())
    })
    const [plainQA] = await Promise.all([
      page.waitForResponse(r => r.request().method() === 'POST' && new URL(r.url()).pathname === '/compat/student-chat'),
      send('我只想了解规定，不要帮我请假。病假和缓考分别需要什么材料？')
    ])
    // No consent in the isolated profile. This checks the route, not a cloud answer.
    assert.match(new URLSearchParams(plainQA.request().postData()).get('q'), /不要帮我请假/)
    assert.ok([403, 503].includes(plainQA.status()))
    console.log('Default route verified, no cloud consent or workflow POST')
    assert.deepEqual(writes, [])
    await page.locator('.composer button[type=submit]').waitFor()
    await btn('综合问答').click()
    console.log('Checking cited answer')
    const qaData = await waitJson('POST', '/api/ai/chat/stream', () => send(question))
    assert.equal(qaData.type, 'done')
    await page.locator('.conversation').getByRole('button', { name: new RegExp(evidence[0].clauseId) }).first().waitFor()
    await page.evaluate(() => window.scrollTo({ top: 0, behavior: 'instant' }))
    assert.deepEqual(writes, [])
    await snap('03-anti-hijack-qa.png')

    // Frame 01: Composite 1-3 action batch partial confirmation (partially_submitted)
    await btn('问校园').click()
    await panel.waitFor()
    const batch = await waitJson('POST', api + '/parse', () =>
      send('明天上午八点到十点高数课发烧请病假，并提醒我补交材料，然后报修图书馆东馆研讨室灯光闪烁')
    )
    assert.equal(batch.state, 'draft')
    const checks = group.getByRole('checkbox')
    assert.equal(await checks.count(), 3)
    await checks.nth(0).check()
    const partial = await waitJson('POST', api + '/batches/' + batch.batchId + '/confirm', () =>
      group.getByRole('button', { name: /一键确认所选事项/ }).click()
    )
    assert.equal(partial.state, 'partially_submitted')
    assert.equal(partial.revision, batch.revision + 1)
    assert.equal(partial.actions.filter(a => a.state === 'submitted').length, 1)
    const stale = await page.request.post(base + api + '/batches/' + batch.batchId + '/confirm', {
      headers: { Authorization: 'Bearer ' + token },
      data: { expectedRevision: batch.revision, selectedIds: [batch.actions[1].id] },
    })
    assert.equal(stale.status(), 409, 'a stale confirmation must be refused')
    await group.getByText(/部分已确认/).first().waitFor()
    await scrollBelowNav(group)
    await snap('01-composite-partial-confirm.png')

    // Frame 02: Optimistic revision advancement & 1-click reversible undo
    const undone = await waitJson('POST', api + '/undo', () =>
      group.getByRole('button', { name: '撤回此项' }).first().click()
    )
    assert.equal(undone.state, 'withdrawn')
    assert.equal(undone.revision, partial.actions[0].revision + 1)
    await group.locator('header').getByText('v' + (partial.revision + 1), {exact:false}).waitFor()
    await group.getByText(/已撤回/).first().waitFor()
    await scrollBelowNav(group)
    await snap('02-undo-and-revision-guard.png')

    // Frame 04: EXIF-stripped offline OCR preview & human verification gate
    await page.locator('.ask-tools button').filter({ hasText: '图片与资料' }).click()
    const [uploadChooser] = await Promise.all([
      page.waitForEvent('filechooser'),
      btn('上传图片转受控办事卡').click(),
    ])
    const ocrDraft = await waitJson('POST', api + '/parse-image', () => uploadChooser.setFiles(ocrImage))
    assert.equal(ocrDraft.workflow.state, 'draft')
    await panel.locator('.workflow-ocr blockquote').waitFor()
    assert.equal(await panel.locator('.workflow-ocr blockquote').innerText(), ocrDraft.recognizedText)
    assert.equal(ocrDraft.workflow.kind, 'todo')
    await scrollBelowNav(panel.locator('.workflow-ocr'))
    await snap('04-offline-ocr-preview.png')

    // Frame 05: Space workflow direct linkage to 3D VenuePick_* & accessible walking route
    await panel.locator('#workflow-utterance').fill('帮我预约明天下午2点到4点图书馆东馆自习室')
    const spaceDraft = await waitJson('POST', api + '/parse', () =>
      panel.getByRole('button', { name: '解析为受控草稿' }).click()
    )
    assert.equal(spaceDraft.status, 'draft')
    assert.equal(spaceDraft.workflow.kind, 'space')
    assert.equal(spaceDraft.workflow.venue, '图书馆东馆')
    const open3dBtn = panel.getByRole('button', { name: '在 3D 地图查看路线' }).first()
    await open3dBtn.waitFor()
    const neutral = page.waitForResponse(r => new URL(r.url()).pathname === '/assets/campus-world-neutral.glb')
    await open3dBtn.click()
    await page.locator('.geoview .space-stage canvas').waitFor({ timeout: 20000 })
    const glb = await (await neutral).body()
    assert.equal(glb.toString('ascii', 0, 4), 'glTF')
    const mesh = JSON.parse(glb.toString('utf8', 20, 20 + glb.readUInt32LE(12)))
    assert.ok(mesh.nodes.some(n => n.name === 'VenuePick_LibraryEast'))
    await page.locator('.venue-brief-head strong').filter({hasText:/示范学习分馆/}).first().waitFor()
    await page.locator('.geoview [role=status]').waitFor({state:'hidden'})
    async function accessible(view) {
      const details = view.locator('.geoview details')
      if ((await details.getAttribute('open')) === null) await details.locator('summary').click()
      const stairs = details.locator('input[type=checkbox]')
      await stairs.check()
      assert.ok(await stairs.isChecked())
      await details.getByText(/米 · 步行/).waitFor()
      await view.locator('.pagetitle.map-title').scrollIntoViewIfNeeded()
      await view.evaluate(() => window.scrollTo({top:0,behavior:'instant'}))
    }
    await accessible(page)
    await pause(1800)
    await snap('05-3d-venue-route.png')

    // Frame 06: a new browser without WebGL must automatically render a route.
    const software = await chromium.launch({ executablePath, headless: true, args: ['--disable-webgl'] })
    try {
      const flat = await software.newPage({viewport:{width:1280,height:800},locale:'zh-CN',serviceWorkers:'block'})
      await flat.addInitScript(value => {
        localStorage.setItem('campus-profile', 'blind-review')
        localStorage.setItem('zx-guide', 'off')
        sessionStorage.setItem('zx-session', value)
      }, token)
      await flat.route('**/*', r => (new URL(r.request().url()).origin === base ? r.continue() : r.abort()))
      await flat.goto(page.url(), { waitUntil: 'domcontentloaded' })
      await flat.getByText(/无法使用三维视图，已恢复平面地图/).waitFor()
      await accessible(flat)
      await flat.locator('svg.space').waitFor()
      assert.ok(await flat.locator('svg.space polyline').evaluate(line => line.getTotalLength() > 0))
      await snap('06-mobile-or-fallback.png', flat)
    } finally { await software.close() }
  } finally {
    await browser.close()
  }
}

main().catch(err => {
  console.error(err)
  process.exitCode = 1
})
