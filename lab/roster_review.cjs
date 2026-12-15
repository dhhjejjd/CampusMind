const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict'),{chromium}=require('playwright-core');
(async()=>{
const url=process.env.CAMPUS_URL,pw=JSON.parse(fs.readFileSync(process.env.CAMPUS_TEST_CREDENTIALS)),out=process.argv[2];
const browser=await chromium.launch({executablePath:process.env.CHROME_PATH||'C:/Program Files/Google/Chrome/Application/chrome.exe'});
try{for(const width of [390,1280]){
 const p=await browser.newPage({viewport:{width,height:850}});p.setDefaultTimeout(10000);
 const login=async user=>{const r=await p.request.post(url+'/api/auth/login',{form:{user,password:pw[user]}});assert.ok(r.ok());return r.json()};
 const user=await login('club');await p.goto(url);await p.evaluate(s=>document.querySelector('#app').__vue_app__._container._vnode.component.proxy.signed(s),user);
 await p.getByRole('searchbox').fill('名单验收');await p.locator('.office-detail').getByRole('button',{name:'现场名单与复盘'}).click();
 const d=p.locator('dialog.roster'),rows=d.locator('tbody tr');await d.getByText('匹配 35 人').waitFor();assert.equal(await rows.count(),30);
 const first=await rows.locator('td:first-child').allInnerTexts();await d.getByText('下一页',{exact:true}).click();await d.getByText('2 / 2').waitFor();assert.equal(await rows.count(),5);assert.ok((await rows.locator('td:first-child').allInnerTexts()).every(id=>!first.includes(id)));
 await d.getByLabel('参与状态').selectOption('in');await d.getByText('匹配 8 人').waitFor();assert.equal(await rows.count(),8);
 await d.getByLabel('学生账号').fill('demo25');await d.getByText('查询',{exact:true}).click();await d.getByText('匹配 1 人').waitFor();assert.equal(await rows.first().innerText(),'demo25\t已签到');
 await d.getByText('到场复盘',{exact:true}).click();await d.getByText('25.0%',{exact:true}).waitFor();await d.screenshot({path:path.join(out,'全场到场复盘-'+width+'.png')});
 await d.getByRole('button',{name:'现场名单',exact:true}).click();await d.getByLabel('参与状态').selectOption('waiting');await d.getByText('匹配 0 人').waitFor();await d.getByRole('button',{name:'清除筛选',exact:true}).click();await d.getByText('匹配 35 人').waitFor();
 await d.getByLabel('参与状态').selectOption('offered');await d.getByText('匹配 1 人').waitFor();await d.screenshot({path:path.join(out,'待确认名单-'+width+'.png')});assert.ok(await d.evaluate(e=>e.scrollWidth<=e.clientWidth+1));
 const id=await p.evaluate(()=>document.querySelector('#app').__vue_app__._container._vnode.component.proxy.reportEvent.id);
 const query=url+'/event-desk.jsp?op=report&id='+id;for(const other of ['club2','s003','admin']){const s=await login(other),r=await p.request.get(query,{headers:{Authorization:'Bearer '+s.token}});assert.equal(r.status(),other==='admin'?200:403)}
 const last=await p.request.get(query+'&page=999',{headers:{Authorization:'Bearer '+user.token}});assert.equal((await last.json()).page,1);
 console.log(width+'：35条记录分两页，精确账号与状态组合筛选正确；已确认32人、已签到8人，到场率25.0%，筛选后全场口径不变；越界页已纠正，角色权限通过。');
 await p.close()
}}finally{await browser.close()}
})().catch(e=>{console.error(e.message);process.exitCode=1});

