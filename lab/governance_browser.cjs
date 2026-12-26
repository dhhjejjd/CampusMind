const {chromium}=require('playwright-core');
const fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto');
const base=process.env.CAMPUS_URL||'http://127.0.0.1:18080',out=path.resolve(process.argv[2]),frames=process.argv[3]&&path.resolve(process.argv[3]);
const creds=JSON.parse(fs.readFileSync(process.env.CAMPUS_TEST_CREDENTIALS,'utf8'));
const run='QA-'+crypto.randomUUID().replaceAll('-',''),title='示范校区 · 校园空间观察课',uid='v'+crypto.randomUUID().slice(0,8),pw=crypto.randomBytes(18).toString('hex');
const tokens={},results=[];let browser,active,stop=false;
const delay=ms=>new Promise(r=>setTimeout(r,ms));
async function api(op,body,token,grant){
 const r=await fetch(base+'/api/'+op,{method:body?'POST':'GET',headers:{...(token?{Authorization:'Bearer '+token}:{}),...(grant?{'X-Campus-Grant':grant}:{})},body:body?new URLSearchParams(body):undefined});
 const j=await r.json();if(!r.ok)throw Error(r.status+': '+j.error);return j;
}
async function auth(u){return tokens[u]||=(await api('auth/login',{user:u,password:creds[u]||pw})).token}
async function page(w=1280,h=800){const p=await browser.newPage({viewport:{width:w,height:h}});await p.goto(base);return p}
async function login(p,u,password){const pane=p.locator('.account-pane');await pane.locator('summary').first().click();await pane.getByLabel('账号',{exact:true}).fill(u);await pane.getByLabel('密码',{exact:true}).fill(password);await pane.getByText('提交',{exact:true}).click();await pane.getByText('退出全部设备',{exact:true}).waitFor();await pane.locator('summary').first().click()}
const card=p=>p.locator('.cards>article').filter({hasText:title});
async function snap(p,section,file){active=null;await section.scrollIntoViewIfNeeded();await section.screenshot({path:path.join(out,file+'.png')});active=p;await delay(400)}
(async()=>{fs.mkdirSync(out,{recursive:true});if(frames)fs.mkdirSync(frames,{recursive:true});
browser=await chromium.launch({executablePath:process.env.CHROME_PATH||'C:/Program Files/Google/Chrome/Application/chrome.exe',headless:true});let capture;
try{
 const admin=await auth('admin'),club=await auth('club'),system=await auth('operations');
 const screen=await page(1600,900),student=await page(390,844),staff=await page(),school=await page();
 if(frames)capture=(async()=>{let n=0;while(!stop){if(active)try{await active.screenshot({path:path.join(frames,String(n++).padStart(5,'0')+'.jpg'),type:'jpeg',quality:76})}catch{}await delay(180)}})();
 const scene=screen.locator('.scene-panel');await scene.locator('canvas').waitFor();
 await scene.getByText('自动巡览').click();await snap(screen,scene,'示范校区三维现场');await delay(1000);await scene.getByText('暂停巡览').click();active=null;
 const acc=student.locator('.account-pane');await acc.locator('summary').first().click();await acc.getByLabel('办理事项').selectOption('register');await acc.getByLabel('账号',{exact:true}).fill(uid);await acc.getByLabel('密码',{exact:true}).fill(pw);await acc.getByText('提交',{exact:true}).click();await acc.getByText('请离线保存一次性恢复码',{exact:false}).waitFor();
 await acc.getByLabel('密码',{exact:true}).fill(pw);await acc.getByText('提交',{exact:true}).click();await acc.getByText('退出全部设备').waitFor();await acc.locator('summary').first().click();results.push('浏览器注册与登录');
 await login(staff,'club',creds.club);await login(school,'admin',creds.admin);
 const start=Math.floor(Date.now()/1000)+86400*5;
 const eid=(await api('create',{title:run+'-'+title,place:'南教楼',capacity:2,starts:start,ends:start+1800,deadline:start},club)).id;
 await snap(staff,card(staff),'社团活动提交');
 await card(staff).getByText('提交审批',{exact:true}).click();active=staff;
 await card(school).getByText('批准发布',{exact:true}).waitFor();await snap(school,card(school),'校方审批场次');
 await card(school).getByText('批准发布',{exact:true}).click();results.push('社团提交与校方审批');
 const s=await auth(uid);await card(student).getByText('报名参加',{exact:true}).click();await card(student).getByText('电子票二维码',{exact:true}).waitFor();
 const candidate=(await api('venueCompare?id='+eid+'&needs=',null,club)).find(v=>v.id==='tdw-library');if(candidate.reasons.length)throw Error(candidate.reasons.join(','));
 const prev=await api('venuePreview?id='+eid,{venue:candidate.id},club);await api('venueSubmit?id='+eid,{preview:prev.preview},club);
 const batch=school.locator('.venue-assistant>article').filter({hasText:title});await batch.getByText('复核冲突并批准').click();
 const task=student.locator('section').filter({has:student.getByRole('heading',{name:'我的下一场'})});await task.getByText('确认新地点').waitFor();await snap(student,task,'学生新地点确认');await task.getByText('确认新地点').click();
 await scene.getByLabel('定位至场馆').selectOption(candidate.id);await scene.locator('article').filter({hasText:title}).waitFor();await snap(screen,scene,'换场后的三维场馆');results.push('手机待办及三维场馆同步');
 active=null;const ticket=(await api('state',null,s)).mine.find(x=>x.event_id===eid).token;
 const operator='gate2';await api('auth/grant',{user:operator,role:'gate',scope:eid,expires:Math.floor(Date.now()/1000)+3600},system);
 const gate=await page(1024,768);await login(gate,operator,creds[operator]);await gate.locator('.account-pane summary').first().click();
 const selector=gate.getByLabel('当前工作身份');await selector.selectOption({index:1});await gate.locator('.account-pane summary').first().click();
 const gc=card(gate);
 await card(student).getByText('电子票二维码',{exact:true}).click();
 const qr=await student.getByAltText('入场二维码').getAttribute('src');
 await gate.evaluate(()=>Object.defineProperty(navigator.mediaDevices,'getUserMedia',{configurable:true,value:async()=>{throw new DOMException('模拟权限拒绝','NotAllowedError')}}));
 await gc.getByText('摄像头扫码').click();await gate.locator('.msg').filter({hasText:'未能使用摄像头，请手动输入票号'}).waitFor();await gc.getByPlaceholder('输入或粘贴票号').waitFor();
  await gate.evaluate(url=>{
    Object.defineProperty(navigator.mediaDevices,'getUserMedia',{value:async()=>{
      const img=new Image();img.src=url;await img.decode();const c=document.createElement('canvas');c.width=c.height=320;
      const ctx=c.getContext('2d');const draw=()=>{ctx.fillStyle='white';ctx.fillRect(0,0,320,320);ctx.drawImage(img,32,32,256,256)};draw();const stream=c.captureStream(8);const timer=setInterval(draw,120);stream.getTracks()[0].addEventListener('ended',()=>clearInterval(timer));return stream;}});
  },qr);

 await gc.getByText('摄像头扫码').click();await gate.getByText('核验成功，已记录到场',{exact:false}).waitFor();
 results.push('真实电子票合成视频流经 jsQR 解码并核验；手工入口可用，物理摄像头待测');

 await scene.locator('article').filter({hasText:title}).getByText('到场 1 人',{exact:false}).waitFor();await snap(screen,scene,'签到后场馆对账');
 await gc.screenshot({path:path.join(out,'签到工作台实测.png'),maskColor:'#8c969c',mask:[gc.getByPlaceholder('输入或粘贴票号')]});
 const downloaded=staff.waitForEvent('download');await card(staff).getByText('导出复盘汇总',{exact:true}).click();const exported=await downloaded;if(!exported.suggestedFilename().includes('复盘汇总'))throw Error('wrong export purpose');results.push('社团浏览器导出复盘汇总');
 const ot=await auth(operator),grant=(await api('auth/me',null,ot)).grants.find(g=>g.scope_id===String(eid));
 await api('auth/revoke',{user:operator,grant:grant.gid},system);
 active=null;await gc.getByPlaceholder('输入或粘贴票号').fill(ticket);await gc.getByRole('button',{name:'核验入场'}).click();await gate.locator('.msg').filter({hasText:'无此权限'}).waitFor();
 const audit=await api('auth/audit?action=/checkin',null,system);if(!audit.some(a=>a.resource_id===String(eid)&&a.result==='denied'))throw Error('missing denial');
 results.push('授权场次核验、撤权后拒绝及审计');
 await scene.getByText('二维场馆列表').click();await scene.locator('.plan-grid button').first().waitFor();await scene.getByText('三维视图').click();
 const cv=scene.locator('canvas');await cv.scrollIntoViewIfNeeded();const before=await cv.evaluate(c=>c.toDataURL());await scene.getByText('俯视',{exact:true}).click();const after=await cv.evaluate(c=>c.toDataURL());if(before===after)throw Error('view unchanged');
 await scene.getByText('复位').click();results.push('二维降级、俯视与复位');
 fs.writeFileSync(path.join(out,'整改浏览器验收.json'),JSON.stringify({status:'本地验证通过',results},null,2));
}finally{stop=true;if(capture)await capture;try{await api('auth/close',{current:pw},await auth(uid))}catch{}await api('cleanup',{run},await auth('admin'));await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1})
