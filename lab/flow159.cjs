const {chromium}=require('playwright-core'),assert=require('node:assert/strict'),fs=require('fs')
;(async()=>{
const b=await chromium.launch({channel:'msedge'})
try{
let pending='';for(const role of ['club','admin','gate']){const p=await b.newPage(),url='http://127.0.0.1:18088/'
p.setDefaultTimeout(13000)
await p.goto(url+'#/login')
await p.getByPlaceholder('输入校园账号').fill(role)
await p.getByPlaceholder('输入密码',{exact:true}).fill(JSON.parse(fs.readFileSync(process.env.CAMPUS_UI_ACCOUNTS))[role])
await p.getByRole('button',{name:'登录',exact:true}).first().click()
await p.waitForURL('**/#/home')

await p.waitForTimeout(900)
await p.setViewportSize({width:390,height:844})
const tab=name=>p.locator('.workbench nav button').filter({hasText:name})
const task=p.locator('.workbench .task')
const detail=p.locator('.el-drawer:visible')
if(role==='club'){
 await tab('需修改').click()
 assert.match(await task.first().innerText(),/开始时间已过/)
 await task.first().click()
 await detail.getByText('修改申请',{exact:true}).waitFor()
 await p.keyboard.press('Escape')
 await p.goto(url+'#/home')
 await tab('待审核').click()
 await task.first().click()
 await detail.waitFor()
 pending=new URLSearchParams(p.url().split('?')[1]).get('id')
 assert(pending)
 await p.keyboard.press('Escape')
 await p.goto(url+'#/home')
 await p.locator('.workbench .start').click()
 await p.locator('.el-dialog:visible').first().waitFor()
 console.log('club draft and new dialog, pending',pending)
}else if(role==='admin'){
 await p.getByLabel('搜索工作任务').fill('南教楼')
 await task.first().click()
 await detail.getByText('批准发布',{exact:true}).waitFor()
 await detail.getByText('退回修改',{exact:true}).waitFor()
 assert.equal(new URLSearchParams(p.url().split('?')[1]).get('id'),pending)
 console.log('admin same id',pending)
}else{
 await tab('可核验').click()
 assert.equal(await task.count(),0)
 await tab('待开放').click()
 await p.getByLabel('搜索工作任务').fill('主入口')
 await task.first().click()
 await detail.getByText(/距离开放还有/).waitFor()
 assert.equal(await detail.getByText('开启现场核验').count(),0)
 console.log('gate not yet open PASS')
}
await p.close()}
}finally{await b.close()}
})()
