import {createServer} from 'vite'
import vue from '@vitejs/plugin-vue'
import {chromium} from 'playwright-core'
import {existsSync} from 'node:fs'
import {createRequire} from 'node:module'
import assert from 'node:assert/strict'

const require=createRequire(import.meta.url)
const server=await createServer({
  configFile:false,
  root:'ui',
  plugins:[vue(),{name:'fixture',resolveId(id){if(id==='/test-vue.js')return id},load(id){if(id==='/test-vue.js')return 'export * from "vue"'}}],
  optimizeDeps:{noDiscovery:true,include:['vue']},
  server:{host:'127.0.0.1',port:0,open:false,hmr:false},
})
let browser
try{
  await server.listen()
  const origin=server.resolvedUrls.local[0]
  const executablePath=[process.env.CHROME_PATH,'C:/Program Files/Google/Chrome/Application/chrome.exe','/usr/bin/chromium','/usr/bin/google-chrome'].find(p=>p&&existsSync(p))
  browser=await chromium.launch({executablePath,headless:true})
  const page=await browser.newPage({viewport:{width:320,height:844}})
  await page.route('**/*',route=>{
    if(route.request().url()!==origin)return route.continue()
    return route.fulfill({contentType:'text/html',body:'<meta name="viewport" content="width=device-width"><link rel="stylesheet" href="/src/style.css"><link rel="stylesheet" href="/src/featurePanels.css"><link rel="stylesheet" href="/src/responsive.css"><link rel="stylesheet" href="/src/experience.css"><link rel="stylesheet" href="/src/shore.css"><link rel="stylesheet" href="/src/access.css"><link rel="stylesheet" href="/src/theme.css"><div id="app"></div>'})
  })
  await page.goto(origin)
  await page.evaluate(async()=>{
    const {createApp,h}=await import('/test-vue.js')
    const Badge=(await import('/src/InferenceBadge.vue')).default
    const control=label=>h('button',{style:'width:32px;height:32px;padding:0;flex:none','aria-label':label},'x')
    createApp({render:()=>h('div',{class:'shell learner'},[
      h('header',{class:'top'},[
        control('打开菜单'),
        h('a',{class:'wordmark',href:'#/home'},'知行校园'),
        h('span',{id:'pocket-assistant',style:'width:40px;flex:none'}),
        h(Badge),
        control('搜索校园内容'),
        control('切换主题'),
        control('消息通知'),
        h('button',{class:'avatar',style:'flex:none','aria-label':'进入个人中心'},'S'),
      ]),
    ])}).mount('#app')
  })
  for(const width of [320,360,390,600,768,1440]){
    await page.setViewportSize({width,height:844})
    const compact=width<=600
    await page.waitForFunction(expected=>getComputedStyle(document.querySelector('.inference-badge')).fontSize===(expected?'0px':'12px'),compact)
    const metrics=await page.evaluate(()=>{
      const badge=document.querySelector('.inference-badge')
      return {
        overflow:document.documentElement.scrollWidth-innerWidth,
        badgeWidth:badge.getBoundingClientRect().width,
        aria:badge.getAttribute('aria-label'),
        wordmarkDisplay:getComputedStyle(document.querySelector('.wordmark')).display,
      }
    })
    assert.ok(metrics.overflow<2,width+'px header overflow '+metrics.overflow)
    assert.ok(compact?metrics.badgeWidth<=28:metrics.badgeWidth>70,width+'px badge width '+metrics.badgeWidth)
    assert.match(metrics.aria,/^回答方式：/)
    assert.equal(metrics.wordmarkDisplay==='none',width<=380,width+'px wordmark visibility')
  }
  await page.setViewportSize({width:1280,height:844})
  await page.waitForFunction(()=>getComputedStyle(document.querySelector('.inference-badge')).fontSize==='12px')
  await page.addScriptTag({path:require.resolve('axe-core/axe.min.js')})
  const desktop=await page.evaluate(async()=>{
    const badge=document.querySelector('.inference-badge')
    const violations=(await window.axe.run(badge,{runOnly:{type:'rule',values:['color-contrast']}})).violations
    return {text:badge.innerText,width:badge.getBoundingClientRect().width,violations:violations.map(v=>[v.id,v.nodes.length])}
  })
  assert.match(desktop.text,/本机智能助手|在线智能检索|云端 GraphRAG|离线只读/)
  assert.ok(desktop.width>70)
  assert.deepEqual(desktop.violations,[])
  console.log('PASS compact accessible inference badge, 320-1440px header fit and desktop contrast')
}finally{
  await browser?.close()
  await server.close()
}
