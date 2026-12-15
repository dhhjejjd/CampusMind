const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const { chromium } = require('playwright-core');

(async () => {
  const base=process.env.CAMPUS_URL || 'http://127.0.0.1:18088';
  const out=process.argv[2];
  fs.mkdirSync(out,{recursive:true});
  const browser=await chromium.launch({executablePath:process.env.CHROME_PATH || 'C:/Program Files/Google/Chrome/Application/chrome.exe'});
  try {
    const page=await browser.newPage({viewport:{width:1920,height:1080}});
    await page.goto(base+'/display.html');
    const bars=page.locator('.venue-bars');
    const first=bars.getByRole('button').first();
    const place=await first.innerText();
    await first.click();
    assert.equal(await page.locator('aside select').inputValue(),place);
    const title=await first.innerText();
    await first.click();
    await page.getByRole('dialog',{name:title,exact:true}).waitFor();
    await page.keyboard.press('Escape');
    await page.screenshot({path:path.join(out,'场馆签到对照-演示站.png')});
    console.log('演示站下钻通过',place,title);

    const fixture=await browser.newPage();
    const day=Date.parse('2026-12-07T00:00:00+08:00')/1000;
    const now=day+67;
    const events=[
      [1,'跨日活动',day-600,day+600,7],
      [2,'零点结束',day-1200,day,11],
      [3,'明日开始',day+86400,day+90000,0],
      [4,'今日新场',day,day+1200,2]
    ].map(([id,title,starts,ends,arrived])=>({id,title,starts,ends,arrived,place:'体育馆',booked:arrived,capacity:20,waiting:0}));
    await fixture.route('**/api/board',r=>r.fulfill({json:{updated:now*1000,events,venues:[],trend:[{bucket:day-3300,n:3},{bucket:day,n:2}]}}));
    await fixture.goto(base+'/display.html');
    const k=fixture.locator('.wall-kpis strong');await k.first().waitFor();
    assert.deepEqual((await k.allTextContents()).map(x=>parseInt(x)),[2,2,9,9]);
    assert.equal(await fixture.locator('.venue-bar b').innerText(),'9 人次');
    assert.deepEqual((await fixture.locator('.buckets strong').allTextContents()).map(Number),[3,0,0,0,0,0,0,0,0,0,0,2]);
    const range=await fixture.locator('.wall-trend>small').innerText();
    assert.match(range,/12\/6 23:05 至 12\/7 00:01/);
    await fixture.locator('.venue-bars').getByRole('button',{name:'体育馆'}).click();
    assert.deepEqual(await fixture.locator('.venue-bar button').allTextContents(),['跨日活动','今日新场']);
    console.log('浏览器边界样本通过：零点结束、次日零点开始均排除，跨日活动计入；场次累计 9，时间桶合计 5。',range);
  } finally { await browser.close(); }
})().catch(e=>{console.error(e);process.exitCode=1});
