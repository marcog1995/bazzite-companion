const SERVICE_LABELS={
 'sshd.service':'OpenSSH server',
 'sshd.socket':'OpenSSH socket activation',
 'ydotool.service':'ydotool · Clipboard and input',
 'plugin_loader.service':'Decky Loader',
 'display-manager.service':'Display manager',
 'systemd-logind.service':'Session and power management',
 'firewalld.service':'Firewall',
 'NetworkManager.service':'NetworkManager',
 'bluetooth.service':'Bluetooth',
 'systemd-udevd.service':'Device management',
 'dbus.service':'D-Bus · App and system messaging',
 'steamos-manager.service':'SteamOS Manager',
 'pipewire.service':'PipeWire audio engine',
 'pipewire-pulse.service':'PipeWire audio compatibility',
 'wireplumber.service':'WirePlumber audio policy',
 'pulseaudio.service':'PulseAudio',
 'plasma-kwin_wayland.service':'Plasma compositor (Wayland)',
 'plasma-kwin_x11.service':'Plasma compositor (X11)',
 'bcm-ydotoold.service':'ydotool · Clipboard and input',
 'bcm-keyboard-hotkeys.service':'Keyboard shortcuts',
 'bcm-controller-steam.service':'Steam Controller shortcuts',
 'bcm-controller-gamepads.service':'Gamepad shortcuts',
 'bcm-remote.service':'Remote service',
};
const ALTERNATIVE_SERVICE_PAIRS=[
 ['system:sshd.service','system:sshd.socket'],
 ['system:ydotool.service','system:bcm-ydotoold.service'],
 ['system:plugin_loader.service','user:plugin_loader.service'],
 ['user:pipewire-pulse.service','user:pulseaudio.service'],
 ['user:plasma-kwin_wayland.service','user:plasma-kwin_x11.service'],
];
const RUNNING_SERVICE_STATES=['active','reloading','refreshing'];
const SERVICE_SCOPE_LABELS={system:'System',user:'User'};

function renderServiceStatus(state,scope=''){
 const status=state==='unknown'?'Status unavailable':state[0].toUpperCase()+state.slice(1);
 const style=RUNNING_SERVICE_STATES.includes(state)?'success':state==='failed'?'error':'dim';
 return `<strong class="${style}">${esc(scope?scope+' · '+status:status)}</strong>`;
}

