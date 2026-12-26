
let pendingManagerRelease=null;
let updateRefreshTimer=null;
let releaseCheck=null;
let downloadingUpdate=false;

function showManagerUpdate(status){
 const result=beginOperationLog(status.operation||'update');
 const summary=status.running?'Manager update in progress':status.success?'Manager update finished':status.cancelled?'Manager update cancelled':'Manager update failed (exit '+status.exitCode+')';
 result.dataset.source='update';
 $('operationSummary').textContent=summary+' · Operation log';
 output('operationLog',status.output||summary);
 if(!status.running)finishOperationLog(status.success);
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
 const migrateLegacy=lastState?.legacyExperimentalUpdate===true;
 const choice=migrateLegacy?'Switch this legacy installation to the Experimental update channel?\n\n':'';
 if(!confirm(`${choice}Update the installed Manager and all installed components to v${currentVer}?\n\n${updateScope}`))return;
 const result=await api('/api/update/self',{confirmed:true,migrateLegacy});
 showManagerUpdate({running:true,operation:result.jobToken,output:result.message});
 void watchManagerUpdate({reload:true});
}
if($('selfUpdateNow'))$('selfUpdateNow').onclick=$('managerUpdatePrimary').onclick=()=>run(triggerSelfUpdate);
if($('overviewSelfUpdate'))$('overviewSelfUpdate').onclick=()=>run(triggerSelfUpdate);
$('chooseManagerUpdate').onclick=()=>$('managerUpdateZip').click();
$('managerUpdateZip').onchange=()=>run(selectManagerRelease);
$('applyManagerUpdate').onclick=()=>run(async()=>{
 const prepared=pendingManagerRelease;if(!prepared)throw Error('Select and validate a ZIP or PYZ first');
 const caution=prepared.origin.state==='published'?'':prepared.origin.message+'\n\n';
 if(!confirm(`${caution}Install release ${prepared.version} and update the Manager and all installed components?\n\n${updateScope} Follow any prompts in Konsole. The Manager will show the operation log.`))return;
 const result=await api('/api/update/start',{token:prepared.token,confirmed:true});
 $('applyManagerUpdate').disabled=true;pendingManagerRelease=null;
 showManagerUpdate({running:true,operation:result.jobToken,output:result.message});
 void watchManagerUpdate({reload:true});
});
function renderReleaseCheck(){
 const check=releaseCheck||{};
 const channel=check.channel==='experimental'?'Experimental':'Stable';
 $('releaseCheckStatus').textContent=downloadingUpdate?'Downloading and verifying the update…':
  check.available?`${channel} version ${check.latest} is available.`:
  check.failed?'Could not reach GitHub. The Manager will try again later.':
  check.checked?`No newer ${channel} update. Checked ${new Date(check.checked*1000).toLocaleString()}.`:
  check.enabled===false?'Automatic checks are off.':'Not checked yet.';
 $('openReleasesPage').hidden=!check.available;
 $('downloadManagerUpdate').hidden=!check.canDownload;
 $('downloadManagerUpdate').disabled=downloadingUpdate;
 $('releaseNotes').hidden=!check.available||!check.notes;
 $('releaseNotesText').textContent=check.notes||'';
 renderDashboardAlerts();
}
async function loadReleaseCheck(){
 try{releaseCheck=await api('/api/update/check');renderReleaseCheck();}
 catch(_){/* The check is optional. Installation and updates from a file keep working. */}
}
$('checkForUpdates').onclick=()=>run(async()=>{releaseCheck=await api('/api/update/check',{});renderReleaseCheck();});
$('dashboardCheckUpdates')?.addEventListener('click',()=>run(async()=>{
 const btn=$('dashboardCheckUpdates');
 const prev=btn.textContent;
 btn.disabled=true;
 btn.textContent='Checking…';
 try{
  releaseCheck=await api('/api/update/check',{});
  renderReleaseCheck();
  const msg=releaseCheck.available?`Update available: v${releaseCheck.latest}.`:
   releaseCheck.failed?'Could not reach GitHub. Try again later.':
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
 if(downloadingUpdate||!releaseCheck?.available)return;
 downloadingUpdate=true;
 renderReleaseCheck();
 try{
  const result=await api('/api/update/download',{version:releaseCheck.latest});
  if(epoch!==installDraftEpoch||currentTab!=='install')return;
  showReleasePreview(result,result.name);
  $('applyManagerUpdate').focus();
 }finally{
  downloadingUpdate=false;
  renderReleaseCheck();
 }
});
