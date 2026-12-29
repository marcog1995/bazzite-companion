
let pendingManagerRelease=null;
let updateRefreshTimer=null;
let releaseCheck=null;
let downloadingUpdate=false;
let channelPreview=null;
let channelRequest=0;
const channelLabel=value=>value==='experimental'?'Experimental':'Stable';

function showManagerUpdate(status){
 const result=beginOperationLog(status.operation||'update');
 const label=/^Manager Refresh$|^=== Refresh summary ===/m.test(status.output||'')?'Manager refresh':'Manager update';
 const notes=(status.output||'').split('\n').filter(line=>/^(Verified active:|Verified Remote listener:|Kept stopped:|Keeping saved controller settings:|Remote remains paused|SERVICE CHECK:|WARNING:|REBOOT REQUIRED:|INSTALLATION INCOMPLETE)/.test(line));
 const warnings=notes.some(line=>/^(WARNING|SERVICE CHECK|REBOOT REQUIRED|INSTALLATION INCOMPLETE)/.test(line));
 const summary=label+(status.running?' in progress':status.success?(warnings?' finished with notices':' finished'):status.cancelled?' cancelled':' failed (exit '+status.exitCode+')');
 result.dataset.source='update';
 $('operationSummary').textContent=summary+' · Operation log';
 output('operationLog',[status.output||summary,...(status.success?[...new Set(notes)]:[])].join('\n'));
 if(!status.running)finishOperationLog(status.success&&!warnings);
}
async function watchManagerUpdate({reload=false,deadline=Date.now()+60*60*1000}={}){
 clearTimeout(updateRefreshTimer);
 try{
  const status=await api('/api/update/log');
  if(status.running || status.restarting){
   reload=true;
   showManagerUpdate(status);
  }else if(status.finished){
   if(reload && status.success){
    window.location.reload();
    return;
   }
   showManagerUpdate(status);
   return;
  }else if(!reload){
   return;
  }
 }catch(error){
  if(!reload)return;
 }
 if(Date.now()<deadline){
  updateRefreshTimer=setTimeout(()=>watchManagerUpdate({reload,deadline}),1500);
 }else{
  notify('Update status is unavailable. Reopen the Manager from KDE to check the installed version.',true);
 }
}
async function selectManagerRelease(){
 const epoch=installDraftEpoch;
 const input=$('managerUpdateZip');const chosen=input.files?.[0];if(!chosen)return;
 $('applyManagerUpdate').disabled=true;pendingManagerRelease=null;
 if(!/\.(zip|pyz)$/i.test(chosen.name))throw Error('Choose a .zip or .pyz release package');
 if(chosen.size<=0||chosen.size>24*1024*1024)throw Error('Package must be between 1 byte and 24 MiB');
 const response=await fetch('/api/update/upload?scope=manager&kind='+(/\.pyz$/i.test(chosen.name)?'pyz':'zip'),{
   method:'POST',headers:{'X-Bazzite-Token':TOKEN,'Content-Type':'application/zip'},body:chosen
 });
 const result=await response.json();if(epoch!==installDraftEpoch||currentTab!=='install')return;
 if(!response.ok)throw Error(result.error||'Package validation failed');
 showReleasePreview(result, chosen.name);
 input.value='';
}
function showReleasePreview(result, name){
 pendingManagerRelease=result;
 $('applyManagerUpdate').textContent=result.switchFrom?'Switch to '+channelLabel(result.channel):result.operation==='Refresh'?'Refresh Installed Version':'Install Selected Update';
 $('applyManagerUpdate').disabled=false;
 output('managerUpdatePreview',[
  `Selected: ${name}\nCurrent: ${result.currentVersion}\nRelease: ${result.version} (${result.channel})`,
  result.description,
  `Required and installed components: ${(result.componentLabels||result.components).join(', ')}`,
  `Origin: ${result.origin.message}\nSHA-256: ${result.sha256}`,result.notes,
 ].filter(Boolean).join('\n\n'));
}
const updateScope='The update adds any missing System Features, including power and display manager recovery permissions. Existing settings are kept.';
async function triggerSelfUpdate(){
 const currentVer=$('runningVersion')?.textContent||'this release';
 const operation=$('selfUpdateNow').textContent.startsWith('Refresh')?'Refresh':'Update';
 if(!await bcmCompanion.ask(`${operation} the installed Manager and all installed components to v${currentVer}?\n\n${updateScope}`))return;
 const result=await api('/api/update/self',{confirmed:true});
 showManagerUpdate({running:true,operation:result.jobToken,output:result.message});
 void watchManagerUpdate({reload:true});
}
if($('selfUpdateNow'))$('selfUpdateNow').onclick=$('managerUpdatePrimary').onclick=()=>run(triggerSelfUpdate);
if($('overviewSelfUpdate'))$('overviewSelfUpdate').onclick=()=>run(triggerSelfUpdate);
$('chooseManagerUpdate').onclick=()=>$('managerUpdateZip').click();
$('managerUpdateZip').onchange=()=>run(selectManagerRelease);
async function confirmManagerRelease(){
 const prepared=pendingManagerRelease;if(!prepared)throw Error('Select and validate a ZIP or PYZ first');
 const switching=Boolean(prepared.switchFrom);
 if(switching&&!$('updateCheck').checked)throw Error('Enable GitHub checks before switching channels.');
 const caution=prepared.origin.state==='published'?'':prepared.origin.message+'\n\n';
 const question=switching?
  `Switch from ${channelLabel(releaseCheck.channel)} ${prepared.switchFrom} to ${channelLabel(prepared.channel)} ${prepared.version}?\n\nThis can install an older version. Experimental releases may be unstable. Manager will back up portable settings and validate them with the target before updating all installed components. Pairings remain on this PC. Follow the prompts in Konsole.`:
  `${caution}${prepared.operation||'Update'} Manager and all installed components with release ${prepared.version}?\n\n${updateScope} Follow any prompts in Konsole. The Manager will show the operation log.`;
 if(!await bcmCompanion.ask(question)||prepared!==pendingManagerRelease)return;
 const result=await api('/api/update/start',{token:prepared.token,confirmed:true,...(switching?{switchTo:prepared.channel}:{})});
 $('applyManagerUpdate').disabled=true;pendingManagerRelease=null;
 showManagerUpdate({running:true,operation:result.jobToken,output:result.message});
 void watchManagerUpdate({reload:true});
}
$('applyManagerUpdate').onclick=()=>run(confirmManagerRelease);
function renderReleaseCheck(){
 const check=channelPreview||releaseCheck||{};
 const selector=$('releaseChannel');
 if(!channelPreview&&releaseCheck)selector.value=releaseCheck.channel;
 selector.disabled=!releaseCheck||!$('updateCheck').checked||downloadingUpdate;
 const channel=channelLabel(check.channel);
 const last=check.checked?new Date(check.checked*1000).toLocaleString():'Never';
 const status=downloadingUpdate?'Downloading and verifying…':check.loading?'Checking…':
  check.failed?'GitHub unavailable. Showing saved information.':
  check.checked&&!check.latest?'No valid release found.':
  check.switching?(check.canDownload?'Review compatibility before switching.':'Open the installed Manager with matching component versions to switch.'):
  check.available?'Update available.':'';
 $('releaseCheckStatus').textContent=[channel+' · Latest: '+(check.latest||'—'),'Last successful check: '+last,status].filter(Boolean).join(' · ');
 $('openReleasesPage').hidden=!check.available;
 $('downloadManagerUpdate').hidden=!check.canDownload;
 $('downloadManagerUpdate').textContent=check.switching?'Switch to '+channel:'Download Update';
 $('downloadManagerUpdate').disabled=downloadingUpdate||!!check.loading;
 $('checkForUpdates').disabled=downloadingUpdate||!!check.loading;
 $('releaseNotes').hidden=!check.notes;
 $('releaseNotesText').textContent=check.notes||'';
 renderDashboardAlerts();
}
async function loadReleaseCheck(periodic=false){
 if(!$('updateCheck').checked){channelRequest++;channelPreview=null;}
 const previous=releaseCheck;
 try{const result=await api('/api/update/check'+(periodic?'?periodic=1':''));
  if(previous!==releaseCheck&&result.checked<=releaseCheck?.checked)return;
  releaseCheck=result;
  renderReleaseCheck();
  if(!periodic&&previous?.checked!==result.checked&&releaseCheck.startupChecked&&releaseCheck.available&&!releaseCheck.failed)
   notify('Update available · '+releaseCheck.latest,'notice');
 }
 catch(_){/* The check is optional. Installation and updates from a file keep working. */}
}
async function previewChannel(){
 const channel=$('releaseChannel').value;
 const request=++channelRequest;
 pendingManagerRelease=null;
 $('applyManagerUpdate').disabled=true;
 $('applyManagerUpdate').textContent='Install Selected Update';
 $('managerUpdatePreview').hidden=true;
 channelPreview={channel,loading:true};
 renderReleaseCheck();
 try{
  const result=await api('/api/update/check',{channel});
  if(request!==channelRequest)return;
  channelPreview=result.switching?result:null;
  if(!result.switching)releaseCheck=result;
 }catch(error){
  if(request===channelRequest)channelPreview=null;
  throw error;
 }finally{renderReleaseCheck();}
}
$('releaseChannel').onchange=()=>run(previewChannel);
$('checkForUpdates').onclick=()=>run(async()=>{
 if(channelPreview)return previewChannel();
 const button=$('checkForUpdates');
 button.disabled=true;
 button.textContent='Checking…';
 try{releaseCheck=await api('/api/update/check',{});renderReleaseCheck();}
 finally{button.disabled=false;button.textContent='Check Now';}
});
$('dashboardCheckUpdates')?.addEventListener('click',()=>run(async()=>{
 const btn=$('dashboardCheckUpdates');
 const prev=btn.textContent;
 btn.disabled=true;
 btn.textContent='Checking…';
 try{
  releaseCheck=await api('/api/update/check',{});
  renderReleaseCheck();
  const msg=releaseCheck.failed?'Could not reach GitHub. Try again later.':
   releaseCheck.available?`Update available: v${releaseCheck.latest}.`:
   'Manager is up to date.';
  notify(msg,releaseCheck.failed?'notice':false);
 }finally{
  btn.disabled=false;
  btn.textContent=prev;
 }
}));
$('openReleasesPage').onclick=()=>run(()=>api('/api/update/page',{}));
$('downloadManagerUpdate').onclick=()=>run(async()=>{
 const epoch=installDraftEpoch;
 const check=channelPreview||releaseCheck;
 if(downloadingUpdate||!check?.canDownload)return;
 downloadingUpdate=true;
 renderReleaseCheck();
 try{
  const result=await api('/api/update/download',{version:check.latest,...(check.switching?{switchTo:check.channel}:{})});
  if(epoch!==installDraftEpoch||currentTab!=='install')return;
  showReleasePreview(result,result.name);
  if(result.switchFrom)await confirmManagerRelease();
  else $('applyManagerUpdate').focus();
 }finally{
  downloadingUpdate=false;
  renderReleaseCheck();
 }
});
