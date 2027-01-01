let remoteProvisionOperation;
async function watchRemoteSetup(){
 clearTimeout(remoteProvisionTimer);
 if(!onRemotePage())return;
 const controller=new AbortController();
 const timeout=setTimeout(()=>controller.abort(),6000);
 let result;
 try{
  result=await api('/api/lan/remote/setup',undefined,false,controller.signal);
 }catch(error){
  if(!remoteProvisionRunning)throw error;
  if(Date.now()>=remoteProvisionDeadline){
   remoteProvisionRunning=false;
   updateRemoteProvisionButton();
   $('remoteProvisionStatus').textContent='Certificate progress is unavailable. Reopen Remote in the Manager to check the request.';
   return;
  }
  $('remoteProvisionStatus').textContent='Waiting for the Manager to report certificate progress…';
  remoteProvisionTimer=setTimeout(()=>run(watchRemoteSetup),2000);
  return;
 }finally{clearTimeout(timeout);}
 if(!onRemotePage())return;
 const wasRunning=remoteProvisionRunning;
 remoteProvisionRunning=result.running===true;
 if(remoteProvisionRunning&&!wasRunning)remoteProvisionDeadline=Date.now()+result.timeout*1000;
 if(result.operation&&(remoteProvisionRunning||wasRunning)){
  if(remoteProvisionOperation!==result.operation){
   remoteProvisionOperation=result.operation;
   beginOperationLog(result.operation);
  }
  if($('operationResult').dataset.operation===result.operation){
   $('operationSummary').textContent='Local HTTPS '+(remoteProvisionRunning?'in progress':result.success?'ready':'setup failed')+' · Operation log';
   output('operationLog',result.output);
   if(!remoteProvisionRunning)finishOperationLog(result.success);
  }
 }
 updateRemoteProvisionButton();
 $('remoteEnable').disabled=remoteProvisionRunning||!installedModules['bcm-remote']||remoteConnection?.compatible===false;
 $('remoteProvisionStatus').textContent=result.message||(wasRunning?'Certificate setup ended. Start a new request to try again.':'');
 if(remoteProvisionRunning){
  renderConnections();
  remoteProvisionTimer=setTimeout(()=>run(watchRemoteSetup),1500);
 }else if(wasRunning){
  if(result.success){
   remoteEdited.clear();
   remoteDnsEdited=false;
   remoteSetupRequested=false;
   remoteSetupDraftLoaded=false;
   await refreshRemote();
  }else renderConnections();
  notify(result.message,!result.success);
 }
}
async function installRemoteCertificateSupport(){
 remoteCertificateInstalling=true;
 remoteCertificateError='';
 renderRemoteCertificateSupport();
 try{
  const result=await api('/api/lan/remote',{operation:'certificate-support'});
  if(result.jobToken){
   const completed=await watchComponentOperation(result,'Certificate support installation',{announce:false,refresh:false});
   if(completed?.cancelled)notify('Certificate support installation cancelled.');
   else if(!completed?.success)remoteCertificateError=completed?
    'Certificate support installation failed. See the operation log above.':
    'Could not confirm the installation. Check Konsole and reopen Remote.';
   await loadState();
  }
  if(onRemotePage())await refreshRemote();
 }catch(e){
  remoteCertificateError=e.message;
 }finally{
  remoteCertificateInstalling=false;
  renderRemoteCertificateSupport();
  if(currentTab==='remote-connections'&&remoteCertificateSupport?.available&&!remoteCertificateError){
   $('remoteAutomatic').open=true;
   refreshHostnamePreview();
   revealContext($('remoteAutomatic'));
  }
 }
}
$('remoteProvision').onclick=()=>run(async()=>{
 const token=$('remoteDnsToken');
 if(!token.value.trim()){
  revealContext(token);
  throw Error('Enter the DNS API token.');
 }
 if(!automaticHostname()){
  revealContext($('remoteDnsName'));
  throw Error('Enter your DNS name.');
 }
 if(guidedDialog.open&&remoteConnection.status.https?.configured&&!await bcmCompanion.ask('Replace the existing Local HTTPS configuration with these certificate and DNS settings?'))return;
 const setup={operation:'provision',provider:$('remoteProvider').value,
      hostname:automaticHostname(),suffix:$('remoteSuffix').value,token:token.value,confirmed:$('remoteAgreement').checked,
      interface:$('remoteHttpsNetwork').value,manageDns:$('remoteManageDns').checked};
 clearTimeout(remoteDraftTimer);
 await remoteDraftWrite;
 await api('/api/lan/remote',{operation:'certificate-draft',...certificateDraftFields()});
 if(!remoteCertificateSupport?.available){await installRemoteCertificateSupport();return;}
 $('remoteProvision').disabled=true;
 try{
  const result=await api('/api/lan/remote',setup);
  token.value='';
  $('remoteAgreement').checked=false;
  changedSections.delete('remote-connections');
  remoteProvisionRunning=true;
  remoteProvisionDeadline=Date.now()+result.timeout*1000;
  $('remoteProvisionStatus').textContent=result.message;
  remoteProvisionOperation=result.operation;
  beginOperationLog(result.operation);
  $('operationSummary').textContent='Local HTTPS in progress · Operation log';
  output('operationLog',result.output);
  await watchRemoteSetup();
 }finally{
  updateRemoteProvisionButton();
 }
});
$('remoteEnable').onclick=()=>run(async()=>{
 const fields=Object.fromEntries(remoteFields.map(key=>[key,remoteField(key).value.trim()]));
 if(fields.endpoint.includes('<dns-name>')){
  revealContext($('remoteEndpoint'));
  throw Error('Enter the DNS name on your HTTPS certificate.');
 }
 fields.endpoint=remoteOrigin(fields.endpoint);
 if(!await bcmCompanion.ask('Apply these Remote HTTPS settings?'))return;
 clearRemoteInvite();
 await api('/api/lan/remote',{operation:'enable',...fields});
 if(remoteSetupRequested){
  clearTimeout(remoteDraftTimer);
  await remoteDraftWrite;
  await api('/api/lan/remote',{operation:'certificate-draft',requested:false});
  remoteSetupRequested=false;
  remoteSetupDraftLoaded=false;
  remoteDnsEdited=false;
  $('remoteDnsToken').value='';
  $('remoteAgreement').checked=false;
 }
 remoteEdited.clear();
 changedSections.delete('remote-connections');
 await refreshRemote();
});
for(const [button,field,label] of [['remoteCopyLink','remoteLink','Pairing link'],['remoteCopyCode','remoteCode','Pairing code']]){
 $(button).onclick=()=>run(async()=>{
  const input=$(field);
  if(!input.value)return;
  await bcmCompanion.copyText(input.value,input);
  notify(label+' copied.');
 });
}
$('remoteInvite').onclick=()=>run(async()=>{
 if(remoteInviteBusy||!$('remotePairConnection').value)return;
 clearRemoteInvite();
 const connection=$('remotePairConnection').value;
 const exposed=connection==='http'?selectedSensitiveScopes():[];
 if(exposed.length&&!await bcmCompanion.ask('Local HTTP is not encrypted.\n\nAnyone who can read traffic on this network could use: '+exposed.join(', ')+'.\n\nCreate this pairing code anyway? Local HTTPS or Tailscale avoids this risk.'))return;
 const address=remoteConnection.status[connection].address;
 const version=remoteInviteVersion;
 remoteInviteBusy=true;
 renderConnections();
 let invite;
 const expiredBox=$('remoteInviteExpired');
 if(expiredBox)expiredBox.hidden=true;
 try{
  invite=await api('/api/lan/remote',{operation:'invite',connection,unencryptedConfirmed:exposed.length>0,control:$('remoteControl').checked,
     clipboard:!$('remoteClipboardScope').hidden&&$('remoteClipboard').checked,custom:$('remoteCustom').checked,
     configuration:$('remoteConfiguration').checked,
     'file-transfer':!$('remoteFileScope').hidden&&$('remoteFiles').checked,
     'remote-input':!$('remoteInputScope').hidden&&$('remoteInput').checked,
     streaming:!$('remoteStreamingScope').hidden&&$('remoteStreaming').checked,
     integrations:connection!=='http'&&!$('remoteIntegrationsScope')?.hidden&&Boolean($('remoteIntegrations')?.checked),
     'steam-downloads':$('remoteSteamDownloads').checked,
     'steam-install':$('remoteSteamInstall').checked,
     'steam-uninstall':$('remoteSteamUninstall').checked,
     'steam-view':$('remoteSteamView').checked,
     automation:!$('remoteAutomationScope')?.hidden&&Boolean($('remoteAutomation')?.checked)});
 }finally{
  remoteInviteBusy=false;
  renderConnections();
 }
 if(!onRemotePage()||version!==remoteInviteVersion||remoteConnection.status[connection]?.address!==address){
  await cancelRemoteInvite(invite.code);
  return;
 }
 remoteInviteConnection=connection;
 remoteInviteAddress=address;
 $('remoteCode').value=invite.code;
 $('remoteLink').value=invite.link;
 $('remoteInviteField').hidden=$('remoteCopyLink').disabled=$('remoteCopyCode').disabled=false;
 $('remoteStatus').textContent=(invite.qr?.length
  ? (connection==='http'?'Scan this QR with your device camera or use the link and code.':
     'Scan this QR in Remote or use the link and code.')
  : 'QR generation is unavailable. Use the link and code.')+' Keep this section open until pairing finishes. The code expires in five minutes.';
 if(invite.qr?.length){
  const canvas=$('remoteQr'), moduleSize=6, margin=4, size=(invite.qr.length+2*margin)*moduleSize;
  canvas.width=canvas.height=size;
  canvas.style.maxWidth='100%';
  const context=canvas.getContext('2d');
  context.fillStyle='#fff';context.fillRect(0,0,size,size);
  context.fillStyle='#000';
  invite.qr.forEach((row,y)=>row.forEach((bit,x)=>{if(bit)context.fillRect(
   (x+margin)*moduleSize,(y+margin)*moduleSize,moduleSize,moduleSize)}));
  canvas.hidden=false;
 }
 remoteInviteTimeout=setTimeout(()=>clearRemoteInvite(true),300000);
});
$('remotePairDevice').addEventListener('toggle',event=>{
 if(!event.currentTarget.open){clearRemoteInvite();resetPairPermissions();}
});
