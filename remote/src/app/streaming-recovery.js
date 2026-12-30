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
