const fs=require('fs'),{chromium}=require('playwright-core');
(async()=>{const b=await chromium.launch({executablePath:(process.env.CHROME_PATH||'C:/Program Files/Google/Chrome/Application/chrome.exe')});try{
const p=await b.newPage({viewport:{width:1280,height:900}}),out=(process.env.CAMPUS_EVIDENCE_DIR||'.')+'/';
await p.goto((process.env.CAMPUS_URL||'http://127.0.0.1:18088').replace(/\/$/,'')+'/');const form=p.locator('[data-entry=login]');await form.getByLabel('登录账号').fill('s001');await form.getByLabel('登录密码',{exact:true}).fill(JSON.parse(fs.readFileSync(process.env.CAMPUS_TEST_CREDENTIALS)).s001);await form.locator('button.primary').click();
await p.locator('.workspace-nav').getByText('活动助手与计划').click();await p.locator('.task-menu').getByText('活动提案').click();
const row=p.locator('.wish-item').filter({hasText:'摄影工作坊 · 学生共创'}).filter({has:p.getByRole('button',{name:'查看已发布活动'})}).first();
await row.waitFor();await row.screenshot({path:out+'愿望板已发布.png'});await row.getByRole('button',{name:/查看已发布活动/}).click();await p.locator('dialog.eventdialog[open]').waitFor();console.log('页面可打开愿望板、显示已发布状态、跳转场次详情');
}finally{await b.close()}})().catch(e=>{console.error(e.message);process.exitCode=1});
