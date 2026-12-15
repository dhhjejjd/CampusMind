const {chromium}=require('playwright-core');
const fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto');
const base=process.env.CAMPUS_URL||'http://127.0.0.1:18080';
const dir=path.resolve(process.argv[2]||'reports');
fs.mkdirSync(dir,{recursive:true});
const run='QA-'+crypto.randomUUID().replaceAll('-','');
const results=[],accounts={s001:'student1',s002:'student2',admin:'admindemo',club:'clubdemo',gate:'gatedemo'};
const title=run+'-天文观测开放日';
let browser;
async function login(role,width,height){
  const context=await browser.newContext({viewport:{width,height},deviceScaleFactor:1});
  const page=await context.newPage();await page.goto(base);
  await page.locator('h1').waitFor();
  if(role!=='screen'){
    await page.locator('header select').selectOption(role);await page.locator('input[type=password]').fill(accounts[role]);
    await page.getByRole('button',{name:'载入',exact:true}).click();
    await page.waitForFunction(()=>document.querySelector('.hero .live')?.textContent.includes('实时连接')&&!document.querySelector('.hero .live').textContent.includes('等待读取'));
  }
  return page;
}
const card=p=>p.locator('.cards>article').filter({hasText:'天文观测开放日'});
async function snap(page,file){await page.screenshot({path:path.join(dir,file+'.png'),animations:'disabled'});}
async function click(p,name){await card(p).getByRole('button',{name,exact:true}).click();}
(async()=>{
 try{
  browser=await chromium.launch({executablePath:process.env.CHROME_PATH||'C:/Program Files/Google/Chrome/Application/chrome.exe',headless:true,args:['--disable-background-networking']});
  const club=await login('club',1440,900),admin=await login('admin',1440,900),student=await login('s001',390,844),gate=await login('gate',1024,768),screen=await login('screen',1600,900);
  const notices=[];screen.on('websocket',ws=>ws.on('framereceived',e=>notices.push(e.payload)));
  await snap(screen,'01-现场大屏');
  await club.getByPlaceholder('活动名称').fill(title);await club.getByPlaceholder('场地',{exact:true}).fill('观测平台');await club.getByLabel('容量',{exact:true}).fill('1');
  await club.getByRole('button',{name:'保存草稿'}).click();await card(club).getByText('提交审批',{exact:true}).waitFor();
  await card(club).scrollIntoViewIfNeeded();await snap(club,'02-社团草稿');await click(club,'提交审批');await card(admin).getByText('批准发布',{exact:true}).waitFor();
  await card(admin).scrollIntoViewIfNeeded();await snap(admin,'03-校方审批');await click(admin,'批准发布');await click(student,'报名参加');
  await card(student).getByText('电子票二维码',{exact:true}).waitFor();await click(student,'电子票二维码');
  const qr=await student.getByAltText('入场二维码').getAttribute('src');await snap(student,'04-学生电子票');
  results.push('浏览器创建、送审、批准、跨端报名与票面通过');
  await gate.evaluate(url=>{
    Object.defineProperty(navigator.mediaDevices,'getUserMedia',{value:async()=>{
      const img=new Image();img.src=url;await img.decode();const c=document.createElement('canvas');c.width=c.height=320;
      const ctx=c.getContext('2d');const draw=()=>{ctx.fillStyle='white';ctx.fillRect(0,0,320,320);ctx.drawImage(img,32,32,256,256)};draw();const stream=c.captureStream(8);const timer=setInterval(draw,120);stream.getTracks()[0].addEventListener('ended',()=>clearInterval(timer));return stream;}});
  },qr);
  await click(gate,'摄像头扫码');await gate.getByText('核验成功，已记录到场',{exact:false}).waitFor();await snap(gate,'05-签到核验');
  results.push('使用真实票面图像生成视频流：浏览器 jsQR 解码、服务端核验通过。物理摄像头未测。');
  await screen.context().setOffline(true);await card(admin).getByText('编辑时间与场地',{exact:true}).click();await card(admin).getByPlaceholder('新场地').fill('星野露台');await click(admin,'变更场地');
  await screen.context().setOffline(false);await card(screen).getByText(/星野露台/).first().waitFor();
  await card(screen).scrollIntoViewIfNeeded();await snap(screen,'06-重连后场次');
  results.push('离线大屏重新联机后显示最新场地');
  console.log(results);fs.writeFileSync(path.join(dir,'浏览器验收.json'),JSON.stringify({pass:true,results},null,2));
 }catch(e){fs.writeFileSync(path.join(dir,'浏览器验收.json'),JSON.stringify({pass:false,results,error:String(e)},null,2));console.error(e);process.exitCode=1;}
 finally{
  await fetch(base+'/api/cleanup',{method:'POST',headers:{Authorization:'Basic '+Buffer.from('admin:admindemo').toString('base64')},body:new URLSearchParams({run})}).catch(()=>{});
  if(browser)await browser.close();
 }
})()

