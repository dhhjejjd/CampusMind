const {chromium}=require('playwright-core'),fs=require('node:fs'),os=require('node:os');
(async()=>{
 const browser=await chromium.launch({executablePath:process.env.CHROME_PATH||'C:/Program Files/Google/Chrome/Application/chrome.exe',headless:true,args:['--disable-background-timer-throttling','--disable-renderer-backgrounding']});
 try{
 const page=await browser.newPage({viewport:{width:1920,height:1080}});page.on('pageerror',e=>console.error(e.message));
 await page.addInitScript(()=>{const fill=CanvasRenderingContext2D.prototype.fillRect;window.sceneTimings=[];CanvasRenderingContext2D.prototype.fillRect=function(...args){if(this.canvas.closest('.model-view'))window.sceneTimings.push(performance.now());return fill.apply(this,args)}});
 await page.goto(new URL('/#venue-overview',process.env.CAMPUS_URL||'http://127.0.0.1:18080').href);
 await page.locator('.model-view canvas[data-ready=true]').waitFor({timeout:20000});const ready=await page.evaluate(()=>performance.now());await page.getByText('自动巡览',{exact:true}).click();
 await page.locator('.model-view').scrollIntoViewIfNeeded();
 const frames=await page.evaluate(async()=>{let last=performance.now(),start=last;const times=[];return new Promise(resolve=>{function frame(t){if(t>last)times.push(t-last);last=t;if(t-start>=600000){times.sort((a,b)=>a-b);resolve({seconds:(t-start)/1000,frames:times.length,mean_fps:times.length*1000/(t-start),p95_frame_ms:times[Math.floor(times.length*.95)]})}else requestAnimationFrame(frame)}requestAnimationFrame(frame)})});
 const drawing=await page.evaluate(()=>{const t=window.sceneTimings.filter(t=>t>performance.now()-600000),durations=t.slice(1).map((v,i)=>v-t[i]).sort((a,b)=>a-b);return {rendered_scene_frames:t.length,draw_fps:(t.length-1)*1000/(t.at(-1)-t[0]),p95_draw_interval_ms:durations[Math.floor(durations.length*.95)]}});
 const report={...frames,...drawing,first_textured_scene_ready_ms:ready,browser:browser.version(),device:os.cpus()[0].model,memory_gib:os.totalmem()/2**30,viewport:'1920x1080',mode:'本机 Chrome headless 持续自动旋转，非现场投影',buildings:(await (await page.request.get(new URL('/assets/campus-landmarks.json',page.url()).href)).json()).buildings.length};
 fs.writeFileSync(process.argv[2],JSON.stringify(report,null,2));console.log(report)
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1})
