const remoteFields=['name','bind','endpoint','app','certificate','key','staticDirectory'];
const remoteField=key=>$('remote'+key[0].toUpperCase()+key.slice(1));
const remoteEdited=new Set();
const remoteOrigin=value=>value.trim().replace(/\/+$/,'');
function remoteApp(value){
 const origin=remoteOrigin(value);
 return origin?origin+'/':'';
}
function remoteHostname(value){
 try{return new URL(value).hostname;}catch{return '';}
}
let remoteInviteTimeout, remoteInviteVersion=0, remoteInviteBusy=false;
let remoteInviteConnection='',remoteInviteAddress='';
let remoteIdleStatus='';
window.addEventListener('pagehide',()=>{if(onRemotePage())clearRemoteInvite();});
let remoteProvisionTimer;
let remoteConnection;
let remoteStreamingOperation='',remoteStreamingError='',streamingSettingsDirty=false;
const streamingEncoderLabels={auto:'Automatic',nvenc:'NVIDIA NVENC',vaapi:'VAAPI',vulkan:'Vulkan',software:'Software (CPU)'};
const streamingDefaultSettings={encoder:'auto',adapter_name:'auto',capture:'auto',hevc_mode:0,av1_mode:0,
 qp:28,min_threads:2,fec_percentage:20,lan_encryption_mode:0,sw_preset:'superfast',sw_tune:'zerolatency',
 nvenc_preset:1,nvenc_twopass:'quarter_res',nvenc_spatial_aq:false,nvenc_vbv_increase:0,nvenc_h264_cavlc:false,
 vaapi_quality:'auto',vaapi_rc:'auto',vaapi_blbrc:false,vaapi_strict_rc_buffer:false,vk_tune:'ll',vk_rc_mode:'cbr'};
const streamingFieldIds=['remoteStreamingEncoder','remoteStreamingAdapter','remoteStreamingCapture',
 'remoteStreamingHevcMode','remoteStreamingAv1Mode','remoteStreamingQp','remoteStreamingMinThreads',
 'remoteStreamingFec','remoteStreamingLanEncryption','remoteStreamingSwPreset','remoteStreamingSwTune',
 'remoteStreamingNvencPreset','remoteStreamingNvencTwopass','remoteStreamingNvencVbv',
 'remoteStreamingNvencSpatialAq','remoteStreamingNvencCavlc','remoteStreamingVaapiQuality',
 'remoteStreamingVaapiRc','remoteStreamingVaapiBlbrc','remoteStreamingVaapiStrict',
 'remoteStreamingVkTune','remoteStreamingVkRcMode'];
