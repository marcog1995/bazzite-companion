let displayRecoveryAnnounced=false;
function renderStreamingHardware(streaming,hardware){
 const summary=$('remoteStreamingHardware');
 summary.replaceChildren();
 const gpus=hardware.gpus||[];
 const add=(label,value)=>{
  const row=document.createElement('div');
  row.className='compat-row';
  const key=document.createElement('span');
  key.className='compat-label';
  key.textContent=label;
  const detail=document.createElement('span');
  detail.className='compat-value';
  detail.textContent=value;
  row.append(key,detail);
  summary.append(row);
 };
 add('Detected GPU',gpus.length?gpus.map(gpu=>(gpu.name||gpu.vendor||'GPU')+
   (gpu.driver?' · driver '+gpu.driver:'')).join(', '):'No GPU detected');
 const session=streaming.session==='game'?'Game Mode':streaming.session==='wayland'?'Wayland desktop':
  streaming.session==='x11'?'X11 desktop':streaming.session==='transition'?'Switching sessions':'Session unavailable';
 add('Current session',session);
 add('Recommended encoder',streamingEncoderLabel(streaming.recommendedEncoder||hardware.recommendedEncoder||'auto'));
 const effective=streaming.effectiveEncoder&&streaming.effectiveEncoder!=='auto'?
  streamingEncoderLabel(streaming.effectiveEncoder):'Not verified';
 add('Effective encoder',effective);
 const codecs=hardware.codecs||{};
 add('Codec capabilities','H.264 '+streamingCodecLabel(codecs.h264)+
  ' · HEVC '+streamingCodecLabel(codecs.hevc)+
  ' · HEVC 10-bit '+streamingCodecLabel(codecs.hevc10)+
  ' · AV1 '+streamingCodecLabel(codecs.av1));
 const availability=!streaming.installed?'Sunshine not detected':
  !streaming.configured?'Streaming setup incomplete':
  streaming.available?'Streaming configured · available':'Streaming configured · unavailable';
 add('Sunshine',availability+' · '+(streaming.managed?'managed profile':'external installation'));
 const hdr=hardware.hdr||{};
 $('remoteStreamingRecommended').textContent=
  'Recommended: '+streamingEncoderLabel(streaming.recommendedEncoder||hardware.recommendedEncoder||'auto')+
  ' with '+(streaming.session==='game'?'KMS capture':'Automatic capture')+
  '. Hardware codecs: H.264 '+streamingCodecLabel(codecs.h264)+
  ' · HEVC '+streamingCodecLabel(codecs.hevc)+
  ' · HEVC 10-bit '+streamingCodecLabel(codecs.hevc10)+
  ' · AV1 '+streamingCodecLabel(codecs.av1)+'.';
 if(hdr.note)$('remoteStreamingHdrNote').textContent=hdr.note;
}
function renderStreamingOptions(streaming,hardware,settings,busy,managed){
 const adapterSelect=$('remoteStreamingAdapter');
 const adapter=streamingSettingsDirty?adapterSelect.value:(settings.adapter_name||'auto');
 const adapterOptions=[['auto','Automatic (recommended)']];
 for(const gpu of hardware.gpus||[])adapterOptions.push([gpu.path,(gpu.name||gpu.vendor||'GPU')+' · '+gpu.path]);
 if(adapter!=='auto'&&!adapterOptions.some(([value])=>value===adapter))adapterOptions.push([adapter,adapter+' (not detected)']);
 adapterSelect.replaceChildren(...adapterOptions.map(([value,label])=>{
  const option=document.createElement('option');option.value=value;option.textContent=label;return option;
 }));
 adapterSelect.value=adapter;
 const captureSelect=$('remoteStreamingCapture');
 const capture=streamingSettingsDirty?captureSelect.value:(settings.capture||'auto');
 const methods=hardware.captureMethods||[];
 const captureOptions=methods.length?methods.map(method=>[method.id,
   (method.label||method.id)+(method.available===false?' — unavailable':'')]):
  [['auto','Automatic'],['kms','KMS (DRM)'],['kwin','KWin ScreenCast'],['x11','X11'],
   ['wlr','wlroots'],['portal','XDG Portal'],['nvfbc','NvFBC']];
 if(!captureOptions.some(([value])=>value===capture))captureOptions.push([capture,capture+' — unavailable']);
 captureSelect.replaceChildren(...captureOptions.map(([value,label])=>{
  const option=document.createElement('option');option.value=value;option.textContent=label;return option;
 }));
 captureSelect.value=capture;
 for(const id of streamingFieldIds)$(id).disabled=!managed||busy;
 if(!managed||busy||streamingSettingsDirty)return;
 const set=(id,value)=>{$(id).value=String(value);};
 const check=(id,value)=>{$(id).checked=Boolean(value);};
 set('remoteStreamingEncoder',settings.encoder);
 set('remoteStreamingHevcMode',settings.hevc_mode);
 set('remoteStreamingAv1Mode',settings.av1_mode);
 set('remoteStreamingQp',settings.qp);
 set('remoteStreamingMinThreads',settings.min_threads);
 set('remoteStreamingFec',settings.fec_percentage);
 set('remoteStreamingLanEncryption',settings.lan_encryption_mode);
 set('remoteStreamingSwPreset',settings.sw_preset);
 set('remoteStreamingSwTune',settings.sw_tune);
 set('remoteStreamingNvencPreset',settings.nvenc_preset);
 set('remoteStreamingNvencTwopass',settings.nvenc_twopass);
 set('remoteStreamingNvencVbv',settings.nvenc_vbv_increase);
 check('remoteStreamingNvencSpatialAq',settings.nvenc_spatial_aq);
 check('remoteStreamingNvencCavlc',settings.nvenc_h264_cavlc);
 set('remoteStreamingVaapiQuality',settings.vaapi_quality);
 set('remoteStreamingVaapiRc',settings.vaapi_rc);
 check('remoteStreamingVaapiBlbrc',settings.vaapi_blbrc);
 check('remoteStreamingVaapiStrict',settings.vaapi_strict_rc_buffer);
 set('remoteStreamingVkTune',settings.vk_tune);
 set('remoteStreamingVkRcMode',settings.vk_rc_mode);
 streamingBaseline=streamingDraft();
}
function renderStreamingEncoderTuning(streaming,hardware,settings){
 const encoderSelect=$('remoteStreamingEncoder');
 const selected=encoderSelect?encoderSelect.value:(settings.encoder||'auto');
 const resolvedAuto=(streaming&&streaming.effectiveEncoder&&streaming.effectiveEncoder!=='auto')?
  streaming.effectiveEncoder:((streaming&&streaming.recommendedEncoder&&streaming.recommendedEncoder!=='auto')?
   streaming.recommendedEncoder:(hardware.recommendedEncoder||''));
 const resolved=selected==='auto'?resolvedAuto:selected;
 const known=['nvenc','vaapi','vulkan','software'];
 const active=known.includes(resolved)?resolved:'';
 const visible=active||'software';
 for(const group of document.querySelectorAll('[data-encoder-tuning]')){
  group.hidden=group.dataset.encoderTuning!==visible;
 }
 const note=$('remoteStreamingTuningNote');
 if(!note)return;
 if(!active){
  note.textContent='The automatic encoder is not resolved yet. No hardware-specific encoder is confirmed; Software (CPU) fallback settings are shown.';
 }else if(selected==='auto'){
  note.textContent='Automatic uses '+streamingEncoderLabel(active)+' on this PC. Showing its settings only.';
 }else{
  note.textContent='Showing '+streamingEncoderLabel(active)+' settings for the selected encoder.';
 }
}
function streamingServiceState(streaming){
 if(!streaming)return 'unavailable';
 const explicit=streaming.serviceState;
 if(['unconfigured','unpaired','paired','unavailable','error'].includes(explicit))return explicit;
 if(!streaming.installed)return 'unavailable';
 if(streaming.paired||streaming.configured)return 'paired';
 if(streaming.hostConfigured)return 'unpaired';
 return 'unconfigured';
}
function renderRemoteStreaming(){
 const {streaming}=remoteConnection;
 if(!streaming.recoveryPending){
   displayRecoveryAnnounced=false;
   if($('operationSummary').textContent==='Display recovery pending · Operation log'){
     $('operationSummary').textContent='Display recovery complete · Operation log';
     $('operationLog').textContent='The saved display layout no longer needs recovery.';
     finishOperationLog(true);
   }
 }
 const busy=!!remoteStreamingOperation;
 const managed=Boolean(streaming.managed);
 const settings={...streamingDefaultSettings,...(streaming.settings||{})};
 const hardware=streaming.hardware||{};
 const serviceState=remoteStreamingError?'error':streamingServiceState(streaming);
 const setupLabels={
  unconfigured:'Configure Remote Streaming',
  unpaired:'Finish Streaming Setup',
  paired:'Verify Sunshine Setup',
  unavailable:'Sunshine Unavailable',
  error:'Retry Sunshine Setup'
 };
 $('remoteStreamingConfig').hidden=!streaming.installed;
 $('remoteStreamingSetup').disabled=busy||!streaming.installed||serviceState==='unavailable';
 $('remoteStreamingSetup').classList.toggle('primary',serviceState==='unconfigured'||serviceState==='unpaired'||serviceState==='error');
 $('remoteStreamingRestart').disabled=busy||!streaming.configured;
 $('remoteStreamingStop').disabled=busy||(!streaming.canStop&&!streaming.recoveryPending);
 $('remoteStreamingManagedSettings').hidden=!managed;
 $('remoteStreamingExternalNote').hidden=!streaming.installed||managed;
 $('remoteStreamingSave').disabled=busy||!managed;
 $('remoteStreamingDefaults').disabled=busy||!managed;
 $('remoteStreamingEncoderHint').hidden=!streaming.encoderHint;
 $('remoteStreamingEncoderHint').textContent=streaming.encoderHint||'';
 $('remoteStreamingSetup').textContent=remoteStreamingOperation==='streaming-configure'?
  (serviceState==='paired'?'Verifying…':'Configuring…'):(setupLabels[serviceState]||'Configure Remote Streaming');
 const status=$('remoteStreamingStatus');
 status.classList.toggle('error',!!remoteStreamingError||streaming.recoveryPending===true);
 if(streaming.recoveryPending&&!$('operationResult').hidden&&$('operationSummary').textContent.startsWith('Display recovery')){
   $('operationLog').textContent='Open KDE Desktop Mode to check the saved layout. Apply a display profile or use the recovery controls in Remote.';
 }else if(streaming.recoveryPending&&$('operationResult').hidden&&!displayRecoveryAnnounced){
   displayRecoveryAnnounced=true;
   clearTimeout(operationTimer);
   $('operationSummary').textContent='Display recovery pending · Operation log';
   $('operationLog').textContent='Open KDE Desktop Mode to check the saved layout. Apply a display profile or use the recovery controls in Remote.';
   $('operationResult').hidden=false;
 }
 const next={
  pair:'Open Paired Devices and create a pairing invitation with Remote Streaming selected.',
  grant:'Under Paired Devices, enable Remote Streaming for your paired device.',
  ready:''
 };
 const busyText=remoteStreamingOperation==='streaming-stop'?'Stopping streaming services…':
  remoteStreamingOperation==='streaming-settings'?'Saving Sunshine settings…':
  remoteStreamingOperation==='streaming-defaults'?'Restoring recommended Sunshine settings…':
  remoteStreamingOperation==='streaming-encoder'?'Saving video encoder…':
  serviceState==='paired'?'Verifying streaming setup…':
  'Preparing Remote Streaming. Approve screen capture on this PC if prompted.';
 const unavailableText=streaming.serviceMessage||'Sunshine is unavailable. Install Remote Streaming or restart Bazzite after a pending package installation.';
 const readyText='Remote Streaming is ready. Open Remote Streaming on your paired device and select Start Streaming.';
 const stateText={
  unavailable:unavailableText,
  error:streaming.serviceMessage||'Remote Streaming configuration failed. Review the error and retry.',
  unconfigured:'Remote Streaming is not set up yet. Select Configure to prepare it, then pair your device under Paired Devices.',
  unpaired:'Remote Streaming needs setup before connecting. Select Finish Streaming Setup to continue.',
  paired:readyText+' '
 }[serviceState]||'';
 const permissionNext=next[remoteStreamingPermission()];
 const detailText=serviceState==='paired'
  ? (streaming.available?(permissionNext||readyText):'Remote Streaming is ready. Enable Remote to connect from a browser.')
  : stateText;
 status.textContent=remoteStreamingError||(busy?busyText:detailText);
 const serviceStatus=$('remoteStreamingServiceStatus');
 if(serviceStatus){
  serviceStatus.classList.toggle('error',!!remoteStreamingError||serviceState==='error');
  serviceStatus.textContent=remoteStreamingError||(busy?busyText:({
   unavailable:unavailableText,
   error:streaming.serviceMessage||'Remote Streaming configuration failed. Review the error and retry.',
   unconfigured:'Not configured yet.',
   unpaired:'Setup incomplete.',
   paired:readyText
  }[serviceState]||''));
 }
 renderStreamingHardware(streaming,hardware);
 if(managed){
  renderStreamingOptions(streaming,hardware,settings,busy,managed);
  renderStreamingEncoderTuning(streaming,hardware,settings);
  const warnings=Array.isArray(streaming.warnings)?streaming.warnings:[];
  const box=$('remoteStreamingWarnings');
  box.replaceChildren();
  if(warnings.length){
   const list=document.createElement('ul');
   for(const warning of warnings){const item=document.createElement('li');item.textContent=warning;list.append(item);}
   box.append(list);
   box.hidden=false;
  }else box.hidden=true;
 }else{
  $('remoteStreamingWarnings').hidden=true;
  $('remoteStreamingWarnings').replaceChildren();
  renderStreamingEncoderTuning(streaming,hardware,settings);
 }
 $('remoteStreamingDiagnostics').textContent=[
  streaming.session==='game'?'Game Mode':streaming.session==='wayland'?'Wayland desktop':
    streaming.session==='x11'?'X11 desktop':streaming.session==='transition'?'Switching graphical sessions':
    streaming.session==='unavailable'?'No active graphical session':'Desktop Mode',
  ...streaming.gpu||[],
  streaming.capture,
  ...Object.entries(streaming.codecs||{}).map(([codec,encoder])=>codec+' '+encoder),
  managed?'Video encoder: '+streamingEncoderLabel(settings.encoder)+
    (streaming.effectiveEncoder&&streaming.effectiveEncoder!==settings.encoder?' (effective: '+streamingEncoderLabel(streaming.effectiveEncoder)+')':''):'',
  streaming.displays?.length?streaming.displays.length+' connected displays.':'',
  streaming.audioAvailable?streaming.audioOutputs+' audio outputs detected.':'Audio output detection is unavailable.',
  streaming.captureIssue,
  streaming.recoveryPending?'Display recovery pending. Current Configuration can still stream.':'',
  streaming.inputReady?'':'Host input access needs attention.',
 ].filter(Boolean).join(' ');
 const renderNodes=(hardware.gpus||[]).map(gpu=>(gpu.path||'unknown render node')+
  ' · '+(gpu.vendor||'GPU')+(gpu.driver?' / '+gpu.driver:'')+
  ' · encoders '+((gpu.encoders||[]).join(', ')||'none')+
  (gpu.probed?' · probed':' · not probed'));
 $('remoteStreamingRenderNodes').textContent=renderNodes.length?
  'Render nodes: '+renderNodes.join('; ')+'.':'No DRM render nodes were detected.';
 const methods=(hardware.captureMethods||[]).map(method=>(method.label||method.id)+' '+
  (method.available===false?'unavailable':'available')+(method.note?' ('+method.note+')':''));
 if(methods.length){
  $('remoteStreamingDiagnostics').textContent+=' Capture methods: '+methods.join('; ')+'.';
 }
}
let streamingBaseline='';
function streamingDraft(){
 const values=collectStreamingSettings();
 delete values.encoder;
 return JSON.stringify(values);
}
for(const id of streamingFieldIds){
 if(id==='remoteStreamingEncoder')continue;
 const field=$(id);
 const mark=()=>{
  streamingSettingsDirty=streamingDraft()!==streamingBaseline;
  if(streamingSettingsDirty)changedSections.add('remote-streaming');
  else changedSections.delete('remote-streaming');
  $('remoteStreamingSaveStatus').textContent=streamingSettingsDirty?'Unsaved changes.':'';
 };
 field.addEventListener('input',mark);
 field.addEventListener('change',mark);
}
$('remoteStreamingEncoder').onchange=()=>run(async()=>{
 if(remoteStreamingOperation)return;
 const encoder=$('remoteStreamingEncoder').value;
 remoteStreamingOperation='streaming-encoder';
 remoteStreamingError='';
 renderRemoteStreaming();
 try{
  const result=await api('/api/lan/remote',{operation:'streaming-encoder',encoder});
  if(result&&typeof result==='object')Object.assign(remoteConnection.streaming,result);
  await refreshRemote();
  notify(encoder==='software'?'Video encoder saved: Software (CPU).':
    encoder==='auto'?'Video encoder saved: Automatic.':'Video encoder saved: '+streamingEncoderLabel(encoder)+'.');
 }finally{
  remoteStreamingOperation='';
  if(onRemotePage())renderRemoteStreaming();
 }
});
$('remoteStreamingSave').onclick=()=>run(async()=>{
 if(remoteStreamingOperation)return;
 remoteStreamingOperation='streaming-settings';
 remoteStreamingError='';
 renderRemoteStreaming();
 try{
  const result=await api('/api/lan/remote',{operation:'streaming-settings',settings:collectStreamingSettings()});
  Object.assign(remoteConnection.streaming,result);
  streamingSettingsDirty=false;changedSections.delete('remote-streaming');
  await refreshRemote();
  $('remoteStreamingSaveStatus').textContent='Saved for the next stream start.';
  completed('Sunshine settings saved.',$('remoteStreamingConfiguration'));
 }catch(error){
  remoteStreamingError=error.message;
  $('remoteStreamingSaveStatus').textContent=error.message;
  notify(error.message,true);
 }finally{
  remoteStreamingOperation='';
  if(onRemotePage())renderRemoteStreaming();
 }
});
$('remoteStreamingDefaults').onclick=()=>run(async()=>{
 if(remoteStreamingOperation)return;
 remoteStreamingOperation='streaming-defaults';
 remoteStreamingError='';
 renderRemoteStreaming();
 try{
  const result=await api('/api/lan/remote',{operation:'streaming-defaults'});
  Object.assign(remoteConnection.streaming,result);
  streamingSettingsDirty=false;changedSections.delete('remote-streaming');
  await refreshRemote();
  $('remoteStreamingSaveStatus').textContent='Recommended defaults restored.';
  completed('Recommended Sunshine settings restored.',$('remoteStreamingConfiguration'));
 }catch(error){
  remoteStreamingError=error.message;
  $('remoteStreamingSaveStatus').textContent=error.message;
  notify(error.message,true);
 }finally{
  remoteStreamingOperation='';
  if(onRemotePage())renderRemoteStreaming();
 }
});
for(const [id,operation] of [['remoteStreamingSetup','streaming-configure'],['remoteStreamingRestart','streaming-restart'],['remoteStreamingStop','streaming-stop']]){
 $(id).onclick=()=>run(async()=>{
  if(remoteStreamingOperation)return;
  const password=$('remoteStreamingPassword');
  const previousState=streamingServiceState(remoteConnection.streaming||{});
  remoteStreamingOperation=operation;
  remoteStreamingError='';
  renderGuidedSetup();
  renderRemoteStreaming();
  try{
   const result=await api('/api/lan/remote',{operation,username:$('remoteStreamingUser').value,password:password.value,port:Number($('remoteStreamingPort').value)});
   Object.assign(remoteConnection.streaming,result);
  }catch(error){
   remoteStreamingError=error.message;
  }finally{
   password.value='';
   remoteStreamingOperation='';
  }
  if(!onRemotePage())return;
  renderRemoteStreaming();
  renderGuidedSetup();
  if(remoteStreamingError){notify(remoteStreamingError,true);return;}
  notify(operation==='streaming-stop'?'Streaming services stopped.':
   operation==='streaming-restart'?'Sunshine services verified.':
   previousState==='paired'?'Sunshine setup verified.':'Remote Streaming configured.');
  if(!guidedDialog.open&&operation==='streaming-configure'&&remoteConnection.streaming.available&&remoteStreamingPermission()!=='ready'){
   tab('remote-paired');
   const pairing=$('remotePairDevice');
   if(!pairing.open)resetPairPermissions();
   clearRemoteInvite();
   pairing.open=true;
   revealContext(pairing);
  }
  await refreshRemote();
 });
}
