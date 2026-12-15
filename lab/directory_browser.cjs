const {chromium}=require('playwright-core');
const {randomUUID}=require('node:crypto');
const fs=require('node:fs'), path=require('node:path');
const base=process.env.CAMPUS_URL||'http://127.0.0.1:18200';
const output=process.argv[2]||'.';
const run='QA-'+randomUUID().replaceAll('-','');
async function post(op,user,password,args) {
  const r=await fetch(base+'/api/'+op,{method:'POST',headers:{Authorization:'Basic '+Buffer.from(user+':'+password).toString('base64')},body:new URLSearchParams(args)});
  if(!r.ok)throw Error(await r.text());
  return r.json();
}
(async()=>{
  let browser;
  try{
    const {id}=await post('create','club','clubdemo',{title:run+'-星空讲座',place:'东区报告厅',capacity:3});
    await post('submit?id='+id,'club','clubdemo',{});
    await post('approve?id='+id,'admin','admindemo',{});
    await post('join?id='+id,'s001','student1',{});
    browser=await chromium.launch({executablePath:process.env.CHROME_PATH||'C:/Program Files/Google/Chrome/Application/chrome.exe',headless:true});
    async function login(user,password){
      const page=await browser.newPage({viewport:{width:1200,height:800}});
      await page.goto(base);await page.locator('header select').selectOption(user);
      await page.locator('input[type=password]').fill(password);
      await page.getByRole('button',{name:'载入',exact:true}).click();
      return page.locator('.venue-assistant');
    }
    const admin=await login('admin','admindemo');
    const vname=run+'-融创讲堂';
    await admin.getByText('场馆档案维护',{exact:true}).click();
    await admin.getByLabel('场馆名称').fill(vname);
    await admin.getByLabel('设备与设施').fill('投影,无障碍入口');
    await admin.getByLabel('入口指引').fill('从南侧入口入场');
    await admin.getByText('保存场馆',{exact:true}).click();
    await admin.getByText('场馆档案已保存').waitFor();
    const club=await login('club','clubdemo');
    await club.getByLabel('待换场活动').selectOption(String(id));
    await club.getByLabel('必需设施').fill('投影,无障碍入口');
    await club.getByText('比选已建档场馆').click();
    await club.getByRole('button',{name:'预览换至'+vname}).click();
    await club.getByText('预计通知 1 人',{exact:false}).waitFor();
    await club.screenshot({path:path.join(output,'场馆比选与影响预览.png')});
    await club.getByText('确认预览并提交').click();
    const row=admin.locator('article').filter({hasText:run+'-星空讲座'});
    await row.getByText('复核冲突并批准').click();
    await row.getByText('本批次已确认 0 / 1 人',{exact:false}).waitFor();
    const student=await browser.newPage({viewport:{width:390,height:844}});
    await student.goto(base);await student.locator('header select').selectOption('s001');
    await student.locator('input[type=password]').fill('student1');
    await student.getByRole('button',{name:'载入',exact:true}).click();
    const task=student.locator('section').filter({has:student.getByRole('heading',{name:'我的下一场'})});
    await task.getByText('从南侧入口入场',{exact:false}).waitFor();
    await task.screenshot({path:path.join(output,'手机换场待办.png')});
    await task.getByText('确认新地点').click();
    await club.getByText('批次回执名单',{exact:true}).click();
    const selector=club.getByLabel('变更批次');
    const option=await selector.locator('option').filter({hasText:run}).getAttribute('value');
    await selector.selectOption(option);
    await club.getByText('历史确认 1 / 1 人 · 目前可提醒 0 人').waitFor();
    console.log('PASS: venue creation, comparison, preview, approval, mobile acknowledgement, live roster');
  } finally {
    await browser?.close();
    await post('cleanup','admin','admindemo',{run});
  }
})().catch(e=>{console.error(e);process.exitCode=1});