function streamingEncoderLabel(value){return streamingEncoderLabels[value]||'Automatic';}
function streamingCodecLabel(value){return value===true?'supported':value===false?'not detected':'unverified';}
function collectStreamingSettings(){
 const number=id=>{const raw=$(id).value.trim();return raw===''?null:Number(raw);};
 return {
  encoder:$('remoteStreamingEncoder').value,
  adapter_name:$('remoteStreamingAdapter').value,
  capture:$('remoteStreamingCapture').value,
  hevc_mode:number('remoteStreamingHevcMode'),
  av1_mode:number('remoteStreamingAv1Mode'),
  qp:number('remoteStreamingQp'),
  min_threads:number('remoteStreamingMinThreads'),
  fec_percentage:number('remoteStreamingFec'),
  lan_encryption_mode:number('remoteStreamingLanEncryption'),
  sw_preset:$('remoteStreamingSwPreset').value,
  sw_tune:$('remoteStreamingSwTune').value,
  nvenc_preset:number('remoteStreamingNvencPreset'),
  nvenc_twopass:$('remoteStreamingNvencTwopass').value,
  nvenc_spatial_aq:$('remoteStreamingNvencSpatialAq').checked,
  nvenc_vbv_increase:number('remoteStreamingNvencVbv'),
  nvenc_h264_cavlc:$('remoteStreamingNvencCavlc').checked,
  vaapi_quality:$('remoteStreamingVaapiQuality').value,
  vaapi_rc:$('remoteStreamingVaapiRc').value,
  vaapi_blbrc:$('remoteStreamingVaapiBlbrc').checked,
  vaapi_strict_rc_buffer:$('remoteStreamingVaapiStrict').checked,
  vk_tune:$('remoteStreamingVkTune').value,
  vk_rc_mode:$('remoteStreamingVkRcMode').value,
 };
}
let remoteConnectionBusy='';
let remoteStatusGeneration=0;
const connectionLabels={http:'Local HTTP',https:'Local HTTPS',tailscale:'Tailscale HTTPS'};
async function refreshConnectionStatus(){
 if(remoteConnectionBusy||(!['overview','diagnostics'].includes(currentTab)&&!onRemotePage()))return;
 const view=currentTab, generation=++remoteStatusGeneration;
 const live=await api('/api/lan/remote/status?streaming=1');
 if(view!==currentTab||generation!==remoteStatusGeneration)return;
 lastDashboardRemote=live;
 if(view==='overview'){
  renderDashboardRemote(live);
 }else if(view==='diagnostics'){
  renderDashboardRemote(live);
  renderDiagnostics();
 }else if(remoteConnection){
  if(live.status)remoteConnection.status=live.status;
  if(live.backend)remoteConnection.backend=live.backend;
  if(live.installed!==undefined)remoteConnection.installed=live.installed;
  if(live.tailscale)remoteConnection.tailscale=live.tailscale;
  if(guidedDialog.open&&live.streaming)Object.assign(remoteConnection.streaming,live.streaming);
  if(live.streamingServices)remoteConnection.streaming=Object.assign(remoteConnection.streaming||{},live.streamingServices);
  renderConnections();
  renderRemoteStreaming();
 }
}
function renderConnections(){
 const current=remoteConnection||{}, states=current.status||{}, options=[];
 const active=Object.values(states).filter(row=>row.state==='Active').length;
 $('remoteConnectionState').textContent=!current.installed?'Component not installed':current.compatible===false?
  'Update the installed Manager from Install & Updates to manage connections.':
  'Backend '+({active:'running',activating:'starting',deactivating:'stopping',failed:'error',inactive:'stopped'}[current.backend]||'checking')+
  ' · '+active+' of 3 active on this PC';
 for(const item of $('remoteConnections').querySelectorAll('[data-remote-connection]')){
  const kind=item.dataset.remoteConnection, data=states[kind]||{};
  const enabling=remoteConnectionBusy==='connection-'+kind || (kind==='tailscale'&&remoteConnectionBusy==='reconfigure-tailscale');
  const disabling=remoteConnectionBusy==='disable-'+kind;
  const setup=kind==='https'&&(remoteProvisionRunning||remoteCertificateInstalling);
  const status=item.querySelector('[data-connection-state]');
  status.textContent=enabling||setup?'Starting':disabling?'Stopping':(data.state||'Checking');
  status.classList.toggle('success',status.textContent==='Active');
  item.dataset.configured=data.configured?'yes':'no';
  const address=item.querySelector('[data-connection-address]');
  address.textContent=data.address||'';
  address.hidden=!data.address;
  const detail=item.querySelector('[data-connection-detail]');
  detail.textContent=[data.certificate?'Certificate: '+data.certificate:'',data.message].filter(Boolean).join(' · ');
  detail.hidden=!detail.textContent;
  const enable=item.querySelector('[data-connection-action^="connection-"]');
  const disable=item.querySelector('[data-connection-action^="disable-"]');
  const changed=kind==='http'&&$('remoteNetwork').value!==data.interface;
  enable.disabled=!current.installed||current.compatible===false||!!remoteConnectionBusy||setup||
   (kind==='https'&&!data.configured)||(kind==='http'&&!$('remoteNetwork').options.length)||
   (data.state==='Active'&&!changed);
  disable.disabled=!current.installed||current.compatible===false||!!remoteConnectionBusy||setup||!data.enabled;
  enable.hidden=(kind==='https'&&!data.configured)||(data.state==='Active'&&!changed);
  disable.hidden=!data.enabled;
  if(kind==='https')enable.classList.toggle('primary',!data.enabled||data.state!=='Active');
  if(kind==='http')enable.textContent=changed&&data.enabled?'Apply network':'Enable';
  if(kind==='tailscale'){
   const reconfigure=item.querySelector('[data-connection-action=reconfigure-tailscale]');
   reconfigure.disabled=!current.installed||current.compatible===false||!!remoteConnectionBusy||!data.configured;
   reconfigure.hidden=!data.configured;
   enable.textContent=data.configured?'Enable':'Set up';
  }
  if(current.compatible!==false&&data.state==='Active'&&data.address)options.push([kind,connectionLabels[kind]+' · '+data.address]);
 }
 const configure=$('remoteConfigureHttps');
 configure.textContent=remoteSetupRequested?(remoteCertificateSupport?.state==='restart'?'Restart required':'Continue setup'):states.https?.configured?'Configure':'Set up';
 configure.classList.toggle('primary',!states.https?.configured||states.https?.state==='Active'||remoteSetupRequested);
 configure.disabled=!current.installed||current.compatible===false||remoteProvisionRunning||remoteCertificateInstalling||!!remoteConnectionBusy||remoteCertificateSupport?.state==='restart'&&remoteSetupRequested;
 configure.hidden=remoteSetupRequested&&remoteCertificateSupport?.available&&!remoteCertificateInstalling&&!remoteCertificateError;
 $('remoteCancelHttps').hidden=!remoteSetupRequested;
 $('remoteCancelHttps').disabled=remoteProvisionRunning||remoteCertificateInstalling;
 const ts=current.tailscale;
 $('remoteTailnetDns').hidden=!ts?.running||(ts.certificates&&ts.magicDNS);
 const picker=$('remotePairConnection'), prior=picker.value;
 if(JSON.stringify(options)!==picker.dataset.options){
  picker.replaceChildren(...options.map(([kind,address])=>new Option(address,kind)));
  picker.dataset.options=JSON.stringify(options);
  if(options.some(([kind])=>kind===prior))picker.value=prior;
 }
 if(picker.value!==resetPairPermissions.connection)resetPairPermissions();
 if(remoteInviteConnection&&!options.some(([kind])=>kind===remoteInviteConnection&&states[kind].address===remoteInviteAddress))clearRemoteInvite();
 $('remoteInvite').disabled=!picker.options.length||remoteInviteBusy;
 picker.disabled=!picker.options.length||remoteInviteBusy;
 renderGuidedSetup();
}
$('remoteNetwork').onchange=renderConnections;
$('remotePairConnection').onchange=()=>{clearRemoteInvite();resetPairPermissions();};
$('remoteConfigureHttps').onclick=()=>run(async()=>{
 if(remoteCertificateInstalling||remoteProvisionRunning)return;
 remoteSetupRequested=true;
 await installRemoteCertificateSupport();
});
$('remoteCancelHttps').onclick=()=>run(async()=>{
 clearTimeout(remoteDraftTimer);
 await remoteDraftWrite;
 await api('/api/lan/remote',{operation:'certificate-draft',requested:false});
 remoteSetupRequested=false;
 remoteSetupDraftLoaded=false;
 remoteDnsEdited=false;
 remoteCertificateError='';
 $('remoteDnsToken').value='';
 $('remoteAgreement').checked=false;
 $('remoteProvisionStatus').textContent='';
 changedSections.delete('remote-connections');
 await refreshRemote();
});
$('remoteTailnetDns').addEventListener('click',event=>{
 if(event.defaultPrevented||event.ctrlKey||event.metaKey||event.shiftKey)return;
 event.preventDefault();
 run(()=>api('/api/lan/remote/tailnet-dns',{}));
});
$('remoteConnections').onclick=event=>{
 const button=event.target.closest('[data-connection-action]');
 if(!button||button.disabled||remoteConnectionBusy)return;
 run(async()=>{
  const operation=button.dataset.connectionAction;
  const confirmed=operation==='reconfigure-tailscale';
  if(guidedDialog.open&&operation==='connection-http'&&remoteConnection.status.http?.configured&&!await bcmCompanion.ask('Apply the selected network to your existing Local HTTP connection?'))return;
  if(confirmed&&!await bcmCompanion.ask('Sign this PC out of its current Tailscale account and start a new login? Other applications and connections using this tailnet may be interrupted. Local HTTP and Local HTTPS will stay available.'))return;
  remoteStatusGeneration++;
  remoteConnectionBusy=operation;
  $('remoteConnectionError').hidden=true;
  renderConnections();
  try{
   const result=await api('/api/lan/remote',{operation,confirmed,interface:$('remoteNetwork').value});
   if(result.jobToken){
    const status=await watchComponentOperation(result,'Remote connection',{announce:false,refresh:false});
    if(status?.cancelled){notify('Connection setup cancelled.');return;}
    if(!status?.success){
     const detail=status?.output?.trim().split('\n').at(-1)?.slice(0,320);
     throw Error(detail||'Connection setup has not completed. Check Konsole and the operation log.');
    }
   }
  }catch(error){output('remoteConnectionError',error.message);}
  finally{
   try{if(onRemotePage())await refreshRemote();}
   finally{
    remoteConnectionBusy='';
    try{if(guidedDialog.open)await loadState();}
    finally{renderConnections();}
   }
  }
 });
};
let remoteProvisionDeadline=0;
let lastRemoteEndpoint='',remoteProvisionRunning=false;
let remoteCertificateSupport;
let remoteCertificateInstalling=false;
let remoteCertificateError='';
let remoteDnsEdited=false;
let remoteSetupRequested=false,remoteSetupDraftLoaded=false;
let remoteDraftTimer;
let remoteDraftWrite=Promise.resolve();
function certificateDraftFields(){
 return {provider:$('remoteProvider').value,hostname:$('remoteDnsName').value,suffix:$('remoteSuffix').value,
         interface:$('remoteHttpsNetwork').value,manageDns:$('remoteManageDns').checked};
}
function queueCertificateDraft(){
 if(!remoteSetupRequested||!remoteCertificateSupport?.available||remoteProvisionRunning||remoteCertificateInstalling)return;
 remoteDnsEdited=true;
 clearTimeout(remoteDraftTimer);
 const fields=certificateDraftFields();
 remoteDraftTimer=setTimeout(()=>{
  remoteDraftWrite=remoteDraftWrite.catch(()=>{}).then(()=>api('/api/lan/remote',{operation:'certificate-draft',...fields})).catch(error=>{
   if(onRemotePage())output('remoteConnectionError',error.message);
  });
 },300);
}
function providerDomains(){
 return remoteCertificateSupport?.domains?.[$('remoteProvider').value]||
   ($('remoteProvider').value==='duckdns'?{suffixes:['duckdns.org'],custom:false}:{suffixes:[],custom:true});
}
let verifiedHostname='';
let hostnameRequest=0;
let hostnameTimer;
function automaticHostname(){return verifiedHostname}
function showSuffixes(useEndpoint=false){
 const {suffixes,custom}=providerDomains();
 const select=$('remoteSuffix');
 const hostname=useEndpoint?remoteHostname(lastRemoteEndpoint):'';
 const choices=[...suffixes,...(custom?['']:[])];
 const match=suffixes.find(suffix=>hostname.endsWith('.'+suffix));
 const selected=match??(hostname&&custom?'':choices[0]??'');
 select.replaceChildren(...choices.map(value=>new Option(value||'Custom domain',value)));
 select.value=selected;
 $('remoteSuffixField').hidden=choices.length<=1;
}
function renderHostnamePreview(){
 const suffix=$('remoteSuffix').value;
 $('remoteDnsLabel').textContent=suffix?'Subdomain':'DNS hostname';
 $('remoteDnsName').placeholder=suffix?'example':'pc.example.net';
 const port=remoteCertificateSupport?.port||8766;
 $('remoteGenerated').hidden=!verifiedHostname;
 $('remoteGeneratedUrl').textContent=verifiedHostname?'https://'+verifiedHostname+(port===443?'':':'+port):'';
 updateRemoteProvisionButton();
}
function refreshHostnamePreview(infer=false){
 $('remoteDnsPreviewError').hidden=true;
 verifiedHostname='';
 renderHostnamePreview();
 clearTimeout(hostnameTimer);
 const generation=++hostnameRequest;
 const provider=$('remoteProvider').value;
 const hostname=$('remoteDnsName').value;
 const suffix=$('remoteSuffix').value;
 if(!provider||!hostname.trim())return;
 hostnameTimer=setTimeout(async()=>{
  try{
   const result=await api('/api/lan/remote/hostname',{provider,hostname,suffix,infer});
   if(generation!==hostnameRequest||!onRemotePage())return;
   if(infer&&result.hostname&&[...$('remoteSuffix').options].some(option=>option.value===result.suffix)){
    $('remoteSuffix').value=result.suffix;
   }
   verifiedHostname=result.hostname;
   renderHostnamePreview();
  }catch(_){
   if(generation===hostnameRequest&&onRemotePage())$('remoteDnsPreviewError').hidden=false;
  }
 },140);
}
$('remoteDnsName').addEventListener('input',()=>{
 remoteDnsEdited=true;
 refreshHostnamePreview(true);
 queueCertificateDraft();
});
$('remoteProvider').addEventListener('change',()=>{
 showSuffixes();
 if(!remoteDnsEdited)setAutomaticHostname();
 refreshHostnamePreview();
 queueCertificateDraft();
});
$('remoteSuffix').addEventListener('change',()=>{
 remoteDnsEdited=true;
 refreshHostnamePreview();
 queueCertificateDraft();
});
for(const id of ['remoteHttpsNetwork','remoteManageDns'])$(id).addEventListener('change',queueCertificateDraft);
$('remoteAgreement').addEventListener('change',updateRemoteProvisionButton);
$('remoteAgreementLink').addEventListener('click',event=>{
 if(event.defaultPrevented||event.ctrlKey||event.metaKey||event.shiftKey)return;
 event.preventDefault();
 run(()=>api('/api/lan/remote/agreement',{}));
});
function setAutomaticHostname(){
 const hostname=remoteHostname(lastRemoteEndpoint);
 const suffix=$('remoteSuffix').value;
 const ending='.'+suffix;
 $('remoteDnsName').value=suffix?(hostname.endsWith(ending)?hostname.slice(0,-ending.length):''):hostname;
}
function updateRemoteProvisionButton(){
 $('remoteProvision').disabled=!!remoteConnectionBusy||remoteProvisionRunning||remoteCertificateInstalling||!remoteCertificateSupport?.available||!$('remoteAgreement').checked||!automaticHostname();
}
function renderRemoteCertificateSupport(){
 const support=remoteCertificateSupport;
 const status=$('remoteDependencyStatus');
 const automatic=$('remoteAutomatic');
 const formReady=remoteSetupRequested&&Boolean(support?.available)&&!remoteCertificateInstalling&&!remoteCertificateError;
 const show=automatic.hidden&&formReady;
 automatic.hidden=!formReady;
 if(!formReady)automatic.open=false;
 else if(show)automatic.open=true;
 $('remoteDependency').hidden=!remoteSetupRequested||(formReady&&!remoteCertificateError);
 status.textContent=remoteCertificateInstalling?'Checking certificate support. Follow any installation prompts in Konsole.':
  remoteCertificateError||support?.message||'Checking certificate support…';
 updateRemoteProvisionButton();
 $('remoteEnable').disabled=remoteProvisionRunning||remoteCertificateInstalling||!remoteConnection?.installed||remoteConnection?.compatible===false;
 renderConnections();
}
for(const key of remoteFields){
 remoteField(key).addEventListener('input',()=>{
  remoteEdited.add(key);
  if(key!=='endpoint')return;
  updateRemoteOrigin();
  if(!remoteDnsEdited)setAutomaticHostname();
  refreshHostnamePreview();
 });
}
function updateRemoteOrigin(){
 const endpoint=remoteField('endpoint').value;
 const app=remoteField('app');
 if(!app.value || app.value===remoteApp(lastRemoteEndpoint)){
  app.value=remoteApp(endpoint);
  remoteEdited.add('app');
 }
 lastRemoteEndpoint=endpoint;
}
function cancelRemoteInvite(code){
 return api('/api/lan/remote',{operation:'cancel-invite',code},true);
}
function clearRemoteInvite(expired=false){
 ++remoteInviteVersion;
 remoteInviteConnection=remoteInviteAddress='';
 const code=$('remoteCode').value;
 if(code)run(()=>cancelRemoteInvite(code));
 clearTimeout(remoteInviteTimeout);
 remoteInviteTimeout=undefined;
 const qr=$('remoteQr');
 qr.hidden=true;
 qr.width=qr.height=0;
 $('remoteInviteField').hidden=$('remoteCopyLink').disabled=$('remoteCopyCode').disabled=true;
 $('remoteCode').value=$('remoteLink').value='';
 const expiredBox=$('remoteInviteExpired');
 if(expiredBox)expiredBox.hidden=!expired;
 $('remoteStatus').textContent=expired?'':remoteIdleStatus;
}
$('remoteRegenerateInvite')?.addEventListener('click',()=>{
 const expiredBox=$('remoteInviteExpired');
 if(expiredBox)expiredBox.hidden=true;
 $('remoteInvite')?.click();
});
async function refreshRemote(){
 const {pairScopes,connections={},status={},backend,compatible,httpsConfig={},defaults={},setupHints=[],devices,
   qrAvailable,installed,automaticSetup,fileTransfer,streaming={},networks=[],tailscale={}}=await api('/api/lan/remote');
 if(!onRemotePage())return;
 $('remoteInstallNotice').hidden=installed;
 remoteConnection={pairScopes,connections,status,backend,compatible,installed,tailscale,httpsConfig,streaming,devices,fileTransfer};
 for(const [id,kind] of [['remoteNetwork','http'],['remoteHttpsNetwork','https']]){
  const select=$(id), chosen=select.value||connections[kind]?.interface;
  select.replaceChildren(...networks.map(item=>new Option(item.interface+' · '+item.address,item.interface)));
  if(networks.some(item=>item.interface===chosen))select.value=chosen;
 }
 $('remoteEnable').disabled=remoteProvisionRunning||!installed||compatible===false;
 remoteCertificateSupport=installed&&compatible!==false?automaticSetup:null;
 const providers=$('remoteProvider');
 const initialSetup=!providers.options.length;
 if(initialSetup){
  for(const [value,name] of Object.entries(automaticSetup?.providers||{})){
   const option=document.createElement('option');
   option.value=value;option.textContent=name;providers.append(option);
  }
  providers.value=httpsConfig.acmeProvider||'duckdns';
 }
 for(const key of remoteFields){
  if(!remoteEdited.has(key))remoteField(key).value=httpsConfig[key]??defaults[key]??'';
 }
 lastRemoteEndpoint=remoteField('endpoint').value;
 const draft=automaticSetup?.draft;
 remoteSetupRequested=Boolean(remoteSetupRequested||draft?.requested);
 const resume=Boolean(!remoteSetupDraftLoaded&&draft?.provider&&automaticSetup.providers?.[draft.provider]);
 if(resume){
  providers.value=draft.provider;
  showSuffixes();
  if(draft.suffix!==undefined)$('remoteSuffix').value=draft.suffix;
  $('remoteDnsName').value=draft.hostname||'';
  $('remoteManageDns').checked=draft.manageDns;
  if(networks.some(item=>item.interface===draft.interface))$('remoteHttpsNetwork').value=draft.interface;
  remoteDnsEdited=true;
  remoteSetupDraftLoaded=true;
 }else if(initialSetup||!remoteDnsEdited)showSuffixes(true);
 if(!remoteDnsEdited)setAutomaticHostname();
 renderRemoteCertificateSupport();
 if(remoteSetupRequested&&remoteCertificateSupport?.available){
  if(resume&&currentTab==='remote-connections'&&!$('remoteAutomatic').hidden)$('remoteAutomatic').open=true;
  refreshHostnamePreview(resume);
 }
 const hints=$('remoteSetupHints');
 hints.replaceChildren(...setupHints.map(message=>{
  const item=document.createElement('li');
  item.textContent=message;
  return item;
 }));
 hints.hidden=!setupHints.length;
 remoteIdleStatus=($('remotePairConnection').options.length?'Choose a connection and create an invitation.':'Activate a connection before pairing.')+
   (qrAvailable?'':' Pair with the link and code.');
 if(!$('remoteCode').value)$('remoteStatus').textContent=remoteIdleStatus;
 renderRemoteStreaming();
 $('remoteStreamingScope').hidden=!streaming.available;
 $('remoteFileScope').hidden=!remoteConnection.fileTransfer;
 $('remoteInputScope').hidden=!installedModules['remote-input'];
 $('remoteStreamingExisting').hidden=!!streaming.managed;
 $('remoteStreamingManaged').hidden=!streaming.managed;
 if(streaming.configured)$('remoteStreamingPort').value=streaming.sunshinePort;
 renderPairedDevices(devices,streaming);
 renderGuidedSetup();
}
