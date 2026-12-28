'use strict'

// Three-minute-cap Playwright rehearsal. The default fixture is synthetic and
// local-only. Set CAMPUS_DEMO_URL to use a running demo page instead of this
// fixture, then adapt the selectors in the live branch before recording.
const assert = require('node:assert/strict')
const fs = require('node:fs')
const path = require('node:path')
const { chromium } = require('playwright-core')

const root = path.resolve(__dirname, '..')
const output = path.join(root, 'competition/resilience/demo-autoplay-receipt.json')
const fixture = `<!doctype html><meta charset="utf-8"><title>CampusMind autoplay fixture</title>
<style>body{font:16px system-ui;margin:2rem;max-width:58rem}button{margin:.3rem;padding:.55rem}.scene{border:1px solid #ccd5e0;border-radius:12px;padding:1rem;margin:1rem 0}.hidden{display:none}.ok{color:#0a6b3b}.warn{color:#9a5d00}</style>
<main><h1>今日副驾驶 · 自动演示</h1>
<nav><button data-scene="rag">规章溯源问答</button><button data-scene="workflow">一句话复合办事</button><button data-scene="ocr">截图转待办</button><button data-scene="policy">政策问句</button></nav>
<section id="rag" class="scene hidden"><h2>规章溯源问答</h2><button id="rag-run">开始问答</button><p id="rag-answer"></p><p id="rag-refusal" class="warn"></p><p id="rag-citation"></p></section>
<section id="workflow" class="scene hidden"><h2>复合工作流</h2><button id="workflow-run">解析一句话</button><div id="workflow-actions"></div><button id="workflow-confirm-selected" class="hidden">确认选中</button><button id="workflow-confirm-all" class="hidden">确认全部</button><p id="workflow-state"></p></section>
<section id="ocr" class="scene hidden"><h2>通知截图转待办</h2><input id="notice-image" type="file" accept="image/png,image/jpeg,image/webp"><button id="ocr-run">识别并核对</button><p id="ocr-text"></p><label class="hidden" id="ocr-review-label"><input id="ocr-review" type="checkbox">我已核对识别原文</label><button id="ocr-confirm" class="hidden">转为待办</button><p id="ocr-state"></p></section>
<section id="policy" class="scene hidden"><h2>政策咨询</h2><input id="policy-question" aria-label="政策问句"><button id="policy-run">发送政策问句</button><p id="policy-route"></p><p id="policy-answer"></p></section>
</main>
<script>
const calls=[]; window.demoCalls=calls; let confirmCount=0;
const $=id=>document.getElementById(id); const show=name=>document.querySelectorAll('.scene').forEach(x=>x.classList.toggle('hidden',x.id!==name));
document.querySelectorAll('[data-scene]').forEach(b=>b.onclick=()=>show(b.dataset.scene));
async function post(url, body, headers={}) { const r=await fetch(url,{method:'POST',headers:{'Content-Type':'application/json',...headers},body:JSON.stringify(body)}); return r.json(); }
$('rag-run').onclick=async()=>{const x=await post('/api/ask',{question:'未覆盖的宠物审批规则是什么？'}); $('rag-answer').textContent=x.answer; $('rag-refusal').textContent=x.refusal; $('rag-citation').textContent=x.citation;};
$('workflow-run').onclick=async()=>{const x=await post('/api/agent-workflows/parse',{utterance:'请假并提醒我交材料并报修空调'}); $('workflow-actions').innerHTML=x.actions.map((a,i)=>'<label><input type="checkbox" data-action="'+i+'">'+a.title+'</label>').join('<br>'); $('workflow-confirm-selected').classList.remove('hidden'); $('workflow-confirm-all').classList.remove('hidden');};
$('workflow-confirm-selected').onclick=async()=>{const selected=[...document.querySelectorAll('[data-action]:checked')].map(x=>Number(x.dataset.action)); const x=await post('/api/agent-workflows/batches/demo-batch/confirm',{selectedIds:selected}); $('workflow-state').textContent=x.state; confirmCount++;};
$('workflow-confirm-all').onclick=async()=>{document.querySelectorAll('[data-action]').forEach(x=>x.checked=true); const x=await post('/api/agent-workflows/batches/demo-batch/confirm',{selectedIds:[0,1,2]}); $('workflow-state').textContent=x.state; confirmCount++;};
$('ocr-run').onclick=async()=>{const file=$('notice-image').files[0]; const r=await fetch('/api/agent-workflows/parse-image',{method:'POST',headers:{'Content-Type':file.type},body:file}); const x=await r.json(); $('ocr-text').textContent=x.recognizedText; $('ocr-review-label').classList.remove('hidden'); $('ocr-confirm').classList.remove('hidden');};
$('ocr-confirm').onclick=async()=>{if(!$('ocr-review').checked) return; await post('/api/todo',{title:$('ocr-text').textContent}); $('ocr-state').textContent='已转为待办';};
$('policy-run').onclick=async()=>{const x=await post('/api/chat',{question:$('policy-question').value}); $('policy-route').textContent=x.route; $('policy-answer').textContent=x.answer;};
window.demoConfirmCount=()=>confirmCount;
</script>`

const tinyPng = Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=', 'base64')

