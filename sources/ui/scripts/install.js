$('refreshState').onclick=()=>run(loadState);
$('restartManagedServices').onclick=()=>run(async()=>{if(!await bcmCompanion.ask('Restart installed Bazzite Companion services?\n\nIntentionally disabled services will remain stopped. Controllers and Remote may briefly disconnect. SSH, Steam and the display manager will not be restarted.'))return;const r=await api('/api/services/restart',{});notify(r.message);if(r.jobToken)watchOperation(r,'Service restart');});
async function waitForComponentJob(token, progress){
 while(true){
  await new Promise(resolve=>setTimeout(resolve,1500));
  const status=await api('/api/install/job?token='+encodeURIComponent(token));
  if(status.finished)return status;
  progress?.(status);
 }
}

async function reportWakeJob(path,data,statusId){
 output(statusId,'Applying wake settings…');
 try{
  const result=await api(path,data);
  output(statusId,result.message);
  if(!result.jobToken)return;
  const status=await watchComponentOperation(result,'Wake settings',{announce:false,refresh:false});
  if(!status)throw Error('Operation status is unavailable. Check Konsole and refresh the device list.');
  if(status.cancelled){output(statusId,'Wake settings cancelled.');notify('Wake settings cancelled.');return;}
  if(!status.success)throw Error(status.output.trim()||'Wake operation failed.');
  output(statusId,status.output.trim()||'Wake settings updated.');
 }catch(e){output(statusId,e.message);notify(e.message,true);}
}
$('operationClose').onclick=event=>{
 event.preventDefault();
 event.stopPropagation();
 const log=$('operationResult');
 log.dataset.dismissed=log.dataset.operation;
 log.hidden=true;
};
let operationTimer;
function finishOperationLog(success){
 clearTimeout(operationTimer);
 const log=$('operationResult'),token=log.dataset.operation;
 if(!success||/^(?:\s*\[?)(?:error|failed|warning|fatal|rollback|traceback)\b/im.test($('operationLog').textContent))return;
 operationTimer=setTimeout(()=>{if(log.dataset.operation===token)log.hidden=true;},20000);
}
function beginOperationLog(token){
 const log=$('operationResult');
 if(log.dataset.operation!==token){
  clearTimeout(operationTimer);
  log.dataset.operation=token;
  log.hidden=false;
  log.open=true;
 }
 return log;
}
async function watchComponentOperation(result,label,{announce=true,refresh=true,progress=null}={}){
 const token=result?.jobToken;
 if(!token){await loadState();return;}
 const epoch=installDraftEpoch;
 // Konsole runs independently; refresh only after the command actually exits.
 let status;
 const log=$('operationResult');
 const showProgress=state=>{
  progress?.(state);
  if(log.dataset.operation!==token)return;
  $('operationSummary').textContent=label+' in progress · Operation log';
  output('operationLog',state.output||result.message||'Waiting for operation output…');
 };
 beginOperationLog(token);
 showProgress({});
 try{status=await waitForComponentJob(token,showProgress);}
 catch(e){if(log.dataset.operation===token)$('operationSummary').textContent=label+' · Status unavailable';if(announce)notify('Could not check the operation: '+e.message,true);await loadState();return;}
 if(!status){
  if(log.dataset.operation===token)$('operationSummary').textContent=label+' · Status unavailable';
  await loadState();
  if(announce)notify('Operation is still running or its status is unavailable. Check Konsole and use Dashboard → Refresh status.',true);
  return;
 }
 if(log.dataset.operation!==token)return status;
 const summary=status.success?label+' finished':status.cancelled?label+' cancelled':label+' failed (exit '+status.exitCode+')';
 $('operationSummary').textContent=summary+' · Operation log';
 $('operationResult').dataset.source='component';
 if(log.dataset.dismissed!==token&&!status.success)log.open=true;
 output('operationLog',status.output||summary);
 finishOperationLog(status.success||status.cancelled);
 if(announce){
  if(status.success)completed(summary+'. See the operation log above.');
  else notify(summary+'. See the operation log above.',!status.cancelled);
 }
 if(refresh){
  await loadState();
  if(currentTab==='install'&&epoch===installDraftEpoch)resetInstallDraft();
  if(onRemotePage())await refreshRemote();
 }
 return status;
}
function watchOperation(result,label){void watchComponentOperation(result,label).catch(e=>notify(e.message,true));}
let installedPackages={};
function selectedComponents(){return [...wizard.querySelectorAll('[data-package]:checked:not(:disabled)')].map(x=>x.dataset.package)}
function packageLabel(id){return installedPackages[id]?.label||id}
let wizardStep=1,wizardFresh=false,wizardRepair=false,wizardMode='install',wizardPlan=null,wizardRequest=null;
let wizardBusy=false,wizardLoading=false,wizardPlanning=false,wizardGeneration=0,componentInventoryKey='';
let wizardResultsSuccessful=false;
const wizard=$('installWizard');
function packageStatus(id){
 const info=installedPackages[id];
 if(info?.partial)return 'Partially installed · Repair available';
 if(!info?.installed)return id==='decky'&&lastState?.deckyLoader===false?'Missing requirement · Decky Loader':'Not installed';
 const detail=info.stateLabel|| (info.missing?.length?'Needs attention':'Installed');
 return detail==='Installed'?detail:'Installed · '+detail;
}
function packageHealthy(id){const info=installedPackages[id];return info?.installed&&!info.partial&&(!info.health||['healthy','disabled'].includes(info.health))}
function packagePresent(id){const info=installedPackages[id];return !!(info?.installed||info?.partial)}
function packageNeedsInstall(id){
 const info=installedPackages[id];
 return !info?.installed||info.partial||['missing-dependencies','failed','pending-removal'].includes(info.health);
}
function packageEligible(id){
 if(installedPackages[id]?.required)return false;
 return wizardMode==='remove'?packagePresent(id):packageNeedsInstall(id)&&!(id==='decky'&&lastState?.deckyLoader===false);
}
function selectionState(){
 const selected=selectedComponents();
 const pending=wizardBusy||wizardLoading||wizardPlanning;
 wizard.querySelectorAll('[data-component-mode]').forEach(control=>control.disabled=pending);
 $('clearPackages').disabled=!selected.length||pending;
 $('installAll').disabled=pending||!wizard.querySelector('[data-package]:not(:disabled):not(:checked)');
 $('installPreview').disabled=pending||(!selected.length&&!wizardFresh&&!wizardRepair);
 $('componentSelectionNote').textContent=wizardLoading?'Checking installed components…':selected.length?
  selected.length+(selected.length===1?' optional component selected':' optional components selected'):
  wizardFresh||wizardRepair?'System Features only, plus existing components.':'Select optional components to '+wizardMode+'.';
}
function renderComponentInventory(){
 const inventory=$('componentInventory');
 const entries=Object.entries(installedPackages);
 const key=JSON.stringify([entries,lastState?.deckyLoader]);
 if(key!==componentInventoryKey){
  componentInventoryKey=key;
  inventory.innerHTML=entries.map(([id,info])=>'<div class="component-inventory-row"><div><strong>'+esc(info.label)+'</strong><small>'+esc(info.required?'Required':info.description)+'</small></div><span data-installed="'+esc(id)+'" class="badge '+(packageHealthy(id)?'success':'neutral')+'">'+esc(packageStatus(id))+'</span></div>').join('');
  const checked=new Set(selectedComponents());
  const required=entries.find(([,info])=>info.required);
  $('requiredPackage').innerHTML=required?'<div class="topline"><strong>'+esc(required[1].label)+' · Required</strong><span class="badge '+(packageHealthy(required[0])?'success':'neutral')+'">'+esc(packageStatus(required[0]))+'</span></div><p>'+esc(required[1].description)+'</p>':'';
  const groups=new Map();
  for(const [id,info] of entries){
   if(info.required)continue;
   if(!groups.has(info.group))groups.set(info.group,[]);
   groups.get(info.group).push('<label class="component-choice"><input type="checkbox" data-package="'+esc(id)+'"'+(checked.has(id)?' checked':'')+'><span><strong>'+esc(info.label)+'</strong><small>'+esc(info.description)+'</small></span><em data-installed="'+esc(id)+'">'+esc(packageStatus(id))+'</em></label>');
  }
  $('optionalPackages').innerHTML=[...groups].map(([group,rows])=>'<div><h3>'+esc(group)+' · Optional</h3><div class="component-grid">'+rows.join('')+'</div></div>').join('');
 }
 for(const input of wizard.querySelectorAll('[data-package]')){
  const id=input.dataset.package;
  input.disabled=!packageEligible(id)||wizardBusy||wizardLoading||wizardPlanning;
  if(!packageEligible(id))input.checked=false;
  input.closest('label').querySelector('em').textContent=packageStatus(id);
 }
 selectionState();
}
function clearComponentSelection(){wizard.querySelectorAll('[data-package]').forEach(input=>input.checked=false)}
function setComponentMode(mode){
 wizardMode=mode;wizardPlan=null;wizardRequest=null;
 clearComponentSelection();
 $('componentMode').hidden=wizardFresh||wizardRepair;
 for(const control of wizard.querySelectorAll('[data-component-mode]'))control.setAttribute('aria-pressed',String(control.dataset.componentMode===mode));
 $('componentOperationDescription').textContent=wizardFresh?'Choose additional functionality. You can continue with System Features only and add components later.':wizardRepair?'Choose optional components to repair alongside System Features.':mode==='remove'?'Select installed optional components to remove. Saved settings, mappings and pairing are kept.':'Select optional components to install or repair. Existing components remain installed.';
 $('installPreview').textContent=wizardFresh||wizardRepair?'Review':mode==='remove'?'Remove Selected':'Install Selected';
 $('installPreview').className='btn '+(mode==='remove'?'warning':'primary');
 $('installNow').textContent=mode==='remove'?'Confirm Removal':wizardFresh||wizardRepair?'Install':'Install Selected';
 $('installNow').className='btn '+(mode==='remove'?'warning':'primary');
 renderComponentInventory();
}
$('componentMode').onclick=event=>{
 const control=event.target.closest('[data-component-mode]');
 if(control&&!wizardPlanning&&!wizardLoading&&!wizardBusy&&control.dataset.componentMode!==wizardMode){
  setComponentMode(control.dataset.componentMode);$('wizardError').hidden=true;
 }
};
$('optionalPackages').onchange=selectionState;
$('clearPackages').onclick=()=>{clearComponentSelection();selectionState()};
$('installAll').onclick=()=>{wizard.querySelectorAll('[data-package]:not([disabled])').forEach(input=>input.checked=true);selectionState()};
function wizardShow(step){
 wizardStep=step;
 for(const panel of wizard.querySelectorAll('[data-wizard-step]'))panel.hidden=Number(panel.dataset.wizardStep)!==step;
 const removal=wizardMode==='remove';
 $('wizardHeading').textContent=['','Welcome',wizardFresh?'Optional components':wizardRepair?'Repair components':'Manage Components',removal?'Confirm component removal':'Review installation',removal?'Removing components':'Installation','Completion'][step];
 $('wizardStepLabel').textContent=wizardFresh?'Step '+step+' of 5':'';
 $('wizardStepLabel').hidden=!wizardFresh;
 $('componentSelectionNote').hidden=step!==2;
 $('wizardBack').hidden=step<=(wizardFresh?1:2)||step>=4;
 $('wizardError').hidden=true;
 $('wizardCancel').hidden=step>=4;
 $('wizardNext').hidden=step!==1;
 $('installPreview').hidden=step!==2;
 $('installNow').hidden=step!==3;
 const remoteOffer=step===5&&wizardFresh&&wizardResultsSuccessful&&!!installedModules['bcm-remote'];
 $('wizardRemoteOffer').hidden=$('wizardStartRemote').hidden=!remoteOffer;
 $('wizardDone').textContent=remoteOffer?'Configure Later':'Done';
 $('wizardDone').hidden=step!==5;
 $('wizardRetry').hidden=step!==5||wizardResultsSuccessful;
 wizard.querySelector('.wizard-body').scrollTop=0;
 $('wizardHeading').focus({preventScroll:true});
}
async function openInstallWizard(fresh,repair=false){
 if(wizardBusy||wizard.open)return;
 const generation=++wizardGeneration;
 wizardFresh=fresh;wizardRepair=repair;wizardResultsSuccessful=false;wizardPlanning=false;wizardLoading=true;
 setComponentMode('install');bcmCompanion.showDialog(wizard);wizardShow(fresh?1:2);
 try{
  const state=await loadState();
  if(generation!==wizardGeneration)return;
  wizardFresh=!!fresh||!state.application?.installed;
  wizardLoading=false;
  setComponentMode('install');wizardShow(wizardFresh?1:2);
 }catch(error){
  if(generation!==wizardGeneration)return;
  bcmCompanion.showError($('wizardError'),error.message);
  $('componentSelectionNote').textContent='Component status is unavailable. Reopen to retry.';
 }
}
$('installKdeLauncher').onclick=()=>openInstallWizard(true);
$('manageComponents').onclick=()=>openInstallWizard(false);
$('repairCore').onclick=()=>openInstallWizard(false,true);
$('refreshKdeMenu').onclick=()=>run(async()=>{const result=await api('/api/launcher/refresh',{});notify(result.message,!result.refreshed);await loadState()});
$('wizardNext').onclick=()=>wizardShow(2);
$('wizardBack').onclick=()=>wizardShow(Math.max(wizardFresh?1:2,wizardStep-1));
$('wizardCancel').onclick=()=>wizard.close();
$('wizardDone').onclick=()=>wizard.close();
$('wizardStartRemote').onclick=()=>{wizard.close();run(openGuidedSetup);};
$('wizardRetry').onclick=()=>{clearComponentSelection();renderComponentInventory();wizardShow(2)};
wizard.addEventListener('cancel',event=>{if(wizardBusy)event.preventDefault()});
wizard.addEventListener('close',()=>{
 wizardGeneration++;wizardPlanning=false;wizardLoading=false;clearComponentSelection();
 void loadState().catch(error=>notify(error.message,true));
});
$('installPreview').onclick=()=>run(async()=>{
 if(wizardBusy||wizardLoading||wizardPlanning)return;
 const generation=wizardGeneration,removal=wizardMode==='remove';
 const request={components:selectedComponents(),choice:'none',preferredController};
 if(!request.components.length&&!wizardFresh&&!wizardRepair)return;
 wizardPlanning=true;renderComponentInventory();
 try{
  const plan=await api(removal?'/api/install/uninstall/preview':'/api/install/preview',request);
  if(generation!==wizardGeneration||!wizard.open||wizardStep!==2)return;
  wizardRequest=request;wizardPlan=plan;
  const labels=removal?request.components.map(packageLabel):['System Features (required)',...(wizardFresh?['Manager and KDE integration']:[]),...request.components.map(packageLabel),
    plan.dependencies?.length?'System packages: '+plan.dependencies.join(', '):'No additional system packages reported',
    plan.services?.length?'Services and integrations: '+plan.services.join(', '):'Existing service configuration preserved'];
  $('wizardReview').innerHTML=labels.map(label=>'<li>'+esc(label)+'</li>').join('');
  $('wizardReviewDescription').textContent=removal?'The selected optional components and their owned resources will be removed. Their functions will be unavailable until reinstalled. Saved settings, shared dependencies and the KDE application will be kept.':'System Features include power and display manager recovery authorization. Konsole may ask for administrator authentication. Optional services and network interfaces follow the selected components and existing settings.';
  $('wizardPlanLabel').textContent=removal?'Removal details and dependencies':'Dependencies and installation plan';
  output('installLog',plan.output);
  $('installLog').closest('details').open=removal;
  wizardShow(3);
 }catch(error){if(generation===wizardGeneration){bcmCompanion.showError($('wizardError'),error.message);}}
 finally{if(generation===wizardGeneration){wizardPlanning=false;renderComponentInventory();}}
});
$('installNow').onclick=()=>run(async()=>{
 if(!wizardPlan||wizardBusy)return;
 const removal=wizardMode==='remove',label=removal?'Removal':'Installation';
 wizardBusy=true;wizardResultsSuccessful=false;wizardShow(4);
 const ids=removal?wizardRequest.components:['system-features',...wizardRequest.components];
 let result={success:true},before=Object.fromEntries(ids.map(id=>[id,packageHealthy(id)])),stateVerified=false;
 $('wizardProgress').textContent='Preparing '+label.toLowerCase()+'…';$('wizardLog').textContent='';
 try{
  if(removal||wizardPlan.components.length){
   const job=await api(removal?'/api/install/uninstall/start':'/api/install/start',{...wizardRequest,confirmed:true,...(removal?{removalToken:wizardPlan.removalToken}:{})});
   if(job.jobToken){
    result=await watchComponentOperation(job,label,{announce:false,refresh:false,progress:status=>{
     $('wizardProgress').textContent=status.cancelling?'Waiting for the package transaction to finish safely…':(status.output||'').trim().split('\n').at(-1)?.slice(0,200)||'Working in Konsole…';
     $('wizardLog').textContent=status.output||job.message;
    }});
   }
  }
  if(result?.success&&wizardFresh){
   const app=await api('/api/launcher/install',{});
   $('kdeInstallDetails').textContent=app.message;
  }
 }catch(error){result={success:false,output:error.message};}
 finally{
  try{await loadState();stateVerified=true}catch(error){result={...result,success:false,output:error.message}}
  wizardBusy=false;clearComponentSelection();renderComponentInventory();
  wizardResultsSuccessful=stateVerified&&!!result?.success&&(!wizardFresh||!!lastState?.application?.installed)&&
   ids.every(id=>removal?!packagePresent(id):!packageNeedsInstall(id));
  $('wizardResultTitle').textContent=result?.cancelled?label+' cancelled':wizardResultsSuccessful?label+' completed':label+' needs attention';
  $('wizardResults').innerHTML=ids.map(id=>{
   const status=packageStatus(id),done=stateVerified&&(removal?!packagePresent(id):!packageNeedsInstall(id));
   const detail=!stateVerified?'Status unavailable':removal?(done?'Removed':(result?.cancelled?'Cancelled · ':'Removal incomplete · ')+status):
    before[id]&&done?'Already installed · Skipped':done?status:result?.cancelled?'Cancelled · '+status:result?.success?status:'Failed · '+status;
   return '<div class="component-inventory-row"><strong>'+esc(packageLabel(id))+'</strong><span class="badge '+(done?'success':'neutral')+'">'+esc(detail)+'</span></div>';
  }).join('')+(wizardFresh?'<p>Manager: '+esc(stateVerified?(lastState?.application?.installed?'Installed':'Not installed'):'Status unavailable')+'</p>':'');
  $('wizardResultMessage').textContent=result?.cancelled?'The operation was cancelled. Review the current installation and retry when ready.':wizardResultsSuccessful?(removal?'The current component list has been refreshed.':'Review any pending reboot or setup in System Management.'):(result?.success?'The current installation still needs attention. Review the component results and retry when ready.':result?.output||'Review the operation log and retry the remaining components.').slice(-650);
  wizardShow(5);
 }
});
selectionState();
async function prepareApplication(request,plan,installManager){
 if(plan.components.length){
  const job=await api('/api/install/start',{...request,confirmed:true});
  if(job.jobToken){
   const status=await watchComponentOperation(job,'Installation',{refresh:false});
   if(!status?.success)throw Error(status?.cancelled?'Installation cancelled. Existing configuration was kept.':'Installation incomplete. Review the operation log before retrying.');
  }
 }
 if(installManager){
  const result=await api('/api/launcher/install',{});
  $('kdeInstallDetails').textContent=result.message;
 }
}
