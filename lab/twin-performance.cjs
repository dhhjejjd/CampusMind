const {chromium}=require('playwright-core'),fs=require('node:fs'),path=require('node:path')
;(async()=>{
 const software=process.env.CAMPUS_SOFTWARE_GPU==='1'
 const browser=await chromium.launch({executablePath:process.env.CAMPUS_BROWSER,headless:true,args:software?['--use-angle=swiftshader','--enable-unsafe-swiftshader']:[]})
 try{const p=await browser.newPage({viewport:{width:1440,height:960}})
   await p.goto(process.env.CAMPUS_UI_URL+'/screen');await p.waitForSelector('.tw-world canvas')
   const results=[]
   for(const mode of ['day','night','expanded']){
     if(mode==='night')await p.getByRole('button',{name:'夜景',exact:true}).click()
     if(mode==='expanded')await p.getByRole('button',{name:'放大地图',exact:true}).click()
     await p.waitForTimeout(3500)
     results.push(await p.evaluate(async(mode)=>{
       const times=[];let start,previous
       await new Promise(done=>requestAnimationFrame(function tick(t){start??=t;if(previous)times.push(t-previous);previous=t
         if(t-start>=4000)done();else requestAnimationFrame(tick)}))
       const sorted=times.slice().sort((a,b)=>a-b),c=document.querySelector('.tw-world canvas'),gl=c.getContext('webgl2'),ext=gl.getExtension('WEBGL_debug_renderer_info')
       return {mode,renderer:ext?gl.getParameter(ext.UNMASKED_RENDERER_WEBGL):gl.getParameter(gl.RENDERER),width:c.width,height:c.height,
         frames:times.length,meanFPS:+(times.length*1000/times.reduce((a,b)=>a+b,0)).toFixed(1),p95FrameMs:+sorted[Math.ceil(times.length*.95)-1].toFixed(1),
         antialias:gl.getContextAttributes().antialias,status:document.querySelector('.tw-status').textContent,draws:document.querySelector('.tw-status').title}
     },mode))
   }
   const report=JSON.stringify(results,null,2);console.log(report)
   if(process.env.CAMPUS_UI_EVIDENCE)fs.writeFileSync(path.join(process.env.CAMPUS_UI_EVIDENCE,software?'twin-software-performance.json':'twin-gpu-performance.json'),report)
 }finally{await browser.close()}
})().catch(e=>{console.error(e.message);process.exitCode=1})

