const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict'),{chromium}=require('playwright-core');
(async()=>{
 const base=process.env.CAMPUS_URL||'http://127.0.0.1:18088',dir=process.argv[2],pw=JSON.parse(fs.readFileSync(process.env.CAMPUS_TEST_CREDENTIALS,'utf8'));
 fs.mkdirSync(dir,{recursive:true});const b=await chromium.launch({executablePath:process.env.CHROME_PATH||'C:/Program Files/Google/Chrome/Application/chrome.exe'});const results=[];
 try{for(const width of [1280,390]){
  const p=await b.newPage({viewport:{width,height:width===390?844:820}});let errors=[];p.on('pageerror',e=>errors.push(e.message));
  await p.goto(base);await p.locator('.entry-form form').first().waitFor({timeout:6000});
  await p.locator('.entry-photo img').evaluate(i=>i.decode());await p.screenshot({path:path.join(dir,'登录-'+width+'.png')});
  assert.equal(await p.locator('.entry-form summary').count(),0);assert.ok(await p.locator('.entry-tabs').isVisible());
  async function noOverflow(name){const w=await p.evaluate(()=>[document.documentElement.scrollWidth,innerWidth]);if(w[0]>w[1]+2)console.log(await p.evaluate(()=>[...document.querySelectorAll('main *')].filter(e=>e.getBoundingClientRect().right>innerWidth+1).slice(0,10).map(e=>[e.tagName,e.className,e.innerText?.slice(0,18)])));assert.ok(w[0]<=w[1]+2,name+' '+w);results.push(width+' '+name);}
  await noOverflow('登录');await p.getByRole('button',{name:'注册',exact:true}).click();await p.locator('[data-entry=register]').waitFor();await p.locator('.entry-tabs').getByRole('button',{name:'登录',exact:true}).click();await p.getByRole('button',{name:'找回密码',exact:true}).click();assert.equal(await p.locator('[name=recovery-code]').count(),0);await p.getByRole('button',{name:'使用注册时保存的备用码'}).click();await p.locator('[data-entry=recover]').waitFor();await p.getByRole('button',{name:'返回登录',exact:true}).click();
  for(const [user,role] of [['s001','学生'],['club','社团'],['gate','签到员'],['admin','校方']]){
   const resp=await p.request.post(base+'/api/auth/login',{form:{user,password:pw[user]}});assert.ok(resp.ok());
   await p.evaluate(s=>document.querySelector('#app').__vue_app__._container._vnode.component.proxy.signed(s),await resp.json());
   await p.locator('.workspace-nav').waitFor();if(user==='admin')await p.locator('.tabs button').filter({hasText:'全部场次'}).click();await p.locator('.cards article').first().waitFor();
   await noOverflow(role+'目录');if(user==='s001'){
    const picture=p.locator('.event-media img').first();await picture.scrollIntoViewIfNeeded();await picture.evaluate(i=>i.decode());
    const fallback=await p.evaluate(()=>{
     const app=document.querySelector('#app').__vue_app__._container._vnode.component.proxy;
     const item={id:-10,place:'图书馆总馆',title:'校园摄影展',phase:'live'};
     const first=app.photo(item);app.failedCover[first.url]=true;const backup=app.photo(item);delete app.failedCover[first.url];
     return [first.description,backup,app.photo({...item,title:'未指定主题'})];
    });assert.deepEqual(fallback,['摄影主题配图 · Jakob Owens',null,null]);await p.evaluate(()=>scrollTo(0,0));
    await p.screenshot({path:path.join(dir,'活动目录-'+width+'.png')});
    const title=p.locator('.card-title').first();await title.click();await p.locator('.eventdialog[open] h2').first().waitFor();await p.screenshot({path:path.join(dir,'活动详情-'+width+'.png')});await p.locator('.eventdialog[open] .detail-back').click();}
   if(user==='gate'){await p.getByRole('button',{name:'进入核验',exact:true}).first().click();await p.waitForFunction(()=>document.querySelector('.gate-console .subtitle')?.textContent || document.querySelector('.gate-console .result')?.textContent);assert.ok(await p.locator('.gate-console .subtitle').innerText());await p.screenshot({path:path.join(dir,'现场核验-'+width+'.png')});
   const consolePanel=p.locator('.gate-console');await consolePanel.getByText('查询记录与人工补签',{exact:true}).click();
   await consolePanel.getByLabel('学生账号').fill('s001');await consolePanel.getByRole('button',{name:'核对此人签到结果'}).click();await p.waitForFunction(()=>/已入账|尚无动态签到记录/.test(document.querySelector('.gate-console .result').textContent));await p.locator('.gate-console .exit').click();}await p.locator('.workspace-nav button').filter({hasText:/活动助手与计划|组织活动|场地与提案|使用指南/}).click();for(const btn of await p.locator('.task-menu button').all()){await btn.click();assert.equal(await btn.getAttribute('aria-pressed'),'true');await noOverflow(role+' · '+await btn.innerText());}
   await noOverflow(role+'工具');await p.locator('.workspace-nav').getByRole('button',{name:'消息与记录',exact:true}).click();await noOverflow(role+'消息');
  }
  await p.goto(base);await p.getByRole('button',{name:/访客浏览/}).click();await p.getByRole('link',{name:'分时统计与场馆对比'}).click();await p.locator('.atlas').waitFor();await p.waitForFunction(()=>document.querySelector('#app').__vue_app__._container._vnode.component.proxy.updated>0);await p.locator('canvas[data-ready=true]').waitFor();await noOverflow('访客地图');await p.locator('.atlas').scrollIntoViewIfNeeded();await p.screenshot({path:path.join(dir,'场馆总览-'+width+'.png')});
  assert.deepEqual(errors,[]);const select=p.locator('.map-place select');const option=await select.locator('option').evaluateAll(all=>all.find(o=>o.value&&/· [1-9]/.test(o.textContent))?.value);assert.ok(option);
  await select.selectOption(option);await p.waitForFunction(v=>decodeURIComponent(location.hash).includes(v),option);await p.locator('.venue-agenda a').first().click();await p.locator('.eventdialog[open]').waitFor();await p.locator('.detail-back').click();assert.equal(await select.inputValue(),option);assert.deepEqual(errors,[]);await p.close();}
  console.log(results.join('\n'));
 }finally{await b.close()}
})().catch(e=>{console.error(e.message);process.exitCode=1;});

