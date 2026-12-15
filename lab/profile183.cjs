// Only synthetic accounts provisioned by profile183.py. Local preview and real accounts are excluded.
const fs=require('node:fs'),assert=require('node:assert/strict'),{chromium}=require('playwright-core')
async function run(){
 const port=Number(process.env.CAMPUS_FIXTURE_PORT)
 const creds=process.env.CAMPUS_UI_ACCOUNTS
 assert.ok(port>1024&&port<65536&&![18080,18081,18082,18088,18880].includes(port))
 assert.match(creds,/[/\\]cm175-[\w-]+[/\\]private-accounts\.json$/)
 const root='http://127.0.0.1:'+port+'/',out=process.env.OUT||'work/profile183'
 fs.mkdirSync(out,{recursive:true})
 const browser=await chromium.launch(process.env.CAMPUS_BROWSER?{executablePath:process.env.CAMPUS_BROWSER}:{channel:'msedge'})
 const login=async uid=>{
  const p=await browser.newPage({viewport:{width:1366,height:900}})
  p.setDefaultTimeout(12000)
  await p.goto(root+'#/login')
  await p.getByPlaceholder('输入校园账号').fill(uid)
  await p.getByPlaceholder('输入密码',{exact:true}).fill(JSON.parse(fs.readFileSync(creds))[uid])
  await p.getByRole('button',{name:'登录',exact:true}).click()
  await p.waitForURL('**/#/home')
  await p.goto(root+'#/profile')
  await p.getByText('编辑资料',{exact:true}).waitFor()
  return p
 }
 try{
  const p=await login('s003')
  const tap=async label=>p.getByRole('button',{name:label,exact:true}).click()
  const photo=async color=>{
   const data=await p.evaluate(color=>{
    const c=document.createElement('canvas');c.width=480;c.height=360
    const g=c.getContext('2d');g.fillStyle=color;g.fillRect(0,0,480,360)
    g.fillStyle='#f5b545';g.beginPath();g.arc(200,128,70,0,2*Math.PI);g.fill()
    return c.toDataURL('image/png').split(',')[1]
   },color)
   await p.locator('.card-editor input[type=file]').setInputFiles({name:'fixture.png',mimeType:'image/png',buffer:Buffer.from(data,'base64')})
   await p.locator('.card-editor canvas').waitFor()
  }
  await tap('编辑资料')
  await p.locator('.card-editor input[type=text]').fill('星河')
  await photo('#001144')
  await p.locator('.card-editor input[type=range]').press('ArrowRight')
  await p.locator('.card-editor canvas').press('ArrowRight')
  await p.waitForTimeout(360)
  await p.screenshot({path:out+'/edit.png'})
  await tap('保存修改')
  await p.locator('.identity h2').getByText('星河').waitFor()
  const a=await p.locator('.identity img').getAttribute('src')
  assert.ok(a.startsWith('data:image/jpeg;base64,')&&a===await p.locator('button.avatar img').getAttribute('src'))
  await p.reload()
  await p.locator('.identity img').waitFor()
  assert.ok(a===await p.locator('.identity img').getAttribute('src'))
  const second=await login('s003')
  await second.locator('.identity img').waitFor()
  assert.ok(a===await second.locator('.identity img').getAttribute('src'))
  await second.close()
  await p.setViewportSize({width:320,height:740})
  await tap('更换头像')
  await photo('#027884')
  await p.waitForTimeout(300)
  assert.ok(await p.locator('.card-editor footer').evaluate(f=>f.getBoundingClientRect().bottom<=innerHeight))
  await p.screenshot({path:out+'/edit-mobile.png'})
  assert.ok(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1&&document.querySelector('.card-editor').scrollWidth<=document.querySelector('.card-editor').clientWidth+1))
  await tap('保存修改')
  await p.locator('.card-editor').waitFor({state:'hidden'})
  assert.ok(a!==await p.locator('.identity img').getAttribute('src'))
  await tap('编辑资料')
  await tap('移除头像')
  await tap('撤销')
  await p.locator('.preview img').waitFor()
  await tap('移除头像')
  await tap('保存修改')
  await p.locator('.identity img').waitFor({state:'detached'})
  await p.reload()
  await p.locator('.identity h2').getByText('星河').waitFor()
  assert.equal(await p.locator('.identity img').count(),0)
  console.log('PASS profile 1366/320, change nickname, crop, toolbar, reload, second login, replace, undo and remove')
 } finally{await browser.close()}
}
run().catch(e=>{console.error(e.name,e.message.split('\n')[0],e.stack.split('\n').filter(s=>s.includes('profile183.cjs')).slice(-1));process.exitCode=1})
