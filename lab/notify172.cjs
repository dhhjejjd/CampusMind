const {chromium}=require('playwright-core'),assert=require('node:assert/strict'),fs=require('fs')
;(async()=>{
const b=await chromium.launch({channel:'msedge'})
try{
const role='s001',ctx=await b.newContext(),p=await ctx.newPage(),url='http://127.0.0.1:18088/'
let due=100
await ctx.route('**/todo.jsp',r=>r.fulfill({json:{now:500,tasks:[{task_id:'test172',title:'private-task',due_at:due}]}}))
await ctx.addInitScript(()=>{
 window.notifications=[]
 window.Notification=class{
 static permission='default'
 static async requestPermission(){return this.permission=window.allow?'granted':'denied'}
 constructor(name,opts){window.notifications.push(opts.body)}
 }
})
p.setDefaultTimeout(13000)
await p.goto(url+'#/login')
await p.getByPlaceholder('输入校园账号').fill(role)
await p.getByPlaceholder('输入密码',{exact:true}).fill(JSON.parse(fs.readFileSync(process.env.CAMPUS_UI_ACCOUNTS))[role])
await p.getByRole('button',{name:'登录',exact:true}).first().click()
await p.waitForURL('**/#/home')

const q=await ctx.newPage()
await q.addInitScript(t=>sessionStorage.setItem('zx-session',t),await p.evaluate(()=>sessionStorage.getItem('zx-session')))
await q.goto(url+'#/home')
for(const tab of [p,q])await tab.locator('.brief .lead').click()
const toggle=p.locator('.brief .notice-setting')
await toggle.click()
await p.getByText(/未获通知权限/).first().waitFor()
const count=async()=>{const vals=(await Promise.all([p,q].map(tab=>tab.evaluate(()=>window.notifications)))).flat();assert(vals.every(x=>!x.includes('private-task')));return vals.length}
assert.equal(await count(),0)
await p.evaluate(()=>window.allow=true)
await q.evaluate(()=>Notification.permission='granted')
await toggle.click()
async function refresh(){await Promise.all([p,q].map(tab=>tab.evaluate(()=>window.dispatchEvent(new Event('zx-todo-sync')))));await p.waitForTimeout(850)}
await refresh()
assert.equal(await count(),1)
await refresh()
assert.equal(await count(),1)
due=200
await refresh()
assert.equal(await count(),2)
for(let i=1;i<=8;i++){
 due=200+i
 await refresh()
 assert.equal(await count(),2+i)
}
await toggle.click()
due=300
await refresh()
assert.equal(await count(),10)
console.log('PASS denied, permission, two tabs, dedup, reschedule, opt out, privacy')
}finally{await b.close()}
})()
