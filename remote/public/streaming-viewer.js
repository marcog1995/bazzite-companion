import {StreamingKeyboard} from './streaming-keyboard.js';
import {viewerInput} from './streaming-input.js';

// Decoded frame progress is independent of scene brightness or content.
export function playbackState(video,probe){
  if(!video||video.readyState<2||!video.videoWidth||video.paused||video.ended)return 'waiting';
  const quality=video.getVideoPlaybackQuality?.();
  const frames=quality?.totalVideoFrames?quality.totalVideoFrames-quality.droppedVideoFrames:
    video.webkitDecodedFrameCount||video.currentTime;
  if(!(frames>0)||frames===probe.frames)return 'waiting';
  probe.frames=frames;
  return 'playing';
}

function fullscreenElement() {
  return document.fullscreenElement || document.webkitFullscreenElement || document.webkitCurrentFullScreenElement;
}

function immersive(stage, enabled) {
  if(stage.classList.contains('streaming-immersive')!==enabled){
    stage.classList.toggle('streaming-immersive',enabled);
    stage.dispatchEvent(new Event('streaming-mode-change'));
  }
  updateFullscreenLabel(stage);
}

function updateFullscreenLabel(stage) {
  const button = stage.querySelector('#streaming-fullscreen');
  if (!button) return;
  const active = fullscreenElement() === stage || stage.classList.contains('streaming-immersive');
  button.lastChild.textContent = active ? 'Exit Fullscreen' : 'Fullscreen';
  button.setAttribute('aria-pressed',String(active));
}

export function exitStreamingFullscreen(stage) {
  if (!stage) return;
  immersive(stage,false);
  if (fullscreenElement() !== stage) return;
  const exit = document.exitFullscreen || document.webkitExitFullscreen || document.webkitCancelFullScreen;
  if (exit) Promise.resolve(exit.call(document)).catch(() => {});
}

export function toggleStreamingFullscreen(stage) {
  if (fullscreenElement() === stage || stage.classList.contains('streaming-immersive')) {
    exitStreamingFullscreen(stage);
    return;
  }
  // Use the entire usable viewport immediately, including while the native
  // fullscreen request is being processed.
  immersive(stage,true);
  const enter = (document.fullscreenEnabled !== false && stage.requestFullscreen) ||
    (document.webkitFullscreenEnabled !== false && (stage.webkitRequestFullscreen || stage.webkitRequestFullScreen));
  if (!enter) return;
  try {
    const result = enter.call(stage);
    // The fallback is already active. A delayed result must not reopen an
    // immersive viewer the user has since closed.
    if (result?.then) result.then(()=>{
      if(stage.hidden||!stage.isConnected||!stage.classList.contains('streaming-immersive'))
        exitStreamingFullscreen(stage);
    }).catch(()=>{});
  } catch { /* The browser can decline fullscreen; keep the visible viewport. */ }
}

