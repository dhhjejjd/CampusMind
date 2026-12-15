const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict'),{chromium}=require('playwright-core');
(async()=>{
 const url=process.env.CAMPUS_URL||'http://127.0.0.1:18088',pw=JSON.parse(fs.readFileSync(process.env.CAMPUS_TEST_CREDENTIALS)),out=process.argv[2];
 assert.equal(new URL(url).port,'18513','use disposable publishing fixture');
 fs.mkdirSync(out,{recursive:true});const run='QA-'+require('node:crypto').randomUUID().replaceAll('-','');
 const b=await chromium.launch({executablePath:process.env.CHROME_PATH||'C:/Program Files/Google/Chrome/Application/chrome.exe'});
 const p=await b.newPage({viewport:{width:390,height:850}});p.setDefaultTimeout(9000);const sessions={},errors=[];p.on('pageerror',e=>errors.push(e.message));
 const h=u=>u?{Authorization:'Bearer '+sessions[u].token}:{};
 async function api(u,op,form){const r=await p.request.fetch(url+'/api/'+op,{method:form?'POST':'GET',headers:h(u),form});assert.ok(r.ok(),op);return r.json()}
 let id;async function ver(){const r=await p.request.get(url+'/event-desk.jsp?op=covers',{headers:h('club')});return (await r.json()).find(x=>x.event_id===id)?.version||''}
 const editor=p.locator('.cover-studio[open]'),edit=async()=>{await p.getByRole('button',{name:'编辑活动封面'}).click();await editor.waitFor()};
 try{
 for(const u of ['admin','club','s003'])sessions[u]=await api(null,'auth/login',{user:u,password:pw[u]});
 id=(await api('club','create',{title:'摄影器材交流',place:'图书馆东馆',capacity:10})).id;
 await p.goto(url);const signed=(page,s)=>page.evaluate(s=>document.querySelector('#app').__vue_app__._container._vnode.component.proxy.signed(s),s);
 await signed(p,sessions.club);await p.getByRole('searchbox').fill('图书馆东馆');await edit();
 const file=path.resolve('src/main/webapp/assets/camera.webp');
 async function choose(){await editor.locator('input[type=file]').setInputFiles(file);await editor.getByRole('button',{name:'保存封面'}).waitFor();await editor.locator('.wide-preview').evaluate(i=>i.decode())}
 await editor.locator('input[type=file]').setInputFiles({name:'notes.txt',mimeType:'text/plain',buffer:Buffer.from('cover format check')});await editor.getByRole('alert').waitFor();assert.equal(await ver(),'');await choose();assert.equal(await ver(),'');await editor.getByText('关闭',{exact:true}).click();assert.equal(await ver(),'');
 await edit();await choose();const before=await editor.locator('.wide-preview').getAttribute('src');await editor.getByLabel('放大').fill('2');await editor.getByLabel('水平位置').fill('25');assert.notEqual(await editor.locator('.wide-preview').getAttribute('src'),before);
 await editor.screenshot({path:path.join(out,'封面预览-390.png')});await editor.getByText('保存封面').click();await editor.waitFor({state:'detached'});const first=await ver();assert.ok(first);
 const imageURL=url+'/event-desk.jsp?op=image&id='+id;assert.equal((await p.request.get(imageURL,{headers:h('s003')})).status(),403);
 await api('club','submit?id='+id,{});
 const reviewer=await b.newPage();await reviewer.goto(url);await signed(reviewer,sessions.admin);
 await reviewer.getByRole('searchbox').fill('图书馆东馆');
 const preview=reviewer.locator('.approval-cover img');await preview.waitFor();await preview.evaluate(i=>i.decode());
 const source=await p.request.get(imageURL,{headers:h('club')});
 const rendered=await preview.evaluate(async i=>Array.from(new Uint8Array(await (await fetch(i.src)).arrayBuffer())));
 assert.ok(Buffer.from(rendered).equals(await source.body()));await reviewer.locator('.approval-cover').screenshot({path:path.join(out,'待审原封面.png')});
 await reviewer.getByRole('button',{name:'批准发布',exact:true}).click();
 await reviewer.locator('.approval-receipt').waitFor();await reviewer.close();console.log('通过：发布前校方预览与主办方上传封面逐字节一致。');
 const student=await b.newPage({viewport:{width:1280,height:850}});await student.goto(url);await signed(student,sessions.s003);await student.getByRole('searchbox').fill('图书馆东馆');const card=student.locator('#event-'+id);await student.waitForFunction(([id,v])=>document.querySelector('#event-'+id+' img')?.getAttribute('src')?.includes(v),[id,first]);await card.locator('img').evaluate(i=>i.decode());assert.ok((await card.locator('img').getAttribute('src')).includes(first));
 await card.locator('.card-title').click();await student.locator('.eventdialog[open] .detailcover').evaluate(i=>i.decode());assert.ok((await student.locator('.eventdialog .detailcover').getAttribute('src')).includes(first));
 await edit();await choose();await editor.getByText('保存封面').click();await editor.waitFor({state:'detached'});const second=await ver();assert.notEqual(first,second);
 await student.locator('.detail-back').click();
 await student.locator('.workspace-nav').getByText('校园总览').click();
 const overview=student.locator('.public-overview');await overview.locator('aside select').selectOption('图书馆东馆');
 await overview.locator('aside').getByRole('button',{name:'摄影器材交流',exact:true}).click();
 await student.waitForFunction(v=>document.querySelector('.eventdialog[open] .detailcover')?.getAttribute('src')?.includes(v),second);
 assert.equal(await student.locator('.eventdialog[open] .media-credit').innerText(),'活动封面');
 await student.locator('.detail-back').click();await overview.locator('aside select').waitFor();assert.equal(await overview.locator('aside select').inputValue(),'图书馆东馆');
 await student.getByRole('button',{name:'← 返回工作台'}).click();await card.locator('.card-title').click();
 console.log('通过：发布者换图后从校园地图打开活动显示最新版本，返回保留原场馆。');
 async function remove(u,version){return (await p.request.post(url+'/event-desk.jsp?op=remove&id='+id+'&version='+encodeURIComponent(version),{headers:h(u)})).status()}
 assert.equal(await remove('club',first),409);assert.equal(await remove('s003',second),403);assert.equal(await ver(),second);
 await edit();await editor.getByText('移除自定义封面').click();await editor.getByText('确认移除').click();await editor.waitFor({state:'detached'});assert.equal(await ver(),'');
 await student.locator('.detail-back').click();await student.evaluate(()=>document.querySelector('#app').__vue_app__._container._vnode.component.proxy.refresh());await student.waitForFunction(id=>document.querySelector('#event-'+id+' img')?.getAttribute('src')==='/assets/camera.webp',id);assert.deepEqual(errors,[]);
 console.log('通过：选图与关闭均未写入、裁切改变预览、保存、草稿图片权限、学生列表与详情显示同一版本、替换、旧版本冲突、普通学生不可移除、移除后恢复摄影主题配图。');
 }finally{try{if(id){const v=await ver();if(v)await p.request.post(url+'/event-desk.jsp?op=remove&id='+id+'&version='+encodeURIComponent(v),{headers:h('club')})}if(sessions.admin)await api('admin','cleanup',{run})}finally{await b.close()}}
})().catch(e=>{console.error(e.message);process.exitCode=1});

