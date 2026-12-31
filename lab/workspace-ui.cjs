/* Run against a dedicated seeded deployment; passwords are read only from the private fixture. */
const { chromium } = require('playwright-core')
const fs = require('node:fs'),
  path = require('node:path'),
  assert = require('node:assert/strict')
const url = process.env.CAMPUS_UI_URL,
  accounts = JSON.parse(fs.readFileSync(process.env.CAMPUS_UI_ACCOUNTS))
const evidence = process.env.CAMPUS_UI_EVIDENCE
;(async () => {
  const browser = await chromium.launch({
    executablePath: process.env.CAMPUS_BROWSER,
    headless: true,
    args: ['--use-fake-device-for-media-stream','--use-fake-ui-for-media-stream'],
  })
  try {
    const page = await browser.newPage({
        viewport: { width: 1440, height: 900 },
      }),
      errors = []
    page.setDefaultTimeout(12000)
    page.on('requestfailed',r=>{if(r.failure().errorText!=='net::ERR_ABORTED')console.error('network',new URL(r.url()).pathname,r.failure().errorText)});
    page.on('console', message=>{
      if(message.text().includes('Failed to resolve component')) errors.push(message.text().split('\n')[0])
    })
    page.on('pageerror', (e) => errors.push(e.message))
    const checks = []
    const composer = page.locator('.assistant-shell .composer').getByRole('textbox', {name:'给小知发消息',exact:true})
    async function check(name, fn) {
      try {await fn()} catch(error){console.error(name, page.url(), await page.locator('h1,h2').allTextContents(), errors);throw error}
      checks.push(name)
      console.log('PASS', name)
    }
    async function shot(name) {
      if (evidence) {
        fs.mkdirSync(evidence, { recursive: true })
        await page.screenshot({ path: path.join(evidence, name + '.png') })
      }
    }
    await page.goto(url)
    await page.getByRole('heading', { name: '登录校园工作台' }).waitFor()
    await shot('login')
    await check('isolated registration, recovery, rotation and new password login', async()=>{
      const p=await browser.newPage()
      try{
      const rnd=()=>require('crypto').randomBytes(12).toString('hex')
      const user='test'+rnd(), pass=rnd(),next=rnd()
      const btn=name=>p.getByRole('button',{name,exact:true})
      await p.goto(url)
      await btn('学生注册').click()
      await p.locator('form input[autocomplete=username]').fill(user)
      await p.getByPlaceholder('至少 12 位').fill(pass)
      await btn('创建账号').click()
      const code=p.locator('.el-dialog:visible code')
      await code.waitFor({timeout:9000})
      const first=await code.innerText()
      assert(first.length>10)
      await btn('已保存，返回登录').click()
      await code.waitFor({state:'hidden'})
      await btn('忘记密码？').click()
      await p.getByPlaceholder('输入本人持有的凭证').fill(first)
      await p.getByPlaceholder('设置 12–128 位新密码').fill(next)
      await btn('重置密码').click()
      await code.waitFor({timeout:9000})
      assert((await code.innerText())!==first)
      await btn('已保存，返回登录').click()
      const reused=await p.request.post(process.env.CAMPUS_SECOND_URL+'/api/auth/recover',{form:{user,password:rnd(),recovery:first}})
      assert.equal(reused.status(),401)
      await p.getByPlaceholder('输入密码',{exact:true}).fill(next)
      await btn('登录').click()
      await p.waitForURL('**/#/home')
      const peer=process.env.CAMPUS_SECOND_URL
      const auth=async password=>p.request.post(peer+'/api/auth/login',{form:{user,password}})
      const another=await auth(next)
      assert.equal(another.status(),200)
      const headers={Authorization:'Bearer '+(await another.json()).token}
      const unchanged=await p.request.post(peer+'/api/auth/password',{headers,form:{current:next,password:next}})
      assert(unchanged.status()>=400 && unchanged.status()<500)
      await p.goto(url+'/#/security')
      await btn('登录设备').click()
      const devices=p.getByRole('dialog',{name:'登录设备'})
      await devices.getByLabel('当前密码').fill(next)
      await btn('退出其他设备').click()
      await devices.getByText('已退出其他设备').waitFor({timeout:5000})
      assert([401,403].includes((await p.request.get(peer+'/api/auth/me',{headers})).status()))
      await devices.getByRole('button',{name:'关闭窗口'}).click()
      const newPeer=await auth(next)
      assert.equal(newPeer.status(),200)
      headers.Authorization='Bearer '+(await newPeer.json()).token
      await btn('修改密码').click()
      const panel=p.getByRole('dialog',{name:'修改密码'})
      const replacement=rnd()
      await panel.getByLabel('当前密码',{exact:true}).fill(next)
      await panel.getByLabel('新密码',{exact:true}).fill(replacement)
      await panel.getByLabel('确认新密码',{exact:true}).fill(rnd())
      await btn('确认修改密码').click()
      await panel.getByText('两次输入的新密码不一致').waitFor({timeout:4000})
      await panel.getByLabel('确认新密码',{exact:true}).fill(replacement)
      await btn('确认修改密码').click()
      await p.waitForURL('**/#/login',{timeout:8000})
      assert([401,403].includes((await p.request.get(peer+'/api/auth/me',{headers})).status()),'peer still authorized')
      assert([401,403].includes((await auth(next)).status()),'previous password still authorized')
      assert.equal((await auth(replacement)).status(),200)
      console.log('PASS changed password invalidates peer session and old password')
      }finally{await p.close()}
    })
    await check('separate register and login forms', async () => {
      await page.getByRole('button', { name: '学生注册', exact: true }).click()
      await page.getByPlaceholder('至少 12 位').waitFor()
      await page.getByRole('button', { name: '账号登录' }).click()
    })
    await page.getByPlaceholder('输入校园账号').fill('s001')
    await page.getByPlaceholder('输入密码').fill(accounts.s001)
    await page.getByRole('button', { name: '登录', exact: true }).click()
    await check('authenticated student home', async () => {
      await page.waitForURL('**/#/home')
      await page.getByRole('heading', { name: '近期活动' }).waitFor()
    })
    await shot('home')
    await check('Ctrl+K opens real event drawer', async () => {
      await page.keyboard.press('Control+k')
      await page
        .getByPlaceholder('搜索活动、场馆、私有文档或功能')
        .fill('湿地声景分享会')
      await page
        .getByPlaceholder('搜索活动、场馆、私有文档或功能')
        .press('Enter')
      await page
        .locator('.el-drawer:visible')
        .getByRole('heading', { name: '湿地声景分享会', exact: true })
        .waitFor()
    })
    await check('poster and calendar downloads', async () => {
      for (const [button, ext] of [
        ['二维码海报', '.png'],
        ['加入日历', '.ics'],
      ]) {
        const promise = page.waitForEvent('download')
        await page.getByRole('button', { name: button }).click()
        assert((await promise).suggestedFilename().endsWith(ext))
      }
    })
    await check('student reads reopened team and answers a pre-event survey', async () => {
      await page.getByRole('button',{name:'现场互动与组队'}).click()
      await page.getByRole('tab',{name:'项目组队'}).click()
      await page.getByText('接口验收',{exact:true}).waitFor()
      await page.getByRole('tab',{name:'现场互动'}).click()
      const answer=page.getByPlaceholder('写下你的回答')
      await answer.fill('现场互动联调')
      const login=await page.request.post(url+'/api/auth/login',{form:{user:'club2',password:accounts.club2}})
      const headers={Authorization:'Bearer '+(await login.json()).token}
      const poll=await page.request.post(url+'/api/v2/events/3/polls',{headers,data:{kind:'multi',choices:['是','否'],prompt:'即时更新核对',window:'survey'}})
      assert(poll.ok())
      await page.getByText('即时更新核对',{exact:true}).waitFor({timeout:9000})
      assert.equal(await answer.inputValue(),'现场互动联调')
      console.log('PASS live question arrives without erasing the draft')
      await answer.locator('xpath=ancestor::article').getByRole('button',{name:'提交回答'}).click()
      await page.getByText('现场互动联调　1 份').waitFor()
      await page.keyboard.press('Escape')
      await answer.waitFor({state:'hidden'})
      await page.keyboard.press('Escape')
      await page.waitForURL('**/#/events')
    })
    await check('wallet shows booked attendance and gate shows authorized windows',async()=>{
      await page.goto(url+'/#/events?wallet=1')
      await page.getByRole('heading',{name:'我的票夹'}).waitFor()
      await page.getByText('已报名',{exact:true}).first().waitFor()
      await page.getByRole('button',{name:'递补确认演练',exact:true}).click()
      await page.getByRole('button',{name:'确认递补席位',exact:true}).click()
      await page.locator('.el-message-box .el-button--primary').click()
      await page.getByRole('button',{name:'查看电子票',exact:true}).waitFor()
      await page.getByRole('button',{name:'取消报名',exact:true}).click()
      await page.locator('.el-message-box .el-button--primary').click()
      await page.getByRole('button',{name:'报名参加',exact:true}).waitFor()
      await page.keyboard.press('Escape')
      console.log('PASS timed offer confirmed and cancelled in wallet')
      const gate=await browser.newPage()
      try{
        await gate.goto(url)
        await gate.getByPlaceholder('输入校园账号').fill('gate')
        await gate.getByPlaceholder('输入密码').fill(accounts.gate)
        await gate.getByRole('button',{name:'登录',exact:true}).click()
        await gate.waitForURL('**/#/home')
        await gate.goto(url+'/#/events?gate=1')
        await gate.getByText('入口与核验时间',{exact:true}).first().waitFor()
        await gate.getByText('待开放',{exact:true}).first().waitFor({timeout:8000})
        assert.equal(await gate.getByText('湿地声景分享会',{exact:true}).count(),0)
      }finally{await gate.close()}
    })
    await check('dark theme persists across reload', async () => {
      await page.getByRole('button', { name: '切换主题' }).click()
      await page.reload()
      // The header mounts before the initial authenticated route finishes.
      await page.getByRole('heading', {name:'我的票夹',exact:true}).waitFor()
      await page.waitForURL('**/#/events?wallet=1')
      assert(await page.locator('html.dark').count())
      await page.getByRole('button', { name: '切换主题' }).click()
      await page.locator('html.dark').waitFor({state:'detached'})
    })
    await check('student cannot enter operations route', async () => {
      await page.goto(url + '/#/ops')
      await page.waitForURL('**/#/home')
    })
    await check('standalone screen, live connection and map', async () => {
      await page.goto(url + '/screen')
      await page.getByRole('heading', { name: '主校区 · 活动概览' }).waitFor()
      await page.getByText(/实时连接 · 最近同步/).waitFor()
      await page.locator('.geoview svg g').first().waitFor()
      await page.getByText('平面分布', { exact: true }).click()
      await page.locator('.geoview svg g').first().waitFor()
      await page.getByText('3D 校园', { exact: true }).click()
      await page.locator('.geoview canvas').waitFor()
    })
    await shot('screen')
    await check('snapshot failure stays visible on connected socket and clears on real recovery',async()=>{
      const session=await page.request.post(url+'/api/auth/login',{form:{user:'club2',password:accounts.club2}})
      const headers={Authorization:'Bearer '+(await session.json()).token}
      const publish=async prompt=>{
        const r=await page.request.post(url+'/api/v2/events/3/polls',{headers,data:{kind:'open',choices:[],prompt}})
        assert(r.ok())
      }
      const failed=page.locator('.screenstatus').getByText('数据同步失败')
      const board='**/api/board'
      const outage=route=>route.fulfill({status:503,body:'{}'})
      const responses=[]
      const track=response=>{
        if(new URL(response.url()).pathname==='/api/board')responses.push(response)
      }
      page.on('response',track)
      try{
        await page.route(board,outage)
        await publish('快照故障测试')
        await failed.waitFor({timeout:15000})
        assert(responses.some(r=>r.status()===503),'missing injected board failure')
        assert((await page.locator('.screenstatus').innerText()).includes('实时连接'))
        const beforeRecovery=responses.length
        await page.unroute(board,outage)
        // Require a real retry in the same deadline, without a second publish or reload.
        await failed.waitFor({state:'hidden',timeout:15000})
        const recovered=responses.slice(beforeRecovery).find(r=>r.status()===200)
        assert(recovered,'alert cleared without a successful snapshot')
        const snapshot=await recovered.json()
        assert(Number.isFinite(snapshot.updated)&&Array.isArray(snapshot.events))
        assert.match(await page.locator('.screenstatus').innerText(),/实时连接 · 最近同步/)
        assert(await page.locator('.geoview canvas').isVisible(),'recovery lost the 3D view')
      }catch(error){
        console.error('Board HTTP statuses during 3D recovery',responses.map(r=>r.status()))
        throw error
      }finally{
        page.off('response',track)
        await page.unroute(board,outage)
      }
    })
    await check('mobile navigation without body overflow', async () => {
      await page.setViewportSize({ width: 390, height: 844 })
      await page.goto(url + '/#/home')
      await page.getByRole('heading', { name: '近期活动' }).waitFor()
      assert(
        await page.evaluate(
          () => document.documentElement.scrollWidth <= innerWidth + 1,
        ),
      )
      await shot('mobile')
      const toggle=page.getByRole('button',{name:'打开菜单',exact:true})
      for(const width of [320,360,390,430,768,390]){
        await page.setViewportSize({width,height:844})
        await toggle.waitFor()
        await page.getByRole('button',{name:'搜索校园内容',exact:true}).waitFor()
        assert(await page.locator('.rail').evaluate(el=>el.inert))
        assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1 &&
          [...document.querySelectorAll('.top button')].every(b=>!b.offsetWidth||
          (b.offsetWidth>=44&&b.offsetHeight>=44))))
      }
      await page.evaluate(()=>document.activeElement.blur())
      for(let i=0;i<9;i++){
        await page.keyboard.press('Tab')
        assert(await page.evaluate(()=>!document.activeElement.closest('.rail')))
      }
      await toggle.click()
      await page.keyboard.press('Escape')
      await page.waitForFunction(()=>document.activeElement.matches('.menu-toggle'))
      await toggle.click()
      await page
        .locator('aside nav')
        .getByRole('button', { name: '活动中心' })
        .click()
      await page.waitForURL('**/#/events')
    })
    await check(
      'administrator sees live node metrics and slow API ranking',
      async () => {
        const admin = await browser.newPage()
        try {
          await admin.goto(url)
          await admin.getByPlaceholder('输入校园账号').fill('admin')
          await admin.getByPlaceholder('输入密码').fill(accounts.admin)
          await admin.getByRole('button', { name: '登录', exact: true }).click()
          await admin.waitForURL('**/#/home')
          await admin.goto(url + '/#/ops')
          await admin.locator('.nodebar b').first().waitFor()
          await admin.locator('.el-switch__core').click()
          await admin.getByText('样本数', { exact: true }).waitFor()
          await admin.getByText('P95 ms', { exact: true }).waitFor()
        } finally {
          await admin.close()
        }
      },
    )
    await check(
      'organizer reports download as Office ZIP packages',
      async () => {
        const org = await browser.newPage()
        try {
          await org.goto(url)
          await org.getByPlaceholder('输入校园账号').fill('club')
          await org.getByPlaceholder('输入密码').fill(accounts.club)
          await org.getByRole('button', { name: '登录', exact: true }).click()
          await org.waitForURL('**/#/home')
          await org.goto(url + '/#/events?id=1')
          await org.getByRole('button', { name: '导出策划纪要' }).waitFor()
          await org.locator('.el-drawer:visible img.event-cover').waitFor()
          for (const label of ['导出策划纪要', '导出报名签到表']) {
            const result = org.waitForEvent('download', { timeout: 20000 })
            await org.getByRole('button', { name: label }).click()
            assert.equal(
              fs
                .readFileSync(await (await result).path())
                .subarray(0, 2)
                .toString(),
              'PK',
            )
          }
          await check('canvas task saved and restored in a fresh page', async () => {
            await org.goto(url+'/#/planning')
            const title='浏览器验收 · 场馆引导'
            await org.locator('.kanban').waitFor()
            if (!(await org.locator('.kanban button').filter({hasText:title}).count())) {
              await org.getByRole('button',{name:'新增任务'}).click()
              await org.locator('.el-drawer:visible input').first().fill(title)
              await org.locator('.el-drawer:visible .prep-date').fill('2024-01-02')
              await org.locator('.el-drawer:visible label').filter({hasText:'负责人'}).locator('input').first().fill('场务组')
              await org.getByRole('button',{name:'核对修改'}).click()
              await org.getByRole('button',{name:'保存',exact:true}).click()
              await org.locator('.kanban button').filter({hasText:title}).first().waitFor()
            }
            await org.reload()
            await org.locator('.kanban button').filter({hasText:title}).first().waitFor()
          })
          await check('deadline, owner search and persisted task history',async()=>{
            const card=org.locator('.kanban button').filter({hasText:'浏览器验收 · 场馆引导'}).first()
            await org.locator('.prep-filters button').filter({hasText:'已逾期'}).click()
            const search=org.getByPlaceholder('搜索任务、负责人或类型')
            await search.fill('场务组')
            await card.waitFor()
            assert((await card.innerText()).includes('2024-01-02'))
            await card.click()
            await org.locator('.trail summary').click()
            await org.locator('.trail p').filter({hasText:'场务组'}).first().waitFor()
            await org.keyboard.press('Escape')
            await org.locator('.el-drawer:visible').waitFor({state:'hidden'})
            await search.fill('')
            await org.locator('.prep-filters button').first().click()
          })
          await check('dragging the canvas task persists the new stage',async()=>{
            const card=org.locator('.kanban button').filter({hasText:'浏览器验收 · 场馆引导'}).first()
            const columns=org.locator('.kanban section')
            const target=columns.nth(await columns.nth(1).locator('button').filter({hasText:'浏览器验收 · 场馆引导'}).count()?0:1)
            const saved=org.waitForResponse(r=>r.url().includes('/compat/canvas')&&r.request().method()==='POST',{timeout:7000})
            await card.dragTo(target.locator('div').first())
            assert((await saved).ok())
            await org.reload()
            await target.locator('button').filter({hasText:'浏览器验收 · 场馆引导'}).first().waitFor()
          })
        } finally {
          await org.close()
        }
      },
    )
    await check('student assistant preview, dismiss, confirm, reload and second-node count',async()=>{
      const read=async()=> (await (await page.request.get(process.env.CAMPUS_SECOND_URL+'/api/board')).json()).events.find(e=>e.title==='讲堂群空间导航验收')
      const initial=await read()
      await page.goto(url+'/#/chat')
      await page.getByRole('button',{name:'新对话'}).click()
      await composer.fill('推荐讲堂群的活动')
      await page.getByRole('button',{name:'发送',exact:true}).click()
      const btn=name=>page.getByRole('button',{name,exact:true})
      const saved=page.waitForResponse(async r=>{
        if(!r.url().includes('/compat/student-chat?thread=')||!r.ok())return false
        const data=await r.json()
        return data.turns?.length===2
      })
      await btn('只看有余位的').click()
      const turn=(await (await saved).json()).turns[1]
      assert.equal(turn.filters.place,'讲堂群')
      assert.equal(turn.filters.seat,true)
      assert.equal(turn.model_name,'校园推荐服务')
      const suggestion=page.locator('.conversation article').last().locator('.assistant-event').filter({hasText:initial.title})
      await page.locator('.conversation article').nth(1).waitFor()
      const candidate=turn.facts.find(f=>f.id===initial.id)
      assert(candidate && candidate.open && candidate.free>0)
      assert.equal(candidate.conflict,false)
      assert.equal(candidate.registered,false)
      // The default now requires a 15-minute transfer buffer in addition to non-overlap.
      assert.equal(candidate.schedule,'与已确认及预留行程间隔至少 15 分钟')
      await suggestion.getByText(candidate.schedule).waitFor()
      await suggestion.getByRole('button',{name:'核对报名'}).click()
      await btn('暂不报名').click({timeout:10000})
      await page.getByText(/已放弃申请/).waitFor()
      assert.equal((await read()).booked,initial.booked)
      await btn('核对报名').last().click()
      await btn('确认报名').waitFor()
      const pending=page.waitForResponse(async r=>{
        if(!r.url().includes('/compat/student-chat?thread=')||!r.ok())return false
        return (await r.json()).turns?.length===5
      })
      await btn('核对报名').last().click()
      const refreshed=await pending
      const turns=(await refreshed.json()).turns
      const old=turns[3],current=turns[4]
      assert.equal(old.booking.status,'superseded')
      assert.equal(current.booking.status,'pending')
      const thread=new URL(refreshed.url()).searchParams.get('thread')
      const auth=(await refreshed.request().allHeaders()).authorization
      assert(auth && thread)
      const replay=async (base,t)=>{
        const r=await page.request.post(base+'/api/chatJoin',{headers:{Authorization:auth},form:{thread,seq:t.seq,id:t.booking.event}})
        assert.equal(r.status(),200)
        return await r.json()
      }
      assert.equal((await replay(process.env.CAMPUS_SECOND_URL,old)).status,'superseded')
      assert.equal((await read()).booked,initial.booked)
      await page.getByText(/已被后续报名请求替代/).waitFor()
      assert.equal(await btn('确认报名').count(),1)
      console.log('PASS replaced preview cannot book through the other node')
      const [a,b]=await Promise.all([replay(url,current),replay(process.env.CAMPUS_SECOND_URL,current)])
      assert.equal(a.status,'booked')
      assert.equal(b.status,'booked')
      assert(a.ticket>0 && a.ticket===b.ticket)
      await btn('确认报名').click({timeout:10000})
      console.log('PASS simultaneous confirmations return one ticket and browser retries after missing receipt')
      await page.getByText(/已确认正式席位/).first().waitFor()
      await page.reload()
      await page.getByText(/本次办理结果 · 已确认正式席位/).waitFor()
      assert.equal((await read()).booked,initial.booked+1)
    })
    await check('failed knowledge index -> retry original -> ready, correct version and scope (browser contract)',async()=>{
      const doc={name:'索引重试验收.md',id:'be32d825-81c6-4e68-a54f-7314786b4933',state:'failed',scope:'course',version:3}
      let tries=0
      await page.route('**/api/knowledge',r=>r.fulfill({json:[doc]}))
      await page.route('**/api/knowledge/course/'+doc.id+'/retry?expectedVersion=3',r=>{
        if(r.request().method()!=='POST')return r.abort()
        tries++
        doc.state='pending'
        doc.version=4
        return r.fulfill({status:202,json:{version:4}})
      })
      await page.goto(url+'/#/knowledge')
      await page.getByText(doc.name,{exact:true}).first().click()
      const ask=page.getByRole('button',{name:'基于此域问答'})
      assert(await ask.isDisabled())
      await page.getByRole('button',{name:'重试索引'}).click()
      await page.getByText(/正在处理文档/).waitFor({timeout:7000})
      assert.equal(tries,1)
      doc.state='ready'
      await page.getByText(/版本 4 · 可问答/).waitFor({timeout:11000})
      assert(await ask.isEnabled())
      await page.keyboard.press('Escape')
      await page.unroute('**/api/knowledge')
    })
    await check('RAG stream, citation details and knowledge graph (service contract fixture)',async()=>{
      const source={ref:'S1',chunk:'fixture-chunk',heading:'验收依据',location:'第 2 页',text:'用于验证页面的引用片段',version:1}
      await page.route('**/api/ai/chat/stream',r=>r.fulfill({contentType:'application/x-ndjson',body:[
        {type:'delta',data:'浏览器契约验证'},
        {type:'done',data:{answer:'浏览器契约验证 [S1]',sources:[source]}}
      ].map(x=>JSON.stringify(x)).join('\n')+'\n'}))
      await page.route('**/api/ai/graph?**',r=>r.fulfill({json:{nodes:[{id:'A',label:'场馆'},{id:'B',label:'活动'}],links:[{source:'A',target:'B',label:'承办',chunk:source.chunk}]}}))
      await page.setViewportSize({width:1440,height:900})
      await page.goto(url+'/#/chat')
      await page.getByText('查文档',{exact:true}).click()
      await composer.fill('验证引用展示')
      await page.getByRole('button',{name:'发送',exact:true}).click()
      await page.getByText('浏览器契约验证 [S1]',{exact:true}).waitFor()
      await page.getByRole('button',{name:/验收依据/}).click()
      await page.getByText(source.text,{exact:true}).waitFor()
      await page.keyboard.press('Escape')
      await page.getByRole('button',{name:'知识图谱'}).click()
      await page.locator('.graphchart canvas').waitFor()
      await page.getByText('强调线表示本次回答所引用片段中的关系。').waitFor()
    })
    await check('camera consent, JPEG capture, track release and deletion (synthetic camera contract)',async()=>{
      let enrolled=false,received=0
      await page.context().grantPermissions(['camera'],{origin:url})
      await page.route('**/api/face/prepare',r=>r.fulfill({json:{state:'setup'}}))
      await page.route('**/api/face/manage',r=>{if(r.request().method()==='DELETE')enrolled=false;return r.fulfill({json:{enrolled}})})
      await page.route('**/api/face/register',r=>{const body=r.request().postDataBuffer();assert(body && body[0]===255 && body[1]===216);assert.equal(r.request().headers()['x-consent'],'face-enrollment-v1');assert(r.request().headers()['x-setup-proof']);assert(r.request().headers()['x-face-device']);received++;enrolled=true;return r.fulfill({json:{enrolled}})})
      await page.goto(url+'/#/profile')
      await page.getByRole('button',{name:'开启刷脸登录'}).click()
      assert.equal(await page.locator('video').count(),0)
      await page.getByText(/我同意提取并仅保存本人的加密面部特征/).click()
      await page.waitForFunction(()=>document.querySelector('video')?.readyState>=2)
      const track=await page.locator('video').evaluateHandle(v=>v.srcObject.getVideoTracks()[0])
      await page.getByRole('button',{name:'拍摄并提交'}).click()
      await page.getByPlaceholder('当前账号密码').fill('synthetic-test')
      await page.getByRole('button',{name:'确认登记'}).click()
      await page.getByRole('button',{name:'移除登记'}).waitFor()
      assert.equal(received,1)
      await page.waitForFunction(t=>t.readyState==='ended',track)
      await page.getByRole('button',{name:'移除登记'}).click()
      await page.locator('.el-message-box__btns button').last().click()
      await page.getByRole('button',{name:'开启刷脸登录'}).waitFor()
      await track.dispose()
    })
    assert.deepEqual(errors, [])
    if (evidence)
      fs.writeFileSync(
        path.join(evidence, 'workspace-ui.json'),
        JSON.stringify({ checks, pageErrors: errors }, null, 2),
      )
  } finally {
    await browser.close()
  }
})().catch((e) => {
  console.error(e.message)
  process.exitCode = 1
})
