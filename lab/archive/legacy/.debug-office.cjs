const {chromium}=require('playwright-core');
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
(async()=>{
 const url=process.env.CAMPUS_URL||'http://127.0.0.1:18088',out=process.argv[2],creds=JSON.parse(fs.readFileSync(process.env.CAMPUS_TEST_CREDENTIALS));
 const run='QA-'+require('node:crypto').randomUUID().replaceAll('-',''), title=run+'-课程交流',reason='请将名额调整为 18 人再提交。';
 fs.mkdirSync(out,{recursive:true});
 const b=await chromium.launch({executablePath:process.env.CHROME_PATH||'C:/Program Files/Google/Chrome/Application/chrome.exe'});
 const sessions={},pages={},errors=[];
 try{
 for(const role of ['club','admin']){
  const p=pages[role]=await b.newPage({viewport:{width:role==='club'?390:1280,height:850}});
  p.setDefaultTimeout(6000);p.on('pageerror',e=>errors.push(e.message));await p.goto(url);
  const r=await p.request.post(url+'/api/auth/login',{form:{user:role,password:creds[role]}});assert.ok(r.ok());sessions[role]=await r.json();
  await p.evaluate(s=>document.querySelector('#app').__vue_app__._container._vnode.component.proxy.signed(s),sessions[role]);
 }
 const c=pages.club,a=pages.admin;
 async function refresh(p){await p.evaluate(()=>document.querySelector('#app').__vue_app__._container._vnode.component.proxy.refresh())}
 async function action(p,op,fn){console.log("starting",op);const done=p.waitForResponse(r=>new URL(r.url()).pathname==='/api/'+op && r.request().method()==='POST');await fn();console.log("clicked",op);const r=await done;console.log("response",op);assert.ok(r.ok(),op+' '+await r.text());await p.waitForFunction(()=>!document.querySelector('#app').__vue_app__._container._vnode.component.proxy.busy)}
 await c.locator('.new-activity').click();const f=c.locator('.draft-form');
 await f.getByLabel('活动名称').fill(title);await f.getByLabel('场地',{exact:true}).fill(run);await f.getByLabel('开始时间').fill('2027-04-12T15:00');await f.getByLabel('结束时间').fill('2027-04-12T16:30');await f.getByLabel('报名截止').fill('2027-04-12T14:00');
 await action(c,'create',()=>f.getByText('保存草稿').click());
 console.log(await c.evaluate(()=>{const v=document.querySelector('#app').__vue_app__._container._vnode.component.proxy;return [v.workId,v.workspace,v.tab,v.message,v.workEvent?.title,document.querySelector('.office-detail')?.innerText?.slice(0,220)]}));const detail=c.locator('.office-detail');await detail.getByText('课程交流',{exact:true}).waitFor();await action(c,'submit',()=>detail.getByText('提交审批').click());
 async function select(p){console.log("selecting");await refresh(p);console.log("refreshed");await p.getByRole('searchbox').fill(run);await p.locator('.office-list button').filter({hasText:'课程交流'}).click()}
 await select(a);const ad=a.locator('.office-detail');await ad.getByText('退回修改',{exact:true}).click();await ad.getByLabel('需要修改的内容').fill(reason);
 await action(a,'reject',()=>ad.getByText('发送退回意见').click());await c.locator('.tabs button').filter({hasText:'退回修改'}).click();await select(c);
 await detail.getByText('审批退回：'+reason,{exact:true}).waitFor();await c.screenshot({path:path.join(out,'社团退回意见-390.png')});
 await detail.getByText('编辑时间与场地').click();await detail.getByPlaceholder('调整容量').fill('18');await action(c,'move',()=>detail.getByText('保存场次修改').click());await action(c,'submit',()=>detail.getByText('提交审批').click());
 await select(a);await ad.getByText(/18 人/).first().waitFor();await a.screenshot({path:path.join(out,'校方待审详情-1280.png')});await action(a,'approve',()=>ad.getByText('批准发布').click());
 const board=await (await a.request.get(url+'/api/board')).json();assert.ok(board.events.some(e=>e.title===title && e.capacity===18 && e.phase==='live'));
 assert.deepEqual(errors,[]);console.log('通过：创建草稿、首次提交、校方退回、社团读取意见、调整名额、再次提交、校方批准、公开目录核对18人。');
 }finally{try{if(sessions.admin){const r=await pages.admin.request.post(url+'/api/cleanup',{form:{run},headers:{Authorization:'Bearer '+sessions.admin.token}});assert.ok(r.ok())}}finally{await b.close()}}
})().catch(e=>{console.error(e.message);process.exitCode=1});



