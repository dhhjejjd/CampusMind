const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const { chromium } = require('playwright-core');

(async () => {
  const base = process.env.CAMPUS_URL || 'http://127.0.0.1:18088';
  const out = process.argv[2];
  fs.mkdirSync(out, { recursive: true });
  const browser = await chromium.launch({executablePath: process.env.CHROME_PATH || 'C:/Program Files/Google/Chrome/Application/chrome.exe'});
  try {
    const wall = await browser.newPage({viewport:{width:1920,height:1080}});
    await wall.goto(base+'/display.html');
    await wall.getByRole('button',{name:'查看完整日程'}).click();
    const schedule = wall.getByRole('dialog',{name:'全校活动日程'});
    await schedule.waitFor();
    const board = await (await wall.request.get(base+'/api/board')).json();
    const today = Math.floor((board.updated/1000+28800)/86400)*86400-28800;
    const rows = board.events.filter(e=>e.starts<today+86400 && e.ends>today).sort((a,b)=>a.starts-b.starts||a.id-b.id);
    assert.deepEqual(await schedule.locator('li button').allTextContents(),rows.map(e=>e.title));
    await wall.screenshot({path:path.join(out,'全校日程-演示站.png')});
    console.log('演示站今日完整日程与公开接口逐项一致，场次 '+rows.length);
    const page = await browser.newPage({viewport:{width:390,height:844}});
    const now=today+12*3600;
    const events=Array.from({length:8},(_,i)=>({id:i+1,title:'测试场次 '+(i+1),place:i===7?'南教楼':'体育馆',starts:now+i*120,ends:now+7200,capacity:20,booked:0,waiting:0,arrived:0}));
    await page.route('**/api/board',r=>r.fulfill({json:{...board,events,updated:now*1000}}));
    await page.goto(base+'/display.html?venue='+encodeURIComponent('体育馆'));
    await page.getByRole('button',{name:'查看全部 7 场'}).click();
    const list=page.getByRole('dialog',{name:'体育馆活动日程'});
    assert.equal(await list.locator('li').count(),7);
    await list.getByLabel('搜索场次').fill('8');
    await list.getByText('没有符合条件的场次').waitFor();
    await list.getByLabel('搜索场次').fill('7');
    const button=list.getByRole('button',{name:'测试场次 7'});
    await button.click();
    await page.getByRole('dialog',{name:'测试场次 7'}).getByText('返回日程').click();
    assert.equal(await list.getByLabel('搜索场次').inputValue(),'7');
    assert.ok(await button.evaluate(el=>el===document.activeElement));
    await page.keyboard.press('Escape');await list.waitFor({state:'hidden'});
    assert.equal(await page.locator('aside select').inputValue(),'体育馆');
    console.log('隔离浏览器样本：同馆 7 场、异馆 1 场；折叠后的第 7 场可搜索打开；返回保留查询、场馆与键盘焦点。');
  } finally { await browser.close(); }
})().catch(e=>{console.error(e);process.exitCode=1});
