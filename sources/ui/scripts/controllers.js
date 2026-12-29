const STEAM_BTNS=['QAM','L4','L5','R4','R5','LB','RB','LT','RT','L3','R3','VIEW','MENU','A','B','X','Y','DPAD_UP','DPAD_DOWN','DPAD_LEFT','DPAD_RIGHT'];
const GAMEPAD_BTNS=['MOD','MENU','L1','R1','L2','R2','L3','R3','A','B','X','Y','DPAD_UP','DPAD_DOWN','DPAD_LEFT','DPAD_RIGHT'];
const buttonsFor=which=>which==='steam'?STEAM_BTNS:GAMEPAD_BTNS;
const BUTTON_SYMBOLS={
 steam:{QAM:['⋯','Quick Access'],VIEW:['▱','View'],MENU:['≡','Menu'],L4:['L4','Rear'],L5:['L5','Rear'],R4:['R4','Rear'],R5:['R5','Rear'],LB:['LB','Bumper'],RB:['RB','Bumper'],LT:['LT','Trigger click'],RT:['RT','Trigger click'],L3:['L3','Left stick click'],R3:['R3','Right stick click']},
 dualsense:{MOD:['⫶','Create'],MENU:['≡','Options'],L1:['L1','Shoulder'],R1:['R1','Shoulder'],L2:['L2','Trigger'],R2:['R2','Trigger'],L3:['L3','Left stick click'],R3:['R3','Right stick click'],A:['✕','Cross'],B:['◯','Circle'],X:['□','Square'],Y:['△','Triangle']},
 dualshock4:{MOD:['↗','Share'],MENU:['≡','Options'],L1:['L1','Shoulder'],R1:['R1','Shoulder'],L2:['L2','Trigger'],R2:['R2','Trigger'],L3:['L3','Left stick click'],R3:['R3','Right stick click'],A:['✕','Cross'],B:['◯','Circle'],X:['□','Square'],Y:['△','Triangle']},
 xbox:{MOD:['▣','View'],MENU:['≡','Menu'],L1:['LB','Bumper'],R1:['RB','Bumper'],L2:['LT','Trigger'],R2:['RT','Trigger'],L3:['L3','Left stick click'],R3:['R3','Right stick click']}
};
function buttonGlyph(button,which,symbol){
 return bcmSvgGlyph(which,button,25);
}
function buttonVisual(button,which){
 const arrow={DPAD_UP:['↑','D-pad'],DPAD_DOWN:['↓','D-pad'],DPAD_LEFT:['←','D-pad'],DPAD_RIGHT:['→','D-pad']};
 return (BUTTON_SYMBOLS[which]||{})[button]||arrow[button]||[button,'Button'];
}
const physicalName=(button,which)=>buttonVisual(button,which).join(' ');
const displayButtons=items=>items.map(x=>physicalName(x,controllerKind)).join(' + ');
function controllerActions(){return aliasOptions().map(x=>x.id)}
function unavailableActionOption(id,choices){
 return id&&!choices.includes(id)?`<option value="${esc(id)}" selected>Unavailable until component is installed · ${esc(id)}</option>`:'';
}
function controllerButtonOptions(buttons,chosen,optional=false){
 return (optional?'<option value="">None</option>':'')+buttons.map(key=>{
   const [symbol,label]=buttonVisual(key,controllerKind);
   return `<option value="${esc(key)}" ${key===chosen?'selected':''}>${esc(label==='Button'?symbol:label+' · '+symbol)}</option>`;
 }).join('');
}
function chordOverlapWarnings(bindings){
 const enabled=bindings.filter(b=>b.enabled!==false);
 const list=[];
 for(const pair of enabled.filter(b=>b.buttons.length===2)){
  const a=new Set(pair.buttons);
  for(const triple of enabled.filter(b=>b.buttons.length===3)){
   if(pair.buttons.every(k=>triple.buttons.includes(k))){
    list.push(`${pair.name||pair.buttons.join(' + ')} / ${triple.name||triple.buttons.join(' + ')}`);
   }
  }
 }
 return [...new Set(list)];
}
function updateControllerOverlap(){
 const dest=$('controllerOverlapNote');if(!dest)return;
 const rows=[...document.querySelectorAll('[data-crow]')].map(row=>({
  name:row.querySelector('[data-f="name"]').value,
  buttons:[...row.querySelectorAll('[data-button-slot]')].map(s=>s.value).filter(Boolean),
  enabled:row.querySelector('[data-f="enabled"]').checked
 }));
 const overlaps=chordOverlapWarnings(rows);dest.hidden=!overlaps.length;
 dest.className='chord-warning';
 dest.textContent=overlaps.length?`Overlapping shortcuts: ${overlaps.join('; ')}. The three-button combination takes priority when completed before the two-button hold expires; shared pairs have a minimum 650 ms decision window.`:'';
}
function minHoldForAction(id){return aliasTargets().find(target=>'target:'+target.target===id)?.minHoldMs??100}
function filterMappings(kind,reset=false){
 const search=$(kind+'Search'),filter=$(kind+'Filter'),rows=$(kind+'Rows').children;
 if(reset){search.value='';filter.value=''}
 const query=search.value.trim().toLowerCase();
 let count=0;
 for(const row of rows){
  const enabled=row.querySelector('[data-f="enabled"]').checked;
  const text=[row.querySelector('summary').textContent,row.querySelector('.mapping-symbols')?.title,...Array.from(row.querySelectorAll('input,option:checked'),el=>el.textContent||el.value)].join(' ');
  row.hidden=Boolean(filter.value&&enabled!==(filter.value==='on'))||!text.toLowerCase().includes(query);
  if(!row.hidden)count++;
 }
 $(kind+'Matches').textContent=count+' of '+rows.length;
}
for(const kind of ['controller','keyboard']){
 $(kind+'Search').oninput=$(kind+'Filter').onchange=()=>filterMappings(kind);
 $(kind+'Rows').addEventListener('change',event=>{
  if(event.target.matches('[data-f="enabled"]')&&$(kind+'Filter').value)filterMappings(kind);
 });
}
function renderController(openIndex=-1){
 $('controllerInstallStatus').textContent=controller.installed?'Configuration installed':'Editing package defaults';
 const opts=controllerActions(),buttons=controller.buttons||buttonsFor(controllerKind);
 $('controllerRows').innerHTML=controller.bindings.map((b,i)=>`<details class="controller-card" data-crow="${i}" data-details-key="controller-row:${esc(controllerKind)}:${esc(b.sync_id||b.name||i)}" data-default-open="0" ${i===openIndex?'open':''}><summary><span class="controller-summary"><strong>${esc(b.name||b.action)}</strong><small><span class="mapping-symbols" aria-label="${esc(displayButtons(b.buttons))}" title="${esc(displayButtons(b.buttons))}">${b.buttons.map(key=>buttonGlyph(key,controllerKind)).join(' + ')}</span> · <span data-shortcut-action>${esc(actionLabel(b.action))}</span>${b.enabled===false?' · Disabled':''}</small></span></summary><div class="controller-card-body"><div class="controller-edit-grid"><div class="field"><label>Shortcut name</label><input data-f="name" aria-description="Up to 100 characters" value="${esc(b.name??b.action)}"></div><div class="field"><label>Action</label><select data-f="action">${unavailableActionOption(b.action,opts)}${opts.map(id=>`<option value="${esc(id)}" ${id===b.action?'selected':''}>${esc(actionLabel(id))}</option>`).join('')}</select></div></div><div class="field"><label>Button combination</label><div class="controller-button-slots">${[0,1,2].map(slot=>`<label><small>Button ${slot+1}${slot===2?' (optional)':''}</small><select data-button-slot="${slot}">${controllerButtonOptions(buttons,b.buttons[slot]||'',slot===2)}</select></label>`).join('')}</div></div><div class="controller-edit-grid"><div class="field"><label>Hold time (ms)</label><input data-f="hold_ms" type="number" min="100" max="15000" value="${b.hold_ms}"></div><div class="field"><label>Cooldown (ms)</label><input data-f="cooldown_ms" type="number" min="0" max="60000" value="${b.cooldown_ms??0}"></div></div><div class="controls"><label><input data-f="enabled" type="checkbox" ${b.enabled!==false?'checked':''}> Enabled</label><button class="btn tiny warning" data-cdel="${i}">Delete shortcut</button></div></div></details>`).join('');
 document.querySelectorAll('[data-crow]').forEach((row,i)=>wireShortcutName(row,controller.bindings[i]));
 document.querySelectorAll('[data-cdel]').forEach(el=>el.onclick=()=>{
   readController();const idx=Number(el.dataset.cdel);controller.bindings.splice(idx,1);changedSections.add('controller-mappings');
   renderController(-1);
 });
 document.querySelectorAll('[data-crow] [data-f="action"]').forEach(sel=>sel.onchange=()=>{
   const req=minHoldForAction(sel.value);
   if(req>100){
     const hold=sel.closest('[data-crow]').querySelector('[data-f="hold_ms"]');
     hold.value=Math.max(req,Number(hold.value)||0);
   }
 });
 document.querySelectorAll('[data-button-slot]').forEach(sel=>sel.onchange=()=>{
   const parent=sel.closest('[data-crow]');const values=[...parent.querySelectorAll('[data-button-slot]')].map(el=>el.value).filter(Boolean);
   if(new Set(values).size!==values.length){notify('Use a different physical button in each slot.',true);sel.value='';if(Number(sel.dataset.buttonSlot)<2)sel.value=controller.bindings[Number(parent.dataset.crow)].buttons[Number(sel.dataset.buttonSlot)]||'';}
   updateControllerOverlap();
 });
 updateControllerOverlap();
 applyDetailsState($('controllerRows'));
 filterMappings('controller',openIndex>=0);
}
document.addEventListener('input',e=>{if(e.target.closest?.('#controllerRows'))updateControllerOverlap()});
document.addEventListener('change',e=>{if(e.target.closest?.('#controllerRows'))updateControllerOverlap()});
function readController(){if(!controller)return;controller.bindings=[...document.querySelectorAll('[data-crow]')].map(row=>{
 const get=key=>row.querySelector(`[data-f="${key}"]`);
 const current=controller.bindings[Number(row.dataset.crow)];
 return Object.assign(current,{name:get('name').value.trim(),
   buttons:[...row.querySelectorAll('[data-button-slot]')].map(x=>x.value).filter(Boolean),
   action:get('action').value,hold_ms:Number(get('hold_ms').value),
   cooldown_ms:Number(get('cooldown_ms').value),enabled:get('enabled').checked});
 });}
