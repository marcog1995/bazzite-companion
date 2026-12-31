function go(target) {
  if (location.hash === '#' + target) return;
  location.hash = target;
}

async function leaveShortcutEditor(){
  const dirty=view.querySelectorAll('[data-editor-key][data-dirty]');
  if(dirty.length&&!await bcmCompanion.ask('Discard this unsaved editor?'))return false;
  for(const editor of dirty)delete editor.dataset.dirty;
  return true;
}

async function readRoute() {
  if((view.querySelector('[data-editor-key][data-dirty],.sp-dialog[open],[data-automations] [data-editing="true"]')||
      document.querySelector('.sp-dialog[open]')) &&
      !await bcmCompanion.ask('Discard this unsaved editor?')){
    history.replaceState(null,'','#'+route+(actionCategory?'/'+encodeURIComponent(actionCategory):''));
    return false;
  }
  document.querySelector('.sp-dialog[open],.display-question[open]')?.close();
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
  if (hash !== 'streaming' && activeStream?.pipActive && !activeStream.minimized) {
    activeStream.minimized=true;
    activeStream.pad?.reset();
    activeStream.padSend?.editing(true);
    updateStreaming();
  }
  if (hash !== 'streaming' && !activeStream?.minimized && !activeStream?.pipActive) stopStreaming();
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
