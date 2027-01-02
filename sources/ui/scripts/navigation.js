const NAV_GROUPS=[
 {id:'overview',label:'Overview',pages:['overview']},
 {id:'devices',label:'Devices & Connections',pages:['bcm-remote','screens','controllers','clipboard']},
 {id:'automation',label:'Automation',pages:['actions','automation','steam-library','shortcuts']},
 {id:'management',label:'Management',pages:['system','guides']},
];
const NAV_REGISTRY={
 overview:{title:'Dashboard',gate:null,guide:['docs-desktop'],
  icon:'<svg class="nav-icon" viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/></svg>'},
 'bcm-remote':{title:'Remote',gate:'bcm-remote',defaultTab:'remote-connections',guide:['docs-remote'],
  icon:'<svg class="nav-icon" viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="7" y="2" width="10" height="20" rx="2"/><path d="M11 18h2"/></svg>',
  tabs:[
   {id:'remote-connections',title:'Connections',gate:'bcm-remote',guide:['docs-remote']},
   {id:'remote-paired',title:'Paired Devices',gate:'bcm-remote',guide:['docs-remote','pair-and-install-the-app-on-your-device']},
   {id:'remote-wake',title:'Wake-on-LAN',gate:'bcm-remote',guide:['docs-remote','wake-on-lan']},
   {id:'remote-integrations',title:'External Integrations',gate:'bcm-remote',guide:['docs-remote','external-integrations']},
   {id:'remote-streaming',title:'Streaming',gate:'bcm-remote',guide:['docs-remote_streaming']},
  ]},
 screens:{title:'Displays',gate:'displays',defaultTab:'screens-profiles',guide:['docs-displays_and_audio'],
  icon:bcmCompanion.symbol('displays','nav-icon').outerHTML,
  tabs:[
   {id:'screens-profiles',title:'Display Profiles',gate:'displays',guide:['docs-displays_and_audio']},
   {id:'screens-gamemode',title:'Game Mode Display',gate:'displays',guide:['docs-displays_and_audio']},
   {id:'screens-cec',title:'HDMI-CEC',gate:'displays',guide:['docs-displays_and_audio','native-bazzite-hdmi-cec']},
  ]},
 controllers:{title:'Devices & Wake',gate:'controllers',defaultTab:'controller-devices',guide:['docs-devices'],
  icon:bcmCompanion.symbol('devices-wake','nav-icon').outerHTML,
  tabs:[
   {id:'controller-devices',title:'Devices',gate:'controllers',guide:['docs-devices']},
   {id:'controller-wake',title:'Wake Settings',gate:'controllers',guide:['docs-devices','wake-on-controller']},
  ]},
 clipboard:{title:'File Transfer',gate:'fileTransfer',guide:['docs-desktop','file-transfer'],
  icon:bcmCompanion.symbol('file-transfer','nav-icon').outerHTML},
 actions:{title:'Actions',gate:null,defaultTab:'steam',guide:['docs-desktop','run-actions'],
  icon:bcmCompanion.symbol('actions','nav-icon').outerHTML,
  tabs:[
   {id:'steam',title:'Run Actions',gate:'testActions',guide:['docs-desktop','run-actions']},
   {id:'custom',title:'Custom Actions',gate:null,guide:['docs-custom_actions']},
   {id:'aliases',title:'Aliases & SSH',gate:'actions',guide:['docs-action_aliases']},
  ]},
 'steam-library':{title:'Steam',gate:null,guide:['docs-steam'],icon:bcmCompanion.symbol('steam-library','nav-icon').outerHTML},
 automation:{title:'Apps & Automation',gate:null,guide:['docs-automation'],
  icon:bcmCompanion.symbol('automation','nav-icon').outerHTML},
 shortcuts:{title:'Shortcuts',gate:null,defaultTab:'controller-mappings',guide:['docs-shortcuts','controller-mappings'],
  icon:bcmCompanion.symbol('shortcuts','nav-icon').outerHTML,
  tabs:[
   {id:'controller-mappings',title:'Controller Mappings',gate:'controllers',guide:['docs-shortcuts','controller-mappings']},
   {id:'keyboard',title:'Keyboard',gate:'keyboard',guide:['docs-shortcuts','keyboard-shortcuts']},
   {id:'reference',title:'Reference & PDF',gate:'reference',guide:['docs-shortcuts','shortcut-reference']},
  ]},
 system:{title:'System Management',gate:null,defaultTab:'install',guide:['docs-desktop','manager-settings'],
  icon:'<svg class="nav-icon" viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M4 5h16M4 12h16M4 19h16M8 3v4m8 3v4m-6 3v4"/></svg>',
  tabs:[
   {id:'install',title:'Install & Updates',gate:null,guide:['docs-installation_and_updates']},
   {id:'manager-settings',title:'Settings',gate:null,guide:['docs-desktop','manager-settings']},
   {id:'diagnostics',title:'Diagnostics',gate:null,guide:['docs-maintenance','diagnostics']},
  ]},
 guides:{title:'Guides',gate:null,guide:['docs-desktop','guides'],
  icon:'<svg class="nav-icon" viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M12 5c-2-2-5-3-9-2v16c4-1 7 0 9 2m0-16c2-2 5-3 9-2v16c-4-1-7 0-9 2m0-16v16"/></svg>'},
};
const ROUTE_ALIASES={
 overview:{page:'overview',tab:'overview'},dashboard:{page:'overview',tab:'overview'},
 remote:{page:'bcm-remote',tab:'remote-connections'},
 connections:{page:'bcm-remote',tab:'remote-connections'},'paired-devices':{page:'bcm-remote',tab:'remote-paired'},
 wakeonlan:{page:'bcm-remote',tab:'remote-wake'},'remote-streaming':{page:'bcm-remote',tab:'remote-streaming'},
 screens:{page:'screens',tab:'screens-profiles'},displays:{page:'screens',tab:'screens-profiles'},
 'display-profiles':{page:'screens',tab:'screens-profiles'},
 'gamemode-display':{page:'screens',tab:'screens-gamemode'},
 'hdmi-cec':{page:'screens',tab:'screens-cec'},cec:{page:'screens',tab:'screens-cec'},
 'devices-wake':{page:'controllers',tab:'controller-devices'},
 'controller-devices':{page:'controllers',tab:'controller-devices'},
 'controller-wake':{page:'controllers',tab:'controller-wake'},
 'wake-settings':{page:'controllers',tab:'controller-wake'},
 'controller-mappings':{page:'shortcuts',tab:'controller-mappings'},
 wakeoncontroller:{page:'controllers',tab:'controller-wake'},
 clipboard:{page:'clipboard',tab:'clipboard'},
 steam:{page:'actions',tab:'steam'},
 automation:{page:'automation',tab:'automation'},'apps-automation':{page:'automation',tab:'automation'},
 custom:{page:'actions',tab:'custom'},aliases:{page:'actions',tab:'aliases'},
 keyboard:{page:'shortcuts',tab:'keyboard'},
 reference:{page:'shortcuts',tab:'reference'},
 install:{page:'system',tab:'install'},
 settings:{page:'system',tab:'manager-settings'},'manager-settings':{page:'system',tab:'manager-settings'},
 tools:{page:'system',tab:'manager-settings'},diagnostics:{page:'system',tab:'diagnostics'},
 guides:{page:'guides',tab:'guides'},
};
function defaultPageTab(pageId){
 const page=NAV_REGISTRY[pageId];
 if(!page.tabs)return pageId;
 return tabAvailable(page.defaultTab)?page.defaultTab:
  page.tabs.find(item=>tabAvailable(item.id))?.id||page.defaultTab;
}
function tabDefinition(tabId){
 for(const [pageId,page] of Object.entries(NAV_REGISTRY)){
  if(page.tabs){
   const tab=page.tabs.find(item=>item.id===tabId);
   if(tab)return {pageId,page,tab};
  }else if(pageId===tabId)return {pageId,page,tab:null};
 }
 return null;
}
function pageOfTab(tabId){
 const def=tabDefinition(tabId);
 return def?def.pageId:null;
}
function tabAvailable(tabId){
 const def=tabDefinition(tabId);
 if(!def)return false;
 if(def.tab)return !def.tab.gate||Boolean(installedModules[def.tab.gate]);
 if(def.page.tabs)return def.page.tabs.some(item=>!item.gate||Boolean(installedModules[item.gate]));
 return !def.page.gate||Boolean(installedModules[def.page.gate]);
}
function pageAvailable(pageId){
 const page=NAV_REGISTRY[pageId];
 if(!page)return false;
 if(page.gate)return Boolean(installedModules[page.gate]);
 if(page.tabs)return page.tabs.some(item=>!item.gate||Boolean(installedModules[item.gate]));
 return true;
}
function routeAvailable(pageId,tabId){
 if(!pageAvailable(pageId))return false;
 if(!tabId)return true;
 const def=tabDefinition(tabId);
 if(!def)return false;
 if(def.tab)return !def.tab.gate||Boolean(installedModules[def.tab.gate]);
 return true;
}
function routeForToken(token){
 let key=String(token??'').trim().replace(/^#/,'');
 if(!key)return null;
 try{key=decodeURIComponent(key);}catch(_){}
 key=key.toLowerCase();
 if(key.includes('/')){
  const [pageId,tabId]=key.split('/',2);
  if(NAV_REGISTRY[pageId]?.tabs?.some(item=>item.id===tabId))return {page:pageId,tab:tabId};
 }
 if(Object.hasOwn(NAV_REGISTRY,key))return {page:key,tab:defaultPageTab(key)};
 if(Object.hasOwn(ROUTE_ALIASES,key))return {...ROUTE_ALIASES[key]};
 const def=tabDefinition(key);
 if(def)return {page:def.pageId,tab:def.tab?key:def.pageId};
 return null;
}
function contextGuideFor(pageId,tabId){
 const page=NAV_REGISTRY[pageId];
 if(page?.tabs){
  const tab=page.tabs.find(item=>item.id===tabId);
  if(tab?.guide)return tab.guide;
 }
 return page?.guide||null;
}
function updateContextGuide(pageId,tabId){
 const page=NAV_REGISTRY[pageId];if(!page)return;
 const button=document.querySelector('#'+CSS.escape(pageId)+' > .page-heading [data-context-guide]');
 if(!button)return;
 const guide=contextGuideFor(pageId,tabId);
 button.dataset.guideTopic=guide?guide[0]:'';
 button.dataset.guideAnchor=guide&&guide[1]?guide[1]:'';
 const label=tabId&&page.tabs?page.tabs.find(item=>item.id===tabId)?.title||page.title:page.title;
 button.setAttribute('aria-label','Open guide for '+label);
}
function renderNavigationShell(){
 const groups=$('navGroups');groups.replaceChildren();
 for(const group of NAV_GROUPS){
  const wrap=document.createElement('div');wrap.className='nav-group';wrap.dataset.navGroup=group.id;
  const heading=document.createElement('div');heading.className='nav-group-title';heading.textContent=group.label;wrap.append(heading);
  for(const pageId of group.pages){
   const page=NAV_REGISTRY[pageId];if(!page)continue;
   const button=document.createElement('button');button.type='button';button.dataset.tab=pageId;button.title=page.title;
   button.innerHTML=page.icon+'<span>'+esc(page.title)+'</span>';
   button.onclick=()=>navigatePage(pageId);
   wrap.append(button);
  }
  groups.append(wrap);
 }
 for(const [pageId,page] of Object.entries(NAV_REGISTRY)){
  const bar=document.querySelector('[data-subtab-bar="'+pageId+'"]');
  if(!bar||!page.tabs)continue;
  bar.replaceChildren(...page.tabs.map(tabDef=>{
   const button=document.createElement('button');button.type='button';button.id='tab-'+tabDef.id;
   button.dataset.tab=tabDef.id;button.setAttribute('role','tab');button.setAttribute('aria-controls',tabDef.id);
   button.textContent=tabDef.title;button.onclick=()=>tab(tabDef.id);
   return button;
  }));
  bar.addEventListener('keydown',event=>{
   if(!['ArrowLeft','ArrowRight','Home','End'].includes(event.key))return;
   const buttons=[...bar.querySelectorAll('[role=tab]')].filter(button=>!button.hidden);
   if(!buttons.length)return;
   const index=buttons.indexOf(document.activeElement);
   if(index<0)return;
   event.preventDefault();
   const next=event.key==='Home'?0:event.key==='End'?buttons.length-1:
    (index+(event.key==='ArrowRight'?1:-1)+buttons.length)%buttons.length;
   buttons[next].click();buttons[next].focus();
  });
 }
 for(const pageId of Object.keys(NAV_REGISTRY)){
  const pageEl=$(pageId);if(!pageEl)continue;
  const header=pageEl.querySelector(':scope > .page-heading');if(!header)continue;
  const actions=header.querySelector('.page-actions')||header;
  const button=document.createElement('button');button.type='button';button.className='btn tiny ghost context-guide icon-only';
  button.dataset.contextGuide=pageId;
  button.innerHTML=NAV_REGISTRY.guides.icon;
  button.title=pageId==='guides'?'Using Guides':'Guide';
  button.setAttribute('aria-label',pageId==='guides'?'Using Guides':'Guide');
  button.onclick=()=>{const topic=button.dataset.guideTopic;if(topic)tab('guides',topic,button.dataset.guideAnchor||'');};
  actions.append(button);
 }
 document.querySelectorAll('[data-goto]').forEach(button=>{button.onclick=()=>tab(button.dataset.goto,button.id==='wakeOpenAutomations'?'profile':'');});
}
function navigatePage(pageId){
 const page=NAV_REGISTRY[pageId];if(!page)return false;
 return tab(defaultPageTab(pageId));
}
function applyNavigationState(pageId,tabId){
 document.querySelectorAll('.view').forEach(panel=>{
  const active=panel.id===pageId;panel.classList.toggle('visible',active);panel.setAttribute('aria-hidden',String(!active));
 });
 document.querySelectorAll('.tab-panel').forEach(panel=>{
  const active=panel.id===tabId;panel.classList.toggle('visible',active);panel.setAttribute('aria-hidden',String(!active));
 });
 document.querySelectorAll('#mainNav button[data-tab]').forEach(button=>{
  const active=button.dataset.tab===pageId;button.classList.toggle('active',active);
  if(active)button.setAttribute('aria-current','page');else button.removeAttribute('aria-current');
 });
 document.querySelectorAll('.subtabs[data-subtab-bar] [role=tab]').forEach(button=>{
  const active=button.dataset.tab===tabId;button.setAttribute('aria-selected',String(active));button.tabIndex=active?0:-1;
 });
 const strip=document.querySelector('.subtabs[data-subtab-bar] [aria-selected=true]')?.parentElement;
 if(strip)bcmCompanion.sectionChanged(strip);
 updateContextGuide(pageId,tabId);
}
function syncHash(tabId){
 try{const target='#'+tabId;if(location.hash!==target)history.replaceState(null,'',target);}catch(_){}
}
function routeFromLocationHash(){
 const raw=location.hash.replace(/^#/,'');
 if(!raw||raw.startsWith('guide-'))return null;
 return routeForToken(raw);
}
function selectorAvailable(state,selector){
 const audio=selector==='audio';
 const info=state.componentState?.[audio?'system-audio':'display-hdr'];
 return Boolean(state.components?.[audio?'audio':'displays'])&&info?.enabled!==false;
}
let sleepTimerAvailable=false;
function powerControlsAvailable(state){
 const components=state?.components||{}, enabled=state?.componentEnabled||{};
 const info=state?.componentState?.['system-power'];
 const installed=components.power===true||(components.power===undefined&&(info?.installed===true||enabled.power===true));
 if(!installed)return false;
 if(enabled.power===false||enabled['system-power']===false)return false;
 if(info&&(info.installed===false||info.enabled===false))return false;
 return true;
}
function updateNavigation(state){
 const components=state.components||{};
 const transferWasAvailable=installedModules.fileTransfer;
 const controllers=Boolean(state.installed?.controllers);
 const actionModules=['audio','displays','power','session','steam','system','display-manager'];
 const testActions=actionModules.some(module=>components[module])||Boolean(state.customActions);
 const actions=testActions||Boolean(components.clipboard);
 installedModules={...components,controllers,actions,testActions,
  fileTransfer:state.fileTransfer===true,reference:controllers||Boolean(components.keyboard||components.ssh&&actions)};
 if(installedModules.fileTransfer&&!transferWasAvailable)queueLiveTransfers();
 document.querySelectorAll('[data-module-panel]').forEach(panel=>{panel.hidden=!installedModules[panel.dataset.modulePanel]});
 const selectors=$('deviceSelectionPanel');
 for(const button of selectors.querySelectorAll('button'))button.hidden=!selectorAvailable(state,button.dataset.deviceSelect);
 selectors.hidden=!selectors.querySelector('button:not([hidden])');
 sleepTimerAvailable=powerControlsAvailable(state);
 $('sleepTimerPanel').hidden=!sleepTimerAvailable;
 if(!sleepTimerAvailable)renderSleepTimer(null);
 $('remoteClipboardScope').hidden=!installedModules.clipboard;
 const wakeAnchor=$(installedModules['bcm-remote']?'lanWakePosition':'lanWakeFallback');
 if(wakeAnchor.nextElementSibling!==$('lanWakePanel'))wakeAnchor.after($('lanWakePanel'));
 $('sshStatus').textContent=installedModules.ssh?'The SSH control method is installed.':
  'Install the SSH control method under System Management → Install & Updates to connect using SSH. Aliases can still be used with other controls.';
 $('sshPdf').hidden=!installedModules.ssh;
 updateCategoryChoices();
 const mappingsWereHidden=$('controllerMappings').hidden;
 $('controllerMappings').hidden=!installedModules.controllers;
 $('controllerMappingHelp').hidden=installedModules.controllers;
 if(currentTab==='controller-mappings'&&installedModules.controllers&&mappingsWereHidden)run(loadController);
 document.querySelectorAll('#mainNav button[data-tab]').forEach(button=>{
  // Keep every page visible so the guides match the menu before installation.
  const available=pageAvailable(button.dataset.tab),title=NAV_REGISTRY[button.dataset.tab].title;
  button.classList.toggle('locked',!available);
  button.title=available?title:title+' · Not installed';
  if(available)button.removeAttribute('aria-description');
  else button.setAttribute('aria-description','Not installed. Opens Install & Updates.');
 });
 document.querySelectorAll('.subtabs[data-subtab-bar] [role=tab]').forEach(button=>{button.hidden=!tabAvailable(button.dataset.tab);});
 document.querySelectorAll('#navGroups .nav-group').forEach(group=>{
  const buttons=[...group.querySelectorAll('button[data-tab]')];group.hidden=buttons.every(button=>button.hidden);
 });
 bcmCompanion.enhanceSelects?.(document);
 document.querySelectorAll('[data-goto]').forEach(button=>{
  const route=routeForToken(button.dataset.goto);
  button.hidden=Boolean(route&&!routeAvailable(route.page,route.tab));
 });
 const currentPage=pageOfTab(currentTab);
 const unavailable=!currentTab||!currentPage||!routeAvailable(currentPage,currentTab);
 if(unavailable){
  let fallback='overview';
  if(currentPage&&pageAvailable(currentPage)){
   fallback=defaultPageTab(currentPage);
  }
  if(!tab(fallback)){
   const target=$(currentPage)||$(currentTab);if(target)target.inert=true;
   notify('This component is unavailable. Leave this page when you are ready to discard its unsaved changes.',true);
  }
 }else{
  const current=$(currentTab);if(current)current.inert=false;
  updateContextGuide(currentPage,currentTab);
 }
}

let installDraftEpoch=0;
// Leaving Install & Updates discards only unsubmitted choices and previews.
// Installed components, running services and saved settings are not modified.
function resetInstallDraft(){
  installDraftEpoch++;
  if(!wizard.open)clearComponentSelection();
  selectionState();
  for(const id of ['installLog','managerUpdatePreview','resetLog']){
    const el=$(id);el.textContent='';el.hidden=true;
  }
  $('managerUpdateZip').value='';
  pendingManagerRelease=null;
  channelPreview=null;
  channelRequest++;
  if(releaseCheck)renderReleaseCheck();
  $('applyManagerUpdate').textContent='Install Selected Update';
  $('applyManagerUpdate').disabled=true;
  resetToken=null;cleanupMode=null;
  $('resetConfirmArea').hidden=true;
  $('resetWord').value='';
  $('resetCheck').checked=false;
  $('removeDependencies').checked=true;
  $('resetNow').disabled=true;
  $('resetNow').textContent='Confirm Component Reset';
  $('cleanupWordLabel').textContent='Confirmation phrase';
  $('cleanupDescription').textContent='';
}
class DraftSections extends Set {
 add(id){$(id)?.classList.add('has-draft');return super.add(id)}
 delete(id){$(id)?.classList.remove('has-draft');return super.delete(id)}
 clear(){for(const id of this)this.delete(id)}
}
const changedSections=new DraftSections();
const draftControls='#controllerRows input:not([type=search]):not([data-selector-search]),#controllerRows select,#controllerSync,#keyboardRows input:not([type=search]):not([data-selector-search]),#keyboardRows select,#aliasActionRows input:not([type=search]):not([data-selector-search]),#screenDescription,#screenOutputs input:not([type=search]):not([data-selector-search]),#screenOutputs select,#screenAudioPanel input:not([type=search]):not([data-selector-search]),#screenAudioPanel select,#custom input:not([type=hidden]):not([type=search]):not([data-selector-search]),#remoteAdvanced input:not([type=search]):not([data-selector-search]),#remoteDnsToken';
function trackDraft(event){
 if(event.target.matches?.('input[type=search],[data-selector-search]'))return;
 if(!event.target.matches?.(draftControls))return;
 const container=event.target.closest?.('[data-section], .view');
 const section=container?(container.dataset.section||container.id):'';
 if((section==='screens'||section==='screens-profiles')&&typeof syncScreenDraftState==='function'){
  readScreen();
  syncScreenDraftState();
  return;
 }
 if(section==='keyboard'&&typeof syncKeyboardDraftState==='function'){
  syncKeyboardDraftState();
  return;
 }
 if(section==='controller-mappings'&&typeof syncControllerDraftState==='function'){
  syncControllerDraftState();
  return;
 }
 if(section==='aliases'&&typeof syncAliasesDraftState==='function'){
  syncAliasesDraftState();
  return;
 }
 if(section==='custom'&&typeof syncCustomDraftState==='function'){
  syncCustomDraftState();
  return;
 }
 if(section)changedSections.add(section);
}
document.addEventListener('input',trackDraft);
document.addEventListener('change',trackDraft);
function resetSection(which){
 const section=$(which);if(!section)return;
 if(which==='install')resetInstallDraft();
 if(which==='bcm-remote'||pageOfTab(which)==='bcm-remote'){
  $('remoteConnectionError').hidden=true;
  clearRemoteInvite();
  streamingSettingsDirty=false;
  remoteEdited.clear();
  $('remoteNetwork').value='';
  $('remoteHttpsNetwork').value='';
  $('remoteStreamingSaveStatus').textContent='';
  $('remoteDnsToken').value='';
  $('remoteAgreement').checked=false;
  remoteDnsEdited=false;
  remoteSetupDraftLoaded=false;
  resetPairPermissions();
  $('lanWakeMessage').textContent='';
  $('lanWakeMessage').hidden=true;
 }
 if(which==='reference')refSelected.clear();
 if(which==='screens'||which==='screens-profiles'){
  discardScreenDraft();
  setProfileVisibility(false);$('streamProfiles').replaceChildren();curScreen='';selectedOutputId='';$('screenSnap').checked=true;$('displayLayoutSvg').replaceChildren();$('displayLayoutSvg').hidden=false;$('displayLayoutDetails').textContent='';const fb=$('displayLayoutFallback');if(fb){fb.textContent='';fb.hidden=true;}$('displayMonitorBar')?.replaceChildren();}
 if(which==='steam'){
  $('actionTestCommand').value='';
  $('actionSearch').value='';
  filterActions('','');
 }
 if(which==='custom'){
  section.querySelectorAll('input:not([type=hidden])').forEach(el=>{el.value='';});
  section.querySelectorAll('[data-category-picker]').forEach(picker=>picker.querySelector('[data-category-value="custom"]').click());
  $('customImportFile').value='';$('customImportFileLabel').textContent='No file selected';
  customSuggestedName='';
  selectCustomMethod('import');
 }
 if(which==='keyboard'){stopShortcutRecording('');keyboard=null;}
 if(which==='aliases')aliasRegistry=null;

 if(which==='reference'){
  $('referencePreview').innerHTML='<p class="mini-note">Loading saved mappings…</p>';
  if($('referencePreviewSelector'))$('referencePreviewSelector').replaceChildren();
 }
 section.querySelectorAll('pre[id$="Log"]').forEach(el=>{el.textContent='';el.hidden=true;});
 section.querySelectorAll('.category-options').forEach(el=>{el.hidden=true;});
 section.querySelectorAll('.category-current').forEach(el=>el.setAttribute('aria-expanded','false'));
 $('toast').style.display='none';
 changedSections.delete(which);
}
function tab(which,guide,anchor,discard=false){
 const route=routeForToken(which);
 if(!route){notify('This page is unavailable.','notice');return false;}
 const {page:pageId,tab:tabId}=route;
 if(!routeAvailable(pageId,tabId)){
  if(currentTab!=='install')tab('install');
  notify('Install the required component here to open '+NAV_REGISTRY[pageId].title+'.','notice');return false;
 }
 const oldPage=pageOfTab(currentTab);
 if(currentTab===tabId&&oldPage===pageId){
  if(guide&&pageId==='guides')run(()=>loadGuides(guide,anchor));
  updateContextGuide(pageId,tabId);
  return true;
 }
 const oldTab=currentTab;
 const editor=oldTab==='automation'?$('automationTools'):oldTab==='controller-wake'?$('wakeAutomationsHost'):null;
 if(editor?.dataset.dirty&&!discard){
   bcmCompanion.ask('Discard this unsaved editor?').then(ok=>{if(ok&&currentTab===oldTab)tab(which,guide,anchor,true);});
   return false;
  }
 if(editor&&discard){editor.dataset.editing='';delete editor.dataset.dirty;}
 const pageChanged=Boolean(oldPage&&oldPage!==pageId);
 if(pageChanged){
  const dirty=[...changedSections].filter(id=>pageOfTab(id)===oldPage);
  if(dirty.length&&!discard){
   bcmCompanion.ask('Leave this section and discard unsaved changes?').then(ok=>{if(ok&&currentTab===oldTab)tab(which,guide,anchor,true);});
   return false;
  }
  const oldDef=NAV_REGISTRY[oldPage];
  const sectionsToReset=new Set([...(oldDef?.tabs?.map(item=>item.id)||[oldPage]),...dirty]);
  for(const id of sectionsToReset)resetSection(id);
 }
 if(oldPage)resetDetailsForRoute(oldPage,oldTab,pageChanged||oldTab!==tabId);
 stopShortcutRecording('');
 currentTab=tabId;
 if(tabId==='overview'&&desktopPreferences){$('pcPanels').replaceChildren();monitorDashboard();}
 if(tabId==='steam-library')bcmCompanion.steamPage($('steamLibrary'),data=>api('/api/pc-status',data),data=>api('/api/automation',data),quitActiveGame,true,guide==='downloads'?'Downloads':'Library');
 if(tabId==='automation')bcmCompanion.actions($('automationTools'),data=>api('/api/automation',data),guide==='profile'?'profile':'launch',true);
 if(tabId==='manager-settings')bcmCompanion.desktop($('desktopTools'),data=>api('/api/desktop',data),data=>{
   desktopPreferences=data;
   $('pcPanels').replaceChildren();
   monitorDashboard();
 });
 $('integrationWizard').replaceChildren();
 if(tabId==='remote-integrations'){
  const root=document.createElement('div');
  $('integrationWizard').append(root);
  const manage=data=>api('/api/lan/remote',{operation:'integrations',...data});
  bcmIntegrations(root,manage,(endpoint,credential)=>manage({op:'probe',endpoint,credential}),()=>tab('remote-connections'));
 }
 applyNavigationState(pageId,tabId);
 window.scrollTo({top:0,left:0,behavior:'instant'});
 syncHash(tabId);
 if(installedModules.controllers){
  if(tabId==='controller-mappings'&&!changedSections.has(tabId)){
   $('controllerSelect').value=preferredController;
   run(loadController);
  }else if(tabId==='controller-devices'||tabId==='controller-wake'){
   run(loadWakeDevices);
  }
 }
 if(pageId==='bcm-remote'&&oldPage!==pageId){
  run(async()=>{await loadState();await refreshRemote();await watchRemoteSetup();});
  run(refreshLanWake);
 }
 if(tabId==='manager-settings'&&!installedModules['bcm-remote'])run(refreshLanWake);
 if(tabId==='steam'){
  run(refreshSleepTimer);
  if(!actionTestGroups.length)run(loadActionsTest);
 }
 if(tabId==='custom'&&!Object.keys(customRegistry.actions||{}).length&&!document.querySelector('#customActionsList [data-custom-action]'))run(loadCustomActions);
 if(tabId==='aliases'&&(!aliasRegistry||!document.querySelector('#aliasActionRows [data-alias-row]')))run(loadAliases);
 if(tabId==='keyboard'&&!keyboard)run(loadKeyboard);
 if(tabId==='reference'&&!refDoc)run(loadReference);
 if(tabId==='screens-profiles'){
  if(!screenBaseline)run(loadScreens);
  else displayScreen();
 }else if(pageId==='screens'&&!screens){
  run(loadScreens);
 }
 if(tabId==='screens-gamemode'||tabId==='screens-cec')run(loadGameModeAndCec);
 if(tabId==='clipboard'&&installedModules.fileTransfer)run(refreshTransfers);
 if(tabId==='guides')run(()=>loadGuides(guide,anchor));
 if(tabId==='diagnostics')run(async()=>{try{await refreshConnectionStatus();}catch(_){}renderDiagnostics();});
 queueLive(['*']);
 return true;
}
window.addEventListener('hashchange',()=>{
 const route=routeFromLocationHash();
 if(!route)return;
 if(route.tab===currentTab&&route.page===pageOfTab(currentTab))return;
 tab(route.tab);
});
function reorderControllerSelect(select,order){
 if(!select)return;
 const chosen=select.value;
 for(const kind of order){const item=select.querySelector('option[value="'+kind+'"]');if(item)select.appendChild(item);}
 if([...select.options].some(option=>option.value===chosen))select.value=chosen;
}
function updatePreferredControllerUI(s){
 preferredController=s.preferredController||'steam';
 controllersInstalled=Boolean(s.installed?.controllers);
 const order=s.controllerOrder||[preferredController,...CONTROLLER_ORDER.filter(k=>k!==preferredController)];
 reorderControllerSelect($('controllerSelect'),order);
 reorderControllerSelect($('controllerPreferred'),order);
 $('controllerPreferred').value=preferredController;
 if(!controllerPreferenceInitialized){
  $('controllerSelect').value=preferredController;
  controllerPreferenceInitialized=true;
 }
}

for(const id of ['detectedRefresh','wakeRefresh','actionTestRefresh','aliasRefresh','refreshDiagnosticState','lanWakeRefresh']){
 const button=$(id);
 if(!button)continue;
 button.title=button.textContent.trim();
 button.setAttribute('aria-label',button.title);
 button.classList.add('compact-icon');
 button.replaceChildren(bcmCompanion.symbol('sync'));
}