export function trackStreamingViewport(stage, signal, keyboardDismissed) {
  const viewport = window.visualViewport;
  const keyboard = navigator.virtualKeyboard;
  const previous = keyboard?.overlaysContent;
  if (typeof previous === 'boolean') keyboard.overlaysContent = true;
  let fullHeight = 0, fullWidth=0, fullTop=0, fullLeft=0, lastWidth = 0, covered = false, frame, geometry;
  let settle = [];
  const setGeometry = (name,value) => {
    const key='--streaming-'+name, pixels=value+'px';
    if(stage.style.getPropertyValue(key)!==pixels)stage.style.setProperty(key,pixels);
  };
  const update = () => {
    const width = document.documentElement.clientWidth || innerWidth;
    const layoutHeight = document.documentElement.clientHeight || innerHeight;
    let visibleHeight = viewport?.height || layoutHeight;
    let visibleWidth = viewport?.width || width;
    // Rotation and fullscreen can update the layout viewport before the
    // visual viewport. An old rectangle cannot fit the new layout. Use the
    // current layout until the visual viewport reports coherent dimensions.
    if (!(viewport?.scale > 0 && viewport.scale < 1) &&
        (visibleWidth > width+1 || visibleHeight > layoutHeight+1)) {
      visibleWidth=width;visibleHeight=layoutHeight;
    }
    const visibleTop = Math.min(Math.max(0,viewport?.offsetTop || 0),Math.max(0,layoutHeight-visibleHeight));
    const visibleLeft = Math.min(Math.max(0,viewport?.offsetLeft || 0),Math.max(0,width-visibleWidth));
    const orientationChanged = Math.abs(width-lastWidth) > 40;
    const active = stage.classList.contains('streaming-keyboard-open')||stage.hasAttribute('data-manual-keyboard');
    const overlayHeight = keyboard?.boundingRect?.height || 0;
    if (!active || !fullHeight) {
      fullHeight = visibleHeight;
      fullWidth=visibleWidth;
      fullTop=visibleTop;
      fullLeft=visibleLeft;
      covered = false;
    } else if (orientationChanged) {
      // On resize-content browsers the layout height may already exclude the
      // keyboard. The previous width approximates the new unoccluded height.
      const resizedLayout = covered && !overlayHeight && layoutHeight <= visibleHeight+1;
      fullHeight = Math.max(layoutHeight,visibleHeight,resizedLayout ? lastWidth : 0);
      fullWidth=visibleWidth;
      fullTop=fullLeft=0;
    }
    lastWidth = width;
    if (active && (overlayHeight > 0 || fullHeight-visibleHeight > 75)) covered = true;
    else if (active && covered && !orientationChanged && visibleHeight >= fullHeight-42) {
      covered = false;
      keyboardDismissed();
      fullHeight=visibleHeight;fullWidth=visibleWidth;fullTop=visibleTop;fullLeft=visibleLeft;
    }
    setGeometry('width',fullWidth||width);
    setGeometry('height',fullHeight);
    setGeometry('top',fullTop);
    setGeometry('left',fullLeft);
    const bounds = stage.getBoundingClientRect();
    const top=Math.max(0,visibleTop-bounds.top);
    const left=Math.max(0,visibleLeft-bounds.left);
    const right=Math.max(0,bounds.right-visibleLeft-visibleWidth);
    const overlay=Math.max(0,Math.min(bounds.bottom,visibleTop+visibleHeight-overlayHeight)-bounds.top-top);
    setGeometry('overlay-top',top);
    setGeometry('overlay-left',left);
    setGeometry('overlay-right',right);
    setGeometry('overlay-height',overlay);
    const next=[bounds.width,bounds.height,bounds.top,bounds.left,top,left,right,overlay,active].join(':');
    if(next!==geometry){geometry=next;stage.dispatchEvent(new Event('streaming-viewport'));}
  };
  const resize = () => {
    cancelAnimationFrame(frame);
    frame = requestAnimationFrame(update);
  };
  const rotate = () => {
    resize();
    // Browser chrome, safe areas and viewport dimensions can settle in
    // different frames, including without a final resize event. Each check
    // reads live geometry. A newer transition cancels the previous checks.
    settle.forEach(clearTimeout);
    settle = [160,400,1000].map(delay=>setTimeout(resize,delay));
  };
  let nativeFull=false;
  const full = () => {
    const entered=fullscreenElement()===stage;
    if(nativeFull&&!entered)immersive(stage,false);
    nativeFull=entered;updateFullscreenLabel(stage);rotate();
  };
  viewport?.addEventListener('resize',rotate,{signal});
  viewport?.addEventListener('scroll',resize,{signal});
  window.addEventListener('resize',rotate,{signal});
  window.addEventListener('orientationchange',rotate,{signal});
  keyboard?.addEventListener('geometrychange',resize,{signal});
  document.addEventListener('fullscreenchange',full,{signal});
  document.addEventListener('webkitfullscreenchange',full,{signal});
  window.addEventListener('pageshow',rotate,{signal});
  document.addEventListener('visibilitychange',()=>{if(!document.hidden)rotate();},{signal});
  stage.addEventListener('streaming-mode-change',rotate,{signal});
  stage.addEventListener('keyboard-visibility',resize,{signal});
  signal.addEventListener('abort',() => {
    if (typeof previous === 'boolean') keyboard.overlaysContent = previous;
    cancelAnimationFrame(frame);
    settle.forEach(clearTimeout);
    for(const name of ['width','height','top','left','overlay-top','overlay-left','overlay-right','overlay-height'])
      stage.style.removeProperty('--streaming-'+name);
  },{once:true});
  update();
}

