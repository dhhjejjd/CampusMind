const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict'),{chromium}=require('playwright-core');
(async()=>{
 const url=process.env.CAMPUS_URL||'http://127.0.0.1:18088',out=process.argv[2];fs.mkdirSync(out,{recursive:true});
 const b=await chromium.launch({executablePath:process.env.CHROME_PATH||'C:/Program Files/Google/Chrome/Application/chrome.exe'});
 try{
 const p=await b.newPage({viewport:{width:1920,height:1080}}), api=async route=>{const r=await p.request.get(url+route);assert.ok(r.ok(),route);return r.json()};
 const board=await api('/api/board'),events=board.events;const hidden=[30,31,32,26,27,28,15,16],ids=events.map(e=>e.id);
 // This check uses the established Windows demonstration database.
 assert.ok(events.length>0);for(const id of hidden){assert.ok(!ids.includes(id));assert.ok(!(await p.request.get(url+'/api/detail?id='+id)).ok())}
 const sorted=a=>[...a].sort((x,y)=>x-y);assert.deepEqual(sorted((await api('/api/history')).map(e=>e.id)),sorted(ids));
 const sec=Math.floor(board.updated/1000),start=Date.parse(new Date((sec+28800)*1000).toISOString().slice(0,10)+'T00:00:00+08:00')/1000;
 const active=e=>e.starts<start+86400 && e.ends>start, today=events.filter(active);
 for(const period of ['today','week','nextWeek'])for(const metric of ['waiting','booked','arrived']){
  const res=await api('/board-metrics.jsp?period='+period+'&metric='+metric);
  const boundary=d=>Date.parse(d+'T00:00:00+08:00')/1000;
  const expected=events.filter(e=>e.ends>boundary(res.from)&&e.starts<boundary(res.until)).sort((a,b)=>b[metric]-a[metric]||a.starts-b.starts||a.id-b.id).slice(0,5);
  assert.deepEqual(res.rows.map(e=>[e.id,e[metric]]),expected.map(e=>[e.id,e[metric]]));
 }
 await p.goto(url+'/display.html');const k=p.locator('.wall-kpis strong');await k.first().waitFor();
 const values=(await k.allInnerTexts()).map(t=>parseInt(t));assert.deepEqual(values,[today.length,today.filter(e=>e.starts<=sec&&e.ends>sec).length,...['booked','arrived'].map(f=>today.reduce((n,e)=>n+e[f],0))]);
 const venues=board.venues.map(v=>({...v,count:events.filter(e=>e.venue_id===v.id).length,today:today.filter(e=>e.venue_id===v.id).length}));
 for(const v of venues){const pin=p.locator('.campus-map-image button').getByText(v.name+' · '+v.today,{exact:true});await pin.waitFor()}
 const buckets=await p.locator('.buckets strong').allInnerTexts();assert.equal(buckets.reduce((n,i)=>n+Number(i),0),board.trend.reduce((n,i)=>n+Number(i.n),0));
 await p.goto(url);await p.getByText(/访客浏览校园总览/).click();await p.getByRole('link',{name:'分时统计与场馆对比'}).click();const atlas=p.locator('.atlas');await atlas.locator('.venue-agenda li').first().waitFor();
 const select=atlas.locator('.venue-switch select');const unmapped=events.filter(e=>!e.venue_id);assert.ok(unmapped.length>0);
 await select.selectOption(unmapped[0].place);await atlas.getByText('暂无地图定位。',{exact:true}).waitFor();await atlas.locator('.venue-agenda').getByText(unmapped[0].title,{exact:true}).waitFor();
 await atlas.screenshot({path:path.join(out,'未定位场馆.png')});await select.selectOption('南教楼');await atlas.locator('.venue-agenda').getByText('编程实践：工程小实验',{exact:true}).waitFor();
 const password=JSON.parse(fs.readFileSync(process.env.CAMPUS_TEST_CREDENTIALS)).s001;const login=await p.request.post(url+'/api/auth/login',{form:{user:'s001',password}});
 await p.goto(url);await p.evaluate(x=>document.querySelector('#app').__vue_app__._container._vnode.component.proxy.signed(x),await login.json());await p.locator('.feed article').first().waitFor();
 assert.deepEqual(sorted(await p.locator('.feed article').evaluateAll(es=>es.map(e=>Number(e.id.split('-')[1])))),sorted(ids));
 await p.locator('.workspace-nav').getByText('校园总览').click();const overview=p.locator('.public-overview');await overview.locator('.campus-map-image button').first().waitFor();
 for(const v of venues)await overview.locator('.campus-map-image button').getByText(v.name+' · '+v.count,{exact:true}).waitFor();
 fs.writeFileSync(path.join(out,'公开数据对账.json'),JSON.stringify({updated:board.updated,published:ids,excludedFixtureIds:hidden,venues,unmapped:unmapped.map(e=>({id:e.id,name:e.place})),kpis:values,rankingComparisons:9,studentDirectoryMatches:true,historyMatches:true},null,2));
 console.log('通过：公开目录、公开历史、学生目录、公开详情过滤、6个场馆标记、9组排行榜、4项大屏指标、趋势桶与未定位场馆日程。')
 }finally{await b.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