$('wakeGameMode').onchange=event=>run(async()=>{
 const control=event.target,enabled=control.checked;
 if(wakeLoading||wakeBusy){control.checked=!enabled;return;}
 if(enabled&&!await bcmCompanion.ask('A controller wake or an enabled controller reconnecting within six seconds after resume can end the Plasma session and start Game Mode, even when Plasma is locked. Open apps and unsaved work may be lost. Enable this option?')){
  control.checked=false;return;
 }
 control.disabled=true;
 try{
  await api('/api/controller/wake/session',{enabled,confirmed:true});
  await loadWakeDevices();
 }
 catch(error){control.checked=!enabled;control.disabled=false;throw error;}
});
let wakeBusy=false,wakeLoading=false;
const DETECTED_CLASSIFICATIONS=[
 ['Automatic','Automatic'],
 ['Controller','Controller'],
 ['Wireless Receiver','Wireless Receiver'],
 ['Mouse','Mouse'],
 ['Keyboard','Keyboard'],
 ['Audio Device','Audio Device'],
 ['Other Device','Other Device'],
 ['Generic Device','Generic Device'],
];
function deviceConnected(device){return !(device.present===false||device.connected===false||device.state==='Disconnected');}
function deviceEffectiveClassification(classification){return classification||'Other Device';}
function deviceIdentity(device){
 const id=String(device.id||'');
 const short=id.length>12?id.slice(0,6)+'…'+id.slice(-4):id;
 return [device.location?String(device.location):'',short?'ID '+short:''].filter(Boolean).join(' · ');
}
function deviceNamesForMatch(device){
 return [device.name,device.originalName,device.alias,...(Array.isArray(device.names)?device.names:[]),...(Array.isArray(device.usbModel)?device.usbModel:[])]
  .filter(Boolean).map(item=>String(item).toLowerCase());
}
function batteryForDevice(device,allDevices){
 if(device.classification!=='Controller'||!Array.isArray(lastBatteries)||!lastBatteries.length)return null;
 const hasId=row=>Object.prototype.hasOwnProperty.call(row,'deviceId');
 const direct=lastBatteries.filter(row=>hasId(row)&&row.deviceId===device.id);
 if(direct.length)return direct.length===1?direct[0]:null;
 if(lastBatteries.some(hasId))return null;
 const names=deviceNamesForMatch(device);if(!names.length)return null;
 const matches=lastBatteries.filter(battery=>{
  const batteryNames=[battery.name,battery.model].filter(Boolean).map(item=>String(item).toLowerCase());
  return batteryNames.some(name=>names.includes(name));
 });
 if(matches.length!==1)return null;
 const battery=matches[0];
 const batteryNames=[battery.name,battery.model].filter(Boolean).map(item=>String(item).toLowerCase());
 const candidates=allDevices.filter(other=>deviceNamesForMatch(other).some(name=>batteryNames.includes(name)));
 if(candidates.length!==1)return null;
 return battery;
}
function deviceBatteryHTML(device,allDevices){
 const battery=batteryForDevice(device,allDevices);if(!battery)return '';
 const level=batteryLevelText(battery);
 const status=batteryStatusText(battery);
 const low=isLowBattery(battery);
 const charging=battery.status==='Charging'||battery.status==='Full';
 const label='Battery: '+level+(status?' · '+status:'')+(low?' · Low battery':'');
 return '<span class="badge '+(charging?'success':low?'warning':'neutral')+'" data-device-battery'+(low?' data-battery-low="1"':'')+'>'+esc(label)+(Number.isInteger(battery.capacity)?
  '<meter min="0" max="100" low="16" optimum="100" aria-label="Battery level" value="'+battery.capacity+'"></meter>':'')+'</span>';
}
function classificationControl(device){
 if(!device.canClassify)return '<div class="device-row-classify"><span class="field-label">Device Type</span><span class="mini-note classification-static">Automatic</span></div>';
 const selected=device.manualClassification?(device.deviceTypeOverride||device.classification):'Automatic';
 const detectedLabel=device.detectedCategory==='Controllers'?'Controller':device.detectedCategory==='Wireless Receivers'?'Wireless Receiver':'Uncategorized';
 const detectedHint='Automatic ('+detectedLabel+')';
 const opts=DETECTED_CLASSIFICATIONS.filter(([v])=>v!=='Generic Device'||selected==='Generic Device');
 return '<label class="device-row-classify"><span class="field-label">Device Type</span><select aria-label="Classification for '+esc(device.name)+
  '" data-wake-classify="'+esc(device.id)+'">'+opts.map(([value,label])=>
   '<option value="'+esc(value)+'"'+(selected===value?' selected':'')+'>'+esc(value==='Automatic'?detectedHint:label)+'</option>').join('')+
  '</select></label>';
}
function controllerGroups(devices){
 const groups=new Map(devices.map(device=>[device.id,{device,children:[]}]));
 for(const device of devices){
  const receiver=groups.get(device.receiverId);
  if(device.connection!=='Wireless'||receiver?.device.connection!=='Wireless receiver')continue;
  receiver.children.push(device);
  groups.delete(device.id);
 }
 return [...groups.values()];
}
let detectedDeviceFilter='all';
function matchesDeviceFilter(device){
 if(detectedDeviceFilter==='connected')return deviceConnected(device);
 if(detectedDeviceFilter==='wake')return Boolean(device?.enabled||device?.hardwareEnabled);
 return true;
}
document.querySelectorAll('#detectedDeviceFilters [data-device-filter]').forEach(btn=>{
 btn.addEventListener('click',()=>{
  detectedDeviceFilter=btn.dataset.deviceFilter||'all';
  document.querySelectorAll('#detectedDeviceFilters [data-device-filter]').forEach(other=>{
   const active=other===btn;
   other.classList.toggle('primary',active);
   other.setAttribute('aria-pressed',String(active));
  });
  if(lastWakePayload)renderDetectedDevices(lastWakePayload);
 });
});
function renderDetectedDevices(payload){
 lastWakePayload=payload;
 const allControllers=payload.devices.filter(device=>device.classification==='Controller');
 const physical=allControllers.filter(d=>d.connection!=='Wireless receiver');
 const allOthers=payload.devices.filter(device=>device.classification!=='Controller');
 const controllers=detectedDeviceFilter==='all'?allControllers:allControllers.filter(device=>{
  if(matchesDeviceFilter(device))return true;
  if(device.connection==='Wireless receiver'){
   return allControllers.some(child=>child.connection==='Wireless'&&child.receiverId===device.id&&matchesDeviceFilter(child));
  }
  return false;
 });
 const others=detectedDeviceFilter==='all'?allOthers:allOthers.filter(matchesDeviceFilter);
 $('detectedCount').textContent=physical.length+(physical.length===1?' controller':' controllers');
 const infoList=rows=>'<dl class="device-info-list">'+rows.filter(([,value])=>value!==undefined&&value!==null&&String(value)!=='')
  .map(([label,value])=>'<div><dt>'+esc(label)+'</dt><dd>'+esc(value)+'</dd></div>').join('')+'</dl>';
 const renderDevice=device=>{
  const connected=deviceConnected(device);
  const effective=deviceEffectiveClassification(device.classification);
  const audio=device.audio||{};
  let audioHTML='';
  if(audio.supported||audio.note||audio.enabled){
   const isBtHid=audio.transport==='bluetooth'&&audio.mode==='bluetooth_hid';
   const notes=[];
   if(audio.note)notes.push(audio.note);
   if(isBtHid&&audio.available&&
       !notes.some(note=>note.toLowerCase().includes('headphone jack'))){
    notes.push('Routes audio output (3.5 mm headphone jack or built-in speaker) over Bluetooth through a managed PipeWire output, without blocking gamepad input.');
   }
   if(device.classification!=='Controller')notes.push('Classify this device as a Controller to configure controller audio output.');
   else if(audio.supported&&!audio.available&&!audio.note){
    if(device.connection==='Bluetooth'&&audio.mode==='bluetooth_hid'){
     notes.push('The Bluetooth controller audio device was not detected. Reconnect the controller over Bluetooth.');
    }else if(device.connection==='Bluetooth'&&audio.transport==='bluetooth'){
     notes.push('DualShock 4 audio output is available over USB only (not supported over Bluetooth on Linux).');
    }else{
     notes.push(device.connection==='Bluetooth'?'Audio output is available over USB only (not supported over Bluetooth on Linux).':'No Linux audio output was detected for this USB controller.');
    }
   }
   const canConfigure=device.classification==='Controller'&&audio.supported&&audio.available;
   let rowsHTML='';
   if(canConfigure){
    const currentTarget=['auto','jack','speaker'].includes(audio.outputTarget)?audio.outputTarget:'auto';
    const targetSelect=isBtHid&&audio.enabled?
     '<label class="device-audio-inline"><span>Output Target</span><select class="device-audio-select" aria-label="Output Target for '+esc(device.name)+
     '" data-controller-audio-target="'+esc(device.id)+'">'+
     '<option value="auto"'+(currentTarget==='auto'?' selected':'')+'>Auto</option>'+
     '<option value="jack"'+(currentTarget==='jack'?' selected':'')+'>3.5 mm Jack</option>'+
     '<option value="speaker"'+(currentTarget==='speaker'?' selected':'')+'>Built-in Speaker</option>'+
     '</select></label>':'';
    rowsHTML+='<div class="device-audio-row">'+
     '<label><input type="checkbox" role="switch" aria-label="Enable Audio Output for '+esc(device.name)+
     '" data-controller-audio="'+esc(device.id)+'"'+(audio.enabled?' checked':'')+'> Enable Audio Output</label>'+
     targetSelect+'</div>';
   }
   audioHTML='<details class="device-detail-section device-audio-details" data-device-detail-section="audio" data-device-details="audio" data-details-key="device-audio:'+esc(device.id)+'" data-default-open="0"><summary>Audio Configuration</summary>'+
    '<div class="device-audio-body">'+notes.map(note=>'<p class="mini-note">'+esc(note)+'</p>').join('')+
    rowsHTML+'</div></details>';
  }
  const technical=infoList([
   ['Hardware name',device.originalName||device.name],
   ['Stable device ID',device.id||''],
   ['USB model',Array.isArray(device.usbModel)&&device.usbModel.length?device.usbModel.join(':'):''],
   ['Detected inputs',Array.isArray(device.names)&&device.names.length?device.names.join(', '):''],
   ['Diagnostic',device.diagnostic||'']
  ]);
  const adapterRows=[
   ['Location',device.location||'Not reported']
  ];
  if(device.hubWake)adapterRows.push(['USB hub',[device.hubWake.name,device.hubWake.location].filter(Boolean).join(' · ')]);
  if(device.adapterSetup!==undefined)adapterRows.push(['Bluetooth wake setup',device.adapterSetup?'Available under Wake on Controller → Advanced Wake Settings':'Not available']);
  if(device.hardwareEnabled!==undefined&&device.hardwareEnabled!==null)adapterRows.push(['Hardware wake control',device.hardwareEnabled?'Enabled':'Disabled']);
  const classification=infoList([
   ['Automatic classification',device.automaticClassification||'Controller'],
   ['Manual override',device.manualClassification?'Yes':'No'],
   ['Effective classification',effective]
  ]);
  const identityParts=[];
  if(device.alias&&device.originalName&&device.alias!==device.originalName)identityParts.push('Detected as '+device.originalName);
  const identity=deviceIdentity(device);if(identity)identityParts.push(identity);
  if(Array.isArray(device.usbModel)&&device.usbModel.length)identityParts.push('USB '+device.usbModel.join(':'));
  const detailKey='device:'+device.id;
  const detailOpen=detailsState.get(detailKey)===true;
  const detailsId='device-details-'+device.id;
  const rename=device.present!==false?'<button class="btn tiny ghost rename-icon-button" type="button" data-wake-rename="'+esc(device.id)+
   '" data-name="'+esc(device.alias||device.name)+'" aria-label="Rename '+esc(device.name)+'" title="Rename controller"><svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M4 20h4l10.5-10.5-4-4L4 16v4z"/><path d="M13.5 5.5l4 4"/></svg></button>':'';
  return '<article class="wake-device device-row '+(connected?'is-connected':'')+'" data-device-id="'+esc(device.id)+'" data-classification="'+esc(device.classification)+'">'+
   '<div class="device-row-main"><div class="device-row-info"><div class="device-row-head"><div class="device-row-name">'+bcmCompanion.deviceSymbol(device).outerHTML+'<strong title="'+esc(device.name)+'">'+esc(device.name)+
   '</strong>'+rename+'</div></div>'+
   (payload.devices.some(other=>other.id!==device.id&&other.name===device.name)&&device.location?
    '<small>'+esc(device.location)+'</small>':'')+
   '<div class="device-row-meta"><span class="chip neutral" data-device-connection data-device-role>'+esc(device.connection||'Unknown')+'</span>'+
   '<span class="badge '+(connected?'success':'neutral')+'" data-device-state>'+esc(connected?'Connected':'Disconnected')+'</span>'+
   (device.state==='Error'?'<span class="badge error">Error</span>':'')+
   deviceBatteryHTML(device,payload.devices)+'</div>'+
   '</div>'+
   '<div class="device-row-controls">'+classificationControl(device)+
   '<button class="btn tiny device-details-toggle" type="button" data-device-details-toggle="'+esc(device.id)+
   '" aria-controls="'+esc(detailsId)+'" aria-expanded="'+(detailOpen?'true':'false')+'">Device details</button></div></div>'+
   '<details class="device-detail" id="'+esc(detailsId)+'" data-device-details="device" data-detail-key="'+esc(device.id)+'" data-details-key="'+esc(detailKey)+'" data-default-open="0"'+(detailOpen?' open':'')+'><summary class="device-detail-visually-hidden">Device details</summary><div class="device-detail-body">'+
   audioHTML+
   '<details class="device-detail-section device-secondary-details" data-device-detail-section="technical" data-device-details="technical" data-details-key="device-technical:'+esc(device.id)+'" data-default-open="0"><summary>Technical Device Info</summary><p class="mini-note device-identity-line" title="'+esc(identityParts.join(' · '))+'">'+esc(identityParts.join(' · '))+'</p><div>'+technical+'</div></details>'+
   '<details class="device-detail-section device-secondary-details" data-device-detail-section="adapter" data-device-details="adapter" data-details-key="device-adapter:'+esc(device.id)+'" data-default-open="0"><summary>Adapter Info</summary><div>'+infoList(adapterRows)+'</div></details>'+
   '<details class="device-detail-section device-secondary-details" data-device-detail-section="classification" data-device-details="classification" data-details-key="device-classification:'+esc(device.id)+'" data-default-open="0"><summary>Classification Details</summary><span class="badge '+(device.classification==='Controller'?'primary':'neutral')+'" data-device-classification>Effective: '+esc(effective)+'</span><div>'+classification+'</div></details>'+
   '</div></details></article>';
 };
 const sortDevices=list=>[...list].sort((a,b)=>(deviceConnected(b)?1:0)-(deviceConnected(a)?1:0)||String(a.name||'').localeCompare(String(b.name||'')));
 const orderedControllers=sortDevices(controllers);
 const cards=controllerGroups(orderedControllers).map(({device,children})=>{
  if(device.connection!=='Wireless receiver')return renderDevice(device);
  const state=deviceConnected(device)?'Connected':'Disconnected';
  const heading=children.length?children.map(renderDevice).join(''):
   device.steamReceiver?'<div class="device-row-name">'+bcmCompanion.symbol('controllers').outerHTML+'<strong>Steam Controller</strong><span class="badge neutral">Disconnected</span></div>':'';
  return '<section class="controller-family '+(children.some(deviceConnected)?'is-connected':'')+'">'+heading+
   '<details class="receiver-settings" data-details-key="receiver:'+esc(device.id)+'" data-default-open="0">'+
   '<summary>'+bcmCompanion.deviceSymbol(device).outerHTML+' Receiver · '+esc(device.name)+' <span class="badge '+(deviceConnected(device)?'success':'neutral')+'">'+state+'</span></summary>'+renderDevice(device)+'</details></section>';
 });
 const group=$('detectedCategoryControllers');
 group.dataset.defaultOpen=controllers.length?'1':'0';
 group.open=detailsState.get('device-cat:Controllers')??Boolean(controllers.length);
 $('detectedControllerRows').innerHTML=controllers.length?cards.join(''):
  (detectedDeviceFilter==='all'?
   '<p class="mini-note">No devices are currently classified as controllers. Classify a detected device or connect a controller, then refresh.</p>':
   '<p class="mini-note">No controllers match the active filter.</p>');
 if($('detectedControllersCatCount'))$('detectedControllersCatCount').textContent=physical.length?'('+physical.length+')':'';
 const midCats=['Wireless Receivers','Mice','Keyboards','Audio Devices','Other Devices'];
 const extraHost=$('detectedExtraCategories');
 const otherBucket=[];
 const midBuckets=new Map(midCats.map(c=>[c,[]]));
 for(const dev of sortDevices(others)){
  const cat=dev.category||'Uncategorized';
  if(midBuckets.has(cat))midBuckets.get(cat).push(dev);
  else otherBucket.push(dev);
 }
 if(extraHost){
  extraHost.innerHTML=midCats.filter(c=>midBuckets.get(c).length).map(cat=>{
   const items=midBuckets.get(cat);
   return '<details class="wake-category" data-details-key="device-cat:'+esc(cat)+'" open data-default-open="1">'+
    '<summary>'+esc(cat)+' <span class="mini-note">('+items.length+')</span></summary>'+
    '<div class="device-list">'+items.map(renderDevice).join('')+'</div></details>';
  }).join('');
 }
 // Keep non-controller devices visible in Other Devices when no extra category matched (or all non-categorized).
 $('detectedOtherRows').innerHTML=(otherBucket.length?otherBucket:[]).map(renderDevice).join('');
 $('detectedOtherDevices').hidden=!otherBucket.length;
 $('detectedOtherCount').textContent=otherBucket.length?'('+otherBucket.length+')':'';
 renderUnassociatedBatteries(payload.devices);
 applyDetailsState($('detectedDevices'));
 $('detectedDevices').querySelectorAll('details.device-detail').forEach(details=>{
  const toggle=details.closest('.device-row')?.querySelector('[data-device-details-toggle]');
  if(toggle)toggle.setAttribute('aria-expanded',details.open?'true':'false');
 });
}
function renderWakeDevices(payload){
 lastWakePayload=payload;
 const options=new Set(Array.from($('controllerWake').querySelectorAll('details[open][data-options]'),el=>el.dataset.options));
 const drafts=new Map(Array.from($('wakeAdapterRows').querySelectorAll('input[data-dirty]'),el=>[el.dataset.interval,el.value]));
 renderDetectedDevices(payload);
 const wakeDevices=payload.devices.filter(d=>d.classification==='Controller'||
  Boolean(d.manualClassification)||Boolean(d.deviceTypeOverride)||d.canToggle||d.enabled);
 const groups=controllerGroups(wakeDevices);
 const enabled=groups.filter(({device})=>device.enabled).length;
 const count=groups.length;
 $('wakeCount').classList.toggle('active',enabled>0);
 $('wakeCount').textContent=!count?'No wake-eligible devices detected':payload.sleep.supported===false?
  'Suspend unavailable':(enabled?'Enabled':'Disabled')+' · '+enabled+' of '+count+(count===1?' wake source':' wake sources');
 const setting=payload.sessionSwitch;
 $('wakeModeSummary').textContent='Game Mode after wake · '+(setting?.enabled?'On':setting?.available?'Off':'Unavailable');
 $('wakeGameMode').checked=Boolean(setting?.enabled);
 $('wakeGameMode').disabled=!setting?.enabled&&!setting?.available;
 $('wakeGameModeStatus').textContent=setting?.available?
  'Selected controllers can switch sessions if they reconnect within six seconds, even if another device woke the PC. Switching can close desktop apps.':
  'Requires controller support and Desktop / Game Mode Switch.';
 if(setting?.last)$('wakeGameModeStatus').textContent+=' '+setting.last;

 const modes=payload.sleep.modes.length?payload.sleep.modes:payload.sleep.states;
 $('wakeSleep').textContent=modes.length?'Kernel suspend modes: '+modes.join(', ')+
  (payload.sleep.active?' · Selected memory sleep mode: '+payload.sleep.active:''):'';
 $('wakeDiagnostics').innerHTML=payload.diagnostics.map(message=>'<p class="mini-note">'+esc(message)+'</p>').join('');
 $('wakeInstallDependencies').hidden=!payload.packages.length;
 $('wakeInstallDependencies').title=payload.packages.join(', ');
 $('wakeAdapters').hidden=!payload.adapters.length;
 $('wakeAdapterRows').innerHTML=payload.adapters.map(adapter=>{
  const enable=adapter.canEnable?'<button class="btn tiny" type="button" data-adapter-enable="'+esc(adapter.id)+
   '">Enable Adapter Wake</button>':'';
  const restore=adapter.canRestore?'<button class="btn tiny" type="button" data-adapter-restore="'+esc(adapter.id)+
   '">Restore Previous Setting</button>':'';
  const setup=adapter.setupControllers?.length?'<button class="btn tiny primary" data-setup-scan="'+esc(adapter.id)+'">Set up Bluetooth wake</button>':'';
  const interval=adapter.interval?'<details data-options="'+esc(adapter.id)+'" data-details-key="wake-interval:'+esc(adapter.id)+'" data-default-open="0"><summary>Scan interval · '+esc(adapter.interval)+' ms</summary>'+
   '<p class="mini-note">How often this adapter listens for Bluetooth Low Energy controllers during sleep. Shorter intervals can improve wake reliability but may use more power.</p>'+
   '<div class="controls"><label>Interval (ms) <input required type="number" min="5" max="10240" step="5" data-interval="'+esc(adapter.id)+'" value="'+esc(adapter.interval)+'"></label>'+
   '<button class="btn tiny primary" data-apply-scan="'+esc(adapter.id)+'">Apply</button>'+
   '<button class="btn tiny" data-reset-scan="'+esc(adapter.id)+'">Reset to default</button></div></details>':'';
  return '<article class="wake-device"><div><strong>'+esc(adapter.name)+'</strong><p class="mini-note">'+
   esc(adapter.location||'Unavailable')+'</p><p class="mini-note">'+esc(adapter.diagnostic)+'</p></div>'+
   '<div class="controls"><span class="chip">'+esc(adapter.state)+'</span>'+enable+setup+restore+'</div>'+interval+'</article>';
 }).join('');
 const renderDevice=device=>{
  const connected=deviceConnected(device);
  const names=Array.isArray(device.names)&&device.names.length?'<p class="mini-note">Detected inputs: '+device.names.map(esc).join(', ')+'</p>':'';
  const gameModeLabel=state=>({'wake-disabled':'Wake disabled for this controller',disabled:'Game Mode disabled',skipped:'Game Mode skipped',failed:'Game Mode switch failed',returned:'Returned to Desktop Mode during startup',unconfirmed:'Game Mode startup unconfirmed',
   requested:'Game Mode requested',confirmed:'Game Mode confirmed'}[state]||'');
  const gameModeResult=gameModeLabel(device.lastWake?.gameMode);
  const observed=device.wakeVerified?'<p class="mini-note">Last verified wake · '+
   esc(new Date(device.lastWake.observed*1000).toLocaleString())+' · '+esc(gameModeResult||'')+'</p>':'';
  const testStatus={
   pending:device.testKind==='practice'?'Practice ready. Wake the PC with this controller alone, then refresh.':
    'Test ready. Suspend the PC and wake it with this controller, then refresh.',
   inferred:'Controller activity detected after resume. The physical wake source is unconfirmed.',
   reconnected:'The controller reconnected within the test window.',
   unverified:device.testKind==='practice'?'Practice did not detect a unique early reconnection.':
    'The last test did not identify this controller as the wake source.',
  }[device.testStatus];
  const test=testStatus?'<p class="mini-note">'+esc(testStatus)+'</p>':'';
  const verify=device.canTest&&setting?.canTest?'<button class="btn tiny" type="button" data-wake-test="'+esc(device.id)+
   '"'+(device.testStatus==='pending'?' disabled':'')+'>Verify Wake</button>':'';
  const gameMode=device.classification==='Controller'&&setting?.available?'<label><input type="checkbox" role="switch" aria-label="Game Mode after wake from '+
   esc(device.name)+'" data-wake-session="'+esc(device.id)+'"'+(device.gameModeEnabled?' checked':'')+'> Game Mode</label>':'<span class="mini-note">'+(device.classification==='Controller'?'Unavailable':'—')+'</span>';
  const lastReconnect=device.lastReconnection?'<p class="mini-note">Last activity after resume · '+
   esc(new Date(device.lastReconnection.observed*1000).toLocaleString())+' · '+
   esc(gameModeLabel(device.lastReconnection.gameMode))+'</p>':'';
  const hub=device.hubWake;
  const hubLabel=hub?'<p class="mini-note">'+
   esc(['USB hub',hub.name==='USB hub'?'':hub.name,hub.location].filter(Boolean).join(' · '))+'</p>':'';
  const confirmHub=device.requiresWakeConfirmation||hub?.shared&&!hub.enabled?' data-wake-confirm-shared="1"':'';
  const toggle=device.canToggle?'<label><input type="checkbox" role="switch" aria-label="Enable wake for '+esc(device.name)+
   '" data-wake-toggle="'+esc(device.id)+'"'+confirmHub+(device.enabled?' checked':'')+'> Enable wake</label>':'<span class="mini-note">Unavailable</span>';
  const restore=device.canRestore?'<button class="btn tiny" type="button" data-wake-restore="'+esc(device.id)+
   '">Restore Previous Setting</button>':'';
  const retry=device.canRetry?'<button class="btn tiny" type="button" data-wake-retry="'+esc(device.id)+'"'+
   confirmHub+'>Retry Wake Setup</button>':'';
  const remove='<button class="btn tiny warning" type="button" data-wake-remove="'+esc(device.id)+'">Remove Device</button>';
  const saved=device.wakeDesired!==undefined&&device.wakeDesired!==null&&device.wakeDesired!==device.hardwareEnabled?
   '<p class="mini-note">Saved wake preference · '+(device.wakeDesired?'Enabled':'Disabled')+'</p>':'';
  const statusText=device.state||(connected?'Connected':'Disconnected');
  return '<article class="wake-device wake-row" data-wake-device="'+esc(device.id)+'">'+
   '<div class="wake-row-name"><strong>'+esc(device.name)+'</strong><span class="mini-note">'+esc(deviceIdentity(device))+'</span></div>'+
   '<div class="wake-row-status"><span class="chip neutral">'+esc(device.connection||'Unknown')+'</span><span class="badge '+(connected?'success':'neutral')+'" data-wake-connection>'+esc(connected?'Connected':'Disconnected')+'</span><span class="badge '+(device.enabled?'success':'neutral')+'" data-wake-state>'+esc(statusText)+'</span></div>'+
   '<div class="wake-row-toggle">'+toggle+'</div>'+
   '<details class="wake-row-details" data-options="'+esc(device.id)+'" data-details-key="wake-row:'+esc(device.id)+'" data-default-open="0"><summary>Details &amp; verification</summary><div class="wake-row-details-body">'+
   hubLabel+saved+observed+lastReconnect+test+'<p class="mini-note">'+esc(device.diagnostic)+'</p>'+
   (device.alias?'<p class="mini-note">Detected as '+esc(device.originalName)+'</p>':'')+names+
   '<div class="controls">'+verify+retry+restore+remove+'</div>'+
   '</div></details></article>';
 };
 $('wakeControllerRows').innerHTML=groups.length?groups.map(({device,children})=>{
  if(!children.length)return renderDevice(device);
  return '<section class="controller-family">'+renderDevice(device)+
   '<details data-details-key="wake-controllers:'+esc(device.id)+'"><summary>Controllers · '+
   children.map(child=>esc(child.name)).join(', ')+'</summary>'+children.map(renderDevice).join('')+'</details></section>';
 }).join(''):
  '<p class="mini-note">No wake-eligible devices detected. Pair a Bluetooth device, connect a USB peripheral or classify a device in the Devices tab, then refresh.</p>';
 const allowedBox=$('wakeAllowedControllersBox'),allowedHost=$('wakeAllowedControllers');
 const gmControllers=payload.devices.filter(d=>d.classification==='Controller');
 if(allowedBox&&allowedHost){
  allowedBox.hidden=!setting?.available||!gmControllers.length;
  allowedHost.innerHTML=gmControllers.map(d=>'<label class="check"><input type="checkbox" role="switch" aria-label="Game Mode after wake from '+
   esc(d.name)+'" data-wake-session="'+esc(d.id)+'"'+(d.gameModeEnabled?' checked':'')+'> <span>'+esc(d.name)+' <span class="mini-note">('+(deviceConnected(d)?'Connected':'Disconnected')+')</span></span></label>').join('');
 }
 if($('wakeAutomationsHost')&&window.bcmCompanion?.wakeAutomations){
  bcmCompanion.wakeAutomations($('wakeAutomationsHost'),data=>api('/api/automation',data));
 }
 $('controllerWake').querySelectorAll('details[data-options]').forEach(el=>el.open=options.has(el.dataset.options));
 applyDetailsState($('controllerWake'));
 $('wakeAdapterRows').querySelectorAll('[data-interval]').forEach(el=>{
  if(drafts.has(el.dataset.interval)){el.value=drafts.get(el.dataset.interval);el.dataset.dirty='1';}
 });
}
async function loadWakeDevices(rescan=false){
 if(wakeLoading||wakeBusy)return;
 wakeLoading=true;
 const refreshButtons=[$('wakeRefresh'),$('detectedRefresh')].filter(Boolean);
 refreshButtons.forEach(button=>button.disabled=true);
 try{renderWakeDevices(await api('/api/controller/wake'+(rescan?'?rescan=1':'')));}
 catch(e){
  $('detectedControllerRows').textContent=e.message;
  $('detectedOtherRows').textContent='';
  $('detectedOtherDevices').hidden=true;
  $('detectedCount').textContent='Status unavailable';
  $('wakeControllerRows').textContent=e.message;
  $('wakeAdapters').hidden=true;
  $('wakeCount').classList.remove('active');
  $('wakeCount').textContent='Status unavailable';
  $('wakeModeSummary').textContent='';
 }
 finally{wakeLoading=false;refreshButtons.forEach(button=>button.disabled=false);}
}
async function runWakeOperation(path,data){
 if(wakeBusy||wakeLoading)return;
 wakeBusy=true;
 const buttons=document.querySelectorAll('#controllerDetected button,#controllerDetected input,#controllerDetected select,#controllerWake button,#controllerWake input,#controllerWake select');
 buttons.forEach(button=>button.disabled=true);
 try{
  await reportWakeJob(path,data,'wakeMessage');
 }
 finally{
  wakeBusy=false;
  buttons.forEach(button=>button.disabled=false);
  await Promise.all([loadWakeDevices(),loadState()]);
 }
}
$('wakeRefresh').onclick=()=>run(async()=>{await loadWakeDevices(true);await loadState();});
$('detectedRefresh').onclick=()=>run(async()=>{await loadWakeDevices(true);await loadState();});
$('wakeInstallDependencies').onclick=()=>run(()=>runWakeOperation('/api/controller/wake/dependencies',{}));
$('controllerDetected').onchange=event=>{
 const {wakeClassify,controllerAudio,controllerAudioTarget}=event.target.dataset;
 if(controllerAudio){
  const enabled=event.target.checked;
  event.target.checked=!enabled;
  run(()=>runWakeOperation('/api/controller/audio',{id:controllerAudio,enabled}));
  return;
 }
 if(controllerAudioTarget){
  run(()=>runWakeOperation('/api/controller/audio',{id:controllerAudioTarget,enabled:true,outputTarget:event.target.value}));
  return;
 }
 if(!wakeClassify)return;
 run(()=>runWakeOperation('/api/controller/wake/device',{id:wakeClassify,action:'classify',name:event.target.value}));
};
$('controllerDetected').onclick=async event=>{
 const toggle=event.target.closest('[data-device-details-toggle]');
 if(toggle){
  const details=toggle.closest('.device-row')?.querySelector('details.device-detail');
  if(!details)return;
  details.open=!details.open;
  if(details.open)revealContext(details);
  toggle.setAttribute('aria-expanded',details.open?'true':'false');
  const key=details.dataset.detailsKey;
  if(key)detailsState.set(key,details.open);
  return;
 }
 const button=event.target.closest('[data-wake-rename]');
 if(!button)return;
 const label=await bcmCompanion.ask('Controller name in Bazzite Companion. Leave empty to restore the detected name.',button.dataset.name||'');
 if(label!==null)run(()=>runWakeOperation('/api/controller/wake/device',{id:button.dataset.wakeRename,action:'rename',name:label}));
};
$('wakeAllowedControllers')?.addEventListener('change',event=>{
 const {wakeSession}=event.target.dataset;
 if(!wakeSession)return;
 const enabled=event.target.checked;
 event.target.checked=!enabled;
 run(()=>runWakeOperation('/api/controller/wake/device',{id:wakeSession,action:'session',enabled}));
});
$('wakeDevices').onchange=async event=>{
 const {wakeSession}=event.target.dataset;
 if(wakeSession){
  const enabled=event.target.checked;
  event.target.checked=!enabled;
  run(()=>runWakeOperation('/api/controller/wake/device',{id:wakeSession,action:'session',enabled}));
  return;
 }
 const id=event.target.dataset.wakeToggle;
 if(!id)return;
 const action=event.target.checked?'enable':'disable';
 event.target.checked=!event.target.checked;
 const shared=action==='enable'&&event.target.dataset.wakeConfirmShared==='1';
 if(shared&&!await bcmCompanion.ask('Enable wake on this shared USB hub? Other devices on the hub may also be able to wake the PC.'))return;
 run(()=>runWakeOperation('/api/controller/wake',{id,action,confirmed:shared}));
};
$('wakeDevices').onclick=async event=>{
 const {wakeRestore,wakeTest,wakeRetry,wakeRemove,wakeConfirmShared}=event.target.dataset;
 if(wakeRetry){
  if(wakeConfirmShared&&!await bcmCompanion.ask('Enable wake on this shared USB path? Other devices on it may also be able to wake the PC.'))return;
  run(()=>runWakeOperation('/api/controller/wake/device',{id:wakeRetry,action:'retry',confirmed:Boolean(wakeConfirmShared)}));
 }
 if(wakeRemove&&await bcmCompanion.ask('Remove this device and its saved Wake on Controller settings from Bazzite Companion?')){
  run(()=>runWakeOperation('/api/controller/wake/device',{id:wakeRemove,action:'remove',confirmed:true}));
 }
 if(wakeRestore)run(()=>runWakeOperation('/api/controller/wake',{id:wakeRestore,action:'restore'}));
 if(wakeTest)run(()=>runWakeOperation('/api/controller/wake/device',{id:wakeTest,action:'test'}));
};
$('wakeAdapterRows').oninput=async event=>{event.target.dataset.dirty='1';};
$('wakeAdapterRows').onclick=async event=>{
 const {adapterEnable,adapterRestore,applyScan,resetScan,setupScan}=event.target.dataset;
 if(setupScan){
  run(()=>runWakeOperation('/api/controller/wake',{id:setupScan,action:'setup'}));
  return;
 }
 if(applyScan||resetScan){
  const field=event.target.closest('details').querySelector('input');
  if(applyScan&&!field.reportValidity())return;
  delete field.dataset.dirty;
  run(()=>runWakeOperation('/api/controller/wake',{id:applyScan||resetScan,action:applyScan?'interval':'default',interval:field.valueAsNumber}));
  return;
 }
 if(adapterEnable){
  if(await bcmCompanion.ask('Enable wake on this Bluetooth adapter? Any paired device that BlueZ allows to wake the PC may then wake it.')){
   run(()=>runWakeOperation('/api/controller/wake',{id:adapterEnable,action:'enable',confirmed:true}));
  }
 }else if(adapterRestore){
  run(()=>runWakeOperation('/api/controller/wake',{id:adapterRestore,action:'restore'}));
 }
};
async function loadController(live=false){
 await loadAliasData();
 const which=$('controllerSelect').value;
 const data=await api('/api/controllers?which='+encodeURIComponent(which));
 if(which!==$('controllerSelect').value)return;
 if(live&&!editorIdle('controller-mappings')){deferredEditors.add('controller-mappings');return;}
 const open=live&&which===controllerKind?new Set([...$('controllerRows').querySelectorAll('details[open]')]
  .map(row=>controller.bindings[Number(row.dataset.crow)]).filter(Boolean).map(row=>row.sync_id||row.name)) : new Set();
 controllerKind=which;
 controller=data;
 $('controllerSync').checked=data.syncControllers!==false;
 renderController();
 for(const row of $('controllerRows').querySelectorAll('details')){
  const binding=controller.bindings[Number(row.dataset.crow)];
  row.open=open.has(binding.sync_id||binding.name);
 }
 applyDetailsState($('controllerRows'));
 await loadControllerReference(which);
}
async function loadControllerReference(which){
 $('controllerPreviewTitle').textContent=controllerTitle(which)+' — saved mappings';
 $('controllerSinglePreview').innerHTML='<p class="mini-note">Loading saved mappings…</p>';
 const reference=await api('/api/reference');
 if(which!==$('controllerSelect').value)return;
 const section=reference.sections.find(s=>s.id===which);
 $('controllerSinglePreview').innerHTML=section?referenceSectionHTML(section):'<p class="mini-note">No saved mappings available.</p>';
}
function controllerTitle(which){return ({steam:'Steam Controller',dualsense:'DualSense',dualshock4:'DualShock 4',xbox:'Xbox'})[which]||which;}
$('controllerSelect').onchange=()=>run(async()=>{
 if(changedSections.has('controller-mappings')&&!await bcmCompanion.ask('Discard unsaved controller changes?')){
  $('controllerSelect').value=controllerKind;return;
 }
 changedSections.delete('controller-mappings');
 await loadController();
});
$('controllerPreferred').onchange=()=>run(async()=>{const which=$('controllerPreferred').value;const result=await api('/api/controller/preference',{which});preferredController=which;const order=result.controllerOrder;reorderControllerSelect($('controllerSelect'),order);reorderControllerSelect($('controllerPreferred'),order);notify('Preferred controller saved. It will appear first in KDE, Remote, Decky and PDF.');});
$('controllerAdd').onclick=()=>run(async()=>{
 const defaultAction=aliasOptions()[0];
 if(!defaultAction)throw Error('Create an action alias before adding a shortcut.');
 readController();
 const buttons=buttonsFor(controllerKind);
 const used=new Set(controller.bindings.map(mapping=>mapping.buttons.slice().sort().join('+')));
 let chosen=null;
 for(let i=0;i<buttons.length&&!chosen;i++)for(let j=i+1;j<buttons.length;j++){
   const pair=[buttons[i],buttons[j]];
   if(!used.has(pair.slice().sort().join('+'))){chosen=pair;break}
 }
 if(!chosen)throw Error('No free two-button combinations. Remove a mapping before adding.');
 const binding={name:suggestedShortcutName(defaultAction),buttons:chosen,action:defaultAction.id,
   hold_ms:Math.max(1800,minHoldForAction(defaultAction.id)),cooldown_ms:1500,enabled:true};
 autoNamedShortcuts.add(binding);
 controller.bindings.push(binding);changedSections.add('controller-mappings');
 renderController(controller.bindings.length-1);
 revealContext($('controllerRows').querySelector('[data-crow="'+(controller.bindings.length-1)+'"]')||$('controllerRows').lastElementChild,{focus:true,initial:true});
});
$('controllerSave').onclick=()=>run(async()=>{readController();let r=await api('/api/controller/save',{which:controllerKind,bindings:controller.bindings,sync:$('controllerSync').checked});changedSections.delete('controller-mappings');await loadController();completed(r.message,$('controllerRows'))});
$('controllerRestoreDefaults').onclick=()=>run(async()=>{if(!await bcmCompanion.ask('Restore the default mappings for Steam Controller, DualSense, DualShock 4 and Xbox? All currently saved controller mappings will be replaced. Keyboard shortcuts, aliases and custom actions will be kept.'))return;const r=await api('/api/controller/defaults',{confirmed:true});await loadController();completed(r.message,$('controllerRows'))});
$('controllerTest').onclick=()=>run(async()=>{const which='universal';let r=await api('/api/controller/test',{which,seconds:Number($('testSeconds').value)});notify(r.message)});
