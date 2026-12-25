(function(){
 const panel=$('miniPanel');
 if(!panel)return;
 let miniTimer=null;

 function miniMessage(text,bad=false){
  const el=$('miniToast');
  if(!el)return;
  el.textContent=text||'';
  el.classList.toggle('bad',Boolean(bad));
 }

 function miniPill(text,cls=''){
  const s=document.createElement('span');
  s.className='mini-pill'+(cls?' '+cls:'');
  s.textContent=text;
  return s;
 }

 function miniExpand(page=''){
  api('/api/window/expand',{page}).catch(err=>miniMessage(err.message,true));
 }

 function miniCompact(){
  api('/api/window/compact',{}).catch(()=>{});
 }

 $('miniExpand')?.addEventListener('click',()=>miniExpand(''));
 $('miniClose')?.addEventListener('click',miniCompact);
 $('enterMini')?.addEventListener('click',miniCompact);
 panel.querySelectorAll('[data-mini-expand]').forEach(btn=>{
  btn.addEventListener('click',()=>miniExpand(btn.dataset.miniExpand||''));
 });
 document.addEventListener('keydown',ev=>{
  if(ev.key==='Escape'&&document.documentElement.dataset.mode==='mini')miniCompact();
 });

 $('miniStopStream')?.addEventListener('click',async()=>{
  try{
   await api('/api/lan/remote',{op:'streaming-stop'});
   miniMessage('Streaming stopped.');
   refreshMini();
  }catch(err){miniMessage(err.message,true);}
 });

 async function refreshMini(){
  if(document.documentElement.dataset.mode!=='mini')return;
  const [stateRes,remoteRes,screensRes,favRes,filesRes]=await Promise.allSettled([
   api('/api/state'),
   api('/api/lan/remote'),
   api('/api/screens'),
   api('/api/action-favorites'),
   api('/api/file-transfer'),
  ]);

  const pills=$('miniStatusPills');
  if(pills)pills.replaceChildren();
  if(stateRes.status==='fulfilled'){
   const st=stateRes.value||{};
   if($('miniVersion'))$('miniVersion').textContent=st.version?`v${st.version}`:'';
   if(st.updateAvailable&&pills)pills.append(miniPill('Update','accent'));
   const ctrls=$('miniControllers');
   if(ctrls){
    const connected=(st.controllerWake?.devices||st.controllers||[]).filter(d=>d&&d.connected!==false);
    if(!connected.length){
     ctrls.replaceChildren(Object.assign(document.createElement('small'),{className:'dim',textContent:'No controllers detected.'}));
    }else{
     ctrls.replaceChildren(...connected.slice(0,4).map(d=>{
      const row=document.createElement('div');row.className='mini-row';
      const name=document.createElement('strong');name.textContent=d.displayName||d.name||'Controller';
      const batt=typeof d.battery==='number'?`${d.battery}%${d.charging?' ⚡':''}`:(d.connection||'Connected');
      row.append(name,miniPill(batt,typeof d.battery==='number'&&d.battery<=20?'warn':'good'));
      return row;
     }));
    }
   }
  }

  if(remoteRes.status==='fulfilled'){
   const r=remoteRes.value||{};
   const conns=r.connections||{};
   const active=['tailscale','https','http'].filter(k=>conns[k]?.enabled);
   if(pills){
    pills.append(miniPill(active.length?`Remote: ${active.map(k=>k==='tailscale'?'Tailscale':k.toUpperCase()).join(', ')}`:'Remote off',active.length?'good':''));
   }
   const streaming=Boolean(r.streaming?.active||r.streaming?.running);
   if($('miniStreamAlert'))$('miniStreamAlert').hidden=!streaming;
   if(streaming&&pills)pills.append(miniPill('Streaming','warn'));
   const remoteEl=$('miniRemote');
   if(remoteEl){
    if(!active.length){
     remoteEl.replaceChildren(Object.assign(document.createElement('small'),{className:'dim',textContent:'No active Remote listeners.'}));
    }else{
     remoteEl.replaceChildren(...active.map(k=>{
      const c=conns[k];
      const row=document.createElement('div');row.className='mini-row';
      const label=document.createElement('strong');label.textContent=k==='tailscale'?'Tailscale HTTPS':k==='https'?'Local HTTPS':'Local HTTP';
      const status=document.createElement('span');status.className='dim';status.textContent=c.endpoint||'Active';
      row.append(label,status);
      return row;
     }));
    }
   }
  }

  if(screensRes.status==='fulfilled'){
   const disp=$('miniDisplays');
   const data=screensRes.value||{};
   const profiles=Object.entries(data.profiles||data||{})
    .filter(([k,v])=>v&&typeof v==='object'&&!['active','current','detected'].includes(k));
   if(disp){
    if(!profiles.length){
     disp.replaceChildren(Object.assign(document.createElement('small'),{className:'dim',textContent:'No saved display profiles.'}));
    }else{
     disp.replaceChildren(...profiles.slice(0,6).map(([id,prof])=>{
      const b=document.createElement('button');
      b.type='button';
      b.className='btn tiny'+(data.current===id||data.active===id?' primary':'');
      b.textContent=prof.label||prof.name||id;
      b.onclick=async()=>{
       try{
        await api('/api/screens/apply',{name:id});
        miniMessage(`Applied ${b.textContent}.`);
        refreshMini();
       }catch(err){miniMessage(err.message,true);}
      };
      return b;
     }));
    }
   }
  }

  if(favRes.status==='fulfilled'){
   const favEl=$('miniFavorites');
   const list=Array.isArray(favRes.value?.favorites)?favRes.value.favorites:(Array.isArray(favRes.value)?favRes.value:[]);
   if(favEl){
    if(!list.length){
     favEl.replaceChildren(Object.assign(document.createElement('small'),{className:'dim',textContent:'No favorite actions yet.'}));
    }else{
     favEl.replaceChildren(...list.slice(0,8).map(item=>{
      const id=typeof item==='string'?item:item.id;
      const label=typeof item==='string'?item:(item.label||item.name||id);
      const b=document.createElement('button');
      b.type='button';
      b.className='btn tiny';
      b.textContent=label;
      b.onclick=async()=>{
       try{
        await api('/api/actions-test/run',{id,confirmed:true});
        miniMessage(`Ran ${label}.`);
       }catch(err){miniMessage(err.message,true);}
      };
      return b;
     }));
    }
   }
  }

  if(filesRes.status==='fulfilled'&&$('miniFilesBtn')){
   const items=filesRes.value?.items||filesRes.value?.pending||[];
   $('miniFilesBtn').textContent=items.length?`Files (${items.length})`:'File Transfer';
  }
 }

 window.setManagerMode=function(mode,page=''){
  if(mode==='mini'){
   document.documentElement.dataset.mode='mini';
   panel.hidden=false;
   refreshMini();
   if(!miniTimer)miniTimer=setInterval(()=>{if(!document.hidden)refreshMini();},15000);
  }else{
   delete document.documentElement.dataset.mode;
   panel.hidden=true;
   if(miniTimer){clearInterval(miniTimer);miniTimer=null;}
   if(page&&typeof tab==='function')tab(page);
   if(typeof loadState==='function')loadState().catch(()=>{});
  }
 };

 document.addEventListener('visibilitychange',()=>{if(!document.hidden)refreshMini();});
 window.addEventListener('focus',refreshMini);
 if(new URLSearchParams(location.search).get('mode')==='mini'){
  window.setManagerMode('mini');
 }
})();
