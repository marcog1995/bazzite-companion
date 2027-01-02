function batteryRows(value) {
  return Array.isArray(value) ? value.filter(row => row && typeof row === 'object' &&
    (typeof row.name === 'string' || typeof row.model === 'string' || typeof row.deviceName === 'string')) : [];
}
function controllerDevices(value) {
  return Array.isArray(value) ? value.filter(row => row && typeof row === 'object' &&
    typeof row.id === 'string' && typeof row.name === 'string' &&
    (row.classification === undefined || row.classification === 'Controller') &&
    !/receiver/i.test(typeof row.connection === 'string' ? row.connection : '') &&
    row.present !== false && row.connected !== false).slice(0, 32) : [];
}
function batteryName(row) {
  return (typeof row.model === 'string' && row.model) || (typeof row.name === 'string' && row.name) || 'Controller';
}
function batteryCapacityText(row) {
  return Number.isInteger(row.capacity) && row.capacity >= 0 && row.capacity <= 100 ?
    row.capacity + '%' : 'Battery level unavailable';
}
function batteryStatus(row) {
  return typeof row.status === 'string' && row.status && row.status !== 'Unknown' ? row.status : '';
}
function batteryLevel(row) {
  const level = batteryCapacityText(row);
  const status = batteryStatus(row);
  return status ? level + ' · ' + status : level;
}
const isLowBattery=bcmCompanion.isLowBattery;
function controllerBatteryEntries(state) {
  const devices = controllerDevices(state?.controllerDevices);
  const batteries = batteryRows(state?.controllerBatteries);
  const entries = [];
  for (const device of devices) {
    const battery = batteries.find(row => row.deviceId === device.id) || null;
    entries.push({
      id: device.id,
      name: device.name || battery?.deviceName || battery?.name || device.originalName || 'Controller',
      battery,
      unassociated: false,
    });
  }
  return entries;
}
export function controllerBatterySection(state) {
  if (!state || state.connection !== 'Online') return null;
  const entries = controllerBatteryEntries(state);
  if (!entries.length) return null;
  return node('section',{class:'card stack controller-battery-card',id:'controller-battery-card','aria-label':'Controller batteries'},
    node('h2',{},'Controller batteries'),
    node('div',{class:'controller-battery-list'}, entries.map(entry => {
      const row = entry.battery;
      const statusText = row ? batteryStatus(row) : '';
      const low = isLowBattery(row);
      const level = row ? batteryCapacityText(row) : 'Battery level unavailable';
      const content = node('div',{class:'controller-battery-copy'},
        node('strong',{class:'controller-battery-name'}, entry.name),
        row && Number.isInteger(row.capacity) && node('meter',{min:0,max:100,low:16,optimum:100,value:row.capacity,'aria-label':'Battery level'}),
        node('span',{class:'controller-battery-level'}, level));
      const badges = node('div',{class:'controller-battery-badges'},
        entry.unassociated && status('Unassociated reading','warn'),
        statusText && status(statusText, statusText === 'Charging' || statusText === 'Full' ? 'online' : ''),
        low && status('Low battery','warn'));
      return node('div',{class:'controller-battery-row'+(entry.unassociated ? ' unassociated' : ''),
        'data-controller-battery':entry.id || 'unassociated',
        'data-battery-device':entry.id || '',
        'data-battery-low':low ? '1' : null},
        content, badges);
    })));
}

export function sleepTimerLabel(deadline, now = Date.now()) {
  if (!Number.isFinite(deadline)) return 'No timer set.';
  const remaining = Math.max(0, deadline * 1000 - now);
  if (remaining <= 0) return 'now';
  const seconds=Math.ceil(remaining/1000);
  return 'in '+Math.floor(seconds/60)+':'+String(seconds%60).padStart(2,'0');
}

export function quitActiveGame(pc,h){
  return pc?.scopes.includes('control')?data=>h.companion(pc,'action',data):null;
}

