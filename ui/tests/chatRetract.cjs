'use strict'

// Run with node ui/tests/chatRetract.cjs. No web server or external requests.
const assert = require('node:assert/strict')
const fs = require('node:fs')
const path = require('node:path')
const esbuild = require('esbuild')
const { chromium } = require('playwright-core')
const { parse, compileScript } = require('vue/compiler-sfc')

const root = path.resolve(__dirname, '../..')

const entry = `
  import { createApp, h } from 'vue'
  import { RouterView, createRouter, createWebHashHistory } from 'vue-router'
  import { ElButton } from 'element-plus/es/components/button/index.mjs'
  import { ElInput } from 'element-plus/es/components/input/index.mjs'
  import Chat from './Chat.vue'
  window.stopReadingCalls = 0
  const router = createRouter({ history: createWebHashHistory(), routes: [{ path: '/chat', component: Chat }, { path: '/', redirect: '/chat' }] })
  const app = createApp({ render: () => h(RouterView) })
  app.component('el-input', ElInput)
  app.component('el-button', ElButton)
  for (const name of ['el-checkbox', 'el-dialog', 'el-drawer']) app.component(name, () => null)
  app.config.errorHandler = error => { throw error }
  app.use(router)
  router.isReady().then(() => app.mount('#app'))
`

const stubs = {
  './store': `
    import { reactive } from 'vue'
    const s = reactive({
      user: 'stu1', role: 'student', init: async () => {}, synced: Date.now(),
      tickets: [], events: [], catalog: [], notices: [], venues: [], busy: false,
    })
    export const useCampus = () => s
  `,
  './speech': `
    import { ref } from 'vue'
    export function useSpeech() {
      const current = ref(-1), auto = ref(false), paused = ref(false), available = ref(true), rate = ref(1)
      return {
        current, auto, paused, available, rate, unavailable: '',
        speak() {},
        stop() { window.stopReadingCalls = (window.stopReadingCalls || 0) + 1 },
        pause() {},
        begin() { return () => {} },
        toggle() {}, refresh() {}, configure() {}, girl() {},
      }
    }
  `,
  'element-plus': `
    export const ElMessage = { error() {}, success() {}, warning() {}, info() {} }
    export const ElMessageBox = { confirm: async () => false }
  `,
  'axios': `
    const inst = {
      get: async () => ({ data: { threads: [] } }),
      post: async () => ({ data: {} }),
      interceptors: { request: { use() {} }, response: { use() {} } },
    }
    const axios = Object.assign(() => {}, inst, {
      create: () => inst,
      isCancel: () => false,
      CanceledError: class CanceledError extends Error {},
      post: async () => ({ data: {} }),
    })
    export default axios
  `,
}

async function bundle() {
  const built = await esbuild.build({
    stdin: { contents: entry, resolveDir: path.join(root, 'ui/src') },
    bundle: true, write: false, platform: 'browser',
    define: { 'process.env.NODE_ENV': '"production"', __VUE_OPTIONS_API__: 'true', __VUE_PROD_DEVTOOLS__: 'false' },
    plugins: [{
      name: 'chat-retract-fixture',
      setup(build) {
        build.onResolve({ filter: /^(?:\.\/(?:store|speech)|element-plus|axios)$/ }, ({ path: p }) =>
          ({ path: p, namespace: 'stub' }))
        build.onLoad({ filter: /.*/, namespace: 'stub' }, ({ path: p }) => ({ contents: stubs[p], resolveDir: root }))
        build.onLoad({ filter: /\.vue$/ }, ({ path: filename }) => {
          const base = path.basename(filename)
          if (base === 'ChatMarkdown.vue') {
            return { contents: 'export default { props: ["text"], template: "<div class=\\"md-reply\\">{{ text }}</div>" }' }
          }
          if (!['Chat.vue', 'ChatTurnList.vue'].includes(base)) {
            return { contents: 'export default { setup() { return () => null } }' }
          }
          const { descriptor, errors } = parse(fs.readFileSync(filename, 'utf8'), { filename })
          assert.deepEqual(errors, [])
          const script = compileScript(descriptor, { id: base, inlineTemplate: true })
          return { contents: script.content + '\nexport const __esModule = true', loader: 'ts' }
        })
      },
    }],
  })
  return built.outputFiles[0].text
}

async function run() {
  const code = await bundle()
  const executablePath = [
    process.env.CAMPUS_BROWSER, process.env.CHROME_PATH,
    '/usr/bin/google-chrome', '/usr/bin/chromium',
    'C:/Program Files/Google/Chrome/Application/chrome.exe',
    'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',
  ].find(f => f && fs.existsSync(f))
  const browser = await chromium.launch({ executablePath, headless: true })
  try {
    const page = await browser.newPage()
    page.setDefaultTimeout(5000)
    const errors = []
    page.on('pageerror', e => { errors.push(e.message); console.error('PAGEERROR:', e) })
    await page.route('**/*', route => {
      const url = new URL(route.request().url())
      if (url.origin === 'https://fixture.invalid' && url.pathname === '/') {
        return route.fulfill({ contentType: 'text/html', body: '<!doctype html><html><body><div id="app"></div></body></html>' })
      }
      return route.abort()
    })
    await page.goto('https://fixture.invalid/#/chat')
    await page.addScriptTag({
      content: `
        window.fetch = async (url) => {
          if (String(url).includes('/api/ai/chat/stream') || String(url).includes('/compat/student-chat')) {
            const encoder = new TextEncoder()
            const lines = [
              JSON.stringify({ type: 'delta', data: '待撤回的未核验片段' }) + '\\n',
              JSON.stringify({ type: 'error', data: '回复中断或引用未通过校验，请重试', retract: true }) + '\\n',
            ]
            const stream = new ReadableStream({
              start(controller) {
                controller.enqueue(encoder.encode(lines[0]))
                setTimeout(() => {
                  controller.enqueue(encoder.encode(lines[1]))
                  controller.close()
                }, 40)
              },
            })
            return new Response(stream, { status: 200, headers: { 'Content-Type': 'application/x-ndjson' } })
          }
          return new Response('{}', { status: 200, headers: { 'Content-Type': 'application/json' } })
        }
      `,
    })
    await page.addScriptTag({ content: code })
    await page.waitForSelector('textarea[aria-label="给小知发消息"]', { timeout: 5000 })
    await page.locator('button', { hasText: '查文档' }).first().click()
    await page.fill('textarea[aria-label="给小知发消息"]', '测试流式撤回')
    await page.locator('button[type="submit"]', { hasText: '发送' }).click()
    await page.waitForFunction(() => document.body.innerText.includes('未通过来源核验，已撤回'), { timeout: 5000 })
    const bodyText = await page.evaluate(() => document.body.innerText)
    assert.ok(!bodyText.includes('待撤回的未核验片段'), 'Unverified delta text must be retracted')
    assert.ok(bodyText.includes('未通过来源核验，已撤回'), 'Retraction notice must be rendered')
    const stopCalls = await page.evaluate(() => window.stopReadingCalls)
    assert.ok(stopCalls >= 1, `Expected stopReading() to be called, got ${stopCalls}`)
    assert.deepEqual(errors, [])
    console.log('PASS chatRetract: unverified delta removed, notice rendered, stopReading called=' + stopCalls)
  } finally {
    await browser.close()
  }
}

run().catch(err => {
  console.error(err)
  process.exit(1)
})
