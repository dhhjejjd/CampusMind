#!/usr/bin/env node
/**
 * 客观交互成本对比脚本（Playwright 自动化实测 / 自检）
 * 对比“传统多页面手动路径”与“今日副驾驶 + 受控 Action Card 路径”的：
 *   - 页面跳转次数（navigations）
 *   - 点击/按键次数（interactions）
 *   - 输入字符数（typedChars）
 *   - 端到端耗时（durationMs）
 *
 * 用法：
 *   node competition/daily-ai/path_cost_eval.cjs --self-test
 *   node competition/daily-ai/path_cost_eval.cjs --base http://127.0.0.1:18088 --out outputs/path_cost.json
 *
 * 边界声明：
 *   --self-test 仅验证脚本汇总与报告生成逻辑（kind: "self-test-only"），不得当作真实浏览器实测成绩。
 */
'use strict';

const fs = require('node:fs');
const path = require('node:path');

const TASKS = [
  { id: 'T1', name: '查找空档并定位无冲突活动' },
  { id: 'T2', name: '核对排期冲突并打开详情' },
  { id: 'T3', name: '查看活动或复习资料要点' },
  { id: 'T4', name: '预览变更影响并进入确认页' },
];

function parseArgs(argv) {
  const opts = { selfTest: false, base: '', out: '', csv: '', entry: '/' };
  for (let i = 2; i < argv.length; i += 1) {
    const arg = argv[i];
    if (arg === '--self-test') opts.selfTest = true;
    else if (arg === '--base' && argv[i + 1]) opts.base = argv[++i];
    else if (arg === '--out' && argv[i + 1]) opts.out = argv[++i];
    else if (arg === '--csv' && argv[i + 1]) opts.csv = argv[++i];
    else if (arg === '--entry' && argv[i + 1]) opts.entry = argv[++i];
  }
  return opts;
}

function summarize(rows, kind, baseUrl) {
  const sum = (list, key) => list.reduce((acc, row) => acc + Number(row[key] || 0), 0);
  const manual = rows.filter(r => r.mode === 'manual');
  const copilot = rows.filter(r => r.mode === 'copilot');
  const pct = (m, c) => (m > 0 ? Number((((m - c) / m) * 100).toFixed(1)) : 0);
  return {
    kind,
    baseUrl: baseUrl || null,
    generatedAt: new Date().toISOString(),
    tasks: TASKS.length,
    totals: {
      manual: {
        navigations: sum(manual, 'navigations'),
        interactions: sum(manual, 'interactions'),
        typedChars: sum(manual, 'typedChars'),
        durationMs: sum(manual, 'durationMs'),
      },
      copilot: {
        navigations: sum(copilot, 'navigations'),
        interactions: sum(copilot, 'interactions'),
        typedChars: sum(copilot, 'typedChars'),
        durationMs: sum(copilot, 'durationMs'),
      },
    },
    reductionPct: {
      navigations: pct(sum(manual, 'navigations'), sum(copilot, 'navigations')),
      interactions: pct(sum(manual, 'interactions'), sum(copilot, 'interactions')),
      typedChars: pct(sum(manual, 'typedChars'), sum(copilot, 'typedChars')),
      durationMs: pct(sum(manual, 'durationMs'), sum(copilot, 'durationMs')),
    },
    rows,
  };
}

function toCsv(rows) {
  const header = 'task_id,task_name,mode,navigations,interactions,typed_chars,duration_ms,status';
  const lines = rows.map(r =>
    [r.taskId, `"${r.taskName}"`, r.mode, r.navigations, r.interactions, r.typedChars, r.durationMs, r.status].join(',')
  );
  return [header, ...lines].join('\n') + '\n';
}