export function dashboard(pc, state, h, existing) {
  const syncing = state.syncing || ['Connecting','Synchronizing'].includes(state.connection);
  const pending = pc?.base && !equal(pc.base, pc.draft);
  const online = state.connection === 'Online';
  const method = {http:'Local HTTP',https:'Local HTTPS',tailscale:'Tailscale'}[state.mode];
  const session = {game:'Game Mode',desktop:'Desktop Mode',wayland:'Desktop Mode',x11:'Desktop Mode'}[state.session];
  const meta = (label,value) => node('div',{},node('dt',{},label),node('dd',{},value));
  const offlineWake = pc?.scopes.includes('configuration') && (!online && !syncing && pc?.wakeOnLan?.adapters?.find(a => a.mac && a.enabled !== false)
    || (!online && !syncing && pc?.wakeOnLan?.adapters?.find(a => a.mac)));
  const hero = node('section', {class:'pc-summary'},
    node('div', {class:'pc-summary-head'},
      node('div',{class:'pc-identity'},
        node('div',{},node('h2',{},pc?.name || 'No paired PCs'),
          node('p',{},...(pc ? endpointHost(pc.endpoint) : ['Pair a PC to use its shortcuts, profiles and actions.'])))),
      pc ? status(online ? session || 'Connected' : syncing ? 'Connecting' : 'Disconnected',
        online ? 'online' : syncing ? 'warn' : 'offline') :
        link('Pair a PC','settings')),
    pc && node('dl',{class:'pc-summary-details'},
      meta('Connection', method || (new URL(pc.endpoint).protocol === 'http:' ? 'Local HTTP' : 'HTTPS'))),
    pc && row(pc.scopes.includes('configuration') && node('details',{class:'sync-details','data-group':'dashboard-sync'},
      node('summary',{},state.conflict ? 'Sync conflict' : state.syncError && online ? 'Synchronization failed' :
        pending ? 'Pending changes' : 'Sync details'),
      node('dl',{class:'pc-summary-details'},
      meta('Last sync',stamp(Math.max(pc.lastSync || 0,state.checkedAt || 0))),
      meta('Configuration',state.conflict ? 'Sync conflict' :
        syncing ? 'Synchronizing' : state.syncError && online ? 'Synchronization failed' :
        pending ? 'Pending changes' : !online && pc.lastSync ? 'Saved on this device' :
        online && state.checkedAt ? 'Synchronized' : 'Awaiting first sync'))),
      online && state.incomingCount > 0 && button(state.incomingCount === 1 ? '1 file ready to download' :
      state.incomingCount+' files ready to download', h.openFiles, {symbol:'file-transfer'}),
      state.conflict && button('Review sync conflict',h.review,{kind:'primary'}),
      offlineWake && button('Copy WoL MAC',() => h.copy(offlineWake.mac),{symbol:'power'}),
      button('Sync now',h.sync,{disabled:syncing,symbol:'sync'})));
  if(!pc)return node('div',{class:'stack dashboard'},title('Dashboard'),hero);
  const pages = quickPages(navigationChoices(pc,state,h.streaming),pc,state);
  const pinned = visibleFavorites(pc,state);
  const selected = quickAccess(pc?.quickAccess);
  const quick = card(node('div',{class:'toolbar spread'},node('h2',{},'Quick Access'),
    pc && button('',() => editQuickAccess(pc.id,selected,pages,h),{symbol:'edit','aria-label':'Edit Quick Access',title:'Edit Quick Access'})),
    node('div',{class:'quick'},selected.filter(key => Object.hasOwn(pages,key)).map(key => {
      const entry=pages[key];
      if (entry.inline) {
        const control=systemVolume(state,h,null,entry.span);
        return control;
      }
      if(key==='start-streaming')return button(entry.name,h.startStreaming,{kind:'quick-link',symbol:entry.icon,disabled:!online});
      if(entry.picker)return button(entry.name,()=>quickPicker(pc,state,h,key,entry.name),
        {kind:'quick-link',symbol:entry.icon,disabled:!online});
      const target=entry.dialog ? {type:'button',onclick:key==='virtual-pad'?h.openPad:openGuide} :
        {href:'#'+(entry.category?'actions/'+encodeURIComponent(entry.category):entry.target||key)};
      return node(entry.dialog?'button':'a',{class:'quick-link',...target},
        icon(entry.icon || key),node('span',{},entry.name));
    })));
  const layout=dashboardLayout(pc);
  const identity=JSON.stringify([pc?.id,pc?.device,pc?.endpoint]);
  const root=existing?.dataset.pc===identity ? existing : node('div',{class:'stack dashboard','data-pc':identity});
  const panels=root.querySelector('.dash-panels') || node('div',{class:'dash-panels'});
  // Only replace changed regions. Keep panel DOM, focus and scroll during sync.
  const replaceRegion=(old,next,key)=>{
    if (next && old?.regionKey===key) return;
    if (!next) {old?.remove();return;}
    next.regionKey=key;
    if (!old) {panels.append(next);return;}
    const active=old.contains(document.activeElement)?document.activeElement:null;
    const controls=[...old.querySelectorAll('button,a,input,select,summary')];
    const index=controls.indexOf(active);
    for(const detail of old.querySelectorAll('details[data-group][open]')) {
      const replacement=next.querySelector('[data-group="'+CSS.escape(detail.dataset.group)+'"]');
      if(replacement)replacement.open=true;
    }
    const y=window.scrollY;
    old.replaceWith(next);
    if(index>=0)next.querySelectorAll('button,a,input,select,summary')[index]?.focus({preventScroll:true});
    if(window.scrollY!==y)window.scrollTo(window.scrollX,y);
  };
  const sameShape=(left,right)=>left.nodeName===right.nodeName&&left.childNodes.length===right.childNodes.length&&
    (left.nodeName!=='BUTTON'||left.textContent===right.textContent)&&
    [...left.childNodes].every((child,index)=>sameShape(child,right.childNodes[index]));
  const patchSummary=(left,right)=>{
    if(left.nodeType===Node.TEXT_NODE){
      if(left.nodeValue!==right.nodeValue)left.nodeValue=right.nodeValue;
      return;
    }
    for(const attr of [...left.attributes])if(attr.name!=='open'&&!right.hasAttribute(attr.name))left.removeAttribute(attr.name);
    for(const attr of right.attributes)if(attr.name!=='open'&&left.getAttribute(attr.name)!==attr.value)
      left.setAttribute(attr.name,attr.value);
    [...left.childNodes].forEach((child,index)=>patchSummary(child,right.childNodes[index]));
  };
  const heroKey=JSON.stringify([hero.outerHTML,offlineWake?.mac]);
  const oldHero=root.querySelector('.pc-summary');
  hero.wakeMac=offlineWake?.mac;
  if(oldHero&&oldHero.wakeMac===hero.wakeMac&&sameShape(oldHero,hero)){
    if(oldHero.regionKey!==heroKey)patchSummary(oldHero,hero);
    oldHero.regionKey=heroKey;
  }else if(oldHero)replaceRegion(oldHero,hero,heroKey);
  else {hero.regionKey=heroKey;root.append(hero);}
  const favoritePanel=pinned.length && !layout.hidden.includes('favorites') ?
    card(node('h2', {}, 'Favorites'),favorites(pc,state,h,pinned)) : null;
  if(favoritePanel)favoritePanel.dataset.panel='favorites';
  replaceRegion(panels.querySelector('[data-panel="favorites"]'),favoritePanel,
    JSON.stringify([favoritePanel?.outerHTML,pinned]));
  quick.dataset.panel='quick';
  const visibleQuick=pc&&!layout.hidden.includes('quick')?quick:null;
  replaceRegion(panels.querySelector('[data-panel="quick"]'),visibleQuick,
    JSON.stringify([selected,pages,online,visibleQuick!==null,pc?.scopes,pc?.draft?.displays,pc?.base?.displays]));
  root.liveLayout=layout;
  root.livePC=pc;
  if(!panels.isConnected&&!root.contains(panels)){
    const heading=title('Dashboard');
    if(pc)heading.append(button('',()=>editDashboard(root.livePC,h),{symbol:'edit','aria-label':'Edit Layout',title:'Edit Layout'}));
    root.prepend(heading);
    root.append(panels);
  }
  applyLayout(panels,layout);
  updateMedia(panels,pc,state,h);
  const viewSteam=pc?.scopes.includes('steam-view'), control=pc?.scopes.includes('control');
  const monitoring=((viewSteam||control)&&!layout.hidden.includes('game')||control&&!layout.hidden.includes('status'));
  root.liveOnline=online;
  const monitorKey=JSON.stringify([monitoring,pc?.scopes,layout.hidden,layout.metrics]);
  if(root.monitorKey!==monitorKey){
    root.monitorKey=monitorKey;
    for(const panel of panels.querySelectorAll('[data-panel="status"],[data-panel="game"]'))
      if(!monitoring||layout.hidden.includes(panel.dataset.panel)||!control||(panel.dataset.panel==='game'&&!viewSteam))panel.remove();
    bcmCompanion.monitor(panels,async data=>{
      if(!root.liveOnline)throw Error('Offline');
      return !control&&!data.op?
      {rows:[],downloads:await h.companion(pc,'pc-status',{op:'downloads'})}:h.companion(pc,'pc-status',data);
    },()=>monitoring?(control?root.liveLayout:{hidden:['status'],gameAccess:false}):null,
      ()=>applyLayout(panels,root.liveLayout),false,viewSteam?h.downloads:null,quitActiveGame(pc,h));
  }
  return root;
}

