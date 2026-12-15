const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {chromium} = require('playwright-core');

const base = process.env.CAMPUS_URL || 'http://127.0.0.1:18088';
const credentials = JSON.parse(fs.readFileSync(process.env.CAMPUS_TEST_CREDENTIALS,'utf8'));
const out = process.env.CAMPUS_EVIDENCE_DIR;
const checks = [];
const faults = [];
function pass(name){checks.push(name);console.log('PASS '+name)}
async function capture(page,file){if(out)await page.screenshot({path:path.join(out,file+'.png')})}

(async()=>{
  if(out)fs.mkdirSync(out,{recursive:true});
  const browser=await chromium.launch({headless:true,executablePath:process.env.CAMPUS_BROWSER});
  try{
    for(const [user,role] of Object.entries({s001:'学生',club:'社团负责人',gate:'签到员',admin:'校方审批员',operations:'系统管理员',reviewer:'审计员'})){
      const page=await browser.newPage({viewport:{width:1440,height:920}});
      page.setDefaultTimeout(10000);
      page.on('pageerror',e=>faults.push(e.message));
      await page.goto(base);
      await page.locator('[name=login-username]').fill(user);
      await page.locator('[name=login-password]').fill(credentials[user]);
      await page.locator('[data-entry=login] button.primary').click();
      await page.locator('.wb-role').filter({hasText:role}).waitFor();
      const nav=page.locator('.wb-rail nav');
      await nav.getByRole('button',{name:'校园总览'}).waitFor();
      await page.getByRole('button',{name:'折叠导航'}).click();
      assert(await page.locator('main.wb-compact').count());
      await page.getByRole('button',{name:'展开导航'}).click();
      pass(role+'登录、导航和折叠');
      if(user==='s001'){
        await page.locator('.feed .card-title').first().waitFor();
        await capture(page,'学生工作台');
        const first=await page.locator('.feed .card-title').first().innerText();
        const pager=page.locator('.wb-filters .el-pagination').first();
        if(await pager.isVisible()){
          await pager.locator('.btn-next').click();
          assert.notEqual(await page.locator('.feed .card-title').first().innerText(),first);
          await pager.locator('.btn-prev').click();pass('活动分页');
        }
        await page.keyboard.press('Control+k');
        await page.getByPlaceholder('输入活动、场馆、提案或指南关键词').fill(first);
        await page.locator('.wb-results button').filter({hasText:first}).first().click();
        await page.locator('dialog.eventdialog[open]').waitFor();
        const id=Number(new URL(page.url()).hash.split('/')[1]);
        const dialog=page.locator('dialog.eventdialog[open]');
        for(const label of ['加入日历（ICS）','下载活动二维码海报']){
          const [file]=await Promise.all([page.waitForEvent('download'),dialog.getByRole('button',{name:label}).click()]);
          const bytes=fs.readFileSync(await file.path());
          if(label.includes('ICS')){
            const ics=bytes.toString('utf8');
            assert(ics.includes('UID:campus-event-'+id+'@zhixing.local'));assert(ics.includes('DTSTART:')&&ics.includes('DTEND:'));
          }else{
            const code=await page.evaluate(async(data)=>{
              const img=new Image();img.src='data:image/png;base64,'+data;await img.decode();
              const canvas=document.createElement('canvas');canvas.width=img.width;canvas.height=img.height;
              const ctx=canvas.getContext('2d');ctx.drawImage(img,0,0);const pixels=ctx.getImageData(0,0,img.width,img.height);
              return window.decodeQR(pixels.data,img.width,img.height)?.data;
            },bytes.toString('base64'));
            const url=new URL(code);assert.equal(url.origin,new URL(base).origin);assert.equal(url.hash,'#event/'+id);assert.equal(url.search,'');
          }
          pass(label+' 下载内容校验');
        }
        await dialog.getByRole('button',{name:'← 返回'}).click();
        await page.getByRole('button',{name:'消息通知',exact:true}).click();
        await page.locator('.inbox-work').waitFor();
        await nav.getByRole('button',{name:'我的行程',exact:true}).click();
        await page.locator('.itinerary').waitFor();
        await nav.getByRole('button',{name:'活动发现',exact:true}).click();
        await page.keyboard.press('Control+k');
        const query=page.getByPlaceholder('输入活动、场馆、提案或指南关键词');
        await query.fill('候补');await page.locator('.wb-results button').filter({has:page.locator('small',{hasText:'指南'})}).first().click();
        await page.getByRole('button',{name:'← 返回结果'}).waitFor();
        await page.keyboard.press('Escape');await page.getByRole('dialog',{name:'全局搜索'}).waitFor({state:'hidden'});pass('检索并阅读权限范围内的办事指南');
        await page.keyboard.press('Control+k');await query.fill('田径场');
        await page.locator('.wb-results button').filter({has:page.locator('small',{hasText:'场馆'})}).first().click();
        await page.waitForURL('**/#campus/**');pass('搜索场馆并打开地图');
        await nav.getByRole('button',{name:'活动发现',exact:true}).click();
        await page.locator('.wb-shortcuts button').filter({hasText:'查看活动提案'}).click();
        await page.locator('.wish-filters').waitFor();
        await page.locator('.wish-item, .wish-filters ~ .el-empty').first().waitFor();
        if(await page.locator('.wish-item').count()){
          const title=await page.locator('.wish-item h3').first().innerText();
          await page.keyboard.press('Control+k');await query.fill(title);
          await page.locator('.wb-results button').filter({has:page.locator('small',{hasText:'提案'})}).first().click();
          await page.waitForFunction(()=>document.activeElement?.matches('[data-wish]'));pass('搜索提案并定位对应记录');
        }
        await page.getByRole('button',{name:'提出活动建议',exact:true}).click();
        await page.getByRole('dialog',{name:'提出活动建议'}).waitFor();
        await page.keyboard.press('Escape');
        await nav.getByRole('button',{name:'活动发现',exact:true}).click();
        await page.setViewportSize({width:390,height:844});
        await page.getByRole('button',{name:'折叠导航'}).click();
        assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
        await capture(page,'学生工作台-手机宽度');pass('通知、行程、提案抽屉及390像素布局');
      }
      if(user==='club'||user==='admin'){if(user==='admin')await page.locator('.tabs button').filter({hasText:'全部场次'}).click();
        await page.locator('.office-list button').first().click();
        await page.locator('.el-drawer.office-detail:visible article').first().waitFor();
        await page.keyboard.press('Escape');pass(role+'场次办理抽屉');
      }
      if(user==='club'){
        await page.locator('.wb-shortcuts button').filter({hasText:'新建活动'}).click();
        await page.getByRole('dialog',{name:'新建活动'}).waitFor();
        await capture(page,'社团新建活动');await page.keyboard.press('Escape');pass('新建活动抽屉');
      }
      if(user==='gate'){
        await page.locator('.gate-open').first().click();
        const box=page.locator('dialog.gate-console[open]');
        await box.waitFor();
        for(const label of ['加入日历（ICS）','下载活动二维码海报']){
          const [file]=await Promise.all([page.waitForEvent('download'),box.getByRole('button',{name:label,exact:true}).click()]);
          assert(fs.statSync(await file.path()).size>100);
        }
        await box.getByRole('button',{name:'关闭',exact:true}).click();
        pass('签到工作台的活动海报及日历下载');
      }
      if(user==='operations'){
        await page.locator('.identity-list button').first().click();
        await page.locator('.el-drawer:visible fieldset').waitFor();
        await page.keyboard.press('Escape');pass('账号管理抽屉');
      }
      await page.close();
    }
    assert.deepEqual(faults,[]);pass('受测页面无未捕获的 JavaScript 异常');
    if(out)fs.writeFileSync(path.join(out,'checks.json'),JSON.stringify({base,checks},null,2));
  }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});



