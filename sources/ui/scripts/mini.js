(function(){
 const panel=$('miniPanel');
 if(!panel)return;
 const PANEL_META=[
  ['status','System Status'],
  ['quick','Quick Access'],
  ['favorites','Favorites'],
  ['displays','Display Profiles'],
  ['controllers','Controllers'],
  ['remote','Remote Access'],
 ];
 const PANEL_LABELS=Object.fromEntries(PANEL_META);
 const QUICK_ACCESS_META=[
  ['app-launcher','App Launcher'],
  ['sleep-timer','Sleep Timer'],
  ['select-audio','Select Audio'],
  ['select-display','Select Display'],
  ['qr-pairing','QR Pairing'],
  ['file-transfer','File Transfer'],
  ['settings','Settings'],
  ['automation','Apps & Automation'],
  ['shortcuts','Shortcuts'],
 ];
 let miniTimer=null;
 let panelLayout={order:PANEL_META.map(([id])=>id),hidden:[],quickAccess:['app-launcher','sleep-timer','qr-pairing','file-transfer','settings']};
 let editMode=false;
 let installedState={};

 bindDeviceSelectors(panel,miniMessage);

 let toastTimeout;
 function miniMessage(text,bad=false){
  clearTimeout(toastTimeout);
  const el=$('miniToast');
  if(!el)return;
  el.textContent=text||'';
  el.classList.toggle('bad',Boolean(bad));
  toastTimeout=setTimeout(()=>{el.textContent='';},bad?8000:4000);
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

 function panelAvailable(id){
  if(id==='displays')return installedState.displays!==false;
  if(id==='controllers')return installedState.controllers!==false;
  if(id==='remote')return installedState['bcm-remote']!==false;
  return true;
 }

 function quickItemAvailable(id){
  if(id==='select-audio'||id==='select-display')return installedState[id]===true;
  if(id==='sleep-timer')return installedState.power!==false;
  if(id==='qr-pairing')return installedState['bcm-remote']!==false;
  if(id==='file-transfer')return installedState.fileTransfer!==false;
  return true;
 }

 function applyMiniLayout(){
  const body=$('miniBody');
  if(!body)return;
  const hiddenSet=new Set(panelLayout.hidden||[]);
  for(const id of panelLayout.order){
   const card=body.querySelector(`[data-mini-panel="${id}"]`);
   if(!card)continue;
   body.append(card);
   card.hidden=hiddenSet.has(id)||!panelAvailable(id);
  }
  const qaSet=new Set(Array.isArray(panelLayout.quickAccess)?panelLayout.quickAccess:['app-launcher','sleep-timer','qr-pairing','file-transfer','settings']);
  panel.querySelectorAll('[data-mini-quick]').forEach(btn=>{
   const id=btn.dataset.miniQuick;
   btn.hidden=!qaSet.has(id)||!quickItemAvailable(id);
  });
 }

 async function saveMiniLayout(next){
  try{
   panelLayout=await api('/api/manager/quick-panel',next);
   applyMiniLayout();
   renderEditRows();
  }catch(err){miniMessage(err.message,true);}
 }

 function renderEditRows(){
  const host=$('miniEditRows');
  if(!host)return;
  const hiddenSet=new Set(panelLayout.hidden||[]);
  host.replaceChildren(...panelLayout.order.map((id,idx)=>{
   const available=panelAvailable(id);
   const row=document.createElement('div');row.className='mini-edit-row';
   const lbl=document.createElement('label');
   const box=document.createElement('input');box.type='checkbox';
   box.checked=!hiddenSet.has(id)&&available;
   box.disabled=!available;
   box.onchange=()=>{
    const nextHidden=new Set(panelLayout.hidden||[]);
    if(box.checked)nextHidden.delete(id);else nextHidden.add(id);
    saveMiniLayout({order:panelLayout.order,hidden:[...nextHidden]});
   };
   const name=document.createElement('span');
   name.textContent=(PANEL_LABELS[id]||id)+(available?'':' (not installed)');
   lbl.append(box,name);
   const move=(delta)=>{
    const target=idx+delta;
    if(target<0||target>=panelLayout.order.length)return;
    const order=[...panelLayout.order];
    [order[idx],order[target]]=[order[target],order[idx]];
    saveMiniLayout({order,hidden:panelLayout.hidden});
   };
   const up=document.createElement('button');up.type='button';up.className='btn tiny ghost';up.textContent='↑';
   up.disabled=idx===0;up.setAttribute('aria-label','Move '+(PANEL_LABELS[id]||id)+' up');up.onclick=()=>move(-1);
   const down=document.createElement('button');down.type='button';down.className='btn tiny ghost';down.textContent='↓';
   down.disabled=idx===panelLayout.order.length-1;down.setAttribute('aria-label','Move '+(PANEL_LABELS[id]||id)+' down');down.onclick=()=>move(1);
   row.append(lbl,up,down);
   return row;
  }));
  const qaHost=$('miniEditQuickAccess');
  if(qaHost){
   const qaSet=new Set(Array.isArray(panelLayout.quickAccess)?panelLayout.quickAccess:['app-launcher','sleep-timer','qr-pairing','file-transfer','settings']);
   qaHost.replaceChildren(...QUICK_ACCESS_META.map(([id,label])=>{
    const available=quickItemAvailable(id);
    const row=document.createElement('div');row.className='mini-edit-row';
    const lbl=document.createElement('label');
    const box=document.createElement('input');box.type='checkbox';
    box.checked=qaSet.has(id)&&available;
    box.disabled=!available;
    box.onchange=()=>{
     const nextQa=new Set(Array.isArray(panelLayout.quickAccess)?panelLayout.quickAccess:[]);
     if(box.checked)nextQa.add(id);else nextQa.delete(id);
     saveMiniLayout({order:panelLayout.order,hidden:panelLayout.hidden,quickAccess:QUICK_ACCESS_META.map(([k])=>k).filter(k=>nextQa.has(k))});
    };
    const name=document.createElement('span');
    name.textContent=label+(available?'':' (not installed)');
    lbl.append(box,name);
    row.append(lbl);
    return row;
   }));
  }
 }

 function setEditMode(open){
  editMode=Boolean(open);
  if($('miniEditDrawer'))$('miniEditDrawer').hidden=!editMode;
  if($('miniEditBtn'))$('miniEditBtn').setAttribute('aria-pressed',String(editMode));
  if(editMode)renderEditRows();
 }

 async function renderMiniSleepTimer(area){
  try{
   const timer=await api('/api/sleep-timer');
   const statusEl=document.createElement('small');statusEl.className='dim';
   statusEl.textContent=timer.active||timer.unknown?sleepTimerLabel(timer):'No active sleep timer.';
   const actionSel=document.createElement('select');actionSel.setAttribute('aria-label','Timer action');
   actionSel.append(new Option('Suspend','suspend',false,timer?.action!=='shutdown'),
    new Option('Shut down','shutdown',false,timer?.action==='shutdown'));
   const btns=document.createElement('div');btns.className='mini-quick-row';
   for(const mins of bcmCompanion.timerMinutes){
    const b=document.createElement('button');b.type='button';b.className='btn tiny';b.textContent=`${mins} min`;
    b.onclick=()=>updateTimer({minutes:mins,action:actionSel.value});
    btns.append(b);
   }
   const cancelBtn=document.createElement('button');cancelBtn.type='button';cancelBtn.className='btn tiny warning';
   cancelBtn.textContent='Cancel timer';cancelBtn.disabled=!timer?.active&&!timer?.unknown;
   cancelBtn.onclick=()=>updateTimer({cancel:true});
   const feedback=document.createElement('output');
   feedback.className='error';
   async function updateTimer(data){
    area.inert=true;
    try{
     await api('/api/sleep-timer',data);
     miniMessage(data.cancel?'Sleep timer cancelled.':`Sleep timer set (${data.minutes}m).`);
     if(area.isConnected)await renderMiniSleepTimer(area);
    }catch(err){feedback.textContent=err.message;}
    finally{area.inert=false;}
   }
   area.updateTimer=state=>{
    if(area.inert||!statusEl.isConnected)return;
    statusEl.textContent=state.active||state.unknown?sleepTimerLabel(state):'No active sleep timer.';
    cancelBtn.disabled=!state.active&&!state.unknown;
    if(state.active&&timer.deadline!==state.deadline)actionSel.value=state.action||'suspend';
    timer.deadline=state.deadline;
   };
   area.replaceChildren(statusEl,actionSel,btns,cancelBtn,feedback);
  }catch(err){
   area.replaceChildren(Object.assign(document.createElement('small'),{className:'dim',textContent:err.message||'Sleep Timer unavailable.'}));
  }
 }

 $('miniExpand')?.addEventListener('click',()=>miniExpand(''));
 $('miniClose')?.addEventListener('click',miniCompact);
 $('enterMini')?.addEventListener('click',miniCompact);
 $('miniEditBtn')?.addEventListener('click',()=>setEditMode(!editMode));
 $('miniQuickEditLink')?.addEventListener('click',()=>{
  setEditMode(true);
  bcmCompanion.reveal($('miniEditQuickAccess'));
 });
 $('miniEditDone')?.addEventListener('click',()=>setEditMode(false));
 $('miniEditReset')?.addEventListener('click',()=>saveMiniLayout({reset:true}));
 $('miniAppLauncherBtn').onclick=async event=>{
  const {body,close}=quickControlDialog(event.currentTarget);
  try{
   const loading=bcmCompanion.actions(body,data=>api('/api/automation',data),'launch',true,true);
   const refresh=body.querySelector('.automation-toolbar > .btn');
   if(refresh){
    refresh.classList.add('tiny');
    close.before(refresh);
   }
   await loading;
  }catch(error){body.textContent=error.message||'App Launcher unavailable.';}
 };
 $('miniSleepTimerBtn').onclick=event=>renderMiniSleepTimer(quickControlDialog(event.currentTarget).body);
 panel.querySelectorAll('[data-mini-expand]').forEach(btn=>{
  btn.addEventListener('click',()=>miniExpand(btn.dataset.miniExpand||''));
 });
 document.addEventListener('keydown',ev=>{
  if(ev.key!=='Escape'||ev.defaultPrevented||document.documentElement.dataset.mode!=='mini')return;
  ev.preventDefault();
  if(ev.repeat)return;
  const dialog=[...document.querySelectorAll('dialog[open]')].at(-1);
  if(dialog)dialog.close();
  else miniCompact();
 });

 $('miniStopStream')?.addEventListener('click',async()=>{
  try{
   await api('/api/lan/remote',{operation:'streaming-stop'});
   miniMessage('Streaming stopped.');
   refreshMini();
  }catch(err){miniMessage(err.message,true);}
 });

 async function refreshMini(){
  if(document.documentElement.dataset.mode!=='mini')return;
  const popup=document.querySelector('.quick-control-dialog[open] .quick-control-body');
  if(popup?.updateTimer&&!popup.inert)api('/api/sleep-timer').then(popup.updateTimer).catch(()=>{});
  const [layoutRes,stateRes,remoteRes,screensRes,actionsRes,filesRes,pcRes]=await Promise.allSettled([
   api('/api/manager/quick-panel'),
   api('/api/state'),
   api('/api/lan/remote'),
   api('/api/screens'),
   api('/api/actions-test'),
   api('/api/file-transfer'),
   api('/api/pc-status',{metrics:true,game:true}),
  ]);

  if(layoutRes.status==='fulfilled'&&layoutRes.value?.order){
   panelLayout=layoutRes.value;
  }

  const pills=$('miniStatusPills');
  if(pills)pills.replaceChildren();
  if(stateRes.status==='fulfilled'){
   const st=stateRes.value||{};
   installedState={...st.installed,'select-audio':selectorAvailable(st,'audio'),
    'select-display':selectorAvailable(st,'display')};
   if($('miniVersion'))$('miniVersion').textContent=st.version?`v${st.version}`:'';
   if(sessionLabel(st.session)&&pills)pills.append(miniPill(sessionLabel(st.session),'good'));
   if(st.needsSelfUpdate&&pills)pills.append(miniPill('Update','accent'));

   const ctrls=$('miniControllers');
   if(ctrls){
    const bats=(st.controllerBatteries||[]).filter(b=>b&&typeof b==='object');
    if(!bats.length){
     ctrls.replaceChildren(Object.assign(document.createElement('small'),{className:'dim',textContent:'No connected controllers reporting battery.'}));
    }else{
     ctrls.replaceChildren(...bats.slice(0,4).map(d=>{
      const row=document.createElement('div');row.className='mini-row';
      const name=document.createElement('strong');name.textContent=d.name||d.model||'Controller';
      const cap=Number.isInteger(d.capacity)?`${d.capacity}%${d.status==='Charging'?' ⚡':''}`:(d.status||'Connected');
      row.append(name,miniPill(cap,Number.isInteger(d.capacity)&&d.capacity<=20?'warn':'good'));
      return row;
     }));
    }
   }
  }

  applyMiniLayout();
  if(editMode)renderEditRows();

  if(pcRes.status==='fulfilled'){
   const pc=pcRes.value||{};
   const host=$('miniStatusSummary');
   if(host){
    const items=[];
    for(const group of ['cpu','gpu','memory','storage']){
     const row=pc.rows?.find(item=>item.group===group&&Number.isFinite(item.percent)&&!item.name.includes('VRAM'));
     if(row)items.push([row.name,row.percent+'%']);
    }
    if(!items.length)items.push(['Status','Online']);
    host.replaceChildren(...items.map(([k,v])=>{
     const box=document.createElement('div');box.className='mini-metric';
     const s=document.createElement('span');s.textContent=k;
     const val=document.createElement('strong');val.textContent=String(v);
     box.append(s,val);
     return box;
    }));
   }
   const np=$('miniNowPlaying');
   if(np){
    if(pc.game?.name){
     np.hidden=false;
     const row=document.createElement('div');row.className='mini-row';
     const lbl=document.createElement('strong');lbl.textContent='Playing: '+pc.game.name;
     row.append(lbl,miniPill('Steam','accent'));
     np.replaceChildren(row);
    }else{
     np.hidden=true;
     np.replaceChildren();
    }
   }
  }

  if(remoteRes.status==='fulfilled'){
   const r=remoteRes.value||{};
   const statuses=r.status||{};
   const active=['tailscale','https','http'].filter(k=>statuses[k]?.state==='Active');
   if(pills){
    pills.append(miniPill(active.length?`Remote: ${active.map(k=>k==='tailscale'?'Tailscale':k.toUpperCase()).join(', ')}`:'Remote off',active.length?'good':''));
   }
   const streaming=Boolean(r.streaming?.canStop||r.streaming?.bridgeActive||r.streaming?.managedSunshineActive);
   if($('miniStreamAlert'))$('miniStreamAlert').hidden=!streaming;
   if(streaming&&pills)pills.append(miniPill('Streaming','warn'));
   const remoteEl=$('miniRemote');
   if(remoteEl){
    if(!active.length){
     remoteEl.replaceChildren(Object.assign(document.createElement('small'),{className:'dim',textContent:'No active verified Remote listeners.'}));
    }else{
     remoteEl.replaceChildren(...active.map(k=>{
      const s=statuses[k];
      const row=document.createElement('div');row.className='mini-row';
      const label=document.createElement('strong');label.textContent=k==='tailscale'?'Tailscale HTTPS':k==='https'?'Local HTTPS':'Local HTTP';
      const addr=document.createElement('span');addr.className='dim';addr.textContent=s.address||'Active';
      row.append(label,addr);
      return row;
     }));
    }
   }
  }

  if(screensRes.status==='fulfilled'){
   const disp=$('miniDisplays');
   const profiles=Object.entries(screensRes.value?.doc?.profiles||{});
   if(disp){
    if(!profiles.length){
     disp.replaceChildren(Object.assign(document.createElement('small'),{className:'dim',textContent:'No saved display profiles.'}));
    }else{
     disp.replaceChildren(...profiles.slice(0,8).map(([id,prof])=>{
      const b=document.createElement('button');
      b.type='button';
      b.className='btn tiny';
      b.textContent=id;
      b.title=prof?.description||id;
      b.onclick=async()=>{
       if(!await bcmCompanion.ask(`Apply display profile "${id}"?`))return;
       try{
        await api('/api/screens/apply',{name:id,confirmed:true});
        miniMessage(`Applied ${id}.`);
        refreshMini();
       }catch(err){miniMessage(err.message,true);}
      };
      return b;
     }));
    }
   }
  }

  if(actionsRes.status==='fulfilled'){
   const favEl=$('miniFavorites');
   const data=actionsRes.value||{};
   const favMap=data.favorites&&typeof data.favorites==='object'&&!Array.isArray(data.favorites)?data.favorites:{};
   const byId=new Map(bcmCompanion.actionGroups(data.groups||[]).flatMap(g=>(g.entries||[]).map(e=>[e.id,e])));
   const sessions=new Set(data.groups?.find(group=>group.id==='sessions')?.entries.map(entry=>entry.id));
   const list=Object.entries(favMap).filter(([id])=>byId.has(id)).map(([id,customLabel])=>{
    const entry=byId.get(id);
    const desktop=sessions.has(id)&&entry.name==='Switch to Desktop Mode';
    const modeIcon=desktop?'M3 4h18v13H3z M8 21h8m-4-4v4':sessions.has(id)&&entry.name==='Switch to Game Mode'?
     bcmCompanion.paths.controllers:bcmCompanion.paths[bcmCompanion.actionIcon(entry)];
    const label=customLabel||(desktop?'Switch to Desktop Mode':entry.name)||id;
    return {id,modeIcon,label,highRisk:Boolean(entry.highRisk)};
   });
   if(favEl){
    if(!list.length){
     favEl.replaceChildren(Object.assign(document.createElement('small'),{className:'dim',textContent:'No favorite actions yet. Star actions in Run Actions to pin them here.'}));
    }else{
     favEl.replaceChildren(...list.slice(0,10).map(item=>{
      const b=document.createElement('button');
      b.type='button';
      b.className='btn tiny';
      b.textContent=item.label;
      if(byId.get(item.id).command?.endsWith('/display-profiles configure')){
       b.disabled=true;b.title='PC terminal only';
      }
      if(currentSessionAction(byId.get(item.id),stateRes.value?.session)){
       b.disabled=true;b.title='Already active';
      }
      if(item.modeIcon)b.insertAdjacentHTML('afterbegin','<svg aria-hidden="true" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="'+item.modeIcon+'"/></svg>');
      b.onclick=async()=>{
       if(item.highRisk&&!await bcmCompanion.ask(`Run "${item.label}" now?`))return;
       try{
        const result=await api('/api/actions-test/run',{action:item.id,confirmed:true});
        miniMessage(result.message||'Action requested.');
       }catch(err){miniMessage(err.message,true);}
      };
      return b;
     }));
    }
   }
  }

  if(filesRes.status==='fulfilled'&&$('miniFilesBtn')){
   const f=filesRes.value||{};
   if(f.available===false)$('miniFilesBtn').hidden=true;
   const pending=Array.isArray(f.pending)?f.pending:[];
   $('miniFilesBtn').querySelector('span').textContent=pending.length?`Files (${pending.length})`:'File Transfer';
  }
 }

 window.setManagerMode=function(mode,page=''){
  document.querySelector('.quick-control-dialog[open]')?.close();
  if(mode==='mini'){
   document.documentElement.dataset.mode='mini';
   panel.hidden=false;
   if(typeof loadManagerPreferences==='function')loadManagerPreferences().catch(()=>{});
   refreshMini();
   if(!miniTimer)miniTimer=setInterval(()=>{if(!document.hidden&&document.documentElement.dataset.mode==='mini')refreshMini();},15000);
  }else{
   delete document.documentElement.dataset.mode;
   panel.hidden=true;
   setEditMode(false);
   if(miniTimer){clearInterval(miniTimer);miniTimer=null;}
   if(page&&typeof tab==='function')tab(page);
   if(typeof loadState==='function')loadState().catch(()=>{});
   if(typeof loadReleaseCheck==='function')void loadReleaseCheck();
  }
 };

 document.addEventListener('visibilitychange',()=>{if(!document.hidden)refreshMini();});
 window.addEventListener('focus',refreshMini);
 if(new URLSearchParams(location.search).get('mode')==='mini'){
  window.setManagerMode('mini');
 }
})();