export function licenseActions(pc,state,streaming){
  return ['remote-input','streaming'].filter(id=>permittedSection(id,pc,state,streaming)).map(id=>
    button(id==='streaming'?'Open Streaming':'Open Remote Input',()=>{
      document.getElementById('quick-picker')?.close();
      location.hash='#'+id;
    }));
}

export async function quickPicker(pc,state,h,key,name){
  if(document.getElementById('quick-picker'))return;
  const content=node('div',{class:'stack','aria-live':'polite'},notice('Loading…'));
  const dialog=node('dialog',{id:'quick-picker',class:'card quick-picker-dialog','aria-label':name},
    node('div',{class:'toolbar spread'},node('h2',{},name),button('',()=>dialog.close(),{symbol:'close','aria-label':'Close',title:'Close'})),
    content);
  showDialog(dialog);
  try {
    if(key==='file-transfer'){
      if(!permittedSection(key,pc,state,false)){dialog.close();return;}
      content.removeAttribute('aria-live');
      content.replaceChildren(filePanels(pc,state,h,node,true));
      return;
    }
    if(key==='steam-control'||key==='app-launcher'){
      const fit=()=>{
        const viewport=window.visualViewport;
        dialog.style.setProperty('--picker-top',(viewport?.offsetTop||0)+'px');
        dialog.style.setProperty('--picker-height',(viewport?.height||innerHeight)+'px');
      };
      const life=new AbortController();
      window.addEventListener('resize',fit,{signal:life.signal});
      for(const event of ['resize','scroll'])window.visualViewport?.addEventListener(event,fit,{signal:life.signal});
      dialog.addEventListener('close',()=>life.abort(),{once:true});
      fit();
    }
    if(key==='steam-control'&&pc.scopes.includes('steam-view')){
      content.removeAttribute('aria-live');
      content.classList.add('tool-host');
      bcmCompanion.steamPage(content,data=>h.companion(pc,'pc-status',data),
        pc.scopes.includes('automation')?data=>h.companion(pc,'automation',data):null,quitActiveGame(pc,h),false,'Library',licenseActions(pc,state,h.streaming));
      return;
    }
    if(key==='app-launcher'){
      if(!globalThis.bcmCompanion?.actions||!h.companion||!pc?.scopes?.includes('automation')){
        content.replaceChildren(notice('App Launcher is unavailable on this connection.'));
        return;
      }
      content.replaceChildren();
      content.removeAttribute('aria-live');
      const loading=globalThis.bcmCompanion.actions(content,data=>h.companion(pc,'automation',data),'launch',false,true);
      const tools=content.querySelector('.automation-toolbar');
      tools.remove();
      await loading;
      return;
    }
    if(key==='sleep-timer'){
      if(h.refreshSleepTimer)state=await h.refreshSleepTimer(true)||state;
      if(!dialog.isConnected)return;
      content.replaceChildren(sleepTimerCard(state,h));
      if(state.timerStale||state.connection!=='Online')content.prepend(notice('Last known timer status. Reconnect to verify.'));
      return;
    }
    if(key==='display-profile'){
      const data=await h.displayInventory(pc);
      if(!dialog.isConnected)return;
      const profiles=data.sessionMode==='game'?[]:Object.keys(pc.draft?.displays||{}).filter(name=>canApplyDisplay(pc,state,name));
      const displays=(data.connected||[]).filter(display=>data.canSelect&&display.output);
      const choice=node('select',{'aria-label':name},node('option',{value:''},data.sessionMode==='game'?'Default for next Game Mode start':'Choose a display or profile'));
      if(profiles.length)choice.append(node('optgroup',{label:'Display Profiles'},profiles.map(profile=>node('option',{value:'profile:'+profile},profile))));
      if(displays.length)choice.append(node('optgroup',{label:'Individual Displays'},displays.map(display=>
        node('option',{value:'display:'+display.id},[display.label||display.name,display.label&&display.name,display.mode,display.enabled?'Active':'Inactive'].filter(Boolean).join(' · ')))));
      if(!profiles.length&&!displays.length){content.replaceChildren(notice(data.message||'No selectable displays or saved profiles.'));return;}
      const apply=button(data.sessionMode==='game'?'Save default':'Apply',async ()=>{
        const value=choice.value;
        if(!value)return;
        const promptText=data.sessionMode==='game'
          ? 'Set this display as the default Game Mode output? It will take effect the next time Game Mode starts.'
          : 'Use only this physical display? Other physical displays will be disabled.';
        if(value.startsWith('display:')&&!await bcmCompanion.ask(promptText))return;
        apply.disabled=true;
        try{
          const ok=await (value.startsWith('profile:')?h.apply(value.slice(8),pc.id):h.selectDisplay(value.slice(8),pc.id));
          if(ok)dialog.close();
          else if(!dialog.querySelector('[data-operation-error]'))bcmCompanion.result(content,'Could not apply the selection. Check the connection and try again.',true);
        }finally{apply.disabled=!choice.value;}
      },{kind:'primary',disabled:true});
      choice.onchange=()=>apply.disabled=!choice.value;
      content.replaceChildren(choice,apply);
      bcmCompanion.enhanceSelects?.(content);
      if(data.message)content.append(notice(data.message));
      return;
    }
    if(key==='remote-mic'){
      content.removeAttribute('aria-live');
      const header=dialog.querySelector('.toolbar.spread');
      if(header){
        header.className='mic-picker-head';
        const closeBtn=header.querySelector('button');
        if(closeBtn){
          closeBtn.textContent='×';
          closeBtn.className='btn mic-picker-close';
          closeBtn.setAttribute('aria-label','Close');
          closeBtn.title='Close';
        }
      }
      const status=node('p',{class:'mic-picker-state stopped',role:'status'});
      const meter=node('div',{class:'mic-meter',role:'meter','aria-label':'Microphone level','aria-valuemin':'0','aria-valuemax':'100','aria-valuenow':'0'});
      const bar=node('div',{class:'mic-meter-bar'});
      meter.append(bar);
      const toggle=button('Start',async()=>{
        if(remoteMic.isActive()&&remoteMic.pc?.id===pc.id)remoteMic.stop();
        else await remoteMic.start(pc,'standalone');
      },{kind:'primary',symbol:'mic'});
      const mute=button('Mute',()=>remoteMic.toggleMute(),{symbol:'mic-off'});
      const errorBox=notice('');
      errorBox.hidden=true;
      const hint=node('p',{class:'mic-picker-note'},'Uses your device’s automatic microphone. Background and lock-screen capture depend on your browser.');
      let previous;
      const render=snap=>{
        const mine=snap.pcId===pc.id||!snap.pcId;
        const active=mine&&snap.active;
        const pct=Math.round((active&&!snap.muted?snap.level:0)*100);
        bar.style.width=pct+'%';
        meter.setAttribute('aria-valuenow',String(pct));
        const key=[mine,snap.state,snap.muted,snap.inputSelected,snap.error].join(':');
        if(previous===key)return;
        previous=key;
        const isError=mine&&snap.state==='error';
        const tone=isError?'error':
          (mine&&(snap.state==='connecting'||snap.state==='reconnecting'))?'connecting':
          active?(snap.muted?'muted':'active'):'stopped';
        const label=mine&&snap.state==='connecting'?'Connecting…':
          mine&&snap.state==='reconnecting'?'Reconnecting…':
          active?(snap.muted?'Muted':'Microphone active'):
          isError?'Microphone unavailable':'Microphone inactive';
        status.className='mic-picker-state '+tone;
        status.replaceChildren(icon(active&&!snap.muted?'mic':'mic-off'),node('span',{},label));
        toggle.textContent=active?'Stop':'Start';
        toggle.className='btn '+(active?'danger':'primary');
        toggle.prepend(icon(active?'stop':'mic'));
        mute.hidden=!active;
        mute.disabled=!active||snap.state==='connecting';
        mute.replaceChildren(icon(snap.muted?'mic':'mic-off'),node('span',{},snap.muted?'Unmute':'Mute'));
        meter.hidden=!active;
        errorBox.textContent=isError?snap.error:active&&snap.state==='active'&&!snap.inputSelected?
          'Select BC Remote Mic in the PC audio settings.':'';
        errorBox.hidden=!errorBox.textContent;
      };
      const unsubscribe=remoteMic.subscribe(render);
      dialog.addEventListener('close',unsubscribe,{once:true});
      render(remoteMic.snapshot());
      content.replaceChildren(status,meter,errorBox,row(toggle,mute),hint);
      return;
    }
    const data=await h.audioInventory(pc);
    if(!dialog.isConnected)return;
    if(key==='audio-output'){
      if(!data.selection)throw Error('Update the PC to use Select Audio.');
      content.replaceChildren(bcmCompanion.deviceForm(data.selection,async params=>{
        await h.selectAudio(params,pc.id);
        dialog.close();
      },async()=> (await h.audioInventory(pc)).selection));
      return;
    }
  }catch(error){content.replaceChildren(notice(error.message||'Could not load choices.'));}
}

