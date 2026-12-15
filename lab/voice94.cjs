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
console.log('native',await p.evaluate(()=>[!!(window.SpeechRecognition||window.webkitSpeechRecognition),!!window.speechSynthesis]))
await p.addInitScript(()=>{
 window.SpeechRecognition=class{
 start(){window.rec=this;this.onstart()}
 stop(){this.onend()}
 abort(){this.aborted=true}
 }
 window.speechSynthesis.speak=u=>window.voice=u.text
 window.speechSynthesis.cancel=()=>window.voice=''
})
await p.goto(url+'/#/chat')
await p.reload()
await click('新对话')
const input=p.locator('.composer textarea')
await input.fill('明天')
const posts=[]
p.on('request',r=>{if(r.method()==='POST'&&r.url().includes('student-chat'))posts.push(r.url())})
await click('语音输入')
assert(await p.evaluate(()=>!window.rec))
await click('开始录入')
await p.evaluate(()=>window.rec.onresult({results:[{0:{transcript:'下午想运动'},isFinal:true}]}))
assert.equal(await input.inputValue(),'明天下午想运动')
assert.equal(posts.length,0)
await p.setViewportSize({width:390,height:844})
await p.waitForTimeout(650)
await p.screenshot({path:process.env.OUT+'/voice.png'})
await p.getByLabel('识别语言').selectOption('zh-HK')
await click('语音输入')
assert.equal(await p.evaluate(()=>window.rec.lang),'zh-HK')
await p.evaluate(()=>window.rec.onerror({error:'not-allowed'}))
await p.getByText(/未获得麦克风权限/).waitFor()
await click('语音输入')
await p.locator('.dictation').getByText('取消').click()
await p.evaluate(()=>window.rec.onresult({results:[{0:{transcript:'错误'},isFinal:true}]}))
assert.equal(await input.inputValue(),'明天下午想运动')
await input.fill('推荐有余位的活动')
await click('发送')
await click('朗读回答')
assert(await p.evaluate(()=>!!window.voice))
await click('停止朗读')
assert(await p.evaluate(()=>!window.voice))
await click('语音输入')
await p.goto(url+'/#/home')
await p.locator('.week').waitFor()
assert(await p.evaluate(()=>window.rec.aborted))
console.log('PASS mock recognition, consent, no send, language, deny, cancel, speak, stop, leave')
}finally{await b.close()}
})()
