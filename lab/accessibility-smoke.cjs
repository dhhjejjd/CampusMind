/* Mobile workbench accessibility smoke test.
 * Uses only a supplied local demo account and never prints its password.
 */
const { chromium } = require('playwright-core')
const fs = require('node:fs')
const assert = require('node:assert/strict')

const url = process.env.CAMPUS_UI_URL || 'http://127.0.0.1:18088'
const accountsFile = process.env.CAMPUS_UI_ACCOUNTS || 'local-data/private-accounts.json'
const accounts = JSON.parse(fs.readFileSync(accountsFile, 'utf8'))
const browserPath = process.env.CAMPUS_BROWSER || 'C:/Program Files/Google/Chrome/Application/chrome.exe'

;(async () => {
  const browser = await chromium.launch({ executablePath: browserPath, headless: true })
  try {
    const page = await browser.newPage({ viewport: { width: 390, height: 844 } })
    page.setDefaultTimeout(12_000)
    await page.goto(url + '/#/login', { waitUntil: 'networkidle' })
    await page.getByRole('button', { name: '账号登录', exact: true }).click()
    await page.getByPlaceholder('输入校园账号').fill('s001')
    await page.getByPlaceholder('输入密码', { exact: true }).fill(accounts.s001)
    await page.getByRole('button', { name: '登录', exact: true }).click()
    await page.waitForURL('**/#/home')

    const state = await page.evaluate(() => {
      const rail = document.querySelector('aside.rail')
      const workspace = document.querySelector('.workspace')
      const search = document.querySelector('button.quickfind')
      const box = search?.getBoundingClientRect()
      return {
        railInertClosed: rail?.hasAttribute('inert'),
        workspaceInertClosed: workspace?.hasAttribute('inert'),
        searchLabel: search?.getAttribute('aria-label'),
        searchWidth: box?.width,
        searchHeight: box?.height,
      }
    })
    assert.equal(state.railInertClosed, true, 'closed mobile rail must be inert')
    assert.equal(state.workspaceInertClosed, false, 'workspace must be reachable while rail is closed')
    assert.equal(state.searchLabel, '搜索校园内容')
    assert(state.searchWidth >= 44 && state.searchHeight >= 44, 'search target must be at least 44px')

    await page.getByRole('button', { name: '打开菜单', exact: true }).click()
    await page.locator('aside.rail:not([inert])').waitFor()
    assert.equal(await page.locator('.workspace[inert]').count(), 1, 'workspace must be inert while mobile rail is open')
    await page.keyboard.press('Escape')
    await page.locator('aside.rail[inert]').waitFor({ state: 'attached' })
    assert.equal(await page.locator('.workspace[inert]').count(), 0, 'workspace must re-enter tab order after closing')
    console.log('PASS mobile inert, focus boundary, search label, and 44px target')
  } finally {
    await browser.close()
  }
})().catch(error => {
  console.error(error.message)
  process.exitCode = 1
})
