let resetToken=null;
let cleanupMode=null;
async function previewCleanup(mode){
  const epoch=installDraftEpoch;
  resetToken=null;cleanupMode=null;
  $('resetConfirmArea').hidden=true;$('resetWord').value='';$('resetCheck').checked=false;
  const removeDependencies=mode==='complete'&&$('removeDependencies').checked;
  const r=await api('/api/reset/preview',{mode,removeDependencies});
  if(epoch!==installDraftEpoch||currentTab!=='install')return;
  output('resetLog',r.output);
  resetToken=r.resetToken;cleanupMode=mode;
  const phrase={uninstall:'UNINSTALL',complete:'CLEANUP',reset:'RESET'}[mode];
  $('cleanupWordLabel').textContent=`Type ${phrase} to confirm irreversible removal`;
  $('resetWord').placeholder=phrase;
  $('cleanupDescription').textContent={
   uninstall:'Remove installed components while keeping settings and certificates for reinstallation.',
   complete:'Permanently remove Manager data, certificates, settings and the KDE application.',
   reset:'Remove settings and components while keeping the KDE application.'
  }[mode];
  $('resetNow').textContent={uninstall:'Confirm Uninstall',complete:'Confirm Complete Cleanup',reset:'Confirm Component Reset'}[mode];
  $('resetConfirmArea').hidden=false;revealContext($('resetConfirmArea'));
  updateResetEnabled();notify('Cleanup preview generated. No changes made.');
}
$('resetPreview').onclick=()=>run(()=>previewCleanup('reset'));
$('uninstallPreview').onclick=()=>run(()=>previewCleanup('uninstall'));
$('completeCleanupPreview').onclick=()=>run(()=>previewCleanup('complete'));
$('removeDependencies').onchange=()=>{
 resetToken=null;
 $('resetConfirmArea').hidden=true;
 $('resetLog').hidden=true;
};
function updateResetEnabled(){
  const phrase={uninstall:'UNINSTALL',complete:'CLEANUP',reset:'RESET'}[cleanupMode];
  $('resetNow').disabled=!(resetToken&&cleanupMode&&$('resetWord').value===phrase&&$('resetCheck').checked);
}
$('resetWord').oninput=updateResetEnabled;$('resetCheck').onchange=updateResetEnabled;
$('resetNow').onclick=()=>run(async()=>{
  if(!resetToken||!cleanupMode)throw Error('Preview the selected cleanup mode first.');
  const phrase={uninstall:'UNINSTALL',complete:'CLEANUP',reset:'RESET'}[cleanupMode];
  if($('resetWord').value!==phrase||!$('resetCheck').checked)throw Error('Type '+phrase+' and confirm the cleanup.');
  const warning=$('cleanupDescription').textContent+' Continue with removal?';
  if(!await bcmCompanion.ask(warning))return;
  const mode=cleanupMode;
  const r=await api('/api/reset/start',{resetToken,mode,confirmation:phrase,confirmed:true,removeDependencies:mode==='complete'&&$('removeDependencies').checked});
  resetToken=null;cleanupMode=null;
  selectionState();
  completed(r.message,$('resetPanel'));$('resetConfirmArea').hidden=true;
  output('resetLog','Follow any administrator prompts in Konsole. The operation log will appear above when cleanup finishes.');
  const status=await watchComponentOperation(r,{reset:'Component reset',uninstall:'Uninstall',complete:'Complete Cleanup'}[mode],{refresh:false});
  if(status?.success)output('resetLog','Cleanup finished. You can close the Manager.');
  else if(status?.cancelled){output('resetLog','Cleanup cancelled. Review the current installation before retrying.');await loadState();}
  else if(status){output('resetLog','Cleanup is incomplete. Review the retained items and retry it from System Management → Install & Updates.');await loadState();}
});
