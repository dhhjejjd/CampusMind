const {chromium}=require('playwright-core'),assert=require('node:assert/strict'),fs=require('fs')
;(async()=>{
const b=await chromium.launch({channel:'msedge'})
try{
const p=await b.newPage(),url='http://127.0.0.1:18088/'
p.setDefaultTimeout(13000)
await p.goto(url+'#/login')
await p.getByPlaceholder('输入校园账号').fill('s001')
await p.getByPlaceholder('输入密码',{exact:true}).fill(JSON.parse(fs.readFileSync(process.env.CAMPUS_UI_ACCOUNTS)).s001)
await p.getByRole('button',{name:'登录',exact:true}).first().click()
await p.waitForURL('**/#/home')


await p.goto(url+'#/chat')
const box=p.locator('.cloud-status:visible')
await box.locator('summary').click()
const r=p.waitForResponse(r=>r.url().includes('cloud=status'))
await box.getByText('刷新配置').click()
const status=await (await r).json()
assert.deepEqual(Object.keys(status).sort(),['configured','lastSuccess','model','provider'])
assert.equal(status.provider,"deepseek")
console.log('PASS student status',status)
await box.screenshot({path:'../status144.png'})
const o=await b.newPage()
await o.goto(url+'#/login')
await o.getByPlaceholder('输入校园账号').fill('operations')
await o.getByPlaceholder('输入密码',{exact:true}).fill(JSON.parse(fs.readFileSync(process.env.CAMPUS_UI_ACCOUNTS)).operations)
await o.getByRole('button',{name:'登录',exact:true}).first().click()
await o.waitForURL('**/#/home')
await o.goto(url+'#/ops')
await o.getByText(/本节点暂无成功生成记录/).waitFor()
await o.getByRole('button',{name:'刷新指标'}).click()
await o.getByText(/deepseek-v4-pro/).waitFor()
console.log('PASS operations')
}finally{await b.close()}
})()

