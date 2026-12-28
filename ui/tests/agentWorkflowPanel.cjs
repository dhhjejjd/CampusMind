'use strict'

// Run with node ui/tests/agentWorkflowPanel.cjs. No web server or external requests.
const assert = require('node:assert/strict')
const fs = require('node:fs')
const path = require('node:path')
const esbuild = require('esbuild')
const { chromium } = require('playwright-core')
const { parse, compileScript } = require('vue/compiler-sfc')

const root = path.resolve(__dirname, '../..')
const api = '/api/agent-workflows'
const entry = `
  import { createApp, h, KeepAlive } from 'vue'
  import { RouterView } from 'vue-router'
  import { router } from './router'
  import AssistantDock from './AssistantDock.vue'
  const app = createApp({
    render: () => [
      h(RouterView, null, {default: ({ Component, route }) =>
        h(KeepAlive, null, () => route.path === '/chat' ? null : Component)}),
      h(AssistantDock),
    ],
  })
  for (const name of ['el-input','el-button','el-checkbox','el-dialog','el-drawer']) {
    app.component(name, () => null)
  }
  app.config.errorHandler = error => { throw error }
  app.use(router)
  router.isReady().then(() => app.mount('#app'))
`

// Keep the real router, dock, chat, workflow panel, map and walking algorithm.
// Hold each API reply until the test explicitly delivers it, including out-of-order replies.
const substitutes = {
  './store': `
    const student = {user:'fixture', role:'student', init: async () => {}, synced: Date.now(),
      tickets:[], events:[], catalog:[], notices:[], venues:[]}
    export const useCampus = () => student
  `,
  './http': `
    window.requests = []
    const request = (method, url, body) => new Promise((resolve, reject) => {
      window.requests.push({method, url, body: JSON.parse(JSON.stringify(body ?? null)), resolve, reject})
    })
    export const token = () => true
    export const http = {
      get: url => url === '/student-chat.jsp' ? Promise.resolve({data:{threads:[]}}) : request('GET', url),
      post: (url, body) => request('POST', url, body),
    }
    export const download = () => {}, form = () => {}, frames = () => {}, sessionHeaders = () => ({})
  `,
  'element-plus': `
    export const ElMessage = {error() {}, success() {}, warning() {}, info() {}}
    export const ElMessageBox = {}
  `,
  './GeoScene': `
    export function draw(host, geo, route, focus) {
      host.dataset.destination = focus
      host.dataset.nodes = route.length
      return {dispose() {}, setRoute() {}, focus() {}, updateStats() {}}
    }
  `,
}

async function bundle() {
  const built = await esbuild.build({
    stdin: {contents: entry, resolveDir: path.join(root, 'ui/src')},
    bundle: true, write: false, platform: 'browser',
    define: { 'process.env.NODE_ENV': '"production"', __VUE_OPTIONS_API__: 'true', __VUE_PROD_DEVTOOLS__: 'false' },
    plugins: [{name: 'vue-fixture', setup(build) {
      build.onResolve({filter: /^(?:\.\/(?:store|http|GeoScene)|element-plus)$/}, ({path}) =>
        ({path, namespace:'fixture'}))
      build.onLoad({filter: /.*/, namespace:'fixture'}, ({path}) => ({contents: substitutes[path]}))
      build.onLoad({filter: /\.vue$/}, ({path: filename}) => {
        if (!['AssistantDock.vue','Chat.vue','AgentWorkflowPanel.vue','Map.vue','CampusMap.vue'].includes(path.basename(filename))) {
          return {contents: 'export default () => null'}
        }
        const {descriptor, errors} = parse(fs.readFileSync(filename, 'utf8'), {filename})
        assert.deepEqual(errors, [])
        const script = compileScript(descriptor, {id:path.basename(filename), inlineTemplate:true})
        // Vue's async component loader uses the ES module marker to unwrap default.
        return {contents: script.content + '\nexport const __esModule = true', loader:'ts'}
      })
    }}],
  })
  return built.outputFiles[0].text
}

function draft(id, venue, state = 'draft', input = {
  kind:'space', query:'办理课程证明', purpose:'service_window', preferredVenue:venue,
  startsAt:Math.floor(Date.now() / 60000) * 60 + 7217, endsAt:Math.floor(Date.now() / 60000) * 60 + 9013,
}) {
  const {startsAt, endsAt} = input
  const candidates = ['讲堂群', '南教楼', '图书馆总馆'].map((name, i) => {
    const from = name === '南教楼' ? '讲堂群' : '南教楼'
    return {
      venue:name, label:'演示窗口 ' + name, resourceKey:'demo_window:' + i, startsAt, endsAt,
      route:{from, to:name}, boundary:name + '的说明',
      mapPath:'/map?view=3d&from=' + encodeURIComponent(from) + '&dest=' + encodeURIComponent(name),
    }
  })
  const selected = candidates.find(c => c.venue === venue)
  return {
    id, title:id, kind:'space', input, state, revision:state === 'draft' ? 1 : 2, expires:startsAt - 60,
    venue, resourceKey:selected.resourceKey, startsAt, endsAt,
    result:{candidates, selected, confirmationBlocked:false},
    trace:[], citations:[{clauseId:'demo-window-directory', text:'演示目录'}],
  }
}

