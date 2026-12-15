const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { chromium } = require('playwright-core');

(async () => {
  const url = process.env.CAMPUS_URL || 'http://127.0.0.1:18088';
  const out = process.argv[2];
  fs.mkdirSync(out, {recursive:true});
  const browser = await chromium.launch({executablePath:process.env.CHROME_PATH || 'C:/Program Files/Google/Chrome/Application/chrome.exe'});
  try {
    for (const width of [320,390,700,1920]) {
      const page=await browser.newPage({viewport:{width,height:width===1920?1080:844}});
      await page.goto(url+'/display.html');
      await page.locator('.wall-kpis').waitFor();
      assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
      const nav=page.getByRole('navigation',{name:'大屏快捷操作'});
      if(width===1920){
        assert.equal(await nav.isVisible(),false);
        assert.ok(await page.evaluate(()=>document.documentElement.scrollHeight<=innerHeight));
      } else {
        await nav.getByText('活动日程').click();
        await page.getByRole('dialog').getByText('返回大屏').click();
        await nav.getByText('场馆地图').click();
        const key=page.getByRole('group',{name:'地图场馆'});
        const buttons=key.getByRole('button');
        assert.equal(await buttons.count(),6);
        for(const button of await buttons.all())assert.ok((await button.boundingBox()).height>=44);
        await buttons.filter({hasText:'体育馆'}).click();
        assert.equal(await page.locator('aside select').inputValue(),'体育馆');
        assert.equal(await page.locator('.campus-map-image button[aria-pressed=true]').getAttribute('aria-label'),'体育馆');
        if(width===390){await page.evaluate(()=>scrollTo(0,0));await page.screenshot({path:path.join(out,'手机地图-390.png')});}
        await nav.getByText('签到趋势').click();
        assert.ok(await page.locator('.wall-trend').evaluate(e=>e===document.activeElement));
        const boxes=await page.locator('.buckets small').evaluateAll(ns=>ns.map(n=>n.getBoundingClientRect().toJSON()));
        assert.equal(boxes.length,12);
        for(const box of boxes)assert.ok(box.x>=0 && box.right<=width && box.bottom<=844 && box.top>=0);
        assert.ok(boxes[6].y>boxes[0].y);
      }
      await page.close();
      console.log(width+'px 通过');
    }
  }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1});
