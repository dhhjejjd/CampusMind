// A single modal owns requests, camera and refresh scheduling. No credentials enter URLs or storage.
(() => {
  let active;
  const close = () => active?.close();
  function open(event, role, headers, refresh, files) {
    close();
    const dialog = document.createElement('dialog');
    dialog.className = 'attendance-dialog'+(role==='gate'?' gate-console':'');
    dialog.innerHTML = `<button class="exit" aria-label="关闭">返回场次</button><h2></h2><p class="subtitle"></p>
      <p class="sync"></p><strong class="result" role="status"></strong><div class="display"></div>
      <div class="operations"></div><div class="wb-files"><button class="event-poster">下载活动二维码海报</button><button class="event-ics">加入日历（ICS）</button></div><button class="retry">重新同步</button>`;
    document.body.append(dialog);
    const el = s => dialog.querySelector(s);
    el('.wb-files').hidden=!files;
    el('.event-poster').onclick=async()=>{try{await CampusFiles.poster(event,files.title);el('.result').textContent='活动海报已生成'}catch{el('.result').textContent='海报生成失败，请重试'}};
    el('.event-ics').onclick=()=>files.calendar(event);
    const result = el('.result'), display = el('.display'), ops = el('.operations');
    const title = el('h2'); title.textContent = event.title;
    let epoch = 0, timer, stream, frame, controller, closed = false, projecting = false, rule, layout = '', scanField, submitting = false;
    const gate = role === 'gate', student = role === 'student';
    function stopCamera(){cancelAnimationFrame(frame);stream?.getTracks().forEach(t=>t.stop());stream=null;el('video')?.remove();}
    function clear(){epoch++;clearTimeout(timer);controller?.abort();display.replaceChildren();stopCamera();}
    function finish(){if(closed)return;closed=true;clear();listeners.abort();dialog.remove();active=null;}
    const listeners=new AbortController(), options={signal:listeners.signal};
    active={close:finish};dialog.addEventListener('cancel',finish,options);el('.exit').onclick=finish;
    async function api(op, data, signal){
      const r=await fetch('/api/attendance/'+op,{method:'POST',headers:headers(),cache:'no-store',signal,
        body:new URLSearchParams({id:event.id,...data})});
      const body=await r.json();if(!r.ok)throw Object.assign(new Error(body.error||'请求未完成'),{business:true});return body;
    }
    function button(text,fn){const b=document.createElement('button');b.textContent=text;b.onclick=fn;ops.append(b);return b;}
    function field(label,value='',type='text'){
      const l=document.createElement('label'),i=document.createElement('input');i.type=type;i.value=value;l.append(label,i);ops.append(l);return i;
    }
    async function submit(op,data){
      if(submitting)return;submitting=true;const v=epoch;
      try{const x=await api(op,data);if(v!==epoch)return;
        result.textContent=x.status==='saved'?'✓ 规则已保存':x.status==='corrected'?'✓ 原记录已归档，人数已更正':(x.status==='already'?'✓ 此前已签到':'✓ 本次签到成功')+' · 记录 #'+x.receiptId;
        if(scanField)scanField.value='';refresh();if(op==='configure')await sync('✓ 规则已保存');
      }catch(e){if(v===epoch)result.textContent=e.business?e.message:'网络中断，结果待确认。请重新同步或核对原记录。';}
      finally{submitting=false;}
    }
    async function camera(input){
      stopCamera();const v=epoch;
      try{const media=await navigator.mediaDevices.getUserMedia({video:{facingMode:'environment'},audio:false});
        if(v!==epoch){media.getTracks().forEach(t=>t.stop());return;}
        stream=media;const video=document.createElement('video');video.playsInline=true;video.muted=true;ops.append(video);video.srcObject=media;await video.play();
        const c=document.createElement('canvas'),g=c.getContext('2d',{willReadFrequently:true});
        function tick(){if(v!==epoch||!stream)return;if(video.videoWidth){c.width=video.videoWidth;c.height=video.videoHeight;g.drawImage(video,0,0);const f=g.getImageData(0,0,c.width,c.height),qr=decodeQR(f.data,f.width,f.height);if(qr){input.value=qr.data;stopCamera();result.textContent='已识别，请确认提交';return;}}frame=requestAnimationFrame(tick);}tick();
      }catch{stopCamera();if(v===epoch)result.textContent='摄像头不可用，可粘贴现场读取的短码。';}
    }
    function controls(r){
      const key=[r.mode,r.entrance,r.revision,r.serverTime>=r.stopAt].join('|');if(layout===key)return;layout=key;ops.replaceChildren();scanField=null;
      if(!gate&&!student){
        if(role==='admin'){
          const subject=field('核对学生账号'),reason=field('更正原因');let target;
          button('查找签到记录',async()=>{target=null;try{const data=await api('lookup',{student:subject.value});target=data.records[0];result.textContent=target?'记录 #'+target.ticket_id+' · '+target.entrance+' · '+new Date(target.processed*1000).toLocaleString():'没有动态签到记录';}catch(e){result.textContent=e.message;}});
          button('更正为未签到',()=>{if(!target||target.student!==subject.value){result.textContent='请先查找并核对当前学生的签到记录';return;}if(!reason.value.trim()){result.textContent='请填写更正原因';reason.focus();return;}if(window.confirm('确认将此记录更正为未签到？'))submit('correct',{student:target.student,ticket:target.ticket_id,processed:target.processed,version:target.correction_version,reason:reason.value});});
        }
        const mode=document.createElement('select');for(const [value,label] of [['personal','工作人员扫个人码，现场核对本人'],['public','学生扫公共码，有效期内可能被转发'],['closed','关闭签到']])mode.add(new Option(label,value));mode.value=r.mode;ops.append(mode);
        const entrance=field('授权入口',r.entrance);
        const dates={};for(const [name,caption,val] of [['register','报名开放',r.registerAt],['show','允许亮码',r.showAt],['start','签到开始',r.startAt],['stop','签到截止',r.stopAt]]){
          const d=new Date(val*1000);const i=field(caption,new Date(d-d.getTimezoneOffset()*60000).toISOString().slice(0,19),'datetime-local');i.step='1';dates[name]=i;
        }
        button('保存规则',()=>submit('configure',{mode:mode.value,entrance:entrance.value,revision:r.revision,...Object.fromEntries(Object.entries(dates).map(([k,i])=>[k,Date.parse(i.value)/1000]))}));return;
      }
      if(r.mode==='closed')return;
      if(gate&&r.mode==='public'){
        const toggle=button(projecting?'关闭现场投屏':'开启现场投屏',()=>{
          projecting=!projecting;toggle.textContent=projecting?'关闭现场投屏':'开启现场投屏';
          toggle.setAttribute('aria-pressed',String(projecting));sync();
        });toggle.setAttribute('aria-pressed',String(projecting));toggle.dataset.scanControl='1';
      }
      if(student&&r.mode==='public'||gate&&r.mode==='personal'){
        const input=scanField=field('现场短码');input.autocomplete='off';input.dataset.scanControl='1';const scan=button('打开摄像头扫码',()=>camera(input));scan.className='primary';scan.dataset.scanControl='1';
        button('确认签到',()=>submit('verify',{entrance:r.entrance,mode:r.mode,code:input.value})).dataset.scanControl='1';
      }
      if(gate){
        const prior=ops.lastElementChild;const subject=field('学生账号'),reason=field('补签原因');
        button('核对此人签到结果',async()=>{try{const x=await api('lookup',{student:subject.value});result.textContent=x.records.length?'✓ 已入账 · 记录 #'+x.records[0].ticket_id:'尚无动态签到记录';}catch(e){result.textContent=e.message;}});
        button('登记补签',()=>{
          if(!subject.value.trim()||!reason.value.trim()){result.textContent='请填写学生账号和补签原因';(!subject.value.trim()?subject:reason).focus();return;}
          if(window.confirm('确认在'+r.entrance+'为 '+subject.value.trim()+' 登记补签？'))submit('manual',{student:subject.value.trim(),reason:reason.value,entrance:r.entrance});
        });
        const extra=document.createElement('details'),heading=document.createElement('summary');heading.textContent='查询记录与人工补签';extra.append(heading);
        const first=prior?prior.nextElementSibling:ops.firstElementChild;let child=first;
        while(child){const next=child.nextElementSibling;extra.append(child);child=next}ops.append(extra);
      }
    }
    async function observe(v){
      if(v!==epoch||document.hidden||closed)return;
      try{
        const current=await api('status',{},controller.signal);if(v!==epoch)return;
        if(current.mode!==rule.mode||current.revision!==rule.revision||current.phase!==rule.phase||current.serverTime>=current.stopAt||current.receipt?.length){sync();return;}
        el('.sync').textContent='最近同步 '+new Date(current.serverTime*1000).toLocaleTimeString()+(current.entries?' · 累计签到人数 '+current.entries.reduce((n,e)=>n+Number(e.total),0):'');
      }catch(e){if(v!==epoch)return;el('.sync').textContent='同步中断，请核对最新结果';}
      if(v===epoch)timer=setTimeout(()=>observe(v),5000);
    }
    async function sync(notice){
      clear();const v=epoch;if(document.hidden||closed)return;
      controller=new AbortController();const signal=controller.signal,start=performance.now();
      try{const fresh=await api('status',{},signal);if(v!==epoch)return;rule=fresh;controls(rule);
        el('.subtitle').textContent=event.place+' · '+rule.entrance;
        el('.sync').textContent='最近同步 '+new Date(rule.serverTime*1000).toLocaleTimeString();
        if(rule.receipt?.length){if(student){ops.replaceChildren();scanField=null;layout=''}result.textContent='✓ 此前已签到 · 记录 #'+rule.receipt[0].id;return;}
        result.textContent=rule.phase!=='live'||rule.mode==='closed'||rule.serverTime>=rule.stopAt?'签到已关闭':
          rule.entries?.length?'累计签到人数 '+rule.entries.reduce((s,x)=>s+Number(x.total),0):'';
        const ended=result.textContent==='签到已关闭';if(typeof notice==='string')result.textContent=[notice,result.textContent].filter(Boolean).join(' · ');if(ended){if(scanField)scanField.value='';for(const ctl of ops.querySelectorAll('[data-scan-control]'))ctl.disabled=true;return;}
        if(!(student&&rule.mode==='personal'||gate&&rule.mode==='public'&&projecting)){timer=setTimeout(()=>observe(v),5000);return;}
        const x=await api('issue',{entrance:rule.entrance},signal);if(v!==epoch)return;
        if(x.status==='waiting'){result.textContent='允许亮码时间 '+new Date(x.showAt*1000).toLocaleString();timer=setTimeout(sync,Math.max(100,Math.min(30000,(x.showAt-x.serverTime)*1000)));return;}
        const end=start+(x.validUntil-x.serverTime)*1000;
        const img=new Image(240,240);img.alt='本轮动态签到码';img.src=await ticketQR.toDataURL(x.code,{width:240});
        if(v!==epoch)return;
        const tick=()=>{if(v!==epoch)return;const left=end-performance.now();if(left<=0){display.replaceChildren();sync();return;}
          if(!img.isConnected)display.replaceChildren(img);
          result.textContent='本轮剩余 '+Math.ceil(left/1000)+' 秒';timer=setTimeout(tick,Math.min(250,left));};tick();
      }catch(e){if(v===epoch){
          display.replaceChildren();result.textContent=e.business?e.message:'连接中断，签到码已过期。请重新同步。';
          if(!e.business&&navigator.onLine&&!document.hidden)timer=setTimeout(sync,3000);
        }}
    }
    document.addEventListener('visibilitychange',sync,options);window.addEventListener('pageshow',sync,options);
    window.addEventListener('pagehide',finish,options);window.addEventListener('hashchange',finish,options);
    window.addEventListener('offline',()=>{clear();if(scanField)scanField.value='';result.textContent=submitting?'网络中断，结果待确认。请重新同步或核对原记录。':scanField?'连接中断，请恢复网络后重新扫码。':'连接中断，签到码已过期';},options);
    window.addEventListener('online',sync,options);el('.retry').onclick=sync;dialog.showModal();sync();
  }
  window.campusAttendance={open,close};
})();
