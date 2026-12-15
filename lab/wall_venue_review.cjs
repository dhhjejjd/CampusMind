const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { chromium } = require('playwright-core');

(async () => {
  const url = process.env.CAMPUS_URL || 'http://127.0.0.1:18088';
  const out = process.argv[2];
  fs.mkdirSync(out, { recursive: true });
  const browser = await chromium.launch({ executablePath: process.env.CHROME_PATH || 'C:/Program Files/Google/Chrome/Application/chrome.exe' });
  try {
    const p = await browser.newPage({ viewport: { width: 1920, height: 1080 } });
    await p.goto(url);
    await p.getByText(/访客浏览校园总览/).click();
    await p.locator('.public-overview .campus-map-image button').first().waitFor();
    const board = await (await p.request.get(url + '/api/board')).json();
    const now = board.updated / 1000;
    const start = Math.floor((now + 28800) / 86400) * 86400 - 28800;
    const today = board.events.filter(e => e.starts < start + 86400 && e.ends > start);
    const venue = today[0]?.place || board.venues[0].name;
    await p.locator('.public-overview aside select').selectOption(venue);
    const popup = p.waitForEvent('popup');
    await p.getByRole('link', { name: /打开实时大屏/ }).click();
    const wall = await popup;
    const select = wall.locator('aside select');
    async function check(place) {
      await wall.getByRole('heading', {name: place ? place+'活动总览' : '校园活动运行总览',exact:true}).waitFor();
      await select.waitFor();
      assert.equal(await select.inputValue(), place);
      assert.equal(new URL(wall.url()).searchParams.get('venue') || '', place);
      const rows = today.filter(e => !place || e.place === place);
      const totals = ['booked','arrived'].map(key => rows.reduce((n,e) => n + Number(e[key]), 0));
      assert.deepEqual((await wall.locator('.wall-kpis strong').allTextContents()).map(x => parseInt(x)),
        [rows.length, rows.filter(e=>e.starts<=now && e.ends>now).length,...totals]);
      const agenda = await wall.locator('.wall-agenda div strong').allTextContents();
      assert.deepEqual(agenda,board.events.filter(e=>e.ends>now && (!place || e.place===place)).sort((a,b)=>a.starts-b.starts).slice(0,5).map(e=>e.title));
    }
    await check(venue);
    await wall.screenshot({path:path.join(out,'场馆投屏.png')});
    await wall.reload(); await check(venue);
    const other = board.venues.find(v=>v.name!==venue).name;
    await wall.locator('.campus-map-image').getByRole('button',{name:other,exact:true}).click(); await check(other);
    await wall.goBack(); await check(venue);
    await wall.goForward(); await check(other);
    const locationNav = wall.getByRole('navigation',{name:'大屏位置'});
    for (const width of [1920,390,320]) {
      await wall.setViewportSize({width,height:width===1920?1080:844});
      assert.equal(await locationNav.locator('[aria-current="page"]').innerText(),other);
      const link=locationNav.getByRole('link',{name:'全校总览'});
      assert.equal(await link.getAttribute('href'),'/display.html');
      if (width===390) await wall.screenshot({path:path.join(out,'场馆返回全校-390.png')});
      const docStart=await wall.evaluate(()=>performance.timeOrigin);
      await link.focus(); await wall.keyboard.press('Enter'); await check('');
      assert.equal(await wall.evaluate(()=>performance.timeOrigin),docStart);
      assert.ok(await wall.locator('h1').evaluate(el=>el===document.activeElement));
      assert.equal(await locationNav.count(),0);
      await wall.goBack(); await check(other);
      await wall.goForward(); await check('');
      await select.selectOption(other); await check(other);
    }
    await select.selectOption(''); await check('');
    await wall.goto(url+'/display.html?venue=unknown-test'); await check('');
    console.log(JSON.stringify({venue,other,source:'public board',popup:true,reload:true,backForward:true,unknownVenueFallback:true,scopedMetricsAndAgenda:true,keyboardReturnWithoutReload:[1920,390,320]}));
  } finally { await browser.close(); }
})().catch(error=>{console.error(error);process.exitCode=1});
