// Isolated HelpDesk rendering in Chromium. Expose refs only to the test to verify topic selection.
const fs=require('node:fs'), path=require('node:path'), assert=require('node:assert/strict')
const {build}=require('esbuild'), {chromium}=require('playwright-core')
async function run(){
  const {corpus}=JSON.parse(fs.readFileSync(0,'utf8'))
  const fake={name:'synthetic',setup(b){
    b.onResolve({filter:/^\.\.\/services\/(store|http)$/},()=>({path:'synthetic',namespace:'stub'}))
    b.onLoad({filter:/.*/,namespace:'stub'},()=>({resolveDir:path.resolve('ui/src/services'),
      contents:"export const useCampus=()=>({role:'student',user:'fixture'}),sessionHeaders=async()=>({}),form=x=>new URLSearchParams(x),http={},setToken=()=>{},token=()=>''"}))
  }}
  const read=file=>{
    const source=fs.readFileSync(file,'utf8')
    if(path.basename(file)!=='HelpDesk.vue')return source
    const marker='defineExpose({'
    if(!source.includes(marker))throw Error('HelpDesk expose marker missing')
    return source.replace(marker,marker+'topic,picked,busy,')
  }
  const code=(await build({plugins:[fake,require('./child240.cjs')({code:''},read)],
    stdin:{resolveDir:path.resolve('ui/src/components'),loader:'ts',contents:
      "import {createApp,nextTick} from 'vue';import {ElDrawer,ElDialog,ElButton,ElInput} from 'element-plus';"+
      "import Desk from './HelpDesk.vue';window.tick=nextTick;window.desk=createApp(Desk)"+
      ".component('ElDrawer',ElDrawer).component('ElDialog',ElDialog).component('ElButton',ElButton).component('ElInput',ElInput).mount('main')"},
    bundle:true,write:false,platform:'browser',define:{'process.env.NODE_ENV':'"production"'}})).outputFiles[0].text
  const browser=await chromium.launch(process.env.CAMPUS_BROWSER?{executablePath:process.env.CAMPUS_BROWSER}:{channel:'msedge'})
  const origin='https://example.invalid/', errors=[]
  try{
    const p=await browser.newPage({viewport:{width:390,height:844},reducedMotion:'reduce'})
    p.on('pageerror',e=>errors.push(e.message))
    await p.route('**/*',r=>{
      if(r.request().url()===origin)return r.fulfill({contentType:'text/html',body:'<meta charset="utf-8"><main></main>'})
      if(['xhr','fetch'].includes(r.request().resourceType()))errors.push('unexpected request')
      return r.abort()
    })
    await p.goto(origin)
    await p.addScriptTag({content:code})
    await p.getByTestId('help-open').click({timeout:4000})
    await p.getByTestId('help-text').waitFor({timeout:4000})
    const result=await p.evaluate(async rows=>{
      const output=[], id=k=>document.querySelector('[data-testid="help-'+k+'"]')
      let pending, calls=0
      window.fetch=async (path,args)=>{
        const body=Object.fromEntries(args.body)
        if(path!=='/study-help.jsp'||args.method!=='POST'||body.action!=='contrast'||
           body.text!==pending.text||body.consent!=='0'||Object.keys(body).length!==3)throw Error('request')
        calls++
        return {ok:true,json:async()=>structuredClone(pending.response)}
      }
      for(const [i,row] of rows.entries()){
        pending=row
        const input=id('text')
        input.value=row.text
        input.dispatchEvent(new Event('input'))
        await window.tick()
        id('rule').click()
        for(let j=0;j<20&&window.desk.busy;j++)await window.tick()
        await window.tick()
        if(calls!==i+1||window.desk.busy)throw Error('request incomplete at '+i)
        const panel=id('contrast')
        if(!panel){
          if(!id('desk').textContent.includes(row.response.question)||id('practice'))throw Error('manual '+i)
          output.push({mode:'manual',question:row.response.question})
          continue
        }
        const entry={
          mode:panel.textContent.includes('站内规则')?'rule':'cloud',
          clarify:panel.textContent.includes('需要你确认一下'),
          question:panel.querySelector('p strong').textContent,
          uncertainty:panel.querySelector('p').textContent,candidates:[]
        }
        for(const el of panel.querySelectorAll('[data-testid^="help-candidate-"]')){
          const label=el.querySelector('strong').textContent
          const quote=el.querySelector('small').textContent
          el.click()
          await window.tick()
          entry.candidates.push({key:window.desk.picked.key,topic:window.desk.topic,label,evidence:quote.slice(1,-1)})
        }
        for(const direction of ['yes','no']){
          id(direction).click()
          await window.tick()
          entry[direction]=window.desk.picked.key
          entry[direction+'Topic']=window.desk.topic
          if(!id('practice'))throw Error('selection '+i)
          id('unsure').click()
          await window.tick()
          if(id('practice')||window.desk.topic)throw Error('unsure '+i)
        }
        output.push(entry)
      }
      return output
    },corpus)
    assert.deepEqual(errors,[])
    process.stdout.write(JSON.stringify(result))
  }finally{await browser.close()}
}
run().catch(e=>{console.error(e);process.exitCode=1})
