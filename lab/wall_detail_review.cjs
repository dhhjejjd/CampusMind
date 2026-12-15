const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { chromium } = require('playwright-core');

(async () => {
  const base = process.env.CAMPUS_URL || 'http://127.0.0.1:18088';
  const output = process.argv[2];
  fs.mkdirSync(output, {recursive:true});
  const browser = await chromium.launch({executablePath:process.env.CHROME_PATH || 'C:/Program Files/Google/Chrome/Application/chrome.exe'});
  try {
    for (const user of [null,'s001']) {
      const page = await browser.newPage({viewport:{width:user?390:1920,height:user?844:1080}});
      await page.goto(base);
      if (user) {
        const passwords = JSON.parse(fs.readFileSync(process.env.CAMPUS_TEST_CREDENTIALS));
        const response = await page.request.post(base+'/api/auth/login',{form:{user,password:passwords[user]}});
        assert.ok(response.ok());
        await page.evaluate(session=>document.querySelector('#app').__vue_app__._container._vnode.component.proxy.signed(session),await response.json());
        await page.locator('.workspace-nav').getByText('校园总览').click();
      } else await page.getByText(/访客浏览校园总览/).click();

      const board = await (await page.request.get(base+'/api/board')).json();
      const day = Math.floor((board.updated/1000+28800)/86400)*86400-28800;
      const event = board.events.find(e=>e.starts<day+86400 && e.ends>day);
      assert.ok(event,'demo requires one published event today');
      await page.locator('.public-overview select').selectOption(event.place);
      const popup = page.waitForEvent('popup');
      await page.getByRole('link',{name:/打开实时大屏/}).click();
      const wall = await popup;
      const apiPaths = [];
      wall.on('request', r=>{const pathname=new URL(r.url()).pathname;if(pathname.startsWith('/api/')) apiPaths.push(pathname)});
      const opener = wall.locator('aside').getByRole('button',{name:event.title,exact:true});
      await opener.click();
      const dialog=wall.getByRole('dialog',{name:event.title});
      await dialog.waitFor();
      const values=await dialog.locator('dd').allTextContents();
      assert.deepEqual(values.slice(2),[event.capacity,event.booked,event.waiting,event.arrived].map(n=>n+' 人'));
      assert.ok((await dialog.innerText()).includes(event.place));
      const bounds=await dialog.boundingBox();
      assert.ok(bounds.x>=0 && bounds.x+bounds.width<=(await wall.viewportSize()).width);
      await wall.screenshot({path:path.join(output,user?'学生投屏详情-390.png':'访客投屏详情-1920.png')});
      if(user) await dialog.getByRole('button',{name:'返回大屏'}).click();
      else await wall.keyboard.press('Escape');
      await dialog.waitFor({state:'hidden'});
      assert.equal(await wall.locator('aside select').inputValue(),event.place);
      assert.ok(await opener.evaluate(e=>e===document.activeElement));
      assert.ok(apiPaths.every(p=>p==='/api/board'));
      console.log(JSON.stringify({entry:user?'学生':'访客',venue:event.place,event:event.id,matchedCounts:true,focusRestored:true,close:user?'button':'Escape'}));
      await page.context().close();
    }
  } finally { await browser.close(); }
})().catch(e=>{console.error(e);process.exitCode=1});
