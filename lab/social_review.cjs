const {chromium}=require('playwright-core');
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
(async()=>{
const url=process.env.CAMPUS_URL,dir=process.argv[2],pw=JSON.parse(fs.readFileSync(process.env.CAMPUS_TEST_CREDENTIALS)),b=await chromium.launch({executablePath:process.env.CHROME_PATH||'C:/Program Files/Google/Chrome/Application/chrome.exe'});
try{for(const width of [390,1280]){
 const p=await b.newPage({viewport:{width,height:850}}),errors=[];p.on('pageerror',e=>errors.push(e.message));
 await p.goto(url);const r=await p.request.post(url+'/api/auth/login',{form:{user:'s001',password:pw.s001}});assert.ok(r.ok());const session=await r.json();
 await p.evaluate(s=>document.querySelector('#app').__vue_app__._container._vnode.component.proxy.signed(s),session);
 const publicState=async()=>{const response=await p.request.get(url+'/buddies.jsp',{headers:{Authorization:'Bearer '+session.token}});assert.ok(response.ok());return (await response.json()).mine};
 const before=await publicState();
 await p.locator('.workspace-nav').getByText('活动助手与计划').click();await p.locator('.task-menu').getByText('活动提案').click();
 await p.locator('.wish-filters').getByText('我提出的').click();const row=p.locator('.wish-item').filter({hasText:'摄影工作坊'}).first();await row.getByText('查看已发布活动').waitFor();
 await row.scrollIntoViewIfNeeded();await row.screenshot({path:path.join(dir,'我的提案-'+width+'.png')});
 await row.getByText('查看已发布活动').click();const detail=p.locator('.eventdialog[open]');const title=await detail.locator('h2').innerText();await detail.locator('.detail-more summary').click();await detail.getByText('找人一起参加').click();
 const f=p.locator('.buddy-form');await f.waitFor();assert.equal(await f.getByLabel('活动或项目主题').inputValue(),title.slice(0,60));assert.ok(await f.getByLabel('有空从').inputValue());assert.ok(await f.getByLabel('到',{exact:true}).inputValue());
 await f.scrollIntoViewIfNeeded();await f.screenshot({path:path.join(dir,'结伴意愿-'+width+'.png')});assert.deepEqual(await publicState(),before);
 await f.getByRole('button',{name:'放弃本次修改'}).click();assert.deepEqual(await publicState(),before);assert.ok(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+2));assert.deepEqual(errors,[]);await p.close();
 console.log(width+'：学生从本人提案打开正式场次，再带入主题与时段；进入与放弃均未修改服务端公开意愿。');
}}finally{await b.close()}
})().catch(e=>{console.error(e.message);process.exitCode=1});
