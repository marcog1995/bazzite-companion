import {physicalMode, KINDS, destinations, destinationId, quickAccess, equal, merge, request, cancelPCRequests, connectionAddress, localId, validateConfig, backup, backupPreferences,
  importBackup, favoriteEntries, favoriteMap} from './model.js';
import {pcs, putPC, patchPreferences, removePC, getSetting, putSetting} from './storage.js';
import {node, chrome, dashboard, licenseActions, quitActiveGame, dashboardLayout, updateMedia, refreshVolume, mappings, shortcutsPage, devicesWakePage, launcherPage, actionPage, fileTransferPage, displaysPage, displaySummary, connectedDisplays, gameModeDisplayPanel, hdmiCecPanel, canApplyDisplay,
  settingsPage, settingsHaveDrafts, refreshSettingsHost, actionSearch, conflictPage, streamingPage, streamingStage, streamingSettingsMode, collapseStreamingDetails, selectStreamSection, streamingInputNotes, wakeInfo, permittedSection,
  clipboardPage, remoteInputPage, padAllowed, hasSearchableActions, openGuide, sleepTimerLabel, quickPicker, audioControlsAvailable, powerControlsAvailable,
  controllerBatterySection,readPhoneClipboard,clipboardAvailable,icon} from './ui.js';
import {commands,streamingPreferences,editFloatingPreferences} from './streaming-controls.js';
import {referencePDF} from './pdf.js';
import {guardDocumentZoom,playbackState,connectionQuality,videoDiagnostics,presentationMeter,videoEnded, attachStreamingViewer, streamingPan, exitStreamingFullscreen, toggleStreamingFullscreen,
  trackStreamingControls, trackStreamingViewport, readStreamingViewport, streamingDisplayArea, configuredArea, displayAreaPreference,
  customMargins, minimumAreaEdge, virtualDisplayDimensions, watchStreamingViewport} from './streaming-viewer.js';
import {StreamingAudio} from './streaming-audio.js';
import {scanInvitation} from './scanner.js';
import {appUpdates} from './app-update.js';
import {gamepads,streamingSink,touchPad,editLayout,calibrate} from './gamepad.js';
import {RemoteInputSession} from './remote-input.js';
import {remoteMic, remoteMicAvailable} from './remote-mic.js';

const view = document.getElementById('view');
const banner = document.getElementById('banner');
const menu = document.getElementById('mobile-menu');
const wideNavigation = matchMedia('(min-width: 1000px)');
/* include app/state.js */
const updates = appUpdates(() => !pendingStart && !activeStream && !streamingClosing && !updateHolds && !inFlight.size &&
  !remoteInputSession?.desired && !remoteMic.isActive() && !pairing && !scanner && !invitation && !newMapping && !newDisplay && !document.querySelector('dialog[open]') &&
  (route === 'clipboard' ? !document.getElementById('clipboard-text')?.value :
    route === 'file-transfer' ? !document.getElementById('file-transfer-panel')?.hasSelectedFiles :
    !hasEditorChanges() && !(formRoutes.has(route) && view.querySelector('details[open]'))),
  () => { if (!offlineReady) { offlineReady = true; draw(); } });

function holdUpdate() {
  updateHolds++;
  updates.changed();
  return () => { updateHolds--; updates.changed(); };
}

const recoveryMessages = {
  pending:'Bazzite Companion saved a layout from a previous stream. Retry it or keep the layout you use now.',
  unavailable:'Open a KDE Wayland desktop to check or restore the saved layout.',
  restoring:'Checking the saved display layout…',
  failed:'KDE could not verify the saved layout. Retry when the original displays are available, or keep the current layout.',
};

function closeMobileMenu() {
  menu.open = wideNavigation.matches;
}

/* include app/pad-session.js */
function hasStreaming(pc) {
  return !!pc && pc.endpoint === location.origin && state(pc.id).streaming === true &&
    permittedSection('streaming',pc,state(pc.id),true);
}

/* include app/host-state.js */
/* include app/streaming-profiles.js */
/* include app/streaming-recovery.js */
/* include app/mini-player.js */
/* include app/streaming-session.js */
/* include app/streaming-input.js */
/* include app/streaming-quality.js */
/* include app/streaming-health.js */
/* include app/streaming-commands.js */
/* include app/streaming-pip.js */
/* include app/streaming-viewer.js */
/* include app/streaming-start.js */
/* include app/notices.js */
/* include app/navigation.js */
function catalogKey(pc,status) {
  return JSON.stringify([status.catalogStamp,pc.scopes]);
}

async function refreshActionCatalog(pc,status) {
  if (typeof status.clipboard !== 'boolean' ||
      !pc.scopes.some(scope => ['clipboard','control','configuration'].includes(scope))) return;
  const runtime = state(pc.id);
  const key = catalogKey(pc,status);
  if (runtime.actionCatalogKey === key) return;
  const result = await request(pc,'catalog');
  if (paired.find(item => item.id === pc.id)?.device !== pc.device) return;
  runtime.actionGroups = result.groups;
  runtime.actionCatalog = result;
  runtime.actionCatalogKey = key;
}

async function refreshWakeInfo(pc) {
  if (!pc || !pc.scopes.includes('configuration')) return;
  const runtime = state(pc.id);
  if (runtime.connection !== 'Online' || runtime.wakePending || Date.now()-(runtime.wakeAttempt||0)<30000) return;
  runtime.wakePending = true;
  runtime.wakeAttempt = Date.now();
  try {
    const info = await request(pc,'wake-on-lan');
    const latest = paired.find(entry => entry.id === pc.id);
    if (!latest || latest.device !== pc.device || !latest.scopes.includes('configuration') || !info.observed || !Array.isArray(info.adapters)) return;
    await save({...latest,wakeOnLan:{checked:new Date().toISOString(),adapters:info.adapters}});
    runtime.wakeChecked = true;
    if (selected === pc.id && route === 'settings') {
      document.getElementById('wake-on-lan-info')?.replaceWith(wakeInfo(current(),runtime,handlers));
    }
  } catch {
    runtime.wakeChecked = false;
  } finally { runtime.wakePending = false; }
}

guardDocumentZoom(document);
document.getElementById('search-actions').addEventListener('click',() => actionSearch(current,state,handlers));
document.getElementById('open-guide').addEventListener('click',openGuide);
const editorChanged = () => {
  if (formRoutes.has(route)) editingForm = true;
  updates.changed();
};
const isFilterControl=target=>Boolean(target?.matches?.('input[type="search"],[data-selector-search]')||target?.closest?.('.mapping-filter'));
const syncEditorDirty = target => {
  const editor=target?.closest?.('[data-editor-key]');
  if(!editor)return;
  if(typeof editor._syncDirty==='function')editor._syncDirty();
  else editor.dataset.dirty='1';
};
view.addEventListener('input',event=>{
  if(isFilterControl(event.target))return;
  syncEditorDirty(event.target);
  editorChanged();
});
view.addEventListener('change',event=>{
  if(isFilterControl(event.target))return;
  syncEditorDirty(event.target);
  editorChanged();
});
document.addEventListener('close',updates.changed,true);
view.addEventListener('toggle',updates.changed,true);