function mediaTime(seconds) {
  const total=Math.floor(seconds);
  return Math.floor(total/60)+':'+String(total%60).padStart(2,'0');
}

async function thumbnail(source, image) {
  let blob;
  if (source.startsWith('data:')) {
    if(!/^data:image\/(png|jpeg|webp);base64,/.test(source)||source.length>700000)return;
    const [header,data]=source.split(',');
    blob=new Blob([Uint8Array.from(atob(data),c=>c.charCodeAt(0))],{type:header.slice(5,-7)});
  } else {
    // The host accepts only identifier-only artwork paths. Do not follow redirects or send credentials.
    const response=await fetch(source,{credentials:'omit',referrerPolicy:'no-referrer',redirect:'error',
      signal:AbortSignal.timeout(5000)});
    const size=Number(response.headers.get('Content-Length'));
    if (!response.ok || !(size>0 && size<=512000) || !/^image\/(png|jpeg|webp)$/.test(response.headers.get('Content-Type'))) {
      await response.body?.cancel();
      return;
    }
    blob=await response.blob();
  }
  if (!image.isConnected || blob.size>512000) return;
  const url=URL.createObjectURL(blob);
  image.onload=()=>{URL.revokeObjectURL(url);image.hidden=false;};
  image.onerror=()=>URL.revokeObjectURL(url);
  image.src=url;
}

