const {chromium}=require('playwright-core'),assert=require('node:assert/strict')
const url=process.env.CAMPUS_UI_URL.replace('127.0.0.1','localhost')
const pw=JSON.parse(require('fs').readFileSync(process.env.CAMPUS_UI_ACCOUNTS)).s001
;(async()=>{
const b=await chromium.launch({executablePath:process.env.CAMPUS_BROWSER})
try{
 const p=await b.newPage(),cdp=await p.context().newCDPSession(p)
 p.setDefaultTimeout(8000)
 await cdp.send('WebAuthn.enable')
 await cdp.send('WebAuthn.addVirtualAuthenticator',{options:{protocol:'ctap2',transport:'internal',hasResidentKey:true,hasUserVerification:true,isUserVerified:true,automaticPresenceSimulation:true}})
 p.on('response',r=>{if(r.url().includes('/passkeys/'))console.log(r.url().split('/').pop(),r.status())})
 p.on('pageerror',e=>console.log(e.name))
 const click=name=>p.getByRole('button',{name,exact:true}).click()
 await p.goto(url)
 await p.getByPlaceholder('输入校园账号').fill('s001')
 await p.getByPlaceholder('输入密码',{exact:true}).fill(pw)
 await click('登录');await p.waitForURL('**/#/home')
 const profile=async name=>{await p.goto(url+'/#/profile');await click(name);await p.getByPlaceholder('当前密码').fill(pw);await click('继续')}
 await profile('绑定通行密钥')
 await p.getByText('添加通行密钥').waitFor()
 async function login(){
  await p.evaluate(()=>sessionStorage.clear())
  await p.goto(url+'/#/login');await p.reload()
  await click('使用设备解锁登录')
  const result=p.waitForResponse(r=>r.url().endsWith('/passkeys/assertion'))
  await click('用设备解锁登录')
  return result
 }
 const ok=await login();assert(ok.ok());await p.waitForURL('**/#/home')
 const replay=await p.request.post(ok.url(),{headers:{Origin:url},data:ok.request().postDataJSON()})
 assert([400,401,403].includes(replay.status()))
 await profile('解除绑定');await p.getByText('绑定通行密钥',{exact:true}).waitFor()
 assert([400,401,403].includes((await login()).status()))
 console.log('PASS virtual passkey enrollment, passwordless login, replay denial, removal and revoked login')
}finally{await b.close()}
})()