function draw(force = false) {
  applyTheme();
  syncSleepTimerElements(state());
  updates.changed();
  const pc = current();
  const status = state();
  if (launch) {
    if (invitation || !pc || status.connection==='Authentication required') {
      route='settings';
    } else if (status.connection==='Online' && permittedSection(launch.split('/')[0],pc,status,hasStreaming(pc))) {
      const target=launch;
      launch=undefined;
      route=target==='virtual-pad'?'dashboard':target.split('/')[0];
      if (target==='actions/power') actionCategory='power';
      history.replaceState(null,'','#'+(actionCategory?'actions/power':route));
      viewChanged=true;
      show('');
      if (target==='virtual-pad') queueMicrotask(openPad);
    } else {
      route='dashboard';
      const destination=destinations[launch.split('/')[0]].name;
      show(status.connection==='Online' ?
        destination+' is unavailable. Check installation, activation and device permissions in Manager.' :
        'Waiting for the PC to open '+destination+'.',true);
    }
  }
  reconcileMedia(pc);
  if(!viewChanged&&route==='steam-library'&&status.connection==='Online'&&pc?.scopes.includes('steam-view')&&
      view.querySelector('.tool-host [role=tablist]')&&view.querySelector('.tool-host').dataset.steamGrants===pc.scopes.join(','))return;
  if (!viewChanged && route==='launcher' && (status.connection==='Online'||view.querySelector('[data-automations] [data-editing=true]')) &&
      pc?.scopes.includes('automation') && view.querySelector('[data-automations] .tool-host')) return;
  if (mediaMode(pc) && !viewChanged && (status.volumePending || view.querySelector('[data-adjusting]') ||
      (!force && view.querySelector('.now-playing select:focus')))) return;
  const offline = pc && !['Online','Connecting','Synchronizing'].includes(status.connection);
  const connectionNote = document.getElementById('connection-note');
  connectionNote.hidden = !offline;
  connectionNote.textContent = offline ? (status.connection === 'Authentication required'
    ? 'Authentication required. Check this pairing in Settings.'
    : !navigator.onLine ? 'This device is offline. Showing synchronized information where available.'
    : 'PC unreachable. Showing synchronized information while Bazzite Companion reconnects.') : '';
  document.getElementById('action-search-dialog')?.dispatchEvent(new Event('actions-update'));
  if (route === 'settings') void refreshWakeInfo(pc);
  const local = {...status, invitation, pairing, theme, startPage, newMapping, newDisplay, offlineReady,
    install:!!installPrompt,streaming:hasStreaming(pc)};
  if (route !== 'conflict' && !permittedSection(route,pc,status,hasStreaming(pc))) {
    // Defer deep-link decisions until the paired PC's first status is known.
    if (!pc || status.connection === 'Online') {
      if (hasEditorChanges() || view.querySelector('#clipboard-text')?.value ||
          view.querySelector('#file-transfer-panel')?.hasSelectedFiles)
        show('The selected feature is unavailable on the PC. Unsaved changes in this view were closed.',true);
      if (route === 'clipboard' && pc) {
        status.clipboardDraft = view.querySelector('#clipboard-text')?.value || status.clipboardDraft;
      }
      if (route === 'file-transfer' && pc) void refreshFiles(pc);
      if (route === 'remote-input') stopRemoteInput();
      if (route === 'streaming') stopStreaming();
      route = 'dashboard';
      history.replaceState(null,'','#dashboard');
      viewChanged = true;
    }
  }
  if (route==='remote-input') {
    if (!permittedSection(route,pc,status,hasStreaming(pc))) stopRemoteInput();
    else if (!inputStopped && !remoteInputSession && status.connection==='Online' &&
             status.remoteInputReady && pc.endpoint===location.origin) startRemoteInput();
  }
  if(route!=='remote-input')document.documentElement.classList.remove('remote-input-active');
  chrome(route, hasStreaming(pc),pc,status);
  document.getElementById('search-actions').hidden = !hasSearchableActions(pc,status);
  if (route === 'streaming') {
    ensureStreamingHost();
    if (viewChanged || !document.getElementById('streaming-screen')) {
      const existingSettings = activeStream ? document.getElementById('streaming-settings-content') : null;
      view.replaceChildren(streamingPage({start:()=>startStreaming(),resume:()=>startStreaming(true),restore:restoreWaitingStream,stop:() => stopStreaming(),audio:updateStreamingAudio,
        recover:() => resolveDisplayRecovery(),keepLayout:() => resolveDisplayRecovery(true),
        closeControls:event => activeStream?.controls.close(event.detail === 0),
        preview:event=>{
          renderDisplayArea();
          if(activeStream&&event?.target===qualityField('layout-preview')&&event.target.open)void loadCaptureDisplays(activeStream.pc);
        },editProfile:id=>{
          const target=sessionProfile(id)?(activeStream?.baseStreamingProfile||''):id;
          CompanionDisplayLayout.editStreaming(profileContext(id),target);
        },
        applyLayout:()=>void applyLiveStreamingLayout(),
        fullscreen:streamingFullscreen,configuration:selectDisplayConfiguration,displayArea:selectDisplayArea,display:()=>{
          if(activeStream||state().session==='game')return;
          state().layoutPreference={...state().layoutPreference,display:qualityField('display').value};
          void putSetting('streaming-layout:'+pc.id,state().layoutPreference).catch(()=>show('Could not save this display.',true));
        },
        command:streamCommand,editFloating:editStreamFloating,retryVideo:()=>{if(activeStream)recoverStreaming(activeStream,'Video recovery requested.');},
        cursor:value=>saveStreamUI({...state().streamUI,cursor:value}),
        scale:selectVirtualScale,
        inputMode:(key,value)=>saveStreamUI({...state().streamUI,[key]:value}),
        longPress:value=>saveStreamUI({...state().streamUI,hold:value}),
        defaultInterface:value=>saveStreamUI({...state().streamUI,defaultInterface:value}),
        resetPosition:()=>{const {positions,...prefs}=streamingPreferences(state().streamUI);saveStreamUI(prefs);},
        quality:() => void changeStreaming('quality'),qualityChanged:() => {
          if (!activeStream) rememberStreamingQuality();
          else {
            const quality = streamingQuality();
            if (quality) void checkDecoder(quality);
          }
        },
        editPad,gamepad:toggleStreamPad,keyboard:streamingKeyboard,move:() => activeStream?.pan.toggle(),center:() => activeStream?.pan.center()}));
      if (existingSettings) {
        const duplicate = view.querySelector('#streaming-settings-content');
        if (duplicate && duplicate !== existingSettings) duplicate.remove();
      } else {
        status.defaultQuality=qualityPreference();
        showStreamingQuality(modeQuality(status));
        const uiPrefs=streamingPreferences(state().streamUI);
        qualityField('cursor').value=uiPrefs.cursor;
        qualityField('long-press').value=uiPrefs.hold;
        qualityField('default-interface').value=uiPrefs.defaultInterface;
        qualityField('mouse-mode').value=['follow','relative','localCursor'].includes(uiPrefs.mouseMode)?uiPrefs.mouseMode:'follow';
        qualityField('touch-mode').value=['mouseRelative','directPointer','pointAndDrag','localCursor'].includes(uiPrefs.touchMode)?uiPrefs.touchMode:'mouseRelative';
        qualityField('pointer-offset').value=uiPrefs.pointerOffset;
        streamingInputNotes(qualityField('settings-content'));
        showDisplayConfiguration();
        collapseStreamingDetails(qualityField('settings-content'));
        renderCaptureDisplays();
        if (hasStreaming(pc)&&!pendingStart) void loadCaptureDisplays(pc);
      }
    }
    viewChanged = false;
    if (renderedRecovery !== status.displayRecovery) showDisplayConfiguration();
    if(!equal(qualityField('custom-profile').profiles,pc.draft?.streamingProfiles)||
       !equal(qualityField('custom-profile').base,pc.base?.streamingProfiles)){
      qualityField('custom-profile').base=pc.base?.streamingProfiles;
      qualityField('custom-profile').profiles=pc.draft?.streamingProfiles;
      refreshStreamProfiles();
      renderDisplayArea();
    }
    renderedRecovery = status.displayRecovery;
    updateStreaming();
    bcmCompanion.enhanceSelects?.(view);
    if (activeStream && !activeStream.minimized && !document.querySelector('dialog[open]') && qualityField('controls')?.hidden) {
      const stage = document.getElementById('streaming-stage');
      stage?.dispatchEvent(new Event('streaming-area-change'));
      stage?.dispatchEvent(new Event('streaming-viewport'));
    }
    return;
  }
  if(route==='dashboard'&&!viewChanged&&view.firstElementChild?.classList.contains('dashboard')){
    const root=dashboard(pc,local,{...handlers,streaming:hasStreaming(pc)},view.firstElementChild);
    if(root!==view.firstElementChild)view.replaceChildren(root);
    bcmCompanion.enhanceSelects?.(view);
    return;
  }
  const remoteInputKey = route === 'remote-input' && JSON.stringify([
    selected,
    status.components?.['remote-input'],status.componentEnabled?.['remote-input'],
    pc?.scopes,status.components?.clipboard,status.componentEnabled?.['remote-clipboard'],
  ]);
  if (!force && !viewChanged && ((route==='remote-input'&&renderedRemoteInputPC===selected&&
      renderedRemoteInputKey===remoteInputKey) ||
      (route === 'file-transfer' && renderedFileTransferPC === selected && view.querySelector('#file-transfer-panel')) ||
      (route!=='remote-input' && formRoutes.has(route) && (hasEditorChanges() || view.contains(document.activeElement) ||
        view.querySelector('details[open]') || (route === 'settings' &&
          (invitation || view.querySelector('#alias-editor:not([hidden]),[data-host-command][aria-busy=true]'))))))) {
    if (route === 'file-transfer') void refreshFiles(pc);
    if (route === 'clipboard') document.getElementById('clipboard-panel')?.dispatchEvent(
      new CustomEvent('clipboardchange',{detail:status}));
    if (route === 'remote-input') updateRemoteInputUI(remoteInputSession?.state || 'Disconnected',
      remoteInputSession?.message || (status.remoteInputReady || status.connection !== 'Online' ? '' : 'PC input service unavailable.'));
    if (route === 'settings') refreshSettingsHost(pc,local,handlers);
    if (route === 'devices-wake') {
      const existing = document.getElementById('devices-wake-page');
      if (existing) {
        const innerOpen = existing.querySelector('details details[open]');
        if (!hasEditorChanges() && !view.contains(document.activeElement) && !innerOpen) {
          replaceDevices(existing,devicesWakePage(pc, local, handlers, devicesSubtab));
        } else {
          const oldBat = existing.querySelector('#controller-battery-card');
          const nextBat = controllerBatterySection(local);
          if (oldBat && nextBat) oldBat.replaceWith(nextBat);
          else if (oldBat) oldBat.remove();
          else if (nextBat && devicesSubtab === 'devices') existing.append(nextBat);
        }
      }
    }
    if (route === 'displays') {
      updateConnectedPanel();
      updateDisplayControls();
    }
    return;
  }
  const actionsKey = route === 'actions' && JSON.stringify([selected,pc?.scopes,pc?.draft?.favorites,pc?.favorites,
    status.connection,status.nowPlaying,status.components || pc?.snapshot?.components,
    status.componentEnabled || pc?.snapshot?.componentEnabled,status.audio,status.sleepTimer,status.timerUnknown,
    status.actionGroups || pc?.snapshot?.catalog?.groups]);
  if (actionsKey && !force && !viewChanged && renderedActionsKey === actionsKey) return;
  renderedActionsKey = actionsKey;
  const actionSections = new Set(route === 'actions' && !viewChanged ?
    [...view.querySelectorAll('details[data-action-category][open]')].map(section => section.dataset.actionCategory) : []);
  const entering=viewChanged;
  if(entering&&route==='displays')void refreshConnected(pc);
  viewChanged = false;
  editingForm = false;
  const screens = {
    dashboard: () => dashboard(pc, local, {...handlers,streaming:hasStreaming(pc)}),
    'steam-library': () => {
      const host=node('div',{class:'card tool-host'});
      host.dataset.steamGrants=pc.scopes.join(',');
      if(local.connection==='Online')bcmCompanion.steamPage(host,data=>handlers.companion(pc,'pc-status',data),
        pc.scopes.includes('automation')?data=>handlers.companion(pc,'automation',data):null,
        quitActiveGame(pc,handlers),false,status.steamTab||'Library',licenseActions(pc,local,hasStreaming(pc)));
      else host.textContent='Connect to the PC to view Steam.';
      delete status.steamTab;
      return node('div',{class:'stack'},node('h1',{},'Steam'),host);
    },
    launcher: () => launcherPage(pc,local,handlers),
    actions: () => actionPage(pc,local,handlers,actionCategory?new Set([actionCategory]):actionSections,actionCategory),
    shortcuts: () => shortcutsPage(pc, local, handlers, shortcutsSubtab, currentController),
    'devices-wake': () => devicesWakePage(pc, local, handlers, devicesSubtab),
    controllers: () => shortcutsPage(pc, local, handlers, 'controllers', currentController),
    keyboard: () => shortcutsPage(pc, local, handlers, 'keyboard', currentController),
    'file-transfer': () => fileTransferPage(pc, local, handlers),
    clipboard: () => clipboardPage(pc,{...local,...status},handlers),
    'remote-input': () => remoteInputPage(pc,local,handlers),
    displays: () => displaysPage(pc, local, handlers),
    settings: () => settingsPage(pc, local, handlers, paired),
    conflict: () => status.conflict ? conflictPage(status.conflict.items, handlers) :
      dashboard(pc,local,{...handlers,streaming:hasStreaming(pc)}),
  };
  view.querySelector('.remote-input-page')?.dispatchEvent(new Event('open-pad'));
  const next=(screens[route] || screens.dashboard)();
  if(!entering){
    restoreDisclosures(view,next);
    const base=view.querySelector('.sp-base-field select')?.value;
    const source=next.querySelector('.sp-base-field select');
    if(base&&source&&[...source.options].some(option=>option.value===base))source.value=base;
    for(const editor of view.querySelectorAll('[data-editor-key][data-dirty]')){
      const replacement=next.querySelector('[data-editor-key="'+CSS.escape(editor.dataset.editorKey)+'"]');
      if(replacement)replacement.replaceWith(editor);
    }
  }
  view.replaceChildren(next);
  bcmCompanion.enhanceSelects?.(view);
  renderedFileTransferPC = route === 'file-transfer' ? selected : undefined;
  renderedRemoteInputPC = route === 'remote-input' ? selected : undefined;
  renderedRemoteInputKey = route === 'remote-input' ? remoteInputKey : undefined;
  if (route === 'remote-input')
    updateRemoteInputUI(remoteInputSession?.state || 'Disconnected',remoteInputSession?.message ||
      (status.remoteInputReady || status.connection !== 'Online' ? '' : 'PC input service unavailable.'));
  sizeInputSurface();
  if (route === 'clipboard') {
    if (view.querySelector('#clipboard-text')) delete status.clipboardDraft;
  }
  if (route === 'file-transfer') {
    void refreshFiles(pc,true);
  }
  if (route === 'settings') {
    refreshSettingsHost(pc,local,handlers);
  }
}

