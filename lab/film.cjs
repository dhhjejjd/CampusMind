// Record real browser frames, grouped by the currently demonstrated task.
const {chromium}=require('playwright-core');
const fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto');
const out=path.resolve(process.argv[2]),base=process.env.CAMPUS_URL||'http://127.0.0.1:18080';
const run='QA-'+crypto.randomUUID().replaceAll('-',''),title='校园影像开放日',pass={club:'clubdemo',admin:'admindemo',s001:'student1',s003:'student3',gate:'gatedemo'};
fs.mkdirSync(out,{recursive:true});let browser;const catalog=[];
const delay=ms=>new Promise(r=>setTimeout(r,ms));const card=p=>p.locator('.cards>article').filter({hasText:title});
async function role(id,w,h){
 const p=await browser.newPage({viewport:{width:w,height:h}});await p.goto(base);await p.locator('h1').waitFor();
 if(id!=='screen'){await p.locator('header select').selectOption(id);await p.locator('input[type=password]').fill(pass[id]);await p.getByText('载入',{exact:true}).click();}
 return p;
}
async function scene(heading,narration,p,act){
 const i=catalog.length,folder=path.join(out,String(i));fs.mkdirSync(folder,{recursive:true});let active=true,n=0;
 const capture=(async()=>{while(active){await p.screenshot({path:path.join(folder,String(n++).padStart(4,'0')+'.jpg'),type:'jpeg',quality:82});await delay(180)}})();
 try{await delay(450);await act();await delay(1700)}finally{active=false;await capture}
 catalog.push({heading,narration,folder:String(i),frames:n});fs.writeFileSync(path.join(out,'scenes.json'),JSON.stringify(catalog,null,2));
}
async function hit(p,label){await card(p).getByRole('button',{name:label,exact:true}).click()}
(async()=>{try{
 browser=await chromium.launch({executablePath:process.env.CHROME_PATH||'C:/Program Files/Google/Chrome/Application/chrome.exe',headless:true});
 const club=await role('club',1340,800),admin=await role('admin',1340,800),a=await role('s001',390,844),b=await role('s003',390,844),gate=await role('gate',1024,768),screen=await role('screen',1500,845);
 await scene('活动从草稿进入审批','社团为校园影像开放日创建一个席位。草稿保存后需要单独提交，学生暂时看不到这场活动。',club,async()=>{
 await club.getByPlaceholder('活动名称').fill(run+'-'+title);await club.getByLabel('场地',{exact:true}).selectOption('图书馆东馆');await club.getByLabel('容量',{exact:true}).fill('1');await club.getByText('保存草稿',{exact:true}).click();await hit(club,'提交审批')});
 await scene('校方批准发布','管理端接到待审任务，批准后学生才能报名。后端在发布前再次检查场地和时间冲突。',admin,async()=>{await hit(admin,'批准发布');await card(admin).scrollIntoViewIfNeeded()});
 await scene('学生报名与候补','第一个学生获得唯一席位。第二个学生在自己的手机页面看到活动满员，可以加入候补。',b,async()=>{await hit(a,'报名参加');await hit(b,'加入候补');await card(b).scrollIntoViewIfNeeded()});
 await scene('席位释放与递补','第一个学生取消后，候补学生自动转正。取消和递补属于同一笔数据库事务。',b,async()=>{await hit(a,'取消');await card(b).getByText('电子票二维码',{exact:true}).waitFor();await card(b).scrollIntoViewIfNeeded()});
 await scene('变更通知与知悉','管理员把场地改为图书馆。学生收到站内通知，点击确认后，组织者可以查询实际知悉情况。',b,async()=>{await card(admin).getByText('编辑时间与场地',{exact:true}).click();await card(admin).getByPlaceholder('新场地').fill('图书馆');await hit(admin,'变更场地');const section=b.locator('article[data-notice]').filter({hasText:'图书馆'});await section.getByRole('button',{name:'确认知悉'}).click();await section.scrollIntoViewIfNeeded()});
 await scene('展示电子票','票号跟随场次，换场后仍可使用。这里显示的是刚刚转正的学生自己的电子票。',b,async()=>{await hit(b,'电子票二维码');await b.locator('.qr').scrollIntoViewIfNeeded()});
 const token=await b.evaluate(async()=>{let img=document.querySelector('img[alt="入场二维码"]');await img.decode();let c=document.createElement('canvas');c.width=img.naturalWidth;c.height=img.naturalHeight;let x=c.getContext('2d');x.drawImage(img,0,0);let d=x.getImageData(0,0,c.width,c.height);return decodeQR(d.data,d.width,d.height).data});
 await scene('入场核验','签到员使用从票面解出的凭证核验。系统核对场次、授权和报名状态，并记录到场。',gate,async()=>{await card(gate).getByPlaceholder('输入或粘贴票号').fill(token);await hit(gate,'核验入场');await card(gate).scrollIntoViewIfNeeded()});
 await scene('现场统计与地图','现场大屏订阅节点广播，读取最新报名和到场人数。校园场馆使用明确标注的示意图。',screen,async()=>{await screen.evaluate(()=>window.scrollTo(0,0));await screen.getByLabel('场馆筛选').selectOption('图书馆')});
 await scene('名单导出与复盘','社团能够导出本场名单，核对实际到场率，并查看变更通知的已读和确认数量。',club,async()=>{await card(club).getByText('场次复盘',{exact:true}).click();const download=club.waitForEvent('download');await hit(club,'导出名单');await download;await card(club).scrollIntoViewIfNeeded()});
 await scene('图数据库推荐','最后，同步参与关系后，学生查询共同参与者参加的其他活动。推荐理由中的人数来自真实图查询。',a,async()=>{await admin.getByRole('button',{name:'同步关系图'}).click();await a.getByRole('button',{name:'查看关联推荐'}).click();await a.locator('.msg').scrollIntoViewIfNeeded()});
 }finally{await fetch(base+'/api/cleanup',{method:'POST',headers:{Authorization:'Basic '+Buffer.from('admin:admindemo').toString('base64')},body:new URLSearchParams({run})});if(browser)await browser.close()}})().catch(e=>{console.error(e);process.exitCode=1})