function controlsShortcut(event) {
  return event.ctrlKey && event.shiftKey && !event.altKey && !event.metaKey && event.code === 'F10';
}

import {trackStreamingControls as createControls} from './streaming-controls.js';
export function trackStreamingControls(...args){return createControls(...args);}
const clamp=(value,min,max)=>Math.min(Math.max(value,min),max);

export function clampView(position,width,height,imageWidth,imageHeight,visibleTop,visibleHeight,zoom=1){
  const fit=Math.min(width/(imageWidth||width),height/(imageHeight||height));
  const w=(imageWidth||width)*fit*zoom, h=(imageHeight||height)*fit*zoom;
  const maxX=Math.max(0,(w-width)/2), maxY=Math.max(0,(h-visibleHeight)/2);
  const centerY=visibleTop+visibleHeight/2-height/2;
  return {x:clamp(position.x,-maxX,maxX),y:h<=visibleHeight?centerY:clamp(position.y,centerY-maxY,centerY+maxY)};
}

export function streamingPan(stage,signal,controls){
  const pad=stage.querySelector('#streaming-pan');
  const button=stage.querySelector('#streaming-move');
  const reset=stage.querySelector('#streaming-reset-view');
  let frame,video,active=false,x=0,y=0,zoom=1,pointers=new Map(),pinch,changed=false;
  function fit(){
    if(!frame?.contentDocument)return;
    const area=frame.getBoundingClientRect();
    if(!area.width||!area.height)return;
    ({x,y}=clampView({x,y},area.width,area.height,video?.videoWidth,video?.videoHeight,0,area.height,zoom));
    const root=frame.contentDocument.documentElement;
    root.style.setProperty('--view-x',x+'px');
    root.style.setProperty('--view-y',y+'px');
    root.style.setProperty('--view-zoom',String(zoom));
    const value=stage.querySelector('#streaming-zoom-level');
    if(value)value.textContent=Math.round(zoom*100)+'%';
    const modified=zoom!==1||Math.abs(x)>.5||Math.abs(y)>.5;
    if(reset)reset.hidden=!modified;
    if(modified!==changed){changed=modified;controls.refresh();}
  }
  function setMode(value){
    active=value; pad.hidden=!active; pointers.clear();pinch=null;
    stage.classList.toggle('streaming-moving',active);
    button?.setAttribute('aria-pressed',String(active));
    stage.dispatchEvent(new Event('input-mode-change'));
  }
  function toggle(){setMode(!active);if(active)controls.close();}
  function center(){zoom=1;x=y=0;setMode(false);fit();}
  function resize(value,point){
    const next=clamp(value,1,4),factor=next/zoom;
    const bounds=frame?.getBoundingClientRect();
    if(bounds){
      const cx=(point?.x??(bounds.left+bounds.width/2))-bounds.left-bounds.width/2;
      const cy=(point?.y??(bounds.top+bounds.height/2))-bounds.top-bounds.height/2;
      x=cx+(x-cx)*factor;y=cy+(y-cy)*factor;
    }
    zoom=next;fit();
  }
  pad.addEventListener('pointerdown',event=>{
    if(event.button!==0)return;
    event.preventDefault();
    pointers.set(event.pointerId,{x:event.clientX,y:event.clientY});
    if(pointers.size===2){
      const [a,b]=pointers.values();
      pinch={distance:Math.max(1,Math.hypot(a.x-b.x,a.y-b.y)),zoom};
    }
    try{pad.setPointerCapture(event.pointerId);}catch{}
  },{signal});
  pad.addEventListener('pointermove',event=>{
    const old=pointers.get(event.pointerId);if(!old)return;
    const point={x:event.clientX,y:event.clientY};
    pointers.set(event.pointerId,point);
    if(pinch&&pointers.size===2){
      const [a,b]=pointers.values();
      resize(pinch.zoom*Math.hypot(a.x-b.x,a.y-b.y)/pinch.distance,{x:(a.x+b.x)/2,y:(a.y+b.y)/2});
    }else if(pointers.size===1){x+=point.x-old.x;y+=point.y-old.y;fit();}
  },{signal});
  for(const type of ['pointerup','pointercancel','lostpointercapture'])
    pad.addEventListener(type,event=>{pointers.delete(event.pointerId);pinch=null;},{signal});
  pad.addEventListener('contextmenu',event=>event.preventDefault(),{signal});
  stage.addEventListener('streaming-viewport',fit,{signal});
  signal.addEventListener('abort',center,{once:true});
  return {toggle,center,zoomIn:()=>resize(zoom*1.25),zoomOut:()=>resize(zoom/1.25),get active(){return active;},get modified(){return changed;},
    attach(viewer,viewerSignal){
      frame=viewer;
      const doc=frame.contentDocument;
      const readVideo=()=>{
        const next=doc.querySelector('video.video-stream');
        if(next!==video){video?.removeEventListener('resize',fit);video=next;video?.addEventListener('resize',fit,{signal:viewerSignal});}
        fit();
      };
      const observer=new MutationObserver(readVideo);
      observer.observe(doc.body,{subtree:true,childList:true});
      viewerSignal.addEventListener('abort',()=>observer.disconnect(),{once:true});
      readVideo();
    }};
}

