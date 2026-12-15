const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {chromium}=require('playwright-core');
(async()=>{
  const url=process.env.CAMPUS_URL||'http://127.0.0.1:18088',out=process.argv[2];
  fs.mkdirSync(out,{recursive:true});
  const b=await chromium.launch({executablePath:process.env.CHROME_PATH||'C:/Program Files/Google/Chrome/Application/chrome.exe'});
  try{
    const p=await b.newPage({viewport:{width:1440,height:950}});
    await p.addInitScript(()=>{
      const paint=CanvasRenderingContext2D.prototype.fillText;
      CanvasRenderingContext2D.prototype.fillText=function(text,x,y,...rest){
        (this.canvas.renderedLabels??=new Map()).set(text,{x,y:y-6});
        return paint.call(this,text,x,y,...rest);
      };
    });
    const board=await(await p.request.get(url+'/api/board')).json();
    assert.ok(board.events.every(e=>!/^QA-[0-9a-f]{32}-/.test(e.title)));
    await p.goto(url);await p.getByText(/访客浏览校园总览/).click();
    const overview=p.locator('.public-overview'), select=overview.locator('aside select');
    const photos={'图书馆总馆':'library-main.webp','图书馆东馆':'library-east.webp'};
    for(const venue of board.venues){
      await overview.getByRole('button',{name:'平面图',exact:true}).click();
      await overview.locator('.campus-map-image').getByRole('button',{name:venue.name,exact:true}).click();
      assert.equal(await select.inputValue(),venue.name);
      const img=overview.locator('.overview-photo img');
      if(photos[venue.name]){
        assert.equal(await img.getAttribute('src'),'/assets/'+photos[venue.name]);await img.evaluate(i=>i.decode());
      }else assert.equal(await img.count(),0);
      await overview.getByRole('button',{name:'三维模型',exact:true}).click();
      const canvas=overview.locator('canvas[data-ready=true]');await canvas.waitFor();
      const control=overview.getByText('调整视角与显示',{exact:true});await control.click();
      await overview.getByRole('button',{name:'向右旋转'}).click();
      await select.selectOption('');
      const target=await canvas.evaluate((c,name)=>{
        const label=[...c.renderedLabels].find(([text])=>text.startsWith(name+' · '));
        return label?.[1];
      },venue.name);
      assert.ok(target,venue.name);await canvas.click({position:target});
      assert.equal(await select.inputValue(),venue.name);
      if(venue.name==='图书馆东馆')await overview.screenshot({path:path.join(out,'东馆模型与实景.png')});
      console.log(venue.id,venue.name,'平面与旋转模型一致',photos[venue.name]||'无实景展示');
    }
    const e=board.events.find(e=>board.venues.some(v=>v.id===e.venue_id));assert.ok(e);
    await select.selectOption(e.place);
    await overview.locator('aside').getByRole('button',{name:e.title,exact:true}).first().click();
    const dialog=p.locator('.eventdialog[open]');await dialog.waitFor();
    assert.ok((await dialog.innerText()).includes(e.place));await dialog.locator('.detail-back').click();
    await overview.locator('canvas[data-ready=true]').waitFor();assert.equal(await select.inputValue(),e.place);
    console.log('模型 → 活动详情 → 返回原场馆',e.place,e.id);
  }finally{await b.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
