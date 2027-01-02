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
  if (keep && !await confirmCurrentPC('Keep the current display layout? Bazzite Companion will stop trying to restore the previous saved layout.')) return;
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
    remoteMic.onStreamingStopped();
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