function bindViewerTools(frame, stage, controls, signal) {
  const doc = frame.contentDocument;
  const source = doc.getElementById('sidebar-parent');
  if (!source) return;
  const render = () => {
    for(const [name,id] of [['Send Keycode','streaming-send-keycode'],['Lock Mouse','streaming-lock-mouse']]){
      const target=stage.querySelector('#'+id);
      const button=[...source.querySelectorAll('.sidebar-stream-buttons button')].find(item=>item.textContent.trim()===name);
      if(!target)continue;
      target.hidden=!button||(name==='Lock Mouse'&&!doc.documentElement.requestPointerLock);
      target.disabled=!!button?.disabled;
      target.onclick=button?()=>{controls.close();button.click();}:null;
    }
  };
  const observer = new MutationObserver(render);
  observer.observe(source,{subtree:true,childList:true,attributeFilter:['disabled','class'],characterData:true});
  signal.addEventListener('abort',()=>observer.disconnect(),{once:true});
  render();
}

export function attachStreamingViewer(frame, handlers) {
  const doc = frame.contentDocument;
  if (!doc?.getElementById('root')) return;
  const style = doc.createElement('style');
  // Moonlight calculates absolute pointer and touch coordinates from this
  // element's rectangle corrected for the decoded track's actual aspect ratio.
  style.textContent = `
    html,body,#root,.video-stream {background:#000!important;border:0!important;
      margin:0!important;padding:0!important;border-radius:0!important;box-shadow:none!important}
    html,body {overflow:hidden;overscroll-behavior:none;touch-action:none}
    html,body,#root,#root * {user-select:none;-webkit-user-select:none;-webkit-touch-callout:none;-webkit-user-drag:none}
    input,textarea,[contenteditable=true] {user-select:text!important;-webkit-user-select:text!important;-webkit-touch-callout:default!important}
    .video-stream,canvas.video-stream {
      position:fixed;inset:0;transform:translate(var(--view-x,0px),var(--view-y,0px)) scale(var(--view-zoom,1));width:100%;height:100%;
      max-width:none;max-height:none;object-fit:contain;
    }
    #sidebar-root,.video-stats {display:none!important}
    html:not(.bcm-browser-pointer) #input,html:not(.bcm-browser-pointer) .video-stream {cursor:none!important}
    html.bcm-browser-pointer #input,html.bcm-browser-pointer .video-stream {cursor:default!important}
    .stream-keyboard-native button {display:none!important}
    .bcm-keyboard-proxy {
      position:fixed;top:8px;left:8px;width:2px;height:2px;margin:0;padding:0;
      min-width:0;min-height:0;font-size:16px;opacity:.01;pointer-events:none;
    }
  `;
  doc.head.append(style);
  const editable=target=>target?.closest?.('textarea,input,select,[contenteditable=true]');
  for(const type of ['contextmenu','selectstart','dragstart'])
    doc.addEventListener(type,event=>{if(!editable(event.target))event.preventDefault();},{capture:true,signal:handlers.signal});
  doc.addEventListener('pointerdown',event=>{
    if(editable(event.target))return;
    const selection=doc.getSelection();
    if(selection&&!selection.isCollapsed&&!editable(selection.anchorNode?.parentElement))selection.removeAllRanges();
  },{capture:true,signal:handlers.signal});
  const input=viewerInput(frame,handlers.signal,()=>handlers.inputChanged?.(),handlers.blockTouch);
  const cursor=()=>doc.documentElement.classList.toggle('bcm-browser-pointer',handlers.cursor?.()==='browser');
  cursor();
  handlers.stage?.addEventListener('cursor-preference',cursor,{signal:handlers.signal});
  handlers.stage?.addEventListener('input-mode-change',()=>input.release(),{signal:handlers.signal});
  handlers.stage?.addEventListener('streaming-viewport',()=>input.cancelPointer(),{signal:handlers.signal});
  const blockTouch=()=>handlers.blockTouch?.();
  const consume=e=>{e.preventDefault();e.stopImmediatePropagation();};
  for(const type of ['touchstart','touchmove','touchend','touchcancel'])
    doc.addEventListener(type,e=>{if(blockTouch())consume(e);},{capture:true,passive:false,signal:handlers.signal});
  for(const type of ['mousedown','mousemove','mouseup','click','contextmenu'])
    doc.addEventListener(type,e=>{if(blockTouch()&&input.syntheticMouse(e))consume(e);},{capture:true,signal:handlers.signal});
  bindViewerTools(frame,handlers.stage,handlers.controls,handlers.signal);
  // The pinned viewer reports final transport failure in this connection
  // dialog. Observe that result instead of leaving an inert "Connecting" UI.
  const modalParent=doc.getElementById('modal-parent');
  if(modalParent){
    const connectionResult=()=>{
      const message=modalParent.querySelector('.modal-video-connect > p')?.textContent||'';
      if(message.includes('Tried all configured transport options but no connection was possible')){
        connectionObserver.disconnect();handlers.failure?.('WebRTC could not establish a connection. Check the PC connection and try again.',true);
      }else if(message.includes('The stream connection was lost')){
        connectionObserver.disconnect();handlers.failure?.('The video connection was interrupted.',false);
      }
    };
    const connectionObserver=new MutationObserver(connectionResult);
    connectionObserver.observe(modalParent,{subtree:true,childList:true,characterData:true});
    handlers.signal.addEventListener('abort',()=>connectionObserver.disconnect(),{once:true});
    connectionResult();
  }

  const take = event => {
    event.preventDefault();
    event.stopImmediatePropagation();
  };
  const keyboard = new StreamingKeyboard(doc,{
    send:handlers.send, state:handlers.keyboardState, error:handlers.keyboardError, signal:handlers.signal,
    forward:event => {
      if(input.physical(event))return;
      doc.getElementById('input')?.dispatchEvent(new frame.contentWindow.KeyboardEvent(event.type,{
        key:event.key,code:event.code,bubbles:true,cancelable:true,altKey:event.altKey,ctrlKey:event.ctrlKey,
        shiftKey:event.shiftKey,metaKey:event.metaKey,
      }));
    },
  });
  doc.addEventListener('focusin',event => {
    if (!event.target.matches('.stream-keyboard-native textarea')) return;
    doc.querySelector('.stream-keyboard-native button')?.click();
    if (!keyboard.active) handlers.keyboard();
  },{capture:true,signal:handlers.signal});
  for (const name of ['beforeinput','input','compositionend']) {
    doc.addEventListener(name,event => {
      if (event.target.matches('.stream-keyboard-native textarea')) take(event);
    },{capture:true,signal:handlers.signal});
  }
  doc.addEventListener('paste',event => {
    if(event.target===keyboard.input)return;
    take(event);
  },{capture:true,signal:handlers.signal});
  doc.addEventListener('beforeinput',event=>{
    if(handlers.controls.settingsOpen&&event.target===keyboard.input)take(event);
  },{capture:true,signal:handlers.signal});
  let controlsKey = false, overlayEscape = false;
  for (const type of ['keydown','keyup']) {
    doc.addEventListener(type,event => {
      if(handlers.controls.settingsOpen&&event.code!=='Escape'){take(event);return;}
      if (input.physical(event)) {take(event);return;}
      if (controlsShortcut(event) || (controlsKey && event.code === 'F10')) {
        controlsKey = type === 'keydown';
        take(event);
        if (type === 'keydown' && !event.repeat) handlers.controls.toggle(true);
      } else if (event.code === 'Escape' && (overlayEscape || (type === 'keydown' && handlers.escape()))) {
        overlayEscape = type === 'keydown';
        take(event);
      } else if (event.code === 'F11') {
        // Upstream reserves physical F11 for browser fullscreen. Its normal
        // key lookup accepts the key name when no physical code is specified.
        take(event);
        doc.getElementById('input')?.dispatchEvent(new frame.contentWindow.KeyboardEvent(type,{
          key:'F11',bubbles:true,cancelable:true,altKey:event.altKey,ctrlKey:event.ctrlKey,
          shiftKey:event.shiftKey,metaKey:event.metaKey,
        }));
      }
    },{capture:true,signal:handlers.signal});
  }
  const overlayPointers = new Set();
  for (const type of ['pointerdown','pointermove','pointerup','pointercancel']) {
    doc.addEventListener(type,event => {
      if (type === 'pointerdown') {
        // Only the video surface reaches this listener. Gamepad buttons live
        // in the parent and own their pointers. A blank-video touch may reveal
        // controls even with the pad enabled, while remaining blocked as input.
        handlers.revealPad?.();
        handlers.controls.reveal?.();
        if (handlers.controls.close()) overlayPointers.add(event.pointerId);
      }
      const blocked=event.pointerType==='touch'&&blockTouch();
      if (!blocked&&!overlayPointers.has(event.pointerId)) return;
      if (type === 'pointerup' || type === 'pointercancel') overlayPointers.delete(event.pointerId);
      take(event);
    },{capture:true,signal:handlers.signal});
  }
  keyboard.viewerInput=input;
  return keyboard;
}

