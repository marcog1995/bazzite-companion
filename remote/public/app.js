import {physicalMode, KINDS, destinations, destinationId, quickAccess, equal, merge, request, connectionAddress, localId, validateConfig, backup, backupPreferences,
  importBackup, favoriteEntries, favoriteMap} from './model.js';
import {pcs, putPC, patchPreferences, removePC, getSetting, putSetting} from './storage.js';
import {node, chrome, dashboard, dashboardLayout, updateMedia, refreshVolume, mappings, shortcutsPage, devicesWakePage, actionPage, fileTransferPage, displaysPage, displaySummary, connectedDisplays, gameModeDisplayPanel, hdmiCecPanel, canApplyDisplay,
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

const view = document.getElementById('view');
const banner = document.getElementById('banner');
const menu = document.getElementById('mobile-menu');
const wideNavigation = matchMedia('(min-width: 1000px)');
const states = new Map();
const inFlight = new Map();
const formRoutes = new Set(['clipboard','remote-input','file-transfer','shortcuts','devices-wake','controllers','keyboard','displays','settings','conflict']);
let paired = [];
let selected = '';
let route = 'dashboard', actionCategory, launch;
let currentController = 'steam';
let shortcutsSubtab = 'controllers';
let devicesSubtab = 'devices';
let theme = 'auto';
let invitation = null;
let scanner;
let pairing = false;
let newMapping = false;
let newDisplay = false;
let offlineReady = false;
let installPrompt;
let foregroundPending;
let foregroundAgain;
let viewChanged = false;
let startPage='dashboard';
let editingForm = false;
let updateHolds = 0;
let renderedFileTransferPC;
let renderedRemoteInputPC;
let renderedActionsKey;
let renderedRemoteInputKey;
let remoteInputSession;
let pollTimer;
let pollDue;
let noticeTimer;
let pageRevision = 0;
let changeMonitor;
const followupSync = new Set();
const current = () => paired.find(pc => pc.id === selected);
const hasEditorChanges = () => route === 'settings' ? settingsHaveDrafts(view) :
  editingForm || Boolean(view.querySelector('[data-automations] [data-editing="true"]'));
let activeStream;
let streamingClosing;
let streamingStatus = '';
let pendingStart;
const sessionMode=session=>session==='game'?'game':['wayland','x11','desktop'].includes(session)?'desktop':null;
const modeQuality=runtime=>sessionMode(runtime.session)==='game'?runtime.gameQuality:runtime.qualityPreference;
let renderedRecovery;
const updates = appUpdates(() => !pendingStart && !activeStream && !streamingClosing && !updateHolds && !inFlight.size &&
  !remoteInputSession?.desired && !pairing && !scanner && !invitation && !newMapping && !newDisplay && !document.querySelector('dialog[open]') &&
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

let standalone, inputPads, inputStopped = false;
function bindInputPads() {
  const session = remoteInputSession;
  const runtime = state();
  if (standalone?.editing || !session || session.state!=='Connected' ||
      (!runtime.gamepadReady&&!runtime.gamepadTransition)) {
    inputPads?.lifetime.abort();
    inputPads = null;
    standalone?.pad?.reset();
    return;
  }
  if (runtime.gamepadTransition) {
    // A session probe may be temporarily inconclusive. Release held input
    // without destroying the controller owned by the still-authorized socket.
    if(inputPads&&!inputPads.paused){
      inputPads.send.editing(true);
      inputPads.paused=true;
      standalone?.pad?.reset();
    }
    return;
  }
  if (inputPads) {
    if(inputPads.paused){
      inputPads.paused=false;
      inputPads.send.editing(false);
      standalone?.pad?.reset();
    }
    return;
  }
  const lifetime = new AbortController();
  const rawSend = value => session.send(value ? {type:'gamepad',...value} : {type:'gamepad-close'});
  const send = gamepads(rawSend,
    lifetime.signal,{congested:()=>session.socket?.bufferedAmount>0,
      warning:message=>updateRemoteInputUI(session.state,message)});
  inputPads = {lifetime,send,paused:false};
  standalone?.pad?.reset();
}

function padContextMode(pcId, stream = null) {
  if (stream) return stream.game ? 'game' : 'desktop';
  const session = state(pcId).session;
  return session === 'wayland' || session === 'x11' || session === 'desktop' ? 'desktop' : 'game';
}

function mountVirtualPad({surface, send, signal, overlay, pcId, stream = null, qam = false, onQam = () => {}}) {
  return touchPad(
    surface,
    send,
    signal,
    overlay,
    state(pcId).padPreference,
    qam,
    onQam,
    () => padContextMode(pcId, stream),
  );
}

function closePad(back=true) {
  if (!standalone) return;
  const {lifetime,dialog,keepInput,editing,stream} = standalone;
  standalone = null;
  lifetime.abort();
  dialog.close();
  dialog.remove();
  if (stream) {
    if (stream===activeStream) {
      stream.frame.inert=false;
      stream.padSend.editing(false);
      if (stream.padEnabled) setStreamPad(stream);
      stream.controls.reveal();
    }
  } else if (!keepInput) stopRemoteInput();
  else if (editing) bindInputPads();
  if (back && history.state?.virtualPad) history.back();
  updates.changed();
}

function canOpenPad() {
  return !standalone && ['remote-input','dashboard'].includes(route) && padAllowed(current(),state());
}

function padDialog(editing,stream) {
  document.querySelector('.remote-input-page')?.dispatchEvent(new Event('open-pad'));
  const lifetime = new AbortController();
  const message = node('span',{role:'status'},editing?'':'Connecting…');
  const bar = node('div',{class:'pad-head'});
  const surface = node('div',{});
  const dialog = node('dialog',{class:'pad-screen'+(editing?' pad-editor':''),
    'aria-label':editing?'Edit Pad Layout':'Virtual Pad'},bar,surface);
  (stream?document.getElementById('streaming-stage'):document.body).append(dialog);
  bcmCompanion.showDialog(dialog);
  history.pushState({virtualPad:true},'',location.href);
  standalone = {dialog,lifetime,message,editing,stream,keepInput:route==='remote-input' && !!remoteInputSession?.desired};
  dialog.addEventListener('cancel',event=>{event.preventDefault(); closePad();});
  updates.changed();
  return {bar,surface,lifetime,message,dialog};
}

function editPad() {
  const pc=current();
  const stream=route==='streaming'?activeStream:null;
  if (stream) {
    if (!stream.ready || stream.switching || !stream.padSend || standalone) return;
    stream.controls.close();
    stream.keyboard?.viewerInput?.release();
    stream.padSend.editing(true);
    stream.padLife?.abort();
    stream.pad=null;
    stream.frame.inert=true;
  } else if(!canOpenPad()&&!(route==='streaming'&&hasStreaming(pc)&&!standalone))return;
  const draft=structuredClone(state().padPreference || {});
  const {bar,surface,lifetime,message,dialog}=padDialog(true,stream);
  if(!stream)dialog.dataset.qamAvailable=String(state().session==='game');
  // Release the physical pad while editing without taking a second input lease.
  bindInputPads();
  const cancel=node('button',{class:'btn',type:'button',onclick:()=>closePad()},'Cancel');
  const save=node('button',{class:'btn primary',type:'button',onclick:async()=>{
    if (save.disabled) return;
    save.disabled=true;
    const value=structuredClone(draft);
    try {
      await putSetting('pad-layout:'+pc.id,value);
      state(pc.id).padPreference=value;
      if (!lifetime.signal.aborted) closePad();
    } catch {
      message.textContent='Cannot save this layout. Check device storage.';
      save.disabled=false;
    }
  }},'Save');
  bar.append(cancel,save,node('select',{'aria-label':'Control'}),
    node('label',{},'Size',node('input',{type:'range',min:'.75',max:'1.35',step:'.05','aria-label':'Size'})),
    node('button',{class:'btn',type:'button','data-hide':''}),
    node('button',{class:'btn',type:'button','data-default':''},'Reset to Default'));
  const opacity=node('input',{type:'range',min:30,max:100,value:draft.opacity??72,'aria-label':'Gamepad opacity',
    oninput:event=>{draft.opacity=Number(event.target.value);surface.style.setProperty('--pad-opacity',String(draft.opacity/100));}});
  surface.style.setProperty('--pad-opacity',String((draft.opacity??72)/100));
  const appearance=node('details',{},node('summary',{},'Appearance'),node('label',{},'Opacity',opacity));
  bar.append(appearance);
  if (typeof navigator.vibrate==='function') {
    appearance.append(node('label',{},node('input',{type:'checkbox',checked:!!draft.haptics,
      onchange:event=>{draft.haptics=event.target.checked;}}),'Haptics'));
  }
  bar.append(node('button',{class:'btn',type:'button','data-multiple':''},'Multi-select'),
    node('button',{class:'btn',type:'button','data-clear':''},'Clear'),
    node('button',{class:'btn',type:'button',onclick:()=>{bcmCompanion.showDialog(panel);panel.querySelector('[data-calibration-heading]').focus({preventScroll:true});}},'Analog sticks'),message);
  const option=(value,label)=>node('option',{value},label);
  const slider=(key,label,min,max)=>node('label',{},label,
    node('input',{type:'range','data-setting':key,min,max}),node('span'));
  const panel=node('dialog',{class:'stick-calibration preferences','aria-label':'Analog sticks'},
    node('h2',{tabindex:'-1',autofocus:'','data-calibration-heading':''},'Analog sticks'),node('div',{class:'toolbar spread'},node('select',{'aria-label':'Stick'},
      option('0','Left stick'),option('1','Right stick')),
      node('button',{class:'btn primary',onclick:()=>panel.close()},'Done')),
    node('div',{class:'stick-grid'},
      node('div',{class:'stack'},slider('dead','Dead zone',0,30),slider('sensitivity','Sensitivity',50,175),
        node('label',{},'Response',node('select',{'data-setting':'curve'},option('progressive','Progressive'),option('linear','Linear'))),
        node('button',{class:'btn','data-reset-stick':''},'Reset this stick')),
      node('div',{class:'stick-test'},node('div',{'data-stick-test':''},node('i',{class:'raw'}),node('i',{class:'result'})),
        node('output'),node('small',{},'Drag from the center. The ring shows touch and the solid dot shows output.'))));
  dialog.append(panel);
  panel.addEventListener('cancel',e=>e.stopPropagation());
  calibrate(panel,draft,lifetime.signal,padContextMode(pc.id,stream));
  if(stream)surface.classList.add('pad-overlay');
  bar.classList.add('folded');
  const tools=node('button',{class:'btn',type:'button','aria-expanded':'false',onclick:()=>{
    const folded=bar.classList.toggle('folded');
    tools.setAttribute('aria-expanded',String(!folded));
    tools.textContent=folded?'Show tools ▾':'Hide tools ▴';
    bar.scrollTop=0;
  }},'Show tools ▾');
  save.after(tools);
  editLayout(surface,bar,draft,lifetime.signal,!stream||Boolean(stream.game&&stream.qamAvailable));
}

function padExit(signal) {
  const close=node('button',{class:'btn pad-exit',type:'button',
    'aria-label':'Hold for two seconds to close Virtual Pad',title:'Hold for 2 seconds'},'Close');
  let owner, timer;
  function cancel() {
    clearTimeout(timer);
    owner=undefined;
    close.classList.remove('holding');
  }
  function begin(id) {
    if (owner!==undefined) return;
    owner=id;
    close.classList.add('holding');
    timer=setTimeout(()=>closePad(),2000);
  }
  close.addEventListener('pointerdown',event=>{
    if (event.button!==0 || owner!==undefined) return;
    if (event.isTrusted) close.setPointerCapture(event.pointerId);
    begin(event.pointerId);
  });
  close.addEventListener('pointermove',event=>{
    if (owner!==event.pointerId) return;
    const rect=close.getBoundingClientRect();
    if (event.clientX<rect.left || event.clientX>rect.right ||
        event.clientY<rect.top || event.clientY>rect.bottom) cancel();
  });
  for (const type of ['pointerup','pointercancel','lostpointercapture','pointerleave'])
    close.addEventListener(type,event=>{if (owner===event.pointerId) cancel();});
  close.addEventListener('contextmenu',event=>event.preventDefault());
  close.addEventListener('keydown',event=>{
    if (event.key===' ' || event.key==='Enter') {
      event.preventDefault();
      if (!event.repeat) begin(event.key);
    }
  });
  close.addEventListener('keyup',event=>{if (owner===event.key) cancel();});
  close.addEventListener('blur',()=>{if (typeof owner==='string') cancel();});
  window.addEventListener('blur',cancel,{signal});
  document.addEventListener('visibilitychange',cancel,{signal});
  signal.addEventListener('abort',cancel,{once:true});
  return close;
}

function openPad() {
  if (!canOpenPad()) return;
  const {bar,surface,lifetime,message,dialog}=padDialog(false);
  if (!standalone.keepInput) startRemoteInput();
  bar.append(message, padExit(lifetime.signal));
  dialog.dataset.qamAvailable=String(state().session==='game');
  standalone.pad = mountVirtualPad({
    surface,
    send: padState => { inputPads?.send(padState); },
    signal: lifetime.signal,
    overlay: false,
    pcId: current().id,
    qam: true,
    onQam: () => {
      if(!remoteInputSession?.send({type:'qam'})) show('Quick Access Menu could not be sent.');
    },
  });
  if (standalone.keepInput) updateRemoteInputUI(remoteInputSession.state,remoteInputSession.message);
}

function updateRemoteInputUI(inputState,message='') {
  if (standalone && !standalone.editing) standalone.message.textContent =
    inputState==='Connected'&&state().gamepadTransition?'Waiting for the PC session…':
    inputState==='Connected'&&(!message||message==='Connected securely to this PC.')?'':message||inputState;
  const padReady=padAllowed(current(),state());
  for (const id of ['open-virtual-pad','edit-pad-layout']) {
    const button=view.querySelector('.remote-input-actions #'+id);
    if(button)button.hidden=!padReady;
  }
  const badge=document.getElementById('remote-input-status');
  if (!badge) return;
  badge.textContent=inputState;
  badge.classList.toggle('online',inputState==='Connected');
  badge.classList.toggle('warn',inputState!=='Connected');
  const detail=document.getElementById('remote-input-detail');
  if (detail) {
    detail.textContent=message;
    detail.hidden=!message || message==='Connected securely to this PC.' || message==='Input stopped.';
  }
  const connected=inputState==='Connected';
  const connect=document.getElementById('remote-input-connect');
  const disconnect=document.getElementById('remote-input-disconnect');
  if (connect) connect.disabled=connected||inputState==='Connecting'||inputState==='Reconnecting'||state().connection!=='Online'||state().remoteInputReady!==true;
  if (disconnect) {
    disconnect.disabled = !remoteInputSession?.desired;
    disconnect.hidden = disconnect.disabled;
    if (connect) connect.hidden = !disconnect.hidden;
  }
  const pad = document.getElementById('remote-touchpad');
  if (pad && (pad.dataset.connection!==inputState||pad.classList.contains('connected') !== connected)) {
    pad.dataset.connection=inputState;
    pad.classList.toggle('connected',connected);
    document.querySelector('.remote-input-page')?.dispatchEvent(
      new CustomEvent('inputconnection',{detail:connected}));
  }
  if (inputState==='Disconnected') {
    if (!remoteInputSession?.desired) updates.changed();
  }
}

function stopRemoteInput() {
  const session=remoteInputSession;
  inputPads?.lifetime.abort();
  inputPads = null;
  remoteInputSession=null;
  if (session) session.disconnect();
  if (state().inputState!=='Disconnected') state().inputState='Disconnected';
  updateRemoteInputUI('Disconnected','Input stopped.');
}

function startRemoteInput() {
  const pc=current();
  if (!pc || standalone?.editing || (route!=='remote-input'&&!standalone)) return;
  if (remoteInputSession?.desired && remoteInputSession.pc.id===pc.id) {
    void remoteInputSession.resume().catch(()=>{});
    return;
  }
  stopRemoteInput();
  const session=new RemoteInputSession(pc,(inputState,message)=>{
    if (remoteInputSession!==session||pc.id!==selected) return;
    state(pc.id).inputState=inputState;
    bindInputPads();
    updateRemoteInputUI(inputState,message);
    if(inputState==='Connected')scheduleRefresh(pc.id,0);
  });
  remoteInputSession=session;
  void session.connect().catch(()=>{});
}

function hasStreaming(pc) {
  return !!pc && pc.endpoint === location.origin && state(pc.id).streaming === true &&
    permittedSection('streaming',pc,state(pc.id),true);
}

function learnHost(pc, data, recoveryGeneration) {
  updates.backend(pc.endpoint,data.manager);
  const runtime = state(pc.id);
  if (typeof data.displayRecovery === 'string' && recoveryGeneration === runtime.recoveryGeneration) {
    readWaitingStream(runtime,data);
    runtime.displayRecovery = data.displayRecovery;
    runtime.recoveryGeneration = (runtime.recoveryGeneration || 0)+1;
    if (data.displayRecovery === 'clear') runtime.recoveryError = '';
  }
  if (['http','https','tailscale'].includes(data.mode) && data.mode !== runtime.mode) {
    runtime.mode = data.mode;
    void putSetting('connection-mode:' + pc.id,data.mode).catch(() => {});
  }
  if (data.components && typeof data.components === 'object') runtime.components = data.components;
  if (data.componentEnabled && typeof data.componentEnabled === 'object') runtime.componentEnabled = data.componentEnabled;
  if (runtime.componentEnabled?.['remote-input'] === false && remoteInputSession?.pc?.id === pc.id)
    stopRemoteInput();
  if (typeof data.secureTools==='boolean') runtime.secureTools=data.secureTools;
  if (typeof data.nowPlaying==='boolean') runtime.nowPlaying=data.nowPlaying;
  if (typeof data.clipboard === 'boolean') runtime.clipboard = data.clipboard;
  if (Array.isArray(data.catalog?.groups)) {
    runtime.actionGroups = data.catalog.groups;
    runtime.actionCatalog = data.catalog;
    runtime.actionCatalogKey = catalogKey(pc,data);
  }
  if (typeof data.fileTransfer === 'boolean') runtime.fileTransfer = data.fileTransfer;
  if (typeof data.remoteInputReady === 'boolean') runtime.remoteInputReady = data.remoteInputReady;
  if (typeof data.gamepadReady === 'boolean') {
    // Drop held state before input can reach a different graphical session.
    if (runtime.session && data.session && data.session!==runtime.session && pc.id===selected) {
      remoteInputSession?.send({type:'gamepad-session'});
      if(inputPads&&!inputPads.paused){
        inputPads.send.editing(true);
        inputPads.paused=true;
      }
      standalone?.pad?.reset();
    }
    runtime.gamepadTransition = data.gamepadReady && ['transition','unavailable'].includes(data.session??runtime.session);
    runtime.gamepadReady = data.gamepadReady && !runtime.gamepadTransition;
    if (pc.id===selected) {
      if ((!data.gamepadReady || data.remoteInputReady===false) && standalone && !standalone.editing) closePad();
      else if (!runtime.gamepadReady && standalone && !standalone.editing) standalone.message.textContent='Waiting for the PC session…';
      else if (standalone && remoteInputSession && (!inputPads||inputPads.paused))
        updateRemoteInputUI(remoteInputSession.state,remoteInputSession.message);
      bindInputPads();
    }
  }
  if (typeof data.incomingCount === 'number') runtime.incomingCount = data.incomingCount;
  if (Array.isArray(data.controllerDevices)) {
    runtime.controllerDevices = data.controllerDevices
      .filter(row => row && typeof row === 'object' && typeof row.id === 'string' &&
        typeof row.name === 'string' && row.classification === 'Controller' &&
        !/receiver/i.test(typeof row.connection === 'string' ? row.connection : ''))
      .slice(0,32)
      .map(row => ({
        id:row.id,
        name:row.name,
        originalName:typeof row.originalName === 'string' ? row.originalName : row.name,
        connection:typeof row.connection === 'string' ? row.connection : '',
        present:row.present !== false && row.connected !== false,
        classification:'Controller',
      }));
  } else if (Array.isArray(data.scopes)) {
    runtime.controllerDevices = [];
  }
  if (Array.isArray(data.controllerBatteries)) {
    runtime.controllerBatteries = data.controllerBatteries
      .filter(row => row && typeof row === 'object' &&
        (typeof row.name === 'string' || typeof row.model === 'string' || typeof row.deviceName === 'string'))
      .slice(0,16)
      .map(row => ({
        name:typeof row.name === 'string' ? row.name : '',
        model:typeof row.model === 'string' ? row.model : '',
        deviceId:typeof row.deviceId === 'string' && row.deviceId ? row.deviceId : null,
        deviceName:typeof row.deviceName === 'string' ? row.deviceName : '',
        originalName:typeof row.originalName === 'string' ? row.originalName : '',
        capacity:Number.isInteger(row.capacity) && row.capacity >= 0 && row.capacity <= 100 ? row.capacity : null,
        status:['Charging','Discharging','Full','Unknown'].includes(row.status) ? row.status : 'Unknown',
      }));
  } else if (Array.isArray(data.scopes)) {
    runtime.controllerBatteries = [];
  }
  if (data.sleepTimer !== undefined && !runtime.timerWriting) {
    runtime.timerUnknown=!!data.timerUnknown;
    runtime.sleepTimerAction=data.sleepTimerAction==='shutdown'?'shutdown':'suspend';
    runtime.timerStale=false;
    runtime.sleepTimer = typeof data.sleepTimer === 'number' && Number.isFinite(data.sleepTimer) ? data.sleepTimer : null;
  }
  if (data.session !== undefined && data.session !== runtime.session) {
    if (runtime.session && !activeStream && !pendingStart && pc.id === selected) streamingStatus = '';
    runtime.session = data.session;
    if(pc.id===selected&&standalone&&!standalone.stream&&!standalone.editing)
      standalone.dialog.dataset.qamAvailable=String(data.session==='game');
    delete runtime.captureIssue;
    delete runtime.streamLayouts;
    if(activeStream?.pc.id===pc.id)checkStreamSession(activeStream,data.session);
    if (pc.id === selected && route === 'streaming'&&!activeStream){
      showStreamingQuality(modeQuality(runtime)||runtime.defaultQuality);
      showDisplayConfiguration();
    }
  }
  if (data.cursor !== undefined) runtime.cursor = data.cursor;
  if (typeof data.streaming !== 'boolean' && !Object.hasOwn(data,'desktop')) return;
  const enabled = pc.endpoint === location.origin && data.streaming === true;
  if (runtime.streaming === enabled) return;
  runtime.streaming = enabled;
  void putSetting('streaming:' + pc.id, enabled);
  if (!enabled && activeStream?.pc.id === pc.id) stopStreaming();
}

function renderCaptureDisplays() {
  const picker = document.getElementById('streaming-display');
  if (!picker) return;
  const displays = state().captureDisplays || [];
  const active = activeStream?.display?.id;
  const selectedDisplay = activeStream ? (active || '') :
    state().session==='game'?'':state().layoutPreference?.display??picker.value;
  picker.replaceChildren(node('option',{value:'',selected:!selectedDisplay},'Automatic (primary display)'),...displays.map(display => node('option',{value:display.id,selected:selectedDisplay===display.id},
      [display.label, display.connector !== display.label && display.connector, display.mode,
       ['left','right'].includes(display.orientation) && 'Portrait',
       display.primary && 'Primary', active===display.id && 'Streaming'].filter(Boolean).join(' · '))));
  qualityField('display-label').hidden=qualityField('virtual').value==='virtual'||displays.length===0||
    (!activeStream&&qualityField('configuration').value!=='current');
}

function streamProfiles(pc=current()){
  return pc?.scopes.includes('configuration')&&pc.draft?.streamingProfiles || state().streamLayouts?.streamingProfiles || {};
}

const TEMP_PROFILE_VALUE = '__temporary__';
const APPLIED_PROFILE_VALUE = '__applied__';
const sessionProfile=id=>id===TEMP_PROFILE_VALUE||id===APPLIED_PROFILE_VALUE;

function profileContext(editingId=''){
  const pc=current(),runtime=state(),setup=route==='streaming';
  const live=setup?activeStream?.liveLayout?.physical||runtime.streamLayouts?.physical:runtime.displays||runtime.streamLayouts?.physical;
  const editable=!!pc?.scopes.includes('configuration')&&!!pc?.draft;
  const liveVirtual=!!(setup&&activeStream?.options?.virtualDisplay&&runtime.session!=='game');
  const fromSession=liveVirtual&&sessionProfile(editingId);
  const stream=activeStream;
  const initialProfile=fromSession?stream.options.streamingSnapshot:undefined;
  let staged;
  async function saveProfile(id,p,previous){
    if(current()?.id!==pc.id||!current().scopes.includes('configuration'))throw Error('Check the selected PC and configuration access.');
    await edit(config=>{
      config.streamingProfiles??={};
      if(!equal(config.streamingProfiles[id],staged??previous)&&!equal(config.streamingProfiles[id],p))throw Error('This profile changed. Close the editor and review the latest version.');
      if(p)config.streamingProfiles[id]=p;else delete config.streamingProfiles[id];
    },false,setup);
    if(!setup||!p)return;
    staged=p;
    // Join any running refresh before requesting a confirmed PC copy.
    while(inFlight.has(pc.id))await inFlight.get(pc.id);
    if(current()?.id!==pc.id||stream!==activeStream)throw Error('The streaming session changed.');
    const synced=await attempt(()=>synchronize(pc.id,undefined,undefined,false,id),pc.id);
    if(current()?.id!==pc.id||stream!==activeStream)throw Error('The streaming session changed.');
    if(!synced||!equal(current().base?.streamingProfiles?.[id],p))
      throw Error('Profile saved on this device. Check the connection or conflicting changes and retry '+(liveVirtual?'Save & Apply.':'Save.'));
  }
  return {profiles:streamProfiles(),standard:pc.draft?.displays||{},inventory:live||pc.displayInventory||[],
    live:runtime.connection==='Online'&&!!live,
    canSave:editable,
    ...(initialProfile?{initialProfile}:{}),
    size(){
      const pref=runtime.layoutPreference||{},key=pref.virtualSize||'auto';
      const pixels=key==='custom'?[Number(pref.virtualWidth),Number(pref.virtualHeight)]:presetPixels[key]||[1920,1080];
      return {pixels:virtualDisplayDimensions(areaViewport(displayAreaGeometry(),key==='auto'),pixels,pref.orientation||'auto',key==='auto'),
        scale:virtualScale(pref.virtualScale)/100,hz:pref.virtualRefresh||60};
    },
    async save(id,p,previous){
      await saveProfile(id,p,previous);
      if(!setup&&route==='displays'){
        const preview=view.querySelector('[data-stream-preview="'+CSS.escape(id)+'"]');
        if(preview)preview.open=false;
      }
      if(setup&&route==='streaming'&&current()?.id===pc.id){
        runtime.layoutPreference={...runtime.layoutPreference,streamingProfile:id};
        await putSetting('streaming-layout:'+pc.id,runtime.layoutPreference);
        refreshStreamProfiles();
        renderDisplayArea();
        updateStreaming();
        completionNotice()('Streaming profile saved and synchronized with PC.');
      }
    },
    ...(liveVirtual?{
      async liveApply(p,{save,id,previous}){
        if(stream!==activeStream||current()?.id!==pc.id)throw Error('The streaming session changed.');
        if(save){
          await saveProfile(id,p,previous);
          try{
            await applyLiveStreamingLayout({
              physicalMode:'custom',
              streamingProfile:id,
              streamingSnapshot:p,
              temporary:false,
              rethrow:true,
            });
          }catch(error){
            throw Error('Profile saved, but could not apply live: '+message(error));
          }
          return;
        }
        const baseProfileId=fromSession?stream.baseStreamingProfile:(streamProfiles()[id]?id:'');
        await applyLiveStreamingLayout({
          physicalMode:'custom',
          streamingProfile:'',
          streamingSnapshot:p,
          temporary:true,
          baseProfileId,
          rethrow:true,
        });
      },
    }:{})};
}

function pendingLayoutChange(){
  const stream=activeStream;
  const liveVirtual=!!(stream?.options?.virtualDisplay&&state().session!=='game');
  if(!liveVirtual||!qualityField('isolate'))return {liveVirtual,pending:false,valid:true};
  const selMode=qualityField('isolate').value;
  const activeMode=physicalMode(stream.options);
  const profiles=streamProfiles();
  const selId=selMode==='custom'?(qualityField('custom-profile')?.value||''):'';
  const activeId=stream.options.streamingProfile||'';
  let valid=true,pending=false;
  if(selMode==='custom'){
    if(sessionProfile(selId)){
      valid=!!stream.options.streamingSnapshot;
    }else if(selId){
      valid=!!profiles[selId]&&(!current().scopes.includes('configuration')||equal(profiles[selId],current().base?.streamingProfiles?.[selId]));
      pending=selMode!==activeMode||stream.layoutTemporary||selId!==activeId||!equal(profiles[selId],stream.options.streamingSnapshot);
    }else{
      valid=false;
      pending=true;
    }
  }else{
    pending=selMode!==activeMode;
  }
  return {liveVirtual,pending,valid};
}

function updateLayoutAction(){
  const liveBar=qualityField('live-layout-bar');
  const liveBtn=qualityField('apply-layout');
  const liveStatus=qualityField('live-layout-status');
  if(!liveBar||!liveBtn||!liveStatus)return;
  liveBar.hidden=!activeStream;
  if(!activeStream){
    liveBtn.hidden=true;
    liveBtn.disabled=true;
    liveBtn.textContent='Apply Layout';
    delete liveStatus.dataset.tone;
    return;
  }
  const {liveVirtual,pending,valid}=pendingLayoutChange();
  if(!liveVirtual){
    liveBtn.hidden=true;
    liveBtn.disabled=true;
    delete liveStatus.dataset.tone;
    liveStatus.textContent=state().session==='game'
      ?'Live layout switching is unavailable in Game Mode.'
      :'Live layout switching requires an active Virtual Display stream.';
    return;
  }
  const busy=!!activeStream.layoutApplying||!!activeStream.switching;
  liveBtn.hidden=false;
  liveBtn.disabled=busy||!activeStream.ready||!pending||!valid;
  liveBtn.textContent=activeStream.layoutApplying?'Applying…':'Apply Layout';
  if(activeStream.layoutError){
    liveStatus.dataset.tone='error';
    liveStatus.textContent=activeStream.layoutError;
  }else if(activeStream.layoutStatus){
    delete liveStatus.dataset.tone;
    liveStatus.textContent=activeStream.layoutStatus;
  }else{
    delete liveStatus.dataset.tone;
    liveStatus.textContent=pending
      ?'Unapplied layout change. Select Apply Layout to update this session.'
      :activeStream.layoutTemporary
        ?'Temporary layout active. Original desktop restores on exit.'
        :'Applies layout changes without restarting when supported.';
  }
}

async function applyLiveStreamingLayout(override){
  const stream=activeStream;
  if(!stream?.lease||!stream.options?.virtualDisplay||state().session==='game'){
    const msg='Live layout changes require an active Virtual Display stream in KDE Plasma Wayland.';
    streamNotice(msg);
    if(override?.rethrow)throw Error(msg);
    return false;
  }
  if(stream.layoutApplying||stream.switching||!stream.ready){
    if(override?.rethrow)throw Error('Wait for the viewer to be ready and try again.');
    return false;
  }
  const mode=override?.physicalMode??qualityField('isolate').value;
  const rawProfileId=override?.streamingProfile??(mode==='custom'?qualityField('custom-profile').value:'');
  if(sessionProfile(rawProfileId))return false;
  const temporary=mode==='custom'&&override?.temporary===true;
  const profileId=temporary?'':rawProfileId;
  const snapshot=override?.streamingSnapshot??(mode==='custom'?streamProfiles()[profileId]:undefined);
  if(mode==='custom'&&!snapshot){
    const msg='Select a saved streaming profile or edit a temporary layout.';
    streamNotice(msg);
    if(override?.rethrow)throw Error(msg);
    return false;
  }
  stream.layoutApplying=true;
  stream.layoutStatus='Applying layout…';
  stream.layoutError='';
  clearTimeout(stream.timer);
  updateLayoutAction();
  try{
    const result=await request(stream.pc,'streaming-layout',{
      lease:stream.lease,
      inputId:stream.inputId,
      physicalMode:mode,
      streamingProfile:mode==='custom'&&!temporary?profileId:'',
      ...(mode==='custom'?{streamingSnapshot:snapshot}:{}),
      temporary,
    });
    if(stream!==activeStream)return false;
    const activeProfile=result.streamingProfile||'';
    stream.options={
      ...stream.options,
      physicalMode:mode,
      turnOffMonitors:mode==='off',
      streamingProfile:activeProfile,
      ...(mode==='custom'?{streamingSnapshot:snapshot}:{}),
    };
    if(mode!=='custom')delete stream.options.streamingSnapshot;
    stream.exclusive=mode==='off'||mode==='custom';
    stream.layoutTemporary=temporary&&mode==='custom';
    if(temporary&&mode==='custom'){
      stream.baseStreamingProfile=override?.baseProfileId??stream.baseStreamingProfile??'';
    }else{
      stream.baseStreamingProfile=mode==='custom'?activeProfile:'';
    }
    refreshStreamProfiles(true);
    if(!temporary){
      const runtime=state(stream.pc.id);
      runtime.layoutPreference={...runtime.layoutPreference,physicalMode:mode,streamingProfile:activeProfile};
      void putSetting('streaming-layout:'+stream.pc.id,runtime.layoutPreference).catch(()=>{});
    }
    stream.layoutError='';
    stream.layoutStatus=temporary
      ?'Temporary layout applied. Original desktop restores on exit.'
      :result.realign
        ?'Realigning capture with the updated layout…'
        :'Layout applied.';
    if(result.realign){
      await changeStreaming('align');
      if(stream===activeStream)stream.layoutStatus='Layout applied.';
    }else if(stream===activeStream&&stream.ready){
      stream.timer=setTimeout(()=>keepStreaming(stream),8500);
    }
    refreshStreamProfiles();
    renderDisplayArea();
    void loadCaptureDisplays(stream.pc);
    if(qualityField('controls').hidden)streamNotice(temporary?'Temporary layout applied.':'Display layout applied.');
    return true;
  }catch(error){
    if(stream===activeStream){
      stream.layoutStatus='';
      stream.layoutError=message(error);
      if(!override?.rethrow&&qualityField('controls').hidden)streamNotice(message(error));
      if(stream.ready&&!stream.switching)stream.timer=setTimeout(()=>keepStreaming(stream),8500);
    }
    if(override?.rethrow)throw error;
    return false;
  }finally{
    if(stream===activeStream){
      stream.layoutApplying=false;
      refreshStreamProfiles();
      updateLayoutAction();
    }
  }
}

function refreshStreamProfiles(restoreApplied=false){
  const picker=qualityField('custom-profile');
  if(!picker)return;
  const profiles=streamProfiles();
  const liveVirtual=!!(activeStream?.options?.virtualDisplay&&state().session!=='game');
  const applied=activeStream?.options?.streamingProfile;
  const snapshot=activeStream?.options?.streamingSnapshot;
  const changed=liveVirtual&&applied&&snapshot&&!equal(snapshot,profiles[applied]);
  // Rebuild options before selecting a newly created ID or the temporary entry.
  let id=state().layoutPreference?.streamingProfile||'';
  if(activeStream){
    id=picker.value;
    if(restoreApplied){
      qualityField('isolate').value=physicalMode(activeStream.options);
      id=activeStream.layoutTemporary?TEMP_PROFILE_VALUE:changed?APPLIED_PROFILE_VALUE:(applied||'');
    }
  }
  const custom=qualityField('isolate').value==='custom'&&!qualityField('physical-mode').hidden;
  const supported=!!state().streamLayouts?.streamingProfiles;
  const liveBlocked=!!activeStream&&!liveVirtual;
  qualityField('isolate').querySelector('[value=custom]').disabled=!supported;
  qualityField('custom').hidden=!custom;
  const choices=Object.entries(profiles).map(([k,p])=>[k,p.name]);
  if(changed)choices.unshift([APPLIED_PROFILE_VALUE,snapshot.name+' (applied version)']);
  else if(id===APPLIED_PROFILE_VALUE)id=applied||'';
  const hasTemp=!!(liveVirtual&&activeStream.layoutTemporary&&snapshot);
  if(hasTemp){
    const baseName=activeStream.baseStreamingProfile&&profiles[activeStream.baseStreamingProfile]?.name;
    choices.unshift([TEMP_PROFILE_VALUE,baseName?'Temporary layout (based on '+baseName+')':'Temporary layout']);
  }
  if(id&&!sessionProfile(id)&&!profiles[id])choices.unshift([id,'Selected profile unavailable']);
  const signature=JSON.stringify(choices);
  if(picker.dataset.list!==signature){
    picker.replaceChildren(new Option(choices.length?'Select a profile':'No streaming profiles',''),
      ...choices.map(([k,label])=>new Option(label,k)));
    picker.dataset.list=signature;
  }
  picker.value=choices.some(([k])=>k===id)?id:'';
  picker.disabled=qualityField('isolate').disabled=liveBlocked;
  const editable=current()?.scopes.includes('configuration')&&!!current()?.draft;
  const fromSession=sessionProfile(picker.value);
  qualityField('create').disabled=!supported||liveBlocked||(!liveVirtual&&!editable);
  qualityField('edit').disabled=!supported||liveBlocked||(!liveVirtual&&!editable)||(!profiles[picker.value]&&!fromSession);
  const pending=editable&&!fromSession&&profiles[picker.value]&&!equal(profiles[picker.value],current().base?.streamingProfiles?.[picker.value]);
  const warning=qualityField('custom-warning');
  warning.textContent=custom?(!supported?'Custom layouts require a compatible Manager.':
    (!profiles[picker.value]&&!fromSession)?'Select a saved streaming profile.':
    (!liveVirtual&&pending)?'Open Edit and save this profile to the PC before starting.':
    (liveVirtual&&pending)?'Unsynced changes: open Edit and choose Save & Apply or Apply temporarily.':''):'';
  warning.hidden=!warning.textContent;
  picker.setCustomValidity(warning.textContent);
  updateLayoutAction();
}

function previewLayout(size){
  const panel=qualityField('layout-preview'),mode=qualityField('isolate').value;
  qualityField('physical-description').textContent={
    keep:'Leave physical monitors exactly as they are now, including any that are off.',
    off:'Disable physical monitors while streaming to the virtual display.',
    custom:'Apply the selected monitor settings and virtual display placement.'
  }[mode];
  const live=activeStream?.liveLayout;
  const inventory=live?.physical||state().streamLayouts?.physical||[];
  const selId=qualityField('custom-profile').value;
  const p=mode==='off'?{virtualPrimary:true,outputs:Object.fromEntries(inventory.map(d=>[d.name,{enabled:false}])),
    identities:Object.fromEntries(inventory.map(d=>[d.name,d.monitorKey]))}:mode==='custom'?(sessionProfile(selId)?activeStream?.options.streamingSnapshot:streamProfiles()[selId]):null;
  panel.hidden=qualityField('physical-mode').hidden||(mode==='custom'?!p:!inventory.length);
  if(panel.hidden)return;
  const count=inventory.filter(d=>(p?.outputs[d.name]||d).enabled).length;
  const active=activeStream?.options;
  const currentLayout=active?.virtualDisplay&&physicalMode(active)===mode&&
    (!activeStream.virtualSize||equal(size.pixels,activeStream.virtualSize))&&
    size.scale===virtualScale(active.virtualScale)/100&&size.hz===active.virtualRefresh&&
    (mode!=='custom'||sessionProfile(selId)||selId===active.streamingProfile&&equal(p,active.streamingSnapshot)&&!activeStream.layoutTemporary);
  qualityField('layout-summary').textContent=(currentLayout?(activeStream.layoutTemporary?'Temporary · ':'Active · '):'Preview · ')+
    count+' physical + 1 virtual · '+((p?.virtualPrimary??live?.primary)?'Virtual':'Physical')+' primary';
  if(!panel.open)return;
  if(panel.inventory===inventory&&panel.profile===p&&equal(panel.size,size))return;
  Object.assign(panel,{inventory,profile:p,size});
  const layout=CompanionDisplayLayout.project(p,inventory,size,true,mode==='keep'?live:null);
  const map=qualityField('layout-svg'),info=qualityField('layout-info');
  CompanionDisplayLayout.render(map,info,layout.outputs,layout.inventory,null);
  qualityField('layout-detail').textContent=[layout.note,layout.issue].filter(Boolean).join(' · ');
}

function showDisplayConfiguration() {
  const selector = document.getElementById('streaming-configuration');
  if (!selector) return;
  const preference = state().layoutPreference || {configuration:'current',profile:''};
  const layouts = state().streamLayouts;
  const game = state().session === 'game';
  const recovering = !!recoveryMessages[state().displayRecovery];
  const profiles = recovering ? [] : layouts?.profiles || [];
  const profile = document.getElementById('streaming-profile');
  selector.value = game || (preference.configuration === 'profile' && !profiles.length && layouts) ? 'adaptive' : preference.configuration;
  selector.disabled = game;
  selector.querySelector('option[value=current]').hidden = game;
  const profileOption = selector.querySelector('option[value=profile]');
  profileOption.hidden = game;
  profileOption.disabled = game || !profiles.length;
  const names=JSON.stringify(profiles);
  if(profile.dataset.list!==names){
    profile.replaceChildren(new Option('Select a profile',''),...profiles.map(name=>new Option(name,name)));
    profile.dataset.list=names;
  }
  profile.value=profiles.includes(preference.profile)?preference.profile:'';
  document.getElementById('streaming-profile-label').hidden = selector.value !== 'profile';
  const virtual = document.getElementById('streaming-virtual');
  const compatible = !game && selector.value !== 'profile';
  virtual.value=compatible&&preference.virtualDisplay?'virtual':'physical';
  virtual.querySelector('option[value=virtual]').disabled=!compatible||!layouts?.virtual||recovering;
  virtual.disabled=game||!!activeStream;
  qualityField('virtual-options').hidden=virtual.value!=='virtual';
  qualityField('virtual-details').hidden=virtual.value!=='virtual';
  qualityField('config-label').hidden=virtual.value==='virtual';
  if(!activeStream){
    qualityField('virtual-size').value=preference.virtualSize||'auto';
    for(const axis of ['width','height']){
      const input=qualityField('virtual-'+axis);
      if(input!==document.activeElement)input.value=preference[axis==='width'?'virtualWidth':'virtualHeight']||
        state().qualityPreference?.[axis]||(axis==='width'?1920:1080);
    }
    qualityField('orientation').value=preference.orientation||'auto';
    qualityField('isolate').value=physicalMode(preference);
    qualityField('virtual-refresh').value=String(preference.virtualRefresh||60);
    qualityField('virtual-scale').value=String(virtualScale(preference.virtualScale));
  }
  qualityField('physical-mode').hidden=virtual.value!=='virtual';
  if(qualityField('layout-group'))qualityField('layout-group').hidden=virtual.value!=='virtual';
  refreshStreamProfiles();
  qualityField('virtual-custom').hidden=qualityField('virtual-size').value!=='custom';
  renderDisplayArea();
  renderCaptureDisplays();
  document.getElementById('streaming-virtual-note').textContent = game ?
    'Virtual Display is available only in KDE Plasma Wayland Desktop Mode.' :
    !compatible ? 'Choose Adaptive Streaming or Current Configuration to use Virtual Display.' :
    recovering ? 'Finish display recovery before using Virtual Display.' :
    !layouts?.virtual ? 'Requires KDE Plasma Wayland with managed Sunshine and Automatic or KWin capture.' :
    '';
  document.getElementById('streaming-layout-note').textContent = virtual.value==='virtual' ? '' : game ? 'Adaptive Streaming adjusts the video and keeps the PC display settings.' :
    selector.value === 'adaptive' && (recovering || (layouts && !layouts.adaptive))
    ? 'Temporary display changes are unavailable. Adaptive Streaming will use the current layout.'
    : '';
}

function virtualScale(value){
  return Number.isInteger(value)&&value>=50&&value<=300&&value%5===0?value:100;
}
function saveVirtualScale(pc,scale){
  const runtime=state(pc.id);
  if(runtime.layoutPreference?.virtualScale===scale)return;
  runtime.layoutPreference={...runtime.layoutPreference,virtualScale:scale};
  void putSetting('streaming-layout:'+pc.id,runtime.layoutPreference).catch(()=>streamNotice('Unable to save the virtual display scale.'));
}
function selectVirtualScale(value){
  const scale=Math.min(300,Math.max(50,5*Math.round(value/5)));
  qualityField('virtual-scale').value=String(scale);
  if(!activeStream&&current())saveVirtualScale(current(),scale);
  renderDisplayArea();
}

function saveAppliedDisplay(stream){
  const runtime=state(stream.pc.id),options=stream.options;
  if(stream.mode!=='desktop')return;
  const fields=options.virtualDisplay?{
    virtualSize:options.automaticResolution?'auto':presetPixels[options.virtualResolution]?options.virtualResolution:'custom',
    orientation:options.orientation,virtualRefresh:options.virtualRefresh,virtualScale:options.virtualScale,
  }:{display:qualityField('display').value};
  if(fields.virtualSize==='custom')[fields.virtualWidth,fields.virtualHeight]=options.virtualResolution.split('x');
  runtime.layoutPreference={...runtime.layoutPreference,...fields};
  void putSetting('streaming-layout:'+stream.pc.id,runtime.layoutPreference).catch(()=>streamNotice('Could not save the display settings.',true));
}

function selectDisplayConfiguration() {
  const pc = current();
  if (!pc) return;
  if (activeStream) {
    if(qualityField('isolate').value==='keep'&&activeStream.options?.virtualDisplay)void loadCaptureDisplays(pc);
    activeStream.layoutStatus = '';
    activeStream.layoutError = '';
    showDisplayConfiguration();
    updateStreaming();
    return;
  }
  const configuration = document.getElementById('streaming-configuration').value;
  const profile = document.getElementById('streaming-profile').value;
  if(state().session==='game')return;
  const virtual = document.getElementById('streaming-virtual');
  const virtualDisplay = virtual.disabled ? !!state().layoutPreference?.virtualDisplay : virtual.value==='virtual';
  state().layoutPreference = {...state().layoutPreference,configuration,profile,virtualDisplay,
    virtualSize:qualityField('virtual-size').value,virtualWidth:qualityField('virtual-width').value,
    virtualHeight:qualityField('virtual-height').value,orientation:qualityField('orientation').value,
    physicalMode:qualityField('isolate').value,streamingProfile:qualityField('custom-profile').value,virtualRefresh:Number(qualityField('virtual-refresh').value)};
  void putSetting('streaming-layout:'+pc.id,state().layoutPreference).catch(() => {});
  showDisplayConfiguration();
  updateStreaming();
}

function readWaitingStream(runtime,data){
  if(activeStream||streamingClosing||runtime.restoringStream||!Object.hasOwn(data,'waitingStream'))return;
  if(runtime.waitingStream&&!data.waitingStream&&runtime===state()&&!pendingStart)streamingStatus='';
  const waiting=data.waitingStream;
  if(!waiting||waiting.busy)runtime.waitingError='';
  // The host omits viewer identifiers while restoring. Retain only known ownership.
  const previous=runtime.waitingStream;
  const owner=waiting?.restoring?previous?.owner:!!waiting?.inputId;
  const deadline=waiting?.restoring?previous?.deadline:performance.now()+(waiting?.remainingMs||0);
  runtime.waitingStream=waiting&&{...waiting,owner,deadline};
  clearTimeout(runtime.themeTimeout);
  if(owner&&deadline>performance.now())runtime.themeTimeout=setTimeout(applyTheme,Math.ceil(deadline-performance.now()));
  if(runtime===state())applyTheme();
}

let waitingTimer;
function showWaitingStream(page,runtime,online,webRTC){
  clearTimeout(waitingTimer);
  const waiting=runtime.waitingStream;
  const visible=!!waiting&&!activeStream&&!streamingClosing&&!pendingStart;
  const panel=page.querySelector('#streaming-waiting');
  panel.hidden=!visible||!!waiting.busy||!!waiting.restoring;
  page.querySelector('#streaming-resume').hidden=!waiting?.inputId;
  page.querySelector('#streaming-start').hidden=visible;
  page.querySelector('#streaming-setup-quality').hidden=visible;
  if(!visible)return false;
  const status=page.querySelector('#streaming-status');
  status.textContent=waiting.busy?'A viewer is connected to this PC.':
    waiting.restoring||runtime.restoringStream?'Restoring the previous display configuration…':
    runtime.waitingError||(waiting.owner===false?'This stream belongs to another device.':'');
  if(waiting.busy||waiting.restoring)return true;
  const tick=()=>{
    if(!page.isConnected||activeStream||runtime!==state()||waiting!==runtime.waitingStream||document.hidden)return;
    const seconds=Math.max(0,Math.ceil((waiting.deadline-performance.now())/1000));
    const disabled=!online||!seconds||!!runtime.restoringStream;
    page.querySelector('#streaming-resume').disabled=disabled||!webRTC||!waiting.inputId;
    page.querySelector('#streaming-restore').disabled=disabled||!(waiting.inputId||waiting.restoreId);
    page.querySelector('#streaming-countdown').textContent=runtime.restoringStream||!seconds?
      'Checking display restoration…':'Automatic restoration in '+seconds+' s.';
    if(!seconds){
      if(online&&!runtime.restoringStream)waitingTimer=setTimeout(()=>loadCaptureDisplays(current()),500);
      return;
    }
    waitingTimer=setTimeout(tick,1000);
  };
  tick();
  return true;
}

async function restoreWaitingStream(){
  const pc=current(),runtime=state(),pending=runtime.waitingStream;
  const restoreInputId=pending?.restoreId||pending?.inputId;
  if(!restoreInputId||runtime.restoringStream||activeStream)return;
  runtime.restoringStream=true;
  runtime.waitingError='';
  updateStreaming();
  try{
    const result=await request(pc,'streaming-stop',{restoreInputId});
    runtime.waitingStream=null;
    runtime.recoveryGeneration=(runtime.recoveryGeneration||0)+1;
    runtime.displayRecovery=result.displayRecovery||(result.recoveryPending?'pending':'clear');
    if(pc.id===selected)streamingStatus='';
  }catch(error){runtime.waitingError=message(error);}
  finally{
    runtime.restoringStream=false;
    if(pc.id===selected){updateStreaming();void loadCaptureDisplays(pc);}
    scheduleRefresh(pc.id);
  }
}

async function loadCaptureDisplays(pc) {
  const runtime = state(pc.id);
  if (runtime.capturePending) return;
  runtime.capturePending = true;
  const viewer=activeStream;
  const generation = runtime.recoveryGeneration;
  const session = runtime.session;
  try {
    const data = await request(pc,pendingStart?.previous?'streaming-displays?handoff=1':'streaming-displays');
    if (activeStream!==viewer || route !== 'streaming' || pc.id !== selected || !Array.isArray(data.displays) ||
        (runtime.session !== session && runtime.session !== data.session)) return;
    if(!activeStream&&generation===runtime.recoveryGeneration){
      readWaitingStream(runtime,data);
      if(!data.layouts)updateStreaming();
    }
    if (!activeStream && data.layouts) {
      if(!equal(runtime.streamLayouts,data.layouts))runtime.streamLayouts=data.layouts;
      if (typeof data.session === 'string'&&runtime.session!==data.session){
        runtime.session=data.session;
        showStreamingQuality(modeQuality(runtime)||runtime.defaultQuality);
      }
      runtime.captureIssue = data.captureIssue || '';
      if (runtime.recoveryGeneration === generation && !runtime.recoveryBusy)
        runtime.displayRecovery = data.displayRecovery || (data.recoveryPending ? 'pending' : 'clear');
      showDisplayConfiguration();
      updateStreaming();
    }
    if (activeStream?.pc.id === pc.id){
      if(checkStreamSession(activeStream,data.session))return;
      activeStream.displayCursor = data.cursor;
      if(data.liveLayout?.physical){
        activeStream.liveLayout=data.liveLayout;
        renderDisplayArea();
      }
    }
    if (!equal(state(pc.id).captureDisplays || [],data.displays)) {
      state(pc.id).captureDisplays = data.displays;
      renderCaptureDisplays();
    }
    return data;
  } catch (error) {
    if(pendingStart?.previous&&selected===pc.id){
      pendingStart.reason=message(error);
      if([401,403,426].includes(error.status))stopStreaming(pendingStart.reason);
    }
    // Sunshine can still use its configured capture target.
  } finally { runtime.capturePending = false; }
}

function updateStreamingLayout(full) {
  const classes=document.documentElement.classList;
  if(full&&!classes.contains('streaming-active'))window.scrollTo(0,0);
  classes.toggle('streaming-active',full);
  classes.toggle('streaming-waiting',!!pendingStart);
  // A quick start can finish validation and open its viewer in the same turn.
  queueMicrotask(applyTheme);
}

function applyMiniPlayerPosition(host, stream) {
  if (!host) return;
  if (!stream?.minimized) {
    for(const key of ['left','top','right','bottom','width','aspectRatio'])host.style[key]='';
    return;
  }
  const {visible,layout,insets}=readStreamingViewport(true);
  const safe=streamingDisplayArea(visible,layout,insets,{mode:'safe'}).controls;
  const video=streamVideoElement(stream);
  const ratio=video?.videoWidth&&video.videoHeight?video.videoWidth/video.videoHeight:16/9;
  const width=stream.miniHidden?44:Math.min(Math.max(210,safe.width*.44),320,safe.width-16,(safe.height-16)*ratio);
  host.style.width=width+'px';
  host.style.aspectRatio=stream.miniHidden?'1':String(ratio);
  const maxX=safe.right-width-8,maxY=safe.bottom-(stream.miniHidden?44:width/ratio)-8;
  const position=stream.miniHidden?stream.tuckedPos:stream.miniPos;
  const left=Math.max(safe.left+8,Math.min(maxX,position?.x??maxX));
  const top=Math.max(safe.top+8,Math.min(maxY,position?.y??maxY));
  host.style.left = left + 'px';
  host.style.top = top + 'px';
  host.style.right = 'auto';
  host.style.bottom = 'auto';
}

function attachMiniPlayerDrag(host) {
  if (!host || host.dataset.miniDragBound === '1') return;
  host.dataset.miniDragBound = '1';
  let drag = null;
  host.addEventListener('pointerdown', event => {
    if (!host.classList.contains('streaming-minimized')) return;
    if (event.button && event.button !== 0) return;
    const tucked=activeStream?.miniHidden && event.target.closest('#streaming-mini-hide');
    if (drag || (!tucked && event.target?.closest?.('#streaming-mini-controls, button'))) return;
    const rect = host.getBoundingClientRect();
    drag = {
      tucked,id: event.pointerId,
      startX: event.clientX,
      startY: event.clientY,
      origLeft: rect.left,
      origTop: rect.top,
      width: rect.width,
      height: rect.height,
      moved: false,
    };
    try { (tucked||host).setPointerCapture(event.pointerId); } catch {}
    event.preventDefault();
  });
  host.addEventListener('pointermove', event => {
    if (!drag || event.pointerId !== drag.id || !host.classList.contains('streaming-minimized')) return;
    const dx = event.clientX - drag.startX;
    const dy = event.clientY - drag.startY;
    if (!drag.moved && Math.hypot(dx, dy) < 4) return;
    drag.moved = true;
    host.classList.add('dragging');
    if(activeStream){
      activeStream[drag.tucked?'tuckedPos':'miniPos']={x:drag.origLeft+dx,y:drag.origTop+dy};
      applyMiniPlayerPosition(host,activeStream);
    }
    event.preventDefault();
  });
  const finish = event => {
    if (!drag || event.pointerId !== drag.id) return;
    if(drag.tucked && drag.moved)blockTap=true;
    host.classList.remove('dragging');
    try { if (host.hasPointerCapture?.(drag.id)) host.releasePointerCapture(drag.id); } catch {}
    drag = null;
  };
  let blockTap=false;
  host.addEventListener('pointerdown',()=>{blockTap=false;},true);
  host.addEventListener('click',e=>{
    if(blockTap && e.detail){e.preventDefault();e.stopImmediatePropagation();}
    blockTap=false;
  },true);
  host.addEventListener('lostpointercapture',finish);
  host.addEventListener('pointerup', finish);
  host.addEventListener('pointercancel', finish);
  const fit=()=>{if(activeStream?.minimized)applyMiniPlayerPosition(host,activeStream);};
  window.addEventListener('resize',fit);
  window.visualViewport?.addEventListener('resize',fit);
  window.visualViewport?.addEventListener('scroll',fit);
}

function ensureStreamingHost() {
  let host = document.getElementById('streaming-host');
  if (!host) {
    host = node('div', {id:'streaming-host', hidden:''});
    document.body.append(host);
  }
  attachMiniPlayerDrag(host);
  let stage = document.getElementById('streaming-stage');
  if (!stage) {
    stage = streamingStage({
      stop: () => {if(confirm('Stop streaming and restore the PC display?'))stopStreaming();},
      expand: () => expandStreaming(),
      hide:()=>{
        const stream=activeStream;
        if(!stream?.minimized)return;
        stream.miniHidden=!stream.miniHidden;
        if(stream.miniHidden&&appleStandalone())releaseMirror(pipMirrorElement());
        syncPipMirror(stream);
        updateStreaming();
      },
      closeControls: event => activeStream?.controls.close(event.detail === 0),
    });
    const editable = target => target?.closest?.('input,textarea,select,option,[contenteditable=true]');
    for (const type of ['contextmenu','selectstart','dragstart']) {
      stage.addEventListener(type, event => {
        if (!editable(event.target) && !(type === 'dragstart' && event.target.closest('.floating-editor [draggable=true]')))
          event.preventDefault();
      }, true);
    }
    const preserveKeyboard = event => {
      if (editable(event.target)) return;
      if (activeStream?.keyboard?.active && !event.target.closest('dialog[open]') &&
          (event.type === 'mousedown' || !event.target.closest('#streaming-controls .streaming-control-panel') || event.target.closest('button')))
        event.preventDefault();
      const selection = document.getSelection();
      if (selection && !selection.isCollapsed && !editable(selection.anchorNode?.parentElement) && stage.contains(selection.anchorNode))
        selection.removeAllRanges();
    };
    stage.addEventListener('pointerdown', preserveKeyboard, true);
    stage.addEventListener('mousedown', preserveKeyboard, true);
    host.append(stage);
  }
  return {host, stage};
}

function showConnectionLogs(stream){
  const modal=stream.frame?.contentDocument?.querySelector('.modal-video-connect');
  const debug='.modal-video-connect-debug';
  if(!modal?.querySelector(debug))modal?.querySelector('.modal-video-connect-options button')?.click();
  const dialog=node('dialog',{class:'connection-logs','aria-label':'Connection logs'},node('h2',{},'Connection logs'),
    node('pre',{},modal?.querySelector(debug)?.textContent||'No logs available yet.'),
    node('button',{class:'btn',type:'button',onclick:()=>dialog.close()},'Close'));
  const close=()=>dialog.close();
  stream.viewer?.signal.addEventListener('abort',close,{once:true});
  dialog.onclose=()=>{
    stream.viewer?.signal.removeEventListener('abort',close);
    dialog.remove();
  };
  qualityField('stage').append(dialog);
  bcmCompanion.showDialog(dialog);
}

function updateStreaming() {
  const page = document.getElementById('streaming-screen');
  const host = document.getElementById('streaming-host');
  const stage = document.getElementById('streaming-stage');
  const stream = activeStream;
  const active = !!stream;
  const minimized = !!(stream?.minimized);
  const fullActive = active && !minimized;
  if (host) {
    host.hidden = !active;
    host.classList.toggle('streaming-minimized', minimized);
    const tucked=minimized&&!!stream.miniHidden;
    host.classList.toggle('mini-hidden',tucked);
    const hide=host.querySelector('#streaming-mini-hide');
    if(hide){
      const label=tucked?'Show Mini Player':'Hide Mini Player';
      if(hide.title!==label){
        hide.title=label;
        hide.setAttribute('aria-label',label);
        hide.replaceChildren(icon(tucked?'streaming':'minimize'));
      }
    }
    applyMiniPlayerPosition(host, stream);
  }
  if (stage) {
    stage.hidden = !active;
    stage.classList.toggle('streaming-minimized', minimized);
  }
  const miniControls = document.getElementById('streaming-mini-controls');
  if (miniControls) miniControls.hidden = !minimized;
  updateStreamingLayout(fullActive);
  if (!page && !stage) return;
  const available = hasStreaming(current());
  const online = state().connection === 'Online';
  const webRTC = typeof globalThis.RTCPeerConnection === 'function';
  const pending = active && (!stream.ready || !!stream.switching || !!stream.transportInterrupted);
  if (stage) {
    stage.classList.toggle('streaming-connecting', pending);
  }
  if (pending) stream?.pad?.reset();
  stream?.controls?.setPending?.(pending);
  const runtime = state();
  const recoveryPending = !!recoveryMessages[runtime.displayRecovery];
  const waitingForSession = ['transition','unavailable'].includes(runtime.session);
  const captureIssue = runtime.captureIssue || (waitingForSession ? 'Wait for the PC desktop or Game Mode to open.' : '');
  const description = pendingStart ? streamingStatus : streamingClosing ? 'Stopping the stream and checking the display layout…' :
    (!active && online && available && (captureIssue||recoveryMessages[runtime.displayRecovery])) || streamingStatus ||
    (!available ? 'Remote Streaming is unavailable for this PC or device.' : !online ? 'The PC is unreachable.' :
      webRTC ? 'Ready to stream.' : 'This browser cannot open the WebRTC viewer.');
  if (page) {
    const status=page.querySelector('#streaming-status');
    status.textContent=description;
    status.classList.toggle('stream-error',!active&&!pendingStart&&!streamingClosing&&!!(captureIssue||streamingStatus));
    page.querySelector('#streaming-cancel-switch').hidden=!pendingStart;
    page.querySelector('#streaming-setup').hidden = active;
    const waiting=showWaitingStream(page,runtime,online&&available,webRTC);
    page.querySelector('#streaming-recovery').hidden = !!pendingStart || waiting || active || !online || !available ||
      runtime.session === 'game' || (!recoveryPending && !runtime.recoveryBusy);
    page.querySelector('#streaming-recovery-message').textContent = runtime.recoveryBusy ? 'Checking the display layout…' :
      runtime.recoveryError || recoveryMessages[runtime.displayRecovery] || '';
    const recoveryDisabled = !!streamingClosing || !!runtime.recoveryBusy ||
      ['unavailable','restoring'].includes(runtime.displayRecovery);
    page.querySelector('#streaming-recover').disabled = recoveryDisabled;
    page.querySelector('#streaming-keep-layout').disabled = recoveryDisabled;
    const needsProfile = qualityField('configuration')?.value === 'profile' &&
      !qualityField('profile')?.value;
    const virtualBlocked = qualityField('virtual')?.value==='virtual' &&
      (!runtime.streamLayouts?.virtual || recoveryPending || qualityField('custom-profile').validationMessage);
    page.querySelector('#streaming-start').disabled = !!pendingStart || virtualBlocked || active || !!streamingClosing || !!runtime.recoveryBusy ||
      ['restoring','failed'].includes(runtime.displayRecovery) || !online || !available || !webRTC || waitingForSession || !!runtime.captureIssue || needsProfile ||
      (recoveryPending && qualityField('configuration')?.value === 'profile');
  }
  const quality = document.getElementById('streaming-settings-content');
  const qualityParent = active ? document.getElementById('streaming-active-quality') : document.getElementById('streaming-setup-quality');
  if (quality && qualityParent && qualityParent !== quality.parentElement) qualityParent.append(quality);
  if (quality) {
    refreshStreamProfiles();
    streamingSettingsMode(quality, active);
    if (qualityField('virtual')) qualityField('virtual').disabled = runtime.session === 'game' || active;
    if (qualityField('display')) qualityField('display').disabled = pending;
    for(const id of ['keyboard','gamepad','move','reset-view','fullscreen','audio','zoom-in','zoom-out','show-stats']) {
      const el = qualityField(id); if (el) el.disabled = !active || pending;
    }
    if (qualityField('edit-pad')) qualityField('edit-pad').disabled = !available || pending;
    for(const id of ['paste-device','copy-device']) {
      const el = qualityField(id); if (el) el.disabled = !streamCommandAvailable(id);
    }
    for (const id of ['keyboard','gamepad','edit-pad','move','apply-quality','apply-display','scale-settings']) {
      const el = qualityField(id); if (el) el.disabled = pending;
    }
    if (qualityField('apply-quality')) qualityField('apply-quality').hidden = !active;
    if (qualityField('apply-display')) qualityField('apply-display').hidden = !active;
    updateLayoutAction();
    if (qualityField('show-stats')) qualityField('show-stats').setAttribute('aria-pressed', String(!!stream?.statsVisible));
    if (qualityField('retry-video')) {
      qualityField('retry-video').hidden = !active || (!pending && streamingStatus === 'Streaming');
      qualityField('retry-video').disabled = !!stream?.switching || !stream?.lease;
    }
    if (qualityField('settings-status')) {
      qualityField('settings-status').textContent = !active ? (description==='Ready to stream.'?'':description) : pending ? '' :
        [stream?.captureNotice, stream?.inputNotice, streamingStatus === 'Streaming' ? '' : streamingStatus].filter(Boolean).join(' ');
    }
  }
  if (qualityField('live-status')) {
    const live=qualityField('live-status');
    live.classList.toggle('stream-toast',!!stream?.inputNotice&&!pending);
    live.classList.toggle('error',!!stream?.noticeError&&!pending);
    live.textContent=pending?description:stream?.inputNotice||(active&&streamingStatus!=='Streaming'?streamingStatus:'');
    if(pending){
      live.append(node('button',{type:'button',class:'btn',onclick:()=>showConnectionLogs(stream)},'Show Logs'));
      if(stream.handoff)live.append(node('button',{type:'button',class:'btn',onclick:()=>stopStreaming()},'Cancel'));
    }
    if(!pending&&stream?.inputNotice){
      live.replaceChildren(node('span',{},stream.inputNotice));
      live.append(node('button',{type:'button',class:'btn icon-only','aria-label':'Dismiss notification',
      onclick:()=>streamNotice('')},icon('clear')));
    }
  }
  stream?.controls?.refresh();
}

async function resolveDisplayRecovery(keep = false) {
  const pc = current();
  const runtime = state();
  if (!pc || !recoveryMessages[runtime.displayRecovery] || streamingClosing || runtime.recoveryBusy) return;
  if (keep && !window.confirm('Keep the current display layout? Bazzite Companion will stop trying to restore the previous saved layout.')) return;
  const release = holdUpdate();
  runtime.recoveryBusy = true;
  runtime.recoveryGeneration = (runtime.recoveryGeneration || 0)+1;
  runtime.recoveryError = '';
  streamingStatus = '';
  updateStreaming();
  try {
    const result = await request(pc,keep ? 'streaming-keep-layout' : 'streaming-recover',keep ? {confirmed:true} : {});
    runtime.recoveryGeneration++;
    runtime.displayRecovery = result.displayRecovery || (result.recoveryPending ? 'pending' : 'clear');
    runtime.streamLayouts = null;
    if (pc.id === selected && runtime.displayRecovery === 'clear')
      streamingStatus = keep ? 'Current display layout kept.' : 'Display recovery complete.';
  } catch (error) {
    runtime.recoveryError = message(error);
  } finally {
    runtime.recoveryBusy = false;
    release();
    if (pc.id === selected) {
      showDisplayConfiguration();
      updateStreaming();
      scheduleRefresh(pc.id);
    }
  }
}

function showKeyboardState(enabled) {
  const stage = document.getElementById('streaming-stage');
  if (stage?.classList.contains('streaming-keyboard-open') !== enabled && stage) {
    stage.classList.toggle('streaming-keyboard-open',enabled);
    if(enabled)activeStream?.pad?.reset();
    stage.dispatchEvent(new Event('keyboard-visibility'));
  }
  const button = document.getElementById('streaming-keyboard');
  if (button) {
    const label = enabled ? 'Hide Keyboard' : 'Keyboard';
    button.title = label;
    button.setAttribute('aria-label',label);
    button.setAttribute('aria-pressed',String(enabled));
  }
  activeStream?.controls?.refresh();
}

function closeStreamingKeyboard() {
  return activeStream?.keyboard?.close(true) || false;
}

function stopStreaming(message = '',next=null) {
  const stream = activeStream;
  if(!next)clearTimeout((pendingStart||stream?.handoff)?.timer);
  pendingStart=next;
  activeStream = null;
  if (stream && standalone?.stream===stream) closePad();
  streamingStatus = message;
  if (stream) {
    stream.minimized = false;
    stream.pipActive = false;
    clearTimeout(stream.pipCloseTimer);
    void exitNativePip(stream);
    try { if (navigator.mediaSession) navigator.mediaSession.playbackState = 'none'; } catch {}
    try { navigator.mediaSession?.setActionHandler('enterpictureinpicture', null); } catch {}
    stream.keyboard?.viewerInput?.release();
    if (qualityField('statistics')) qualityField('statistics').hidden = true;
    lockStreamOrientation(stream,'auto');
    stream.viewport.abort();
    stream.viewer?.abort();
    exitStreamingFullscreen(document.getElementById('streaming-stage'));
    showKeyboardState(false);
    clearTimeout(stream.timer);
    clearTimeout(stream.noticeTimer);
    stream.frame?.remove();
    if (!document.getElementById('streaming-setup-quality')) {
      document.getElementById('streaming-active-quality')?.replaceChildren();
    }
    const stopping = (stream.opening || stream.lease) && (async () => {
      await stream.opening?.catch(() => {});
      if (stream.lease) return request(stream.pc,'streaming-stop',{lease:stream.lease,inputId:stream.inputId});
    })();
    if (stopping) {
      streamingClosing = stream;
      void stopping.then(result => {
        if (result) {
          const runtime = state(stream.pc.id);
          runtime.recoveryGeneration = (runtime.recoveryGeneration || 0)+1;
          runtime.displayRecovery = result.displayRecovery || (result.recoveryPending ? 'pending' : 'clear');
        }
      }).catch(() => {
        if (route === 'streaming' && stream.pc.id === selected && !streamingStatus) {
          streamingStatus = 'Could not confirm the stop. The PC will recover the display layout when the session expires.';
        }
      }).finally(() => {
        if (streamingClosing === stream) streamingClosing = null;
        scheduleRefresh(stream.pc.id);
        updateStreaming();
        updates.changed();
      });
    }
  }
  updateStreaming();
  if(stream&&qualityField('area-mode')){
    qualityField('virtual-scale').value=String(virtualScale(state().layoutPreference?.virtualScale));
    renderDisplayArea();
    window.scrollTo(0,0);
  }
  updates.changed();
}

function updateStreamingAudio() {
  activeStream?.audio.toggle();
}

function toggleStreamPad() {
  const stream = activeStream;
  if (!stream?.ready || !stream.padSend) return;
  stream.keyboard?.viewerInput?.release();
  stream.padEnabled = !stream.padEnabled;
  if(stream.padEnabled&&stream.controls?.blocking)stream.controls.collapse();
  setStreamPad(stream);
}

function setStreamPad(stream) {
  const stage=qualityField('stage');
  stage?.classList.toggle('streaming-pad-active',!!stream.padEnabled);
  document.getElementById('streaming-gamepad')?.setAttribute('aria-pressed',String(!!stream.padEnabled));
  // Hide only the surface. Aborting its lifetime sends a controller removal.
  if(stream.pad&&!stream.padLife.signal.aborted){
    stream.pad.reset();
    stream.padSurface.hidden=!stream.padEnabled;
    if(stream.padEnabled)stream.pad.reveal();
    stage.dispatchEvent(new Event('pad-layout-change'));
    return;
  }
  stream.pad=null;
  if (!stream.padEnabled){qualityField('stage')?.dispatchEvent(new Event('pad-layout-change'));return;}
  const surface = stream.padSurface = node('div',{class:'pad-overlay'});
  stage.append(surface);
  stream.padLife = new AbortController();
  requestAnimationFrame(()=>surface.closest('#streaming-stage')?.dispatchEvent(new Event('pad-layout-change')));
  stream.pad = mountVirtualPad({
    surface,
    send: stream.padSend,
    signal: stream.padLife.signal,
    overlay: true,
    pcId: stream.pc.id,
    stream,
    qam: stream.game && stream.qamAvailable,
    onQam: () => {
      if(stream!==activeStream||!stream.ready)return;
      void request(stream.pc,'streaming-qam',{lease:stream.lease,inputId:stream.inputId}).catch(error=>streamNotice(error.message));
    },
  });
}

function streamingKeyboard() {
  const stream=activeStream;
  if(!stream?.ready)return;
  if(!stream.textAvailable||!stream.inputId){
    streamNotice('Install Clipboard and use KDE Wayland or a supported Game Mode session for the native keyboard.');
    return;
  }
  stream.inputNotice='';
  const wasActive=stream.keyboard?.active;
  if(!stream.keyboard?.toggle()&&!wasActive)manualClipboard(stream,'',true,true);
  updateStreaming();
}

const qualityField = key => document.getElementById('streaming-'+key);
function qualityPreference() {
  const values = {};
  for (const id of ['size','fps','bitrate','width','height','rate','mbps']) {
    const field = qualityField(id);
    if (!field.closest('[hidden]') && !field.validity.valid) {
      field.reportValidity();
      return null;
    }
    values[id] = field.value;
  }
  return values;
}

const presetPixels = {'720p':[1280,720],'1080p':[1920,1080],'1440p':[2560,1440],'4k':[3840,2160]};

const displayAreaPrefs=()=>displayAreaPreference(activeStream?.pendingArea??activeStream?.area??state().layoutPreference?.area);
function saveDisplayArea(pc,area){
  const runtime=state(pc.id);
  runtime.layoutPreference={...runtime.layoutPreference,area};
  void putSetting('streaming-layout:'+pc.id,runtime.layoutPreference).catch(()=>streamNotice('Unable to save the display area on this device.'));
}
function applyStreamArea(stream,area){
  if(equal(stream.area,area))return;
  stream.area=area;
  qualityField('stage').dispatchEvent(new Event('streaming-area-change'));
}
function displayAreaGeometry(preference=displayAreaPrefs(),orientation=qualityField('orientation')?.value){
  const project=source=>configuredArea(source,preference,qualityField('virtual')?.value==='virtual'?orientation:'auto');
  const stage=qualityField('stage');
  // The live tracker retains the unoccluded geometry during keyboard entry.
  const saved=activeStream&&stage?.streamingArea;
  if(saved){
    const fixed=activeStream.fixedArea;
    return project(fixed&&orientation===fixed.orientation?fixed:saved);
  }
  const editing=document.activeElement?.matches('#streaming-area-custom input[type=number]');
  const {layout,visible,insets}=readStreamingViewport(editing,true);
  if(editing&&stage?.setupSource?.layout.width===layout.width)return project(stage.setupSource);
  const source={bounds:visible,layout,insets};
  if(stage&&!activeStream)stage.setupSource=source;
  return project(source);
}
function areaViewport(area,automatic=true){
  // Fixed output modes use the physical viewport only for the existing
  // Automatic orientation choice. A margin cannot flip a fixed mode.
  const {width,height}=automatic?area.usable:area.layout;
  return {width,height,screenWidth:width,screenHeight:height,dpr:devicePixelRatio||1,
    coarse:matchMedia('(pointer:coarse)').matches,touch:navigator.maxTouchPoints>0};
}
function renderDisplayArea(preference=displayAreaPrefs(),geometry=displayAreaGeometry(preference)){
  if(!qualityField('area-mode'))return;
  if(!activeStream)qualityField('stage').setupArea=geometry;
  const {bounds,usable,orientation,custom}=geometry;
  qualityField('area-mode').value=preference.mode;
  qualityField('area-custom').hidden=preference.mode!=='custom';
  qualityField('area-note').textContent={
    full:'Use the entire available viewport, including unsafe edges where the browser allows.',
    safe:'Fit the video inside the safe edges reported by your browser.',
    custom:'Exclude any edge in CSS pixels. Margins are saved separately for each orientation.'
  }[preference.mode];
  qualityField('area-orientation').dataset.orientation=orientation;
  qualityField('area-orientation').textContent=(orientation==='portrait'?'Portrait':'Landscape')+' margins (CSS px)';
  for(const [side,opposite] of [['top','bottom'],['bottom','top'],['left','right'],['right','left']]){
    const length=['top','bottom'].includes(side)?bounds.height:bounds.width;
    for(const suffix of ['', '-number']){
      const field=qualityField('area-'+side+suffix);
      field.max=String(Math.max(0,Math.floor(length)-minimumAreaEdge-custom[opposite]));
      if(field!==document.activeElement||field.type==='range')field.value=String(custom[side]);
    }
  }
  const preview=qualityField('area-preview');
  if(qualityField('area-details').open&&bounds.width&&bounds.height){
    const height=parseFloat(getComputedStyle(preview).getPropertyValue('--area-preview-height'))||112;
    preview.style.width=Math.min(288,height*bounds.width/bounds.height)+'px';
    preview.style.aspectRatio=bounds.width+' / '+bounds.height;
    const picture=preview.firstElementChild;
    picture.style.inset=[(usable.top-bounds.top)/bounds.height,(bounds.right-usable.right)/bounds.width,
      (bounds.bottom-usable.bottom)/bounds.height,(usable.left-bounds.left)/bounds.width].map(value=>100*value+'%').join(' ');
  }
  qualityField('area-size').textContent=Math.round(usable.width)+' × '+Math.round(usable.height)+' CSS px';
  const applied=activeStream?.display?.virtual?activeStream.display.mode:'';
  const dimensions=virtualPreview(geometry);
  const scale=Number(qualityField('virtual-scale').value);
  const hz=Number(qualityField('virtual-refresh').value);
  const area=qualityField('area-mode').selectedOptions[0].textContent.replace(' (Recommended)','');
  qualityField('settings-summary').textContent=qualityField('virtual').value==='virtual'?
    dimensions.join(' × ')+' · '+hz+' Hz · '+scale+'%\n'+area+' · '+qualityField('orientation').selectedOptions[0].textContent:area;
  previewLayout({pixels:dimensions,scale:scale/100,hz});
  const logical=(pixels,factor)=>pixels.map(side=>Math.round(side/factor)).join(' × ');
  qualityField('virtual-scale-value').textContent=scale+'%';
  qualityField('virtual-resolution').textContent=(qualityField('virtual-size').value==='auto'?'Estimated display resolution · ':'Requested display · ')+
    dimensions.join(' × ')+' · '+hz+' Hz'+(applied?' · Active '+applied.replace('x',' × ').replace('@',' at ')+' Hz':'');
  const actual=activeStream?.options?.virtualDisplay&&activeStream.virtualSize;
  const activeScale=activeStream?.display?.scale||virtualScale(activeStream?.options?.virtualScale)/100;
  qualityField('logical-resolution').textContent='Estimated logical desktop · '+logical(dimensions,scale/100)+
    (actual?' · Active '+logical(actual,activeScale)+' at '+Math.round(activeScale*100)+'%':'');
}
function selectDisplayArea(side,value,commit=true){
  const pc=current();
  if(!pc)return;
  const preference=displayAreaPrefs();
  const geometry=displayAreaGeometry(preference);
  preference.mode=qualityField('area-mode').value;
  if(side==='reset')preference[geometry.orientation]=displayAreaPreference()[geometry.orientation];
  else if(side)preference[geometry.orientation]=customMargins(geometry.bounds,{...geometry.custom,[side]:value},side);
  if(commit){
    if(activeStream)activeStream.pendingArea=preference;
    else saveDisplayArea(pc,preference);
  }
  renderDisplayArea(preference);
}

function virtualPreview(geometry=displayAreaGeometry()){
  const size=qualityField('virtual-size').value;
  const dimensions=size==='custom'?[Number(qualityField('virtual-width').value),Number(qualityField('virtual-height').value)]:presetPixels[size]||[1920,1080];
  return virtualDisplayDimensions(areaViewport(geometry,size==='auto'),dimensions,qualityField('orientation').value,size==='auto');
}
function selectedDisplaySize(){
  if(qualityField('virtual').value==='virtual')return virtualPreview();
  const id=qualityField('display').value;
  const list=state().captureDisplays||[];
  const output=list.find(display=>display.id===id)||list.find(display=>display.primary)||list[0];
  const match=output?.mode?.match(/^(\d+)x(\d+)/);
  if(!match)return null;
  const dimensions=match.slice(1).map(Number);
  return ['left','right'].includes(output.orientation)?dimensions.reverse():dimensions;
}
function streamingQuality(values = qualityPreference()) {
  if (!values) return null;
  let resolution = values.size;
  if (resolution === 'custom') resolution = values.width+'x'+values.height;
  if (resolution === 'auto') {
    // Limit automatic sizing to a useful preset. Never change host rendering.
    const {width,height,dpr} = streamingViewport(qualityField('virtual').value==='virtual');
    const edge = Math.max(width,height)*Math.min(dpr,window.devicePixelRatio || 1,2);
    resolution = edge <= 1280 ? '720p' : edge <= 1920 ? '1080p' : edge <= 2560 ? '1440p' : '4k';
  }
  const fps = Number(values.fps==='custom'?values.rate:values.fps);
  let [width,height] = resolution==='display'?(selectedDisplaySize()||[1920,1080]):presetPixels[resolution] || [Number(values.width),Number(values.height)];
  if(resolution==='display'&&height>2160){width=2*Math.floor(width*2160/height/2);height=2160;}
  const automatic = Math.round(width*height*fps*.09/1000);
  const bitrate = values.bitrate==='auto' ? Math.min(automatic,800000) :
    values.bitrate==='custom' ? Math.round(Number(values.mbps)*1000) : Number(values.bitrate);
  const cols=Math.ceil(width/16), rows=Math.ceil(height/16);
  const error = qualityField('quality-error');
  error.textContent = resolution==='display'&&!selectedDisplaySize()?'The capture display did not report a mode. Choose a stream resolution.':Math.min(width,height)<128?'Choose a stream resolution with both sides at least 128 pixels.':cols*rows>139264 || Math.max(cols,rows)**2>8*139264 ||
    cols*rows*fps>16711680 || fps>90000 ? 'Reduce the resolution or frame rate.' :
    height>2160 ? 'The current viewer supports stream heights up to 2160 pixels.' :
    bitrate>800000 ? 'The video format allows up to 800 Mbps.' : '';
  error.hidden = !error.textContent;
  return error.hidden ? {resolution,fps,bitrate} : null;
}

function showStreamingQuality(quality) {
  if (!quality) return;
  for (const id of ['size','fps','bitrate','width','height','rate','mbps']) {
    const field=qualityField(id), value=quality[id] ?? (id==='size' ? quality.resolution : undefined);
    if (value==null) continue;
    if (!field.options || [...field.options].some(option=>option.value===String(value))) field.value = String(value);
    if (field.options) field.parentElement.nextElementSibling.hidden = field.value!=='custom';
  }
}

// Decoder hints are advisory. The negotiated codec and live statistics are authoritative.
async function checkDecoder({resolution,fps,bitrate}) {
  const note = qualityField('decoder-note');
  note.hidden = true;
  const check = note.check = Symbol();
  if (!navigator.mediaCapabilities?.decodingInfo) return;
  if(resolution==='display')return;
  const [width,height] = presetPixels[resolution] || resolution.split('x').map(Number);
  try {
    const codecs = new Set(globalThis.RTCRtpReceiver?.getCapabilities?.('video')?.codecs
      ?.map(codec=>codec.mimeType).filter(name=>/^video\/(?:H264|H265|VP9|AV1)$/i.test(name)));
    if (!codecs.size) return;
    for (const contentType of codecs) {
      const result = await navigator.mediaCapabilities.decodingInfo({type:'webrtc',
        video:{contentType,width,height,framerate:fps,bitrate:bitrate*1000}});
      if (check !== note.check || !note.isConnected || (result.supported && result.smooth)) return;
    }
    note.textContent = 'This device may struggle to play these settings. Try a lower resolution or frame rate.';
    note.hidden = false;
  } catch { /* Some browsers expose only file decoding estimates. */ }
}

function rememberStreamingQuality() {
  const pc = current(), quality = qualityPreference();
  const request = streamingQuality(quality);
  if (!pc || !request) return;
  void checkDecoder(request);
  const game=state(pc.id).session==='game';
  state(pc.id)[game?'gameQuality':'qualityPreference']=quality;
  void putSetting((game?'streaming-game-quality:':'streaming-quality:')+pc.id,quality).catch(() => {});
}

function syncPresentationMeter(stream){
  const output=qualityField('diagnostic-values');
  const visible=stream.statsVisible||(output&&!output.closest('[hidden]'));
  const video=visible&&!stream.minimized&&!document.hidden&&streamVideoElement(stream);
  if((stream.meter?.video||null)===(video||null))return;
  stream.meter?.stop();
  stream.meter=video?presentationMeter(video):null;
}

function videoReport(stream,row,previous,codec,rtt){
  const metrics=videoDiagnostics(previous,row);
  const cadence=stream.meter?.sample(performance.now());
  const shown=Number.isFinite(cadence?.presented)?cadence.presented:metrics.rendered;
  const n=(value,digits=1)=>Number.isFinite(value)?value.toFixed(digits):'—';
  const format=({resolution,width,height,fps,bitrate})=>
    (resolution|| (width&&height?width+'×'+height:'—'))+' · '+n(fps,0)+' FPS · '+n(bitrate/1000)+' Mbps';
  return [
    [stream.display?.label,stream.display?.mode,codec,row.decoderImplementation].filter(Boolean).join(' · '),
    'Requested '+format(stream.options),
    'Negotiated '+(stream.negotiated?format(stream.negotiated):'—'),
    (row.frameWidth&&row.frameHeight?row.frameWidth+'×'+row.frameHeight+' · ':'')+n(metrics.bitrate)+' Mbps received',
    'FPS received '+n(metrics.received)+' · decoded '+n(metrics.decoded)+' · presented '+n(shown),
    'Frame ms avg '+n(cadence?.mean)+' · P95 '+n(cadence?.p95)+' · media P95 '+n(cadence?.mediaP95),
    cadence?.missed?'Missed callbacks '+cadence.missed:'',
    'Buffer '+n(metrics.buffer)+' ms · decode '+n(metrics.decode,2)+' ms',
    'Freezes '+n(row.freezeCount,0)+' · dropped frames '+n(row.framesDropped,0),
    n(Number.isFinite(rtt)?rtt*1000:NaN,0)+' ms RTT · '+n(metrics.loss)+'% packet loss'
  ].filter(Boolean).join('\n');
}

async function measureStream(stream) {
  const frame = stream.frame;
  syncPresentationMeter(stream);
  const peer = frame?.contentWindow?.bcmStreamingPeer;
  if (!stream.options || stream.measuring || stream.switching) return;
  const display=(row={},previous,codec,rtt)=>{
    const output=qualityField('diagnostic-values');
    if(!stream.meter||!output?.isConnected||stream!==activeStream||stream.frame!==frame||stream.switching)return;
    const report=videoReport(stream,row,previous,codec,rtt);
    if(output.textContent!==report)output.textContent=report;
    const statsView=qualityField('statistics');
    if(!statsView.hidden&&statsView.textContent!==report)statsView.textContent=report;
  };
  if(!peer?.getStats)return display();
  stream.measuring=true;
  try {
    const stats = await peer.getStats();
    if (stream !== activeStream || stream.switching || frame !== stream.frame) return;
    if (frame.contentWindow?.bcmStreamingPeer!==peer) return;
    let rtt,inbound;
    stats.forEach(row=>{
      if (row.type==='candidate-pair' && row.state==='succeeded' && row.nominated) rtt=row.currentRoundTripTime;
      if(row.type==='inbound-rtp'&&(row.kind||row.mediaType)==='video'&&
         (!inbound||(row.bytesReceived||0)>(inbound.bytesReceived||0)))inbound=row;
    });
    if(!inbound)return display({},null,null,rtt);
    const row=inbound;
    const previous=stream.received&&stream.received.id===row.id&&stream.received.ssrc===row.ssrc?stream.received:null;
    stream.received = row;
    const warning=qualityField('poor');
    const poor=connectionQuality(stream.network,previous,row,rtt);
    const waiting=previous&&row.bytesReceived>previous.bytesReceived&&Number.isFinite(row.framesDecoded)&&
      row.framesDecoded===previous.framesDecoded;
    stream.decoderStall=waiting?(stream.decoderStall||Date.now()):0;
    const stalled=stream.decoderStall&&Date.now()-stream.decoderStall>10000;
    if(warning){warning.hidden=!poor&&!stalled&&!stream.transportInterrupted;
      warning.dataset.severity=stalled||stream.network.severe||stream.transportInterrupted?'red':'amber';
      warning.textContent=stalled||stream.transportInterrupted?'Video interrupted':'Poor connection';
    }
    if(stalled&&Date.now()-stream.decoderStall>20000)recoverStreaming(stream,'The decoder stopped receiving playable frames.');
    display(row,previous,stats.get?.(row.codecId)?.mimeType,rtt);
  } catch { display(); }
  finally {stream.measuring=false;}
}

function virtualVideoProof(stream,video){
  if(!stream.options.virtualDisplay||!waitForLayout(stream.options)||stream.exclusive||!video||video.readyState<2||video.paused)return null;
  if(video.videoWidth!==stream.negotiated?.width||video.videoHeight!==stream.negotiated?.height)return null;
  const frames=video.getVideoPlaybackQuality?.().totalVideoFrames||video.webkitDecodedFrameCount||(video.currentTime>0?2:0);
  return frames>1?[stream.inputId,video.videoWidth,video.videoHeight]:null;
}

async function keepStreaming(stream) {
  if (stream !== activeStream || stream.switching || !stream.frame || !stream.lease) return;
  const generation=stream.viewer?.signal||stream.frame;
  if(stream.refreshing===generation)return;
  if (document.visibilityState === 'hidden' && !stream.pipActive && !stream.minimized) return;
  const inputId=stream.inputId;
  stream.refreshing = generation;
  const lease = stream.lease;
  try {
    const source = stream.frame.contentDocument?.querySelector('video');
    const videoProof=virtualVideoProof(stream,source);
    const result = await request(stream.pc,'streaming-refresh',{lease,inputId,...(videoProof ? {video:videoProof} : {})},fetch,stream.viewer?.signal);
    if (stream !== activeStream || lease !== stream.lease || inputId!==stream.inputId || generation!==(stream.viewer?.signal||stream.frame) || stream.switching) return;
    stream.lastHeartbeat = Date.now();
    stream.heartbeatFailures=0;
    if (result.active===false && stream.ready) {
      recoverStreaming(stream,'The video session ended.');
      return;
    }
    if (result.exclusive) stream.exclusive = true;
    delete qualityField('poor').dataset.severity;
    if (result.realign) {
      stream.ready = true;
      return void changeStreaming('align');
    }
    if (result.cursor && result.cursor !== stream.displayCursor) void loadCaptureDisplays(stream.pc);
    const video = stream.frame.contentDocument?.querySelector('video');
    const correctGeometry=!stream.options.virtualDisplay||!stream.negotiated||
      video?.videoWidth===stream.negotiated.width&&video?.videoHeight===stream.negotiated.height;
    const playback = result.active&&correctGeometry ? playbackState(video,stream.probe,stream.game) : 'waiting';
    if (stream.options.virtualDisplay && waitForLayout(stream.options) && !stream.exclusive) {
      if (Date.now() > stream.playbackDeadline) return stopStreaming('The viewer could not confirm the virtual screen.');
      streamingStatus = 'Checking virtual display video…';
    } else if (playback === 'playing') {
      if(stream.options.virtualDisplay&&stream.exclusive&&stream.frame.inert&&!stream.minimized&&!standalone)stream.frame.inert=false;
      if(!stream.started){
        stream.started=true;
        if(stream.controls.mode==='collapsed')stream.controls.reveal();
      }
      clearTimeout(stream.handoff?.timer);
      stream.handoff=null;
      stream.ready = true;
      stream.pendingGeometryRollback=null;
      if(stream.options.virtualDisplay)saveVirtualScale(stream.pc,virtualScale(stream.options.virtualScale));
      if(stream.rollbackNotice){streamNotice(stream.rollbackNotice);stream.rollbackNotice='';}
      applyViewerModes(stream);
      stream.playbackDeadline = Date.now()+30_000;
      streamingStatus = result.missingFramebuffer?'Game Mode capture reported missing framebuffer. Open the Steam menu or retry.':'Streaming';
      if(Date.now()-(stream.recoveredAt||0)>30000)stream.recoveryAttempts=0;
    } else if (result.missingFramebuffer) {
      streamingStatus = 'Game Mode capture lost the display image. Open the Steam menu or restart the stream.';
      if (Date.now() > stream.playbackDeadline) {
        stopStreaming(streamingStatus);
        return;
      }
    } else if (correctGeometry && stream.ready && video?.readyState>=2 && !video.paused && !video.ended &&
               !video.srcObject?.getVideoTracks?.().some(track=>track.muted || track.readyState==='ended')) {
      // A static image is not evidence that a connected peer stopped sending.
      stream.playbackDeadline = Date.now()+30_000;
      streamingStatus = 'Streaming';
    } else if (Date.now() > stream.playbackDeadline) {
      recoverStreaming(stream,correctGeometry?'Video playback did not resume.':'The captured video did not match the requested display geometry.');
      return;
    } else streamingStatus = !result.active?'Waiting for the PC to start capture…':
      !correctGeometry?'Waiting for the requested display size…':'Waiting for video…';
    updateStreaming();
    if (stream.ready) stream.resizeVirtual?.();
    if(stream.switching)return;
    stream.timer = setTimeout(() => keepStreaming(stream),
      stream.ready && (!stream.options.virtualDisplay || stream.exclusive || !waitForLayout(stream.options)) ? 8500 : 1500);
  } catch (error) {
    if (stream !== activeStream || lease !== stream.lease || inputId!==stream.inputId || generation!==(stream.viewer?.signal||stream.frame) || stream.switching) return;
    if(document.hidden&&stream.backgrounded)return;
    if ((error.status && error.status < 500) || Date.now()-stream.lastHeartbeat >= 45_000) {
      void streamFailure(stream,'The stream ended or the PC became unreachable. Start Streaming to reconnect.');
    } else {
      streamingStatus = 'Reconnecting to the PC…';
      qualityField('poor').hidden=false;qualityField('poor').dataset.severity='red';
      updateStreaming();
      stream.timer = setTimeout(() => keepStreaming(stream),Math.min(8000,2500*2**Math.min(2,stream.heartbeatFailures||0)));
      stream.heartbeatFailures=(stream.heartbeatFailures||0)+1;
    }
  } finally {
    if(stream.refreshing===generation)stream.refreshing = null;
  }
}

function saveStreamUI(value){
  const pc=current();if(!pc)return;
  state().streamUI=streamingPreferences(value);
  void putSetting('streaming-ui:'+pc.id,state().streamUI).catch(()=>streamNotice('Unable to save streaming controls on this device.'));
  activeStream?.controls?.update(state().streamUI);
  if(!qualityField('cursor'))return;
  qualityField('cursor').value=state().streamUI.cursor;
  qualityField('long-press').value=state().streamUI.hold;
  qualityField('default-interface').value=state().streamUI.defaultInterface;
  qualityField('mouse-mode').value=['follow','relative','localCursor'].includes(state().streamUI.mouseMode)?state().streamUI.mouseMode:'follow';
  qualityField('touch-mode').value=['mouseRelative','directPointer','pointAndDrag','localCursor'].includes(state().streamUI.touchMode)?state().streamUI.touchMode:'mouseRelative';
  qualityField('pointer-offset').value=state().streamUI.pointerOffset;
  streamingInputNotes(qualityField('settings-content'));
  applyViewerModes(activeStream);
  document.getElementById('streaming-stage')?.dispatchEvent(new Event('cursor-preference'));
}
function applyViewerModes(stream){
  const app=stream?.frame?.contentWindow?.app;
  const prefs=stream&&streamingPreferences(state(stream.pc.id).streamUI);
  if(!prefs||!app?.setInputConfig||!app.getInputConfig)return;
  const current=app.getInputConfig();
  if(current.mouseMode!==prefs.mouseMode||current.touchMode!==prefs.touchMode){
    stream.keyboard?.viewerInput?.release();
    app.setInputConfig({mouseMode:prefs.mouseMode,touchMode:prefs.touchMode});
  }
}
function editStreamFloating(kind){
  editFloatingPreferences(activeStream?qualityField('stage'):document.body,kind,state().streamUI,saveStreamUI,icon);
}
function showStreamSection(section){
  selectStreamSection(qualityField('settings-content'),section);
}
function streamNotice(text,error=false){
  const stream=activeStream;
  if(!stream||stream.minimized||document.querySelector('dialog[open]')){show(text,error);return;}
  clearTimeout(stream.noticeTimer);
  stream.noticeError=error;stream.inputNotice=text;updateStreaming();
  stream.noticeTimer=setTimeout(()=>{
    if(activeStream===stream&&stream.inputNotice===text){stream.inputNotice='';updateStreaming();}
  },error?8000:5000);
}
function streamCommandAvailable(id){
  const stream=activeStream;
  if(['settings','menu','minimize','disconnect'].includes(id))return !!stream;
  if(!stream?.ready||stream.switching||stream.transportInterrupted)return false;
  if(commands[id]?.group)return commands[id].items.some(item=>streamCommandAvailable(item));
  if(['paste-device','copy-device'].includes(id))return clipboardAvailable(stream.pc,state(stream.pc.id));
  if(id==='keyboard')return stream.textAvailable===true;
  if(id==='file-transfer')return permittedSection(id,stream.pc,state(stream.pc.id),false);
  if(id==='app-launcher')return stream.pc.scopes.includes('automation');
  if(id==='favorite-actions')return stream.pc.scopes.includes('control');
  if(id==='audio-output')return audioControlsAvailable(stream.pc,state(stream.pc.id));
  if(id==='gamepad')return !!stream.padSend;
  if(commands[id]?.key||commands[id]?.modifier)return !!stream.keyboard?.viewerInput?.ready();
  return true;
}
function streamCommandActive(id){
  const stream=activeStream;
  if(commands[id]?.group)return commands[id].items.some(item=>Boolean(streamCommandActive(item)));
  if(commands[id]?.modifier)return stream?.keyboard?.viewerInput?.states.get(commands[id].modifier);
  if(id==='gamepad')return !!stream?.padEnabled;
  if(id==='keyboard')return !!stream?.keyboard?.active;
  if(id==='move')return !!stream?.pan?.active;
  if(id==='audio')return stream?.audio?.enabled===false;
  if(id==='stats')return !!stream?.statsVisible;
  if(id==='reset-view')return !!(stream?.pan?.active||stream?.pan?.modified);
  return false;
}
function manualClipboard(stream,text,send,typing=false,inputPage){
  stream.keyboard?.viewerInput?.release();stream.pad?.reset();
  const heading=typing?'Type on PC':send?'Paste from Device':'Copy to Device';
  const box=node('textarea',{rows:5,'aria-label':typing?'Text to enter':send?'Paste device text':'PC clipboard text',value:text||'',readonly:!send});
  const result=node('p',{class:'small',role:'status'});
  const stage=inputPage||qualityField('stage');
  const modal=node('dialog',{class:'card preferences streaming-clipboard-dialog','aria-label':heading},node('h2',{},heading),box,result);
  if(send)modal.append(node('button',{class:'btn primary',onclick:async event=>{
    const button=event.currentTarget;button.disabled=true;
    try{
      if(!box.value)throw Error('Enter text to send.');
      if(inputPage&&(stream!==remoteInputSession||stream.state!=='Connected'||!inputPage.isConnected))throw Error('Reconnect Remote Input to paste text.');
      if(typing)await request(stream.pc,'streaming-text',{lease:stream.lease,inputId:stream.inputId,edits:[{text:box.value}]});
      else await handlers.clipboard(stream.pc,'insert-plain',box.value);
      (inputPage?show:streamNotice)('Text sent to the focused PC field.');modal.close();
    }catch(error){result.textContent=error.message;button.disabled=false;}
  }},typing?'Send text':'Paste on PC'));
  modal.append(node('button',{class:'btn',onclick:()=>modal.close()},'Close'));
  const cleanup=()=>{
    box.value='';modal.remove();
    if(!inputPage){delete stage.dataset.manualKeyboard;stage.dispatchEvent(new Event('keyboard-visibility'));}
    stream.viewport?.signal.removeEventListener('abort',cleanup);
  };
  modal.addEventListener('close',cleanup,{once:true});
  stream.viewport?.signal.addEventListener('abort',cleanup,{once:true});
  stage.append(modal);
  if(send&&!inputPage){stage.dataset.manualKeyboard='';stage.dispatchEvent(new Event('keyboard-visibility'));}
  bcmCompanion.showDialog(modal);
}

async function crossClipboard(id,inputPage){
  const stream=inputPage?remoteInputSession:activeStream;
  const notice=inputPage?show:streamNotice;
  const available=inputPage?stream?.state==='Connected'&&clipboardAvailable(stream.pc,state(stream.pc.id)):streamCommandAvailable(id);
  if(!available){notice('Clipboard permission and the PC Clipboard feature are required.');return false;}
  if(stream.clipboardBusy)return false;
  const inputId=stream.inputId, socket=stream.socket;
  const currentViewer=()=>inputPage?inputPage.isConnected&&stream===remoteInputSession&&stream.socket===socket&&stream.state==='Connected':
    stream===activeStream&&stream.inputId===inputId&&stream.ready&&!stream.switching;
  const manual=(text,send)=>manualClipboard(stream,text,send,false,inputPage);
  stream.clipboardBusy=true;
  try{
    if(id==='paste-device'){
      let text;
      try{text=await readPhoneClipboard();}
      catch{if(currentViewer())manual('',true);return false;}
      if(!currentViewer())return false;
      if(!text){notice('The device clipboard has no supported text.');return false;}
      await stream.keyboard?.flush();
      if(!currentViewer())return false;
      await handlers.clipboard(stream.pc,'insert-plain',text);
      if(!currentViewer())return false;
      notice('Text sent to the focused PC field.');
      return true;
    }
    const pending=Promise.resolve(stream.keyboard?.flush()).then(()=>{
      if(!currentViewer())throw Error(inputPage?'The input session changed. Try again.':'The streaming session changed. Try again.');
      return handlers.clipboard(stream.pc,'copy-selection-read');
    }).then(result=>{
      if(!currentViewer()||typeof result.text!=='string')throw Error('PC clipboard is unavailable.');
      if(!result.text)throw Error('No supported text was copied.');
      return result.text;
    });
    // Safari requires clipboard.write to begin inside the user's gesture,
    // before waiting for the host's confirmed new clipboard offer.
    try{
      if(navigator.clipboard?.write&&typeof ClipboardItem==='function'){
        await navigator.clipboard.write([new ClipboardItem({'text/plain':pending.then(text=>new Blob([text],{type:'text/plain'}))})]);
      }else if(navigator.clipboard?.writeText)await navigator.clipboard.writeText(await pending);
      else throw Error('Clipboard access unavailable.');
      if(!currentViewer())return false;
      notice('PC selection copied to this device.');
      return true;
    }catch{
      const text=await pending;
      if(currentViewer())manual(text,false);
      return false;
    }
  }catch(error){if(currentViewer())notice(error.message);return false;}
  finally{stream.clipboardBusy=false;}
}

function streamCommand(id,hold=false){
  const stream=activeStream,command=commands[id];
  if(!stream||!streamCommandAvailable(id))return;
  if(command?.modifier){stream.keyboard.viewerInput.toggle(command.modifier,hold);return;}
  if(command?.key){
    const clipboard=['copy','cut','paste','paste-pc'].includes(id)||!!command.mods?.length;
    const keyboard=stream.keyboard;
    const send=()=>stream===activeStream&&stream.ready&&!stream.switching&&stream.keyboard===keyboard&&keyboard.viewerInput.combination(
      command.key,command.key==='Space'?' ':command.key,command.mods||[],clipboard);
    if(keyboard.active){
      keyboard.boundary();
      return Promise.resolve(keyboard.flush()).then(send);
    }
    return send();
  }
  switch(id){
    case 'keyboard':streamingKeyboard();break;
    case 'favorite-actions':actionSearch(current,state,handlers,true);break;
    case 'file-transfer':case 'app-launcher':case 'audio-output':void quickPicker(stream.pc,state(stream.pc.id),handlers,id,command.label);break;
    case 'gamepad':toggleStreamPad();break;
    case 'move':stream.pan.toggle();break;
    case 'zoom-in':stream.pan.zoomIn();break;
    case 'zoom-out':stream.pan.zoomOut();break;
    case 'reset-view':stream.pan.center();break;
    case 'fullscreen':streamingFullscreen();break;
    case 'audio':updateStreamingAudio();break;
    case 'stats':stream.statsVisible=!stream.statsVisible;qualityField('statistics').hidden=!stream.statsVisible;qualityField('show-stats').setAttribute('aria-pressed',String(stream.statsVisible));void measureStream(stream);break;
    case 'paste-device':case 'copy-device':return crossClipboard(id);
    case 'minimize':minimizeStreaming({preferNativePip: true});break;
    case 'disconnect':stopStreaming();break;
  }
}

function streamVideoElement(stream) {
  try {
    return stream?.frame?.contentDocument?.querySelector('video') || null;
  } catch {
    return null;
  }
}

function pipMirrorElement() {
  return document.getElementById('streaming-pip-video');
}

// A replacement viewer has a new lifetime, even when it keeps the same lease
// and the top-level mirror. Keep credentials out of both documents.
const pipBindings = new WeakMap();
const primedVideos = new WeakSet();

function bindPipLifecycle(stream, video, signal) {
  if (!video || signal.aborted || pipBindings.get(video) === signal) return;
  pipBindings.set(video, signal);
  const onEnter = () => {
    if (stream !== activeStream || stream.pipVideo === video) return;
    clearTimeout(stream.pipCloseTimer);
    stream.pipVideo = video;
    stream.pipActive = true;
    if (!stream.refreshing) {
      clearTimeout(stream.timer);
      void keepStreaming(stream);
    }
  };
  const onLeave = () => {
    if (stream !== activeStream || stream.pipVideo !== video) return;
    stream.pipVideo = null;
    stream.pipActive = false;
    if (document.visibilityState === 'visible') {
      updateStreaming();
      return;
    }
    // Wait briefly so "Return to tab" (which fires leavepictureinpicture just
    // before visibilitychange -> visible) is never mistaken for explicit close.
    clearTimeout(stream.pipCloseTimer);
    stream.pipCloseTimer = setTimeout(() => {
      if (stream === activeStream && !stream.pipActive &&
          document.visibilityState === 'hidden') {
        stopStreaming();
      }
    }, 450);
  };
  video.addEventListener('enterpictureinpicture', onEnter, {signal});
  video.addEventListener('leavepictureinpicture', onLeave, {signal});
  video.addEventListener('webkitpresentationmodechanged', () => {
    if (video.webkitPresentationMode === 'picture-in-picture') onEnter();
    else if (stream.pipActive) onLeave();
  }, {signal});
  if (video === pipMirrorElement()) {
    video.addEventListener('playing', () => {
      if (video.srcObject) video.dataset.ready = '1';
    }, {signal});
    signal.addEventListener('abort', () => {
      releaseMirror(video);
      pipBindings.delete(video);
    }, {once:true});
  }
}

function primeWebkitPipVideo(video) {
  // Workaround for WebKit Bug 262479 (Safari 17+/iOS PiP failing or opening blank
  // when video.srcObject is a live WebRTC MediaStream): toggling video.controls
  // forces WebKit to initialize its native AVKit presentation controller.
  try {
    if (video && typeof video.webkitSetPresentationMode === 'function' && !video.controls) {
      video.controls = true;
      video.controls = false;
    }
  } catch {}
}

function appleStandalone(){
  return navigator.standalone===true || (matchMedia('(display-mode: standalone)').matches &&
    (/iPad|iPhone|iPod/.test(navigator.userAgent)||(navigator.platform==='MacIntel'&&navigator.maxTouchPoints>1)));
}

function releaseMirror(video){
  if(video?.srcObject){
    video.pause();
    video.srcObject=null;
  }
  if(video)delete video.dataset.ready;
}

function syncPipMirror(stream) {
  if (!stream || stream !== activeStream) return;
  const iframeVideo = streamVideoElement(stream);
  const signal = stream.viewer?.signal;
  if (!iframeVideo || !signal || signal.aborted) return;
  // Apple Home Screen already uses the in-app player. Only attach its
  // second video sink while minimized. The iframe owns the live track.
  const standalonePlayer=appleStandalone();
  const mirror=pipMirrorElement();
  if(mirror&&mirror.hidden!==(standalonePlayer&&(!stream.minimized||stream.miniHidden)))
    mirror.hidden=standalonePlayer&&(!stream.minimized||stream.miniHidden);
  if(!primedVideos.has(iframeVideo)&&iframeVideo.srcObject){
    iframeVideo.playsInline=true;
    iframeVideo.setAttribute('webkit-playsinline','');
    primedVideos.add(iframeVideo);
    if(!standalonePlayer){
      iframeVideo.disablePictureInPicture=false;
      if('autoPictureInPicture' in iframeVideo)iframeVideo.autoPictureInPicture=true;
      primeWebkitPipVideo(iframeVideo);
      bindPipLifecycle(stream,iframeVideo,signal);
    }
  }
  if(standalonePlayer&&(!stream.minimized||stream.miniHidden))return;
  const srcStream = iframeVideo.srcObject;
  const tracks = srcStream?.getVideoTracks?.() || [];
  if (mirror && tracks.length && typeof MediaStream === 'function') {
    bindPipLifecycle(stream, mirror, signal);
    const currentTrack = mirror.srcObject?.getVideoTracks?.()?.[0];
    if (currentTrack !== tracks[0]) {
      delete mirror.dataset.ready;
      const hasWebkitPip = typeof mirror.webkitSetPresentationMode === 'function';
      if (hasWebkitPip) mirror.controls = true;
      try { mirror.srcObject = new MediaStream(tracks); }
      catch { mirror.srcObject = null; }
      finally { if (hasWebkitPip) mirror.controls = false; }
      mirror.muted = true;
      mirror.playsInline = true;
      mirror.setAttribute('webkit-playsinline', '');
      mirror.disablePictureInPicture = false;
      if ('autoPictureInPicture' in mirror) mirror.autoPictureInPicture = true;
    }
    if (mirror.srcObject && mirror.paused) void mirror.play().catch(() => {});
  }
  if(standalonePlayer)return;
  try {
    if (navigator.mediaSession && !stream.mediaSessionBound) {
      stream.mediaSessionBound = true;
      // Never set mediaSession.metadata or playbackState='playing': on iOS that
      // spawns an audio-only Dynamic Island capsule with -10s/+10s controls.
      for (const action of ['seekbackward', 'seekforward', 'seekto', 'previoustrack', 'nexttrack', 'pause', 'play', 'stop']) {
        try { navigator.mediaSession.setActionHandler(action, null); } catch {}
      }
      navigator.mediaSession.setActionHandler('enterpictureinpicture', () => {
        if (stream === activeStream && stream.ready) void enterNativePip(stream);
      });
    }
  } catch {}
}

function requestWebkitPip(video, signal) {
  if (video.webkitPresentationMode === 'picture-in-picture') return true;
  return new Promise(resolve => {
    const finish = ok => {
      clearTimeout(timer);
      video.removeEventListener('webkitpresentationmodechanged', onChange);
      signal.removeEventListener('abort', cancel);
      resolve(ok);
    };
    const cancel = () => finish(false);
    const onChange = () => finish(video.webkitPresentationMode === 'picture-in-picture');
    const timer = setTimeout(onChange, 350);
    signal.addEventListener('abort', cancel, {once:true});
    video.addEventListener('webkitpresentationmodechanged', onChange);
    try {
      primeWebkitPipVideo(video);
      video.webkitSetPresentationMode('picture-in-picture');
      if (video.webkitPresentationMode === 'picture-in-picture') finish(true);
    } catch { finish(false); }
  });
}

async function requestNativePip(stream, signal) {
  const iframe = streamVideoElement(stream), mirror = pipMirrorElement();
  for (const video of stream.minimized ? [mirror,iframe] : [iframe,mirror]) {
    if (signal.aborted || stream !== activeStream || stream.switching) return false;
    if (stream.pipActive) return true;
    if (!video || video.readyState < 2 || !video.videoWidth) continue;
    const doc = video.ownerDocument;
    try {
      let entered = false;
      if (video.webkitSupportsPresentationMode?.('picture-in-picture'))
        entered = await requestWebkitPip(video,signal);
      if (!entered && !signal.aborted && !stream.pipActive &&
          video.requestPictureInPicture && doc.pictureInPictureEnabled !== false) {
        if (doc.pictureInPictureElement !== video) await video.requestPictureInPicture();
        entered = true;
      }
      if (signal.aborted || stream !== activeStream || stream.switching) return false;
      if (entered) {
        stream.pipVideo = video;
        stream.pipActive = true;
        return true;
      }
    } catch { /* Try the other video before using the in-app player. */ }
  }
  return stream.pipActive;
}

function enterNativePip(stream) {
  if (stream !== activeStream || !stream.ready || stream.switching ||
      appleStandalone()) return Promise.resolve(false);
  if (stream.pipActive) return Promise.resolve(true);
  if (stream.pipRequest) return stream.pipRequest;
  syncPipMirror(stream);
  // Start synchronously inside a tap. Media Session and visibility events can
  // arrive during that same transition and must share its result.
  const request = requestNativePip(stream,stream.viewer.signal).finally(() => {
    if (stream.pipRequest === request) stream.pipRequest = null;
  });
  stream.pipRequest = request;
  return request;
}

function minimizeStreaming({preferNativePip = false} = {}) {
  const stream = activeStream;
  if (!stream) return;
  stream.keyboard?.viewerInput?.release();
  closeStreamingKeyboard();
  stream.pad?.reset();
  stream.controls?.close?.();
  const stage = document.getElementById('streaming-stage');
  stream.wasImmersive = Boolean(stage?.classList.contains('streaming-immersive') || document.fullscreenElement);
  if (preferNativePip && stream.ready) {
    const signal = stream.viewer.signal;
    void enterNativePip(stream).then(entered => {
      if (!entered && !signal.aborted && stream === activeStream && !stream.minimized)
        minimizeStreaming();
    });
    return;
  }
  stream.minimized = true;
  syncPresentationMeter(stream);
  syncPipMirror(stream);
  stream.padSend?.editing(true);
  if (stream.frame) {
    stream.frame.inert = true;
    const doc = stream.frame.contentDocument;
    if (doc?.pointerLockElement) doc.exitPointerLock();
  }
  exitStreamingFullscreen(stage);
  if (!stream.returnRoute || stream.returnRoute === 'streaming') stream.returnRoute = 'dashboard';
  updateStreaming();
  stage?.dispatchEvent(new Event('streaming-viewport'));
  if (route === 'streaming') {
    const target = stream.returnRoute || 'dashboard';
    history.replaceState(null, '', '#' + target);
    route = target;
    viewChanged = true;
    draw();
  }
}

function expandStreaming() {
  if (!activeStream?.minimized) return;
  history.replaceState(null, '', '#streaming');
  // Use the ordinary route transition for unsaved edits and input teardown.
  readRoute();
  draw();
}

function exitNativePip(stream) {
  const video = stream.pipVideo;
  stream.pipVideo = null;
  stream.pipActive = false;
  if (!video) return;
  // Never dismiss another video that has since taken the system window.
  try {
    const doc = video.ownerDocument;
    if (doc.pictureInPictureElement === video)
      void doc.exitPictureInPicture().catch(() => {});
    else if (video.webkitPresentationMode === 'picture-in-picture')
      video.webkitSetPresentationMode('inline');
  } catch { /* Best-effort restore. */ }
}

function streamingFullscreen() {
  const stage = document.getElementById('streaming-stage');
  if (!activeStream || !stage) return;
  toggleStreamingFullscreen(stage);
}

function closeStreamingOverlay() {
  return activeStream?.controls.close() || closeStreamingKeyboard();
}

async function openStreaming(stream, options, rotated=false) {
  const result = await request(stream.pc,'streaming-start',stream.handoff&&!options.replaceLease?
    {...options,expectedSession:stream.session}:options);
  if (typeof result.path !== 'string' || !result.path.startsWith('/bcm-streaming/stream.html?') ||
      typeof result.lease !== 'string') throw Error('The streaming service returned an invalid session.');
  if(result.resumeOptions){
    options={...result.resumeOptions,reuseCapture:true};
    stream.baseStreamingProfile=options.streamingProfile||'';
    stream.layoutTemporary=options.physicalMode==='custom'&&!options.streamingProfile;
  }
  stream.lease = result.lease;
  stream.inputId=result.inputId;
  if (stream !== activeStream) return;
  stream.probe = {};
  stream.network={};
  qualityField('poor').hidden=true;
  stream.received = null;
  qualityField('diagnostic-values').textContent='';
  qualityField('statistics').textContent='Waiting for video statistics…';
  stream.decoderStall=0;
  qualityField('measurements').hidden = true;
  stream.game = result.textMode === 'game';
  stream.qamAvailable = result.qamAvailable === true;
  stream.display = result.display;
  stream.captureNotice = result.captureNotice || '';
  stream.textAvailable = result.textAvailable === true;
  stream.inputId = result.inputId;
  stream.negotiated = result.negotiated;
  stream.virtualSize = result.virtualSize;
  stream.inputNotice = '';
  stream.keyboard = null;
  stream.options = {...options,display:result.display?.id || options.display};
  if(result.resumeOptions){
    if(options.virtualDisplay&&options.orientation&&options.orientation!=='auto'){
      stream.fixedArea=displayAreaGeometry(stream.area,options.orientation);
      lockStreamOrientation(stream,options.orientation);
    }
    qualityField('virtual').value=options.virtualDisplay?'virtual':'physical';
    qualityField('isolate').value=options.physicalMode||'keep';
    refreshStreamProfiles(true);
  }
  delete stream.options.replaceLease;
  delete stream.options.replaceInputId;
  stream.viewer?.abort();
  stream.viewer = new AbortController();
  for(const id of ['lock-mouse','send-keycode'])qualityField(id).hidden=true;
  const stage=qualityField('stage');
  const frame = stream.frame = node('iframe',{class:'streaming-stream',title:'Remote Streaming viewer',src:result.path,
    allow:'autoplay; fullscreen; gamepad; picture-in-picture', allowfullscreen:''});
  stream.lastHeartbeat = Date.now();
  stream.playbackDeadline = Date.now()+30_000;
  if (stream.minimized || (options.virtualDisplay && waitForLayout(options) && !stream.exclusive)) frame.inert = true;
  frame.addEventListener('load',() => {
    if (stream !== activeStream || stream.frame !== frame) return;
    applyViewerModes(stream);
    const signal = stream.viewer.signal;
    const inputId = stream.inputId;
    signal.addEventListener('abort',()=>{stream.meter?.stop();stream.meter=null;},{once:true});
    const viewerGeometry=event=>{
      if(event.target.localName==='video'&&stream===activeStream&&stream.frame===frame){
        applyViewerModes(stream);
        syncPipMirror(stream);
        if(stream.minimized)applyMiniPlayerPosition(qualityField('host'),stream);
        syncPresentationMeter(stream);
        stage.dispatchEvent(new Event('streaming-viewer-change'));
      }
    };
    for(const type of ['loadedmetadata','loadeddata','resize','playing'])
      frame.contentDocument.addEventListener(type,viewerGeometry,{capture:true,signal});
    if(rotated||options.virtualDisplay&&waitForLayout(options)&&!stream.exclusive){
      const doc=frame.contentDocument;
      // A decoded frame notification can establish isolation readiness sooner
      // than the existing lease heartbeat. Stop listening after the proof.
      const decoded=event=>{
        if(stream.ready){
          for(const type of events)doc.removeEventListener(type,decoded,true);
          return;
        }
        if(stream!==activeStream||stream.frame!==frame||stream.switching)return;
        const video=event.target;
        if(waitForLayout(options)&&!stream.exclusive){
          if(!virtualVideoProof(stream,video))return;
        }else if(!rotated||video.localName!=='video'||video.videoWidth!==stream.negotiated?.width||
            video.videoHeight!==stream.negotiated?.height||playbackState(video,{})!=='playing')return;
        for(const type of events)doc.removeEventListener(type,decoded,true);
        clearTimeout(stream.timer);
        void keepStreaming(stream);
      };
      const events=rotated?['loadeddata','playing','timeupdate']:['timeupdate'];
      for(const type of events)doc.addEventListener(type,decoded,{capture:true,signal});
    }
    const watch=setInterval(()=>{
      if ((document.hidden && !stream.pipActive) || stream!==activeStream || stream.switching || frame!==stream.frame) return;
      const peer=frame.contentWindow?.bcmStreamingPeer;
      const video=frame.contentDocument?.querySelector('video');
      applyViewerModes(stream);
      syncPipMirror(stream);
      const interrupted=['disconnected','failed','closed'].includes(peer?.connectionState);
      if (interrupted !== !!stream.transportInterrupted) {
        stream.transportInterrupted=interrupted;
        updateStreaming();
      }
      if (videoEnded(stream.network,peer,video,Date.now())) {
        recoverStreaming(stream,'The video connection was interrupted.');
        return;
      }
      if (!document.hidden && !stream.minimized) void measureStream(stream);
    },2500);
    signal.addEventListener('abort',()=>{clearInterval(watch);qualityField('poor')?.setAttribute('hidden','');},{once:true});
    stream.padSend = gamepads(streamingSink(frame),signal,{streaming:true,warning:message=>{
      streamNotice(message);
    }});
    if (stream.minimized||stream.controls.blocking||document.querySelector('dialog[open]'))stream.padSend.editing(true);
    signal.addEventListener('abort',()=>stream.padLife?.abort(),{once:true});
    setStreamPad(stream);
    stream.keyboard = attachStreamingViewer(frame,{
      revealPad:()=>stream.padEnabled&&stream.pad?.reveal(),
      failure:(detail,initial)=>queueMicrotask(()=>{
        if(stream!==activeStream||frame!==stream.frame||stream.switching)return;
        if(initial&&!stream.ready&&!stream.pendingGeometryRollback)failedStreamStart(stream,detail);
        else recoverStreaming(stream,detail);
      }),
      gamepad:toggleStreamPad,keyboard:streamingKeyboard,escape:closeStreamingOverlay,keyboardState:showKeyboardState,
      controls:stream.controls,stage:document.getElementById('streaming-stage'),
      blockTouch:()=>!!stream.padEnabled||stream.controls.blocking||!!document.querySelector('dialog[open]'),
      cursor:()=>state(stream.pc.id).streamUI?.cursor,
      touchPreferences:()=>state(stream.pc.id).streamUI,
      inputChanged:()=>stream.controls?.refresh?.(),
      canType:() => stream.ready && stream.textAvailable && !!inputId,
      send:edits => request(stream.pc,'streaming-text',{lease:stream.lease,inputId,edits},fetch,signal),
      keyboardError:notice => { if (stream === activeStream) { streamNotice(notice); } },
      signal,
    });
    stream.pan.attach(frame,signal);
    stream.audio.attach(frame,signal);
    frame.dataset.loaded='1';
    stage.dispatchEvent(new Event('streaming-viewer-change'));
  },{once:true});
  document.getElementById('streaming-viewer').append(frame);
  stage.dispatchEvent(new Event('streaming-viewer-change'));
  showDisplayConfiguration();
  void loadCaptureDisplays(stream.pc);
  streamingStatus = 'Connecting to the viewer and waiting for video…';
  updateStreaming();
  stream.timer = setTimeout(() => keepStreaming(stream),1600);
}

function deviceOrientation(fallback){
  if(navigator.maxTouchPoints||matchMedia('(pointer:coarse)').matches){
    if(screen.orientation?.type)return screen.orientation.type.split('-')[0];
    if(typeof window.orientation==='number')return Math.abs(window.orientation)===90?'landscape':'portrait';
  }
  return fallback||(innerWidth>innerHeight?'landscape':'portrait');
}

function streamingViewport(virtual=false) {
  const width = window.visualViewport?.width || innerWidth;
  const height = window.visualViewport?.height || innerHeight;
  const screenWidth = screen.availWidth || screen.width || width;
  const screenHeight = screen.availHeight || screen.height || height;
  const coarse = matchMedia('(pointer:coarse)').matches;
  const touch = navigator.maxTouchPoints > 0;
  if (virtual) {
    return areaViewport(displayAreaGeometry());
  }
  return {width:coarse ? screenWidth : width,height:coarse ? screenHeight : height,screenWidth,screenHeight,
    dpr:devicePixelRatio || 1,coarse,touch};
}

const waitForLayout=options=>options.turnOffMonitors===true||!!options.streamingProfile;
function virtualOptions(){
  const size=qualityField('virtual-size').value;
  const id=qualityField('custom-profile').value;
  return {virtualDisplay:true,automaticResolution:size==='auto',
    virtualResolution:size==='custom'?qualityField('virtual-width').value+'x'+qualityField('virtual-height').value:
      size==='auto'?'720p':size,orientation:qualityField('orientation').value,
    ...(qualityField('isolate').value==='custom'?{streamingProfile:id,streamingSnapshot:streamProfiles()[id]}:{}),
    physicalMode:qualityField('isolate').value,turnOffMonitors:qualityField('isolate').value==='off',virtualRefresh:Number(qualityField('virtual-refresh').value),
    virtualScale:Number(qualityField('virtual-scale').value)};
}
function virtualTarget(options,viewport=options.viewport){
  const size=presetPixels[options.virtualResolution]||options.virtualResolution.split('x').map(Number);
  return virtualDisplayDimensions(viewport,size,options.orientation,options.automaticResolution).join('x');
}
const virtualRequestViewport=(options,area=activeStream?.area)=>areaViewport(displayAreaGeometry(area,options.orientation),options.automaticResolution);

function checkStreamSession(stream,session){
  const destination=sessionMode(session);
  if(stream!==activeStream||!stream.mode||destination===stream.mode||!destination&&session!=='transition')return false;
  if(stream.handoff){
    failedStreamStart(stream,'The graphical session is still changing.');
    return true;
  }
  void prepareStreamStart(stream,destination);
  return true;
}

// The regular start form owns validation and the only streaming-start request.
// Wait for the old lease to close and for a fresh inventory from the destination.
async function prepareStreamStart(previous=null,destination=null,retry=null){
  if(pendingStart)return;
  if(!previous&&activeStream){expandStreaming();return;}
  const pc=current();
  if(!pc||(!previous&&(!hasStreaming(pc)||streamingClosing)))return;
  const runtime=state(pc.id);
  const task=retry||{previous,attempts:0,reason:'',deadline:Date.now()+(previous?120000:30000)};
  const expired=()=>stopStreaming((task.reason||'The PC session was not ready in time.')+' Try Start Streaming again.');
  const target=destination||(previous?.mode==='game'?'desktop':'game');
  const label=target==='game'?'Game Mode':'Desktop Mode';
  if(previous){
    stopStreaming('Switching to '+label+'…',task);
    runtime.captureDisplays=[];
    if(!retry)task.timer=setTimeout(()=>{
      if(pendingStart===task||activeStream?.handoff===task)
        expired();
    },task.deadline-Date.now());
  }else{
    pendingStart=task;
    streamingStatus='Checking stream settings…';
  }
  if(route!=='streaming'){
    history.pushState(null,'','#streaming');
    if(readRoute()===false){stopStreaming();return;}
    draw();
  }
  let stable=0,observed='',since=0;
  updateStreaming();
  while(pendingStart===task&&Date.now()<task.deadline){
    if(!streamingClosing&&!runtime.capturePending&&!document.hidden){
      const data=await loadCaptureDisplays(pc);
      if(pendingStart!==task)return;
      if(selected!==pc.id||route!=='streaming'){stopStreaming();return;}
      if(Date.now()>=task.deadline)break;
      const mode=sessionMode(data?.session);
      if(previous){
        if(observed!==data?.session){
          observed=data?.session;since=Date.now();stable=0;
        }
        streamingStatus='Waiting for '+label+'…';
        const issue=data?.transitionIssue||data?.captureIssue||
          (mode===target&&!data.layouts?'Waiting for the previous capture to stop.':'')||
          (mode==='desktop'&&data.recoveryPending?'Waiting for desktop display recovery.':'');
        if(issue)task.reason=issue;
        else if(data&&mode!==target)task.reason=label+' has not opened yet.';
        const ready=mode===target&&!issue&&!data.waitingStream&&runtime.connection==='Online'&&
          !document.hidden&&runtime.session===observed&&Date.now()-since>=5000;
        stable=ready?stable+1:0;
        if(stable>=2){
          showStreamingQuality(modeQuality(runtime)||runtime.defaultQuality);
          showDisplayConfiguration();
          const pref=runtime.layoutPreference;
          if(mode==='desktop'&&((pref?.configuration==='profile'&&!data.layouts.profiles?.includes(pref.profile))||
              (pref?.virtualDisplay&&!data.layouts.virtual))){
            task.reason='The saved desktop display settings are unavailable.';
          }else{
            pendingStart=null;
            task.reason='The viewer did not finish connecting to '+label+'.';
            task.attempts++;
            const opening=startStreaming(false,task);
            if(!activeStream){
              clearTimeout(task.timer);
              stopStreaming(qualityField('quality-error')?.textContent||'Review the streaming settings and try again.');
            }
            return opening;
          }
        }
      }else if(data){
        pendingStart=null;streamingStatus='';updateStreaming();
        if(data.waitingStream){
          if(data.waitingStream.inputId&&!qualityField('resume').disabled)await startStreaming(true);
        }else if(data.layouts&&mode&&!data.captureIssue&&!qualityField('start').disabled)await startStreaming();
        else if(!data.captureIssue){streamingStatus='Review the streaming settings and try again.';updateStreaming();}
        return;
      }
      updateStreaming();
    }
    await new Promise(resolve=>setTimeout(resolve,1500));
  }
  if(pendingStart===task)expired();
}

function failedStreamStart(stream,detail,retry=true){
  if(stream!==activeStream)return;
  const task=stream.handoff;
  if(task&&retry&&task.attempts<3&&Date.now()<task.deadline){
    task.reason=detail;
    void prepareStreamStart(task.previous,stream.mode,task);
  }else stopStreaming(detail);
}

async function streamFailure(stream,detail,retry=false){
  if(stream!==activeStream||stream.probingSession)return;
  stream.probingSession=true;
  let status;
  try{status=await request(stream.pc,'status');}catch{}
  stream.probingSession=false;
  if(stream!==activeStream||checkStreamSession(stream,status?.session))return;
  if(stream.handoff){
    failedStreamStart(stream,detail);
    return;
  }
  if(status?.session==='unavailable'&&status.streaming&&stream.mode){
    void prepareStreamStart(stream);
    return;
  }
  if(retry)recoverStreaming(stream,detail,true);
  else stopStreaming(detail);
}

function lockStreamOrientation(stream,orientation){
  try{
    if(orientation&&orientation!=='auto'&&screen.orientation?.lock){
      screen.orientation.lock(orientation).then(()=>{
        if(stream!==activeStream)screen.orientation.unlock();
        else stream.locked=true;
      }).catch(()=>{}); // Logical orientation works without a native lock.
    }else if(stream.locked){
      screen.orientation.unlock();stream.locked=false;
    }
  }catch{}
}
async function startStreaming(resume=false,handoff=null) {
  const pc = current();
  if (pendingStart || activeStream || streamingClosing || !hasStreaming(pc) || state().connection !== 'Online' ||
      state().captureIssue || typeof globalThis.RTCPeerConnection !== 'function') return;
  let options;
  if(resume){
    const waiting=state().waitingStream;
    if(!waiting?.inputId||waiting.deadline<=performance.now()||state().restoringStream)return;
    options={resumeInputId:waiting.inputId};
  }else{
    if(state().waitingStream||['restoring','failed'].includes(state().displayRecovery))return;
    const configuration = document.getElementById('streaming-configuration').value;
    const profile = document.getElementById('streaming-profile').value;
    if (configuration === 'profile' && !profile) return;
    const quality = streamingQuality();
    if (!quality) return;
    rememberStreamingQuality();
    const virtualDisplay = document.getElementById('streaming-virtual').value==='virtual';
    if(virtualDisplay&&(!state().streamLayouts?.virtual||qualityField('custom-profile').validationMessage))return;
    options = {...quality,display:virtualDisplay||state().session==='game'?'':qualityField('display').value,configuration,profile,
      viewport:streamingViewport(virtualDisplay),reuseCapture:true,...(virtualDisplay ? virtualOptions() : {})};
  }
  const {stage} = ensureStreamingHost();
  const stream = {
    handoff,session:state().session,
    pc,mode:sessionMode(state().session),viewport:new AbortController(),statsVisible:false,area:displayAreaPrefs(),minimized:false,pipActive:false,
    options,
    baseStreamingProfile:options.physicalMode==='custom'?(options.streamingProfile||''):'',
    layoutTemporary:false,
  };
  qualityField('statistics').hidden=true;
  activeStream = stream;
  updateStreamingLayout(true);
  state().waitingStream=null;
  state().waitingError='';
  refreshStreamProfiles(true);
  updates.changed();
  streamingStatus = handoff?'Reconnecting…':'Preparing capture and starting Sunshine…';
  updateStreaming();
  try {
    stream.audio = new StreamingAudio(stage,stream.viewport.signal);
    stream.controls = trackStreamingControls(stage,stream.viewport.signal,{
      preferences:state(pc.id).streamUI,save:value=>saveStreamUI(value),icon,
      command:streamCommand,available:streamCommandAvailable,active:streamCommandActive,
      confirmDisconnect:()=>window.confirm('Stop streaming?'),
      blockingChanged:blocked=>{
        if(stream===activeStream)stream.padSend?.editing(blocked||stream.minimized||!!standalone||!!document.querySelector('dialog[open]'));
      },
      release:()=>{stream.keyboard?.viewerInput?.release();stream.pad?.reset();},
      settingsChanged:open=>{
        syncPresentationMeter(stream);
        collapseStreamingDetails(qualityField('settings-content'));
        if(open&&stream===activeStream&&stream.options){
          refreshStreamProfiles(true);
          renderDisplayArea();
        }
      },
      modeChanged:mode=>{
        if(mode==='collapsed')stream.keyboard?.viewerInput?.release();
        else {stream.keyboard?.viewerInput?.cancelPointer();stream.pad?.reset();}
      },
      section:showStreamSection,notice:streamNotice,
    });
    stage.addEventListener('stream-section-change',()=>syncPresentationMeter(stream),{signal:stream.viewport.signal});
    stream.pan = streamingPan(stage,stream.viewport.signal,stream.controls);
    trackStreamingViewport(stage,stream.viewport.signal,closeStreamingKeyboard,()=>stream.area,
      ()=>stream.options.virtualDisplay?stream.options.orientation:'auto');
    stage.addEventListener('streaming-viewport',()=>{
      if(!document.activeElement?.matches('#streaming-area-custom input[type=number]')||
          qualityField('area-orientation').dataset.orientation!==stage.streamingArea?.orientation)renderDisplayArea();
      stream.pad?.reset();
    },{signal:stream.viewport.signal});
    stage.addEventListener('input-mode-change',()=>stream.pad?.reset(),{signal:stream.viewport.signal});
    await toggleStreamingFullscreen(stage);
    lockStreamOrientation(stream,options.orientation);
    // The fullscreen action can change the browser viewport before the host
    // has created its output. Measure after the resulting layout is committed.
    await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
    if(stream!==activeStream)return;
    stage.dispatchEvent(new Event('streaming-area-change'));
    renderDisplayArea();
    stream.captureOrientation=stage.streamingArea.orientation;
    if (options.virtualDisplay) {
      if(options.orientation!=='auto')stream.fixedArea=displayAreaGeometry(stream.area,options.orientation);
      options.viewport = virtualRequestViewport(options);
    }
    stream.opening = openStreaming(stream,options);
    await stream.opening;
    if(stream!==activeStream)return;
    if (stream.options.virtualDisplay) {
      let timer, direction, due;
      // Without a native sensor, a window resize alone is not a rotation.
      let reported=stream.captureOrientation;
      const signal=stream.viewport.signal;
      stream.resizeVirtual = () => {
        if(signal.aborted||stream!==activeStream)return;
        const next=deviceOrientation(reported);
        if(stream.options.orientation!=='auto'||stream.minimized||stream.pipActive||document.hidden||
            (!stream.switching&&next===stream.captureOrientation)){
          clearTimeout(timer);
          direction=null;
          return;
        }
        // Start once per direction. Safe insets and viewport events can finish
        // before or after the orientation signal, without extending this window.
        if(direction!==next){
          clearTimeout(timer);
          direction=next;
          due=performance.now()+2000;
        }
        const remaining=due-performance.now();
        if(remaining>0){
          clearTimeout(timer);
          timer=setTimeout(stream.resizeVirtual,Math.ceil(remaining));
          return;
        }
        if(!stream.ready||stream.switching||stream.layoutApplying||stage.streamingArea?.keyboard||
           document.querySelector('dialog[open]')||document.activeElement?.matches?.('input,textarea,select')||
           (waitForLayout(stream.options)&&!stream.exclusive)||next!==stage.streamingArea?.orientation)return;
        const target=virtualTarget(stream.options,virtualRequestViewport(stream.options));
        if(target===(stream.virtualSize?.join('x')||virtualTarget(stream.options))){
          stream.captureOrientation=next;
          stream.failedGeometry=null;
          return;
        }
        if(stream.failedGeometry===target)return;
        void changeStreaming('resize').then(success=>{
          if(success!==undefined)stream.failedGeometry=success?null:target;
          if(success)stream.resizeVirtual();
        });
      };
      const rotated=()=>{
        reported=deviceOrientation();
        stream.resizeVirtual();
      };
      screen.orientation?.addEventListener?.('change',rotated,{signal});
      window.addEventListener('orientationchange',rotated,{signal});
      document.addEventListener('visibilitychange',stream.resizeVirtual,{signal});
      document.addEventListener('close',stream.resizeVirtual,{capture:true,signal});
      stage.addEventListener('streaming-viewport',stream.resizeVirtual,{signal:stream.viewport.signal});
      stream.viewport.signal.addEventListener('abort',()=>clearTimeout(timer),{once:true});
    }
    const {configuration,profile}=options;
    if (!resume && state(pc.id).session !== 'game') {
      void putSetting('streaming-layout:'+pc.id,{...state(pc.id).layoutPreference,configuration,profile,virtualDisplay:!!state(pc.id).layoutPreference?.virtualDisplay}).catch(() => {});
    }
  } catch (error) {
    failedStreamStart(stream,message(error),![401,403,426].includes(error.status));
  }
}

function recoverStreaming(stream,detail,checked=false){
  if(stream!==activeStream||stream.switching||document.hidden)return;
  if(!checked&&!stream.pendingGeometryRollback)return void streamFailure(stream,detail,true);
  if(stream.pendingGeometryRollback){
    const previous=stream.pendingGeometryRollback;
    stream.pendingGeometryRollback=null;
    const viewport=virtualRequestViewport(previous.options,previous.area);
    stream.failedGeometry=virtualTarget(previous.options,viewport);
    stream.rollbackNotice=detail+' The previous display mode was restored.';
    void changeStreaming('rollback',previous);
    return;
  }
  if(!stream.lease||!stream.options||(stream.recoveryAttempts||0)>=2){
    stopStreaming(detail+' Start Streaming to try again.');
    return;
  }
  stream.recoveryAttempts=(stream.recoveryAttempts||0)+1;
  stream.recoveredAt=Date.now();
  streamingStatus='Reconnecting video…';
  qualityField('poor').hidden=false;
  qualityField('poor').dataset.severity='red';
  void changeStreaming('recover');
}

async function changeStreaming(kind,rollback) {
  let applied=false;
  const stream = activeStream;
  if (!stream?.options || (!stream.ready&&!['recover','rollback'].includes(kind)) || stream.switching) return;
  const previous = stream.options,previousArea=stream.area,pendingArea=stream.pendingArea;
  const area=kind==='rollback'?rollback.area:kind==='quality'?displayAreaPrefs():previousArea;
  const areaChanged=!equal(previousArea,area);
  const quality = kind==='quality' && streamingQuality();
  if (kind==='quality' && !quality) return;
  const options = kind==='rollback'?{...rollback.options}:kind === 'display' ? {...previous,display:document.getElementById('streaming-display').value} :
    {...previous,...quality,...(kind==='quality'&&!previous.virtualDisplay?{display:qualityField('display').value}: {})};
  if (previous.virtualDisplay) {
    if (kind==='quality'){
      const {streamingProfile,streamingSnapshot,turnOffMonitors,physicalMode:_,...mode}=virtualOptions();
      Object.assign(options,mode);
    }
    if(kind!=='rollback' && !stream.minimized && !stream.pipActive)
      options.viewport = virtualRequestViewport(options,area);
  }
  if (!['recover','align','rollback'].includes(kind) && !areaChanged && equal(previous,options)) {
    if (kind==='quality'){
      delete stream.pendingArea;
      rememberStreamingQuality();
    }
    return;
  }
  const captureOrientation=qualityField('stage').streamingArea?.orientation;
  stream.switching = true;
  stream.ready = false;
  clearTimeout(stream.timer);
  if(kind!=='resize'){closeStreamingOverlay();stream.controls.close();}
  streamingStatus = kind==='rollback'?'Restoring the previous display mode…':kind==='recover'?'Reconnecting video…':kind === 'display' ? 'Switching display…' : 'Applying stream settings…';
  updateStreaming();
  try {
    await stream.keyboard?.flush();
    if (stream !== activeStream) return;
    if(kind==='resize'&&(stream.minimized||stream.pipActive||document.hidden||
        qualityField('stage').streamingArea?.keyboard||captureOrientation!==deviceOrientation(captureOrientation)||
        captureOrientation!==qualityField('stage').streamingArea?.orientation)){
      stream.ready=true;
      streamingStatus='Streaming';
      stream.timer=setTimeout(()=>keepStreaming(stream),0);
      return;
    }
    clearTimeout(stream.pipCloseTimer);
    exitNativePip(stream);
    stream.pipRequest = null;
    stream.viewer?.abort();
    stream.frame.remove();
    applyStreamArea(stream,area);
    qualityField('stage').dispatchEvent(new Event('streaming-viewer-change'));
    try {
      stream.opening = openStreaming(stream,{...options,replaceLease:stream.lease,replaceInputId:stream.inputId},kind==='resize');
      await stream.opening;
      applied=true;
      if(stream!==activeStream)return;
      if(kind==='resize'||kind==='quality')stream.captureOrientation=captureOrientation;
      if(options.virtualDisplay&&options.orientation!==previous.orientation){
        stream.fixedArea=options.orientation==='auto'?null:displayAreaGeometry(area,options.orientation);
        lockStreamOrientation(stream,options.orientation);
      }
      if(kind==='rollback'&&options.virtualDisplay){
        qualityField('virtual-scale').value=String(virtualScale(options.virtualScale));
        renderDisplayArea();
      }
      if(previous.virtualDisplay&&['quality','resize'].includes(kind))stream.pendingGeometryRollback={options:previous,area:previousArea};
      if(areaChanged)saveDisplayArea(stream.pc,area);
      if(kind==='quality'){
        saveAppliedDisplay(stream);
        if(stream.pendingArea===pendingArea)delete stream.pendingArea;
        rememberStreamingQuality();
      }
    } catch (error) {
      if (stream !== activeStream) return;
      if (['align','recover','rollback'].includes(kind)) throw error;
      applyStreamArea(stream,previousArea);
      if(kind==='quality'&&stream.pendingArea===pendingArea)delete stream.pendingArea;
      stream.opening = openStreaming(stream,{...previous,replaceLease:stream.lease,replaceInputId:stream.inputId});
      await stream.opening;
      if (stream !== activeStream) return;
      showStreamingQuality(modeQuality(state()));
      if(kind==='quality'&&previous.virtualDisplay)qualityField('virtual-scale').value=String(virtualScale(previous.virtualScale));
      renderDisplayArea();
      qualityField('cursor').value=streamingPreferences(state().streamUI).cursor;
      qualityField('long-press').value=streamingPreferences(state().streamUI).hold;
      qualityField('default-interface').value=streamingPreferences(state().streamUI).defaultInterface;
      stream.captureNotice = 'Restored the previous stream. '+message(error);
      if(kind==='resize')stream.inputNotice='Could not apply the new virtual display geometry. '+message(error);
      updateStreaming();
    }
  } catch (error) {
    if (stream === activeStream) void streamFailure(stream,message(error));
  } finally {
    stream.switching = false;
    if (stream === activeStream) updateStreaming();
  }
  return applied;
}

function state(id = selected) {
  if (!states.has(id)) states.set(id, {connection:'Unreachable'});
  return states.get(id);
}

let currentNotice;
function dismissNotice(){
  clearTimeout(noticeTimer);
  currentNotice?.remove();
  currentNotice=null;
}
document.addEventListener('bcm-dialog-opening',event=>{
  dismissNotice();
  activeStream?.keyboard?.viewerInput?.release();
  activeStream?.pad?.reset();
  const stream=activeStream;
  if(stream&&!stream.minimized){
    stream.padSend?.editing(true);
    event.target.addEventListener('close',()=>{
      if(stream===activeStream&&!stream.minimized&&!stream.controls.blocking&&!document.querySelector('dialog[open]'))
        stream.padSend?.editing(false);
    },{once:true});
  }
});
function show(message, error = false) {
  dismissNotice();
  if(!message)return;
  const dialog=[...document.querySelectorAll('dialog[open]')].at(-1);
  if(!dialog&&activeStream&&!activeStream.minimized){streamNotice(message,error);return;}
  const close=node('button',{class:'btn icon-only','aria-label':'Dismiss notification',type:'button',onclick:dismissNotice},icon('clear'));
  const note=node('div',{class:'notice'+(error?' error':''),role:error?'alert':'status'},node('span',{},message),close);
  currentNotice=note;
  if(dialog){
    if(error)note.dataset.operationError='';
    note.setAttribute('popover','manual');
    dialog.append(note);
    note.showPopover?.();
    dialog.addEventListener('close',()=>{if(currentNotice===note)dismissNotice();},{once:true});
  }else banner.replaceChildren(note);
  noticeTimer=setTimeout(dismissNotice,error?8000:4000);
}

function applyTheme(){
  const root=document.documentElement;
  const runtime=state(),waiting=runtime.waitingStream;
  // Online, the host confirms teardown after the countdown. Offline, the lease bounds the override.
  const ownedWait=waiting?.owner&&(runtime.restoringStream||waiting.deadline>performance.now()||
    ['Online','Synchronizing','Connecting'].includes(runtime.connection));
  const streaming=!!(pendingStart||activeStream||streamingClosing||ownedWait);
  const effective=streaming?'dark':theme;
  if(root.dataset.theme===effective&&root.classList.contains('streaming-session')===streaming)return;
  root.classList.toggle('streaming-session',streaming);
  root.dataset.theme=effective;
  const bg=getComputedStyle(document.documentElement).getPropertyValue('--bg').trim();
  for(const meta of document.querySelectorAll('meta[name="theme-color"]')){
    if(streaming){
      meta.content='#090a0f';
      continue;
    }
    if(theme==='auto'){
      const dark=meta.getAttribute('media')?.includes('dark');
      meta.content=dark?'#10121b':'#f3f4fa';
    }else if(bg){
      meta.content=bg;
    }
  }
}

// Keep the initiating disclosure, never every open editor on the page.
let operationOrigin;
for(const type of ['click','change'])document.addEventListener(type,event=>{
  const origin=event.target.closest('button,[role=button],input,select');
  operationOrigin=origin;
  setTimeout(()=>{if(operationOrigin===origin)operationOrigin=null;},0);
},true);
function completionNotice({returnToTop=true}={}){
  const page=pageRevision;
  const section=operationOrigin?.closest('details');
  return message=>{
    if(page!==pageRevision||!message)return;
    if(document.querySelector('dialog[open]')){
      // A successful save can close its editor in the next promise continuation.
      requestAnimationFrame(()=>{
        if(page!==pageRevision)return;
        show(message);
        if(returnToTop&&!document.querySelector('dialog[open]')&&!activeStream)window.scrollTo(0,0);
      });
      return;
    }
    if(activeStream&&!activeStream.minimized){streamNotice(message);return;}
    if(returnToTop){
      closeMobileMenu();
      const group=section?.dataset.group;
      const owner=section?.isConnected?section:group&&view.querySelector('details[data-group="'+CSS.escape(group)+'"]');
      if(owner&&!owner.querySelector('[data-dirty],[data-editing="true"]')){
        for(const child of owner.querySelectorAll('details[open]'))child.open=false;
        owner.open=false;
      }
    }
    if(returnToTop&&!activeStream)window.scrollTo({top:0,left:0,behavior:'instant'});
    show(message);
    if(returnToTop)requestAnimationFrame(()=>{
      if(page===pageRevision&&banner.textContent===message&&!document.querySelector('dialog[open]'))window.scrollTo(0,0);
    });
  };
}
document.addEventListener('bcm-result',event=>{
  const {message,error}=event.detail;
  if(error)show(message,true);
  else completionNotice()(message);
});

function go(target) {
  if (location.hash === '#' + target) return;
  location.hash = target;
}

function leaveShortcutEditor(){
  const dirty=view.querySelectorAll('[data-editor-key][data-dirty]');
  if(dirty.length&&!confirm('Discard this unsaved editor?'))return false;
  for(const editor of dirty)delete editor.dataset.dirty;
  return true;
}

function readRoute() {
  if((view.querySelector('[data-editor-key][data-dirty],.sp-dialog[open],[data-automations] [data-editing="true"]')||
      document.querySelector('.sp-dialog[open]')) &&
      !confirm('Discard this unsaved editor?')){
    history.replaceState(null,'','#'+route+(actionCategory?'/'+encodeURIComponent(actionCategory):''));
    return false;
  }
  document.querySelector('.sp-dialog[open]')?.close();
  const previous=route;
  pageRevision++;
  show('');
  closeMobileMenu();
  const rawHash = location.hash.slice(1);
  if (rawHash === 'keyboard' || rawHash === 'controllers') shortcutsSubtab = rawHash;
  if (rawHash === 'devices' || rawHash === 'wake') devicesSubtab = rawHash;
  if (rawHash === 'launch/controllers') shortcutsSubtab = 'controllers';
  let hash = destinationId(rawHash);
  if (hash && location.hash !== '#'+hash) history.replaceState(null,'','#'+hash);
  const pendingLaunch=launch;
  launch=/^launch\/(streaming|remote-input|virtual-pad|clipboard|actions|shortcuts|devices-wake|controllers|file-transfer|actions\/power)$/.exec(hash)?.[1];
  if (launch) {
    if (launch === 'controllers') launch = 'shortcuts';
    hash = launch === 'virtual-pad' ? 'dashboard' : launch;
  }
  actionCategory=undefined;
  if (hash.startsWith('actions/')) {
    try { actionCategory=decodeURIComponent(hash.slice(8)); } catch { /* Invalid link opens Actions. */ }
    hash='actions';
  }
  if (hash !== 'streaming' && !activeStream?.minimized) stopStreaming();
  if (hash !== 'streaming' && activeStream?.minimized && Object.hasOwn(destinations, hash) && !destinations[hash].dialog) {
    activeStream.returnRoute = hash;
  }
  if (hash === 'streaming' && activeStream?.minimized) {
    activeStream.miniHidden=false;
    activeStream.minimized = false;
    updateStreamingLayout(true);
    if(appleStandalone()){
      releaseMirror(pipMirrorElement());
      syncPipMirror(activeStream);
    }
    syncPresentationMeter(activeStream);
    activeStream.padSend?.editing(false);
    const options = activeStream.options;
    if (activeStream.frame) activeStream.frame.inert = !!options?.virtualDisplay &&
      waitForLayout(options) && !activeStream.exclusive;
    if (activeStream.pipActive) void exitNativePip(activeStream);
    const stage = document.getElementById('streaming-stage');
    if (stage && (activeStream.wasImmersive || matchMedia('(pointer:coarse)').matches)) {
      stage.classList.add('streaming-immersive');
    }
  }
  viewChanged = true;
  editingForm = false;
  if (hash === 'tools' || hash.startsWith('pair=')) {
    if (hash.startsWith('pair=')) {
      try {
        invitation = decodeInvite(location.href);
        launch=pendingLaunch;
      }
      catch (error) { show(error.message, true); }
    }
    history.replaceState(null, '', launch?'#launch/'+launch:'#settings');
    route = 'settings';
  } else route = (Object.hasOwn(destinations,hash) && !destinations[hash].dialog) || hash === 'conflict' ? hash : 'dashboard';
  if(previous!==route){
    inputStopped=false;
    if(route==='displays'){
      state().streamingTab=false;
      state().displayPanels={};
    }
    if(route==='shortcuts'){
      shortcutsSubtab=rawHash==='keyboard'?'keyboard':'controllers';
      currentController=current()?.draft?.preferred??'steam';
    }
    if(route==='devices-wake')devicesSubtab=rawHash==='wake'?'wake':'devices';
  }
  if (launch==='remote-input') inputStopped=true;
  if (previous==='remote-input'&&route!=='remote-input') stopRemoteInput();
  if (route !== 'settings') {
    scanner?.abort();
    invitation = null;
  }
}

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
    if (!latest || latest.device !== pc.device || !info.observed || !Array.isArray(info.adapters)) return;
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
view.addEventListener('input',event=>{
  const editor=event.target.closest('[data-editor-key]');
  if(editor)editor.dataset.dirty='1';
  editorChanged();
});
view.addEventListener('change',editorChanged);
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
  if (!viewChanged && route==='actions' && status.connection==='Online' &&
      pc?.scopes.includes('automation') && view.querySelector('[data-automations][open]')) return;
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

function openFiles() {
  if (route !== 'file-transfer') {
    history.pushState(null,'','#file-transfer');
    readRoute();
    draw();
  }
  document.getElementById('incoming-files')?.focus();
}

function updateDisplayControls() {
  const pc = current();
  const status = state();
  for (const button of view.querySelectorAll('[data-apply-profile]')) {
    button.disabled = !canApplyDisplay(pc,status,button.dataset.applyProfile);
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
  if (local.scanningDisplays || local.selectingDisplay) return;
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

async function save(pc) {
  let saved;
  try { saved = await putPC(pc); }
  catch (error) {
    const records=await pcs();
    paired=records.map(record=>paired.find(entry=>entry.id===record.id&&
      (entry.serial??0)>(record.serial??0))||record);
    throw error;
  }
  const i = paired.findIndex(p => p.id === saved.id);
  if (i === -1) paired.push(saved); else if((paired[i].serial??0)<=(saved.serial??0))paired[i] = saved;
  return saved;
}

async function saveAppearance(pc, changes) {
  const saved=await patchPreferences(pc,changes,(left,right,key)=>key==='quickAccess'?
    equal(quickAccess(left),quickAccess(right)):equal(left,right));
  const i=paired.findIndex(entry=>entry.id===saved.id);
  if(i>=0&&(paired[i].serial??0)<=(saved.serial??0))paired[i]=saved;
  return saved;
}

function message(error) {
  if (error instanceof TypeError || error.name === 'AbortError') return 'PC unreachable. Check Wi-Fi, local network access, DNS and HTTPS, then retry.';
  return error.message || 'Operation failed.';
}

async function attempt(operation, id) {
  const release = holdUpdate();
  try { return await operation(); }
  catch (error) {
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
  selected = id;
  newMapping = newDisplay = false;
  currentController = current()?.draft?.preferred ?? 'steam';
  await putSetting('selected', id);
  show('');
  draw(true);
  await foreground();
}

function decodeInvite(value) {
  let url;
  try { url = new URL(value); } catch { throw Error('Paste a pairing link created in the Manager.'); }
  const sameLocalPort = location.protocol === 'http:' && url.protocol === 'http:' && url.port && url.port === location.port;
  if ((url.origin !== location.origin && !sameLocalPort) || url.username || url.password ||
      url.pathname !== '/' || url.search || !/^#pair=[A-Za-z0-9_-]{1,2294}$/.test(url.hash)) {
    throw Error('Use a pairing link created for this Remote address.');
  }
  const encoded = url.hash.slice(6).replaceAll('-', '+').replaceAll('_','/');
  try {
    const data = JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(Uint8Array.from(atob(encoded),char=>char.charCodeAt(0))));
    if (typeof data.name !== 'string' || !data.name.trim() || Array.from(data.name).length > 64 ||
        (data.code !== undefined && !/^[A-Za-z0-9_-]{43}$/.test(data.code))) throw Error();
    const endpoint = connectionAddress(data.endpoint,url.origin);
    if (endpoint !== url.origin) throw Error();
    return {name:data.name, endpoint:sameLocalPort ? location.origin : endpoint, code:data.code};
  } catch { throw Error('The pairing link is invalid. Create a fresh invitation in the Manager.'); }
}

async function pair(fields) {
  if (pairing) return;
  if (!fields.name || !fields.deviceName || !/^[A-Za-z0-9_-]{43}$/.test(fields.code)) {
    throw Error('Enter the PC name, device name and one-time code.');
  }
  const endpoint = connectionAddress(fields.endpoint);
  const old = paired.find(pc => pc.endpoint === endpoint);
  if (old && !confirm('Replace the pairing for this PC? Its local configuration and preferences will be kept.')) return;
  pairing = true;
  try {
    let reply;
    try { reply = await request({endpoint}, 'pair', {code:fields.code, deviceName:fields.deviceName}); }
    catch (error) {
      if (error.status === 403) throw Error('The pairing code is invalid, expired or already used. Create a new code in the Manager.');
      if (!error.status) throw Error('Could not reach this PC to pair. Check the connection and try again.');
      throw error;
    }
    if (!/^[0-9a-f]{32}$/.test(reply.device) || !/^[\w-]{43}$/.test(reply.token) || !Array.isArray(reply.scopes)) {
      throw Error('The Manager returned invalid pairing data.');
    }
    const saved = await save({...old, id:old?.id ?? localId(), name:fields.name, endpoint,
      device:reply.device, token:reply.token, scopes:reply.scopes,
      autoSync:old?.autoSync ?? true,
      ...(!reply.scopes.includes('configuration') ? {snapshot:undefined,base:undefined,draft:undefined,
        pendingPush:undefined,wakeOnLan:undefined,lastSync:undefined} : {})});
    invitation = null;
    selected = saved.id;
    if(!state(saved.id).streamUI){
      state(saved.id).streamUI=streamingPreferences();
      await putSetting('streaming-ui:'+saved.id,state(saved.id).streamUI).catch(()=>{});
    }
    await putSetting('selected', saved.id);
    if (!launch) go('dashboard');
    draw(true);
    if (saved.scopes.includes('configuration')) await synchronize(saved.id);
    else await foreground();
    scheduleRefresh(saved.id,45_000);
  } finally { pairing = false; }
}

function cacheSnapshot(snapshot) {
  const {protocol,manager,configuration,revision,catalogStamp,catalog,defaults,components,
    componentEnabled,controllers,glyphs} = snapshot;
  if (typeof revision !== 'string' || !revision || !Array.isArray(catalog?.groups) ||
      !Array.isArray(catalog.targets) || !Array.isArray(catalog.selectable) ||
      !glyphs || !KINDS.every(kind => Array.isArray(controllers?.[kind]?.buttons)))
    throw Error('Manager sent an incomplete snapshot. The previous information is still available.');
  validateConfig(configuration,snapshot,configuration);
  return {protocol,manager,configuration,revision,catalogStamp,catalog,defaults,components,
    componentEnabled,controllers,glyphs};
}

async function updateScopes(pc, scopes) {
  if (!Array.isArray(scopes) || scopes.some(scope => typeof scope !== 'string') || equal(pc.scopes,scopes)) return pc;
  const updated = {...pc,scopes};
  if (!scopes.includes('configuration')) {
    for (const field of ['snapshot','base','draft','pendingPush','restoreAll','wakeOnLan','lastSync'])
      delete updated[field];
  }
  const runtime = state(pc.id);
  runtime.actionCatalogKey = runtime.actionCatalog = runtime.actionGroups = undefined;
  if (!scopes.includes('streaming') && activeStream?.pc.id===pc.id) stopStreaming('Streaming access ended.');
  if (!scopes.includes('remote-input') && remoteInputSession?.pc.id === pc.id) {
    closePad();
    stopRemoteInput();
  }
  return save(updated);
}

function accept(pc, snapshot, draft = snapshot.configuration) {
  const {configuration} = snapshot;
  if (configuration.favorites) {
    const {favorites, ...preferences} = pc;
    pc = preferences;
  }
  return save({...pc, snapshot:{...snapshot,scopes:pc.scopes},base:configuration,
    draft,pendingPush:null,lastSync:Date.now()});
}

function refreshVisibleCatalog(pc,runtime,latest) {
  if (pc.id===selected && latest.catalogStamp!==runtime.launcherStamp) {
    runtime.launcherStamp=latest.catalogStamp;
    document.querySelectorAll('.tool-host').forEach(host=>host.refreshCatalog?.());
  }
}

async function synchronize(id, choices, expectedRevision, automatic = false, profileId = '') {
  const done = completionNotice({returnToTop:true});
  let pc = paired.find(item => item.id === id);
  if (!pc) return;
  if (inFlight.has(id)) {
    if (automatic) followupSync.add(id);
    return;
  }
  let finishSync;
  inFlight.set(id,new Promise(resolve=>{finishSync=resolve;}));
  const runtime = state(id);
  const device = pc.device;
  runtime.syncError = false;
  runtime.syncing = true;
  if (runtime.connection !== 'Online') runtime.connection = 'Connecting';
  let connected = false;
  if (id === selected && !automatic) { show(''); draw(); }
  try {
    if (automatic || !pc.scopes.includes('configuration')) {
      const generation = runtime.recoveryGeneration;
      const read=runtime.timerRead;
      const latest = await request(pc, 'status');
      pc = paired.find(item => item.id === id);
      if (pc?.device !== device) return;
      pc = await updateScopes(pc,latest.scopes);
      if(read!==runtime.timerRead)delete latest.sleepTimer;
      learnHost(pc, latest,generation);
      connected = true;
      runtime.connection = 'Online';
      if (!pc.scopes.includes('configuration')) {
        await refreshActionCatalog(pc,latest);
        runtime.checkedAt = Date.now();
        return;
      }
      refreshVisibleCatalog(pc,runtime,latest);
      if (pc.autoSync && runtime.conflict && latest.revision === runtime.conflict.revision) return;
      const needsPush = pc.autoSync && (pc.pendingPush || !equal(pc.base,pc.draft));
      if (!runtime.conflict && !needsPush && latest.revision && latest.revision === pc.snapshot?.revision &&
          latest.catalogStamp === pc.snapshot.catalogStamp && equal(pc.scopes,pc.snapshot.scopes)) {
        await refreshActionCatalog(pc,latest);
        runtime.checkedAt = Date.now();
        return;
      }
    }
    for (let tries = 0; tries < 3; tries++) {
      const generation = runtime.recoveryGeneration;
      const current = await request(pc,'snapshot');
      pc = paired.find(item => item.id === id);
      if (pc?.device !== device) return;
      const cached = cacheSnapshot(current);
      pc = await updateScopes(pc,current.scopes);
      if (!pc.scopes.includes('configuration')) return;
      learnHost(pc, current,generation);
      connected = true;
      if (!automatic) {
        runtime.connection = 'Synchronizing';
        if (id === selected) draw();
      }
      const remote = current.configuration;
      const migrating = remote.favorites && !pc.draft?.favorites && pc.favorites?.length;
      const local = migrating ? {...(pc.draft ?? remote),favorites:favoriteMap(pc.favorites)} : pc.draft;
      const acknowledged = pc.pendingPush && pc.pendingPush.id === current.receipt ? pc.pendingPush : null;
      if ((!migrating && !pc.base) || (acknowledged && equal(acknowledged.submitted,local))) {
        await accept(pc,cached);
        break;
      }
      const base = acknowledged ? acknowledged.submitted : pc.base ?? {...remote,favorites:{}};
      const result = merge(base, local, remote, current.revision === expectedRevision ? choices : {});
      if (automatic && !pc.autoSync) {
        if (result.conflicts.length || (pc.pendingPush && !acknowledged))
          await save({...pc,snapshot:{...cached,scopes:pc.scopes},lastSync:Date.now()});
        else await accept(pc,cached,result.config);
        break;
      }
      if (result.conflicts.length) {
        runtime.conflict = {revision:current.revision, items:result.conflicts};
        if (id === selected) show('Resolve the conflicting changes before synchronizing.', true);
        return;
      }
      runtime.conflict = null;
      if (equal(result.config, remote)) { await accept(pc,cached); break; }
      // Save & Apply must not publish unrelated local edits with automatic send disabled.
      const profileOnly=profileId&&!pc.autoSync;
      const retained=profileOnly?result.config:undefined;
      if(profileOnly){
        const profile=result.config.streamingProfiles?.[profileId];
        if(!profile)return;
        result.config={...remote,streamingProfiles:{...remote.streamingProfiles,[profileId]:profile}};
        if(equal(result.config,remote)){await accept(pc,cached,retained);break;}
      }
      validateConfig(result.config, current, local);
      const kinds = KINDS.filter(kind => !equal(result.config.controllers[kind],remote.controllers[kind]));
      const syncSource = result.config.controllerSync && kinds.length === 1 && !pc.restoreAll &&
        equal(base.controllers, remote.controllers) ? kinds[0] : undefined;
      const transaction = localId().replaceAll('-','');
      pc = await save({...pc, pendingPush:{id:transaction, submitted:profileOnly?result.config:local}});
      try {
        const generation = runtime.recoveryGeneration;
        const updated = await request(pc,'sync',{transaction, revision:current.revision,
          configuration:result.config, ...(syncSource ? {syncSource} : {})});
        if (paired.find(item => item.id === id)?.device !== device) return;
        learnHost(pc,updated,generation);
        await accept(profileOnly?pc:{...pc,restoreAll:false},cacheSnapshot(updated),retained);
        break;
      } catch (error) {
        if (error.status === 409 && error.code === 'revision_conflict' && tries < 2) continue;
        throw error;
      }
    }
    runtime.conflict = null;
    runtime.checkedAt = Date.now();
    if (id === selected && !automatic&&!profileId) done('Synchronization complete.');
    return true;
  } catch (error) {
    if (error.name === 'StalePCError') {
      connected=true;
      runtime.connection='Online';
      followupSync.add(id);
      return;
    }
    runtime.syncError = true;
    if (error.status === 401) {
      runtime.connection = 'Authentication required';
      runtime.controllerDevices = [];
      runtime.controllerBatteries = [];
      const saved = paired.find(item => item.id === id);
      if (saved?.device === device) await updateScopes(saved,[]).catch(() => {});
    }
    else if (!connected || error instanceof TypeError || error.name === 'AbortError' ||
        [403,426,503].includes(error.status)) {
      runtime.connection = 'Unreachable';
      runtime.controllerDevices = [];
      runtime.controllerBatteries = [];
    }
    throw error;
  } finally {
    inFlight.delete(id);
    finishSync();
    runtime.syncing = false;
    updates.changed();
    const again = followupSync.delete(id);
    if (paired.find(item => item.id === id)?.device === device) {
      if (['Synchronizing','Connecting','Online'].includes(runtime.connection))
        runtime.connection = navigator.onLine && connected ? 'Online' : 'Unreachable';
      if (id === selected) draw();
      if (again) queueAutoSync(id,0);
      if (!foregroundPending) scheduleRefresh(id,runtime.syncError ? 4_000 : 45_000);
    }
  }
}

function stopChangeMonitor() {
  state().media=null;
  delete state().volumeRevision;
  view.querySelector('.now-playing')?.remove();
  refreshVolume(view,null);
  changeMonitor?.abort();
  changeMonitor = null;
}

function mediaMode(pc) {
  if (!pc || document.hidden || !navigator.onLine || !pc.scopes.includes('control') ||
      state(pc.id).connection!=='Online' || !state(pc.id).nowPlaying) return '';
  if (route==='actions') return !viewChanged && view.querySelector('[data-action-category=audio][open] .system-volume')?'only':'';
  if (route!=='dashboard') return '';
  const {hidden}=dashboardLayout(pc);
  const volume=!hidden.includes('quick') && quickAccess(pc.quickAccess).includes('system-volume');
  if (hidden.includes('media')) return volume?'only':'';
  return volume?'both':'players';
}

function reconcileMedia(pc) {
  const mode=mediaMode(pc);
  const runtime=state();
  if (!mode) {
    runtime.media=null;
    if (runtime.connection!=='Online') runtime.restoreVolume?.clear();
  }
  if (mode===(changeMonitor?.media || '')) return;
  stopChangeMonitor();
  if (pc && runtime.connection==='Online') watchChanges(pc.id,runtime.cursor);
}

view.addEventListener('toggle',event=>{
  if (route==='actions' && event.target.matches('[data-action-category=audio]') && view.contains(event.target))
    reconcileMedia(current());
},true);

function renderMedia(runtime) {
  refreshVolume(view,runtime.media?.systemVolume);
  updateMedia(view.querySelector('.dash-panels'),current(),runtime,handlers);
}

function watchChanges(id, cursor) {
  const pc = current();
  const canWatch = pc?.scopes.some(scope => ['configuration','clipboard','control','remote-input','streaming','file-transfer'].includes(scope));
  if (id !== selected || !canWatch || !cursor || !navigator.onLine || document.visibilityState === 'hidden') return false;
  if (changeMonitor) return true;
  const controller = new AbortController();
  const opened = performance.now();
  changeMonitor = controller;
  const runtime=state(id);
  controller.media=mediaMode(pc);
  const extra=controller.media?'&media='+(runtime.media?.revision || '0')+
    (controller.media==='players'?'':'&volume='+controller.media):'';
  request(pc,'changes?since='+encodeURIComponent(cursor)+extra,undefined,fetch,controller.signal).then(reply => {
    if (changeMonitor !== controller) return;
    changeMonitor = null;
    if (controller.media && controller.media===mediaMode(current()) && selected===id && pc.device===current().device) {
      if (runtime.volumeRevision && reply.media && BigInt(reply.media.revision)<BigInt(runtime.volumeRevision)) {
        // Only one watch can predate the command. A restarted backend has a fresh revision seed.
        delete runtime.volumeRevision;
        watchChanges(id,cursor);
        return;
      }
      delete runtime.volumeRevision;
      const players=reply.media?.players || [];
      if (controller.media!=='only') {
        if (!players.some(p=>p.id===runtime.mediaChoice)) runtime.mediaChoice='';
        const previous=runtime.restoreVolume;
        runtime.restoreVolume=new Map(players.map(p=>[p.id,p.volume || previous?.get(p.id) || .5]));
      }
      const changed=runtime.media?.revision!==reply.media?.revision ||
        !equal(runtime.media?.systemVolume,reply.media?.systemVolume);
      runtime.media=reply.media && {...reply.media,received:performance.now()};
      if (!runtime.volumePending && (changed || players.length)) renderMedia(runtime);
    }
    if(reply.cursor!==cursor)void refreshSleepTimer(true);
    if (reply.cursor !== cursor && route === 'settings') state(id).wakeAttempt = 0;
    // An unchanged cursor is the long poll's heartbeat. Check reachability
    // and revisions before opening the next notification request.
    if (reply.cursor !== cursor) scheduleRefresh(id,180);
    else if (reply.media || performance.now()-opened >= 1000) watchChanges(id,cursor);
    else scheduleRefresh(id,45_000);
  }).catch(error => {
    if (changeMonitor !== controller) return;
    changeMonitor = null;
    if (controller.media && id===selected) {
      runtime.media=null;
      renderMedia(runtime);
    }
    // Older servers and busy watcher slots still support lightweight status checks.
    scheduleRefresh(id,error.status && error.status < 500 && error.status !== 401 ? 45_000 : 3_000);
  });
  return true;
}

function clearRefresh() {
  clearTimeout(pollTimer);
  pollTimer = pollDue = undefined;
}

function scheduleRefresh(id = selected, delay = 0) {
  if (!id || id !== selected || document.visibilityState === 'hidden' || !navigator.onLine) return;
  const due = Date.now()+delay;
  if (pollTimer !== undefined && pollDue <= due) return;
  clearRefresh();
  pollDue = due;
  pollTimer = setTimeout(() => { clearRefresh(); void foreground(); },delay);
}

function queueAutoSync(id = selected, delay = 180) {
  scheduleRefresh(id,delay);
}

async function foreground() {
  const pc = current();
  if (!pc || document.visibilityState === 'hidden' || !navigator.onLine) return;
  if (foregroundPending) {
    foregroundAgain = pc.id;
    return;
  }
  clearRefresh();
  foregroundPending = pc.id;
  const runtime = state(pc.id);
  try {
    try { await synchronize(pc.id,undefined,undefined,true); }
    catch (error) {
      if (error.status === 426) updates.backend(pc.endpoint,undefined,true);
    }
    if (pc.id === selected && runtime.connection === 'Online') {
      if (route === 'streaming' && hasStreaming(pc)) void loadCaptureDisplays(pc);
      else if (route === 'displays') void refreshConnected(pc);
      else if (route === 'devices-wake') void refreshDevicesWake(false, pc);
    }
  } finally {
    foregroundPending = undefined;
    const next = foregroundAgain;
    foregroundAgain = undefined;
    if (next) scheduleRefresh(next);
    if (pc.id === selected) {
      if (runtime.connection === 'Online') watchChanges(pc.id,runtime.cursor);
      runtime.failures = runtime.syncError ? (runtime.failures || 0)+1 : 0;
      const sessionWaiting = runtime.connection==='Online' && (route==='remote-input'||standalone) &&
        ['transition','unavailable'].includes(runtime.session);
      runtime.sessionRetries = sessionWaiting ? (runtime.sessionRetries||0)+1 : 0;
      scheduleRefresh(pc.id,runtime.failures
        ? Math.min(60_000,4_000*2**Math.min(runtime.failures-1,4))
        : sessionWaiting ? Math.min(15_000,1500*2**Math.min(runtime.sessionRetries-1,4)) : 45_000);
    }
  }
}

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
  if(displayEdit)newDisplay=false;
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
  if(!banner.hidden){
    const summary=(stale||runtime.timerUnknown?'Sleep Timer · ':'Sleep Timer active · ')+status;
    if(banner.textContent!==summary)banner.replaceChildren(icon('timer'),summary);
  }
  for (const label of document.querySelectorAll('#sleep-timer-remaining')) if(label.textContent!==status)label.textContent=status;
  for (const cancelBtn of document.querySelectorAll('#sleep-timer-cancel')) cancelBtn.disabled = !runtime.timerUnknown&&!active||runtime.timerWriting===true;
  for (const sel of document.querySelectorAll('#sleep-timer-action')) {
    if (sel.dataset.deadline!==String(runtime.sleepTimer)) {
      sel.dataset.deadline=String(runtime.sleepTimer);
      sel.value=runtime.sleepTimerAction || 'suspend';
    }
  }
}

document.getElementById('timer-banner').onclick=()=>{
  const pc=current();
  if(powerControlsAvailable(pc,state()))void quickPicker(pc,state(),handlers,'sleep-timer','Sleep Timer');
};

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
    const changed = runtime.timerUnknown !== !!info?.unknown || runtime.sleepTimer !== deadline || runtime.sleepTimerAction !== action;
    runtime.timerUnknown=!!info?.unknown;
    runtime.sleepTimer = deadline;
    runtime.sleepTimerAction = action;
    if (changed && route === 'actions') draw(true);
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
  companion: (pc,route,data)=>{
    if (pc.id!==selected || pc.device!==current()?.device) throw Error('Reconnect to this PC.');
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
    if (!pc || !pc.scopes.includes('control')) throw Error('Sleep timer requires Control permission.');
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
    syncSleepTimerElements(runtime);
    draw(true);
    completionNotice()(payload.cancel === true ? 'Sleep timer cancelled.' : 'Sleep timer set.');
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
  controller: kind => { if(kind===currentController||!leaveShortcutEditor())return; currentController = kind; newMapping = false; draw(true); },
  keyboardDefaults: safe(async () => {
    if (!confirm('Restore the default keyboard shortcuts on the PC?')) return;
    const id = selected;
    const result = await online('keyboard-defaults',{confirmed:true});
    await synchronize(id);
    if (id === selected) completionNotice({returnToTop:true})(result.message);
  }),
  defaults: safe(async () => {
    const page = pageRevision;
    const done = completionNotice({returnToTop:true});
    const pc = current();
    if (!confirm('Restore the default mappings for all controllers?')) return;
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
  addDisplay: () => { newDisplay = true; draw(true); bcmCompanion.reveal(view.querySelector('[data-new-editor]')); },
  cancelDisplay: () => { newDisplay = false; draw(true); },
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
    await save({...pc, displayInventory:inventory});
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
  shortcutsTab: next => { if(next===shortcutsSubtab||!leaveShortcutEditor())return; shortcutsSubtab = next === 'keyboard' ? 'keyboard' : 'controllers'; newMapping = false; draw(true); },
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
  apply: safe(async (name,pcId) => {
    const pc = current();
    if(!pc||pcId&&pc.id!==pcId)throw Error('The selected PC changed.');
    const local = state(pc.id);
    if (!canApplyDisplay(pc,local,name)) throw Error('Sync the saved profile before applying it.');
    const done = completionNotice({returnToTop:true});
    local.applyingProfile = name;
    updateDisplayControls();
    try {
      const response = await online('apply-display',{name,profile:pc.draft.displays[name],confirmed:true});
      done(response.message || 'Profile applied.');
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
      if(activeStream&&!activeStream.minimized)return quickPicker(current(),state(),handlers,'sleep-timer','Sleep Timer');
      history.pushState(null,'','#actions/power');
      readRoute();
      draw(true);
      document.querySelector('#sleep-timer-card button')?.focus({preventScroll:true});
      bcmCompanion.reveal(document.getElementById('sleep-timer-card'));
      return;
    }
    const done = completionNotice({returnToTop:true});
    const pc = current();
    if (action.clipboard === 'insert' || action.clipboard === 'read') {
      if(activeStream&&!activeStream.minimized){streamNotice('Use Keyboard & Clipboard in Streaming Settings.');return;}
      if (route !== 'clipboard') {
        history.pushState(null,'','#clipboard');
        readRoute();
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
    if (!confirm('Remove this PC and its stored configuration from this device? Revoke access in the Manager separately.')) return;
    const id = selected;
    await removePC(id);
    paired = paired.filter(pc => pc.id !== id);
    states.delete(id);
    const removingCurrent = selected === id;
    if (removingCurrent) {
      selected = paired[0]?.id || '';
      await putSetting('selected',selected);
    }
    draw(removingCurrent);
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
    if (!confirm('Replace this PC’s local configuration with the imported backup?')) return;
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

async function load() {
  const explicitDestination=!!location.hash;
  readRoute();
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
  window.addEventListener('popstate',()=>{ if (standalone) closePad(false); });
  window.addEventListener('hashchange', () => {
    closePad(false);
    if(readRoute()===false)return;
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
    if(!stream?.ready||stream.switching||stream.backgrounded)return;
    stream.backgrounded=true;
    const {pc,lease,inputId}=stream;
    void request(pc,'streaming-refresh',{lease,inputId,background:true}).catch(()=>{});
  }
  window.addEventListener('pagehide',() => {
    backgroundStream();
    // The host lease expires independently if this page never returns.
    clearTimeout(activeStream?.timer); remoteInputSession?.suspend('Paused while Remote is in the background.'); scanner?.abort(); stopChangeMonitor(); clearRefresh();
  });
  window.addEventListener('pageshow',() => { if(activeStream){clearTimeout(activeStream.timer);void keepStreaming(activeStream);} refreshOnReturn(); if (route==='remote-input'||standalone) remoteInputSession?.resume().catch(()=>{}); });
  window.addEventListener('focus',() => { refreshOnReturn(); if (route==='remote-input'||standalone) remoteInputSession?.resume().catch(()=>{}); });
  document.addEventListener('visibilitychange',() => {
    if(activeStream)syncPresentationMeter(activeStream);
    if(document.hidden)backgroundStream();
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
    if(runtime.sleepTimer*1000<=Date.now()&&!document.getElementById('timer-banner').hidden)void refreshSleepTimer(true);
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

load().catch(error => {
  view.replaceChildren(node('h1',{},'Remote'),
    node('p',{role:'status'},'Could not open the saved information. '+message(error)),
    node('div',{class:'toolbar'},node('button',{class:'btn',type:'button',onclick:() => location.reload()},'Try again'),
      node('button',{class:'btn',type:'button',onclick:openGuide},'Guide')));
});