function paintVolume(control,output,preview=false) {
  if (!preview) control.output=output;
  if (!output) delete control.dataset.adjusting;
  const available=Number.isFinite(output?.volume);
  control.hidden=!available&&!control.dataset.span;
  const muted=control.querySelector('button');
  muted.disabled=control.querySelector('input').disabled=!available;
  if(!available){
    control.firstChild.textContent='System volume · Unavailable';
    muted.textContent='Mute';
    muted.removeAttribute('aria-pressed');
    control.querySelector('input').value=0;
    return;
  }
  const percent=Math.round(output.volume*100);
  const slider=control.querySelector('input');
  if (!preview) slider.max=Math.max(100,percent);
  if (+slider.value!==percent) slider.value=percent;
  control.firstChild.textContent='System volume · '+percent+'%'+(output.muted?' · Muted':'');
  const mute=control.querySelector('button');
  mute.textContent=output.muted?'Unmute':'Mute';
  mute.setAttribute('aria-pressed',String(Boolean(output.muted)));
  mute.setAttribute('aria-label','Mute system audio');
}

export function refreshVolume(root,output) {
  const editing=output && root.querySelector('.system-volume[data-adjusting]');
  for (const control of root.querySelectorAll('.system-volume')) {
    if (editing) control.output=output;
    else paintVolume(control,output);
  }
}

