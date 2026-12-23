/* Offline SFC interaction checks. Loads an isolated, blank page with synthetic events only. */
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict')
const {parse,compileScript,compileStyle}=require('vue/compiler-sfc'),{build}=require('esbuild')
const {chromium}=require('playwright-core')
const dir=fs.existsSync(path.join(__dirname,'CalendarImport.vue'))?__dirname:path.resolve(__dirname,'../ui/src/components')
const filename=path.join(dir,'CalendarImport.vue'),id='data-v-cm178'
const {descriptor,errors}=parse(fs.readFileSync(filename,'utf8'),{filename})
assert.equal(errors.length,0)
const compiled=compileScript(descriptor,{id,inlineTemplate:true,genDefaultAs:'Calendar'})
const style=compileStyle({filename,source:descriptor.styles[0].content,id,scoped:true})
assert.equal(style.errors.length,0)
async function main(){
 const app=(await build({plugins:[require('./child240.cjs')(style)],stdin:{resolveDir:dir,loader:'ts',contents:compiled.content+
 `\nimport {createApp,h,ref as slotRef} from 'vue'
 Calendar.__scopeId='data-v-cm178'
 const slots=slotRef([]),key=slotRef(1)
 window.commits=[]
 window.replaceUser=()=>{key.value++;slots.value=[]}
 createApp({render(){return h(Calendar,{key:key.value,slots:slots.value,onChange:rows=>{window.commits.push(JSON.stringify(rows));slots.value=rows}})}}).mount('main')`},
 bundle:true,platform:'browser',write:false,define:{'process.env.NODE_ENV':'"production"'}})).outputFiles[0].text
 const browser=await chromium.launch({...(process.env.CAMPUS_BROWSER?{executablePath:process.env.CAMPUS_BROWSER}:{channel:process.env.BROWSER_CHANNEL||'msedge'})})
 try{
 const page=await browser.newPage({timezoneId:'America/New_York',viewport:{width:360,height:780}})
 const network=[],issues=[]
 page.setDefaultTimeout(3500)
 await page.route('**/*',route=>{network.push(route.request().url());return route.abort()})
 page.on('pageerror',err=>issues.push(err.message))
 await page.setContent('<meta charset="utf-8"><style>:root{--surface:#fff;--line:#dedede;--el-color-primary:#494aa0}body{font:14px system-ui}'+style.code+'</style><main></main>')
 await page.addScriptTag({content:app})
 const file=page.locator('input[type=file][accept*="ics"]')
 const button=name=>page.getByRole('button',{name,exact:true})
 const commits=()=>page.evaluate(()=>window.commits.map(x=>JSON.parse(x)))
 const ics=['BEGIN:VCALENDAR','VERSION:2.0','BEGIN:VEVENT','DTSTART:20261215T000000Z','DTEND:20261215T010000Z','SUMMARY:Private subject','LOCATION:Private location','ATTACH:https://no.example/hidden','END:VEVENT','END:VCALENDAR'].join('\r\n')
 const upload=(v=ics)=>file.setInputFiles({name:'private.ics',mimeType:'text/calendar',buffer:Buffer.from(v)})
 await upload()
 await button('确认导入').waitFor()
 assert.equal((await commits()).length,0)
 assert.doesNotMatch(await page.locator('main').innerText(),/private|subject|hidden/i)
 await button('取消').click();assert.equal((await commits()).length,0)
 await upload()
 await button('确认导入').click()
 const t=Date.UTC(2026,11,15)/1000
 assert.deepEqual((await commits())[0],[{starts:t,ends:t+3600,source:'ics'}])
 await upload()
 await page.getByText('这些时段已存在',{exact:false}).waitFor()
 await upload(ics.replace('DTSTART:', 'RRULE:FREQ=MONTHLY;COUNT=2\r\nDTSTART:'))
 await page.getByRole('alert').waitFor()
 assert.equal((await commits()).length,1)
 await button('手动添加').click()
 const input=page.locator('input[type=datetime-local]')
 await input.nth(0).fill('2026-12-16T10:00:05')
 await input.nth(1).fill('2026-12-16T11:30')
 await page.locator('select').selectOption({label:'讲堂群'})
 assert.ok(await page.evaluate(()=>document.body.scrollWidth<=innerWidth))
 await button('预览时段').click()
 await button('确认添加').click()
 const expected={starts:Date.UTC(2026,11,16,2,0,5)/1000,ends:Date.UTC(2026,11,16,3,30)/1000,source:'manual',place:'讲堂群'}
 assert.deepEqual((await commits())[1][1],expected)
 await button('移除导入的 1 条').click();await button('取消').click()
 assert.equal((await commits()).length,2)
 await button('移除导入的 1 条').click();await button('确认移除').click()
 assert.deepEqual((await commits())[2],[expected])
 await button('撤回上次更改').click()
 assert.deepEqual((await commits())[3],(await commits())[1])
 await upload(ics.replaceAll('20261215','20261218'))
 await button('确认导入').waitFor()
 await page.evaluate(()=>window.replaceUser())
 assert.equal(await button('确认导入').count(),0)
 assert.equal(await button('撤回上次更改').count(),0)
 assert.equal((await commits()).length,4)
 assert.deepEqual(issues,[]);assert.deepEqual(network,[])
 assert.equal(await page.evaluate(()=>performance.getEntriesByType('resource').length),0)
 console.log('PASS browser SFC mobile width, preview, cancel, import, duplicate + invalid file, manual, remove, undo, user reset, no resource requests')
 }finally{await browser.close()}
}
main().catch(e=>{console.error(e);process.exitCode=1})