// Transfer only stable disclosure keys during a same-page refresh.
function restoreDisclosures(previous,next){
  for(const key of ['data-group','data-stream-preview']){
    const states=new Map([...previous.querySelectorAll('details['+key+']')].map(node=>[node.getAttribute(key),node.open]));
    for(const item of next.querySelectorAll('details['+key+']'))if(states.has(item.getAttribute(key)))item.open=states.get(item.getAttribute(key));
  }
}
function replaceDevices(existing,next){
  restoreDisclosures(existing,next);
  existing.replaceWith(next);
}

async function refreshDevicesWake(rescan = false, pc = current()) {
  if (!pc || pc.id !== selected || state(pc.id).connection !== 'Online' || !pc.scopes.includes('configuration')) return;
  const local = state(pc.id);
  if (local.loadingDevicesWake) {
    local.reloadDevicesWake=true;
    return;
  }
  local.loadingDevicesWake = true;
  local.devicesWakeError = '';
  try {
    const data = await request(pc, 'devices-wake' + (rescan ? '?rescan=1' : ''));
    if (pc.id !== selected) return;
    local.devicesWake = data;
    if (Array.isArray(data.controllerBatteries)) local.controllerBatteries = data.controllerBatteries;
    if (route === 'devices-wake') {
      const existing = document.getElementById('devices-wake-page');
      if (existing) replaceDevices(existing,devicesWakePage(current(), {...local, theme, startPage}, handlers, devicesSubtab));
    }
  } catch (error) {
    if (pc.id === selected) {
      local.devicesWakeError = message(error);
      if (route === 'devices-wake') {
        const existing = document.getElementById('devices-wake-page');
        if (existing) replaceDevices(existing,devicesWakePage(current(), {...local, theme, startPage}, handlers, devicesSubtab));
        if (rescan && local.devicesWake) show(message(error), true);
      }
    }
  } finally {
    local.loadingDevicesWake = false;
    if(local.reloadDevicesWake){
      local.reloadDevicesWake=false;
      await refreshDevicesWake(false,pc);
    }
  }
}