function dependencyRow(entry){
 const stateKey=dependencyStateKey(entry);
 const statusLabel=dependencyStateLabel(entry);
 const parts=[entry.note,entry.detail].filter(Boolean);
 const features=entry.featureLabels||entry.features||[];
 const assoc=entry.capability||(features.length?'Features: '+features.join(', '):'');
 const details=[parts.join(' '),assoc].filter(Boolean).join(' · ');
 return `<li data-dependency="${esc(entry.id)}" data-status="${esc(entry.status)}" data-state="${esc(stateKey)}" data-requirement="${esc(entry.requirement)}"><span><strong>${esc(entry.name)}</strong>${entry.package?` <small>${esc(entry.package)}</small>`:''}${details?`<small class="dependency-note">${esc(details)}</small>`:''}</span><span class="dependency-status ${esc(entry.status)}" data-state-label="${esc(stateKey)}">${esc(statusLabel)}</span></li>`;
}
function dependencyGroup(id,label,entries,open,emptyText,prefix=''){
 const rows=entries.map(entry=>dependencyRow(entry)).join('');
 const key=prefix?id+':'+prefix:id;
 return `<details class="dependency-group" data-dependency-group="${esc(key)}" data-default-open="${open?'1':'0'}" ${open?'open':''}><summary>${esc(label)} <span class="mini-note">(${entries.length})</span></summary>${rows?`<ul class="dependency-list">${rows}</ul>`:`<p class="mini-note" style="padding:0 10px 7px;margin:0">${esc(emptyText)}</p>`}</details>`;
}
function renderDependencyInventory(report,rootId='dependencyInventory'){
 const root=$(rootId);
 if(!root)return;
 const entries=Array.isArray(report?.entries)?report.entries:[];
 if(!entries.length){root.innerHTML='<p class="dim">Dependency information is unavailable.</p>';return;}
 const missingRequired=entries.filter(entry=>entry.requirement==='required'&&entry.status==='missing'&&!['failed','configuration-required','disabled'].includes(dependencyStateKey(entry)));
 const pendingRemoval=entries.filter(entry=>entry.status==='pending-removal');
 const pendingInstall=entries.filter(entry=>entry.status==='pending-install');
 const configuration=entries.filter(entry=>dependencyStateKey(entry)==='configuration-required');
 const failed=entries.filter(entry=>dependencyStateKey(entry)==='failed');
 const disabled=entries.filter(entry=>dependencyStateKey(entry)==='disabled');
 const installedRequired=entries.filter(entry=>entry.requirement==='required'&&entry.status==='installed');
 const optional=entries.filter(entry=>entry.requirement!=='required'&&!['pending-install','pending-removal','configuration-required','failed','disabled'].includes(dependencyStateKey(entry)));
 const prefix=rootId==='dependencyInventory'?'':'install';
 const badge=$('installDependencyBadge');
 if(badge){
  const summary=report?.summary||{};
  const text=(missingRequired.length||pendingRemoval.length)?`${missingRequired.length+pendingRemoval.length} need repair`:
   pendingInstall.length?`${pendingInstall.length} pending reboot`:
   failed.length?`${failed.length} failed`:
   summary.installedRequired!==undefined?`${summary.installedRequired} of ${summary.required||0} ready`:'Checked';
  setBadge(badge,text,(missingRequired.length||pendingRemoval.length||failed.length)?'danger':pendingInstall.length?'warning':'success');
 }
 root.innerHTML=`<div class="dependency-summary" role="status"><span class="chip ${missingRequired.length?'bad':'ok'}">Missing required · ${missingRequired.length}</span><span class="chip ${pendingRemoval.length?'bad':'ok'}">Pending removal · ${pendingRemoval.length}</span><span class="chip ${pendingInstall.length?'bad':'ok'}">Pending install · ${pendingInstall.length}</span><span class="chip">Installed required · ${installedRequired.length}</span><span class="chip">Optional · ${optional.length}</span>${configuration.length?`<span class="chip bad">Configuration required · ${configuration.length}</span>`:''}${failed.length?`<span class="chip bad">Failed · ${failed.length}</span>`:''}${disabled.length?`<span class="chip">Disabled · ${disabled.length}</span>`:''}</div>`+
  dependencyGroup('missing','Missing (required)',missingRequired,missingRequired.length>0,'All required dependencies are installed.',prefix)+
  dependencyGroup('pending-removal','Pending removal — reboot required',pendingRemoval,pendingRemoval.length>0,'No dependencies are scheduled for removal.',prefix)+
  dependencyGroup('pending-install','Pending installation — reboot required',pendingInstall,pendingInstall.length>0,'No dependencies are waiting for a reboot.',prefix)+
  dependencyGroup('configuration-required','Configuration required',configuration,configuration.length>0,'No dependencies require configuration.',prefix)+
  dependencyGroup('failed','Failed',failed,failed.length>0,'No dependencies have failed checks.',prefix)+
  dependencyGroup('disabled','Disabled',disabled,disabled.length>0,'No dependencies are disabled.',prefix)+
  dependencyGroup('installed','Installed',installedRequired,false,'No required dependencies are installed yet.',prefix)+
  dependencyGroup('optional','Optional',optional,false,'No optional dependencies are listed.',prefix);
 applyDetailsState(root);
}
function serviceDisplayModel({dependencies=[],managed=[]}={}){
 const runningUnits=new Set([...dependencies,...managed]
  .filter(({state})=>RUNNING_SERVICE_STATES.includes(state))
  .map(({scope,unit})=>scope+':'+unit));
 const unusedAlternatives=new Set();
 for(const [first,second] of ALTERNATIVE_SERVICE_PAIRS){
  if(runningUnits.has(first))unusedAlternatives.add(second);
  if(runningUnits.has(second))unusedAlternatives.add(first);
 }
 const buses=dependencies.filter(({unit})=>unit==='dbus.service');
 const filter=services=>services
  .filter(({unit,scope,state})=>state!=='inactive'||!unusedAlternatives.has(scope+':'+unit))
  .filter((service,index,list)=>!(service.unit==='dbus.service'&&buses.length>1&&service!==buses[0]));
 return {buses,managed:filter(managed),dependencies:filter(dependencies)};
}
function serviceDisplayLabel(service,buses){
 const {unit,scope}=service;
 const combinedBus=unit==='dbus.service'&&buses.length>1;
 const label=SERVICE_LABELS[unit]||(/^gamescope-session(?:-plus)?@/.test(unit)?'Gamescope · Game Mode':unit);
 const scopeLabel=combinedBus?'System and user':SERVICE_SCOPE_LABELS[scope];
 const status=combinedBus&&buses.some(bus=>bus.state!==service.state)
  ?`<span class="service-statuses">${buses.map(bus=>renderServiceStatus(bus.state,SERVICE_SCOPE_LABELS[bus.scope])).join('')}</span>`
  :renderServiceStatus(service.state);
 return {label,scopeLabel,status};
}
function renderServices({dependencies=[],managed=[]}={}){
 const model=serviceDisplayModel({dependencies,managed});
 for(const [id,services,empty] of [
  ['managedServices',model.managed,'No Manager services installed.'],
  ['dependencyServices',model.dependencies,'No system dependencies detected.'],
 ]){
  const rows=services.map(service=>{
   const {label,scopeLabel,status}=serviceDisplayLabel(service,model.buses);
   return `<li><span><strong>${esc(label)}</strong><small>${esc(service.unit)} · ${esc(scopeLabel)}</small></span>${status}</li>`;
  }).join('');
  $(id).innerHTML=rows?`<ul class="service-list">${rows}</ul>`:`<p class="dim">${empty}</p>`;
 }
 $('restartManagedServices').disabled=!managed.length;
}
const SYSTEM_FEATURE_ROWS=[
 ['clipboard','Clipboard','Read, write and send text using Bazzite Companion controls.'],
 ['system-audio','System Audio','Switch audio devices and control volume and media.'],
 ['display-hdr','Displays & HDR','Save and apply display layouts and HDR settings.'],
 ['system-power','System & Power','Use power, lock and related system actions.'],
 ['system-session','System & Session Control','Switch between Desktop Mode and Game Mode.'],
 ['system-controls','System Controls','Control Bluetooth, Wi-Fi and supported system settings.'],
 ['steam-controls','Steam Controls','Use Steam and Gamescope actions.'],
 ['display-manager','Display Manager Recovery','Advanced recovery integration; this does not restart the session automatically.'],
];
const REMOTE_FEATURE_ROWS=[
 ['remote-input','Remote Input','Use a pointer, keyboard or gamepad without streaming.'],
 ['remote-streaming','Remote Streaming','Stream the PC and recover its saved display layout.'],
 ['remote-clipboard','Remote Clipboard','Use clipboard tools from authorized remote devices.'],
 ['file-transfer','File Transfer','Send files to and from authorized devices.'],
];
const INPUT_METHOD_ROWS=[
 ['controller-input','Controller Input','Use controller mappings to run Bazzite Companion actions.'],
 ['keyboard-shortcuts','Keyboard Shortcuts','Use configured keyboard shortcuts to run Bazzite Companion actions.'],
 ['ssh-commands','SSH Commands','Run registered Bazzite Companion actions from an SSH client.'],
];
const pendingFeatures = new Set();
const featureDisableWarnings = {
 'bcm-remote':'Pause remote access? Bazzite Companion closes any active stream and restores the display layout.',
 'remote-streaming':'Pause Remote Streaming? Bazzite Companion ends the stream and restores the display layout.',
 'controller-input':'Pause Controller Input? This also pauses Wake on Controller detection.'
};
function renderFeatureRows(containerId,rows,s){
 const root=$(containerId);
 const stamp=JSON.stringify(rows.map(([key])=>[s.componentState?.[key],s.interfaces?.[key],pendingFeatures.has(key)]));
 if(root.dataset.stamp===stamp)return;
 root.dataset.stamp=stamp;
 const focused=root.contains(document.activeElement)?document.activeElement?.dataset.feature:'';
 const nodes=rows.map(([key,name,description])=>{
  const info=s.componentState?.[key];
  const desired=Boolean(info?.installed&&(info.desired??info.enabled));
  const declaredState=info?.state||info?.status;
  const missing=info?.health==='missing-dependencies'||declaredState==='missing';
  const pending=info?.health==='pending-reboot'||declaredState==='pending-install';
  const pendingRemoval=declaredState==='pending-removal';
  const configuration=declaredState==='configuration-required';
  const failed=declaredState==='failed';
  const unavailable=desired&&!info?.enabled&&!info?.stateLabel&&info?.health!=='disabled'&&!declaredState;
  const runtime=key==='bcm-remote'?s.interfaces?.[key]:'';
  const fallbackState=!info?.installed?'Not installed':missing?'Needs attention':pending?'Pending installation — reboot required':pendingRemoval?'Pending removal — reboot required':
   configuration?'Configuration required':failed?'Failed':unavailable?'Unavailable':
   key==='decky'?'Installed':!desired||declaredState==='disabled'?'Disabled':runtime==='Running'?'Running':
   runtime==='Stopped'?'Enabled · stopped':'Installed';
  const declaredLabel=declaredState==='missing'&&!info?.installed?'Not installed':info?.stateLabel||DEPENDENCY_STATE_LABELS[declaredState];
  const state=unavailable?'Unavailable':declaredLabel||fallbackState;
  const row=document.createElement('div');row.className='feature-row';
  const title=document.createElement('strong');title.textContent=name;title.title=description;
  const status=document.createElement('span');status.className='feature-status';
  status.dataset.state=missing||unavailable||failed||configuration?'attention':info?.enabled||info?.state==='installed'?'enabled':'idle';
  status.textContent=pendingFeatures.has(key)?'Applying…':state;
  if(missing)status.title='Missing host tools: '+(info.missing||[]).join(', ');
  else if(pending)status.title='Reboot required to activate: '+(info.pending||[]).join(', ');
  else if(pendingRemoval)status.title='Scheduled for removal in the next deployment: '+(info.pendingRemoval||[]).join(', ');
  else if(unavailable)status.title='Enable the required feature to use this option.';
  else if(desired&&runtime&&runtime!=='Running')status.title=runtime;
  row.append(title,status);
  if(!info?.installed||key==='decky')return row;
  const toggle=document.createElement('input');toggle.type='checkbox';toggle.checked=desired;
  toggle.dataset.feature=key;toggle.setAttribute('role','switch');toggle.setAttribute('aria-label',name);
  toggle.disabled=pendingFeatures.has(key)||(missing&&!desired);
  toggle.addEventListener('change',()=>run(async()=>{
   const enabled=toggle.checked;
   if(!enabled&&featureDisableWarnings[key]&&!confirm(featureDisableWarnings[key])){
    toggle.checked=desired;
    return;
   }
   pendingFeatures.add(key);
   toggle.disabled=true;
   status.textContent='Applying…';
   try{
    const result=await api('/api/components/activation',{feature:key,enabled,confirmed:true});
    if(result.jobToken)await watchComponentOperation(result,name,{refresh:false});
    else notify(name+(enabled?' enabled.':' disabled.'));
   }catch(error){
    toggle.checked=desired;
    notify(error.message,true);
   }finally{
    pendingFeatures.delete(key);
    delete root.dataset.stamp;
    toggle.disabled=missing&&!desired;
    status.textContent=state;
    await loadState();
   }
  }));
  row.append(toggle);
  return row;
 });
 root.replaceChildren(...nodes);
 if(focused)root.querySelector(`[data-feature="${CSS.escape(focused)}"]`)?.focus({preventScroll:true});
}
function renderComponentManagement(s){
 renderFeatureRows('systemFeatureSettings',SYSTEM_FEATURE_ROWS,s);
 renderFeatureRows('interfaceSettings',[
  ['bcm-remote','Remote','Host the paired web app.'],
  ['decky','Decky Plugin','Edit mappings in Steam Game Mode.'],
 ],s);
 $('remoteFeatureSettingsPanel').hidden=!s.componentState?.['bcm-remote']?.installed;
 renderFeatureRows('remoteFeatureSettings',REMOTE_FEATURE_ROWS,s);
 renderFeatureRows('inputMethodSettings',INPUT_METHOD_ROWS,s);
}
