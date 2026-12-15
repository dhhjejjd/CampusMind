const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const {chromium} = require('playwright-core');

(async () => {
  const url = process.env.CAMPUS_URL || 'http://127.0.0.1:18088';
  const pw = JSON.parse(fs.readFileSync(process.env.CAMPUS_TEST_CREDENTIALS));
  const out = process.argv[2], baseline = process.argv.includes('--baseline');
  fs.mkdirSync(out,{recursive:true});
  const browser = await chromium.launch({executablePath:process.env.CHROME_PATH || 'C:/Program Files/Google/Chrome/Application/chrome.exe'});
  try {
    for(const user of ['s001','club','gate','admin','guest']){
      const p = await browser.newPage({viewport:{width:390,height:844}});
      try {
        await p.goto(url);
        if(user==='guest'){
          await p.getByRole('button',{name:/访客浏览/}).click();
          const popup=p.waitForEvent('popup');await p.getByRole('link',{name:/打开实时大屏/}).click();
          const wall=await popup;await wall.locator('.wall-kpis').waitFor();await wall.close();
          console.log('公开展示：访客进入校园总览并打开实时指标'); continue;
        }
        const form=p.locator('[data-entry=login]');
        await form.getByLabel('登录账号').fill(user);await form.getByLabel('登录密码').fill(pw[user]);
        await form.getByRole('button',{name:'登录',exact:true}).click();
        const nav=p.getByRole('navigation',{name:'工作区'});await nav.waitFor();
        const heading=p.locator('.workspace-heading h1');
        if(user==='s001'){
          await nav.getByText('我的行程').click();await p.locator('.itinerary').waitFor();
          console.log('学生：进入我的行程；页首为',await heading.innerText());
          if(!baseline)assert.equal(await heading.innerText(),'我的行程');
        }else if(user==='club'){
          await p.getByRole('button',{name:'新建活动',exact:true}).filter({visible:true}).first().click();
          await p.locator('.draft-form').waitFor();
          if(!baseline){
            assert.equal(await heading.innerText(),'新建活动');
            const name=p.locator('.draft-form').getByLabel('活动名称');
            await name.fill('尚未提交的活动草稿');
            await nav.getByText('校园总览').click();
            await p.getByRole('button',{name:'← 返回新建活动'}).click();
            await name.waitFor();
            assert.equal(await name.inputValue(),'尚未提交的活动草稿');
            console.log('社团：从校园总览返回新建活动，未提交的名称仍在');
          }
          console.log('社团：打开可填写的活动草稿；页首为',await heading.innerText());
        }else if(user==='gate'){
          await p.getByRole('button',{name:'进入核验',exact:true}).first().click();
          await p.locator('.gate-console .exit').click();await nav.waitFor();
          console.log('签到员：打开授权场次核验台并退出');
        }else{
          await p.locator('.tabs button').filter({hasText:'全部场次'}).click();
          await p.locator('.cards article').first().waitFor();
          console.log('校方：打开审批队列并切换全部场次；主入口为',await nav.locator('button').first().innerText());
          if(!baseline)assert.equal(await nav.locator('button').first().innerText(),'活动审批');
        }
        if(user==='s001'||user==='admin')await p.screenshot({path:path.join(out,user+'-'+(baseline?'整改前':'整改后')+'.png')});
        assert.ok(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
      } finally {await p.context().close();}
    }
  } finally {await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1});