async function refreshFiles(pc, force = false) {
  if (!pc) return;
  const runtime = state(pc.id);
  document.getElementById('file-transfer-panel')?.dispatchEvent(new CustomEvent('filechange',{detail:runtime}));
  if (!runtime.fileTransfer) {
    runtime.incomingFiles = [];
    return;
  }
  if (runtime.connection !== 'Online' || runtime.fileRequest) return;
  const cursor = runtime.cursor;
  if (!force && runtime.filesCursor === cursor && runtime.incomingFiles?.filter(file => !file.delivered).length === runtime.incomingCount) return;
  runtime.fileRequest = true;
  try {
    const result = await request(pc,'files');
    if (paired.find(item => item.id === pc.id)?.device !== pc.device) return;
    runtime.incomingFiles = result.files;
    runtime.incomingCount = result.files.filter(file => !file.delivered).length;
    runtime.filesCursor = cursor;
    if (selected === pc.id) document.getElementById('file-transfer-panel')?.dispatchEvent(
      new CustomEvent('filechange',{detail:runtime}));
  } catch (error) {
    if (error.status === 403) scheduleRefresh(pc.id);
  } finally { runtime.fileRequest = false; }
}

async function openFiles() {
  if (route !== 'file-transfer') {
    history.pushState(null,'','#file-transfer');
    if(await readRoute()===false)return;
    draw();
  }
  document.getElementById('incoming-files')?.focus();
}

function updateDisplayControls() {
  const pc = current();
  const status = state();
  for (const button of view.querySelectorAll('[data-apply-profile]')) {
    button.disabled = !canApplyDisplay(pc,status,button.dataset.applyProfile,true);
  }
  for(const button of view.querySelectorAll('[data-capture-layout]')){
    button.disabled = status.connection!=='Online';
  }
}

function updateConnectedPanel() {
  for(const id of ['connected-displays','gamemode-display-panel','hdmi-cec-panel']){
    const el=document.getElementById(id+'-summary');
    if(el)el.textContent=displaySummary(id,state());
  }
  const panel = document.getElementById('connected-displays');
  if (panel && !panel.contains(document.activeElement) && route === 'displays') panel.replaceWith(connectedDisplays(current(), state(), handlers));
  const gmPanel = document.getElementById('gamemode-display-panel');
  if (gmPanel && !gmPanel.contains(document.activeElement) && route === 'displays') gmPanel.replaceWith(gameModeDisplayPanel(current(), state(), handlers));
  const cecPanel = document.getElementById('hdmi-cec-panel');
  if (cecPanel && !cecPanel.contains(document.activeElement) && route === 'displays') cecPanel.replaceWith(hdmiCecPanel(current(), state(), handlers));
}

async function refreshConnected(pc = current(), rescan = false) {
  if (!pc?.draft || route !== 'displays' || pc.id !== selected || state(pc.id).connection !== 'Online') return;
  const local = state(pc.id);
  if (local.scanningDisplays || local.selectingDisplay ||
      !permittedSection('displays',pc,local,false) || (local.components||pc.snapshot?.components)?.displays!==true) return;
  local.scanningDisplays = true;
  try {
    const [conn, gm, cec] = await Promise.allSettled([
      request(pc, 'connected-displays'),
      pc.scopes.includes('configuration') ? request(pc, 'gamemode-display') : Promise.resolve(null),
      (pc.scopes.includes('configuration') || pc.scopes.includes('control')) ? request(pc, rescan ? 'hdmi-cec?rescan=1' : 'hdmi-cec') : Promise.resolve(null),
    ]);
    if (conn.status === 'fulfilled') local.connected = conn.value;
    else local.connected = {canSelect:false, connected:[], message:conn.reason?.status === 426 ?
      'Update the Manager to use direct display selection.' : conn.reason?.message};
    if (gm.status === 'fulfilled' && gm.value) local.gameModeDisplay = gm.value;
    local.hdmiCec = cec.status === 'fulfilled' ? cec.value :
      {status:'error',message:'Could not refresh HDMI-CEC status. Retry to check the adapter.'};
  } finally {
    local.scanningDisplays = false;
    if (pc.id === selected) updateConnectedPanel();
  }
}

async function selectAudioDevice(route,payload,pcId) {
  const pc=current();
  if(!pc || pcId&&pcId!==pc.id)throw Error('The selected PC changed.');
  const result=await online(route,payload);
  if(pc.id===selected){
    await handlers.audio();
    if(pc.id===selected)completionNotice({returnToTop:false})(result.message);
  }
  return true;
}