function systemVolume(state,h,player,span) {
  const slider=input('',{type:'range',min:0,max:100,'aria-label':'System volume'});
  const send=(action,value)=>h.media({...player,action,value});
  const control=node(player?'details':'div',{class:'system-volume','data-group':player?'app-volume':null},
    node(player?'summary':'strong'),row(slider,button('',()=>send('SystemMute'))));
  const root=()=>control.closest('main') || control.parentElement;
  slider.onpointerdown=()=>{control.dataset.adjusting='';};
  slider.oninput=()=>{
    control.dataset.adjusting='';
    const output={...control.output,volume:+slider.value/100};
    for (const el of root().querySelectorAll('.system-volume')) paintVolume(el,output,true);
  };
  slider.onchange=()=>{
    delete control.dataset.adjusting;
    send('SystemVolume',+slider.value/100);
  };
  slider.onpointerup=()=>requestAnimationFrame(()=>{
    if (control.isConnected && control.hasAttribute('data-adjusting') && !slider.matches(':active'))
      slider.onpointercancel();
  });
  slider.onpointercancel=slider.onblur=()=>{
    if (control.hasAttribute('data-adjusting')) {
      delete control.dataset.adjusting;
      refreshVolume(root(),control.output);
    }
  };
  if(span)control.dataset.span=span;
  paintVolume(control,state.connection==='Online' && state.media?.systemVolume);
  return control;
}

