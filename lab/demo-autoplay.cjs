'use strict'

// node lab/demo-autoplay.cjs [--record] [--screenshots]
// Run only in a disposable local deployment. No intercepted replies or live accounts.
const assert = require('node:assert/strict')
const { spawnSync } = require('node:child_process')
const { randomUUID } = require('node:crypto')
const fs = require('node:fs')
const path = require('node:path')
const { chromium } = require('playwright-core')
const root = path.resolve(__dirname, '..')
const api = '/api/agent-workflows'
const output = path.join(root, 'competition/resilience/demo-autoplay-receipt.json')
const capture = process.argv.includes('--screenshots') && path.join(root, 'outputs/demo390')
const pause = ms => new Promise(resolve => setTimeout(resolve, ms))

async function seed(page, base, token, evidence) {
  const headers = { Authorization: 'Bearer ' + token }
  for (const c of evidence) {
    const url = base + '/api/knowledge/personal/' + randomUUID()
    const reply = await page.request.put(url, {
      params: { format: 'txt', expectedVersion: 0, name: c.clauseId + ' · ' + c.heading + ' · ' + c.article },
      headers, data: Buffer.from(c.text),
    })
    assert.equal(reply.status(), 202, 'upload graph extract')
    let ready = false
    for (let i = 0; i < 50; ++i) {
      const state = await page.request.get(url, { headers })
      assert.equal(state.status(), 200)
      if ((await state.json()).state === 'ready') { ready = true; break }
      await pause(200)
    }
    assert.ok(ready, 'portable index not ready')
  }
}