/* include app/persistence.js */
function message(error) {
  if (error instanceof TypeError || error.name === 'AbortError') return 'PC unreachable. Check Wi-Fi, local network access, DNS and HTTPS, then retry.';
  return error.message || 'Operation failed.';
}

async function attempt(operation, id) {
  const release = holdUpdate();
  try { return await operation(); }
  catch (error) {
    if(id&&!paired.some(pc=>pc.id===id))return;
    if(error.name==='StalePCError'){
      if(id===selected)draw();
      show('Saved data changed. Review the current values and retry.',true);
      return;
    }
    if (id && error.status === 426) updates.backend(paired.find(pc => pc.id === id)?.endpoint,undefined,true);
    if (id && (error instanceof TypeError || ['AbortError'].includes(error.name) || [401,426,503].includes(error.status))) {
      state(id).connection = 'Unreachable';
      if (id === selected) draw();
    }
    if (!id || id === selected) show(message(error), true);
    return undefined;
  } finally { release(); }
}

async function choose(id) {
  if (id === 'add') {
    go('settings');
    draw(true);
    const pair=view.querySelector('[data-group="pair"]');
    pair.open=true;
    pair.querySelector('summary').focus();
    return;
  }
  if (!id) return;
  if (id !== selected) {
    stopStreaming();
    stopRemoteInput();
    inputStopped=false;
    pageRevision++;
    stopChangeMonitor();
    clearRefresh();
  }
  if(remoteMic.isActive()&&remoteMic.pc?.id!==id)remoteMic.stop();
  selected = id;
  newMapping = newDisplay = false;
  currentController = current()?.draft?.preferred ?? 'steam';
  await putSetting('selected', id);
  show('');
  draw(true);
  await foreground();
}

/* include app/pairing.js */
/* include app/sync.js */
async function edit(mutator, close = false, keepSetup = false) {
  const page = pageRevision;
  const displayEdit = route === 'displays';
  const editor=operationOrigin?.closest('[data-editor-key]');
  const done=completionNotice();
  const pc = current();
  const config = structuredClone(pc.draft);
  mutator(config);
  const liveCatalog = state(pc.id).actionCatalog;
  const snapshot = liveCatalog?.selectable ? {...pc.snapshot,catalog:liveCatalog} : pc.snapshot;
  validateConfig(config,snapshot,pc.draft);
  for (let tries = 0; ; tries++) {
    const latest = current();
    if (latest?.id !== pc.id) return;
    const result = merge(pc.draft, config, latest.draft);
    if (result.conflicts.length) throw Error('This shortcut changed while you were editing. Review the current version and try again.');
    try { await save({...latest, draft:result.config}); break; }
    catch (error) { if (error.name !== 'StalePCError' || tries >= 2) throw error; }
  }
  state(pc.id).conflict = null;
  if(keepSetup)return;
  const sending=displayEdit&&pc.autoSync&&state(pc.id).connection==='Online';
  if(sending){
    if(page===pageRevision)show('Synchronizing display profiles…');
    while(inFlight.has(pc.id))await inFlight.get(pc.id);
    const synced=await synchronize(pc.id,undefined,undefined,true);
    if(!synced)throw Error('Profile saved locally. Check the connection or conflicting edits and try again.');
  }else queueAutoSync(pc.id);
  if(page!==pageRevision)return;
  if(editor)delete editor.dataset.dirty;
  if(close)newMapping=false;
  if(displayEdit&&editor?.hasAttribute('data-new-editor'))newDisplay=false;
  draw(true);
  done(sending?'Display profile saved and synchronized with PC.':'Changes saved on this device.');
}

function download(name, content, type) {
  const url = URL.createObjectURL(new Blob([content], {type}));
  const anchor = node('a', {href:url, download:name});
  document.body.append(anchor);
  anchor.click();
  anchor.remove();
  setTimeout(() => URL.revokeObjectURL(url), 15_000);
}

async function copy(text) {
  if (!text) throw Error('There is no text to copy.');
  const done = completionNotice();
  try { await navigator.clipboard.writeText(text); done('Copied.'); }
  catch { throw Error('Clipboard access is unavailable. Select the text and use the system Copy menu.'); }
}

async function online(route, body) {
  const pc = current();
  if (!pc || state(pc.id).connection !== 'Online') throw Error('This action requires an online PC.');
  return request(pc, route, body);
}

function syncSleepTimerElements(runtime) {
  const banner=document.getElementById('timer-banner');
  const stale=runtime.timerStale||runtime.connection!=='Online';
  const active=Number.isFinite(runtime.sleepTimer)&&runtime.sleepTimer*1000>Date.now();
  banner.hidden=(!active&&!runtime.timerUnknown)||!powerControlsAvailable(current(),runtime);
  const actionText = runtime.sleepTimerAction === 'shutdown' ? 'Shut down' : 'Suspend';
  const text = Number.isFinite(runtime.sleepTimer)
    ? `${actionText} ${sleepTimerLabel(runtime.sleepTimer)}`
    : sleepTimerLabel(runtime.sleepTimer);
  const status=runtime.timerUnknown?'Timer status unknown. Retry cancellation.':stale?'Last known · '+text:active?text:Number.isFinite(runtime.sleepTimer)?'Checking timer…':text;
  const stateLabel=runtime.timerUnknown?'Unknown':active?'Active':'Off';
  const isAuto=active&&runtime.sleepTimerOrigin==='automation';
  const originText=isAuto?(runtime.sleepTimerOwnerLabel?`Automation · ${runtime.sleepTimerOwnerLabel}`:'Automation'):'';
  if(!banner.hidden){
    const summary=(stale||runtime.timerUnknown?'Power Timer · ':'Power Timer active · ')+status;
    if(banner.textContent!==summary)banner.replaceChildren(icon('timer'),summary);
  }
  for (const label of document.querySelectorAll('#sleep-timer-remaining')) if(label.textContent!==status)label.textContent=status;
  for (const chip of document.querySelectorAll('#sleep-timer-state')) {
    if(chip.textContent!==stateLabel)chip.textContent=stateLabel;
    chip.className='pill '+(runtime.timerUnknown?'warn':active?'online':'');
  }
  for (const box of document.querySelectorAll('#sleep-timer-active')) box.classList.toggle('is-active',active||!!runtime.timerUnknown);
  for (const origin of document.querySelectorAll('#sleep-timer-origin')) {
    origin.hidden=!isAuto;
    if(origin.textContent!==originText)origin.textContent=originText;
  }
  for (const cancelBtn of document.querySelectorAll('#sleep-timer-cancel')) cancelBtn.disabled = !runtime.timerUnknown&&!active||runtime.timerWriting===true;
}

