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
    if(await readRoute()===false){stopStreaming();return;}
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
      confirmDisconnect:async()=>await bcmCompanion.ask('Stop streaming?')&&activeStream===stream,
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
