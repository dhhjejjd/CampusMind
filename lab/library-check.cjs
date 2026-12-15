const {chromium}=require('playwright-core'),fs=require('fs'),assert=require('node:assert/strict')
;(async()=>{
const b=await chromium.launch({executablePath:process.env.CAMPUS_BROWSER})
try{
const p=await b.newPage({viewport:{width:1366,height:850}})
p.setDefaultTimeout(9000)
const click=name=>p.getByRole('button',{name,exact:true}).first().click()
await p.goto(process.env.CAMPUS_UI_URL)
await p.getByPlaceholder('输入校园账号').fill('s001')
await p.getByPlaceholder('输入密码',{exact:true}).fill(JSON.parse(fs.readFileSync(process.env.CAMPUS_UI_ACCOUNTS)).s001)
await click('登录')
await p.locator('.week').waitFor()
const url=process.env.CAMPUS_UI_URL
const peer=await b.newPage()
await peer.goto(url)
await peer.getByPlaceholder('输入校园账号').fill('s002')
await peer.getByPlaceholder('输入密码',{exact:true}).fill(JSON.parse(fs.readFileSync(process.env.CAMPUS_UI_ACCOUNTS)).s002)
await peer.getByRole('button',{name:'登录',exact:true}).click()
await peer.locator('.week').waitFor()

const call=(page,path='',method='GET',body)=>page.evaluate(async ({path,method,body})=>{
 const r=await fetch(path.startsWith('/api/')?path:'/api/knowledge'+path,{method,headers:{Authorization:'Bearer '+sessionStorage.getItem('zx-session'),'Content-Type':method==='POST'?'application/json':'application/octet-stream'},body})
 const txt=await r.text();let data;try{data=JSON.parse(txt)}catch{data=txt}
 return {status:r.status,data}
},{path,method,body})
const list=await call(p)
console.log('documents',list.status)
assert.equal(list.status,200)
const id=require('crypto').randomUUID(),path='/qa/'+id,put=path+'?format=txt&name=test.txt&expectedVersion=0'
const text='摄影展志愿者在图书馆总馆集合。物料预算为 768 元。'
assert.equal((await call(p,put,'PUT',text)).status,202)
assert.equal((await call(p,put,'PUT',text)).status,409)
for(let i=0;i<12;i++){if((await call(p,path)).data.state==='ready')break;await p.waitForTimeout(500)}
assert.equal((await call(p,path)).data.state,'ready')
assert.equal((await call(p,path+'?download=true')).data,text)
assert.equal((await call(peer,path+'?download=true')).status,404)
assert.equal((await call(p,path+'/preview')).data.sources[0].text,text)
const ask=page=>call(page,'/api/ai/chat/stream','POST',JSON.stringify({mode:'rag',question:'物料预算',scope:'qa',workflow:false}))
assert(JSON.stringify((await ask(p)).data).includes('768'))
assert(!JSON.stringify((await ask(peer)).data).includes('768'))
assert.equal((await call(p,put.replace('Version=0','Version=1'),'PUT','新的文件内容')).status,202)
const hist=page=>call(page,path+'/edit','POST',JSON.stringify({action:'history',version:2,previous:1}))
assert.equal((await hist(p)).data,text)
assert.equal((await hist(peer)).status,404)
assert.equal((await call(p,path+'?expectedVersion=2','DELETE')).status,202)
assert.equal((await hist(p)).status,404)
console.log('PASS previous version retrieval, isolation and purge')
assert(!JSON.stringify((await ask(p)).data).includes('768'))
console.log('PASS upload, stale version, download, preview, cross-account denial, sourced retrieval, deletion')
}finally{await b.close()}
})()
