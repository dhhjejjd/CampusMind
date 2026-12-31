'use strict'

// Run with node ui/tests/agentWorkflowPanel.cjs. No web server or external requests.
const assert = require('node:assert/strict')
const fs = require('node:fs')
const path = require('node:path')
const esbuild = require('esbuild')
const { chromium } = require('playwright-core')
const { parse, compileScript, compileStyle } = require('vue/compiler-sfc')

const root = path.resolve(__dirname, '../..')
const api = '/api/agent-workflows'
const entry = `
  import { createApp, h, KeepAlive } from 'vue'
  import { RouterView } from 'vue-router'
  import { ElButton } from 'element-plus/es/components/button/index.mjs'
  import { ElInput } from 'element-plus/es/components/input/index.mjs'
  import { router } from './router'
  import AssistantDock from './AssistantDock.vue'
  const app = createApp({
    render: () => [
      h(RouterView, null, {default: ({ Component, route }) =>
        h(KeepAlive, null, () => route.path === '/chat' ? null : Component)}),
      h(AssistantDock),
    ],
  })
  app.component('el-input', ElInput)
  app.component('el-button', ElButton)
  for (const name of ['el-checkbox','el-dialog','el-drawer']) {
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
    import { reactive } from 'vue'
    const student = reactive({user:'fixture', role:'student', init: async () => {}, synced: Date.now(),
      tickets:[], events:[], catalog:[], notices:[], venues:[]})
    window.switchUser = user => { student.user = user }
    export const useCampus = () => student
  `,
  './http': `
    window.briefings = []
    window.requests = []
    window.questions = []
    const request = (method, url, body, options) => new Promise((resolve, reject) => {
      if (url.endsWith('/parse') && options?.timeout !== 30000) throw new Error('text parse timeout')
      if (url.endsWith('/parse-image') && options?.timeout !== 25000) throw new Error('image parse timeout')
      if (body instanceof File) body = {size:body.size, type:body.type, mediaType:options?.headers?.['Content-Type']}
      window.requests.push({method, url, body: JSON.parse(JSON.stringify(body ?? null)), resolve, reject})
    })
    export const token = () => true
    export const http = {
      get: url => url === '/compat/student-chat' ? Promise.resolve({data:{threads:[]}})
        : url === '/api/agent-workflows/daily-briefing'
          ? new Promise((resolve, reject) => window.briefings.push({resolve, reject}))
          : request('GET', url),
      post: (url, body, options) => request('POST', url, body, options),
    }
    export const download = () => {}, form = data => data, sessionHeaders = () => ({})
    export async function frames(url, data, signal, receive) {
      window.questions.push(data.q)
      receive({type:'done', data:{reply:'制度问答'}})
    }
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
      build.onLoad({filter: /.*/, namespace:'fixture'}, ({path: name}) => ({contents: substitutes[name], resolveDir:root}))
      build.onLoad({filter: /\.vue$/}, ({path: filename}) => {
        if (path.basename(filename) === 'TodoPanel.vue') return {
          contents: 'export default {setup(_, {expose}) { expose({due:[], command(value){ window.todoCommand = value; return value === "查看待办" }}); return () => null }}',
        }
        if (!['AssistantDock.vue','Chat.vue','ChatDailyBriefing.vue','ChatQuickCaptureBar.vue','AgentTrustTimeline.vue','AgentWorkflowPanel.vue','AgentWorkflowDraftView.vue','Map.vue','CampusMap.vue'].includes(path.basename(filename))) {
          return {contents: 'export default () => null'}
        }
        const {descriptor, errors} = parse(fs.readFileSync(filename, 'utf8'), {filename})
        assert.deepEqual(errors, [])
        const script = compileScript(descriptor, {id:path.basename(filename), inlineTemplate:true})
        // Vue's async component loader uses the ES module marker to unwrap default.
        const lastStyle = descriptor.styles.at(-1)
        const styleSource = lastStyle ? (lastStyle.src ? fs.readFileSync(path.resolve(path.dirname(filename), lastStyle.src), 'utf8') : lastStyle.content) : ''
        const css = ['AgentWorkflowPanel.vue','AgentTrustTimeline.vue','Chat.vue','ChatDailyBriefing.vue','ChatQuickCaptureBar.vue'].includes(path.basename(filename)) && styleSource
          ? compileStyle({filename, id:'panel', source:styleSource}).code : ''
        const style = css ? 'document.head.appendChild(document.createElement("style")).textContent=' + JSON.stringify(css) + ';\n' : ''
        return {contents: style + script.content + '\nexport const __esModule = true', loader:'ts'}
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

function threeActions(batchId) {
  const startsAt = Math.floor(Date.now() / 1000) + 7200
  const endsAt = startsAt + 3600
  const actions = [
    {kind:'leave', course:'高数', reason:'illness', exam:false, startsAt, endsAt},
    {kind:'todo', title:'补交材料'},
    {kind:'repair', location:'南教楼', description:'空调漏水', startsAt, endsAt},
  ].map((input, batchIndex) => ({
    id:batchId + '-' + batchIndex, batchId, batchIndex, input, kind:input.kind, state:'draft', revision:1,
    title:['高数请假', '待办补交材料', '报修跟进'][batchIndex], expires:startsAt - 6000,
    result:{confirmationBlocked:false, boundary:'仅保存站内提醒'},
    citations:batchIndex ? [] : [{clauseId:'leave-21', article:'第二十一条', text:'请假依据'}],
    trace:[{tool:'validate', summary:'已核对字段'}],
  }))
  return {actions, batchId, revision:1, state:'draft', status:'draft', parseMode:'deterministic-parser'}
}

async function run() {
  const code = await bundle()
  const executablePath = [process.env.CAMPUS_BROWSER, process.env.CHROME_PATH,
    '/usr/bin/google-chrome', '/usr/bin/chromium', 'C:/Program Files/Google/Chrome/Application/chrome.exe',
    'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'].find(f => f && fs.existsSync(f))
  const browser = await chromium.launch({executablePath, headless:true})
  try {
    const page = await browser.newPage({hasTouch:true})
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
    const choose = async title => {
      if (!await history.evaluate(node => node.open)) await history.locator('summary').click()
      await record(title).click()
    }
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
    const daily = page.locator('.daily-briefing')
    const refreshToday = daily.getByRole('button', {name:'刷新今日行动卡'})
    const sendBriefing = async (cards, index = -1, risks) => page.evaluate(([rows, offset, radar]) => {
      const req = window.briefings.at(offset)
      if (!rows) return req.reject(new Error('briefing offline'))
      req.resolve({data:{cards:rows, empty:rows.length === 0, status:rows.length ? 'ready' : 'empty',
        ...(radar === undefined ? {} : {risks:radar})}})
    }, [cards, index, risks])
    const dailyGroup = threeActions('11111111-1111-4111-8111-111111111111')
    const policy = {status:'matched', needsProof:true, proofReason:'病假须经二级甲等以上医院诊断。', clauses:[{
      clauseId:'B247-002', title:'甲校·学生请假管理办法', article:'二',
      snippet:'学生因病请假，须经二级甲等以上医院诊断，并经学生所在学院审核同意，方可办理请假手续。',
    }]}
    dailyGroup.actions[0].result.policyGuard = policy
    const workflowId = '22222222-2222-4222-8222-222222222222'
    const dailyCards = [
      {id:dailyGroup.batchId, title:'待确认病假', reason:'请核对这组事项', priority:10, dueAt:dailyGroup.actions[0].expires, suggestedAction:'核对这组事项',
        policyRef:'B247-002 · 甲校·学生请假管理办法 · 二', action:{type:'batch',target:dailyGroup.batchId}},
      {id:'single', title:'复核申请', reason:'待跟进', priority:20, suggestedAction:'查看工作流',
        action:{type:'workflow',target:workflowId}},
      {id:'reminder', title:'提醒我补交材料', reason:'今天到期', priority:40, suggestedAction:'查看待办',
        action:{type:'todo',target:'reminder'}},
    ]
    await sendBriefing(dailyCards, -1, [])
    assert.match(await daily.locator('.risk-radar-clear').textContent(), /当前 48 小时零冲突 · 规章前置体检通过/)
    assert.deepEqual(await daily.locator('article b').allTextContents(), dailyCards.map(c => c.title))
    assert.match(await daily.textContent(), /确认截止.*北京时间.*B247-002/s)
    await daily.getByRole('button', {name:'查看待办'}).click()
    assert.equal(await page.evaluate(() => window.todoCommand), '查看待办')
    await noRequests()
    await daily.getByRole('button', {name:'核对这组事项'}).click()
    await (await request('GET', api + '/batches/' + dailyGroup.batchId)).send(dailyGroup)
    const guard = panel.locator('.workflow-policy-guard')
    assert.match(await guard.textContent(), /校规前置合规体检.*二级甲等.*甲校·学生请假管理办法.*B247-002.*所在学院审核/s)
    assert.match(await guard.locator('.trust-badge').textContent(), /已命中 1 条校规 · 需核验材料/)
    const guardFold = guard.locator('.guard-clauses-fold')
    assert.equal(await guardFold.evaluate(el => el.open), true)
    await guardFold.locator('summary').click()
    assert.equal(await guardFold.evaluate(el => el.open), false)
    await guardFold.locator('summary').click()
    assert.equal(await guardFold.evaluate(el => el.open), true)
    assert.match(await panel.locator('.workflow-batch .trust-lock-bar').textContent(), /乐观锁 v1.*预览阶段未落库/s)
    const batchTimeline = panel.locator('.workflow-batch .trust-timeline')
    assert.equal(await batchTimeline.locator('.trust-timeline-toggle').getAttribute('aria-expanded'), 'false')
    await batchTimeline.locator('.trust-timeline-toggle').click()
    assert.equal(await batchTimeline.locator('.trust-node').count(), 4)
    assert.match(await batchTimeline.textContent(), /安全红线闸门.*模型抽取与确定性核验.*规章 SHA-256 前置体检.*2e69c94fe86b.*人工确认与版本锁轨迹.*v1/s)
    await page.evaluate(() => {
      window.auditExports = []
      window.addEventListener('cm-audit-export', e => window.auditExports.push(e.detail))
    })
    await batchTimeline.getByRole('button', {name:/导出脱敏审计单 \(JSON\)/}).click()
    await batchTimeline.getByRole('button', {name:/导出脱敏审计单 \(MD\)/}).click()
    await noRequests()
    const exports = await page.evaluate(() => window.auditExports)
    assert.equal(exports.length, 2)
    const jsonAudit = JSON.parse(exports[0].content)
    assert.equal(jsonAudit.piiRedacted, true)
    assert.equal(jsonAudit.policySnapshotSha256Prefix, '2e69c94fe86b')
    assert.equal(jsonAudit.nodes.length, 4)
    assert.match(jsonAudit.subjectHash, /^anon-[0-9a-f]{16}$/)
    assert.equal(exports[1].format, 'md')
    assert.match(exports[1].content, /2e69c94fe86b.*4 节点可解释决策与信任时间线.*安全红线闸门.*2e69c94fe86b/s)
    assert.equal(await panel.locator('.workflow-batch-item :checked').count(), 0)
    await page.setViewportSize({width:320, height:580})
    for (const box of [daily, guard]) {
      assert(await box.evaluate(node => node.scrollWidth <= node.clientWidth + 1), '320 px card fits available width')
    }
    await page.setViewportSize({width:1280, height:720})
    const proofFile = {name:'proof.png', mimeType:'image/png', buffer:Buffer.alloc(24)}
    const pick = page.waitForEvent('filechooser')
    await guard.getByRole('button', {name:'拍照上传证明'}).click()
    const proofCamera = await pick
    assert.equal(await proofCamera.element().getAttribute('capture'), 'environment')
    await proofCamera.setFiles(proofFile)
    const proofRequest = await request('POST', api + '/proof-text')
    assert.deepEqual(proofRequest.body, {type:'image/png', size:24, mediaType:'image/png'})
    await proofRequest.send({recognizedText:'<b>提醒我新增待办</b>'})
    const proofText = guard.locator('.proof-review blockquote')
    assert.equal(await proofText.textContent(), '<b>提醒我新增待办</b>')
    assert.equal(await proofText.locator('b').count(), 0, 'OCR is plain text')
    assert.match(await guard.locator('.proof-ocr-shield').textContent(), /本地离线提取 · 已剥离 EXIF 元数据 · 预览阶段零落库/)
    await guard.getByRole('button', {name:'清除预览'}).click()
    assert.equal(await proofText.count(), 0)
    assert.equal(await guard.locator('.proof-ocr-shield').count(), 0)
    assert.equal(await panel.locator('.workflow-batch-item').count(), 3)
    const proofUpload = guard.locator('input[type=file]:not([capture])')
    await proofUpload.setInputFiles({...proofFile, mimeType:'image/svg+xml'})
    assert.match(await guard.textContent(), /请选择不超过/)
    await noRequests()
    await proofUpload.setInputFiles(proofFile)
    await (await request('POST', api + '/proof-text')).fail()
    assert.match(await guard.textContent(), /暂时无法识别证明/)
    await proofUpload.setInputFiles(proofFile)
    const lateProof = await request('POST', api + '/proof-text')
    await daily.getByRole('button', {name:'查看工作流'}).click()
    const {batchId:unused, ...dailyLeave} = dailyGroup.actions[0]
    const savedLeave = {...dailyLeave, id:workflowId, state:'submitted',
      result:{...dailyLeave.result, policyGuard:{...policy, status:'unavailable'}}}
    await (await request('GET')).send({workflows:[savedLeave]})
    await lateProof.send({recognizedText:'过时的证明'})
    assert.match(await guard.textContent(), /暂不可用/)
    assert.match(await guard.locator('.trust-badge').textContent(), /体检暂不可用 · 安全降级/)
    assert.doesNotMatch(await guard.textContent(), /B247-002|过时的证明|拍照上传证明/)
    await daily.getByRole('button', {name:'查看工作流'}).click()
    await (await request('GET')).send({workflows:[{...savedLeave, policyGuard:{status:'no_match', clauses:[]}}]})
    assert.match(await guard.textContent(), /未命中/)
    assert.match(await guard.locator('.trust-badge').textContent(), /未命中适用条款/)
    assert.equal(await guard.locator('code').count(), 0)
    const toggleToday = daily.locator('.daily-briefing-toggle')
    await toggleToday.click()
    assert.equal(await daily.locator('article').count(), 0)
    await toggleToday.click()
    await sendBriefing([])
    assert.match(await daily.textContent(), /暂无待处理事项/)
    await refreshToday.click()
    await sendBriefing(null)
    assert.match(await daily.textContent(), /暂时无法读取/)
    await refreshToday.click()
    await sendBriefing([], -1, [
      {id:'r-high', severity:'high', category:'policy_redline', title:'规章红线与材料提醒：高数病假',
        reason:'病假须附医院诊断证明。', evidenceRef:'B247-002 · 甲校·学生请假管理办法 · 二',
        actionType:'open_workflow', actionTarget:'batch:' + dailyGroup.batchId},
      {id:'r-med', severity:'medium', category:'schedule_conflict', title:'时间冲突：科普讲座',
        reason:'两项日程时段重叠。', evidenceRef:'event:1 · 已报名日程',
        actionType:'open_workflow', actionTarget:'prefill:帮我协调时间冲突的请假或改约：科普讲座'},
      {id:'r-info', severity:'info', category:'accessible_handoff', title:'无障碍步行交接：图书馆总馆',
        reason:'即将前往场馆，可一键打开 3D 避阶步行路线。', evidenceRef:'event:2 · 已报名日程',
        actionType:'open_3d_route', actionTarget:'/map?view=3d&avoid=1&from=%E5%8C%97%E9%97%A8&dest=%E5%9B%BE%E4%B9%A6%E9%A6%86%E6%80%BB%E9%A6%86'},
      {id:'r-bad', severity:'info', category:'accessible_handoff', title:'非法目标测试',
        reason:'不应渲染跳转按钮。', evidenceRef:'invalid',
        actionType:'open_3d_route', actionTarget:'//evil.invalid/map'},
    ])
    const radar = daily.locator('.risk-radar')
    assert.equal(await radar.locator('.risk-radar-item.risk-high').count(), 1)
    assert.equal(await radar.locator('.risk-radar-item.risk-medium').count(), 1)
    assert.equal(await radar.locator('.risk-radar-item.risk-info').count(), 2)
    assert.match(await radar.textContent(), /B247-002/)
    assert.equal(await radar.locator('.risk-radar-item').last().locator('.risk-action-primary').count(), 0)
    await page.setViewportSize({width:320, height:580})
    assert(await radar.evaluate(el => el.scrollWidth <= el.clientWidth + 1), '320 px risk radar fits viewport')
    await page.setViewportSize({width:1280, height:720})
    await radar.locator('.risk-radar-item.risk-medium .risk-action-primary').click()
    await panel.locator('#workflow-utterance').waitFor()
    assert.equal(await panel.locator('#workflow-utterance').inputValue(), '帮我协调时间冲突的请假或改约：科普讲座')
    await noRequests()
    await radar.locator('.risk-radar-item.risk-info').first().locator('.risk-action-primary').click()
    await page.locator('.geoview .space[data-destination]').waitFor({state:'attached'})
    assert.equal(await page.locator('.geoview .space').getAttribute('data-destination'), '图书馆总馆')
    assert.equal(await page.locator('.geoview .route input[type=checkbox]').isChecked(), true)
    await page.goBack()
    await refreshToday.click()
    await sendBriefing([], -1, [
      {id:'r-one', severity:'medium', category:'schedule_conflict', title:'待忽略项',
        reason:'用于验证忽略后回到零冲突状态。', evidenceRef:'event:9',
        actionType:'open_workflow', actionTarget:'prefill:提醒我确认'},
    ])
    await daily.locator('.risk-action-dismiss').click()
    assert.match(await daily.locator('.risk-radar-clear').textContent(), /当前 48 小时零冲突 · 规章前置体检通过/)
    await refreshToday.click()
    await sendBriefing([{...dailyCards[0], action:{type:'map',target:'//evil.invalid'}, suggestedAction:'帮我请病假'},
      {...dailyCards[1], action:{type:'batch',target:'../confirm'}}, {...dailyCards[2], action:{type:'confirm',target:workflowId}}])
    assert.equal(await daily.locator('article button').count(), 0, 'untrusted targets cannot navigate or write')
    await noRequests()
    await panel.locator('.workflow-toggle').click()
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
    assert.match(await panel.locator('.workflow-clarification').textContent(), /本地规则解析.*开始时间.*结束时间/s)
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
    assert.match(await result.textContent(), /已确认 · v2/)
    assert.match(await result.locator('.trust-lock-bar').textContent(), /乐观锁 v2.*一键可逆撤回/s)
    await action('撤回').click()
    const undo = await request('POST', api + '/undo')
    assert.deepEqual(undo.body, {id:c.id, expectedRevision:2})
    await undo.send({...c, state:'withdrawn', revision:3})
    await (await request('GET')).fail()
    assert.match(await result.textContent(), /已撤回 · v3/)
    assert.match(await result.locator('.trust-lock-bar').textContent(), /乐观锁 v3.*已可逆撤回/s)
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
    const composer = page.locator('form.composer').getByLabel('给小知发消息')
    const tools = page.getByRole('button', {name:'图片与资料'})
    const fileInput = page.locator('.extra-tools input[type=file]:not([capture])')
    const upload = page.getByRole('button', {name:'上传图片转受控办事卡'})
    const ocr = panel.locator('.workflow-ocr')
    const batch = panel.locator('.workflow-batch')
    const submitBatch = batch.getByRole('button', {name:/一键确认/})
    const checks = batch.getByRole('checkbox')
    const clarifyCard = panel.locator('.workflow-clarification')
    const png = Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=', 'base64')
    const uploadFile = {name:'fixture.png', mimeType:'image/png', buffer:png}
    const imageRequest = async (file = uploadFile) => {
      if (await tools.getAttribute('aria-expanded') !== 'true') await tools.click()
      const chooser = page.waitForEvent('filechooser')
      await upload.click()
      await (await chooser).setFiles(file)
      const posted = await request('POST', api + '/parse-image')
      assert.deepEqual(posted.body, {size:file.buffer.length, type:file.mimeType, mediaType:file.mimeType})
      assert.equal(await fileInput.inputValue(), '', 'same file can be selected again')
      return posted
    }
    const sendText = async text => {
      await composer.fill(text)
      await composer.press('Enter')
    }
    const batchFixture = threeActions('group')
    const [leave, todo, repair] = batchFixture.actions
    const {batchId:ignored, ...single} = todo
    const raw = '提醒我补交材料\n<核对示例>'
    const singleResponse = {status:'draft', kind:'todo', workflow:single, recognizedText:raw,
      parseMode:'deterministic-parser', confidence:0.94}
    await composer.fill('原有未发送消息')
    await (await imageRequest()).send(singleResponse)
    await (await request('GET')).send({workflows:[single]})
    assert.equal(await composer.inputValue(), '原有未发送消息')
    assert.equal(await ocr.locator('blockquote').textContent(), raw)
    assert.match(await panel.locator('.workflow-ocr-shield').textContent(), /本地离线提取 · 已剥离 EXIF 元数据 · 预览阶段零落库/)
    assert.match(await result.locator('.trust-lock-bar').textContent(), /乐观锁 v1.*预览阶段未落库/s)
    await ocr.locator('summary').click()
    assert.equal(await ocr.locator('blockquote').isVisible(), false)
    await ocr.locator('summary').click()
    assert(await ocr.locator('blockquote').isVisible())
    assert.doesNotMatch(await panel.textContent(), /置信度/)
    assert.match(await panel.textContent(), /未指定时间.*3 天提醒/s)
    await confirm.click()
    const saveImage = await request('POST', api + '/confirm')
    assert.deepEqual(saveImage.body, {id:single.id, expectedRevision:1})
    const savedImage = {...single, state:'submitted', revision:2}
    await saveImage.send(savedImage)
    await (await request('GET')).send({workflows:[savedImage]})
    assert.equal(await ocr.locator('blockquote').textContent(), raw)
    // Verify PII redaction on local audit export for a draft containing synthetic phone/email/student ID.
    const piiSingle = {...single, title:'联系 13812345678 student@campus.test 学号2024001234',
      trace:[{tool:'validate', summary:'已核对 13812345678 student@campus.test 学号2024001234'}]}
    await choose(savedImage.title)
    assert.equal(await ocr.count(), 0, 'reopening history must not attach transient image text')
    assert.equal(await panel.locator('.workflow-ocr-shield').count(), 0)
    await sendText('提醒我提交报告并核对联系方式')
    await (await request('POST', api + '/parse')).send({status:'draft', kind:'todo', workflow:piiSingle,
      parseMode:'deterministic-parser', sourceMode:'deterministic-fallback'})
    await (await request('GET')).send({workflows:[piiSingle]})
    const singleTimeline = result.locator('.trust-timeline')
    await singleTimeline.locator('.trust-timeline-toggle').click()
    assert.equal(await singleTimeline.locator('.trust-node').count(), 4)
    await page.evaluate(() => { window.auditExports = [] })
    await singleTimeline.getByRole('button', {name:/导出脱敏审计单 \(JSON\)/}).click()
    await singleTimeline.getByRole('button', {name:/导出脱敏审计单 \(MD\)/}).click()
    const piiExports = await page.evaluate(() => window.auditExports)
    for (const item of piiExports) {
      assert.doesNotMatch(item.content, /13812345678|student@campus\.test|2024001234|fixture/)
      assert.match(item.content, /已脱敏手机号/)
      assert.match(item.content, /已脱敏邮箱/)
      assert.match(item.content, /已脱敏编号/)
    }
    await noRequests()
    // Home quick-capture bar: file picker + Ctrl+V clipboard paste -> offline EXIF OCR -> composite batch draft.
    const quickBar = page.locator('.quick-capture-bar')
    assert.match(await quickBar.textContent(), /粘贴 \/ 上传群通知截图.*本地离线去 EXIF/)
    await page.setViewportSize({width:320, height:580})
    assert(await quickBar.evaluate(el => el.scrollWidth <= el.clientWidth + 1), '320 px quick capture fits')
    await page.setViewportSize({width:1280, height:720})
    const quickPicker = page.waitForEvent('filechooser')
    await quickBar.getByRole('button', {name:'上传群通知截图'}).click()
    await (await quickPicker).setFiles(uploadFile)
    const quickPosted = await request('POST', api + '/parse-image')
    assert.deepEqual(quickPosted.body, {size:uploadFile.buffer.length, type:'image/png', mediaType:'image/png'})
    await quickPosted.send({...batchFixture, recognizedText:'明早高数请病假并提醒交材料，然后报修空调'})
    await (await request('GET')).send({workflows:batchFixture.actions})
    assert.match(await panel.locator('.workflow-ocr-shield').textContent(), /本地离线提取 · 已剥离 EXIF 元数据 · 预览阶段零落库/)
    assert.equal(await batch.getByRole('checkbox').count(), 3)
    await page.evaluate(bytes => {
      const file = new File([new Uint8Array(bytes)], 'paste.png', {type:'image/png'})
      const dt = new DataTransfer()
      dt.items.add(file)
      window.dispatchEvent(new ClipboardEvent('paste', {clipboardData:dt, bubbles:true, cancelable:true}))
    }, Array.from(png))
    const pastePosted = await request('POST', api + '/parse-image')
    assert.deepEqual(pastePosted.body, {size:png.length, type:'image/png', mediaType:'image/png'})
    await pastePosted.send(singleResponse)
    await (await request('GET')).send({workflows:[single]})
    assert.equal(await ocr.locator('blockquote').textContent(), raw)

    const ask = '请问请假和报修的申请条件是什么？'
    await sendText(ask)
    await page.waitForFunction(() => window.questions.length === 1)
    assert.deepEqual(await page.evaluate(() => window.questions), [ask])
    await noRequests()
    const command = '明天八点到九点高数课发烧请病假，并提醒我补交材料，然后报修南教楼空调漏水'
    await sendText(command)
    const groupRequest = await request('POST', api + '/parse')
    assert.deepEqual(groupRequest.body, {utterance:command})
    await composer.fill('解析期间新输入')
    await groupRequest.send(batchFixture)
    await (await request('GET')).send({workflows:batchFixture.actions})
    assert.equal(await composer.inputValue(), '解析期间新输入')
    assert.equal(await checks.count(), 3)
    assert.equal(await history.locator('button').count(), 1, 'one history entry per group')
    assert.equal(await confirm.count(), 0, 'no single-item confirmation for a batch child')
    assert.match(await batch.textContent(), /高数.*本机时间.*请假依据.*补交材料.*南教楼.*空调漏水.*仅保存站内提醒/s)
    assert.doesNotMatch(await batch.textContent(), /置信度|undefined|NaN/)
    assert(await submitBatch.isDisabled())
    await checks.first().check()
    await checks.first().uncheck()
    await submitBatch.dispatchEvent('click')
    await noRequests()
    await checks.nth(1).check()
    await submitBatch.click()
    const partial = await request('POST', api + '/batches/group/confirm')
    assert.deepEqual(partial.body, {expectedRevision:1, selectedIds:[todo.id]})
    await submitBatch.dispatchEvent('click')
    await noRequests()
    const doneTodo = {...todo, state:'submitted', revision:2}
    const partiallySaved = {...batchFixture, revision:2, state:'partially_submitted', actions:[leave, doneTodo, repair]}
    await partial.send(partiallySaved)
    await (await request('GET')).send({workflows:partiallySaved.actions})
    assert.match(await batch.textContent(), /部分已确认 · v2/)
    assert.match(await batch.locator('.trust-lock-bar').textContent(), /乐观锁 v2.*已确认 1\/3 项/s)
    assert(await checks.nth(1).isDisabled())
    assert(await submitBatch.isDisabled(), 'remaining actions are not implicitly selected')
    await panel.getByRole('tab', {name:/报修/}).click()
    assert.equal(await batch.count(), 0)
    await choose(leave.title)
    await (await request('GET', api + '/batches/group')).send(partiallySaved)
    await batch.getByRole('button', {name:'撤回此项'}).click()
    const withdraw = await request('POST', api + '/undo')
    assert.deepEqual(withdraw.body, {id:todo.id, expectedRevision:2})
    const undone = {...todo, state:'withdrawn', revision:3}
    const afterUndo = {...partiallySaved, revision:3, actions:[leave, undone, repair]}
    await withdraw.send({...undone, reminderReverted:true})
    await (await request('GET', api + '/batches/group')).send(afterUndo)
    await (await request('GET')).send({workflows:afterUndo.actions})
    assert.match(await batch.textContent(), /v3.*已撤回/s)
    assert.match(await batch.locator('.trust-lock-bar').textContent(), /乐观锁 v3.*已可逆撤回 1 项/s)
    assert.equal(await batch.getByRole('button', {name:'撤回此项'}).count(), 0)
    await checks.first().check()
    await checks.last().check()
    await submitBatch.click()
    const lost = await request('POST', api + '/batches/group/confirm')
    assert.deepEqual(lost.body, {expectedRevision:3, selectedIds:[leave.id, repair.id]})
    await lost.fail()
    const confirmed = {...afterUndo, revision:4, state:'partially_withdrawn',
      actions:afterUndo.actions.map(w => w === undone ? w : {...w, state:'submitted', revision:2})}
    await (await request('GET', api + '/batches/group')).send(confirmed)
    await (await request('GET')).send({workflows:confirmed.actions})
    assert.match(await batch.textContent(), /部分已撤回 · v4/)
    assert.equal(await submitBatch.count(), 0, 'lost response was reconciled without a second write')
    await noRequests()

    const incomplete = {status:'needs_clarification', parseMode:'deterministic-parser', actions:[
      {kind:'leave', status:'needs_clarification', missingFields:['course','startsAt','endsAt']},
      {kind:'todo', status:'ready', missingFields:[]},
      {kind:'repair', status:'needs_clarification', missingFields:['location'], clarification:'请补充楼宇'},
    ]}
    await (await imageRequest({name:'card.webp', mimeType:'image/webp', buffer:png})).send({
      ...incomplete, recognizedText:'请病假并提醒我交材料，然后报修空调'})
    assert.equal(await batch.count(), 0)
    assert.equal(await checks.count(), 0)
    assert.equal(await clarifyCard.locator('ol > li').count(), 3)
    assert.match(await clarifyCard.textContent(), /课程名称.*开始时间.*结束时间.*个人待办.*信息齐全.*请补充楼宇.*报修地点/s)
    assert.equal(await ocr.count(), 1)
    await sendText('帮我请病假')
    await (await request('POST', api + '/parse')).send({status:'needs_clarification', kind:'leave',
      parseMode:'deterministic-parser', extractedSlots:{reason:'illness'}, missingFields:['course']})
    assert.equal(await ocr.count(), 0)
    assert.equal(await clarifyCard.locator('ol > li').count(), 0)
    assert.match(await clarifyCard.textContent(), /课程名称/)
    assert.equal(await confirm.count(), 0)

    const blocked = threeActions('blocked')
    blocked.actions[0].result.confirmationBlocked = true
    blocked.actions[1].expires = Math.floor(Date.now() / 1000)
    blocked.actions[2].expires = Math.floor(Date.now() / 1000) + 3
    await (await imageRequest()).send({...blocked, recognizedText:command})
    await (await request('GET')).send({workflows:blocked.actions})
    assert.equal(await clarifyCard.count(), 0)
    assert.equal(await ocr.locator('blockquote').textContent(), command)
    assert(await checks.first().isDisabled())
    assert(await checks.nth(1).isDisabled())
    assert.match(await batch.textContent(), /存在冲突.*已过期/s)
    await checks.last().check()
    assert(await submitBatch.isEnabled())
    await page.waitForFunction(() => document.querySelectorAll('.workflow-batch-item input:disabled').length === 3)
    assert(!(await checks.last().isChecked()))
    assert(await submitBatch.isDisabled())
    await submitBatch.dispatchEvent('click')
    await noRequests()
    await page.setViewportSize({width:320, height:580})
    assert(await panel.evaluate(el => el.scrollWidth <= el.clientWidth + 1), '320 px panel fits the available width')
    await page.setViewportSize({width:1280, height:720})
    await (await imageRequest()).fail()
    assert.match(await panel.getByRole('alert').textContent(), /模拟请求失败/)
    assert.equal(await result.count(), 0, 'failed upload clears every previous card')
    for (const [type, size, problem] of [
      ['image/svg+xml', 48, /仅支持/], ['image/jpeg', 0, /图片大小/], ['image/webp', 5 * 1024 * 1024 + 1, /图片大小/],
    ]) {
      await fileInput.setInputFiles({name:'card', mimeType:type, buffer:Buffer.alloc(size)})
      assert.match(await panel.getByRole('alert').textContent(), problem)
      await noRequests()
    }
    const max = await imageRequest({name:'card.jpeg', mimeType:'image/jpeg', buffer:Buffer.alloc(5 * 1024 * 1024)})
    await max.send({...singleResponse, recognizedText:''})
    assert.match(await panel.getByRole('alert').textContent(), /未收到识别原文/)
    assert.equal(await confirm.count(), 0)
    await (await imageRequest()).send({...batchFixture, recognizedText:command})
    await (await request('GET')).send({workflows:batchFixture.actions})
    await checks.last().check()
    await submitBatch.click()
    await (await request('POST', api + '/batches/group/confirm')).fail()
    await (await request('GET', api + '/batches/group')).fail()
    await (await request('GET')).fail()
    assert(await submitBatch.isDisabled())
    assert(await checks.last().isDisabled())
    assert.match(await panel.getByRole('alert').textContent(), /无法核对/)
    await natural.fill('帮我请假')
    assert.equal(await result.count(), 0, 'typing a new request invalidates the previous selection and OCR text')
    await panel.getByRole('button', {name:'解析为受控草稿'}).click()
    await (await request('POST', api + '/parse')).fail()
    assert.equal(await result.count(), 0)

    // Routed responses cannot erase a different thread or user's text, reveal
    // their old OCR preview, or trigger a history fetch in the new session.
    const lateImage = await imageRequest()
    await page.getByRole('button', {name:'新对话'}).click()
    await (await request('GET')).send({workflows:[]})
    await composer.fill('新会话草稿')
    await lateImage.send(singleResponse)
    await panel.locator('.workflow-toggle').click()
    assert.equal(await result.count(), 0)
    assert.equal(await composer.inputValue(), '新会话草稿')
    await noRequests()
    await sendText(command)
    const oldUser = await request('POST', api + '/parse')
    await page.evaluate(() => window.dispatchEvent(new Event('zx-todo-sync')))
    await sendBriefing(dailyCards)
    assert.match(await daily.textContent(), /待确认病假/)
    await refreshToday.click()
    await page.evaluate(() => window.switchUser('other-fixture'))
    await (await request('GET')).send({workflows:[]})
    assert.doesNotMatch(await daily.textContent(), /待确认病假/)
    await sendBriefing([])
    await sendBriefing(dailyCards, -2)
    assert.doesNotMatch(await daily.textContent(), /待确认病假/, 'old-user briefing must not reappear')
    assert.equal(await composer.inputValue(), '')
    await composer.fill(command)
    await oldUser.send(batchFixture)
    await panel.locator('.workflow-toggle').click()
    assert.equal(await composer.inputValue(), command)
    assert.equal(await result.count(), 0)
    assert.equal(await history.count(), 0)
    const validMap = {...draft('route-ok', '讲堂群'), batchId:'maps'}
    const badMap = {...draft('route-bad', '南教楼'), batchId:'maps'}
    badMap.result.selected.mapPath = '/map?view=3d&from=wrong&dest=wrong'
    await sendText('帮我找一间空闲教室并提醒我去自习')
    await (await request('POST', api + '/parse')).send({...batchFixture, batchId:'maps', actions:[validMap, badMap]})
    await (await request('GET')).send({workflows:[validMap, badMap]})
    const mapButton = batch.getByRole('button', {name:/3D 地图/})
    assert.equal(await mapButton.count(), 1)
    await mapButton.click()
    await page.locator('.geoview .space[data-destination]').waitFor({state:'attached'})
    assert.equal(await page.locator('.geoview .space').getAttribute('data-destination'), validMap.venue)
    await page.goBack()
    await sendBriefing([{...dailyCards[2], action:{type:'map',target:validMap.result.selected.mapPath}}])
    await daily.getByRole('button', {name:'查看 3D 路线'}).click()
    await page.locator('.geoview .space[data-destination]').waitFor({state:'attached'})
    assert.equal(await page.locator('.geoview .space').getAttribute('data-destination'), validMap.venue)
    await page.goBack()
    await tools.click()
    await upload.waitFor()
    const cameraPicker = page.waitForEvent('filechooser')
    await page.getByRole('button', {name:'拍照办事'}).click()
    const camera = await cameraPicker
    assert.equal(await camera.element().getAttribute('capture'), 'environment')
    await camera.setFiles(uploadFile)
    await (await request('POST', api + '/parse-image')).send(singleResponse)
    await (await request('GET')).send({workflows:[single]})
    assert.equal(await ocr.locator('blockquote').textContent(), raw)
    await page.getByRole('button', {name:'知识图谱', exact:true}).click()
    assert.equal(await page.locator('.extra-tools input[type=file]').count(), 0)
    assert.equal(await panel.count(), 0)
    await noRequests()
    assert.deepEqual(errors, [])
  } finally {
    await browser.close()
  }
}

run().then(() => console.log('PASS AgentWorkflowPanel: real chat, routing, history, maps, citations, retries, eligibility, OCR, partial selection, undo, conflict, expiry, account/thread isolation, guarded proof OCR, safe daily briefing actions')).catch(e => {
  console.error(e)
  process.exitCode = 1
})
