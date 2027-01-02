const scopeLabels={'steam-uninstall':'Uninstall Steam games','steam-install':'Install Steam games','steam-downloads':'Control Steam downloads','open-path':'Open PC paths','steam-view':'View Steam',automation:'Manage automation',integrations:'Manage integrations',configuration:'Shared settings',control:'PC actions',clipboard:'Clipboard',
 custom:'Custom actions',streaming:'Remote Streaming','file-transfer':'File Transfer','remote-input':'Remote Input','remote-mic':'Remote Microphone'};
const UNENCRYPTED_CONFIRMATIONS={
 'steam-downloads':'Pause, resume and reorder downloads.',
 'steam-install':'Start installations on available Steam drives.',
 'steam-uninstall':'Remove installed games or cancel new installations with confirmation.',
 'steam-view':'Other devices on this network could see your Steam library.',
 clipboard:'Other devices on this network could read or change clipboard contents.',
 custom:'Other devices on this network could interfere with custom actions.',
 'file-transfer':'Other devices on this network could read or change the files you exchange.',
 'remote-input':'Other devices on this network could read what you type or control the pointer and keyboard.',
 streaming:'Other devices on this network could see and control the stream.'};
function devicePermissionLabel(device,permission,label,operation,confirmEnable=''){
 const wrapper=document.createElement('label');
 const check=document.createElement('input');
 check.type='checkbox';
 check.checked=(device.scopes||[]).includes(permission);
 check.dataset.permission=permission;
 check.onchange=()=>run(async()=>{
  const enabled=check.checked;
  const unencryptedConfirmed=enabled&&device.realm==='http'&&Boolean(UNENCRYPTED_CONFIRMATIONS[permission]);
  if(unencryptedConfirmed
   &&!await bcmCompanion.ask(device.name+' uses Local HTTP, which is not encrypted. '+UNENCRYPTED_CONFIRMATIONS[permission]+' Continue?')){
   check.checked=false;return;
  }
  if(enabled&&confirmEnable&&!await bcmCompanion.ask(confirmEnable.replace('{name}',device.name))){check.checked=false;return;}
  if(!enabled&&permission==='automation'&&device.scopes.includes('open-path')){
   check.checked=true;throw Error('Remove Open PC paths first.');
  }
  if(!enabled&&permission==='integrations'&&!await bcmCompanion.ask('Delete all integrations created by '+device.name+' and remove its management permission?')){
   check.checked=true;return;
  }
  if(!enabled&&(['configuration','control'].includes(permission)&&device.scopes.includes('integrations')||
     ['configuration','control','custom'].includes(permission)&&device.scopes.includes('automation'))){
   check.checked=true;
   throw Error('Remove dependent Apps and automation or integration permissions first.');
  }
  check.disabled=true;
  try{await api('/api/lan/remote',{operation,id:device.id,enabled,unencryptedConfirmed,...(permission==='open-path'?{confirmed:enabled}:{})});}
  finally{await refreshRemote();}
 });
 wrapper.append(check,' '+label);
 return wrapper;
}
function renderPairedDevices(devices,streaming){
 const target=$('remoteDevices');
 const stamp=JSON.stringify([devices,streaming.configured,remoteConnection.fileTransfer,installedModules['remote-input']]);
 if(target.dataset.stamp===stamp)return;
 const focused=target.contains(document.activeElement)?document.activeElement:null;
 const prior=focused?.closest('article')?.dataset.id;
 const selected=focused?.dataset.permission;
 const openDevices=new Set([...target.querySelectorAll('details[open]')].map(details=>details.closest('article')?.dataset.id));
 target.dataset.stamp=stamp;
 target.replaceChildren(...devices.map(device=>{
  const button=document.createElement('button');
  button.className='btn tiny warning';
  button.dataset.permission='revoke';
  button.type='button';
  button.textContent='Revoke';
  button.setAttribute('aria-label','Revoke access for '+device.name);
  button.onclick=()=>run(async()=>{
   const effect=device.scopes.includes('integrations')?'This also deletes integrations created by this device.':'';
   if(!await bcmCompanion.confirmDelete({type:'Paired Device',name:device.name,detail:effect,confirmLabel:'Revoke'}))return;
   await api('/api/lan/remote',{operation:'revoke',id:device.id});
   await refreshRemote();
  });
  let streamingControl=null;
  if(streaming.configured||device.scopes.includes('streaming')){
   streamingControl=devicePermissionLabel(device,'streaming','Remote Streaming','streaming-permission',
    'Allow {name} to view and control the PC?');
  }
  const card=deviceCard(device,button,streamingControl);
  if(openDevices.has(device.id))card.querySelector('details')?.setAttribute('open','');
  return card;
 }));
 applyDetailsState(target);
 if(prior&&selected){
  [...target.querySelectorAll('article')].find(row=>row.dataset.id===prior)?.querySelector(
   '[data-permission="'+selected+'"]')?.focus({preventScroll:true});
 }
}
function pairOverHttp(){return $('remotePairConnection').value==='http';}
function pairChecks(){
 const registry=remoteConnection?.pairScopes||Object.keys(scopeLabels);
 return [...$('remotePairDevice').querySelectorAll('input[data-scope]')].filter(c=>registry.includes(c.dataset.scope));
}
function selectedPairChecks(){
 return pairChecks().filter(c=>c.checked&&!c.disabled&&!c.closest('label').hidden);
}
function selectedSensitiveScopes(){
 return selectedPairChecks().filter(c=>Object.hasOwn(UNENCRYPTED_CONFIRMATIONS,c.dataset.scope))
  .map(c=>c.closest('label').querySelector('strong').textContent);
}
function updatePairDependencies(){
 const base=$('remoteConfiguration').checked&&$('remoteControl').checked;
 const requirements={'remote-mic':!pairOverHttp(),integrations:base&&!pairOverHttp(),automation:base&&$('remoteCustom').checked,
  'open-path':base&&$('remoteCustom').checked&&$('remoteAutomation').checked&&!pairOverHttp()};
 for(const check of pairChecks()){
  const scope=check.dataset.scope;
  check.disabled=scope.startsWith('steam-')&&scope!=='steam-view'?!$('remoteSteamView').checked:requirements[scope]===false;
  if(check.disabled)check.checked=false;
 }
}
$('remotePairDevice').addEventListener('change',event=>{
 if(event.target.dataset.scope){clearRemoteInvite();updatePairDependencies();}
});
function resetPairPermissions(){
 const http=pairOverHttp();
 $('remoteMicScope').hidden=$('remoteIntegrationsScope').hidden=$('remoteOpenPathScope').hidden=http;
 for(const check of pairChecks())check.checked=check.dataset.scope!=='remote-mic';
 updatePairDependencies();
 $('remoteHttpPairWarning').hidden=!http;
 resetPairPermissions.connection=$('remotePairConnection').value;
}
function deviceCard(device,revoke,streaming){
 const item=document.createElement('article');
 item.className='device-card';
 item.dataset.id=device.id;
 const head=document.createElement('div');
 head.className='device-row-head';
 const identity=document.createElement('div');
 identity.className='device-identity';
 const title=document.createElement('strong');
 title.textContent=device.name;
 const meta=document.createElement('div');
 meta.className='device-meta';
 const realm=document.createElement('span');
 realm.className='chip';
 realm.textContent=device.realm==='http'?'Local HTTP':'HTTPS';
 const authorized=document.createElement('span');
 authorized.className='mini-note';
 const scopes=(device.scopes||[]).map(scope=>scopeLabels[scope]).filter(Boolean);
 authorized.textContent=scopes.length?'Authorized: '+scopes.length+(scopes.length===1?' permission':' permissions'):'No feature permissions';
 authorized.title=scopes.join(', ');
 meta.append(realm,authorized);
 if(device.notifications)meta.append('Notifications enabled');
 identity.append(title,meta);
 head.append(identity,revoke);
 item.append(head);
 const details=document.createElement('details');
 details.className='device-permissions';
 details.dataset.detailsKey='paired:'+device.id;
 const summary=document.createElement('summary');
 summary.textContent='Permissions';
 details.append(summary);
 const list=document.createElement('div');
 list.className='device-permission-list';
 const base=['configuration','control','clipboard','custom'];
 for(const scope of base)list.append(devicePermissionLabel(device,scope,scopeLabels[scope],scope+'-permission'));
 if(remoteConnection.fileTransfer||device.scopes.includes('file-transfer')){
  list.append(devicePermissionLabel(device,'file-transfer','File Transfer','file-transfer-permission'));
 }
 if(installedModules['remote-input']||device.scopes.includes('remote-input')){
  list.append(devicePermissionLabel(device,'remote-input','Remote Input','remote-input-permission'));
 }
 if(device.realm!=='http'||device.scopes.includes('remote-mic'))list.append(devicePermissionLabel(device,'remote-mic','Remote Microphone','remote-mic-permission'));
 if(device.realm!=='http'&&device.scopes.includes('control')&&device.scopes.includes('configuration')){
  list.append(devicePermissionLabel(device,'integrations','Manage external integrations','integrations-permission',
   'Allow {name} to issue automation credentials for permitted actions and switch integrations on or off globally?'));
 }
 if(['control','configuration','custom'].every(k=>device.scopes.includes(k))){
  list.append(devicePermissionLabel(device,'automation','Apps and automation','automation-permission',
   'Allow {name} to launch installed apps, create routines and run actions unattended?'));
 }
 if(device.realm==='https'&&device.scopes.includes('automation')){
  list.append(devicePermissionLabel(device,'open-path','Open PC paths','open-path-permission',
    'Allow {name} to specify absolute PC paths and open files and folders unattended? Grant this only to a trusted device.'));
 }
 list.append(devicePermissionLabel(device,'steam-view','View Steam library and downloads','steam-view-permission'));
 if(device.scopes.includes('steam-view')){
 list.append(devicePermissionLabel(device,'steam-downloads','Control Steam downloads','steam-downloads-permission'));
 list.append(devicePermissionLabel(device,'steam-install','Install Steam games','steam-install-permission'));
 list.append(devicePermissionLabel(device,'steam-uninstall','Uninstall Steam games','steam-uninstall-permission'));
 }
 if(streaming)list.append(streaming);
 details.append(list);
 item.append(details);
 return item;
}
function remoteStreamingPermission(){
 const {status,devices}=remoteConnection;
 const realms=new Set(Object.entries(status).filter(([,row])=>row.state==='Active')
   .map(([kind])=>kind==='http'?'http':'https'));
 const paired=devices.filter(device=>realms.has(device.realm||'https'));
 if(paired.some(device=>device.scopes.includes('streaming')))return 'ready';
 return paired.length?'grant':'pair';
}
$('remotePairToggle')?.addEventListener('click',()=>{
 const panel=$('remotePairDevice');
 if(!panel)return;
 panel.open=true;
 if(!resetPairPermissions.connection)resetPairPermissions();
 $('remotePairToggle').setAttribute('aria-expanded','true');
 revealContext(panel,{initial:true});
 const target=$('remotePairConnection');
 if(target&&!target.disabled)target.focus({preventScroll:true});
 else $('remoteInvite')?.focus({preventScroll:true});
});
$('remotePairDevice')?.addEventListener('toggle',()=>{
 $('remotePairToggle')?.setAttribute('aria-expanded',String($('remotePairDevice').open));
});
