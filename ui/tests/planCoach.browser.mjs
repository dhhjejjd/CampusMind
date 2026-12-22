import {createServer} from 'vite'
import vue from '@vitejs/plugin-vue'
import {chromium} from 'playwright-core'
import assert from 'node:assert/strict'
import {existsSync} from 'node:fs'

// Mount the real component with isolated synthetic data, no API or paid services.
const server=await createServer({configFile:false,root:'ui',plugins:[vue(),{name:'fixture',resolveId(id){if(id==='/test-vue.js')return id},load(id){if(id==='/test-vue.js')return 'export * from "vue"'}}],optimizeDeps:{noDiscovery:true,include:['vue']},server:{
  host:'127.0.0.1',port:0,open:false,hmr:false,
}})
let browser
try {
  await server.listen()
  const executablePath=[process.env.CHROME_PATH,'C:/Program Files/Google/Chrome/Application/chrome.exe',
    '/usr/bin/chromium','/usr/bin/google-chrome'].find(p=>p&&existsSync(p))
  browser=await chromium.launch({executablePath,headless:true})
  const page=await browser.newPage({viewport:{width:390,height:844}})
  const origin=server.resolvedUrls.local[0]
  const errors=[]
  page.on('pageerror',e=>errors.push(String(e)))
  await page.route('**/*',route=>{
    const r=route.request()
    if(r.url()===origin)return route.fulfill({contentType:'text/html',body:'<meta name="viewport" content="width=device-width"><div id="app"></div>'})
    if(!r.url().startsWith(origin)||r.method()!=='GET'){
      errors.push('unexpected request')
      return route.abort()
    }
    return route.continue()
  })
  await page.goto(origin)
  await page.evaluate(async()=>{
    const vue=await import('/test-vue.js')
    const coach=(await import('/src/PlanCoach.vue')).default
    const a={id:1,title:'摄影展',place:'体育馆',starts:10000,ends:12000,capacity:4,booked:3,deadline:9500}
    const b={id:2,title:'音乐课',place:'南教楼',starts:13200,ends:14500,fixed:true}
    const props=vue.reactive({rows:[a,b],picks:[a],context:{now:1000,gap:5,distance:()=>360,duties:[],busy:[],window:{slots:[]}},quiet:false,locked:[],disabled:false,saved:false,stale:false,interest:'摄影'})
    window.props=props
    window.skips=[]
    const root=vue.createApp({render:()=>vue.h(coach,{...props,ref:'plan',onSkip:id=>window.skips.push(id)})}).mount('#app')
    window.show=()=>root.$refs.plan.show({minutes:30,index:0})
  })
  assert.equal(await page.evaluate(()=>window.show()),true)
  await page.getByText(/还差 20 分钟/).waitFor({timeout:3000})
  assert(await page.evaluate(()=>document.documentElement.scrollWidth<=390))
  await page.getByLabel('延长分钟').fill('10')
  await page.getByText(/未发现新增冲突/).waitFor({timeout:3000})
  await page.getByText(/改看不参加/).click()
  assert.deepEqual(await page.evaluate(()=>window.skips),[1])
  await page.evaluate(()=>{window.props.stale=true})
  await page.getByText(/数据需要重新核对/).waitFor({timeout:3000})
  assert.equal(await page.locator('details').count(),0)
  assert.deepEqual(errors,[])
  console.log('PASS 390px Chrome scenario, follow-up, alternative, stale guard, no writes')
} finally {
  await browser?.close()
  await server.close()
}