async function main() {
  const started = Date.now()
  const executablePath = [process.env.CAMPUS_BROWSER, process.env.CHROME_PATH,
    '/usr/bin/google-chrome', '/usr/bin/chromium',
    'C:/Program Files/Google/Chrome/Application/chrome.exe',
    'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'].find(x => x && fs.existsSync(x))
  const browser = await chromium.launch({executablePath, headless:true})
  const page = await browser.newPage()
  const calls = []
  await page.route('**/api/**', async route => {
    const request = route.request(); const url = new URL(request.url()); calls.push(url.pathname)
    if (url.pathname === '/api/ask') return route.fulfill({json:{answer:'制度依据 [1]：选课退补选以公开条款为准。', refusal:'未覆盖的宠物审批规则无法确认。', citation:'[1] 选课退补选制度'}})
    if (url.pathname === '/api/agent-workflows/parse') return route.fulfill({json:{batchId:'demo-batch',actions:[{title:'请假申请'},{title:'提交材料提醒'},{title:'报修跟进'}]}})
    if (url.pathname.endsWith('/batches/demo-batch/confirm')) {
      const body = JSON.parse(request.postData() || '{}'); return route.fulfill({json:{state:body.selectedIds.length===3?'submitted':'partially_submitted'}})
    }
    if (url.pathname === '/api/agent-workflows/parse-image') return route.fulfill({json:{recognizedText:'请于周五前提交材料'}})
    if (url.pathname === '/api/todo') return route.fulfill({json:{state:'submitted'}})
    if (url.pathname === '/api/chat') return route.fulfill({json:{route:'qa',answer:'政策问句继续走制度问答链路。'}})
    return route.fulfill({status:404,json:{detail:'fixture route not found'}})
  })
  await page.route('http://fixture.invalid/', route => route.fulfill({contentType:'text/html', body:fixture}))
  await page.goto('http://fixture.invalid/')
  const scenes = []

  await page.getByRole('button', {name:'规章溯源问答'}).click()
  await page.getByRole('button', {name:'开始问答'}).click()
  await page.locator('#rag-answer').waitFor()
  assert.match(await page.locator('#rag-answer').textContent(), /制度依据/)
  assert.match(await page.locator('#rag-refusal').textContent(), /无法确认/)
  assert.doesNotMatch(await page.locator('#rag-refusal').textContent(), /\[\d+\]/)
  scenes.push({id:'rag-grounding-and-abstention', passed:true})

  await page.getByRole('button', {name:'一句话复合办事'}).click()
  await page.getByRole('button', {name:'解析一句话'}).click()
  await page.locator('[data-action]').first().waitFor()
  assert.equal(await page.locator('[data-action]').count(), 3)
  await page.locator('[data-action="0"]').check()
  await page.getByRole('button', {name:'确认选中'}).click()
  await page.waitForFunction(() => document.getElementById('workflow-state').textContent === 'partially_submitted')
  assert.equal(await page.locator('#workflow-state').textContent(), 'partially_submitted')
  await page.getByRole('button', {name:'确认全部'}).click()
  await page.waitForFunction(() => document.getElementById('workflow-state').textContent === 'submitted')
  assert.equal(await page.locator('#workflow-state').textContent(), 'submitted')
  assert.equal(await page.evaluate(() => window.demoConfirmCount()), 2)
  scenes.push({id:'composite-partial-and-atomic-confirm', passed:true})

  await page.getByRole('button', {name:'截图转待办'}).click()
  await page.locator('#notice-image').setInputFiles({name:'notice.png', mimeType:'image/png', buffer:tinyPng})
  await page.getByRole('button', {name:'识别并核对'}).click()
  await page.waitForFunction(() => document.getElementById('ocr-text').textContent === '请于周五前提交材料')
  assert.equal(await page.locator('#ocr-text').textContent(), '请于周五前提交材料')
  await page.locator('#ocr-review').check()
  await page.getByRole('button', {name:'转为待办'}).click()
  await page.waitForFunction(() => document.getElementById('ocr-state').textContent === '已转为待办')
  assert.equal(await page.locator('#ocr-state').textContent(), '已转为待办')
  scenes.push({id:'ocr-review-then-todo', passed:true})

  const beforePolicy = calls.filter(x => x.endsWith('/parse')).length
  await page.getByRole('button', {name:'政策问句'}).click()
  await page.locator('#policy-question').fill('请问请假流程是什么？')
  await page.getByRole('button', {name:'发送政策问句'}).click()
  await page.waitForFunction(() => document.getElementById('policy-route').textContent === 'qa')
  assert.equal(await page.locator('#policy-route').textContent(), 'qa')
  assert.equal(calls.filter(x => x.endsWith('/parse')).length, beforePolicy)
  scenes.push({id:'policy-question-no-workflow-hijack', passed:true})

  const elapsedMs = Date.now() - started
  assert.ok(elapsedMs < 180000, `autoplay exceeded 3 minutes: ${elapsedMs}`)
  await browser.close()
  const receipt = {schemaVersion:1, generatedAtUtc:new Date().toISOString(), mode:'synthetic-local-fixture', syntheticFixture:true,
    elapsedMs, scenes, apiCalls:calls, passed:scenes.every(x=>x.passed)}
  fs.writeFileSync(output, JSON.stringify(receipt, null, 2) + '\n')
  console.log(JSON.stringify({receipt:path.relative(root, output), elapsedMs, scenes:scenes.length, passed:receipt.passed}))
}

main().catch(error => { console.error(error); process.exitCode = 1 })
