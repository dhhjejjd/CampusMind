const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const {chromium}=require('playwright-core');
(async()=>{
  const url=process.env.CAMPUS_URL;assert.equal(new URL(url).port,'18512','use disposable fixture');
  const pw=JSON.parse(fs.readFileSync(process.env.CAMPUS_TEST_CREDENTIALS));
  const out=process.argv[2];fs.mkdirSync(out,{recursive:true});
  const browser=await chromium.launch({executablePath:process.env.CHROME_PATH||'C:/Program Files/Google/Chrome/Application/chrome.exe'});
  try{
    const apiContext=await browser.newContext(),sessions={};
    async function api(user,op,form){
      const r=await apiContext.request.fetch(url+'/api/'+op,{method:form?'POST':'GET',form,headers:user?{Authorization:'Bearer '+sessions[user]}:{}});
      assert.ok(r.ok(),op+' '+r.status());return r.json();
    }
    for(const user of ['club','admin','s002','s003'])sessions[user]=(await api(null,'auth/login',{user,password:pw[user]})).token;
    const starts=Math.floor(Date.now()/1000)+86400*(12+(await api(null,'board')).events.length),place='南教楼';
    async function create(title,when){
      const {id}=await api('club','create',{title,place,starts:when,ends:when+1800,deadline:when,capacity:1});
      await api('club','submit?id='+id,{});await api('admin','approve?id='+id,{});return id;
    }
    const photo='摄影构图交流',book='文学阅读讨论',id=await create(photo,starts);
    const readingId=await create(book,starts+7200);
    const tickets=async user=>(await api(user,'state')).mine.filter(t=>t.event_id===id);
    for(const [user,interest,title,state] of [['s002','摄影',photo,'booked'],['s003','阅读',book,'waiting']]){
      const p=await browser.newPage({viewport:{width:390,height:844}});
      await p.goto(url);
      const login=p.locator('[data-entry=login]');await login.getByLabel('登录账号').fill(user);await login.getByLabel('登录密码').fill(pw[user]);await login.getByRole('button',{name:'登录',exact:true}).click();
      await p.locator('.workspace-nav').getByText('活动助手与计划').click();
      const tool=p.locator('.student-concierge');await tool.getByText('本次兴趣与查询设置').click();await tool.getByRole('button',{name:interest,exact:true}).click();
      await tool.getByLabel('给活动助手发消息').fill('推荐'+place+'的活动');await tool.getByRole('button',{name:'发送',exact:true}).click();
      const rows=tool.locator('.agent-matches li');await rows.first().getByText('本次选择：'+interest,{exact:false}).waitFor();assert.equal(await rows.first().locator('h3').innerText(),title);
      if(state==='waiting'){
        await tool.getByRole('button',{name:'仅看有余位'}).click();await tool.getByText(/找到 1 场/).waitFor();assert.equal(await rows.count(),1);
        await tool.getByRole('button',{name:'包含候补'}).click();await tool.getByText(/找到 2 场/).waitFor();
      }
      await rows.filter({hasText:photo}).getByRole('button',{name:state==='booked'?'办理报名':'加入候补'}).click();
      const confirm=tool.locator('.agent-confirm');await confirm.waitFor();assert.equal((await tickets(user)).length,0);
      const submit=confirm.getByText('确认办理',{exact:true});
      await submit.evaluate(el=>{el.click();el.click()});
      await tool.locator('.assistant-receipt h3').getByText(state==='booked'?'席位已确认':'已加入候补').waitFor();
      await tool.locator('.assistant-receipt').screenshot({path:path.join(out,state+'-回执.png')});
      await tool.getByRole('button',{name:'查看这次行程'}).click();
      await p.locator('#journey-'+id).waitFor();assert.equal(await p.evaluate(()=>document.activeElement.id),'journey-'+id);
      assert.deepEqual((await tickets(user)).map(t=>t.state),[state]);
      console.log(user,interest,'推荐首项',title,'重复确认后本人票据',state,'行程定位通过');
      if(state==='waiting'){
        await p.locator('.workspace-nav').getByText('活动助手与计划').click();
        await tool.getByLabel('给活动助手发消息').fill('报名 #'+readingId);
        await tool.getByRole('button',{name:'发送',exact:true}).click();
        await confirm.waitFor();
        await api('admin','move?id='+readingId,{place,capacity:1,starts:starts+7200,ends:starts+9000,deadline:Math.floor(Date.now()/1000)-5});
        await confirm.getByText('确认办理',{exact:true}).click();
        await tool.getByText('该场次当前未开放报名，本次未提交。').waitFor();
        assert.ok(!(await api(user,'state')).mine.some(t=>t.event_id===readingId));
        console.log('准备后关闭报名，确认时显示未开放，未生成票据。');
      }
      await p.context().close();
    }
    const event=(await api(null,'board')).events.find(e=>e.id===id);assert.equal(event.booked,1);assert.equal(event.waiting,1);
    console.log('同场 1 席，最终已确认 1，候补 1；两份本人行程已与公开汇总核对。');
  }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1});