document.getElementById('timer-banner').onclick=()=>{
  const pc=current();
  if(powerControlsAvailable(pc,state()))void quickPicker(pc,state(),handlers,'sleep-timer','Power Timer');
};
{
  const micWrap=document.getElementById('header-mic');
  const micMuteBtn=document.getElementById('header-mic-mute');
  const micToggleBtn=document.getElementById('header-mic-toggle');
  const micPopover=document.getElementById('header-mic-popover');
  const micStatus=document.getElementById('header-mic-status');
  const micPopMute=document.getElementById('header-mic-popover-mute');
  const micStopBtn=document.getElementById('header-mic-stop');
  if(micWrap){
    const closePopover=()=>{
      micPopover.hidden=true;
      micToggleBtn.setAttribute('aria-expanded','false');
    };
    micMuteBtn.onclick=()=>remoteMic.toggleMute();
    micPopMute.onclick=()=>remoteMic.toggleMute();
    micStopBtn.onclick=()=>{ closePopover(); remoteMic.stop(); };
    micToggleBtn.onclick=event=>{
      event.stopPropagation();
      const open=micPopover.hidden;
      micPopover.hidden=!open;
      micToggleBtn.setAttribute('aria-expanded',String(open));
    };
    document.addEventListener('click',event=>{
      if(!micPopover.hidden&&!micWrap.contains(event.target))closePopover();
    });
    document.addEventListener('keydown',event=>{
      if(event.key==='Escape'&&!micPopover.hidden)closePopover();
    });
    let lastMicState;
    remoteMic.subscribe(snap=>{
      const key=snap.state+':'+snap.muted;
      if(key===lastMicState)return;
      lastMicState=key;
      const visible=snap.active||snap.state==='error';
      micWrap.hidden=!visible;
      if(!visible){
        closePopover();
      }else{
        const tone=snap.state==='error'?'error':
          (snap.state==='connecting'||snap.state==='reconnecting')?'connecting':
          snap.muted?'muted':'active';
        micWrap.className='header-mic '+tone;
        micMuteBtn.replaceChildren(icon(snap.muted||snap.state==='error'?'mic-off':'mic'));
        const actionLabel=snap.muted?'Unmute Remote Microphone':'Mute Remote Microphone';
        micMuteBtn.setAttribute('aria-label',actionLabel);
        micMuteBtn.title=actionLabel;
        micMuteBtn.disabled=!snap.active||snap.state==='connecting';
        const statusText=snap.state==='connecting'?'Connecting…':
          snap.state==='reconnecting'?'Reconnecting…':
          snap.state==='error'?'Microphone unavailable':
          snap.muted?'Muted':'Microphone active';
        micStatus.textContent=statusText;
        micPopMute.textContent=snap.muted?'Unmute':'Mute';
        micPopMute.disabled=!snap.active||snap.state==='connecting';
      }
      activeStream?.controls?.refresh?.();
      updates.changed();
    });
  }
}

async function refreshSleepTimer(force = false) {
  const pc = current();
  const pickerOpen = !!document.querySelector('#quick-picker #sleep-timer-card');
  if (!pc || !pc.scopes.includes('control') || state(pc.id).connection !== 'Online' ||
      (!force && route !== 'actions' && !pickerOpen && !state(pc.id).sleepTimer) || document.visibilityState === 'hidden') return;
  const runtime = state(pc.id);
  if (!powerControlsAvailable(pc,runtime)||runtime.timerWriting)return runtime;
  const read=runtime.timerRead=Symbol();
  try {
    const info = await request(pc, 'sleep-timer');
    if (current()?.id !== pc.id||read!==runtime.timerRead) return runtime;
    runtime.timerStale=false;
    const deadline = info && info.active && Number.isFinite(info.deadline) ? info.deadline : null;
    const action = info?.action === 'shutdown' ? 'shutdown' : 'suspend';
    const origin = info?.origin === 'automation' ? 'automation' : 'manual';
    const minutes = info && info.active && Number.isInteger(info.minutes) ? info.minutes : null;
    const ownerLabel = origin === 'automation' && typeof info?.ownerLabel === 'string' ? info.ownerLabel : null;
    const changed = runtime.timerUnknown !== !!info?.unknown || runtime.sleepTimer !== deadline ||
      runtime.sleepTimerAction !== action || runtime.sleepTimerOrigin !== origin || runtime.sleepTimerOwnerLabel !== ownerLabel;
    runtime.timerUnknown=!!info?.unknown;
    runtime.sleepTimer = deadline;
    runtime.sleepTimerAction = action;
    runtime.sleepTimerOrigin = origin;
    runtime.sleepTimerMinutes = minutes;
    runtime.sleepTimerOwnerLabel = ownerLabel;
    if (deadline) runtime.timerExpiryAsked = null;
    if (changed && route === 'actions' && !document.getElementById('sleep-timer-card')?.contains(document.activeElement)) draw(true);
    syncSleepTimerElements(runtime);
  } catch {
    if(current()?.id===pc.id&&read===runtime.timerRead){
      runtime.timerStale=true;
      syncSleepTimerElements(runtime);
    }
  }
  return runtime;
}

const safe = fn => (...args) => attempt(() => fn(...args),selected);
const safeLocal = fn => (...args) => attempt(() => fn(...args));

function showResult(title, text) {
  const dialog = node('dialog', {class:'card stack', 'aria-label':title},
    node('h2',{},title), node('pre',{class:'action-output'},text),
    node('button',{class:'btn',type:'button',onclick:()=>attempt(()=>copy(text))},'Copy result'),
    node('button',{class:'btn',type:'button',onclick:() => dialog.close()},'Close'));
  dialog.addEventListener('close',() => dialog.remove(),{once:true});
  document.body.append(dialog);
  bcmCompanion.showDialog(dialog);
}

function validProfile(document,section) {
  return document?.format==='bazzite-companion-manager-profile' && document.schema===1 &&
    document.section===section && Boolean(document.data);
}

async function exchangeProfile(section,file) {
  const done = completionNotice();
  if (!file) {
    const profile = await online('profile-exchange',{section});
    if (!validProfile(profile,section))
      throw Error('Invalid profile returned by the PC.');
    download('bcm-'+section+'.json',JSON.stringify(profile,null,2),'application/json');
    return;
  }
  if (file.size > 490_000) throw Error('This profile file is too large.');
  const id = selected;
  const document=JSON.parse(await file.text());
  if (id!==selected) throw Error('The selected PC changed.');
  if (!validProfile(document,section))
    throw Error('File format or section does not match this import.');
  const result = await online('profile-exchange',{section,document});
  await synchronize(id,undefined,undefined,true);
  done(result.message);
  return true;
}

