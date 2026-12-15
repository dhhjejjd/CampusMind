const { chromium } = require('playwright-core')
const fs = require('node:fs'),
  path = require('node:path'),
  assert = require('node:assert/strict')
const base = process.env.CAMPUS_UI_URL || 'http://127.0.0.1:18088',
  output = process.env.CAMPUS_UI_EVIDENCE
const options = { headless: true, executablePath: process.env.CAMPUS_BROWSER }
;(async () => {
  const result = {
      url: base,
      renderer: 'Chromium / SwiftShader WebGL 2',
      checks: [],
    },
    errors = []
  for (const gpu of [true, false]) {
    const b = await chromium.launch({
      ...options,
      args: gpu
        ? ['--enable-unsafe-swiftshader', '--use-angle=swiftshader']
        : ['--disable-webgl'],
    })
    try {
      const p = await b.newPage({
        viewport: { width: 1440, height: 960 },
        reducedMotion: 'reduce',
      })
      p.on('pageerror', (e) => errors.push(e.message))
      p.on('console', (m) => {
        if (m.text().includes('Shader Error')) errors.push(m.text())
      })
      await p.goto(base + '/screen')
      const twin = p.locator('.td-twin')
      if (gpu) {
        await twin.locator('.tw-world[data-ready=true] canvas').waitFor()
        assert.equal(await twin.locator('.twin-pin').count(), 6)
        await twin
          .locator('.twin-pin')
          .filter({ hasText: '图书馆总馆' })
          .click()
        await twin.getByLabel('楼层剖切').selectOption('2')
        await twin.locator('.tw-info').filter({ hasText: '2F' }).waitFor()
        await twin.getByRole('button', { name: '夜景', exact: true }).click()
        await twin.getByRole('button', { name: '白天', exact: true }).waitFor()
        const jpg = async (name) => {
          if (output) {
            fs.mkdirSync(output, { recursive: true })
            await twin
              .locator('.tw-stage')
              .screenshot({ path: path.join(output, name + '.png') })
          }
        }
        await jpg('twin-night-section')
        await twin.getByRole('button', { name: '白天', exact: true }).click()
        await twin.getByRole('button', { name: '全景', exact: true }).click()
        await twin.locator('.tw-nav summary').click()
        await twin.getByLabel('起点', { exact: true }).selectOption('tdw-gym')
        await twin
          .getByLabel('目的场馆', { exact: true })
          .selectOption('tdw-east')
        await twin.getByRole('button', { name: '规划路线' }).click()
        result.route = await twin.locator('.tw-route output').innerText()
        assert(
          result.route.startsWith('示意路线 · 体育馆') &&
            result.route.endsWith('图书馆东馆'),
        )
        const verifyRoute = async (from, to) => {
          const link = new URL(
            await twin.locator('.tw-directions').getAttribute('href'),
          )
          assert(link.searchParams.get('origin').endsWith(from))
          assert(link.searchParams.get('destination').endsWith(to))
          assert.equal(link.searchParams.get('travelmode'), 'walking')
        }
        await verifyRoute('体育馆', '图书馆东馆')
        await twin.getByText('交换起终点').click()
        await verifyRoute('图书馆东馆', '体育馆')
        await twin.getByText('交换起终点').click()
        result.checks.push('two-endpoint directions and reversed route')
        await twin.locator('.tw-status').filter({ hasText: 'FPS' }).waitFor()
        result.fps = await twin.locator('.tw-status').innerText()
        result.draws = await twin.locator('.tw-status').getAttribute('title')
        await jpg('twin-day-route')
        const bounds = await twin
          .locator('.twin-pin')
          .evaluateAll((labels) =>
            labels.map((l) => l.getBoundingClientRect().toJSON()),
          )
        for (const [i, a] of bounds.entries())
          for (const b of bounds.slice(i + 1))
            assert(
              a.right <= b.left ||
                b.right <= a.left ||
                a.bottom <= b.top ||
                b.bottom <= a.top,
              'overlapping 3D venue labels',
            )
        await twin
          .getByRole('button', { name: '平面分布', exact: true })
          .click()
        await twin.locator('.tw-flat polyline').waitFor()
        await jpg('guide-realigned')
        await twin.getByRole('button', { name: 'Google 地图' }).click()
        const chooser = twin.getByLabel('地图目的地')
        for (const venue of [
          '体育馆',
          '田径场',
          '图书馆总馆',
          '图书馆东馆',
          '讲堂群',
          '南教楼',
        ]) {
          await chooser.selectOption(venue)
          for (const [index, param] of ['query', 'destination'].entries()) {
            const url = new URL(
              await twin.locator('.tw-links a').nth(index).getAttribute('href'),
            )
            assert.equal(url.origin, 'https://www.google.com')
            assert.equal(
              url.searchParams.get(param),
              '青岛市黄岛区长江西路66号 中国石油大学（华东）唐岛湾校区 ' +
                venue,
            )
          }
        }
        result.checks.push(
          'six campus destinations: name-only map and walking links',
        )
        await twin.getByRole('button', { name: '平面分布' }).click()
        assert.equal(await twin.locator('.tw-google iframe').count(), 0)
        result.checks.push(
          'six WebGL buildings with CSS2D picks',
          'floor selection and night/day transition',
          'A* walking route survives 3D/plan switch',
        )
      } else {
        await twin.locator('.tw-status').filter({ hasText: '不可用' }).waitFor()
        assert.equal(await twin.locator('.tw-flatpin').count(), 6)
        await twin.locator('.tw-flatpin').filter({ hasText: '南教楼' }).click()
        await twin.locator('.tw-info').filter({ hasText: '南教楼' }).waitFor()
        await p.setViewportSize({ width: 390, height: 844 })
        const sheet = twin.locator('.tw-sheet')
        const initial = (await sheet.boundingBox()).width
        await twin.getByLabel('放大导览图').click()
        assert((await sheet.boundingBox()).width > initial * 1.9)
        await twin.getByRole('button', { name: '适配', exact: true }).click()
        assert(Math.abs((await sheet.boundingBox()).width - initial) < 1)
        result.checks.push('mobile guide zoom and fit')
        await twin.locator('.tw-nav summary').click()
        await twin.getByLabel('起点', { exact: true }).selectOption('tdw-gym')
        await twin.getByRole('button', { name: '规划路线' }).click()
        await twin.locator('.tw-directions').waitFor()
        if (output)
          await twin.screenshot({ path: path.join(output, 'mobile-route.png') })
        assert(
          await p.evaluate(
            () => document.documentElement.scrollWidth <= innerWidth + 1,
          ),
          'mobile body overflow',
        )
        await twin.getByRole('button', { name: '清除路线' }).click()
        assert.equal(
          await twin.locator('.tw-directions').getAttribute('href'),
          null,
        )
        assert.equal(await twin.locator('.tw-flat polyline').count(), 0)
        result.checks.push(
          'mobile directions, no body overflow and route clear',
        )
        result.checks.push(
          'WebGL disabled: six flat pins and selection still work',
        )
      }
    } finally {
      await b.close()
    }
  }
  assert.deepEqual(errors, [])
  result.pageErrors = errors
  const json = JSON.stringify(result, null, 2)
  console.log(json)
  if (output) fs.writeFileSync(path.join(output, 'twin-browser.json'), json)
})().catch((e) => {
  console.error(e)
  process.exitCode = 1
})
