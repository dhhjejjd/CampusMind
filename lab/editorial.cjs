const {chromium}=require('playwright-core');
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
(async()=>{
 const dir=path.resolve(process.argv[2]),b=await chromium.launch({headless:true,executablePath:process.env.CHROME_PATH||'C:/Program Files/Google/Chrome/Application/chrome.exe'});
 const p=await b.newPage({viewport:{width:1440,height:960}}),results={};const errors=[];p.on('pageerror',e=>errors.push(e.message));
 try{
  await p.goto(process.env.CAMPUS_URL||'http://127.0.0.1:18080');
  const chartData=()=>p.evaluate(()=>echarts.getInstanceByDom(document.querySelector('#chart')).getOption().xAxis[0].data);
  await p.getByLabel('场馆筛选').selectOption('南教楼');await p.waitForFunction(()=>document.querySelector('.boardgrid h2').textContent.includes('南教楼'));
  assert.deepEqual(await chartData(),['天文科普讲座']);assert.equal(await p.locator('.cards>article').count(),1);results.linkedVenue='PASS';
  await p.locator('header select').selectOption('s001');await p.locator('input[type=password]').fill('student1');await p.getByRole('button',{name:'载入',exact:true}).click();
  await p.locator('.cards>article').first().waitFor();await p.evaluate(()=>Promise.all([...document.images].map(i=>i.decode())));
  await p.screenshot({path:path.join(dir,'08-学生活动画报.png')});
  await p.getByRole('button',{name:'我的日程',exact:true}).click();
  const wet=p.locator('.cards>article').filter({hasText:'湿地声景分享会'});await wet.waitFor();
  const file=p.waitForEvent('download');await wet.getByRole('button',{name:'导出日历'}).click();const d=await file;let ics=fs.readFileSync(await d.path(),'utf8');
  assert(ics.includes('BEGIN:VEVENT')&&ics.includes('DTSTART:')&&ics.includes('湿地声景分享会')&&ics.includes('LOCATION:讲堂群'));results.agendaAndICS='PASS';
  await wet.getByRole('button',{name:'详情',exact:true}).click();await p.getByRole('dialog').waitFor();assert((await p.getByRole('dialog').innerText()).includes('候补规则'));await p.keyboard.press('Escape');
  await p.getByRole('button',{name:'全部活动',exact:true}).click();await p.getByRole('searchbox').fill('不存在的场馆');await p.getByText('没有符合条件的活动。',{exact:false}).waitFor();
  await p.getByRole('button',{name:'重置筛选'}).click();await wet.waitFor();results.detailsSearchEmpty='PASS';
  await p.setViewportSize({width:390,height:844});await p.evaluate(()=>scrollTo(0,0));await p.screenshot({path:path.join(dir,'09-学生手机首页.png')});
  await p.getByRole('button',{name:'演示自检'}).click();let dialog=p.getByRole('dialog');await dialog.waitFor();let text=await dialog.innerText();assert(text.includes('横向溢出 0 px'));assert(text.includes('异常 0 幅'));assert(!text.includes('请复核'),text);
  results.mobileInspection=text;await p.screenshot({path:path.join(dir,'10-演示自检.png')});await p.keyboard.press('Escape');assert.equal(await p.getByRole('dialog').count(),0);
  assert.deepEqual(errors,[]);results.pageErrors=errors;results.pass=true;
 }finally{await b.close();fs.writeFileSync(path.join(dir,'界面专项检查.json'),JSON.stringify(results,null,2))}
})().catch(e=>{console.error(e);process.exitCode=1})