/* include app/handlers.js */
async function load() {
  const explicitDestination=!!location.hash;
  if(await readRoute()===false)return;
  closeMobileMenu();
  const setting = key => getSetting(key).catch(() => undefined);
  [paired,selected,theme,startPage] = await Promise.all([pcs(),setting('selected'),setting('theme'),setting('start-page')]);
  await Promise.all(paired.map(async pc => {
    pc.quickAccess = quickAccess(pc.quickAccess);
    [state(pc.id).gameQuality,state(pc.id).streaming,state(pc.id).layoutPreference,state(pc.id).qualityPreference,state(pc.id).mode,
      state(pc.id).pointerSensitivity,state(pc.id).padPreference,state(pc.id).streamUI] = await Promise.all([
      setting('streaming-game-quality:'+pc.id),setting('streaming:'+pc.id),setting('streaming-layout:'+pc.id),setting('streaming-quality:'+pc.id),
      setting('connection-mode:'+pc.id),setting('pointer-sensitivity:'+pc.id),setting('pad-layout:'+pc.id),setting('streaming-ui:'+pc.id)]);
    state(pc.id).gameQuality??=state(pc.id).qualityPreference;
    const runtime=state(pc.id),hadStreamUI=!!runtime.streamUI;
    if(runtime.layoutPreference&& !runtime.layoutPreference.physicalMode){
      runtime.layoutPreference.physicalMode=physicalMode(runtime.layoutPreference);
      await putSetting('streaming-layout:'+pc.id,runtime.layoutPreference).catch(()=>{});
    }
    if(!hadStreamUI){
      try{const old=JSON.parse(localStorage.getItem('bcm-stream-tools-position'));if(Number.isFinite(old?.x)&&Number.isFinite(old?.y))
        runtime.streamUI={positions:{[deviceOrientation()]:{collapsed:{x:old.x,y:old.y}}}};}catch{}
      if(runtime.layoutPreference||runtime.qualityPreference)runtime.streamUI??={};
    }
    runtime.streamUI=streamingPreferences(runtime.streamUI);
    if(!hadStreamUI)await putSetting('streaming-ui:'+pc.id,runtime.streamUI).catch(()=>{});
    if(runtime.layoutPreference?.virtualDisplay&&!runtime.layoutPreference.virtualSize){
      const quality=runtime.qualityPreference||{};
      runtime.layoutPreference={...runtime.layoutPreference,virtualSize:quality.size&&quality.size!=='display'?quality.size:'720p',
        virtualWidth:quality.width||1920,virtualHeight:quality.height||1080,orientation:'auto'};
      runtime.qualityPreference={...quality,size:'display'};
    }
  }));
  selected = current()?.id ?? paired[0]?.id ?? '';
  currentController = current()?.draft?.preferred ?? 'steam';
  theme ??= 'auto';
  if(!Object.hasOwn(destinations,startPage)||destinations[startPage].dialog)startPage='dashboard';
  if(!explicitDestination&&permittedSection(startPage,current(),state(),hasStreaming(current()))){
    route=startPage;
    history.replaceState(null,'','#'+route);
  }
  applyTheme();
  draw(true);
  const resizeInactiveViews=()=>{
    sizeInputSurface();
    if(route==='streaming'&&!activeStream&&qualityField('area-mode')&&
        (!document.activeElement?.matches('#streaming-area-custom input[type=number]')||
         qualityField('stage').setupSource?.layout.width!==document.documentElement.clientWidth))renderDisplayArea();
  };
  watchStreamingViewport(resizeInactiveViews);
  document.addEventListener('input-layout-change',()=>requestAnimationFrame(sizeInputSurface));
  navigator.virtualKeyboard?.addEventListener('geometrychange',sizeInputSurface);
  wideNavigation.addEventListener('change',closeMobileMenu);
  document.addEventListener('click', event => { if (!menu.contains(event.target)) closeMobileMenu(); });
  document.addEventListener('keydown', event => {
    if (event.key === 'Escape' && menu.open && !wideNavigation.matches) {
      closeMobileMenu();
      menu.querySelector('summary').focus();
    }
  });
  navigator.serviceWorker?.addEventListener('message',event=>{
    if(event.source===navigator.serviceWorker.controller&&event.data?.type==='notification-route')
      location.hash=event.data.hash;
  });
  window.addEventListener('popstate',()=>{ if (standalone) closePad(false); });
  window.addEventListener('hashchange', async () => {
    closePad(false);
    if(await readRoute()===false)return;
    newMapping = false; newDisplay = false;
    draw(true);
    if (route === 'displays' || route === 'streaming') scheduleRefresh();
    else if (route === 'devices-wake') void refreshDevicesWake(false);
    else if (route === 'actions') void refreshSleepTimer();
    else if (route === 'settings') {
      if (state().cursor) watchChanges(selected,state().cursor);
      else if (current() && !current().autoSync && !state().wakeChecked) void refreshWakeInfo(current());
    }
    window.scrollTo(0,0);
  });
  const refreshOnReturn = () => {
    if(route==='streaming'&&!activeStream&&hasStreaming(current()))void loadCaptureDisplays(current());
    void refreshSleepTimer(true);
    scheduleRefresh(selected,80);
  };
  window.addEventListener('online',() => {
    scheduleRefresh();
    if (route==='remote-input'||standalone) remoteInputSession?.resume().catch(()=>{});
  });
  window.addEventListener('offline',() => {
    clearRefresh();
    stopChangeMonitor();
    remoteInputSession?.suspend('Network unavailable. Reconnecting when this device is online…');
    state().connection = 'Unreachable';
    if (activeStream) streamingStatus = 'Reconnecting to the PC…';
    draw();
  });
  window.addEventListener('blur',()=>document.querySelector('.remote-input-page')?.dispatchEvent(new Event('reset-mouse')));
  function backgroundStream(){
    const stream=activeStream;
    if(!stream?.ready||stream.pipActive||stream.switching||stream.backgrounded)return;
    stream.backgrounded=true;
    const {pc,lease,inputId}=stream;
    void request(pc,'streaming-refresh',{lease,inputId,background:true}).catch(()=>{});
  }
  window.addEventListener('pagehide',() => {
    if(remoteMic.isActive())remoteMic.stop();
    backgroundStream();
    // The host lease expires independently if this page never returns.
    if(!activeStream?.pipActive)clearTimeout(activeStream?.timer);
    remoteInputSession?.suspend('Paused while Remote is in the background.'); scanner?.abort(); stopChangeMonitor(); clearRefresh();
  });
  window.addEventListener('pageshow',() => { if(activeStream){clearTimeout(activeStream.timer);void keepStreaming(activeStream);} refreshOnReturn(); if (route==='remote-input'||standalone) remoteInputSession?.resume().catch(()=>{}); });
  window.addEventListener('focus',() => { refreshOnReturn(); if (route==='remote-input'||standalone) remoteInputSession?.resume().catch(()=>{}); });
  document.addEventListener('visibilitychange',() => {
    if(activeStream)syncPresentationMeter(activeStream);
    if(document.hidden)backgroundStream();
    else remoteMic.foreground();
    if (document.visibilityState === 'hidden') {
      clearRefresh();
      stopChangeMonitor();
      remoteInputSession?.suspend('Paused while Remote is in the background.');
      if (activeStream?.ready) {
        const stream = activeStream;
        void enterNativePip(stream).then(entered => {
          if (stream !== activeStream) return;
          if (!entered && !stream.minimized && !stream.pipActive && document.visibilityState === 'hidden') {
            clearTimeout(stream.timer);
          }
        });
      } else {
        clearTimeout(activeStream?.timer);
      }
      return;
    }
    if (route==='remote-input'||standalone) remoteInputSession?.resume().catch(()=>{});
    applyTheme();
    if (activeStream?.network) activeStream.network.failedSince=null;
    if (activeStream) {
      if(activeStream.backgrounded){
        activeStream.backgrounded=false;
        activeStream.lastHeartbeat=Date.now();
        const video=streamVideoElement(activeStream);
        if(video?.paused)void video.play().catch(()=>{});
      }
      clearTimeout(activeStream.pipCloseTimer);
      if (activeStream.pipActive) void exitNativePip(activeStream);
      if (!activeStream.refreshing) {
        clearTimeout(activeStream.timer);
        void keepStreaming(activeStream);
      }
      updateStreaming();
    }
    refreshOnReturn();
  });
  setInterval(() => { void refreshSleepTimer(true); }, 30_000);
  setInterval(()=>{
    if(document.hidden)return;
    const runtime=state();
    if(!Number.isFinite(runtime.sleepTimer))return;
    if(runtime.sleepTimer*1000<=Date.now()&&runtime.timerExpiryAsked!==runtime.sleepTimer){
      runtime.timerExpiryAsked=runtime.sleepTimer;
      void refreshSleepTimer(true);
    }
    syncSleepTimerElements(runtime);
  },1000);
  void updates.start();
  await foreground();
}

