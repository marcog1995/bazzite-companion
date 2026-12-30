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
