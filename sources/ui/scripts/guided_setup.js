// Guided Remote setup reuses the actual connection, service and pairing editors.
const guidedDialog=$('guidedDialog');
let guidedState=null,guidedStep=1,guidedBusy=false,guidedPoll=0,guidedOpening=false;
const guidedDetails=new Map();
function guidedExpand(detail){
 if(!guidedDetails.has(detail))guidedDetails.set(detail,detail.open);
 detail.open=true;
}
let guidedMounts=[],guidedInviteDevices=null,guidedWrite=Promise.resolve();
const guidedDefaults={connection:'',streaming:'ask',pairingSkipped:false,dismissed:false,remindAfter:0};
function guidedPreferences(live=lastDashboardRemote){return guidedState||live?.guidedSetup||guidedDefaults;}
async function saveGuidedSetup(changes){
 const write=guidedWrite.catch(()=>{}).then(async()=>{
  guidedState=await api('/api/manager/remote-setup',{...guidedPreferences(),...changes});
  renderGuidedSetup();renderGuidedReminder();
 });
 guidedWrite=write;
 await write;
}
function guidedPaired(live){
 const realms=new Set(Object.entries(live?.status||{}).filter(([,row])=>row.configured)
  .map(([kind])=>kind==='http'?'http':'https'));
 return (live?.devices||[]).filter(device=>realms.has(device.realm||'https'));
}
function guidedRestartReasons(prefs){
 const staged=new Set(lastState?.reboot?.pendingInstall||[]);
 const pending=(lastState?.systemDependencies?.entries||[]).filter(entry=>dependencyStateKey(entry)==='pending-install'||staged.has(entry.package));
 const connection=[],streaming=[];
 const certificatePending=guidedDialog.open?remoteSetupRequested&&remoteCertificateSupport?.state==='restart':lastState?.httpsSetupPending&&pending.some(entry=>entry.id==='lego');
 if(prefs.connection==='https'&&certificatePending)connection.push('Certificate support needs a restart to activate Lego.');
 if(prefs.connection==='tailscale'&&(staged.has('tailscale')||pending.some(entry=>entry.id==='tailscale')))connection.push('Tailscale needs a restart to activate the installed package.');
 const connectionPackages=pending.filter(entry=>entry.id==='ip'||prefs.connection==='https'&&entry.id==='openssl');
 if(prefs.connection&&connectionPackages.length)connection.push('Restart to activate '+connectionPackages.map(entry=>entry.name).join(', ')+' for Remote.');
 if(prefs.streaming==='requested'){
  const packages=pending.filter(entry=>entry.requirement==='required'&&(entry.features?.includes('remote-streaming')||entry.components?.includes('remote-streaming')));
  if(packages.length)streaming.push('Restart to activate '+packages.map(entry=>entry.name).join(', ')+' for Remote Streaming.');
  else if(staged.has('Sunshine'))streaming.push('Restart to activate native Sunshine capture for Remote Streaming.');
 }
 return {connection,streaming,all:[...connection,...streaming]};
}
function guidedStreamingConfigured(live){
 const streaming=live?.streaming||{};
 return streaming.configured===true&&streaming.paired!==false&&streaming.serviceState!=='error';
}
function guidedReminderAction(live,prefs){
 if(!live?.installed||!Array.isArray(live.devices)||(!live.guidedSetup&&!guidedState)||prefs.dismissed||prefs.remindAfter>Date.now()/1000)return '';
 if(guidedRestartReasons(prefs).all.length)return 'Restart Required';
 const configured=Object.values(live.status||{}).some(row=>row.configured);
 const devices=guidedPaired(live);
 const streamingPending=prefs.streaming==='requested'&&(!guidedStreamingConfigured(live)||
  (!prefs.pairingSkipped&&devices.length&&!devices.some(device=>device.scopes.includes('streaming'))));
 if(configured&&(devices.length||prefs.pairingSkipped)&&!streamingPending)return '';
 return prefs.connection?'Continue Remote Setup':'Set up Remote';
}
function renderGuidedReminder(){
 const live=lastDashboardRemote,prefs=guidedPreferences(live);
 const action=lastState?.components?.['bcm-remote']?guidedReminderAction(live,prefs):'';
 $('guidedReminder').hidden=!action;
 if(!action)return;
 $('guidedReminderTitle').textContent=action==='Restart Required'?'Remote setup — restart required':'Remote setup';
 $('guidedReminderOpen').textContent=action;
 $('guidedReminderText').textContent=action==='Restart Required'?guidedRestartReasons(prefs).all.join(' '):
  action==='Continue Remote Setup'?'Continue the remaining Remote setup steps when you are ready.':'Choose a connection and pair a device to start using Remote.';
}
function guidedOperationBusy(){
 return guidedBusy||remoteProvisionRunning||!!remoteConnectionBusy||remoteCertificateInstalling||!!remoteStreamingOperation||remoteInviteBusy;
}
function guidedMount(id,target){
 const element=$(id),marker=document.createComment(id);
 element.before(marker);$(target).append(element);
 guidedMounts.push([element,marker]);
}
function guidedFirstStep(live,prefs){
 const connection=live.status?.[prefs.connection];
 if(!connection?.configured||!connection.enabled||connection.state==='Error'||prefs.connection==='https'&&remoteSetupRequested||live.compatible===false||lastState?.componentState?.['bcm-remote']?.desired===false)return 1;
 if(prefs.streaming!=='skipped'&&(!guidedStreamingConfigured(live)||live.streaming.inputReady===false||live.streaming.captureIssue))return 2;
 if(!prefs.pairingSkipped&&(!guidedPaired(live).length||prefs.streaming==='requested'&&
  !guidedPaired(live).some(device=>device.scopes.includes('streaming'))))return 3;
 return 4;
}
function guidedShow(step){
 if(guidedStep===3&&step!==3){clearRemoteInvite();guidedInviteDevices=null;}
 guidedStep=step;
 for(const panel of guidedDialog.querySelectorAll('[data-guided-step]'))panel.hidden=Number(panel.dataset.guidedStep)!==step;
 $('guidedHeading').textContent=['','Choose a connection','Remote Streaming','Pair a device','Setup summary'][step];
 $('guidedStepLabel').textContent='Step '+step+' of 4';
 $('guidedError').hidden=true;
 if(step===3){
  guidedExpand($('remotePairDevice'));
  const select=$('remotePairConnection');
  if([...select.options].some(option=>option.value===guidedPreferences().connection))select.value=guidedPreferences().connection;
  resetPairPermissions();
 }
 guidedDialog.querySelector('.wizard-body').scrollTop=0;
 renderGuidedSetup();$('guidedHeading').focus({preventScroll:true});
}
function guidedStatusRow(label,state,detail){
 const row=document.createElement('div');row.className='guided-summary-row';
 const name=document.createElement('strong');name.textContent=label;
 const badge=document.createElement('span');
 setBadge(badge,state,state==='Completed'?'success':state==='Failed'?'danger':state==='Restart required'?'warning':'neutral');
 row.append(name,badge);
 if(detail){const note=document.createElement('p');note.className='mini-note';note.textContent=detail;row.append(note);}
 return row;
}
function renderGuidedSetup(){
 if(!guidedDialog.open||!remoteConnection)return;
 const live=remoteConnection,prefs=guidedPreferences(),kind=prefs.connection;
 const connection=live.status?.[kind]||{},streaming=live.streaming||{};
 const busy=guidedOperationBusy(),restarts=guidedRestartReasons(prefs);
 const connectionRestart=restarts.connection.length>0,streamRestart=restarts.streaming.length>0;
 const streamConfigured=guidedStreamingConfigured(live);
 const streamReady=streamConfigured&&streamingServiceState(streaming)==='paired'&&streaming.inputReady!==false&&!streaming.captureIssue;
 const devices=guidedPaired(live),streamPermission=devices.some(device=>device.scopes.includes('streaming'));
 const error=$('remoteConnectionError');
 const active=connection.state==='Active',anyActive=Object.values(live.status||{}).some(row=>row.state==='Active');
 $('guidedConnection').value=kind;
 $('guidedConnection').disabled=busy;
 $('guidedEnableRemote').hidden=lastState?.componentState?.['bcm-remote']?.desired!==false;
 $('guidedEnableRemote').disabled=busy;
 $('guidedConnectionHint').textContent={
  http:'Fastest setup. Use your own trusted Wi-Fi or Ethernet network. Traffic is unencrypted and secure browser features are limited.',
  https:'Use a trusted certificate on your local network. DuckDNS and other supported DNS providers require an account and DNS API token. DNS-01 needs no router port forwarding. An existing certificate can also be used.',
  tailscale:'Access the PC from home or away on your private tailnet. Sign in to Tailscale on the PC and client, allow MagicDNS and HTTPS Certificates if asked. Streaming needs a direct trusted UDP route.'
 }[kind]||'';
 for(const item of $('remoteConnections').querySelectorAll('[data-remote-connection]'))item.hidden=item.dataset.remoteConnection!==kind;
 $('guidedConnectionResult').textContent=connectionRestart?restarts.connection.join(' '):
  live.compatible===false?'Update the installed Manager from Install & Updates before configuring Remote.':
  active?'Connection verified on this PC.':connection.configured?'Saved connection · '+connection.state+'. Recheck when the network is available. You can continue with other steps.':
  'Enable the selected connection to use it. You can continue and finish this later.';
 const requested=prefs.streaming==='requested';
 $('guidedWantStreaming').hidden=requested||streamReady&&prefs.streaming!=='skipped';
 $('guidedWantStreaming').disabled=busy;
 $('guidedSkipStreaming').disabled=busy;
 $('guidedSkipStreaming').hidden=prefs.streaming==='skipped';
 $('guidedStreamingControls').hidden=!requested||!streaming.installed;
 const needsRepair=!streaming.installed||['missing-dependencies','failed','pending-removal'].includes(lastState?.componentState?.['remote-streaming']?.health);
 $('guidedRepairStreaming').hidden=!requested||!needsRepair||streamRestart;
 $('guidedRepairStreaming').disabled=busy;
 $('guidedEnableStreaming').hidden=!requested||lastState?.componentState?.['remote-streaming']?.desired!==false;
 $('guidedEnableStreaming').disabled=busy;
 $('guidedStreamingStatus').textContent=streamRestart?restarts.streaming.join(' ')+(streaming.installed?' Sunshine can also be configured for the current desktop when available.':''):
  remoteStreamingOperation?'Checking Sunshine. Follow any screen capture prompts on this PC.':
  remoteStreamingError?remoteStreamingError:streamReady?'Remote Streaming is configured. '+(streaming.bridgeActive||streaming.managedSunshineActive?'Streaming services are running.':'Capture starts on demand.')+
  (streamPermission?' A paired device has streaming permission.':' Allow Remote Streaming when pairing a device or grant permission to an existing device.'):prefs.streaming==='skipped'?'Streaming skipped. You can set it up later.':
  [streaming.serviceMessage||(!streaming.installed?'Sunshine or its bridge needs installation.':'Sunshine needs setup.'),
   streaming.inputReady===false&&streaming.installed?'Host input access needs attention. Repair Remote dependencies or check Diagnostics.':'',streaming.captureIssue].filter(Boolean).join(' ');
 $('guidedPairStatus').textContent=devices.length?`${devices.length} paired device${devices.length===1?'':'s'} available.`+
  (requested&&streamConfigured&&!streamPermission?' Enable Remote Streaming for a paired device below, or pair a new device with that permission.':''):
  prefs.pairingSkipped?'Pairing skipped. You can pair a device later.':anyActive?'Create a pairing invitation and open it on your device.':'Pairing is pending until a connection is active. You can continue and pair later.';
 if(guidedInviteDevices&&devices.some(device=>!guidedInviteDevices.has(device.id))){
  guidedInviteDevices=null;clearRemoteInvite();$('guidedPairStatus').textContent='Device paired successfully. '+$('guidedPairStatus').textContent;
 }
 $('guidedSkipPairing').hidden=prefs.pairingSkipped||devices.length>0;
 $('guidedSkipPairing').disabled=busy;
 const connectionState=connectionRestart?'Restart required':active?'Completed':connection.state==='Error'||!error.hidden||kind==='https'&&remoteCertificateError?'Failed':'Pending';
 const serviceState=live.backend==='active'?'Completed':live.backend==='failed'?'Failed':'Pending';
 const streamingState=streamRestart?'Restart required':streamReady?'Completed':prefs.streaming==='skipped'?'Skipped':
  remoteStreamingError||streamingServiceState(streaming)==='error'?'Failed':'Pending';
 const pairState=devices.length&&(prefs.streaming!=='requested'||!streamConfigured||streamPermission)?'Completed':prefs.pairingSkipped?'Skipped':'Pending';
 if(guidedStep===4){
  $('guidedSummary').replaceChildren(guidedStatusRow(connectionLabels[kind],connectionState,connection.address||connection.message||connection.state),
   guidedStatusRow('Remote backend',serviceState,live.backend==='active'?'Running':live.backend||'Status unavailable'),
   guidedStatusRow('Sunshine',streamingState,$('guidedStreamingStatus').textContent),
   guidedStatusRow('Device pairing',pairState,$('guidedPairStatus').textContent));
  $('guidedSummaryNote').textContent=restarts.all.length?restarts.all.join(' ')+' You can restart now or finish and return later.':
   [connectionState,serviceState,streamingState,pairState].some(state=>state==='Pending'||state==='Failed')?'Remaining steps can be resumed later.':'Your setup choices have been saved.';
 }
 $('guidedBack').disabled=busy||guidedStep===1;
 $('guidedClose').hidden=guidedStep===4;
 $('guidedClose').disabled=busy;
 $('guidedRefresh').disabled=busy;
 $('guidedNext').disabled=busy||guidedStep===2&&prefs.streaming==='ask'&&!streamReady;
 $('guidedNext').textContent=guidedStep===4?'Finish':'Continue';
 $('guidedRestart').hidden=guidedStep!==4||!restarts.all.length;
 $('guidedRestart').disabled=busy;
}
async function refreshGuidedSetup(){
 await loadState();await refreshRemote();await watchRemoteSetup();
 renderGuidedSetup();
}
async function guidedAction(action){
 if(guidedOperationBusy())return;
 guidedBusy=true;$('guidedError').hidden=true;renderGuidedSetup();
 try{await action();}catch(error){$('guidedError').textContent=error.message;$('guidedError').hidden=false;}
 finally{guidedBusy=false;renderGuidedSetup();}
}
async function openGuidedSetup(){
 if(guidedOpening||guidedDialog.open||guidedMounts.length||!installedModules['bcm-remote'])return;
 guidedOpening=true;
 try{
  if(!tab('remote-connections'))return;
  await refreshRemote();
  if(!remoteConnection?.installed)return;
  await guidedWrite.catch(()=>{});
  guidedState=await api('/api/manager/remote-setup');
  if(!guidedState.connection){
   const routes=Object.entries(remoteConnection.status);
   const choice=routes.find(([,row])=>row.state==='Active')||routes.find(([,row])=>row.configured);
   await saveGuidedSetup({connection:choice?.[0]||'http'});
  }
  clearRemoteInvite();
  guidedMount('remoteConnections','guidedConnectionControls');
  guidedMount('remoteConnectionError','guidedConnectionControls');
  guidedMount('remoteStreamingServices','guidedStreamingControls');
  guidedMount('remotePairDevice','guidedPairControls');
  guidedMount('remoteDevicePanel','guidedPairControls');
  guidedExpand($('remoteStreamingServices'));
  bcmCompanion.showDialog(guidedDialog);
  if(guidedState.connection==='http')guidedExpand($('remoteNetwork').closest('details'));
  guidedShow(guidedFirstStep(remoteConnection,guidedState));
  // The change feed normally observes pairing immediately. Recheck while this step is open.
  const poll=async()=>{
   if(!guidedDialog.open)return;
   try{if(guidedStep===3&&!guidedOperationBusy()&&!document.hidden)await refreshPairedDevices();}catch(_){}
   if(guidedDialog.open)guidedPoll=setTimeout(poll,2500);
  };
  guidedPoll=setTimeout(poll,2500);
 }finally{guidedOpening=false;}
}
$('guidedOpen').onclick=$('guidedReminderOpen').onclick=()=>run(openGuidedSetup);
$('guidedRemindLater').onclick=()=>run(()=>saveGuidedSetup({remindAfter:Math.floor(Date.now()/1000)+86400}));
$('guidedDismiss').onclick=()=>run(()=>saveGuidedSetup({dismissed:true}));
$('guidedConnection').onchange=event=>{
 const connection=event.target.value;
 return guidedAction(async()=>{
 $('remoteConnectionError').hidden=true;
 await saveGuidedSetup({connection});
 if(guidedState.connection==='http')guidedExpand($('remoteNetwork').closest('details'));
 });
};
$('guidedWantStreaming').onclick=()=>guidedAction(()=>saveGuidedSetup({streaming:'requested'}));
$('guidedSkipStreaming').onclick=()=>guidedAction(async()=>{await saveGuidedSetup({streaming:'skipped'});guidedShow(3);});
$('guidedSkipPairing').onclick=()=>guidedAction(async()=>{await saveGuidedSetup({pairingSkipped:true});guidedShow(4);});
$('guidedRepairStreaming').onclick=()=>guidedAction(async()=>{
 const request={components:['bcm-remote'],choice:'none',preferredController};
 const plan=await api('/api/install/preview',request);
 if(!plan.components.length)throw Error('No package repair is needed. Recheck Sunshine setup or review System Management → Diagnostics.');
 if(!await bcmCompanion.ask('Install or repair Remote and its required streaming resources?'+(plan.dependencies?.length?' System packages: '+plan.dependencies.join(', '):'')))return;
 const button=$('guidedRepairStreaming');
 button.textContent='Working — follow Konsole prompts…';
 try{await prepareApplication(request,plan,false);}
 finally{button.textContent='Install or repair streaming';await refreshGuidedSetup();}
});
$('guidedEnableRemote').onclick=()=>guidedAction(async()=>{
 if(!await bcmCompanion.ask('Resume the Remote service using the saved settings?'))return;
 await api('/api/components/activation',{feature:'bcm-remote',enabled:true,confirmed:true});
 await refreshGuidedSetup();
});
$('guidedEnableStreaming').onclick=()=>guidedAction(async()=>{
 if(!await bcmCompanion.ask('Enable Remote Streaming?'))return;
 await api('/api/components/activation',{feature:'remote-streaming',enabled:true,confirmed:true});
 await refreshGuidedSetup();
});
$('guidedRefresh').onclick=()=>guidedAction(refreshGuidedSetup);
$('guidedBack').onclick=()=>{if(!guidedOperationBusy())guidedShow(guidedStep-1);};
$('guidedNext').onclick=()=>guidedAction(async()=>{
 if(guidedStep===4){guidedDialog.close();return;}
 guidedShow(guidedStep+1);
});
$('guidedClose').onclick=()=>{if(!guidedOperationBusy())guidedDialog.close();};
$('guidedRestart').onclick=()=>guidedAction(async()=>{
 if(await bcmCompanion.ask('Restart this PC now to finish the pending Remote setup? Save open work first.'))await api('/api/system/reboot',{confirmed:true});
});
guidedDialog.addEventListener('click',event=>{
 const button=event.target.closest('button');
 if(button&&!button.disabled)$('guidedError').hidden=true;
},true);
guidedDialog.addEventListener('cancel',event=>{if(guidedOperationBusy())event.preventDefault();});
guidedDialog.addEventListener('close',()=>{
 clearTimeout(guidedPoll);guidedInviteDevices=null;clearRemoteInvite();
 $('remoteDnsToken').value=$('remoteStreamingPassword').value='';$('remoteAgreement').checked=false;updateRemoteProvisionButton();
 for(const [element,marker] of guidedMounts)marker.replaceWith(element);
 for(const [detail,open] of guidedDetails)detail.open=open;
 guidedDetails.clear();
 guidedMounts=[];
 for(const item of $('remoteConnections').querySelectorAll('[data-remote-connection]'))item.hidden=false;
 renderGuidedReminder();
});
$('remoteInvite').addEventListener('click',()=>{
 if(guidedDialog.open&&!$('remoteInvite').disabled){
  guidedInviteDevices=new Set(guidedPaired(remoteConnection).map(device=>device.id));
  if(guidedPreferences().pairingSkipped)run(()=>saveGuidedSetup({pairingSkipped:false}));
 }
},true);
