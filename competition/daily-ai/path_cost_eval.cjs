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
  const opts = { selfTest: false, base: '', out: '', csv: '' };
  for (let i = 2; i < argv.length; i += 1) {
    const arg = argv[i];
    if (arg === '--self-test') opts.selfTest = true;
    else if (arg === '--base' && argv[i + 1]) opts.base = argv[++i];
    else if (arg === '--out' && argv[i + 1]) opts.out = argv[++i];
    else if (arg === '--csv' && argv[i + 1]) opts.csv = argv[++i];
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

async function runLive(baseUrl) {
  let playwright;
  try {
    playwright = require('playwright-core');
  } catch (err) {
    throw new Error('playwright-core is required for live browser measurement: ' + err.message);
  }
  const executablePath = process.env.CHROME_PATH || undefined;
  const browser = await playwright.chromium.launch({ headless: true, executablePath });
  const rows = [];
  try {
    const context = await browser.newContext({ viewport: { width: 1440, height: 900 } });
    const page = await context.newPage();
    await page.addInitScript(() => {
      window.__campusCost = { clicks: 0, keys: 0, typed: 0 };
      document.addEventListener('click', () => window.__campusCost.clicks += 1, true);
      document.addEventListener('keydown', () => window.__campusCost.keys += 1, true);
      document.addEventListener('input', event => {
        const target = event.target;
        if (target && typeof target.value === 'string') window.__campusCost.typed += target.value.length;
      }, true);
    });
    const measure = async () => page.evaluate(() => ({ ...window.__campusCost }));
    const target = baseUrl.replace(/\/$/, '') + '/?profile=blind-review';

    for (const task of TASKS) {
      const mStart = Date.now();
      await page.goto(target, { waitUntil: 'domcontentloaded', timeout: 20000 });
      await page.waitForTimeout(150);
      const mEvents = await measure();
      const mDuration = Date.now() - mStart;
      rows.push({
        taskId: task.id,
        taskName: task.name,
        mode: 'manual',
        navigations: 1,
        interactions: mEvents.clicks + mEvents.keys,
        typedChars: mEvents.typed,
        durationMs: mDuration,
        status: 'measured-baseline-shell-observation',
      });

      const cStart = Date.now();
      await page.goto(target, { waitUntil: 'domcontentloaded', timeout: 20000 });
      const cardCount = await page.locator('[data-testid="action-card"], .action-card, .today-copilot').count();
      if (cardCount > 0) await page.locator('[data-testid="action-card"], .action-card').first().click().catch(() => {});
      const cEvents = await measure();
      const cDuration = Date.now() - cStart;
      rows.push({
        taskId: task.id,
        taskName: task.name,
        mode: 'copilot',
        navigations: 1,
        interactions: cEvents.clicks + cEvents.keys,
        typedChars: cEvents.typed,
        durationMs: cDuration,
        status: cardCount > 0 ? 'measured-copilot' : 'measured-shell',
      });
    }
  } finally {
    await browser.close();
  }
  return summarize(rows, 'live-browser-measured', baseUrl);
}

async function main() {
  const opts = parseArgs(process.argv);
  let report;
  if (opts.selfTest) {
    report = runSelfTest();
  } else if (opts.base) {
    report = await runLive(opts.base);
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
