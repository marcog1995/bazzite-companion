const DIAGNOSTIC_STATUS={
 failed:{label:'Failed',kind:'danger',priority:0},
 warning:{label:'Warning',kind:'warning',priority:1},
 unavailable:{label:'Unavailable',kind:'neutral',priority:2},
 disabled:{label:'Disabled',kind:'neutral',priority:3},
 unsupported:{label:'Unsupported',kind:'neutral',priority:4},
 'not-checked':{label:'Not checked',kind:'neutral',priority:5},
 'not-needed':{label:'Not needed',kind:'neutral',priority:6},
 passed:{label:'Passed',kind:'success',priority:7},
};
const DIAGNOSTIC_CATEGORIES=[
 {id:'dependencies',title:'Dependencies'},
 {id:'services',title:'Managed & Dependency Services'},
 {id:'network',title:'Network & Remote'},
 {id:'controllers-input',title:'Controllers & Input'},
 {id:'displays-session',title:'Displays & Session'},
 {id:'sunshine-streaming',title:'Sunshine & Streaming'},
];
const DIAGNOSTIC_HOST_PLACEHOLDERS=[
 {id:'desktop-session',category:'displays-session',label:'Desktop session'},
 {id:'ydotool-socket',category:'controllers-input',label:'ydotool socket'},
 {id:'keyboard-shortcuts-service',category:'controllers-input',label:'Keyboard shortcuts service'},
 {id:'power-authorization',category:'dependencies',label:'Power commands authorization',feature:'system-power'},
 {id:'controller-configuration',category:'controllers-input',label:'Controller configuration validation',feature:'controller-input'},
];
function diagFeature(state,feature,label,description){
 const info=state?.componentState?.[feature];
 if(info){
  const stateKey=info.state||info.status||(info.health==='missing-dependencies'?'missing':
   info.health==='pending-reboot'?'pending-install':info.health==='pending-removal'?'pending-removal':
   !info.installed?'missing':info.health==='failed'?'failed':info.health==='configuration-required'?'configuration-required':
   info.enabled===false?'disabled':'installed');
  const stateLabel=info.stateLabel||DEPENDENCY_STATE_LABELS[stateKey]||stateKey;
  if(!info.installed&&stateKey==='missing')return {id:'feature:'+feature,label,status:'unavailable',detail:'Not installed. '+description};
  if(stateKey==='missing')return {id:'feature:'+feature,label,status:'failed',detail:info.missing?.length?
   'Missing: '+info.missing.join(', ')+'. Repair the component in Install & Updates.':'Installation incomplete. Repair the component in Install & Updates.'};
  if(stateKey==='pending-install')return {id:'feature:'+feature,label,status:'warning',detail:stateLabel+': '+(info.pending||[]).join(', ')+'.'};
  if(stateKey==='pending-removal')return {id:'feature:'+feature,label,status:'warning',detail:stateLabel+': '+(info.pendingRemoval||[]).join(', ')+'.'};
  if(stateKey==='configuration-required')return {id:'feature:'+feature,label,status:'warning',detail:stateLabel+'. '+description};
  if(stateKey==='failed')return {id:'feature:'+feature,label,status:'failed',detail:stateLabel+'. '+description};
  if(!info.installed)return {id:'feature:'+feature,label,status:'unavailable',detail:'Missing. '+description};
  const desired=Boolean(info.desired??info.enabled);
  if(!desired||info.enabled===false)return {id:'feature:'+feature,label,status:'disabled',detail:'Disabled in Settings. '+description};
  const runtime=feature==='bcm-remote'?state.interfaces?.['bcm-remote']:'';
  if(runtime==='Error'||runtime==='Unavailable')return {id:'feature:'+feature,label,status:'failed',detail:'Failed: runtime state is '+runtime+'.'};
  if(runtime==='Stopped'||runtime==='Disabled')return {id:'feature:'+feature,label,status:'warning',detail:'Enabled but runtime state is '+runtime+'.'};
  return {id:'feature:'+feature,label,status:'passed',detail:stateLabel+(runtime&&runtime!=='Running'?' · '+runtime:'')+'.'};
 }
 const components=state?.components||{};
 if(feature==='controller-input'&&state?.installed?.controllers)return {id:'feature:'+feature,label,status:'passed',detail:'Installed.'};
 const map={'clipboard':'clipboard','system-audio':'audio','display-hdr':'displays','system-power':'power','system-session':'session','system-controls':'system','steam-controls':'steam','display-manager':'display-manager','bcm-remote':'bcm-remote','remote-streaming':'remote-streaming','remote-input':'remote-input','keyboard-shortcuts':'keyboard','ssh-commands':'ssh'};
 const key=map[feature];
 if(key&&Object.hasOwn(components,key))return {id:'feature:'+feature,label,status:components[key]?'passed':'unavailable',detail:components[key]?'Installed.':'Not installed.'};
 return {id:'feature:'+feature,label,status:'not-checked',detail:'No state reported for this feature.'};
}
function diagDependencyItems(entries,labelCategory){
 if(!Array.isArray(entries)||!entries.length)return [{id:'dependency-inventory',label:'Dependency inventory',status:'unavailable',detail:'Dependency information is unavailable.'}];
 return entries.map(entry=>{
  const stateKey=dependencyStateKey(entry);
  let status='not-needed';
  if(stateKey==='installed')status='passed';
  else if(stateKey==='missing')status=entry.requirement==='required'?'failed':'warning';
  else if(stateKey==='pending-removal')status='warning';
  else if(stateKey==='pending-install')status='warning';
  else if(stateKey==='configuration-required')status='warning';
  else if(stateKey==='failed')status='failed';
  else if(stateKey==='disabled')status='disabled';
  const label=`${entry.name} (${entry.requirement==='required'?'required':'optional'})`;
  const statusDetail=dependencyStateLabel(entry)+'.';
  const detail=[statusDetail,entry.detail,entry.package?'Package: '+entry.package:'',entry.note].filter(Boolean).join(' · ');
  return {id:'dependency:'+entry.id,label,status,detail,state:stateKey,stateLabel:dependencyStateLabel(entry)};
 });
}
function diagServiceItems(services){
 if(!Array.isArray(services)||!services.length)return [];
 return services.map(service=>{
  const {unit,scope,state}=service;
  let status='unavailable';
  if(RUNNING_SERVICE_STATES.includes(state))status='passed';
  else if(state==='failed')status='failed';
  else if(state==='activating'||state==='deactivating'||state==='maintenance')status='warning';
  else if(state==='inactive'||state==='unknown'||state==='not-installed')status='unavailable';
  const label=SERVICE_LABELS[unit]||(/^gamescope-session(?:-plus)?@/.test(unit)?'Gamescope · Game Mode':unit);
  const scopeLabel=SERVICE_SCOPE_LABELS[scope]||scope||'Service';
  const detail=`${unit} · ${scopeLabel} · ${state==='unknown'?'Status unavailable':state[0].toUpperCase()+state.slice(1)}`;
  return {id:'service:'+scope+':'+unit,label,status,detail};
 });
}
function diagnosticCategoryData(state,live){
 const categories=Object.fromEntries(DIAGNOSTIC_CATEGORIES.map(category=>[category.id,{...category,items:[]}]));
 const entries=Array.isArray(state?.systemDependencies?.entries)?state.systemDependencies.entries:[];
 const nonStreaming=entries.filter(entry=>entry.group!=='streaming');
 const streamingDeps=entries.filter(entry=>entry.group==='streaming');
 for(const item of diagDependencyItems(nonStreaming))categories.dependencies.items.push({...item,category:'dependencies'});
 for(const item of diagDependencyItems(streamingDeps))categories['sunshine-streaming'].items.push({...item,category:'sunshine-streaming'});
 if(!nonStreaming.length&&!entries.length)categories.dependencies.items.push({id:'dependency-inventory',label:'Dependency inventory',status:'unavailable',detail:'Dependency information is unavailable.',category:'dependencies'});
 const services=state?.services||{};
 const model=serviceDisplayModel({dependencies:services.dependencies||[],managed:services.managed||[]});
 if(!model.managed.length)categories.services.items.push({id:'managed-services',label:'Manager services',status:'not-checked',detail:'No Manager services installed.',category:'services'});
 for(const item of diagServiceItems(model.managed))categories.services.items.push({...item,label:'Managed · '+item.label,category:'services'});
 if(!model.dependencies.length)categories.services.items.push({id:'dependency-services',label:'Dependency services',status:'not-checked',detail:'No system dependency services detected.',category:'services'});
 for(const service of model.dependencies){
  const item=diagServiceItems([service])[0];
  const combined=service.unit==='dbus.service'&&model.buses.length>1;
  const detail=combined?model.buses.map(bus=>`${SERVICE_SCOPE_LABELS[bus.scope]||bus.scope}: ${bus.state}`).join(' · '):item.detail;
  categories.services.items.push({...item,label:'Dependency · '+item.label,detail,category:'services'});
 }
 const remote=diagFeature(state,'bcm-remote','Remote feature','Hosts the paired web application.');
 categories.network.items.push({...remote,category:'network'});
 const interfaceState=state?.interfaces?.['bcm-remote'];
 if(interfaceState){
  const status=interfaceState==='Running'?'passed':interfaceState==='Starting'?'warning':interfaceState==='Error'||interfaceState==='Unavailable'?'failed':'unavailable';
  categories.network.items.push({id:'remote-backend',label:'Remote backend',status,detail:'Runtime state: '+interfaceState+'.',category:'network'});
 }else categories.network.items.push({id:'remote-backend',label:'Remote backend',status:'not-checked',detail:'No Remote backend state reported.',category:'network'});
 if(!live){
  categories.network.items.push({id:'remote-listeners',label:'Remote listeners',status:'not-checked',detail:'Refresh services or open Remote to check listeners.',category:'network'});
 }else if(!live.installed){
  categories.network.items.push({id:'remote-listeners',label:'Remote listeners',status:'unavailable',detail:'Remote component not installed.',category:'network'});
 }else{
  for(const [kind,row] of Object.entries(live.status||{})){
   const stateName=row?.state||'Not Configured';
   const status=stateName==='Active'?'passed':stateName==='Error'||stateName==='Unavailable'?'failed':stateName==='Starting'||stateName==='Stopping'?'warning':'unavailable';
   const detail=[stateName,row?.address,row?.message].filter(Boolean).join(' · ');
   categories.network.items.push({id:'listener:'+kind,label:(connectionLabels[kind]||kind)+' listener',status,detail,category:'network'});
  }
 }
 categories['controllers-input'].items.push({...diagFeature(state,'controller-input','Controller Input','Use controller mappings to run actions.'),category:'controllers-input'});
 categories['controllers-input'].items.push({...diagFeature(state,'keyboard-shortcuts','Keyboard Shortcuts','Run actions with keyboard shortcuts.'),category:'controllers-input'});
 categories['controllers-input'].items.push({...diagFeature(state,'ssh-commands','SSH Commands','Run actions from an SSH client.'),category:'controllers-input'});
 categories['controllers-input'].items.push({...diagFeature(state,'remote-input','Remote Input','Use pointer, keyboard or gamepad remotely.'),category:'controllers-input'});
 const session=state?.session||'';
 categories['displays-session'].items.push({...diagFeature(state,'display-hdr','Displays & HDR','Create, apply and preview display profiles.'),category:'displays-session'});
 categories['displays-session'].items.push({...diagFeature(state,'system-session','Session switching','Switch between Desktop Mode and Game Mode.'),category:'displays-session'});
 categories['displays-session'].items.push({...diagFeature(state,'display-manager','Display Manager Recovery','Advanced display manager recovery integration.'),category:'displays-session'});
 categories['displays-session'].items.push({id:'session-report',label:'Reported graphical session',status:session&&!/not installed/i.test(session)?'passed':'unavailable',detail:session||'No active session information reported.',category:'displays-session'});
 categories['sunshine-streaming'].items.push({...diagFeature(state,'remote-streaming','Remote Streaming','Stream the PC and recover saved display layouts.'),category:'sunshine-streaming'});
 if(!live){
  categories['sunshine-streaming'].items.push({id:'streaming-services',label:'Streaming services',status:'not-checked',detail:'Refresh services or open Remote to check streaming services.',category:'sunshine-streaming'});
 }else{
  const streaming=live.streaming||{};
  const flags=live.streamingServices||{};
  const bridge=Boolean(flags.bridgeActive??streaming.bridgeActive);
  const sunshine=Boolean(flags.managedSunshineActive??streaming.managedSunshineActive);
  const recovery=Boolean(flags.recoveryPending??streaming.recoveryPending);
  categories['sunshine-streaming'].items.push({id:'streaming-bridge',label:'Streaming bridge service',status:bridge?'passed':'unavailable',detail:bridge?'Running.':'Not running.',category:'sunshine-streaming'});
  categories['sunshine-streaming'].items.push({id:'sunshine-service',label:'Managed Sunshine service',status:sunshine?'passed':'unavailable',detail:sunshine?'Running.':'Not running.',category:'sunshine-streaming'});
  if(streaming.installed!==undefined){
   const configured=Boolean(streaming.configured);
   const status=!streaming.installed?'unavailable':configured?'passed':'warning';
   const detail=!streaming.installed?'Sunshine is not installed.':configured?'Configured'+(streaming.managed?' · managed profile':'')+(streaming.available?' · ready':'')+'.':'Streaming setup incomplete.';
   categories['sunshine-streaming'].items.push({id:'sunshine-config',label:'Sunshine configuration',status,detail,category:'sunshine-streaming'});
  }
  categories['sunshine-streaming'].items.push({id:'display-recovery',label:'Display recovery journal',status:recovery?'warning':'passed',detail:recovery?'A saved display layout needs recovery.':'No pending display recovery.',category:'sunshine-streaming'});
  for(const [index,warning] of (streaming.warnings||[]).entries())categories['sunshine-streaming'].items.push({id:'streaming-warning:'+index,label:'Streaming compatibility',status:'warning',detail:warning,category:'sunshine-streaming'});
 }
 const hostById=new Map((diagnosticHostChecks||[]).map(check=>[check.id,check]));
 for(const placeholder of DIAGNOSTIC_HOST_PLACEHOLDERS){
  const category=categories[placeholder.category];if(!category)continue;
  const host=hostById.get(placeholder.id);
  if(host)category.items.push({id:host.id,label:host.label||placeholder.label,status:host.status||'unavailable',detail:host.detail||'',category:category.id});
  else if(placeholder.feature&&state?.componentState?.[placeholder.feature]?.installed===false)
   category.items.push({...placeholder,status:'not-needed',detail:'Component not installed.'});
  else category.items.push({...placeholder,status:'not-checked',detail:diagnosticHostChecks?'No result returned. Run Checks again.':''});
  hostById.delete(placeholder.id);
 }
 for(const host of hostById.values()){
  const category=categories[host.category]||categories.dependencies;
  category.items.push({id:host.id,label:host.label||host.id,status:host.status||'unavailable',detail:host.detail||'',category:category.id});
 }
 return Object.values(categories);
}
function diagnosticRow(item){
 const meta=DIAGNOSTIC_STATUS[item.status]||DIAGNOSTIC_STATUS.unavailable;
 const row=document.createElement('li');row.className='check-row';row.dataset.status=item.status;
 const badge=document.createElement('span');badge.className='badge '+meta.kind;badge.textContent=meta.label;
 const body=document.createElement('span');
 const title=document.createElement('span');title.className='check-title';title.textContent=item.label;
 const detail=document.createElement('span');detail.className='check-detail';detail.textContent=item.detail||'';
 body.append(title,detail);row.append(badge,body);
 return row;
}
function diagnosticCategorySummary(sorted){
 const count=status=>sorted.filter(item=>item.status===status).length;
 const failed=count('failed'),warnings=count('warning'),disabled=count('disabled'),
  unavailable=count('unavailable'),unsupported=count('unsupported'),notChecked=count('not-checked'),
  notNeeded=count('not-needed'),passed=count('passed');
 if(failed||warnings){
  const parts=[];
  if(failed)parts.push(failed+' failed');
  if(warnings)parts.push(warnings+(warnings===1?' warning':' warnings'));
  return {text:parts.join(' · '),kind:failed?'danger':'warning'};
 }
 if(notChecked)return {text:'Not checked · '+notChecked,kind:'neutral'};
 if(disabled||unavailable||unsupported){
  const parts=[];
  if(disabled)parts.push(disabled+' disabled');
  if(unavailable)parts.push(unavailable+' unavailable');
  if(unsupported)parts.push(unsupported+' unsupported');
  return {text:parts.join(' · '),kind:'neutral'};
 }
 if(notNeeded&&!passed)return {text:'Not needed · '+notNeeded,kind:'neutral'};
 if(passed)return {text:'Passed · '+passed+(notNeeded?' · '+notNeeded+' not needed':''),kind:'success'};
 return {text:'Not checked',kind:'neutral'};
}
function renderDiagnostics(state=lastState,live=lastDashboardRemote){
 const root=$('diagnosticCategories');if(!root)return;
 const categories=diagnosticCategoryData(state,live);
 const all=categories.flatMap(category=>category.items.map(item=>({...item,categoryTitle:category.title})));
 const counts={failed:0,warning:0,passed:0,disabled:0,unavailable:0,unsupported:0,'not-checked':0,'not-needed':0};
 for(const item of all){const key=Object.hasOwn(counts,item.status)?item.status:'unavailable';counts[key]++;}
 const totalBadges=[];
 const badgeLabels={failed:'Failed',warning:'Warnings',passed:'Passed',disabled:'Disabled',
  unavailable:'Unavailable',unsupported:'Unsupported','not-checked':'Not checked','not-needed':'Not needed'};
 for(const key of ['failed','warning','passed','disabled','unavailable','unsupported','not-checked','not-needed']){
  const meta=DIAGNOSTIC_STATUS[key];
  const badge=document.createElement('span');
  badge.className='badge '+(counts[key]?meta.kind:'neutral');
  badge.dataset.diagnosticCount=key;
  badge.textContent=badgeLabels[key]+' · '+counts[key];
  totalBadges.push(badge);
 }
 $('diagnosticCounts').replaceChildren(...totalBadges);
 $('diagnosticSummaryText').textContent=
  `${counts.failed} failed · ${counts.warning} ${counts.warning===1?'warning':'warnings'} · ${counts.passed} passed · ${counts['not-checked']} not checked · ${counts['not-needed']+counts.unsupported} not applicable.`+
  (diagnosticHostChecks?' Includes live service and dependency checks.':' Host checks have not been run. Select Run Checks to verify host commands.');
 const alerts=$('diagnosticAlerts');
 const alertItems=all.filter(item=>item.status==='failed'||item.status==='warning');
 alerts.replaceChildren();
 if(alertItems.length){
  const heading=document.createElement('h3');heading.textContent='Failures and warnings';alerts.append(heading);
  for(const item of alertItems){
   const meta=DIAGNOSTIC_STATUS[item.status];
   const row=document.createElement('div');row.className='alert-row '+(item.status==='failed'?'danger':'warning');
   const badge=document.createElement('span');badge.className='badge '+(item.status==='failed'?'danger':'warning');badge.textContent=meta.label;
   const text=document.createElement('span');text.className='alert-text';text.textContent=`${item.categoryTitle} · ${item.label}: ${item.detail}`;
   row.append(badge,text);alerts.append(row);
  }
  alerts.hidden=false;
 }else alerts.hidden=true;
 root.replaceChildren();
 for(const category of categories){
  const sorted=[...category.items].sort((a,b)=>(DIAGNOSTIC_STATUS[a.status]?.priority??9)-(DIAGNOSTIC_STATUS[b.status]?.priority??9));
  const issueCount=sorted.filter(item=>item.status==='failed'||item.status==='warning').length;
  const summary=diagnosticCategorySummary(sorted);
  const section=document.createElement('details');
  section.className='details-card diagnostic-category';
  section.dataset.diagnosticCategory=category.id;
  section.dataset.detailsKey='diagnostic:'+category.id;
  section.dataset.defaultOpen=issueCount?'1':'0';
  section.open=Boolean(issueCount);
  const summaryEl=document.createElement('summary');
  const title=document.createElement('span');title.className='diagnostic-category-title';title.textContent=category.title;
  const badge=document.createElement('span');badge.className='badge '+summary.kind;badge.textContent=summary.text;
  const total=document.createElement('span');total.className='mini-note';total.textContent=sorted.length+(sorted.length===1?' check':' checks');
  summaryEl.append(title,badge,total);
  section.append(summaryEl);
  const body=document.createElement('div');body.className='details-body';
  const list=document.createElement('ul');list.className='check-list';
  if(sorted.length){
   for(const item of sorted)list.append(diagnosticRow(item));
  }else{
   list.append(diagnosticRow({status:'not-checked',label:'No checks',detail:'No checks are available for this category.'}));
  }
  body.append(list);section.append(body);root.append(section);
 }
 applyDetailsState(root);
}
$('runDiagnostic').onclick=()=>run(async()=>{
 const r=await api('/api/diagnose',{});
 diagnosticHostChecks=Array.isArray(r.checks)?r.checks:[];
 output('diagnosticLog',r.output||'No additional host check output returned.');
 $('diagnosticLogEmpty').hidden=true;
 await loadState();
 try{await refreshConnectionStatus();}catch(_){}
 renderDiagnostics();
 completed('Diagnostics checks completed.');
});
$('refreshDiagnosticState').onclick=()=>run(async()=>{
 await loadState();
 if(currentTab==='diagnostics'){try{await refreshConnectionStatus();}catch(_){}renderDiagnostics();}
 notify('Service status refreshed.');
});
async function exportSupportBundle(){
 const bundle=await api('/api/diagnostics/bundle');
 saveBlob(new Blob([bundle.content],{type:'text/plain;charset=utf-8'}),bundle.filename||'bazzite-companion-diagnostics.txt');
 notify('Sanitized support bundle exported.');
}
$('exportSupportBundle').onclick=()=>run(exportSupportBundle);
let bugReportContext=null;
let bugReportLoading=null;
function bugReportPayload(){
 const area=$('bugArea').value;
 const summary=$('bugTitle').value.trim();
 const steps=$('bugSteps').value.trim();
 const actual=$('bugActual').value.trim();
 const title=(summary||'Bug report')+(area?' — '+area:'');
 const lines=['### Area',area,''];
 if(summary)lines.push('### Summary',summary,'');
 lines.push('### Steps to reproduce',steps||'_Not provided._','');
 lines.push('### Expected vs actual behavior',actual||'_Not provided._','');
 if($('bugIncludeSystem').checked&&bugReportContext?.summaryMarkdown)lines.push(bugReportContext.summaryMarkdown.trim(),'');
 const body=lines.join('\n');
 return {title:title.slice(0,140),body};
}
function updateBugPreview(){
 const payload=bugReportPayload();
 $('bugPreview').textContent='# '+payload.title+'\n\n'+payload.body;
}
async function ensureBugReportContext(){
 if(bugReportContext)return bugReportContext;
 if(!bugReportLoading){
  bugReportLoading=api('/api/diagnostics/bug-report').then(result=>{
   bugReportContext=result;
   updateBugPreview();
   return result;
  }).finally(()=>{bugReportLoading=null;});
 }
 return bugReportLoading;
}
$('openBugReport').onclick=()=>run(async()=>{
 $('bugReportDetails').open=true;
 revealContext($('bugReportDetails'));
 await ensureBugReportContext();
 updateBugPreview();
});
$('bugReportDetails').addEventListener('toggle',()=>{
 if($('bugReportDetails').open)ensureBugReportContext().catch(()=>{});
});
for(const id of ['bugArea','bugTitle','bugSteps','bugActual','bugIncludeSystem']){
 $(id).addEventListener(id==='bugIncludeSystem'?'change':'input',updateBugPreview);
 if(id==='bugArea')$(id).addEventListener('change',updateBugPreview);
}
$('bugOpenGitHub').onclick=()=>run(async()=>{
 await ensureBugReportContext();
 const result=await api('/api/diagnostics/bug-report/open',bugReportPayload());
 notify(result.message||(result.opened?'Opened the GitHub issue form in your browser.':'Could not open your browser. Copy the report and open GitHub manually.'),!result.opened);
});
$('bugCopyReport').onclick=()=>run(async()=>{
 const text=$('bugPreview').textContent;
 await copyTextToClipboard(text);
 notify('Bug report copied to the clipboard.');
});
$('bugExportBundle').onclick=()=>run(exportSupportBundle);
updateBugPreview();
applyDetailsState($('bugReportDetails'));