// Sample deltas on the active inbound video stream, never infer loss from frame rate.
export function connectionQuality(state,prior,row,rtt) {
  if (!prior || prior.id!==row.id || row.timestamp-prior.timestamp<1000) return !!state.poor;
  const received=row.packetsReceived-prior.packetsReceived;
  const lost=Math.max(0,row.packetsLost-prior.packetsLost);
  const loss=received+lost>=40 ? lost/(received+lost) : 0;
  const bad=loss>=.05 || rtt>=.35 || row.jitter>=.08;
  const severe=loss>=.2||rtt>=.8||row.jitter>=.2;
  state.severeSamples=severe?(state.severeSamples||0)+1:0;
  if(state.severeSamples>=2)state.severe=true;
  const good=loss<.02 && !(rtt>.22) && !(row.jitter>.05);
  state.bad=bad?(state.bad||0)+1:0;
  state.good=good?(state.good||0)+1:0;
  if (state.bad>=2) state.poor=true;
  if (state.good>=3) {state.poor=false;state.severe=false;}
  return !!state.poor;
}

export function videoEnded(state,peer,video,now) {
  const tracks=video?.srcObject?.getVideoTracks?.() || [];
  const ended=video?.ended || video?.error || (tracks.length && tracks.every(t=>t.readyState==='ended'));
  const links=[peer?.connectionState,peer?.iceConnectionState];
  const terminal=ended || links.includes('closed');
  if (!terminal && !links.some(link=>link==='failed' || link==='disconnected')) {
    state.failedSince=null;
    return false;
  }
  state.failedSince??=now;
  return now-state.failedSince>=(terminal?5000:20000);
}