async function run() {
  const code = await bundle()
  const executablePath = [process.env.CAMPUS_BROWSER, process.env.CHROME_PATH,
    '/usr/bin/google-chrome', '/usr/bin/chromium', 'C:/Program Files/Google/Chrome/Application/chrome.exe',
    'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'].find(f => f && fs.existsSync(f))
  const browser = await chromium.launch({executablePath, headless:true})
  try {
    const page = await browser.newPage()
    const errors = []
    page.setDefaultTimeout(5000)
    page.on('pageerror', e => { errors.push(e.message); console.error(e) })
    await page.addInitScript(() => Object.defineProperty(navigator, 'hardwareConcurrency', {value:4}))
    await page.route('**/*', route => {
      const url = new URL(route.request().url())
      if (url.origin === 'https://fixture.invalid' && url.pathname === '/') {
        return route.fulfill({contentType:'text/html', body:'<div id="app"></div><div id="pocket-assistant"></div>'})
      }
      if (url.origin === 'https://fixture.invalid' && url.pathname === '/assets/campus-geo.json') {
        return route.fulfill({path:path.join(root, 'src/main/webapp/assets/campus-geo-neutral.json')})
      }
      errors.push(url.pathname)
      return route.abort()
    })
    await page.goto('https://fixture.invalid/#/chat')
    await page.addScriptTag({content:code})
    let index = 0
    async function request(method, url = api) {
      const i = index++
      await page.waitForFunction(n => window.requests?.length > n, i)
      const sent = await page.evaluate(n => {
        const {method, url, body} = window.requests[n]
        return {method, url, body}
      }, i)
      assert.equal(sent.method, method)
      assert.equal(sent.url, url)
      return {
        body:sent.body,
        send: data => page.evaluate(([i, data]) => window.requests[i].resolve({data}), [i, data]),
        fail: () => page.evaluate(i => window.requests[i].reject(new Error('模拟请求失败')), i),
      }
    }
    const panel = page.locator('.agent-workflow-panel')
    const preview = panel.getByRole('button', {name:/生成预览|正在核对/})
    const history = panel.locator('.workflow-history')
    const result = panel.locator('.workflow-result')
    const candidate = name => panel.locator('.workflow-candidate').filter({has:page.getByText('演示窗口 ' + name, {exact:true})})
    const selected = () => panel.locator('.workflow-candidate[aria-pressed=true] b').allTextContents()
    const action = text => panel.locator('.workflow-actions button').filter({hasText:text})
    const confirm = action('确认')
    const route = action('地图')
    const record = title => history.locator('button').filter({hasText:title})
    const choose = title => record(title).click()
    const noRequests = async () => assert.equal(await page.evaluate(() => window.requests.length), index)
    async function checkRoute(name) {
      await route.click()
      const scene = page.locator('.geoview .space[data-destination]')
      await scene.waitFor({state:'attached'}) // The synthetic renderer has no canvas.
      assert.equal(new URL(page.url()).hash.split('?')[0], '#/map')
      assert.equal(await scene.getAttribute('data-destination'), name)
      assert(Number(await scene.getAttribute('data-nodes')) >= 2, 'walking route reaches the rendering layer')
      assert.deepEqual(await page.locator('.geoview .route select').evaluateAll(nodes => nodes.map(n => n.value)),
        [name === '南教楼' ? '讲堂群' : '南教楼', name])
      await page.goBack()
      await preview.waitFor()
    }
    const initial = await request('GET') // fetched on mount, even before opening the panel
    await panel.locator('.workflow-toggle').click()
    const natural = panel.getByLabel('一句话自然语言办事务')
    await natural.fill('帮我找明天上午南教楼附近能自习的空闲教室并规划 3D 路线')
    await panel.getByRole('button', {name:'解析为受控草稿'}).click()
    const parse = await request('POST', api + '/parse')
    assert.deepEqual(parse.body, {utterance:'帮我找明天上午南教楼附近能自习的空闲教室并规划 3D 路线'})
    const parsedInput = {
      kind:'space', query:'南教楼附近空闲教室', purpose:'classroom', preferredVenue:'南教楼',
      startsAt:Math.floor(Date.now() / 60000) * 60 + 7217,
      endsAt:Math.floor(Date.now() / 60000) * 60 + 9013,
    }
    const parsedDraft = draft('自然语言空间草稿', '南教楼', 'draft', parsedInput)
    await parse.send({
      parseMode:'live-llm', status:'draft', kind:'space', extractedSlots:parsedInput,
      missingFields:[], confidence:0.88, sourceMode:'deterministic-fallback', workflow:parsedDraft,
    })
    await (await request('GET')).send({workflows:[parsedDraft]})
    assert.match(await panel.getByRole('tab', {name:/空间/}).getAttribute('aria-selected'), /true/)
    assert.equal(await natural.inputValue(), '帮我找明天上午南教楼附近能自习的空闲教室并规划 3D 路线')
    assert.equal(await panel.getByLabel('自然语言需求').inputValue(), parsedDraft.input.query)
    assert.match(await result.textContent(), /大模型解析.*本地制度依据.*置信度 88%/s)

    await natural.fill('帮我找一间空闲教室')
    await panel.getByRole('button', {name:'解析为受控草稿'}).click()
    const clarify = await request('POST', api + '/parse')
    await clarify.send({
      parseMode:'deterministic-parser', status:'needs_clarification', kind:'space',
      extractedSlots:{query:'帮我找一间空闲教室'}, missingFields:['startsAt','endsAt'], confidence:0.51,
      clarification:'还需要补充：开始时间、结束时间。',
    })
    await panel.locator('.workflow-clarification').waitFor()
    assert.match(await panel.locator('.workflow-clarification').textContent(), /本地兜底解析.*开始时间.*结束时间/s)
    assert.equal(await panel.locator('.workflow-result:not(.workflow-clarification)').count(), 0)

    await panel.getByRole('tab', {name:/空间/}).click()
    await panel.getByLabel('自然语言需求').fill('校内办事窗口')
    await panel.getByLabel('类型').selectOption('service_window')
    const dates = await page.evaluate(() => {
      const local = value => new Date(value.getTime() - value.getTimezoneOffset() * 60000).toISOString().slice(0, 16)
      const first = new Date(Date.now() + 86400000)
      first.setMinutes(0, 0, 0)
      return [local(first), local(new Date(first.getTime() + 3600000))]
    })
    for (const [i, value] of dates.entries()) await panel.locator('input[type=datetime-local]').nth(i).fill(value)
    await preview.click()
    const first = await request('POST')
    assert.equal(first.body.kind, 'space')
    const a = draft('当前草稿', '南教楼', 'draft', first.body)
    const b = draft('历史草稿', '讲堂群')
    const submitted = draft('已确认', '南教楼', 'submitted')
    const withdrawn = draft('已撤回', '讲堂群', 'withdrawn')
    const expired = draft('已过期', '南教楼', 'expired')
    const rows = [a, b, submitted, withdrawn, expired]
    const snippet = {clauseId:'live-1', sourceMode:'live-ai', heading:'个人笔记', article:'第1页', text:'仅供演示的摘录'}
    a.sourceMode = 'live-ai'
    await first.send({...a, result:{...a.result,liveAiCitations:[snippet]}, citations:[...a.citations,snippet]})
    await (await request('GET')).send({workflows:rows})
    await history.locator('summary').click()
    await initial.send({workflows:[expired]})
    assert.deepEqual(await selected(), ['演示窗口 南教楼'])
    assert.equal(await record(b.title).count(), 1, 'late mount response cannot replace newer history')
    const details = result.locator('details')
    assert.equal(await details.count(), 2)
    assert.match(await details.first().textContent(), /1 条制度依据.*演示目录/)
    assert(!(await details.first().textContent()).includes(snippet.text))
    assert.match(await details.last().textContent(), /我的资料.*仅供参考.*仅供演示的摘录/s)
    await checkRoute(a.venue)
    await choose(b.title)
    assert.deepEqual(await selected(), ['演示窗口 讲堂群'], 'history owns the selection')
    assert(!(await result.textContent()).includes(snippet.text))
    await checkRoute(b.venue)
    await choose(a.title)
    assert.match(await result.textContent(), /生成时检索过我的资料/)
    assert(!(await result.textContent()).includes(snippet.text))
    await choose(b.title)

    // Changing a candidate must use the draft, including second precision, even with unrelated form edits.
    await panel.getByLabel('自然语言需求').fill('不应用于改选的内容')
    await panel.getByLabel('类型').selectOption('classroom')
    await panel.locator('input[type=datetime-local]').first().fill('')
    await candidate('图书馆总馆').click()
    const retry = await request('POST')
    assert.deepEqual(retry.body, {...b.input, preferredVenue:'图书馆总馆'})
    for (const button of [candidate('南教楼'), record(a.title), confirm, route, preview, panel.getByRole('tab').first()]) {
      assert(await button.isDisabled())
      await button.dispatchEvent('click') // also exercise the method guards
    }
    await noRequests()
    assert.deepEqual(await selected(), ['演示窗口 讲堂群'])
    await retry.fail()
    await result.locator('.workflow-warning').waitFor()
    assert.deepEqual(await selected(), ['演示窗口 讲堂群'])
    assert.equal(await confirm.count(), 0)
    await checkRoute(b.venue)

    await candidate('图书馆总馆').click()
    const change = await request('POST')
    assert.deepEqual(change.body, retry.body)
    // The requested venue became unavailable. Only the server's replacement may be confirmed.
    const c = draft('替代草稿', '南教楼', 'draft', change.body)
    c.result.candidates = c.result.candidates.filter(x => x.venue !== change.body.preferredVenue)
    await change.send(c)
    await (await request('GET')).send({workflows:[c, ...rows]})
    assert.deepEqual(await selected(), ['演示窗口 南教楼'])
    assert.match(await result.locator('.workflow-warning').textContent(), /图书馆总馆/)
    assert.match(await confirm.textContent(), /南教楼/)
    await checkRoute(c.venue)
    await candidate(c.venue).dispatchEvent('click')
    await noRequests()
    await confirm.click()
    const save = await request('POST', api + '/confirm')
    assert.deepEqual(save.body, {id:c.id, expectedRevision:1})
    await confirm.dispatchEvent('click')
    await candidate('讲堂群').dispatchEvent('click')
    await noRequests()
    await save.send({...c, state:'submitted', revision:2})
    await (await request('GET')).send({workflows:[c, ...rows]}) // stale list, already committed
    assert.equal(await record(c.title).count(), 0)
    assert.match(await result.textContent(), /submitted · v2/)
    await action('撤回').click()
    const undo = await request('POST', api + '/undo')
    assert.deepEqual(undo.body, {id:c.id, expectedRevision:2})
    await undo.send({...c, state:'withdrawn', revision:3})
    await (await request('GET')).fail()
    assert.match(await result.textContent(), /withdrawn · v3/)
    assert.equal(await action('撤回').count(), 0)

    for (const item of [submitted, withdrawn, expired]) {
      await choose(item.title)
      assert.equal(await confirm.count(), 0)
      assert(await candidate('图书馆总馆').isDisabled())
      await candidate('图书馆总馆').dispatchEvent('click')
      await noRequests()
    }
    await choose(b.title)
    await confirm.click()
    const conflict = await request('POST', api + '/confirm')
    assert.deepEqual(conflict.body, {id:b.id, expectedRevision:b.revision})
    await conflict.fail()
    const broken = draft('地点缺失', '讲堂群')
    delete broken.result.selected
    const inconsistent = draft('地点冲突', '讲堂群')
    inconsistent.venue = '南教楼'
    await (await request('GET')).send({workflows:[{...b, state:'submitted', revision:2}, broken, inconsistent]})
    await action('撤回').waitFor()
    assert.equal(await confirm.count(), 0, 'stale confirmation reconciles to newer revision')
    for (const item of [broken, inconsistent]) {
      await choose(item.title)
      assert.deepEqual(await selected(), [])
      assert.equal(await route.count(), 0)
      assert.equal(await confirm.count(), 0)
    }

    // Empty dates must not interfere with the eligibility branch.
    await panel.getByRole('tab', {name:/请假/}).click()
    for (const date of await panel.locator('input[type=datetime-local]').all()) await date.fill('')
    await preview.click()
    await noRequests()
    await panel.getByRole('tab', {name:/学业/}).click()
    await preview.click()
    const assessment = await request('POST')
    assert.equal(assessment.body.kind, 'eligibility')
    assert(!('startsAt' in assessment.body || 'endsAt' in assessment.body))
    await assessment.send({
      id:'eligibility', title:'学业自检', state:'draft', kind:'eligibility', revision:1, input:assessment.body,
      citations:[], trace:[], expires:a.expires, result:{confirmationBlocked:false, checklist:[]},
    })
    await (await request('GET')).send({workflows:[]})
    await confirm.waitFor()
    assert.equal(await route.count(), 0)
    await noRequests()
    assert.deepEqual(errors, [])
  } finally {
    await browser.close()
  }
}

run().then(() => console.log('PASS AgentWorkflowPanel: history, map routing, citations, retries, revisions, eligibility')).catch(e => {
  console.error(e)
  process.exitCode = 1
})
