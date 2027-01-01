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
  ['search-actions','Search Actions'],
  ['devices','Devices & Wake'],
  ['app-launcher','App Launcher'],
  ['sleep-timer','Power Timer'],
  ['select-audio','Select Audio'],
  ['select-display','Select Display'],
  ['qr-pairing','QR Pairing'],
  ['file-transfer','File Transfer'],
  ['settings','Settings'],
  ['steam-library','Steam'],
  ['steam-control','Steam Controls'],
  ['automation','Apps & Automation'],
  ['shortcuts','Shortcuts'],
 ];
 let miniTimer=null;
 let panelLayout={order:PANEL_META.map(([id])=>id),hidden:[],quickAccess:['app-launcher','sleep-timer','qr-pairing','file-transfer','settings']};
 let editMode=false;
 let installedState={};

 bindDeviceSelectors(panel,notify);


 function miniPill(text,cls=''){
  const s=document.createElement('span');
  s.className='mini-pill'+(cls?' '+cls:'');
  s.textContent=text;
  return s;
 }

 function miniExpand(page=''){
  api('/api/window/expand',{page}).catch(err=>notify(err.message,true));
 }

 function miniCompact(){
  api('/api/window/compact',{}).catch(()=>{});
 }

 function available(id){
  return installedState[id]===true;
 }
 function panelAvailable(id){
  return ['status','quick'].includes(id)||available(id);
 }
 function quickItemAvailable(id){
  return id==='settings'||available(id);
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
  }catch(err){notify(err.message,true);}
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
   const card=document.createElement('div');card.className='mini-sleep-timer';
   const activeBox=document.createElement('div');activeBox.className='sleep-timer-active'+(timer.active||timer.unknown?' is-active':'');
   const statusWrap=document.createElement('div');statusWrap.className='sleep-timer-active-info';
   const statusEl=document.createElement('p');statusEl.className='sleep-timer-status';
   statusEl.textContent=timer.active||timer.unknown?sleepTimerLabel(timer):'No active Power Timer.';
   const originEl=document.createElement('span');originEl.className='badge neutral';
   const setOrigin=st=>{
    const isAuto=Boolean(st?.active&&st.origin==='automation');
    originEl.hidden=!isAuto;
    originEl.textContent=isAuto?(st.ownerLabel?'Automation · '+st.ownerLabel:'Automation'):'';
   };
   setOrigin(timer);
   statusWrap.append(statusEl,originEl);
   const cancelBtn=document.createElement('button');cancelBtn.type='button';cancelBtn.className='btn tiny warning';
   cancelBtn.textContent='Cancel';cancelBtn.disabled=!timer?.active&&!timer?.unknown;
   activeBox.append(statusWrap,cancelBtn);
   const presets=document.createElement('div');presets.className='sleep-timer-presets';presets.setAttribute('role','group');presets.setAttribute('aria-label','Duration presets');
   const minutesInput=document.createElement('input');minutesInput.type='number';
   Object.assign(minutesInput,{min:1,max:1440,step:1,required:true,value:String(timer.active&&timer.minutes?timer.minutes:30)});
   minutesInput.setAttribute('aria-label','Minutes (1–1440)');
   const syncPresets=()=>{
    const val=Number(minutesInput.value);
    for(const b of presets.querySelectorAll('button')){
     const match=Number.isInteger(val)&&Number(b.dataset.minutes)===val;
     b.setAttribute('aria-pressed',String(match));
     b.classList.toggle('primary',match);
    }
   };
   for(const mins of bcmCompanion.timerMinutes){
    const b=document.createElement('button');b.type='button';b.className='btn tiny';b.textContent=`${mins}m`;
    b.dataset.minutes=String(mins);
    b.onclick=()=>{minutesInput.value=String(mins);syncPresets();};
    presets.append(b);
   }
   minutesInput.addEventListener('input',syncPresets);
   syncPresets();
   const actionSel=document.createElement('select');actionSel.setAttribute('aria-label','Timer action');
   actionSel.append(new Option('Suspend','suspend',false,timer?.action!=='shutdown'),
    new Option('Shut down','shutdown',false,timer?.action==='shutdown'));
   const startBtn=document.createElement('button');startBtn.type='button';startBtn.className='btn tiny primary';
   startBtn.textContent='Start';
   startBtn.onclick=()=>{
    if(!minutesInput.reportValidity())return;
    const mins=minutesInput.valueAsNumber;
    if(!Number.isInteger(mins)||mins<1||mins>1440){feedback.textContent='Choose 1 to 1440 whole minutes.';return;}
    updateTimer({minutes:mins,action:actionSel.value});
   };
   cancelBtn.onclick=()=>updateTimer({cancel:true});
   const controls=document.createElement('div');controls.className='sleep-timer-controls mini-timer-controls';
   controls.append(actionSel,minutesInput,startBtn);
   const feedback=document.createElement('output');
   feedback.className='error';
   async function updateTimer(data){
    area.inert=true;feedback.textContent='';
    try{
     await api('/api/sleep-timer',data);
     notify(data.cancel?'Power Timer cancelled.':`Power Timer set (${data.minutes}m).`);
     if(area.isConnected)await renderMiniSleepTimer(area);
    }catch(err){feedback.textContent=err.message;}
    finally{area.inert=false;}
   }
   area.updateTimer=state=>{
    if(area.inert||!statusEl.isConnected)return;
    const active=Boolean(state?.active||state?.unknown);
    statusEl.textContent=active?sleepTimerLabel(state):'No active Power Timer.';
    activeBox.classList.toggle('is-active',active);
    cancelBtn.disabled=!active;
    setOrigin(state);
    timer.deadline=state?.deadline;
   };
   card.append(activeBox,presets,controls,feedback);
   area.replaceChildren(card);
  }catch(err){
   area.replaceChildren(Object.assign(document.createElement('small'),{className:'dim',textContent:err.message||'Power Timer unavailable.'}));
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
 $('miniSteamBtn').onclick=event=>{
  const {body}=quickControlDialog(event.currentTarget);
  bcmCompanion.steamPage(body,data=>api('/api/pc-status',data),data=>api('/api/automation',data),true,true);
 };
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
   notify('Streaming stopped.');
   refreshMini();
  }catch(err){notify(err.message,true);}
 });

 async function executeMiniAction(entry,dialog){
  let text='';
  if(entry.requiresText){
   text=await bcmCompanion.ask('Text to send to the PC','','Enter text');
   if(!text)return;
  }
  const preview=await api('/api/actions-test/preview',{action:entry.id,text});
  if(!preview.installed)throw Error('Required module unavailable.');
  if((entry.highRisk||preview.highRisk)&&!await bcmCompanion.ask('Run '+entry.name+'? '+(preview.risk||'')))return;
  const result=await api('/api/actions-test/run',{action:entry.id,text,confirmed:true});
  if(result.exit)throw Error(result.output||'Action failed.');
  dialog?.close();
  notify(result.message||'Action requested.',result.pending?'notice':false);
 }
 function runnable(entry,session){
  return !entry.command?.endsWith('/display-profiles configure')&&!currentSessionAction(entry,session)
   &&entry.enabled!==false&&entry.installed!==false;
 }
 $('miniSearchBtn').onclick=event=>{
  const {body,dialog}=quickControlDialog(event.currentTarget);
  run(async()=>{
   const data=await api('/api/actions-test');
   const search=document.createElement('input'),results=document.createElement('div');
   search.type='search';search.placeholder='Search actions';search.setAttribute('aria-label',search.placeholder);
   results.className='mini-chip-grid';
   const entries=bcmCompanion.actionGroups(data.groups).flatMap(group=>group.entries)
    .filter(entry=>runnable(entry,installedState.session));
   search.oninput=()=>{
    const query=search.value.trim().toLowerCase();
    results.replaceChildren(...entries.filter(entry=>[entry.name,entry.description,entry.id].join(' ').toLowerCase().includes(query)).map(entry=>{
     const button=document.createElement('button');
     button.type='button';button.className='btn tiny';button.textContent=entry.name;
     button.onclick=()=>run(async()=>{
      button.disabled=true;
      try{await executeMiniAction(entry,dialog);}finally{button.disabled=false;}
     });
     return button;
    }));
    if(!results.childElementCount)results.textContent='No matching actions.';
   };
   body.replaceChildren(search,results);search.oninput();
  });
 };
 let refreshing,refreshTimer;
 function scheduleMini(){
  clearTimeout(refreshTimer);
  refreshTimer=setTimeout(refreshMini,120);
 }
 function refreshMini(){
  if(document.hidden||document.documentElement.dataset.mode!=='mini')return;
  return refreshing??=readMini().catch(error=>notify(error.message,true)).finally(()=>{refreshing=null;});
 }
 async function readMini(){
  if(document.documentElement.dataset.mode!=='mini')return;
  const popup=document.querySelector('.quick-control-dialog[open] .quick-control-body');

  const [layout,st]=await Promise.all([api('/api/manager/quick-panel'),api('/api/state')]);
  if(document.documentElement.dataset.mode!=='mini')return;
  if(layout?.order)panelLayout=layout;
  const components=st.components||{};
  const enabled=id=>st.componentState?.[id]?.enabled!==false&&st.componentState?.[id]?.installed!==false;
  const controllers=st.installed?.controllers===true&&enabled('controller-input');
  const remote=components['bcm-remote']===true&&enabled('bcm-remote');
  const core=st.installed?.core===true;
  const actions=core||Boolean(st.customActions)||['audio','displays','power','session','steam','system','clipboard'].some(k=>components[k]===true);
  installedState={session:st.session,remote,controllers,devices:controllers,displays:selectorAvailable(st,'display'),
   favorites:actions,'search-actions':actions,'sleep-timer':powerControlsAvailable(st),
   'select-audio':selectorAvailable(st,'audio'),'select-display':selectorAvailable(st,'display'),
   'file-transfer':remote&&st.fileTransfer===true&&enabled('file-transfer'),'qr-pairing':remote,'app-launcher':core,automation:core,'steam-library':core,'steam-control':core&&components.decky===true,
   shortcuts:controllers||(components.keyboard===true&&enabled('keyboard-shortcuts'))||(components.ssh===true&&enabled('ssh-commands'))};
  applyMiniLayout();
  const shown=id=>panelAvailable(id)&&!panelLayout.hidden.includes(id);
  if(!remote)$('miniStreamAlert').hidden=true;
  const [remoteRes,screensRes,actionsRes,filesRes,pcRes]=await Promise.allSettled([
   remote&&(shown('remote')||shown('status'))?api('/api/lan/remote'):null,
   shown('displays')?api('/api/screens'):null,
   shown('favorites')?api('/api/actions-test'):null,
   shown('quick')&&!$('miniFilesBtn').hidden?api('/api/file-transfer'):null,
   shown('status')?api('/api/pc-status',{metrics:true,game:true}):null,
   popup?.updateTimer&&!popup.inert&&available('sleep-timer')?api('/api/sleep-timer').then(popup.updateTimer):null,
  ]);
  if(document.documentElement.dataset.mode!=='mini')return;
  const failure=[remoteRes,screensRes,actionsRes,filesRes,pcRes].find(r=>r.status==='rejected');
  if(failure)notify(failure.reason.message,true);
  const pills=$('miniStatusPills');
  if(pills)pills.replaceChildren();
  {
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
      const cap=batteryLevelText(d)+(d.status==='Charging'?' ⚡':'');
      row.append(name,miniPill(cap,bcmCompanion.isLowBattery(d)?'warn':'good'));
      return row;
     }));
    }
   }
  }

  applyMiniLayout();
  if(editMode)renderEditRows();

  if(pcRes.value){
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
     if(pc.game.instance)row.append(bcmCompanion.quitControl(pc.game,data=>api('/api/pc-status',data)));
     np.replaceChildren(row);
    }else{
     np.hidden=true;
     np.replaceChildren();
    }
   }
  }

  if(remoteRes.value){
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

  if(screensRes.value){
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
        const result=await api('/api/screens/apply',{name:id,confirmed:true});
        if(result.exit!==0)throw Error(result.output||'Display profile was not applied.');
        notify(`Applied ${id}.`);
        refreshMini();
       }catch(err){notify(err.message,true);}
      };
      return b;
     }));
    }
   }
  }

  if(actionsRes.value){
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
      if(currentSessionAction(byId.get(item.id),st.session)){
       b.disabled=true;b.title='Already active';
      }
      if(item.modeIcon)b.insertAdjacentHTML('afterbegin','<svg aria-hidden="true" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="'+item.modeIcon+'"/></svg>');
      b.onclick=()=>run(()=>executeMiniAction(byId.get(item.id)));
      return b;
     }));
    }
   }
  }

  if(filesRes.value&&$('miniFilesBtn')){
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
   liveWatch?.abort();
   panel.hidden=false;
   if(typeof loadManagerPreferences==='function')loadManagerPreferences().catch(()=>{});
   refreshMini();
   if(!miniTimer)miniTimer=setInterval(()=>{if(!document.hidden&&document.documentElement.dataset.mode==='mini')refreshMini();},15000);
  }else{
   delete document.documentElement.dataset.mode;
   panel.hidden=true;
   watchLocalChanges();
   setEditMode(false);
   if(miniTimer){clearInterval(miniTimer);miniTimer=null;}
   if(typeof loadState==='function')loadState().then(()=>{
    if(page&&document.documentElement.dataset.mode!=='mini')tab(page);
   }).catch(()=>{});
   if(typeof loadReleaseCheck==='function')void loadReleaseCheck();
  }
 };

 document.addEventListener('visibilitychange',()=>{if(!document.hidden)scheduleMini();});
 window.addEventListener('focus',scheduleMini);
 if(new URLSearchParams(location.search).get('mode')==='mini'){
  window.setManagerMode('mini');
 }
})();
