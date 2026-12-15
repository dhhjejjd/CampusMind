const {chromium,request}=require('playwright-core'),crypto=require('node:crypto'),fs=require('node:fs'),assert=require('node:assert/strict');
(async()=>{
 const b=await chromium.launch({executablePath:'C:/Program Files/Google/Chrome/Application/chrome.exe',headless:true});
 try{
 const p=await b.newPage(),api=await request.newContext(),base='http://127.0.0.1:'+process.argv[3];
 const passwords=JSON.parse(fs.readFileSync(process.argv[2],'utf8')),user='qa'+crypto.randomBytes(5).toString('hex');
 const token=(await (await api.post(base+'/api/auth/login',{form:{user:'operations',password:passwords.operations}})).json()).token;
 for(const [action,fragment,mode] of [['issueInvite','invite','register'],['issueReset','reset','recover']]){
 const r=await api.post(base+'/api/auth/'+action,{headers:{Authorization:'Bearer '+token},form:{user}});assert.ok(r.ok());
 const code=(await r.json()).code;let submits=0;
 const count=req=>{if(req.url().endsWith('/api/auth/'+mode)&&req.method()==='POST')submits++;};p.on('request',count);
 await p.goto(base+'/#'+fragment+'/'+user+'/'+code);
 const f=p.locator('[data-entry='+mode+']');await f.waitFor();assert.equal(await f.locator('input[autocomplete*="username"]').inputValue(),user);
 assert.equal(submits,0);assert.ok(!p.url().includes(code));
 await f.locator('input[name$="-password"]').fill(crypto.randomBytes(18).toString('hex'));await f.locator('button.primary').click();
 await p.getByText(/请离线保存一次性恢复码/).waitFor();assert.equal(submits,1);
 console.log('PASS '+mode+' link opens intended form, clears fragment, requires explicit submit');
 p.off('request',count);await p.goto('about:blank');
 }
 await api.dispose();
 }finally{await b.close();}
})().catch(e=>{console.error(e.message);process.exitCode=1;});
