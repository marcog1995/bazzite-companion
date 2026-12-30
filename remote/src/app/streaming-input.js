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
