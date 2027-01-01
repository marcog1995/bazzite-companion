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
    runtime.sleepTimerOrigin=data.sleepTimerOrigin==='automation'?'automation':'manual';
    runtime.sleepTimerMinutes=Number.isInteger(data.sleepTimerMinutes)?data.sleepTimerMinutes:null;
    runtime.sleepTimerOwnerLabel=runtime.sleepTimerOrigin==='automation'&&typeof data.sleepTimerOwnerLabel==='string'?data.sleepTimerOwnerLabel:null;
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
