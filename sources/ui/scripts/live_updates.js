const livePending=new Set(), deferredEditors=new Set();
let liveTimer, liveWatch, liveCursor='', liveRunning=false;
let liveTransferTimer, liveTransferRunning=false, liveTransferPending=false;
const catalogKeys=['actions','automations.json','action-aliases.json','ssh-aliases.json','custom-actions.json','components.json','component-state.json'];
const transferKeys=['*','heartbeat','file-transfer-changes.json','file-transfer-progress.json',
 'components.json','component-state.json','remote-devices.json'];
function editorIdle(view){
 return currentTab===view&&!changedSections.has(view)&&
  !document.activeElement?.closest('#'+view+' input,#'+view+' select,#'+view+' textarea');
}
function queueLiveTransfers(){
 liveTransferPending=true;
 if(document.hidden||liveTransferTimer!==undefined||liveTransferRunning)return;
 liveTransferTimer=setTimeout(async()=>{
  liveTransferTimer=undefined;
  if(document.hidden)return;
  liveTransferPending=false;
  if(!installedModules.fileTransfer||!['clipboard','overview'].includes(currentTab))return;
  liveTransferRunning=true;
  try{await run(()=>refreshTransfers(true));}
  finally{
   liveTransferRunning=false;
   if(liveTransferPending)queueLiveTransfers();
  }
 },180);
}
function queueLive(keys){
 if(document.documentElement.dataset.mode==='mini')return;
 // File activity must stay responsive while unrelated host checks are pending.
 if(keys.some(key=>transferKeys.includes(key)))queueLiveTransfers();
 keys.forEach(key=>livePending.add(key));
 if(document.hidden||liveTimer!==undefined||liveRunning)return;
 liveTimer=setTimeout(()=>{liveTimer=undefined;void flushLive();},180);
}
async function refreshPairedDevices(){
 const result=await api('/api/manager/devices');
 if(!Array.isArray(result.devices))return;
 lastPairedDevices=result.devices;
 setBadge($('dashboardDeviceBadge'),result.devices.length?String(result.devices.length):'None',result.devices.length?'primary':'neutral');
 const view=$('dashboardDevices'),key=JSON.stringify(result.devices);
 if(view.dataset.key!==key){
  view.dataset.key=key;
  view.replaceChildren(...result.devices.map(device=>{
   const line=document.createElement('p');
   const name=document.createElement('strong');
   const detail=document.createElement('small');
   name.textContent=device.name;
   detail.textContent=' · '+(device.realm==='http'?'Local HTTP':'HTTPS')+
    (device.scopes.includes('file-transfer')?' · File Transfer':'');
   line.append(name,detail);
   return line;
  }));
  if(!result.devices.length)view.textContent='No paired devices.';
 }
 if(lastDashboardRemote)lastDashboardRemote.devices=result.devices;
 renderGuidedReminder();
 if(!remoteConnection||!onRemotePage())return;
 remoteConnection.devices=result.devices;
 remoteConnection.fileTransfer=result.fileTransfer;
 $('remoteFileScope').hidden=!result.fileTransfer;
 renderPairedDevices(result.devices,remoteConnection.streaming);
 renderRemoteStreaming();
 renderGuidedSetup();
}
function loadLiveEditor(section,loader){
 if(!editorIdle(section)){deferredEditors.add(section);return;}
 deferredEditors.delete(section);
 return loader(true);
}
async function flushLive(){
 if(liveRunning||document.hidden||!livePending.size||document.documentElement.dataset.mode==='mini')return;
 liveRunning=true;
 const events=new Set(livePending);
 livePending.clear();
 const all=events.has('*'),heartbeat=events.has('heartbeat');
 const has=(...keys)=>all||keys.some(key=>events.has(key));
 const page=currentTab,tasks=[];
 const services=has('services','version','components.json','component-state.json','remote-paused.json')||heartbeat;
 const catalog=has(...catalogKeys);
 const connections=has('remote-settings.json','remote-stream-layout.json','hardware','services')||heartbeat;
 if(has('components.json','component-state.json','version','actions','custom-actions.json')||
    (services&&(['overview','install','diagnostics','manager-settings'].includes(page)||lastState?.reboot?.required))||
    has('remote-settings.json','remote-paused.json'))tasks.push(loadState());
 const remotePage=onRemotePage()||((page==='overview'||page==='diagnostics')&&installedModules['bcm-remote']);
 if(remotePage&&connections)tasks.push(refreshConnectionStatus());
 if((onRemotePage()||page==='overview'&&installedModules['bcm-remote'])&&(has('remote-devices.json','components.json')||heartbeat))
  tasks.push(refreshPairedDevices());
 if(has('manager-ui.json'))tasks.push(loadManagerPreferences());
 if(page==='screens'||page==='screens-profiles'){
  if(has('displays.json')||deferredEditors.has('screens-profiles')||deferredEditors.has('screens')){
   tasks.push(loadLiveEditor('screens-profiles',loadScreens));
  }else if(has('hardware')||heartbeat){
   tasks.push(loadDetected(false).then(()=>{if(screens&&screenEditorIdle())layoutPreview();}).catch(()=>null));
   if(screenEditorIdle())tasks.push(loadDetectedAudio());
  }
 }
 if((onRemotePage()||page==='manager-settings'&&!installedModules['bcm-remote'])&&
    (has('hardware','wake-on-lan.json','wake-on-lan-observed.json')||heartbeat))
  tasks.push(refreshLanWake());
 if(pageOfTab(page)==='controllers'){
  const activePanel=page==='controller-devices'?$('controller-devices'):page==='controller-wake'?$('controller-wake'):null;
  const editing=Boolean(activePanel?.contains(document.activeElement));
  if(!editing&&(page==='controller-devices'||page==='controller-wake')&&
   (has('controller-hardware','wake-bluetooth.json','controller-wake-devices.json','wake-session-switch.json')||heartbeat))
   tasks.push(loadWakeDevices());
  if(has('controller-hardware','wake-bluetooth.json','controller-wake-devices.json')||heartbeat)
   tasks.push(loadState());
 }
 if(page==='controller-mappings'&&installedModules.controllers&&(catalog||has('steam.json','generic.json','preferences.json')||deferredEditors.has(page)))
  tasks.push(loadLiveEditor(page,loadController));
 if(page==='keyboard'&&(catalog||has('hotkeys.json','displays.json')||deferredEditors.has(page)))
  tasks.push(loadLiveEditor(page,loadKeyboard));
 if(page==='aliases'&&(catalog||deferredEditors.has(page)))tasks.push(loadLiveEditor(page,loadAliases));
 if(page==='controller-wake'&&catalog)$('wakeAutomationsHost').refreshCatalog?.();
 if(page==='automation'&&catalog)$('automationTools').refreshCatalog?.();
 if(page==='custom'&&(catalog||deferredEditors.has(page)))tasks.push(loadLiveEditor(page,loadCustomActions));
 if(page==='reference'&&(catalog||has('steam.json','generic.json','hotkeys.json')))tasks.push(loadReference());
 if(page==='steam'&&(catalog||has('action-favorites.json')||deferredEditors.has(page)))
  tasks.push(catalog?loadLiveEditor(page,loadActionsTest):refreshActionFavorites());
 if(has('sleep-timer.json')&&sleepTimerAvailable&&page==='steam')
  tasks.push(refreshSleepTimer());
 await Promise.allSettled(tasks);
 liveRunning=false;
 if(livePending.size)queueLive([]);
}
function watchLocalChanges(){
 if(document.hidden||liveWatch||document.documentElement.dataset.mode==='mini')return;
 const watch=new AbortController();
 liveWatch=watch;
 void (async()=>{
  while(!watch.signal.aborted){
   try{
    const reply=await api('/api/manager/changes'+(liveCursor?'?since='+encodeURIComponent(liveCursor):''),
     undefined,false,watch.signal);
    if(watch.signal.aborted)break;
    if(!reply.cursor||!Array.isArray(reply.keys))throw Error('Change notifications unavailable');
    liveCursor=reply.cursor;
    queueLive(reply.keys.length?reply.keys:['heartbeat']);
   }catch(error){
    if(watch.signal.aborted)break;
    queueLive(['*']);
    await new Promise(resolve=>setTimeout(resolve,30000));
   }
  }
 })().finally(()=>{
  if(liveWatch===watch)liveWatch=null;
  if(!document.hidden)watchLocalChanges();
 });
}
document.addEventListener('visibilitychange',()=>{
 if(document.hidden){
  liveWatch?.abort();
  liveWatch=null;
  clearTimeout(liveTimer);
  liveTimer=undefined;
  clearTimeout(liveTransferTimer);
  liveTransferTimer=undefined;
 }else{
  queueLive(['*']);
  watchLocalChanges();
 }
});
window.addEventListener('focus',()=>queueLive(['heartbeat']));
document.addEventListener('focusout',()=>{
 if(deferredEditors.has(currentTab))queueLive(['retry-editor']);
});