function runSelfTest() {
  const syntheticRows = [
    { taskId: 'T1', taskName: TASKS[0].name, mode: 'manual', navigations: 3, interactions: 7, typedChars: 12, durationMs: 420, status: 'self-test' },
    { taskId: 'T1', taskName: TASKS[0].name, mode: 'copilot', navigations: 1, interactions: 2, typedChars: 0, durationMs: 140, status: 'self-test' },
    { taskId: 'T2', taskName: TASKS[1].name, mode: 'manual', navigations: 3, interactions: 6, typedChars: 8, durationMs: 380, status: 'self-test' },
    { taskId: 'T2', taskName: TASKS[1].name, mode: 'copilot', navigations: 1, interactions: 2, typedChars: 0, durationMs: 120, status: 'self-test' },
    { taskId: 'T3', taskName: TASKS[2].name, mode: 'manual', navigations: 2, interactions: 5, typedChars: 14, durationMs: 310, status: 'self-test' },
    { taskId: 'T3', taskName: TASKS[2].name, mode: 'copilot', navigations: 1, interactions: 2, typedChars: 4, durationMs: 130, status: 'self-test' },
    { taskId: 'T4', taskName: TASKS[3].name, mode: 'manual', navigations: 4, interactions: 8, typedChars: 10, durationMs: 510, status: 'self-test' },
    { taskId: 'T4', taskName: TASKS[3].name, mode: 'copilot', navigations: 1, interactions: 2, typedChars: 0, durationMs: 160, status: 'self-test' },
  ];
  return summarize(syntheticRows, 'self-test-only', '');
}

