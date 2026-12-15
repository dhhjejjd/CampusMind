const {chromium}=require('playwright-core'),fs=require('node:fs'),crypto=require('node:crypto'),path=require('node:path'),cp=require('node:child_process');
const base='http://127.0.0.1:18080',run='QA-'+crypto.randomUUID().replaceAll('-',''),result={};let browser,id;
const credentials=JSON.parse(fs.readFileSync(process.env.CAMPUS_TEST_CREDENTIALS)),tokens={};
async function post(op,account,body){
 if(!tokens[account]){const reply=await fetch(base+'/api/auth/login',{method:'POST',body:new URLSearchParams({user:account,password:credentials[account]})});tokens[account]=(await reply.json()).token}
 const res=await fetch(base+'/api/'+op,{method:'POST',headers:{Authorization:'Bearer '+tokens[account]},body:new URLSearchParams(body)});if(!res.ok)throw Error(await res.text());return res.json()
}
async function relocate(place){
 await post('venueRequest?id='+id,'club',{place});
 const state=await (await fetch(base+'/api/state',{headers:{Authorization:'Bearer '+tokens.admin}})).json();
 const batch=state.changes.find(b=>b.event_id===id&&b.new_place===place&&b.status==='pending');
 await post('venueApprove?id='+id,'admin',{batch:batch.id})
}
const delay=ms=>new Promise(r=>setTimeout(r,ms));
(async()=>{try{
 id=(await post('create','club',{title:run+'-快照验收',place:'南教楼',capacity:1})).id;
 await post('submit?id='+id,'club',{});await post('approve?id='+id,'admin',{});
 browser=await chromium.launch({executablePath:process.env.CHROME_PATH||'C:/Program Files/Google/Chrome/Application/chrome.exe',headless:true});
 const page=await browser.newPage();const frames=[];page.on('websocket',s=>s.on('framereceived',f=>frames.push(f.payload)));
 await page.goto(base);await page.getByText('快照验收',{exact:true}).first().waitFor();
 // Hold one earlier complete server snapshot in the network layer.
 let captured,release,delivered;const waiting=new Promise(r=>captured=r),hold=new Promise(r=>release=r),done=new Promise(r=>delivered=r);let first=true;
 await page.route('**/api/board',async route=>{if(!first)return route.continue();first=false;const old=await route.fetch();captured();await hold;await route.fulfill({response:old});delivered()});
 await Promise.race([waiting,delay(22000).then(()=>{throw Error('no timed refresh')})]);
 await relocate('讲堂群');
 const card=page.locator('.cards>article').filter({hasText:'快照验收'});
 await card.getByText(new RegExp('讲堂群')).waitFor({timeout:8000});
 release();await done;await page.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r))));
 if(!(await card.innerText()).includes('讲堂群'))throw Error('Old snapshot overwrote the newer response');
 result.out_of_order='PASS';
 const before=(await(await fetch(base+'/api/state')).json()).events.map(e=>[e.id,e.booked,e.arrived,e.waiting]);
 const count=frames.length;const exe=process.env.CAMPUS_JAVA||'java';
 await new Promise((resolve,reject)=>{const proc=cp.spawn(exe,['-cp',process.env.CAMPUS_WAR_LIB+'/*',path.join(__dirname,'Replay.java')]);proc.once('error',reject);proc.once('exit',c=>c===0?resolve():reject(Error('Replay exit '+c)))});
 const deadline=Date.now()+4000;while(frames.length<count+2 && Date.now()<deadline)await delay(60);
 if(frames.length<count+2)throw Error('Did not receive both refresh messages');
 const after=(await(await fetch(base+'/api/state')).json()).events.map(e=>[e.id,e.booked,e.arrived,e.waiting]);if(JSON.stringify(before)!==JSON.stringify(after))throw Error('Aggregate drift');
 result.duplicate_broadcast={status:'本地验证通过',received:frames.length-count,unchanged_counts:true};
 if(frames.some(f=>f!=='refresh'))throw Error('Unexpected public socket payload');
 await page.context().setOffline(true);await relocate('图书馆东馆');
 await page.context().setOffline(false);await card.getByText(new RegExp('图书馆东馆')).waitFor({timeout:25000});
 result.reconnected='本地验证通过';result.ws_payload='refresh';
 }catch(e){result.error=String(e);process.exitCode=1}finally{
 if(browser)await browser.close();await post('cleanup','admin',{run});fs.writeFileSync(process.argv[2],JSON.stringify(result,null,2));console.log(result);
 }})()

