const fs=require('fs'),{chromium}=require('playwright-core');
(async()=>{const b=await chromium.launch({executablePath:(process.env.CHROME_PATH||'C:/Program Files/Google/Chrome/Application/chrome.exe')});try{
 const p=await b.newPage({viewport:{width:1280,height:960}}),out=(process.env.CAMPUS_EVIDENCE_DIR||'.')+'/',url=(process.env.CAMPUS_URL||'http://127.0.0.1:18088').replace(/\/$/,'')+'/';
 await p.goto(url+'room-screen.html?event='+process.env.CAMPUS_ROOM_EVENT+'');await p.getByText(/三张主题相关的照片/).waitFor();await p.screenshot({path:out+'活动公开投影.png'});
 await p.goto(url);await p.getByLabel('账号',{exact:true}).fill('club');await p.getByLabel('密码',{exact:true}).fill(JSON.parse(fs.readFileSync(process.env.CAMPUS_TEST_CREDENTIALS)).club);await p.locator('form button.primary').click();await p.getByRole('button',{name:'活动愿望板',exact:true}).click();
 await p.getByRole('button',{name:'查看场次 #'+process.env.CAMPUS_ROOM_EVENT,exact:true}).click();const dlg=p.locator('dialog.eventdialog[open]');await dlg.getByText('场次互动与主持台').click();await dlg.getByRole('button',{name:'负责人确认并发布纪要'}).waitFor();
 await dlg.getByText('场次复盘与后续改进').click();await dlg.getByText(/本场票单的已签到/).waitFor();await dlg.getByText('场次复盘与后续改进').scrollIntoViewIfNeeded();await dlg.locator('details').filter({hasText:'场次复盘与后续改进'}).last().screenshot({path:out+'主持人场次复盘.png'});console.log('两页面复核成功');
}finally{await b.close()}})().catch(e=>{console.error(e.message);process.exitCode=1});