async function run(context) {
  const { base, user, password, evidence, question, setupMs, graphSha256 } = context
  assert.match(base, /^http:\/\/127\.0\.0\.1:\d+$/)
  const start = performance.now()
  const executablePath = [process.env.CAMPUS_BROWSER, process.env.CHROME_PATH,
    '/usr/bin/google-chrome', '/usr/bin/chromium',
    'C:/Program Files/Google/Chrome/Application/chrome.exe',
    'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'].find(x => x && fs.existsSync(x))
  const browser = await chromium.launch({ executablePath, headless: true })
  const scenes = [], errors = [], writes = []
  const page = await browser.newPage({ viewport: { width: 1440, height: 960 }, locale: 'zh-CN', serviceWorkers: 'block' })
  page.setDefaultTimeout(15000)
  const shot = async id => {
    if (capture) {
      fs.mkdirSync(capture, { recursive: true })
      await page.screenshot({ path: path.join(capture, id + '.png') })
    }
  }
  const pass = async (id, fields = {}) => {
    await shot(id)
    scenes.push({ id, passed: true, ...fields })
    console.log('PASS', id)
  }
  const btn = name => page.getByRole('button', { name, exact: true })
  const transcript = page.locator('.conversation')
  const panel = page.locator('.agent-workflow-panel')
  const briefing = page.locator('.daily-briefing')
  const group = panel.locator('.workflow-batch')
  const composer = page.locator('.composer textarea')
  async function response(method, pathname, trigger) {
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
  try {
    // A real screenshot, read twice by offline OCR. The same string is a command only in
    // the dedicated intake path. In the proof path it must leave the current batch untouched.
    const notice = await browser.newPage()
    await notice.setContent('<meta charset="utf-8"><style>body{margin:0}p{display:inline-block;margin:0;background:white;padding:32px;font:56px "Microsoft YaHei","Noto Sans CJK SC",sans-serif}</style><p>提醒我提交材料</p>')
    const image = { name: 'notice.png', mimeType: 'image/png', buffer: await notice.locator('p').screenshot() }
    await notice.close()
    const login = await page.request.post(base + '/api/auth/login', { form: { user, password } })
    assert.equal(login.status(), 200)
    const { token } = await login.json()
    assert.ok(token)
    await seed(page, base, token, evidence)
    await page.addInitScript(value => {
      sessionStorage.setItem('zx-session', value)
      localStorage.setItem('zx-guide', 'off')
    }, token)
    await page.route('**/*', r => new URL(r.request().url()).origin === base ? r.continue() : r.abort())
    page.on('pageerror', err => errors.push(err.name))
    page.on('request', r => {
      const p = new URL(r.url()).pathname
      if (p.startsWith(api) && r.method() === 'POST') writes.push(p.replace(/\/batches\/[^/]+/, '/batches/{id}'))
    })
    await page.goto(base + '/#/chat', { waitUntil: 'domcontentloaded' })
    await briefing.getByText(/暂无待处理事项/).waitFor()
    await btn('综合问答').click()
    const ask = async text => {
      const answer = await response('POST', '/api/ai/chat/stream', () => send(text))
      assert.equal(answer.type, 'done')
      return answer.data
    }
    const result = await ask(question)
    assert.equal(result.sources.length, 2)
    for (const c of evidence) {
      const source = result.sources.find(s => s.heading.includes(c.clauseId))
      assert.equal(source?.text, c.text)
      await transcript.getByRole('button', { name: new RegExp(c.clauseId) }).first().waitFor()
    }
    const refusal = await ask('火星采矿执照')
    assert.deepEqual(refusal.sources, [])
    assert.match(refusal.answer, /未找到匹配原文/)
    await transcript.getByText(/未找到匹配原文/).first().waitFor()
    await pass('rag-grounding-and-abstention', {
      mode: 'adaptive-graph-top2-then-portable-extract', clauseIds: evidence.map(c => c.clauseId),
      abstentionSources: refusal.sources.length,
    })
    await btn('问校园').click()
    await panel.waitFor()
    const batch = await response('POST', api + '/parse', () =>
      send('明天上午八点到十点高数课发烧请病假，并提醒我补交材料，然后报修南教楼空调漏水'))
    assert.equal(batch.state, 'draft')
    assert.deepEqual(batch.actions.map(x => x.kind), ['leave', 'todo', 'repair'])
    const guard = batch.actions[0].policyGuard
    assert.equal(guard.status, 'matched')
    assert.equal(guard.needsProof, true)
    const original = evidence.find(c => c.clauseId === 'B247-002')
    const clause = guard.clauses.find(c => c.clauseId === original.clauseId)
    assert.equal(clause.title, original.heading)
    assert.equal(clause.article, original.article)
    assert.equal(clause.snippet, original.text)
    const proof = panel.locator('.workflow-policy-guard.proof-required')
    await proof.getByText('B247-002').waitFor()
    assert.match(await proof.locator('.proof-note').innerText(), /二级甲等以上医院诊断/)
    const before = writes.length
    const [fileChooser] = await Promise.all([page.waitForEvent('filechooser'), btn('选择证明图片').click()])
    const checked = await response('POST', api + '/proof-text', () => fileChooser.setFiles(image))
    assert.equal(checked.recognizedText, '提醒我提交材料')
    assert.equal(await proof.locator('.proof-review blockquote').innerText(), checked.recognizedText)
    assert.deepEqual(writes.slice(before), [api + '/proof-text'])
    assert.equal(await group.locator('input:checked').count(), 0)
    await pass('policy-guard-leave-proof', { clauseId: clause.clauseId, needsProof: true, proofCreatedDraft: false })
    await btn('清除预览').click()
    await proof.locator('.proof-review blockquote').waitFor({ state: 'detached' })

    const toggle = briefing.locator('.daily-briefing-toggle')
    await toggle.click()
    assert.equal(await toggle.getAttribute('aria-expanded'), 'false')
    const daily = await response('GET', api + '/daily-briefing', () => toggle.click())
    assert.equal(daily.cards.length, 1)
    assert.equal(daily.cards[0].action.target, batch.batchId)
    assert.match(daily.cards[0].policyRef, /B247-002/)
    await briefing.locator('.daily-briefing-card small').filter({ hasText: 'B247-002' }).first().waitFor()
    await panel.locator('.workflow-toggle').click()
    const readBack = await response('GET', api + '/batches/' + batch.batchId, () => btn('核对这组事项').click())
    assert.equal(readBack.revision, batch.revision)
    await group.waitFor()
    assert.equal(await group.locator('input:checked').count(), 0)
    assert.deepEqual(writes.slice(before), [api + '/proof-text'])
    await pass('daily-briefing-review', { initialEmpty: true, cards: daily.cards.length, readOnly: true })

    const confirm = async () => response('POST', api + '/batches/' + batch.batchId + '/confirm',
      () => group.getByRole('button', { name: /一键确认所选事项/ }).click())
    const checks = group.getByRole('checkbox')
    assert.equal(await checks.count(), 3)
    await checks.nth(0).check()
    const partial = await confirm()
    assert.equal(partial.state, 'partially_submitted')
    assert.equal(partial.atomic, true)
    await group.getByText(/部分已确认/).first().waitFor()
    await checks.nth(1).check()
    await checks.nth(2).check()
    const done = await confirm()
    assert.equal(done.atomic, true)
    assert.equal(done.state, 'submitted')
    assert.deepEqual(done.actions.map(x => x.state), ['submitted', 'submitted', 'submitted'])
    assert.equal(done.revision, batch.revision + 2)
    await group.getByText(/已确认 · v3/).first().waitFor()
    await pass('composite-partial-and-atomic-confirm', { selections: [1, 2], finalState: done.state })

    await page.locator('.ask-tools button').filter({ hasText: '图片与资料' }).click()
    const [upload] = await Promise.all([page.waitForEvent('filechooser'), btn('上传图片转受控办事卡').click()])
    const ocr = await response('POST', api + '/parse-image', () => upload.setFiles(image))
    assert.equal(ocr.recognizedText, checked.recognizedText)
    assert.equal(ocr.workflow.kind, 'todo')
    assert.equal(ocr.workflow.state, 'draft')
    await panel.locator('.workflow-ocr blockquote').waitFor()
    assert.equal(await panel.locator('.workflow-ocr blockquote').innerText(), ocr.recognizedText)
    const saved = await response('POST', api + '/confirm', () => btn('确认并保存个人提醒').click())
    assert.equal(saved.state, 'submitted')
    assert.equal(saved.id, ocr.workflow.id)
    await pass('ocr-review-then-todo', { offlineOcr: true, textMatched: true, explicitlyConfirmed: true })

    const last = writes.length
    const [qa] = await Promise.all([
      page.waitForResponse(r => r.request().method() === 'POST' && new URL(r.url()).pathname === '/compat/student-chat'),
      send('请问病假需要什么证明，报修流程又是什么？'),
    ])
    assert.match(new URLSearchParams(qa.request().postData()).get('q'), /病假.*报修/)
    // The isolated stack has no cloud credentials or consent. Only routing is under test.
    assert.ok([403, 503].includes(qa.status()), 'expected an unavailable or unauthorized cloud chat')
    await page.locator('.composer button[type=submit]').waitFor()
    assert.equal(writes.length, last)
    await pass('policy-question-no-workflow-hijack', { workflowPosts: 0, checked: 'routing-only' })
    assert.deepEqual(errors, [])
    const browserMs = Math.round(performance.now() - start)
    const elapsedMs = setupMs + browserMs
    assert.ok(elapsedMs < 180000, 'rehearsal exceeded three minutes')
    return { schemaVersion: 2, generatedAtUtc: new Date().toISOString(),
      mode: 'local-war-tomcat-h2-portable-ai', syntheticFixture: true, mockedResponses: false,
      cloudGeneration: false, graphSha256, setupMs, browserMs, elapsedMs, scenes, workflowPosts: writes, passed: true }
  } catch (error) {
    await shot('failed').catch(() => {})
    throw error
  } finally {
    await browser.close()
  }
}

if (process.argv[2] === '--isolated') {
  run(JSON.parse(fs.readFileSync(0, 'utf8'))).then(receipt => {
    if (process.argv.includes('--record')) fs.writeFileSync(output, JSON.stringify(receipt, null, 2) + '\n')
    console.log(JSON.stringify({ scenes: receipt.scenes.length, elapsedMs: receipt.elapsedMs, passed: receipt.passed }))
  }).catch(error => { console.error(error); process.exitCode = 1 })
} else {
  const result = spawnSync(process.env.PYTHON || 'python', ['-B', 'lab/demo_stack.py', ...process.argv.slice(2)],
    { cwd: root, stdio: 'inherit' })
  if (result.error) throw result.error
  process.exitCode = result.status ?? 1
}
