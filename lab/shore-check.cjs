const {chromium}=require('playwright-core'),fs=require('fs')
const out=process.env.OUT,url=process.env.CAMPUS_UI_URL
;(async()=>{
 const b=await chromium.launch({executablePath:process.env.CAMPUS_BROWSER})
 try{
 const p=await b.newPage(),checks=[]
 p.setDefaultTimeout(10000)
 async function screen(name){
 for(const [width,height] of [[360,800],[390,844],[430,932],[768,1024],[1366,768],[1440,900],[1920,1080],[2560,1440]]){
 await p.setViewportSize({width,height});await p.waitForTimeout(230)
 const row=await p.evaluate(()=>({overflow:document.documentElement.scrollWidth-innerWidth,broken:[...document.images].filter(i=>i.complete&&!i.naturalWidth).length}))
 checks.push({name,width,...row})
 if(row.overflow||row.broken)console.log(name,width,row)
 if([390,1366].includes(width))await p.screenshot({path:out+'/'+name+width+'.png',animations:'disabled'})
 }
 fs.writeFileSync(out+'/check.json',JSON.stringify(checks))
 console.log(name,checks.length)
 }
 await p.goto(url);await p.getByPlaceholder('输入校园账号').waitFor()
 await screen('login')
 await p.getByPlaceholder('输入校园账号').fill('s001')
 await p.getByPlaceholder('输入密码',{exact:true}).fill(JSON.parse(fs.readFileSync(process.env.CAMPUS_UI_ACCOUNTS)).s001)
 await p.getByRole('button',{name:'登录',exact:true}).click()
 await p.waitForURL('**/#/home');await p.locator('.hero').waitFor()
 await screen('home')
 for(const [target,loc,name] of [['events','.gallery button','events'],['events?wallet=1','.stubs button','wallet'],['chat','.composer','chat'],['screen','.geoview svg','map']]){
 await p.goto(url+'/#/'+target);await p.locator(loc).first().waitFor()
 if(name==='chat'){await p.waitForTimeout(700);await p.getByText('新对话',{exact:true}).click()}
 await screen(name)
 }
 }finally{await b.close()}
})()
