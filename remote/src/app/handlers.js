async function confirmCurrentPC(message) {
  const pc=selected;
  return await bcmCompanion.ask(message) && selected===pc;
}

const handlers = {
  startStreaming:()=>void prepareStreamStart(),
  choosePlayer: id=>{
    state().mediaChoice=id;
    updateMedia(view.querySelector('.dash-panels'),current(),state(),handlers);
  },
  media: safe(async command=>{
    if (!mediaMode(current())) return;
    const runtime=state();
    if (!['Volume','SystemVolume','SystemMute'].includes(command.action)) return online('media',command);
    runtime.volumePending=(runtime.volumePending || 0)+1;
    try {
      const result=await online('media',command);
      runtime.volumeRevision=result.revision;
    } finally {
      runtime.volumePending--;
      if (runtime===state() && !runtime.volumePending && mediaMode(current()) &&
          (!runtime.volumeRevision || BigInt(runtime.media?.revision || 0)>=BigInt(runtime.volumeRevision)))
        renderMedia(runtime);
    }
  }),
  error: text => show(text,true),
  copy: safe(copy),
  pair: safe(pair),
  sync: safe(() => synchronize(selected)),
  edit: safe(edit),
  downloads: ()=>{state().steamTab='Downloads';location.hash='#steam-library';},
  companion: (pc,route,data)=>{
    if (pc.id!==selected || pc.device!==current()?.device) throw Error('Reconnect to this PC.');
    if(route==='automation')return automationRequest(pc,data);
    return online(route,data);
  },
  tools: (pc,route,data)=>{
    if (pc.id!==selected || pc.device!==current()?.device || state().connection!=='Online' ||
        pc.endpoint!==location.origin || !state().secureTools) throw Error('Reconnect to this PC over HTTPS.');
    return request(current(),route,data);
  },
  hostInfo: safe(() => online('host-info')),
  refreshSleepTimer: (force = true) => refreshSleepTimer(force),
  sleepTimer: safe(async payload => {
    const pc = current();
    if (!pc || !pc.scopes.includes('control')) throw Error('Power Timer requires the PC actions permission.');
    const runtime = state(pc.id);
    if(runtime.timerWriting)return;
    runtime.timerWriting=true;
    runtime.timerRead=Symbol();
    let result;
    try {
      result=await online('sleep-timer',payload);
      if(result?.active!==!payload.cancel||(!payload.cancel&&!Number.isFinite(result.deadline)))
        throw Error('The PC did not confirm the requested timer state.');
    } catch(error){
      runtime.timerStale=true;
      runtime.timerUnknown=true;
      throw error;
    } finally {
      runtime.timerWriting=false;
      runtime.timerRead=Symbol();
      if(runtime.timerUnknown && current()?.id===pc.id)syncSleepTimerElements(runtime);
    }
    if (current()?.id !== pc.id) return result;
    runtime.timerStale=false;
    runtime.timerUnknown=false;
    runtime.sleepTimer = result && result.active && Number.isFinite(result.deadline) ? result.deadline : null;
    runtime.sleepTimerAction = result?.action === 'shutdown' ? 'shutdown' : 'suspend';
    runtime.sleepTimerOrigin = result?.origin === 'automation' ? 'automation' : 'manual';
    runtime.sleepTimerMinutes = result && result.active && Number.isInteger(result.minutes) ? result.minutes : null;
    runtime.sleepTimerOwnerLabel = runtime.sleepTimerOrigin === 'automation' && typeof result?.ownerLabel === 'string' ? result.ownerLabel : null;
    runtime.timerExpiryAsked = null;
    syncSleepTimerElements(runtime);
    draw(true);
    completionNotice()(payload.cancel === true ? 'Power Timer cancelled.' : 'Power Timer set.');
    return result;
  }),
  appearance: safeLocal(async (id,preferences) => {
    const pc=current();
    if (!pc || id!==pc.id) return;
    await saveAppearance(pc,preferences);
    if (selected===id) {
      if (route==='settings') chrome(route,hasStreaming(current()),current(),state());
      else draw(true);
    }
    return true;
  }),
  startPage: safeLocal(async value=>{
    if(!Object.hasOwn(destinations,value)||destinations[value].dialog)return;
    await putSetting('start-page',value);
    startPage=value;
  }),
  quick: safeLocal(async (id,values) => {
    const pc = current();
    if (!pc || pc.id!==id) return;
    const next=quickAccess(values);
    if(!equal(quickAccess(pc.quickAccess),next))await saveAppearance(pc,{quickAccess:next});
    draw(true);
    return true;
  }),
  diagnostics: safe(async () => showResult('Host diagnostics',(await online('diagnostics',{})).output)),
  aliases: safe(() => online('aliases')),
  saveAliases: safe(async (revision,changes) => {
    const done = completionNotice();
    const id = selected;
    const result = await online('aliases-update',{revision,changes});
    queueAutoSync(id,0);
    done('Aliases saved on the PC.');
    return result;
  }),
  profile: safe(exchangeProfile),
  previewAction: safe(async action => {
    const result = await online('action-preview',{action:action.id});
    showResult(action.name,result.command || result.preview || result.description || action.description);
  }),
  displayCheck: safe(async (name,test) => {
    const result = await online(test?'display-audio-test':'display-preview',{name});
    showResult(test?'Audio test':'Display preview',result.command || result.message || result.status);
  }),
  controller: async kind => { if(kind===currentController||!await leaveShortcutEditor())return; currentController = kind; newMapping = false; draw(true); },
  keyboardDefaults: safe(async () => {
    if (!await confirmCurrentPC('Restore the default keyboard shortcuts on the PC?')) return;
    const id = selected;
    const result = await online('keyboard-defaults',{confirmed:true});
    await synchronize(id);
    if (id === selected) completionNotice({returnToTop:true})(result.message);
  }),
  defaults: safe(async () => {
    const page = pageRevision;
    const done = completionNotice({returnToTop:true});
    const pc = current();
    if (!await confirmCurrentPC('Restore the default mappings for all controllers?')) return;
    const draft = {...pc.draft, controllers:structuredClone(pc.snapshot.defaults)};
    validateConfig(draft,pc.snapshot,pc.draft);
    await save({...pc, draft, restoreAll:true});
    queueAutoSync(pc.id);
    if (page === pageRevision) {
      newMapping = false;
      draw(true);
      done('Default controller mappings saved locally.');
    }
  }),
  addMapping: () => { newMapping = true; draw(true); bcmCompanion.reveal(view.querySelector('[data-new-editor]')); },
  cancelMapping: () => { newMapping = false; draw(true); },
  addDisplay: draft => {
    newDisplay=draft;
    draw(true);
    editorChanged();
    bcmCompanion.reveal(view.querySelector('[data-new-editor]'));
  },
  cancelDisplay: editor => {
    if(editor.hasAttribute('data-new-editor'))newDisplay=false;
    delete editor.dataset.dirty;
    draw(true);
  },
  displayOnline: id=>selected===id&&state(id).connection==='Online',
  captureLayout: async (id,create) => {
    if(selected!==id)throw Error('The selected PC changed.');
    const live=await online('displays');
    const inventory=live.displays;
    if(!live.available||!inventory?.some(d=>d.enabled)||inventory.some(d=>d.enabled&&!d.currentMode))
      throw Error('Could not capture an active layout. Check KDE displays and try again.');
    const outputs=Object.fromEntries(inventory.map(d=>[d.name,d.enabled?CompanionDisplayLayout.capture(d):{enabled:false}]));
    const audio={mode:'auto',move_streams:true};
    if(create&&selected===id){
      const sound=await online('audio-outputs').catch(()=>null);
      if(sound?.available&&sound.current?.target)audio.target=sound.current.target;
    }
    if(selected!==id)throw Error('The selected PC changed.');
    return {outputs,inventory,audio};
  },
  audio: safe(async () => {
    const id = selected;
    state(id).audio = await online('audio');
    if (id === selected) draw(true);
  }),
  profileContext,
  profileType:value=>state().streamingTab=value,
  displayPanel:(id,open)=>(state().displayPanels??={})[id]=open,
  discover: safe(async () => {
    const pc = current();
    const response = await online('displays');
    if (!response.displays?.length) throw Error('No live displays were detected. Check Desktop Mode and KScreen.');
    const inventory = response.displays;
    state(pc.id).displays = inventory;
    const latest=paired.find(item=>item.id===pc.id&&item.device===pc.device);
    if(!latest?.scopes.includes('configuration'))return;
    await save({...latest, displayInventory:inventory});
    if (pc.id === selected) { draw(true); await refreshConnected(pc); }
  }),
  audioOutputs: pc => request(pc, 'audio-outputs'),
  audioInventory: pc=>request(pc,'audio'),
  selectAudio: (params,pcId)=>selectAudioDevice('select-audio-output',{params},pcId),
  displayInventory: pc=>request(pc,'connected-displays'),
  selectDisplay: safe(async (id,pcId) => {
    const done = completionNotice();
    const pc = current();
    if(!pc||pcId&&pc.id!==pcId)throw Error('The selected PC changed.');
    const local = state(pc.id);
    if (local.selectingDisplay || local.scanningDisplays) return;
    local.selectingDisplay = true;
    updateConnectedPanel();
    try {
      local.connected = await online('select-display', {id});
      done(local.connected?.message || 'Display selection verified.');
      scheduleRefresh(pc.id);
      return true;
    } catch (error) {
      local.selectingDisplay = false;
      await refreshConnected(pc);
      throw error;
    } finally {
      local.selectingDisplay = false;
      if (pc.id === selected) updateConnectedPanel();
    }
  }),
  refreshDisplaysExtras: safe(() => refreshConnected(current(),true)),
  saveGameModeDisplay: safe(async output => {
    const done = completionNotice();
    const res = await online('gamemode-display', {output});
    state().gameModeDisplay = res;
    updateConnectedPanel();
    done(res?.message || 'Game Mode display saved.');
    return res;
  }),
  shortcutsTab: async next => { if(next===shortcutsSubtab||!await leaveShortcutEditor())return; shortcutsSubtab = next === 'keyboard' ? 'keyboard' : 'controllers'; newMapping = false; draw(true); },
  devicesTab: next => { devicesSubtab = next === 'wake' ? 'wake' : 'devices'; draw(true); void refreshDevicesWake(false); },
  refreshDevicesWake: safe(rescan => refreshDevicesWake(Boolean(rescan))),
  deviceAction: safe(async payload => {
    const done = completionNotice();
    const pc=current(), local=state();
    const wake=['enable','disable'].includes(payload.action);
    const pending=local.pendingWake??=new Set();
    if(wake && pending.has(payload.id))return;
    if(wake)pending.add(payload.id);
    let res;
    try {
      res=await online('device-action',payload);
    } finally {
      if(wake)pending.delete(payload.id);
      if(res||wake)await refreshDevicesWake(false,pc);
    }
    done(res?.message || 'Device setting updated.');
    return res;
  }),
  cecCommand: safe(async payload => {
    const done = completionNotice({returnToTop:true});
    const res = await online('hdmi-cec', payload);
    state().hdmiCec = res?.state || res;
    updateConnectedPanel();
    done(payload.action === 'setting' ? 'HDMI-CEC setting updated.'
      : payload.action === 'enable' ? 'HDMI-CEC enabled.'
      : payload.action === 'disable' ? 'HDMI-CEC disabled.'
      : 'HDMI-CEC command sent.');
    return res;
  }),
  apply: safe(async (name,pcId,collect) => {
    const pc = current();
    if(!pc||pcId&&pc.id!==pcId)throw Error('The selected PC changed.');
    const local = state(pc.id);
    if (!canApplyDisplay(pc,local,name,!!collect)) throw Error('Sync the saved profile before applying it.');
    const {profile,draft}=collect?.()??{profile:pc.draft.displays[name],draft:false};
    const done=completionNotice({returnToTop:!draft});
    local.applyingProfile = name;
    updateDisplayControls();
    try {
      if(collect&&!await confirmCurrentPC(`Apply “${name}” now? This can rearrange or disable displays. No edits will be saved.`))return;
      const payload=draft?{draft:{name,profile}}:{name,profile};
      const response=await online('apply-display',{...payload,confirmed:true});
      done(draft?'Layout applied without saving the profile.':response.message||'Profile applied.');
      local.recoveryGeneration = (local.recoveryGeneration || 0)+1;
      scheduleRefresh(pc.id);
      return true;
    } finally {
      local.applyingProfile = null;
      if (pc.id === selected && route === 'displays') updateDisplayControls();
    }
  }),
  holdUpdate,
  editorChanged,
  openFiles,
  filesChanged: async () => { await refreshFiles(current(),true); scheduleRefresh(); },
  clipboard: (pc, operation, text) => {
    if(pc.id!==selected||pc.device!==current()?.device)throw Error('The selected PC changed.');
    if (state(pc.id).connection !== 'Online') throw Error('Connect to the PC to exchange clipboard text.');
    return request(pc,'clipboard',{operation,...(text === undefined ? {} : {text})});
  },
  openPad, editPad,
  connect: () => { inputStopped=false; startRemoteInput(); },
  disconnect: () => { inputStopped=true; stopRemoteInput(); },
  buttonHold: () => remoteInputSession?.buttonHold,
  inputClipboard: (id,page) => crossClipboard(id,page),
  send: event => !standalone?.editing && remoteInputSession?.state==='Connected' && remoteInputSession.send(event),
  pointerSensitivity: (pc, value, commit) => {
    state(pc.id).pointerSensitivity = value;
    if (commit) return attempt(() => putSetting('pointer-sensitivity:'+pc.id,value));
  },
  choose: id => attempt(() => choose(id)),
  action: safe(async action => {
    if (!action) return;
    if (action.openTimer) {
      if(activeStream&&!activeStream.minimized)return quickPicker(current(),state(),handlers,'sleep-timer','Power Timer');
      history.pushState(null,'','#actions/power');
      if(await readRoute()===false)return;
      draw(true);
      document.querySelector('#sleep-timer-card button')?.focus({preventScroll:true});
      bcmCompanion.reveal(document.getElementById('sleep-timer-card'));
      return;
    }
    const done = completionNotice({returnToTop:true});
    const pc = current();
    if(action.confirm&&!await confirmCurrentPC('Run '+action.name+'? '+(action.risk||'This action can interrupt your session.')))return;
    if (action.clipboard === 'insert' || action.clipboard === 'read') {
      if(activeStream&&!activeStream.minimized){streamNotice('Open Floating Controls → Live commands in Streaming Settings.');return;}
      if (route !== 'clipboard') {
        history.pushState(null,'','#clipboard');
        if(await readRoute()===false)return;
        draw();
      }
      const target = document.getElementById(action.clipboard === 'read' ? 'clipboard-read' : 'clipboard-text');
      if (action.clipboard === 'read') target?.click();
      else bcmCompanion.reveal(target);
      return;
    }
    const response = action.clipboard
      ? await handlers.clipboard(pc,action.clipboard)
      : await online('action',{action:action.id, confirmation:action.confirm || undefined});
    if (pc.id !== selected) return;
    if(response.informational)showResult(action.name,response.message+'\n\n'+response.output);
    else done(response.message);
    if (action.component === 'audio' && route === 'actions') await handlers.audio();
  }),
  details: safe(async action => {
    const pc = current();
    const result = await online('custom-details',{action:action.id});
    if (pc.id !== selected || route !== 'actions') return;
    const field = node('textarea', {readonly:'',autocomplete:'off',spellcheck:'false','aria-label':'Registered command'}, result.command);
    const dialog = node('dialog', {class:'card stack', 'aria-label':'Registered command and arguments'},
      node('h2', {}, action.name), field,
      node('div', {class:'toolbar'},
        node('button', {class:'btn', type:'button', onclick:() => attempt(() => copy(field.value))}, 'Copy command'),
        node('button', {class:'btn', type:'button', onclick:() => dialog.close()}, 'Close')));
    dialog.addEventListener('close', () => dialog.remove(), {once:true});
    document.body.append(dialog);
    bcmCompanion.showDialog(dialog);
  }),
  toggleFavorite: safe(async (action, enabled) => {
    const id = selected;
    for (let tries = 0; ; tries++) {
      const pc = current();
      if (pc?.id !== id) return;
      const entries = favoriteEntries(pc).filter(item => item.id !== action);
      if (enabled) entries.push({id:action,label:''});
      if (entries.length > 256) throw Error('Remove a favorite before adding another.');
      const changes = pc.draft?.favorites
        ? {draft:{...pc.draft,favorites:favoriteMap(entries)}} : {favorites:entries};
      try { await save({...pc,...changes}); break; }
      catch (error) { if (error.name !== 'StalePCError' || tries >= 2) throw error; }
    }
    if (id === selected) draw();
    queueAutoSync(id,0);
  }),
  invitation: safe(value => {
    invitation = value ? decodeInvite(value) : null;
    show('');
    draw(true);
  }),
  scan: safe(async () => {
    if (scanner || location.protocol !== 'https:' || !globalThis.isSecureContext) return;
    scanner = new AbortController();
    try {
      const scanned = await scanInvitation(decodeInvite,scanner.signal);
      if (scanned && route === 'settings') {
        invitation = scanned;
        show('');
        draw(true);
      }
    } finally { scanner = null; }
  }),
  preferences: safe(async prefs => {
    const done = completionNotice();
    const pc = current();
    if (!prefs.name) throw Error('Enter a PC name.');
    await save({...pc,...prefs});
    queueAutoSync(pc.id);
    done('PC settings saved.');
    return true;
  }),
  remove: safe(async () => {
    const done = completionNotice({returnToTop:true});
    if (!await confirmCurrentPC('Remove this PC and its stored configuration from this device? Revoke access in the Manager separately.')) return;
    const id = selected;
    stopStreaming();
    stopRemoteInput();
    inputStopped=false;
    pageRevision++;
    stopChangeMonitor();
    clearRefresh();
    followupSync.delete(id);
    cancelPCRequests(id);
    await removePC(id);
    paired = paired.filter(pc => pc.id !== id);
    const removingCurrent = selected === id;
    if(remoteMic.pc?.id===id&&remoteMic.isActive())remoteMic.stop();
    if (removingCurrent) {
      clearRefresh();
      stopChangeMonitor();
      selected = paired[0]?.id || '';
      await putSetting('selected',selected);
    }
    states.delete(id);
    draw(removingCurrent);
    if(removingCurrent&&selected)scheduleRefresh();
    done('PC removed from this device.');
  }),
  theme: safe(async value => {
    theme = value;
    applyTheme();
    await putSetting('theme',theme);
  }),
  backup: safe(() => {
    const {draft,autoSync,favorites,quickAccess} = current();
    const layout=dashboardLayout(current());
    download('bazzite-companion-remote-backup.json',JSON.stringify(backup(draft,{theme,autoSync,favorites,quickAccess,dashboardLayout:layout,
      virtualDisplay:state().layoutPreference?.virtualDisplay === true}),null,2),'application/json');
  }),
  restore: safe(async file => {
    const done = completionNotice({returnToTop:true});
    const page = pageRevision;
    if (!file || file.size > 512_000) throw Error('Choose a Remote JSON backup under 512 KB.');
    const pc = current();
    const data = JSON.parse(await file.text());
    const draft = importBackup(data,pc.draft,pc.snapshot);
    const prefs = backupPreferences(data.preferences);
    const {theme: restoredTheme, virtualDisplay, ...pcPrefs} = prefs;
    if (!await confirmCurrentPC('Replace this PC’s local configuration with the imported backup?')) return;
    await save({...pc,...pcPrefs,draft,restoreAll:true});
    if (typeof virtualDisplay === 'boolean') {
      const runtime = state(pc.id);
      runtime.layoutPreference = {configuration:'adaptive',profile:'',...runtime.layoutPreference,virtualDisplay};
      await putSetting('streaming-layout:'+pc.id,runtime.layoutPreference);
    }
    queueAutoSync(pc.id,0);
    if (restoredTheme) {
      theme = restoredTheme;
      applyTheme();
      await putSetting('theme',theme);
    }
    if (page === pageRevision) {
      draw(true);
      done('Backup restored locally. Use Sync now to send changes to the PC.');
    }
  }),
  pdf: safe(sections => {
    if (!sections.length) throw Error('Choose at least one PDF section.');
    download('bazzite-companion-remote-reference.pdf', referencePDF(current(),sections),'application/pdf');
  }),
  review: () => go('conflict'),
  resolve: safe(async choices => {
    const problem = state().conflict;
    if (problem.items.some(item => !choices[item.key])) throw Error('Choose a version for every conflict.');
    await synchronize(selected,choices,problem.revision);
    if (!state().conflict) go('dashboard');
  }),
  install: safe(async () => {
    const prompt = installPrompt;
    installPrompt = null;
    try {
      if (prompt) await prompt.prompt();
    } finally { draw(); }
  }),
};