// Keep the full viewport height for each observed orientation. Some browsers
// resize only VisualViewport for the keyboard, while others resize the layout.
let inputViewport;
function sizeInputSurface() {
  const surface = document.querySelector('#view > .remote-input-page');
  const root=document.documentElement;
  if(surface&&!root.classList.contains('remote-input-active'))window.scrollTo(0,0);
  root.classList.toggle('remote-input-active',!!surface);
  if (!surface) { inputViewport=undefined; return; }
  if(inputViewport?.surface!==surface)inputViewport={surface,fullHeights:new Map(),covered:false};
  const geometry=inputViewport;
  const native=surface.querySelector('#remote-device-keyboard');
  const focused=document.activeElement===native;
  const editing=focused||geometry.covered||surface.querySelector('dialog[open] :is(textarea,input):focus')!==null;
  let {visible,layout,insets}=readStreamingViewport(editing,true);
  const zoomed=Math.abs((window.visualViewport?.scale||1)-1)>.01;
  // A stale portrait visual rectangle may arrive just after landscape layout
  // changes (and vice versa). Wait for a width-compatible keyboard report.
  if(!zoomed&&Math.abs(visible.width-layout.width)>2)
    visible=readStreamingViewport(false,true).visible;
  const width=Math.round(layout.width),rotated=geometry.width!==width;
  const keyboardBounds=navigator.virtualKeyboard?.boundingRect;
  const overlay=focused&&keyboardBounds?.height>0;
  if(overlay){
    const bottom=Math.max(visible.top,Math.min(visible.bottom,keyboardBounds.top));
    visible={...visible,bottom,height:bottom-visible.top};
  }
  let fullHeight=geometry.fullHeights.get(width)||layout.height;
  if(focused&&rotated&&geometry.covered&&!geometry.fullHeights.has(width)){
    // On a rotation that also resizes the layout, use the screen only when
    // its width matches the new layout. Subsequent full measurements replace it.
    const screenWidth=screen.width,screenHeight=screen.height;
    if(Math.abs(screenWidth-width)<4)fullHeight=Math.max(fullHeight,screenHeight);
  }
  const visualLoss=Math.min(layout.height,fullHeight)-visible.height;
  const displayResize=focused&&!rotated&&matchMedia('(any-pointer:coarse)').matches&&fullHeight-visible.height>75;
  const remainsCovered=!focused&&geometry.covered&&!rotated&&fullHeight-visible.height>42;
  const covered=Boolean(overlay||remainsCovered||focused&&!zoomed&&(visualLoss>75||displayResize||
    geometry.covered&&!rotated&&fullHeight-visible.height>42||rotated&&geometry.covered&&fullHeight-visible.height>75));
  if(!zoomed&&!covered&&(!focused||!geometry.covered||!rotated)){
    fullHeight=visible.height;
    geometry.fullHeights.set(width,fullHeight);
  }else if(covered)geometry.fullHeights.set(width,fullHeight);
  const dismissed=focused&&geometry.covered&&!covered&&!rotated&&!zoomed;
  geometry.covered=covered;geometry.width=width;
  if(dismissed)surface.dispatchEvent(new Event('input-keyboard-dismissed'));
  if(!editing&&!zoomed&&(window.scrollX||window.scrollY||document.scrollingElement?.scrollTop))window.scrollTo(0,0);
  const safe=streamingDisplayArea(visible,layout,insets).usable;
  for(const [side,value] of Object.entries({top:safe.top-visible.top,left:safe.left-visible.left,right:visible.right-safe.right,bottom:visible.bottom-safe.bottom}))
    root.style.setProperty('--input-safe-'+side,Math.max(0,value)+'px');
  root.style.setProperty('--input-height',Math.floor(visible.height)+'px');
  root.style.setProperty('--input-width',Math.floor(visible.width)+'px');
  root.style.setProperty('--input-top',visible.top+'px');
  root.style.setProperty('--input-left',visible.left+'px');
  surface.style.setProperty('--input-height',Math.floor(visible.height)+'px');
  const landscape=width>fullHeight;
  const bcOpen=surface.querySelector('.remote-virtual-keyboard:not([hidden])')!==null;
  const nativeCompact=covered&&safe.height<(landscape?330:430);
  surface.classList.toggle('input-landscape',landscape);
  surface.classList.toggle('input-narrow',safe.width<700);
  surface.classList.toggle('input-short',safe.height<340);
  surface.classList.toggle('input-native-compact',nativeCompact);
  surface.classList.toggle('input-native-tiny',nativeCompact&&landscape&&safe.height<155);
  surface.classList.toggle('input-cramped',landscape&&safe.height<235);
  const tightGrid=landscape&&!bcOpen&&!nativeCompact&&safe.height<270&&safe.width>=370;
  surface.classList.toggle('input-tight-grid',tightGrid);
  surface.classList.toggle('input-hide-header',nativeCompact||bcOpen&&safe.height<(landscape?540:620)||
    landscape&&safe.height<270&&!tightGrid);
}

// Chrome can signal eligibility while IndexedDB is still opening. Allow its
// own install UI and retain the one-use prompt for Settings as well.
function installAvailability(event) {
  installPrompt = event.type === 'beforeinstallprompt' ? event : null;
  if (route === 'settings' && view.childElementCount) draw();
}
window.addEventListener('beforeinstallprompt', installAvailability);
window.addEventListener('appinstalled', installAvailability);

// Automatically upgrade dynamically inserted Remote <select> controls (modals, pad, keyboard, streaming)
// while preserving native OS pickers (file/photo/camera) and explicit data-native-select elements.
if (typeof MutationObserver !== 'undefined' && document.body) {
  let pendingEnhance = false;
  const queueEnhance = () => {
    if (pendingEnhance) return;
    pendingEnhance = true;
    queueMicrotask(() => {
      pendingEnhance = false;
      globalThis.bcmCompanion?.enhanceSelects?.(document.body);
    });
  };
  new MutationObserver(mutations => {
    for (const m of mutations) {
      for (const n of m.addedNodes) {
        if (n.nodeType !== 1) continue;
        if (n.tagName === 'SELECT' || n.querySelector?.('select')) {
          queueEnhance();
          return;
        }
      }
    }
  }).observe(document.body, {childList: true, subtree: true});
}

load().catch(error => {
  view.replaceChildren(node('h1',{},'Remote'),
    node('p',{role:'status'},'Could not open the saved information. '+message(error)),
    node('div',{class:'toolbar'},node('button',{class:'btn',type:'button',onclick:() => location.reload()},'Try again'),
      node('button',{class:'btn',type:'button',onclick:openGuide},'Guide')));
});
