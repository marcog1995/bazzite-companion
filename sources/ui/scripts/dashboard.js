let lastBatteries=[],lastWakePayload=null;
function batteryStatusText(row){
 return row&&typeof row.status==='string'&&row.status&&row.status!=='Unknown'?row.status:'';
}
function batteryLevelText(row){
 return row&&Number.isInteger(row.capacity)&&row.capacity>=0&&row.capacity<=100?row.capacity+'%':'Battery level unavailable';
}
const isLowBattery=bcmCompanion.isLowBattery;
function unassociatedBatteryRows(devices){
 const list=Array.isArray(devices)?devices:[];
 return lastBatteries.filter(row=>{
  if(Object.prototype.hasOwnProperty.call(row,'deviceId'))return !row.deviceId;
  const names=[row.name,row.model].filter(Boolean).map(item=>String(item).toLowerCase());
  if(!names.length)return false;
  return list.filter(device=>device.classification==='Controller'&&
   deviceNamesForMatch(device).some(name=>names.includes(name))).length!==1;
 });
}
function renderUnassociatedBatteries(devices){
 const panel=$('controllerBatteryPanel'),list=$('controllerBatteries');
 if(!panel||!list)return;
 const unassociated=unassociatedBatteryRows(devices);
 panel.hidden=!unassociated.length;
 if(!unassociated.length){list.replaceChildren();return;}
 list.replaceChildren(...unassociated.map(row=>{
  const chip=document.createElement('span');
  const low=isLowBattery(row);
  chip.className='chip'+(row.status==='Charging'||row.status==='Full'?' success':low?' warning':'');
  chip.dataset.unassociatedBattery='1';
  const name=row.deviceName||row.model||row.name||'Controller';
  const status=batteryStatusText(row);
  chip.textContent=name+' · '+batteryLevelText(row)+(status?' · '+status:'')+(low?' · Low battery':'');
  return chip;
 }));
}
function renderControllerBatteries(rows){
 lastBatteries=Array.isArray(rows)?rows.filter(row=>row&&(typeof row.name==='string'||typeof row.model==='string')):[];
 if(lastWakePayload)renderDetectedDevices(lastWakePayload);
 else renderUnassociatedBatteries([]);
}
let sleepTimer={active:false,deadline:null,minutes:null,origin:'manual',ownerLabel:null};
let sleepTimerTick=null,sleepTimerExpiryAsked=null;
function sleepTimerLabel(status){
 if(status?.unknown)return 'Timer status unknown. Retry cancellation.';
 if(!status||!status.active||typeof status.deadline!=='number')return 'No timer set.';
 const remaining=Math.max(0,status.deadline*1000-Date.now());
 if(!remaining)return 'Due now';
 const seconds=Math.ceil(remaining/1000);
 const countdown=seconds>=3600?bcmCompanion.duration(Math.ceil(seconds/60)):Math.floor(seconds/60)+':'+String(seconds%60).padStart(2,'0');
 const at=new Date(status.deadline*1000).toLocaleTimeString([], {hour:'2-digit',minute:'2-digit'});
 return (status.action==='shutdown'?'Shuts down in ':'Suspends in ')+countdown+' (at '+at+')';
}
function syncSleepTimerPresetUI(value){
 const mins=Number(value);
 document.querySelectorAll('#sleepTimerButtons [data-sleep-timer]').forEach(btn=>{
  const match=Number.isInteger(mins)&&Number(btn.dataset.sleepTimer)===mins;
  btn.setAttribute('aria-pressed',String(match));
  btn.classList.toggle('primary',match);
 });
}
function updateSleepTimerTick(){
 const active=Boolean(sleepTimer?.active&&typeof sleepTimer.deadline==='number');
 const visible=active&&!document.hidden&&document.documentElement.dataset.mode!=='mini'&&currentTab==='steam';
 if(!visible){if(sleepTimerTick){clearInterval(sleepTimerTick);sleepTimerTick=null;}return;}
 if(sleepTimerTick)return;
 sleepTimerTick=setInterval(()=>{
  if(document.hidden||!sleepTimer?.active||typeof sleepTimer.deadline!=='number'){updateSleepTimerTick();return;}
  if($('sleepTimerStatus'))$('sleepTimerStatus').textContent=sleepTimerLabel(sleepTimer);
  if(sleepTimer.deadline*1000<=Date.now()&&sleepTimerExpiryAsked!==sleepTimer.deadline){
   sleepTimerExpiryAsked=sleepTimer.deadline;
   void run(refreshSleepTimer);
  }
 },1000);
}
function renderSleepTimer(status){
 const active=Boolean(status&&status.active&&typeof status.deadline==='number');
 sleepTimer=status?.unknown?status:active?{active:true,action:status.action||'suspend',deadline:status.deadline,minutes:status.minutes??null,origin:status.origin==='automation'?'automation':'manual',ownerLabel:status.ownerLabel||null}:{active:false,deadline:null,minutes:null,origin:'manual',ownerLabel:null};
 if(!active)sleepTimerExpiryAsked=null;
 if(!$('sleepTimerStatus'))return;
 $('sleepTimerStatus').textContent=sleepTimerLabel(sleepTimer);
 const stateChip=$('sleepTimerState');
 if(stateChip){
  stateChip.textContent=status?.unknown?'Unknown':active?'Active':'Off';
  stateChip.className='chip '+(status?.unknown?'warning':active?'success':'neutral');
 }
 const originBadge=$('sleepTimerOrigin');
 if(originBadge){
  const isAuto=active&&sleepTimer.origin==='automation';
  originBadge.hidden=!isAuto;
  originBadge.textContent=isAuto?(sleepTimer.ownerLabel?'Automation · '+sleepTimer.ownerLabel:'Automation'):'';
 }
 $('sleepTimerCancel').disabled=!active&&!status?.unknown;
 $('sleepTimerActiveBox')?.classList.toggle('is-active',active||Boolean(status?.unknown));
 updateSleepTimerTick();
}
async function refreshSleepTimer(){
 if(!sleepTimerAvailable){renderSleepTimer(null);return;}
 renderSleepTimer(await api('/api/sleep-timer'));
}
function sessionLabel(value){
 return {'Plasma: 1 | Game Mode: 0':'Desktop Mode','Plasma: 0 | Game Mode: 1':'Game Mode'}[value]||'';
}
function currentSessionAction(entry,value){
 const mode=sessionLabel(value);
 return mode&&entry?.component==='session'&&entry.command?.endsWith('/session-switch '+(mode==='Game Mode'?'game':'plasma'));
}
let lastManagerState;
let lastState=null;
let lastDashboardRemote=null;
let lastPairedDevices=[];
let diagnosticHostChecks=null;
let rebootCollapsed=false;
const DEPENDENCY_STATE_LABELS={
 installed:'Installed',
 'pending-install':'Pending installation — reboot required',
 'pending-removal':'Pending removal — reboot required',
 'configuration-required':'Configuration required',
 disabled:'Disabled',
 missing:'Missing',
 failed:'Failed',
 'not-required':'Not required',
};
function dependencyStateKey(entry){
 if(!entry)return 'missing';
 if(entry.state&&Object.hasOwn(DEPENDENCY_STATE_LABELS,entry.state))return entry.state;
 const status=entry.status||'';
 if(status==='installed'||status==='optional-available')return 'installed';
 if(Object.hasOwn(DEPENDENCY_STATE_LABELS,status))return status;
 return status==='not-required'?'not-required':'missing';
}
function dependencyStateLabel(entry){
 return DEPENDENCY_STATE_LABELS[dependencyStateKey(entry)]||DEPENDENCY_STATE_LABELS.missing;
}
function renderRebootBanner(s){
 const banner=$('rebootBanner');
 if(!banner)return;
 const r=s?.reboot||{};
 if(!r.required){banner.hidden=true;rebootCollapsed=false;return;}
 banner.hidden=false;
 banner.dataset.required='true';
 const parts=[r.summary||'Restart Bazzite to finish pending changes.'];
 if(Array.isArray(r.pendingInstall)&&r.pendingInstall.length)parts.push('Installing: '+r.pendingInstall.join(', ')+'.');
 if(Array.isArray(r.pendingRemoval)&&r.pendingRemoval.length)parts.push('Removing: '+r.pendingRemoval.join(', ')+'.');
 if(Array.isArray(r.affectedComponents)&&r.affectedComponents.length)parts.push('Affected: '+r.affectedComponents.join(', ')+'.');
 $('rebootBannerText').textContent=parts.join(' ');
 const available=Array.isArray(r.availableNow)?r.availableNow:[];
 $('rebootBannerAvailable').textContent=available.length?'Active now: '+available.join(', ')+'.':'';
 const body=banner.querySelector('.reboot-banner-body');
 const reminder=$('rebootReminder');
 if(body)body.hidden=rebootCollapsed;
 if(reminder)reminder.hidden=!rebootCollapsed;
}
function renderCleanupRecovery(s){
 const panel=$('cleanupRecoveryPanel');
 if(!panel)return;
 const rec=s?.cleanupRecovery;
 const failed=Array.isArray(rec?.failed)?rec.failed:[];
 if(!rec||!failed.length){panel.hidden=true;return;}
 panel.hidden=false;
 const label=rec.mode==='complete'?'Complete Cleanup':rec.mode==='uninstall'?'Uninstall':'Component reset';
 $('cleanupRecoveryText').textContent=label+' did not finish. The items and recovery records below were kept so the Manager can retry safely.';
 $('cleanupRecoveryItems').replaceChildren(...failed.map(text=>{const li=document.createElement('li');li.textContent=text;return li;}));
 const retained=Array.isArray(rec.retained)?rec.retained:[];
 $('cleanupRecoveryRetained').textContent=retained.length?'Kept for retry: '+retained.join(', '):'';
 $('retryCleanup').textContent=rec.mode==='complete'?'Retry Complete Cleanup':'Retry Cleanup';
}
$('rebootLater').onclick=()=>{rebootCollapsed=true;renderRebootBanner(lastState||{});};
$('rebootShowDetails').onclick=()=>{rebootCollapsed=false;renderRebootBanner(lastState||{});};
$('rebootNow').onclick=()=>run(async()=>{
 if(!await bcmCompanion.ask('Restart this PC now?\n\nSave your work first. Bazzite Companion and every open application will close while the PC restarts.'))return;
 const button=$('rebootNow');button.disabled=true;
 try{
  const r=await api('/api/system/reboot',{confirmed:true});
  notify(r.message||'Restart requested.');
 }finally{button.disabled=false;}
});
$('retryCleanup').onclick=()=>run(async()=>{
 if(!await bcmCompanion.ask('Retry the incomplete cleanup operation? Administrator prompts may appear in Konsole.'))return;
 const r=await api('/api/reset/retry',{confirmed:true});
 notify(r.message);
 const status=await watchComponentOperation(r,'Cleanup retry',{refresh:false});
 if(status?.success)output('resetLog','Cleanup finished. Retained recovery items are cleared.');
 else if(status)output('resetLog','Cleanup is still incomplete. The recovery items above were kept for another retry.');
 await loadState();
});
function setBadge(el,text,kind='neutral'){
 if(!el)return;
 el.textContent=text;
 el.className='badge '+kind;
}
function renderManagerInstallState(s){
 const appInstalled=Boolean(s.application?.installed);
 const status=$('overviewAppStatus');
 status.classList.toggle('success',appInstalled);
 setBadge($('overviewManagerBadge'),appInstalled?'Installed':'Not installed',appInstalled?'success':'warning');
 const running=s.versionLabel||s.version||'Unknown';
 const installed=s.application?.version||(appInstalled?'Version unknown':s.installedCoreVersion?s.installedCoreVersion+' (core only)':'Not installed');
 status.textContent='Running '+running;
 $('overviewManagerVersion').textContent=appInstalled?'Installed '+installed:'KDE application not installed';
 const componentCount=Object.values(s.components||{}).filter(Boolean).length+Number(Boolean(s.installed?.controllers));
 $('dashboardComponentCount').textContent=componentCount===1?'1 component':componentCount+' components';
 setBadge($('overviewComponentsBadge'),componentCount?'Installed':'None',componentCount?'primary':'neutral');
 if($('runningVersion'))$('runningVersion').textContent=running;
 const installedVersion=s.application?.version||s.installedCoreVersion;
 $('installedChannel').textContent=installedVersion?(installedVersion.includes('-experimental')?'Experimental':'Stable'):'Not installed';
 if($('installedAppVersion'))$('installedAppVersion').textContent=installed;
 if($('kdeLauncherState')){
  $('kdeLauncherState').textContent=appInstalled?'Installed (menu entry registered)':'Not installed';
  $('kdeLauncherState').className='badge '+(appInstalled?'success':'warning');
 }
 if($('selfUpdateBanner')){
  $('selfUpdateBanner').hidden=!s.needsSelfUpdate;
  if(s.needsSelfUpdate)$('selfUpdateBannerText').textContent=`Installed version (${s.application?.version||s.installedCoreVersion||'older'}) can be updated to v${s.version}. Your settings will be kept.`;
 }
 if($('selfUpdateNow')){
  $('selfUpdateNow').hidden=!s.canSelfUpdate;
  $('managerUpdatePrimary').hidden=!s.needsSelfUpdate;
  $('installKdeLauncher').hidden=appInstalled;
  $('refreshKdeMenu').disabled=!appInstalled;
  $('managerUpdatePrimary').textContent='Update Installed Manager to v'+s.version;
  $('selfUpdateNow').textContent=s.needsSelfUpdate?`Update Installed Manager to v${s.version}`:`Refresh Installed Manager (v${s.version})`;
 }
}
function renderDashboardSummary(s){
 const summary=s.systemDependencies?.summary;
 const entries=Array.isArray(s.systemDependencies?.entries)?s.systemDependencies.entries:[];
 const missingRequired=entries.filter(entry=>entry.requirement==='required'&&entry.status==='missing');
 const pendingRemoval=entries.filter(entry=>entry.requirement==='required'&&entry.status==='pending-removal');
 const pendingInstall=entries.filter(entry=>entry.requirement==='required'&&entry.status==='pending-install');
 const needsRepair=missingRequired.length||pendingRemoval.length;
 if(summary){
  setBadge($('dashboardDependencyBadge'),needsRepair?'Needs repair':pendingInstall.length?'Reboot required':'Required ready',needsRepair?'danger':pendingInstall.length?'warning':'success');
  const required=entries.filter(e=>e.requirement==='required');
  const ready=required.filter(e=>e.status==='installed').length;
  $('dashboardDependencyValue').textContent=required.length?`${ready} of ${required.length} dependencies ready`:'No required dependencies';
  const badgeText=needsRepair?`${missingRequired.length+pendingRemoval.length} need repair`:pendingInstall.length?`${pendingInstall.length} pending reboot`:`${summary.installed||0} ready`;
  setBadge($('dashboardDependencyDetailsBadge'),badgeText,needsRepair?'danger':pendingInstall.length?'warning':'neutral');
 }else{
  setBadge($('dashboardDependencyBadge'),'Unavailable','neutral');
  $('dashboardDependencyValue').textContent='Dependency information unavailable';
  setBadge($('dashboardDependencyDetailsBadge'),'Unavailable','neutral');
 }
 const managed=Array.isArray(s.services?.managed)?s.services.managed:[];
 const running=managed.filter(item=>RUNNING_SERVICE_STATES.includes(item.state)).length;
 const failed=managed.filter(item=>item.state==='failed').length;
 const stopped=managed.filter(item=>item.state==='inactive').length;
 $('dashboardManagedServices').textContent=managed.length?`${running} of ${managed.length} running`:'No managed services';
 setBadge($('dashboardServicesBadge'),failed?`${failed} failed`:stopped?`${stopped} stopped`:running===managed.length&&running?'Running':'Idle',failed?'danger':running===managed.length&&running?'success':'neutral');
 setBadge($('dashboardManagedServicesBadge'),managed.length?`${running}/${managed.length} running`:'None',failed?'danger':managed.length?'success':'neutral');
}
function renderDashboardStreaming(live){
 const badge=$('dashboardStreamingBadge'),status=$('dashboardStreamingStatus'),meta=$('dashboardStreamingSummary');
 if(!badge||!status||!meta)return;
 const streaming=live?.streaming||null;
 const services=live?.streamingServices||{};
 const bridgeActive=Boolean(services.bridgeActive??streaming?.bridgeActive);
 const sunshineActive=Boolean(services.managedSunshineActive??streaming?.managedSunshineActive);
 const recoveryPending=Boolean(services.recoveryPending??streaming?.recoveryPending);
 if(!live){setBadge(badge,'Checking','neutral');status.textContent='Checking…';meta.textContent='';return;}
 if(streaming){
  if(!streaming.installed){setBadge(badge,'Not installed','neutral');status.textContent='Sunshine not installed';meta.textContent='Configure Remote Streaming in Remote.';return;}
  if(recoveryPending){setBadge(badge,'Recovery needed','warning');status.textContent='Display recovery pending';meta.textContent='Open Remote to check or restore the saved display layout.';return;}
  if(bridgeActive||sunshineActive){setBadge(badge,'Active','success');status.textContent='Streaming active';meta.textContent=bridgeActive&&sunshineActive?'Sunshine and bridge running':bridgeActive?'Streaming bridge running':'Sunshine running';return;}
  if(streaming.configured){setBadge(badge,streaming.available?'Ready':'Configured',streaming.available?'success':'primary');status.textContent=streaming.available?'Ready to stream':'Configured';meta.textContent=(streaming.managed?'Managed Sunshine':'External Sunshine')+(streaming.encoder?' · Encoder '+streamingEncoderLabel(streaming.encoder):'');return;}
  setBadge(badge,'Needs setup','warning');status.textContent='Not configured';meta.textContent='Configure Sunshine in Remote.';return;
 }
 if(recoveryPending){setBadge(badge,'Recovery needed','warning');status.textContent='Display recovery pending';meta.textContent='Open Remote to check the saved display layout.';return;}
 if(bridgeActive||sunshineActive){setBadge(badge,'Active','success');status.textContent='Streaming active';meta.textContent='Streaming services are running.';return;}
 setBadge(badge,'Status unavailable','neutral');status.textContent='Streaming status unavailable';meta.textContent='Refresh or open Remote to check Remote Streaming.';
}
function renderDashboardRemote(live){
 if(!live)return;
 if(live.installed){
  $('overviewRemoteStatus').textContent='Backend · '+(live.backend||'unknown');
  const active=Object.values(live.status||{}).filter(row=>row.state==='Active').length;
  setBadge($('overviewRemoteBadge'),active?`${active} active`:live.backend==='active'?'Ready':'Stopped',active?'success':live.backend==='active'?'primary':'neutral');
  $('overviewRemoteConnections').replaceChildren(...Object.entries(connectionLabels).map(([kind,label])=>{
   const state=live.status?.[kind]?.state||'Not Configured';
   const item=document.createElement('span');
   item.className='chip'+(state==='Active'?' success':state==='Unavailable'||state==='Error'?' warning':'');
   item.textContent=label+' · '+state;
   return item;
  }));
 }else{
  $('overviewRemoteStatus').textContent='Component not installed';
  setBadge($('overviewRemoteBadge'),'Not installed','neutral');
  $('overviewRemoteConnections').replaceChildren();
 }
 renderDashboardStreaming(live);
 renderGuidedReminder();
 renderDashboardAlerts();
}
function renderDashboardAlerts(){
 const box=$('dashboardWarnings');if(!box)return;
 const items=[];
 const add=(kind,badge,text,actionLabel,action)=>{items.push({kind,badge,text,actionLabel,action});};
 const s=lastState||{};
 const entries=Array.isArray(s.systemDependencies?.entries)?s.systemDependencies.entries:[];
 if(lastState&&!s.application?.installed&&!s.installed?.core)add('warning','Not installed','Install Bazzite Companion to use controllers, displays, shortcuts and Remote on this PC.','Install Application',()=>{tab('install');openInstallWizard();});
 if(releaseCheck?.available)add('info','Update available',`Version ${releaseCheck.latest} is available. You are using ${s.version||'an earlier version'}.`,'Install & Updates',()=>tab('install'));
 for(const entry of entries.filter(row=>row.requirement==='required'&&row.status==='missing')){
  add('danger','Missing dependency',`${entry.name} is required${entry.detail?' — '+entry.detail:''}`,'Install & Updates',()=>tab('install'));
 }
 for(const entry of entries.filter(row=>row.requirement==='required'&&row.status==='pending-removal')){
  add('danger','Pending removal — reboot required',`${entry.name} is available now but is scheduled for removal in the next deployment. Repair it before restarting Bazzite.`,'Install & Updates',()=>tab('install'));
 }
 for(const entry of entries.filter(row=>row.requirement==='required'&&row.status==='pending-install')){
  add('warning','Pending installation — reboot required',`${entry.name} is staged for the next deployment. Restart Bazzite to activate it.`,'View diagnostics',()=>tab('diagnostics'));
 }
 if(s.needsSelfUpdate)add('warning','Update available',`Installed version ${s.application?.version||s.installedCoreVersion||'older'} can be updated to ${s.version}.`,'Update Manager',()=>tab('install'));
 for(const entry of entries.filter(row=>dependencyStateKey(row)==='configuration-required')){
  add('warning','Configuration required',`${entry.name} needs configuration before it can be used.`,'Open Diagnostics',()=>tab('diagnostics'));
 }
 for(const entry of entries.filter(row=>dependencyStateKey(row)==='failed')){
  add('danger','Dependency failed',`${entry.name} failed its host check${entry.detail?' — '+entry.detail:''}`,'Open Diagnostics',()=>tab('diagnostics'));
 }
 if(s.cleanupRecovery?.failed?.length)add('danger','Cleanup incomplete','A previous cleanup operation did not finish. Review the retained items in Install & Updates and retry it from the Manager.','Open Install & Updates',()=>tab('install'));
 for(const [group,labelPrefix] of [['managed','Manager service'],['dependencies','Dependency service']]){
  const services=Array.isArray(s.services?.[group])?s.services[group]:[];
  for(const service of services.filter(row=>row.state==='failed')){
   const label=SERVICE_LABELS[service.unit]||service.unit;
   add('danger','Service failed',`${labelPrefix} ${label} (${service.unit}) is not running.`,'View diagnostics',()=>tab('diagnostics'));
  }
 }
 const live=lastDashboardRemote;
 if(live?.status){
  for(const [kind,row] of Object.entries(live.status)){
   if(row.state==='Unavailable'||row.state==='Error')add('warning','Connection issue',`${connectionLabels[kind]||kind} is ${row.state.toLowerCase()}${row.message?' — '+row.message:''}`,'Open Remote',()=>tab('bcm-remote'));
  }
 }
 const recovery=Boolean(live?.streaming?.recoveryPending||live?.streamingServices?.recoveryPending);
 if(recovery)add('warning','Display recovery','A saved display layout needs recovery. Open Remote to check or restore it.','Open Remote',()=>tab('bcm-remote'));
 for(const warning of live?.streaming?.warnings||[])add('warning','Streaming warning',warning,'Open Remote',()=>tab('bcm-remote'));
 if(typeof transferView!=='undefined'&&transferView?.warning)add('warning','File Transfer',transferView.warning,'Open File Transfer',()=>tab('clipboard'));
 box.replaceChildren();
 if(!items.length){box.hidden=true;return;}
 const heading=document.createElement('h3');heading.textContent='Needs attention';box.append(heading);
 for(const item of items){
  const row=document.createElement('div');row.className='alert-row '+item.kind;
  const badge=document.createElement('span');badge.className='badge '+(item.kind==='info'?'neutral':item.kind==='danger'?'danger':'warning');badge.textContent=item.badge;
  const text=document.createElement('span');text.className='alert-text';text.textContent=item.text;
  row.append(badge,text);
  if(item.actionLabel){
   const button=document.createElement('button');button.type='button';button.className='btn tiny';button.textContent=item.actionLabel;
   button.onclick=()=>item.action();row.append(button);
  }
  box.append(row);
 }
 box.hidden=false;
}
let pendingState;
function loadState(){
 return pendingState??=readManagerState().finally(()=>{pendingState=null;});
}
async function readManagerState(){
 const s=await api('/api/state');
 const previousSession=lastState?.session;
 lastState=s;
 $('overviewSession').textContent=sessionLabel(s.session);
 $('overviewSession').hidden=!sessionLabel(s.session);
 if(previousSession!==s.session&&testEntry())renderTestAction();
 const signature=JSON.stringify(s);
 if(signature===lastManagerState)return s;
 lastManagerState=signature;
 updateNavigation(s);
 renderComponentManagement(s);
 if(currentTab!=='controller-mappings'||editorIdle('controller-mappings'))updatePreferredControllerUI(s);
 renderControllerBatteries(s.controllerBatteries);
 renderManagerInstallState(s);
 const packages=s.packages||{};
 document.querySelectorAll('[data-installed]').forEach(el=>{
  if(el.closest('#componentInventory,#installWizard'))return;
  const id=el.dataset.installed,info=packages[id];
  const installed=Boolean(info?.installed);
  const missing=info?.missing||[];
  const pkgState=info?.state||info?.status;
  const fallback=info?.stateLabel||(pkgState&&DEPENDENCY_STATE_LABELS[pkgState])||
   (installed?(missing.length?'Installed · Needs attention':
   info.enabled===false?'Disabled':'Installed'):
   info?.partial?'Partially installed · Repair available':'Not installed');
  el.textContent=info?.partial?'Partially installed · Repair available':!installed?'Not installed':fallback;
  el.title=[info?.stateLabel,missing.join(', ')].filter(Boolean).join(' · ');
 });
 installedPackages=packages;
 renderComponentInventory();
 renderServices(s.services);
 renderDependencyInventory(s.systemDependencies);
 renderDependencyInventory(s.systemDependencies,'installDependencyInventory');
 renderDashboardSummary(s);
 renderRebootBanner(s);
 renderCleanupRecovery(s);
 renderDashboardAlerts();
 $('guidedOpen').hidden=!s.components?.['bcm-remote'];
 if($('guidedOpen').hidden&&guidedDialog.open)guidedDialog.close();
 renderGuidedReminder();
 renderGuidedSetup();
 if(currentTab==='diagnostics')renderDiagnostics();
 return s;
}
