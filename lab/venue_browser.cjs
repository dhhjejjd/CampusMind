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
    const club=await login('club','clubdemo');
    await club.locator('form').filter({hasText:'已发布活动'}).locator('select').selectOption(String(id));
    await club.locator('form').filter({hasText:'已发布活动'}).locator('input').fill('北区报告厅');
    await club.getByText('检查冲突并提交').click();
    await club.getByText('待校方复核',{exact:false}).waitFor();
    const admin=await login('admin','admindemo');
    const row=admin.locator('article').filter({hasText:run});
    await row.getByText('复核冲突并批准').click();
    await row.getByText('本批次已确认 0 / 1 人',{exact:false}).waitFor();
    await row.getByText('提醒尚未确认的在册学生').click();
    await row.getByText('已提醒 1 人',{exact:false}).waitFor();
    await admin.screenshot({path:path.join(output,'换场助手实测.png')});
    console.log('PASS: club form, administrator approval, recipient and reminder counts');
  } finally {
    await browser?.close();
    await post('cleanup','admin','admindemo',{run});
  }
})().catch(e=>{console.error(e);process.exitCode=1});