export function updateMedia(panels,pc,state,h) {
  if (!panels) return;
  const previous=panels.querySelector('.now-playing');
  const layout=dashboardLayout(pc);
  const players=state.connection==='Online' && pc?.scopes.includes('control') &&
    !layout.hidden.includes('media') && state.nowPlaying && state.media?.players || [];
  const selected=players.find(p=>p.id===state.mediaChoice);
  const player=selected || players[0];
  if (!player) {previous?.remove();return;}
  const {id,token,app,title,artist,status,art,actions,duration,position,rate,volume}=player;
  if (previous?.dataset.adjusting===id || panels.querySelector('.system-volume[data-adjusting]')) return;
  const picker=previous?.querySelector('select');
  // Leave the native popup and its options alone until the user finishes choosing.
  if (picker && document.activeElement===picker) return;
  const received=state.media.received;
  const volumePinned=!!panels.querySelector('[data-panel=quick] .system-volume');
  const mediaKey=JSON.stringify([volumePinned,player,players.map(p=>[p.id,p.app,p.title]),state.mediaChoice,received,state.media.output]);
  if(previous?.renderKey===mediaKey){applyLayout(panels,layout);return;}
  const send=(action,value)=>h.media({id,token,action,value});
  const focus=previous?.contains(document.activeElement) && document.activeElement;
  const open=!!previous?.querySelector('details[open]');
  const existing=art && previous?.artSource===art && previous.querySelector('img');
  const panel=previous || card();
  panel.artSource=art;
  panel.renderKey=mediaKey;
  panel.classList.add('now-playing');
  panel.dataset.panel='media';
  const heading=node('div',{class:'toolbar spread'},node('h2',{},'Media Controls'),node('span',{class:'small'},status));
  if (picker && players.length>1) {
    panel.firstElementChild.replaceWith(heading);
    while (picker.nextSibling) picker.nextSibling.remove();
  } else panel.replaceChildren(heading);
  if (players.length>1) {
    const choices=[['','Automatic'],...players.map(p=>[p.id,[p.app,p.title].filter(Boolean).join(' · ')])];
    const menu=picker || select([], '',{'aria-label':'Media player','data-native-select':'1'});
    if (!equal(menu.choices,choices)) {
      menu.choices=choices;
      menu.replaceChildren(...choices.map(([value,label])=>node('option',{value},label)));
    }
    menu.value=selected?.id || '';
    menu.onchange=()=>{
      const value=menu.value;
      menu.blur();
      h.choosePlayer(value);
    };
    if (!picker) panel.append(menu);
  }
  const info=node('div',{class:'media-info'},node('div',{},node('strong',{},title || app),
    node('div',{class:'small muted'},[artist,title && app].filter(Boolean).join(' · '))));
  if (art) {
    const img=existing || node('img',{hidden:'',alt:'',width:52,height:52});
    info.prepend(img);
    if (!existing) queueMicrotask(()=>thumbnail(art,img).catch(()=>{}));
  }
  panel.append(info);
  const controls=row();
  for (const action of ['Previous','Play','Pause','Next']) {
    if (!actions.includes(action)) continue;
    const main=['Play','Pause'].includes(action);
    const control=button('',()=>send(action),{kind:main?'primary':'',symbol:action,title:action});
    control.setAttribute('aria-label',action);
    controls.append(control);
  }
  if (controls.childElementCount) panel.append(controls);
  if (duration) {
    const time=node('span',{class:'small'});
    const seek=actions.includes('Seek');
    const bar=seek?input(position,{type:'range',min:0,max:duration,step:'any','aria-label':'Playback position'}):
      node('progress',{max:duration,'aria-label':'Playback progress'});
    let dragging=false;
    const show=t=>{time.textContent=mediaTime(t)+' / '+mediaTime(duration);};
    bar.oninput=()=>{dragging=true;show(+bar.value);};
    bar.onchange=()=>{dragging=false;send('Seek',+bar.value);};
    bar.onpointercancel=()=>{dragging=false;};
    const tick=()=>{
      const seconds=(performance.now()-received)/1000;
      const t=Math.min(duration,position+(status==='Playing'?seconds*rate:0));
      if (!dragging) {bar.value=t;show(t);}
      if (status==='Playing' && t<duration) setTimeout(()=>{if(bar.isConnected && !document.hidden) tick();},1000);
    };
    tick();
    panel.append(node('div',{class:'media-progress'},bar,time));
  }
  if (!actions.includes('Volume')&&!volumePinned) {
    const control=systemVolume(state,h,{id,token});
    control.open=open;
    panel.append(control);
  } else if (actions.includes('Volume')&&Number.isFinite(volume)) {
    const output=player;
    const name='Application volume';
    const percent=Math.round(output.volume*100);
    const muted=volume===0;
    const slider=input(percent,{type:'range',min:0,max:Math.max(100,Math.round((output.volumeMax || output.volume)*100)),
      'aria-label':name});
    slider.value=percent;
    const label=node('summary',{},name+' · '+percent+'%'+(muted?' · Muted':''));
    slider.onpointerdown=()=>{panel.dataset.adjusting=id;};
    slider.oninput=()=>{panel.dataset.adjusting=id;label.textContent=name+' · '+slider.value+'%';};
    const release=()=>{delete panel.dataset.adjusting;};
    slider.onpointercancel=slider.onpointerup=slider.onblur=release;
    slider.onchange=()=>{release();send('Volume',+slider.value/100);};
    const mute=button(muted?'Unmute':'Mute',()=>send('Volume',muted?state.restoreVolume?.get(id) || .5:0));
    panel.append(node('details',{'data-group':'app-volume',open},
      label,row(slider,mute)));
  }
  if (!previous) panels.append(panel);
  applyLayout(panels,layout);
  if (focus) {
    const key=focus.getAttribute('aria-label');
    const target=key ? [...panel.querySelectorAll('[aria-label]')].find(el=>el.getAttribute('aria-label')===key) :
      panel.querySelector(focus.matches('summary')?'summary':'details button');
    (target || panel.querySelector('.primary'))?.focus({preventScroll:true});
  }
}
