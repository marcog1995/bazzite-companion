export function permittedSection(id,pc,state,streaming) {
  if (['dashboard','settings','guide'].includes(id)) return true;
  if (!pc) return false;
  const scopes = pc.scopes;
  const components = state.components || pc.snapshot?.components;
  const enabled = state.componentEnabled || pc.snapshot?.componentEnabled;
  if (enabled?.['bcm-remote'] === false || enabled?.[id] === false) return false;
  if (id === 'streaming') return streaming && scopes.includes('streaming') && enabled?.['remote-streaming'] !== false &&
    components?.['remote-streaming'] !== false;
  if (id === 'clipboard') return clipboardAvailable(pc,state);
  if (id === 'virtual-pad') return padAllowed(pc,state);
  if (id === 'remote-input') return remoteInputAvailable(pc,state);
  if (id === 'shortcuts' || id === 'devices-wake' || id === 'controllers') {
    const {controllers,keyboard} = shortcutAvailability(components,enabled);
    return scopes.includes('configuration') && (controllers || (id==='shortcuts' && keyboard));
  }
  if (id === 'file-transfer') return scopes.includes('file-transfer') && state.fileTransfer === true && enabled?.[id] !== false;
  if (id === 'steam-library') return scopes.includes('steam-view');
  if (id === 'launcher') return scopes.includes('automation');
  if (id === 'actions') return actionGroups(pc,state).some(group => group.id !== 'aliases');
  return scopes.includes('configuration') && (!components||components[id]);
}

export function clipboardAvailable(pc,state) {
  const components=state.components || pc?.snapshot?.components;
  return Boolean(pc?.scopes.includes('clipboard') &&
    (state.componentEnabled || pc.snapshot?.componentEnabled)?.['remote-clipboard'] !== false &&
    (components?.clipboard ?? state.clipboard ?? true));
}

function remoteInputAvailable(pc,state) {
  return Boolean(pc?.scopes.includes('remote-input') &&
    (state.componentEnabled || pc.snapshot?.componentEnabled)?.['remote-input'] !== false &&
    (state.components || pc.snapshot?.components)?.['remote-input'] === true);
}

function actionGroups(pc,state) {
  if (!pc) return [];
  const components = state.components || pc.snapshot?.components;
  const enabled = state.componentEnabled || pc.snapshot?.componentEnabled;
  const groups = (state.actionGroups || pc.snapshot?.catalog?.groups || []).map(group => ({...group,
    entries:group.entries.filter(action => action.installed !== false &&
      (!action.custom || pc.scopes.includes('custom')) &&
      enabled?.[action.component === 'clipboard' ? 'remote-clipboard' : action.component] !== false &&
      (action.clipboard || action.component === 'clipboard' ? clipboardAvailable(pc,state) :
        pc.scopes.includes('control') && components?.[action.component] !== false)),
  })).filter(group => group.entries.length);
  const power = groups.find(group => group.id === 'power');
  if (power && powerControlsAvailable(pc,state)) {
    power.entries.push({id:'power-6e6b05797cdd',name:'Power Timer',component:'power',
      shortCommand:'SleepTimer',runnable:true,openTimer:true});
  }
  return bcmCompanion.actionGroups(groups);
}

export function hasSearchableActions(pc,state) {
  return actionGroups(pc,state).length > 0;
}

function navigationChoices(pc,state,streaming) {
  const pages=Object.fromEntries(quickChoices(id=>permittedSection(id,pc,state,streaming))
    .map(id=>[id,destinations[id]]));
  if (pages.actions) for (const group of actionGroups(pc,state)) {
    if (group.id==='aliases') continue;
    pages['category:'+group.id]={name:group.title,category:group.id,
      icon:group.id==='displays'?'display-actions':Object.hasOwn(paths,group.id)?group.id:actionIcon(group.entries[0])};
  }
  return pages;
}

function displayPickerAvailable(pc,state){
  return pc?.scopes.includes('control')&&permittedSection('displays',pc,state,false);
}

function quickPages(pages,pc,state) {
  pages=Object.fromEntries(Object.entries(pages).map(([id,entry])=>[id,{...entry,
    group:entry.category?'Action Categories':entry.dialog?'Quick Controls':'Application Menus',
    name:entry.category||entry.dialog?entry.name:
      (id==='displays'?'Display':id==='keyboard'?'Keyboard Shortcuts':entry.name)}]));
  if(pages['steam-library'])pages['steam-control']={name:'Steam Controls',icon:'steam-library',picker:true,group:'Quick Controls'};
  if(pages.streaming)pages['start-streaming']={name:'Start Streaming',group:'Quick Controls',icon:'start-streaming'};
  if(pages['file-transfer'])pages['file-transfer-menu']={name:'File Transfer Menu',group:'Application Menus',icon:'file-transfer',target:'file-transfer'};
  if(pages['file-transfer'])pages['file-transfer']={name:'File Transfer',icon:'file-transfer',picker:true,group:'Quick Controls'};
  if(pc&&audioControlsAvailable(pc,state)){
    pages['audio-output']={name:'Select Audio',icon:'audio',picker:true,group:'Quick Controls'};
    pages['system-volume']={name:'System Volume',icon:'volume',span:'full',inline:true,group:'Quick Controls'};
  }
  if(pc&&remoteMicAvailable(pc,state))
    pages['remote-mic']={name:'Remote Microphone',icon:'mic',picker:true,group:'Quick Controls'};
  if(displayPickerAvailable(pc,state))
    pages['display-profile']={name:'Select Display',icon:'select-display',picker:true,group:'Quick Controls'};
  if(pc?.scopes.includes('automation'))
    pages['app-launcher']={name:'App Launcher',icon:'launcher',picker:true,group:'Quick Controls'};
  if(powerControlsAvailable(pc,state))
    pages['sleep-timer']={name:'Power Timer',icon:'timer',picker:true,group:'Quick Controls'};
  return pages;
}

function menuPages(pages) {
  return Object.keys(pages).filter(id=>Object.hasOwn(destinations,id)&&!pages[id].dialog&&!pages[id].category);
}