function detectBrowserExecutable() {
  if (process.env.CHROME_PATH) return { executablePath: process.env.CHROME_PATH, browserKind: 'custom' };
  const candidates = [
    { path: 'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe', kind: 'chrome' },
    { path: 'C:\\Program Files (x86)\\Google\\Chrome\\Application\\chrome.exe', kind: 'chrome' },
    { path: 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe', kind: 'msedge' },
    { path: 'C:\\Program Files\\Microsoft\\Edge\\Application\\msedge.exe', kind: 'msedge' },
  ];
  for (const candidate of candidates) {
    if (fs.existsSync(candidate.path)) {
      return { executablePath: candidate.path, browserKind: candidate.kind };
    }
  }
  return { executablePath: undefined, browserKind: 'playwright-default' };
}

function loadPortableStudentCredential() {
  const dataDir = process.env.CAMPUS_DATA_DIR
    ? path.resolve(process.env.CAMPUS_DATA_DIR)
    : path.resolve(__dirname, '..', '..', 'local-data');
  const vaultPath = path.join(dataDir, 'private-accounts.json');
  if (!fs.existsSync(vaultPath)) return null;
  try {
    const parsed = JSON.parse(fs.readFileSync(vaultPath, 'utf8'));
    if (!parsed || typeof parsed !== 'object') return null;
    const preferred = process.env.CAMPUS_EVAL_USER || 's001';
    const user =
      typeof parsed[preferred] === 'string' && parsed[preferred].length > 0
        ? preferred
        : Object.keys(parsed).find(k => /^s\d+$/.test(k) && k !== 's999' && typeof parsed[k] === 'string' && parsed[k].length > 0);
    if (!user) return null;
    return { user, secret: parsed[user] };
  } catch {
    return null;
  }
}

async function installCostTracker(page) {
  await page.addInitScript(() => {
    const lastLengths = new WeakMap();
    const state = { clicks: 0, keys: 0, typed: 0, navs: 0, lastLoc: window.location.pathname + window.location.search + window.location.hash };
    const recordNav = () => {
      const nextLoc = window.location.pathname + window.location.search + window.location.hash;
      if (nextLoc !== state.lastLoc) {
        state.navs += 1;
        state.lastLoc = nextLoc;
      }
    };
    const isTextInput = el => {
      if (!el) return false;
      if (el.isContentEditable) return true;
      const tag = (el.tagName || '').toLowerCase();
      if (tag === 'textarea') return true;
      if (tag === 'input') {
        const type = String(el.type || 'text').toLowerCase();
        return ['text', 'search', 'url', 'tel', 'email', 'number'].includes(type);
      }
      return false;
    };
    window.__campusResetCost = () => {
      state.clicks = 0;
      state.keys = 0;
      state.typed = 0;
      state.navs = 0;
      state.lastLoc = window.location.pathname + window.location.search + window.location.hash;
    };
    window.__campusReadCost = () => ({
      clicks: state.clicks,
      keys: state.keys,
      typed: state.typed,
      navs: state.navs,
    });
    document.addEventListener('click', () => { state.clicks += 1; }, true);
    document.addEventListener('keydown', () => { state.keys += 1; }, true);
    document.addEventListener('input', event => {
      const target = event.target;
      if (isTextInput(target) && typeof target.value === 'string') {
        const prev = lastLengths.get(target) || 0;
        const next = target.value.length;
        if (next > prev) state.typed += next - prev;
        lastLengths.set(target, next);
      }
    }, true);
    const origPush = history.pushState.bind(history);
    history.pushState = (...args) => {
      const res = origPush(...args);
      recordNav();
      return res;
    };
    const origReplace = history.replaceState.bind(history);
    history.replaceState = (...args) => {
      const res = origReplace(...args);
      recordNav();
      return res;
    };
    window.addEventListener('hashchange', recordNav, true);
    window.addEventListener('popstate', recordNav, true);
  });
}

async function resetToHome(page, homeUrl) {
  await page.evaluate(() => {
    if (window.location.hash !== '#/home') window.location.hash = '#/home';
  });
  await page.locator('.today-copilot').waitFor({ state: 'visible', timeout: 12000 }).catch(async () => {
    await page.goto(homeUrl, { waitUntil: 'domcontentloaded', timeout: 20000 });
    await page.locator('.today-copilot').waitFor({ state: 'visible', timeout: 12000 });
  });
  await page.locator('.today-copilot .copilot-card').nth(3).waitFor({ state: 'visible', timeout: 8000 });
  await page.waitForTimeout(150);
  await page.evaluate(() => window.__campusResetCost());
}

async function runAuthenticatedTasks(page, baseOrigin, entryPath) {
  const homeUrl = `${baseOrigin}${entryPath}?profile=blind-review#/home`;
  const rows = [];

  const measureTask = async (task, mode, fn) => {
    await resetToHome(page, homeUrl);
    const started = Date.now();
    let status = `measured-auth-${mode}`;
    let finalHash = '';
    try {
      await fn();
      await page.waitForTimeout(120);
      finalHash = await page.evaluate(() => window.location.hash);
    } catch (err) {
      status = `error-${mode}:${String(err && err.message ? err.message : err).slice(0, 80)}`;
      finalHash = await page.evaluate(() => window.location.hash).catch(() => '');
    }
    const durationMs = Date.now() - started;
    const cost = await page.evaluate(() => window.__campusReadCost());
    rows.push({
      taskId: task.id,
      taskName: task.name,
      mode,
      navigations: Math.max(cost.navs, 0),
      interactions: cost.clicks + cost.keys,
      typedChars: cost.typed,
      durationMs,
      status,
      route: finalHash,
    });
  };

  const waitHash = async (regex, timeout = 10000) => {
    await page.waitForFunction(
      ({ source, flags }) => new RegExp(source, flags).test(window.location.hash),
      { source: regex.source, flags: regex.flags },
      { timeout }
    );
  };

  // T1: 查找空档并定位无冲突活动
  await measureTask(TASKS[0], 'manual', async () => {
    await page.locator('.shortcuts button').filter({ hasText: '活动中心' }).first().click();
    await waitHash(/^#\/events/);
    await page.locator('.refine-btn').waitFor({ state: 'visible', timeout: 8000 });
    await page.locator('.refine-btn').click();
    const conflictFilter = page.locator('label').filter({ hasText: '排除行程冲突' }).first();
    await conflictFilter.waitFor({ state: 'visible', timeout: 8000 });
    await conflictFilter.click();
    const firstCard = page.locator('.compact-events > button').first();
    await firstCard.waitFor({ state: 'visible', timeout: 8000 });
    await firstCard.click();
    await page.locator('.el-drawer__body').waitFor({ state: 'visible', timeout: 8000 });
  });
  await measureTask(TASKS[0], 'copilot', async () => {
    const cardBtn = page.locator('.today-copilot .copilot-card').nth(0).locator('.copilot-card-actions button').first();
    await cardBtn.waitFor({ state: 'visible', timeout: 8000 });
    await cardBtn.click();
    await page.waitForFunction(
      () => /#\/events\?id=/.test(window.location.hash) || !!document.querySelector('.zx-dock'),
      { timeout: 10000 }
    );
  });

  // T2: 核对排期冲突并打开详情
  await measureTask(TASKS[1], 'manual', async () => {
    await page.locator('.shortcuts button').filter({ hasText: '活动中心' }).first().click();
    await waitHash(/^#\/events/);
    const walletBtn = page.locator('.pagetitle button').filter({ hasText: '我的票夹' }).first();
    await walletBtn.waitFor({ state: 'visible', timeout: 8000 });
    await walletBtn.click();
    await waitHash(/wallet=1/);
    const calBtn = page.locator('.ticket-tools button').filter({ hasText: '按月查看' }).first();
    await calBtn.waitFor({ state: 'visible', timeout: 8000 });
    await calBtn.click();
    await page.locator('.month').waitFor({ state: 'visible', timeout: 8000 });
  });
  await measureTask(TASKS[1], 'copilot', async () => {
    const cardBtn = page.locator('.today-copilot .copilot-card').nth(1).locator('.copilot-card-actions button').first();
    await cardBtn.waitFor({ state: 'visible', timeout: 8000 });
    await cardBtn.click();
    await waitHash(/^#\/events\?(wallet=1&calendar=1|id=)/);
  });

  // T3: 查看活动或复习资料要点
  await measureTask(TASKS[2], 'manual', async () => {
    await page.locator('.shortcuts button').filter({ hasText: '我的隐私库' }).first().click();
    await waitHash(/^#\/knowledge/);
    const personalTab = page.locator('button').filter({ hasText: '个人资料' }).first();
    await personalTab.waitFor({ state: 'visible', timeout: 8000 });
    await personalTab.click();
  });
  await measureTask(TASKS[2], 'copilot', async () => {
    const cardBtn = page.locator('.today-copilot .copilot-card').nth(3).locator('.copilot-card-actions button').first();
    await cardBtn.waitFor({ state: 'visible', timeout: 8000 });
    await cardBtn.click();
    await waitHash(/^#\/(knowledge\?section=personal|chat\?memory=1)/);
  });

  // T4: 预览变更影响并进入确认页
  await measureTask(TASKS[3], 'manual', async () => {
    await page.locator('.shortcuts button').filter({ hasText: '全部应用' }).first().click();
    await waitHash(/^#\/apps/);
    const entry = page.locator('button, a').filter({ hasText: '消息通知' }).first();
    await entry.waitFor({ state: 'visible', timeout: 8000 });
    await entry.click();
    await waitHash(/^#\/notices/);
  });
  await measureTask(TASKS[3], 'copilot', async () => {
    const cardBtn = page.locator('.today-copilot .copilot-card').nth(2).locator('.copilot-card-actions button').first();
    await cardBtn.waitFor({ state: 'visible', timeout: 8000 });
    await cardBtn.click();
    await waitHash(/^#\/(notices|events\?wallet=1)/);
  });

  return rows;
}

async function runLive(baseUrl, entryPath = '/') {
  let playwright;
  try {
    playwright = require('playwright-core');
  } catch (err) {
    throw new Error('playwright-core is required for live browser measurement: ' + err.message);
  }
  const { executablePath, browserKind } = detectBrowserExecutable();
  const baseOrigin = baseUrl.replace(/\/$/, '');
  const normalizedEntry = entryPath.startsWith('/') ? entryPath : '/' + entryPath;
  const credential = loadPortableStudentCredential();
  const browser = await playwright.chromium.launch({ headless: true, executablePath });
  let rows = [];
  let kind = 'live-browser-shell-only';
  let authenticated = false;
  let authNote = credential ? 'student-credentials-available' : 'portable-credentials-missing';
  try {
    const context = await browser.newContext({ viewport: { width: 1440, height: 900 } });
    const page = await context.newPage();
    await installCostTracker(page);

    if (credential) {
      const loginUrl = `${baseOrigin}${normalizedEntry}?profile=blind-review#/login`;
      let loginStatus = null;
      page.on('response', res => {
        if (res.url().includes('/api/auth/login')) loginStatus = res.status();
      });
      await page.goto(loginUrl, { waitUntil: 'domcontentloaded', timeout: 20000 });
      await page.locator('input[autocomplete="username"]').waitFor({ state: 'visible', timeout: 12000 });
      await page.locator('input[autocomplete="username"]').fill(credential.user);
      await page.locator('input[type="password"]').fill(credential.secret);
      await page.locator('form button[type="submit"]').click();
      const reachedHome = await page
        .waitForFunction(() => window.location.hash.startsWith('#/home'), { timeout: 15000 })
        .then(() => true)
        .catch(() => false);
      if (reachedHome) {
        await page.locator('.today-copilot').waitFor({ state: 'visible', timeout: 12000 });
        authenticated = true;
        authNote = 'authenticated-student-session';
        kind = 'live-browser-measured';
        rows = await runAuthenticatedTasks(page, baseOrigin, normalizedEntry);
      } else {
        authNote = `login-failed-http-${loginStatus === null ? 'unknown' : loginStatus}`;
      }
    }
    if (!authenticated) {
      const target = `${baseOrigin}${normalizedEntry}?profile=blind-review`;
      for (const task of TASKS) {
        const mStart = Date.now();
        await page.goto(target, { waitUntil: 'domcontentloaded', timeout: 20000 });
        await page.evaluate(() => window.__campusResetCost());
        await page.waitForTimeout(150);
        const mEvents = await page.evaluate(() => window.__campusReadCost());
        rows.push({
          taskId: task.id,
          taskName: task.name,
          mode: 'manual',
          navigations: 1,
          interactions: mEvents.clicks + mEvents.keys,
          typedChars: mEvents.typed,
          durationMs: Date.now() - mStart,
          status: 'measured-unauthenticated-shell',
        });

        const cStart = Date.now();
        await page.goto(target, { waitUntil: 'domcontentloaded', timeout: 20000 });
        await page.evaluate(() => window.__campusResetCost());
        await page.waitForTimeout(150);
        const cardCount = await page.locator('.today-copilot .copilot-card').count();
        const cEvents = await page.evaluate(() => window.__campusReadCost());
        rows.push({
          taskId: task.id,
          taskName: task.name,
          mode: 'copilot',
          navigations: 1,
          interactions: cEvents.clicks + cEvents.keys,
          typedChars: cEvents.typed,
          durationMs: Date.now() - cStart,
          status: cardCount > 0 ? 'measured-copilot-unauth' : 'measured-unauthenticated-shell',
        });
      }
    }
  } finally {
    await browser.close();
  }
  const summary = summarize(rows, kind, baseUrl);
  return {
    ...summary,
    authenticated,
    authNote,
    browserKind,
    profile: 'blind-review',
    methodology: authenticated
      ? 'Automated Playwright student navigation across 4 home/copilot tasks after one-time login (not a human user study; login setup excluded).'
      : 'Unauthenticated shell observation only (portable student login unavailable or rejected).',
  };
}

async function main() {
  const opts = parseArgs(process.argv);
  let report;
  if (opts.selfTest) {
    report = runSelfTest();
  } else if (opts.base) {
    report = await runLive(opts.base, opts.entry);
  } else {
    console.error('Usage: node competition/daily-ai/path_cost_eval.cjs --self-test | --base http://127.0.0.1:18088');
    process.exit(2);
  }
  const jsonText = JSON.stringify(report, null, 2);
  if (opts.out) {
    fs.mkdirSync(path.dirname(opts.out), { recursive: true });
    fs.writeFileSync(opts.out, jsonText + '\n', 'utf8');
  }
  if (opts.csv) {
    fs.mkdirSync(path.dirname(opts.csv), { recursive: true });
    fs.writeFileSync(opts.csv, toCsv(report.rows), 'utf8');
  }
  process.stdout.write(jsonText + '\n');
}

main().catch(err => {
  console.error(err.message || err);
  process.exit(1);
});