function managerClosedNotice(){
 const notice=document.createElement('main');
 notice.className='manager-closed';
 notice.textContent='Manager closed. You can close this window.';
 return notice;
}
$('quit').onclick=()=>run(async()=>{
 if(!await bcmCompanion.ask('Close Manager?'))return;
 await api('/api/stop',{});
 document.body.replaceChildren(managerClosedNotice());
 try{window.close()}catch(_){}
});
document.querySelectorAll('#sleepTimerButtons [data-sleep-timer]').forEach(button=>button.onclick=()=>{
 const mins=Number(button.dataset.sleepTimer);
 const input=$('sleepTimerMinutes');
 if(input)input.value=String(mins);
 syncSleepTimerPresetUI(mins);
});
$('sleepTimerMinutes')?.addEventListener('input',event=>syncSleepTimerPresetUI(event.target.value));
syncSleepTimerPresetUI($('sleepTimerMinutes')?.value||30);
$('sleepTimerStart')?.addEventListener('click',()=>run(async()=>{
 const input=$('sleepTimerMinutes');
 if(input&&!input.reportValidity())return;
 const minutes=input?input.valueAsNumber:30;
 if(!Number.isInteger(minutes)||minutes<1||minutes>1440)throw Error('Choose 1 to 1440 whole minutes.');
 const result=await api('/api/sleep-timer',{minutes,action:$('sleepTimerAction').value});
 renderSleepTimer(result);notify('Power Timer set.');
}));
$('sleepTimerCancel').onclick=()=>run(async()=>{
 try{renderSleepTimer(await api('/api/sleep-timer',{cancel:true}));}
 catch(error){renderSleepTimer({unknown:true});throw error;}
 notify('Power Timer cancelled.');
});
setInterval(()=>{
 if(document.documentElement.dataset.mode==='mini'||currentTab!=='steam'||document.hidden||!sleepTimerAvailable)return;
 run(refreshSleepTimer);
},30000);
$('guideToggle').onclick=()=>{
 const panel=$('guideIndexPanel');panel.hidden=!panel.hidden;
 $('guideToggle').setAttribute('aria-expanded',String(!panel.hidden));
};
applyDetailsState(document);
renderNavigationShell();
applyNavigationState('overview','overview');
updateContextGuide('overview','overview');
run(async()=>{
 if(new URLSearchParams(location.search).get('mode')==='mini'){
  return;
 }
 await Promise.all([loadManagerPreferences(),loadState()]).catch(()=>{});
 const state=JSON.parse(lastManagerState||'{}');
 const initialRoute=routeFromLocationHash();
 if(initialRoute&&routeAvailable(initialRoute.page,initialRoute.tab)){
  tab(initialRoute.tab);
 }else if(state.installed&&!state.installed.core&&!state.installed.controllers){
  tab('install');
 }else if(!initialRoute&&state.httpsSetupPending&&routeAvailable('bcm-remote','remote-connections')){
  tab('remote-connections');
 }else if(!initialRoute){
  tab('overview');
 }
 if(currentTab==='steam')run(refreshSleepTimer);
 queueLive(['*']);
 watchLocalChanges();
 void loadReleaseCheck();
 setInterval(()=>void loadReleaseCheck(true),6*60*60*1000);
});
void watchManagerUpdate();
