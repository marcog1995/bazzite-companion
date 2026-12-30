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
  const standard=document.fullscreenEnabled!==false&&stage.requestFullscreen;
  const enter = standard ||
    (document.webkitFullscreenEnabled !== false && (stage.webkitRequestFullscreen || stage.webkitRequestFullScreen));
  if (!enter) return;
  try {
    const result = standard?enter.call(stage,{navigationUI:'hide'}):enter.call(stage);
    // The fallback is already active. A delayed result must not reopen an
    // immersive viewer the user has since closed.
    if (result?.then) return result.then(()=>{
      if(stage.hidden||!stage.isConnected||!stage.classList.contains('streaming-immersive'))
        exitStreamingFullscreen(stage);
    }).catch(()=>{});
  } catch { /* The browser can decline fullscreen; keep the visible viewport. */ }
}

const areaSides=['top','bottom','left','right'];
// Four standard touch targets plus their surrounding spacing.
export const minimumAreaEdge=192;
const marginValue=value=>Number.isFinite(Number(value))?Math.max(0,Math.round(Number(value))):0;
const margins=value=>Object.fromEntries(areaSides.map(side=>[side,marginValue(value?.[side])]));
export function displayAreaPreference(value){
  return {mode:['full','custom'].includes(value?.mode)?value.mode:'safe',
    portrait:margins(value?.portrait),landscape:margins(value?.landscape)};
}

const rectangle=(left,top,width,height)=>({left,top,width,height,right:left+width,bottom:top+height});
function intersect(a,b){
  const left=Math.max(a.left,b.left),top=Math.max(a.top,b.top);
  return rectangle(left,top,Math.max(0,Math.min(a.right,b.right)-left),Math.max(0,Math.min(a.bottom,b.bottom)-top));
}
export function viewportRectangle(layout,viewport,dynamic,occluded=false){
  const {width,height}=layout;
  if(!viewport)return dynamic?rectangle(0,0,Math.min(width,dynamic.width||width),Math.min(height,dynamic.height||height)):layout;
  const zoomed=viewport.scale>0&&Math.abs(viewport.scale-1)>.01;
  let visibleWidth=viewport.width||width,visibleHeight=viewport.height||height;
  // CSS dynamic viewport units are independent of VisualViewport event order.
  // At normal scale, use their current dimensions to reject stale rotation or
  // browser chrome measurements. The visual viewport owns zoom and keyboard
  // occlusion, where a smaller rectangle is intentional.
  if(!zoomed&&!occluded){
    const dynamicWidth=Math.min(width,dynamic?.width||width);
    const dynamicHeight=Math.min(height,dynamic?.height||height);
    if(dynamic&&(dynamicWidth>dynamicHeight)===(width>height)){
      visibleWidth=dynamicWidth;visibleHeight=dynamicHeight;
    }else if((visibleWidth>visibleHeight)!==(width>height)||visibleWidth>width+1||visibleHeight>height+1){
      visibleWidth=width;visibleHeight=height;
    }
  }
  visibleWidth=Math.min(width,visibleWidth);visibleHeight=Math.min(height,visibleHeight);
  const left=clamp(viewport.offsetLeft||0,0,Math.max(0,width-visibleWidth));
  const top=clamp(viewport.offsetTop||0,0,Math.max(0,height-visibleHeight));
  return rectangle(left,top,visibleWidth,visibleHeight);
}

// A coherent visual viewport is the visible rectangle, even when a CSS
// dynamic viewport still reports the larger layout from before browser UI
// appeared. Never borrow dimensions from one report and offsets from another.
export function captureViewportRectangle(layout,viewport,dynamic,occluded=false){
  const orientation=(width,height)=>Math.sign(width-height);
  const current=orientation(layout.width,layout.height);
  const fallback=dynamic&&orientation(dynamic.width,dynamic.height)===current?dynamic:null;
  // The CSS probe measures viewport dimensions. Its client rectangle origin
  // can move with the document scroll while browser chrome is changing.
  const measured=fallback?intersect(layout,rectangle(layout.left,layout.top,
    fallback.width,fallback.height)):layout;
  const css=measured.width&&measured.height?measured:layout;
  if(!viewport)return css;
  if(occluded||Math.abs((viewport.scale||1)-1)>.01)return viewportRectangle(layout,viewport,dynamic,occluded);
  const coherent=viewport.width>0&&viewport.height>0&&viewport.width<=layout.width+1&&
    viewport.height<=layout.height+1&&orientation(viewport.width,viewport.height)===current;
  if(coherent){
    const visual=viewportRectangle(layout,viewport,null,false);
    // Use a smaller CSS rectangle only if it lies within the coherent visual
    // rectangle. Different origins must not subtract browser-reserved space twice.
    if(css.left>=visual.left&&css.top>=visual.top&&css.right<=visual.right&&css.bottom<=visual.bottom&&
        (css.width<visual.width-1||css.height<visual.height-1))return css;
    return visual;
  }
  // During rotation the old visual rectangle can belong to the other axis.
  // Use one complete current CSS rectangle, without its obsolete offsets.
  return css;
}

export function readStreamingViewport(occluded=false,capture=false){
  const root=document.documentElement;
  const layout=rectangle(0,0,root.clientWidth||innerWidth,root.clientHeight||innerHeight);
  const dynamic=CSS.supports('height','100dvh')?document.getElementById('viewport-measure')?.getBoundingClientRect():null;
  const visible=(capture?captureViewportRectangle:viewportRectangle)(layout,window.visualViewport,dynamic,occluded);
  const style=getComputedStyle(root);
  const insets=Object.fromEntries(areaSides.map(side=>[side,Math.max(0,parseFloat(style.getPropertyValue('--streaming-safe-'+side))||0)]));
  return {layout,visible,insets};
}

// Keep enough room for the streaming controls and the minimum virtual mode.
// Shrinking a window temporarily constrains saved margins without overwriting them.
export function customMargins(bounds,value,changed){
  const result=margins(value);
  for(const [first,second,size] of [['top','bottom',bounds.height],['left','right',bounds.width]]){
    const available=Math.max(0,Math.floor(size)-minimumAreaEdge);
    const priority=changed===first?second:first;
    const other=priority===first?second:first;
    result[priority]=Math.min(result[priority],available);
    result[other]=Math.min(result[other],available-result[priority]);
  }
  return result;
}

export function streamingDisplayArea(bounds,layout,insets,preference,orientation=layout.width>layout.height?'landscape':'portrait'){
  const prefs=displayAreaPreference(preference);
  // Safe-area values describe edges of the layout viewport. Intersect with
  // the available rectangle so an already excluded edge is never added twice.
  const left=insets.left?Math.max(bounds.left,insets.left):bounds.left;
  const top=insets.top?Math.max(bounds.top,insets.top):bounds.top;
  const right=insets.right?Math.min(bounds.right,layout.right-insets.right):bounds.right;
  const bottom=insets.bottom?Math.min(bounds.bottom,layout.bottom-insets.bottom):bounds.bottom;
  const safe=rectangle(left,top,Math.max(0,right-left),Math.max(0,bottom-top));
  const safeBounds=safe.width&&safe.height?safe:bounds;
  const custom=customMargins(bounds,prefs[orientation]);
  const usable=prefs.mode==='safe'?safeBounds:prefs.mode==='custom'?
    rectangle(bounds.left+custom.left,bounds.top+custom.top,bounds.width-custom.left-custom.right,bounds.height-custom.top-custom.bottom):bounds;
  return {bounds,layout,insets,usable,controls:safeBounds,orientation,custom};
}

// Rotate the same measured rectangle and safe edges for setup and capture.
export function configuredArea(source,preference,orientation){
  const {bounds:b,layout:l,insets:i}=source;
  const physical=l.width>l.height?'landscape':'portrait';
  if(!orientation||orientation==='auto'||physical===orientation)
    return streamingDisplayArea(b,l,i,preference,physical);
  const landscape=orientation==='landscape';
  const bounds=rectangle(landscape?b.top:l.height-b.bottom,landscape?l.width-b.right:b.left,b.height,b.width);
  const insets=landscape?{top:i.right,right:i.bottom,bottom:i.left,left:i.top}:
    {top:i.left,right:i.top,bottom:i.right,left:i.bottom};
  return streamingDisplayArea(bounds,rectangle(0,0,l.height,l.width),insets,preference,orientation);
}

export function virtualDisplayDimensions(viewport,size,orientation='auto',automatic=false){
  let dimensions=automatic?[viewport.width,viewport.height]:[...size];
  if(orientation==='auto')orientation=viewport.width>=viewport.height?'landscape':'portrait';
  if(orientation==='portrait'&&dimensions[0]>dimensions[1]||orientation==='landscape'&&dimensions[0]<dimensions[1])dimensions.reverse();
  if(automatic){
    const [width,height]=dimensions;
    const factor=Math.min(viewport.dpr,3840/width,2160/height,Math.sqrt(3840*2160/(width*height)));
    dimensions=dimensions.map(side=>8*Math.floor(side*factor/8));
  }
  return dimensions;
}

// Use the same event sources before and during capture. Layout and visual
// viewport events may arrive in different orders, especially after rotation.
export function watchStreamingViewport(update,signal){
  let frame;
  const resize=()=>{
    cancelAnimationFrame(frame);
    frame=requestAnimationFrame(()=>{if(!signal?.aborted)update();});
  };
  const options={signal};
  window.visualViewport?.addEventListener('resize',resize,options);
  window.visualViewport?.addEventListener('scroll',resize,options);
  window.addEventListener('resize',resize,options);
  window.addEventListener('orientationchange',resize,options);
  screen.orientation?.addEventListener?.('change',resize,options);
  window.addEventListener('pageshow',resize,options);
  document.addEventListener('visibilitychange',()=>{if(!document.hidden)resize();},options);
  const observer=new ResizeObserver(resize);
  observer.observe(document.documentElement);
  const measure=document.getElementById('viewport-measure');
  if(measure)observer.observe(measure);
  signal?.addEventListener('abort',()=>{cancelAnimationFrame(frame);observer.disconnect();},{once:true});
  return resize;
}

export function trackStreamingViewport(stage, signal, keyboardDismissed, preference=()=>undefined, orientation=()=>'auto') {
  const keyboard = navigator.virtualKeyboard;
  const previous = keyboard?.overlaysContent;
  if (typeof previous === 'boolean') keyboard.overlaysContent = true;
  let fullHeight = 0, fullWidth=0, fullTop=0, fullLeft=0, covered = false, geometry, fullLayout, fullInsets;
  let settlingUntil=0, wasZoomed=false, keyboardRelease=0, keyboardTimer, correctedScroll;
  const setGeometry = (name,value) => {
    const key='--streaming-'+name, pixels=value+'px';
    if(stage.style.getPropertyValue(key)!==pixels)stage.style.setProperty(key,pixels);
  };
  const update = () => {
    if (stage.classList.contains('streaming-minimized')) return;
    const nativeKeyboard=stage.classList.contains('streaming-keyboard-open')||stage.hasAttribute('data-manual-keyboard');
    const editing=document.activeElement?.matches('input:not([type=range]),textarea,[contenteditable=true]');
    const keyboardBounds=keyboard?.boundingRect;
    const overlayHeight=keyboardBounds?.height||0;
    const measured=readStreamingViewport(nativeKeyboard||editing||covered||overlayHeight>0,true);
    const {layout,insets}=measured;
    const {width,height:layoutHeight}=layout;
    let visible=measured.visible;
    // A keyboard can shrink the layout height enough to change its aspect
    // ratio without any rotation. Only a new layout width invalidates the
    // unoccluded frame while typing.
    const layoutWidthChanged=!!fullLayout&&Math.abs(width-fullLayout.width)>1;
    const requested=nativeKeyboard||overlayHeight>0||editing&&!layoutWidthChanged&&(covered||fullHeight-visible.height>75);
    // Focus can leave the keyboard proxy before browser chrome restores the
    // full viewport. Keep the unoccluded frame through that finite transition.
    const closing=!requested&&covered&&!layoutWidthChanged&&visible.height<fullHeight-42;
    if(closing&&!keyboardRelease){
      keyboardRelease=Date.now()+1000;
      keyboardTimer=setTimeout(()=>{if(!signal.aborted)update();},1000);
    }else if(!closing){
      keyboardRelease=0;clearTimeout(keyboardTimer);
    }
    const active=requested||closing&&Date.now()<keyboardRelease;
    // Streaming owns a non-scrolling document. WebKit can nevertheless
    // scroll the root when the system bar returns after a rotation. Restore
    // the correct origin once per observed nonzero scroll/layout state.
    // Leave keyboard occlusion and intentional browser zoom alone.
    const zoomed=Math.abs((window.visualViewport?.scale||1)-1)>.01;
    const scroller=document.scrollingElement;
    const scrollLeft=scroller?.scrollLeft||window.scrollX,scrollTop=scroller?.scrollTop||window.scrollY;
    if(!active&&!zoomed&&(scrollLeft||scrollTop)){
      const scrollState=[scrollLeft,scrollTop,width,layoutHeight,insets.top,insets.bottom].join(':');
      if(correctedScroll!==scrollState){
        correctedScroll=scrollState;
        if(scroller&&(scroller.scrollLeft||scroller.scrollTop)){
          if(scrollLeft)scroller.scrollLeft=0;
          if(scrollTop)scroller.scrollTop=0;
        }else window.scrollTo(0,0);
      }
    }else correctedScroll=null;
    if(!active&&covered)visible=readStreamingViewport(false,true).visible;
    const {width:visibleWidth,height:visibleHeight,top:visibleTop,left:visibleLeft}=visible;
    // A height-only viewport change (keyboard, status bar, file picker)
    // changes overlay space only. A real rotation also changes layout width.
    if(layoutWidthChanged)settlingUntil=performance.now()+1100;
    const settled=performance.now()>=settlingUntil||editing||document.querySelector('dialog[open]');
    const zoomChanged=zoomed||wasZoomed;
    wasZoomed=zoomed;
    if (!fullHeight || (!active && (layoutWidthChanged || zoomChanged || !settled&&Math.abs(visibleHeight-fullHeight)<100))) {
      fullHeight = visibleHeight;
      fullWidth=visibleWidth;
      fullTop=visibleTop;
      fullLeft=visibleLeft;
      fullLayout=layout;fullInsets=insets;
      covered = false;
    } else if (layoutWidthChanged) {
      // A rotation invalidates the previous unoccluded rectangle. Use the
      // new layout until the keyboard is dismissed or resized again.
      fullHeight = layoutHeight;
      fullWidth=width;
      fullTop=fullLeft=0;
      fullLayout=layout;fullInsets=insets;
    }
    if (active && (overlayHeight > 0 || fullHeight-visibleHeight > 75)) covered = true;
    else if (active && covered && !layoutWidthChanged && visibleHeight >= fullHeight-42) {
      covered = false;
      if(nativeKeyboard)keyboardDismissed();
    }
    if(!active&&visibleHeight===fullHeight&&layout.height===fullLayout.height)fullInsets=insets;
    setGeometry('width',fullLayout.width);
    setGeometry('height',fullLayout.height);
    const available=rectangle(fullLeft,fullTop,fullWidth,fullHeight);
    const immersive=stage.classList.contains('streaming-immersive')||fullscreenElement()===stage;
    const rendered=stage.getBoundingClientRect();
    // The immersive stage is anchored at the layout origin. CSS child
    // offsets are local to it; subtracting a scrolled client rectangle here
    // moves the painted viewer and overlay even when their parent is at 0.
    const bounds=immersive?fullLayout:rendered;
    const base=immersive?available:intersect(bounds,available);
    const physical=fullLayout.width>fullLayout.height?'landscape':'portrait';
    const target=orientation(),prefs=preference();
    // Without an OS lock the viewer fits locally. Use only the selected
    // orientation's custom margins, leaving touch coordinates in CSS space.
    const local=target&&target!=='auto'&&physical!==target&&prefs?.mode==='custom'
      ?{...prefs,[physical]:prefs[target]}:prefs;
    const area=streamingDisplayArea(base,fullLayout,fullInsets,local);
    const visibleBottom=overlayHeight?Math.min(visible.bottom,keyboardBounds.top):visible.bottom;
    const controls=intersect(area.controls,rectangle(visibleLeft,visibleTop,visibleWidth,Math.max(0,visibleBottom-visibleTop)));
    // Keep the full controls bounds for saved positions. Pan limits use
    // the currently reachable part in iframe-local CSS pixels.
    const videoBounds=intersect(controls,area.usable);
    const visibleArea=rectangle(videoBounds.left-area.usable.left,videoBounds.top-area.usable.top,videoBounds.width,videoBounds.height);
    stage.streamingArea={...area,keyboard:active,visibleArea};
    setGeometry('area-top',area.usable.top-bounds.top);
    setGeometry('area-left',area.usable.left-bounds.left);
    setGeometry('area-right',bounds.right-area.usable.right);
    setGeometry('area-bottom',bounds.bottom-area.usable.bottom);
    setGeometry('overlay-top',controls.top-bounds.top);
    setGeometry('overlay-left',controls.left-bounds.left);
    setGeometry('overlay-right',bounds.right-controls.right);
    setGeometry('overlay-height',controls.height);
    setGeometry('overlay-bottom',bounds.bottom-controls.bottom);
    setGeometry('overlay-width',controls.width);
    setGeometry('overlay-viewport-left',controls.left);
    setGeometry('overlay-viewport-top',controls.top);
    const next=[rendered.width,rendered.height,rendered.top,rendered.left,area.orientation,area.usable.left,area.usable.top,area.usable.width,area.usable.height,
      controls.left,controls.top,controls.width,controls.height,active].join(':');
    if(next!==geometry){geometry=next;stage.dispatchEvent(new Event('streaming-viewport'));}
  };
  const resize = watchStreamingViewport(update,signal);
  let nativeFull=false;
  const full = () => {
    const entered=fullscreenElement()===stage;
    if(nativeFull&&!entered)immersive(stage,false);
    nativeFull=entered;updateFullscreenLabel(stage);resize();
  };
  keyboard?.addEventListener('geometrychange',resize,{signal});
  document.addEventListener('fullscreenchange',full,{signal});
  document.addEventListener('webkitfullscreenchange',full,{signal});
  stage.addEventListener('streaming-mode-change',()=>{update();resize();},{signal});
  stage.addEventListener('streaming-area-change',update,{signal});
  // The viewer is replaced after the host's mode change. Its insertion and
  // first layout may move the containing block without a viewport resize.
  stage.addEventListener('streaming-viewer-change',resize,{signal});
  window.addEventListener('scroll',resize,{signal,passive:true});
  const stageObserver=new ResizeObserver(resize);
  stageObserver.observe(stage);
  stage.addEventListener('keyboard-visibility',()=>{
    // A quick reopen can precede the final resize from the previous dismissal.
    // Detect dismissal only after observing occlusion for this opening.
    if(stage.classList.contains('streaming-keyboard-open'))covered=false;
    resize();
  },{signal});
  stage.addEventListener('focusin',resize,{signal});
  stage.addEventListener('focusout',resize,{signal});
  signal.addEventListener('abort',() => {
    if (typeof previous === 'boolean') keyboard.overlaysContent = previous;
    clearTimeout(keyboardTimer);
    stageObserver.disconnect();
    delete stage.streamingArea;
    for(const name of ['width','height','area-top','area-left','area-right','area-bottom','overlay-top','overlay-left','overlay-right','overlay-height','overlay-bottom','overlay-width','overlay-viewport-left','overlay-viewport-top'])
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

// Allow empty space on either side while keeping one touch target reachable.
function panAxis(offset,frame,image,start,available){
  // Even with a very shallow keyboard viewport, leave room to lift the bottom edge.
  const keep=Math.min(48,image,Math.max(28,available/2),available);
  const center=frame/2;
  return clamp(offset,start+keep-center-image/2,start+available-keep-center+image/2);
}

export function clampView(position,width,height,imageWidth,imageHeight,visible,zoom=1){
  const fit=Math.min(width/(imageWidth||width),height/(imageHeight||height));
  const w=(imageWidth||width)*fit*zoom, h=(imageHeight||height)*fit*zoom;
  const bounds=visible?.width&&visible.height?visible:rectangle(0,0,width,height);
  return {
    x:panAxis(position.x,width,w,bounds.left,bounds.width),
    y:panAxis(position.y,height,h,bounds.top,bounds.height),
  };
}

export function streamingPan(stage,signal,controls){
  const pad=stage.querySelector('#streaming-pan');
  const button=stage.querySelector('#streaming-move');
  const reset=stage.querySelector('#streaming-reset-view');
  let frame,video,active=false,zoom=1,pointers=new Map(),pinch,changed=false;
  // A transient keyboard or rotation constraint must not overwrite the
  // chosen position. Start the next gesture from the actual painted position.
  let chosen={x:0,y:0},painted=chosen;
  function fit(){
    if(!active&&document.querySelector('dialog[open]')&&stage.streamingArea?.keyboard)return;
    render(chosen,false);
  }
  function moveTo(x,y){render({x,y},true);}
  function render(position,commit){
    if(!frame?.contentDocument)return;
    const root=frame.contentDocument.documentElement;
    if(stage.classList.contains('streaming-minimized')){
      root.style.setProperty('--view-x','0px');
      root.style.setProperty('--view-y','0px');
      root.style.setProperty('--view-zoom','1');
      return;
    }
    const area=frame.getBoundingClientRect();
    if(!area.width||!area.height)return;
    painted=position.x||position.y||zoom!==1
      ?clampView(position,area.width,area.height,video?.videoWidth,video?.videoHeight,stage.streamingArea?.visibleArea,zoom)
      :position;
    if(commit)chosen=painted;
    root.style.setProperty('--view-x',painted.x+'px');
    root.style.setProperty('--view-y',painted.y+'px');
    root.style.setProperty('--view-zoom',String(zoom));
    const value=stage.querySelector('#streaming-zoom-level');
    if(value)value.textContent=Math.round(zoom*100)+'%';
    const modified=zoom!==1||chosen.x!==0||chosen.y!==0;
    if(reset)reset.hidden=!modified;
    if(modified!==changed){changed=modified;controls.refresh();}
  }
  function setMode(value){
    active=value; pad.hidden=!active; pointers.clear();pinch=null;
    stage.classList.toggle('streaming-moving',active);
    button?.setAttribute('aria-pressed',String(active));
    controls.refresh();
    stage.dispatchEvent(new Event('input-mode-change'));
  }
  function toggle(){setMode(!active);if(active)controls.close();}
  function center(){zoom=1;chosen={x:0,y:0};setMode(false);fit();}
  function resize(value,point){
    const next=clamp(value,1,4),factor=next/zoom;
    const bounds=frame?.getBoundingClientRect();
    if(!bounds||next===zoom)return;
    const cx=(point?.x??(bounds.left+bounds.width/2))-bounds.left-bounds.width/2;
    const cy=(point?.y??(bounds.top+bounds.height/2))-bounds.top-bounds.height/2;
    zoom=next;
    moveTo(cx+(painted.x-cx)*factor,cy+(painted.y-cy)*factor);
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
    }else if(pointers.size===1)moveTo(painted.x+point.x-old.x,painted.y+point.y-old.y);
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
        if(next===video)return;
        video?.removeEventListener('resize',fit);
        video=next;
        video?.addEventListener('resize',fit,{signal:viewerSignal});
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

// Stop browser scaling at capture time without swallowing application input.
// Pointer events still drive Move View, the pad and direct touch.
export function guardDocumentZoom(doc,signal){
  const options={capture:true,passive:false,signal};
  const guard=event=>{
    if(event.cancelable&&(!event.touches||event.touches.length>1))event.preventDefault();
  };
  for(const name of ['gesturestart','gesturechange','gestureend','touchstart','touchmove'])
    doc.addEventListener(name,guard,options);
}

function syncStreamingFrameTheme(frame) {
  const doc = frame?.contentDocument;
  if (!doc?.documentElement) return;
  const parentStyle = getComputedStyle(frame.closest('#streaming-stage')||document.documentElement);
  const target = doc.documentElement.style;
  for (const token of ['--panel', '--ink', '--line', '--accent']) {
    const value = parentStyle.getPropertyValue(token).trim();
    if (value) target.setProperty(token, value);
  }
  const bg = '#090a0f';
  target.setProperty('--bg',bg);
  target.background = bg;
  if (doc.body) doc.body.style.background = bg;
  if (parentStyle.colorScheme) target.colorScheme = parentStyle.colorScheme;
}

export function attachStreamingViewer(frame, handlers) {
  const doc = frame.contentDocument;
  if (!doc?.getElementById('root')) return;
  syncStreamingFrameTheme(frame);
  const style = doc.createElement('style');
  // Moonlight calculates absolute pointer and touch coordinates from this
  // element's rectangle corrected for the decoded track's actual aspect ratio.
  style.textContent = `
    html,body,#root,video,canvas,.video-stream {background:var(--bg)!important;border:0!important;
      margin:0!important;padding:0!important;border-radius:0!important;box-shadow:none!important}
    html,body {overflow:hidden;overscroll-behavior:none;touch-action:none}
    html,body,#root,#root * {user-select:none;-webkit-user-select:none;-webkit-touch-callout:none;-webkit-user-drag:none}
    input,textarea,[contenteditable=true] {user-select:text!important;-webkit-user-select:text!important;-webkit-touch-callout:default!important}
    .video-stream,canvas.video-stream {
      position:fixed;inset:0;transform:translate(var(--view-x,0px),var(--view-y,0px)) scale(var(--view-zoom,1));width:100%;height:100%;
      max-width:none;max-height:none;object-fit:contain;
    }
    #modal-parent {padding:max(12px,env(safe-area-inset-top)) max(12px,env(safe-area-inset-right))
      max(56px,env(safe-area-inset-bottom)) max(12px,env(safe-area-inset-left))!important;box-sizing:border-box!important}
    #modal-parent :is(.modal,.modal-video-connect,.modal-video-connect-debug,button) {
      font:500 .94rem/1.45 system-ui!important;color:var(--ink)!important;background:var(--panel)!important;
      border:1px solid var(--line)!important;border-radius:14px!important;padding:12px!important;
      max-height:100%!important;max-width:100%!important;overflow:auto!important;box-sizing:border-box!important;
      box-shadow:none!important;text-shadow:none!important;touch-action:pan-y;overflow-wrap:anywhere}
    #modal-parent .modal-video-connect {width:min(24rem,82vw);gap:10px}
    #modal-parent .modal-video-connect p {font:inherit!important;color:inherit!important;margin:0!important}
    #modal-parent .modal-video-connect[data-progress] > p {display:none!important}
    #modal-parent .modal-video-connect[data-progress]::before {content:'Connecting…'}
    #modal-parent .modal-video-connect-debug {font: .82rem/1.45 monospace!important;white-space:pre-wrap;max-height:38dvh!important}
    #modal-parent button {border-radius:9px!important;padding:8px 12px!important;min-height:40px}
    #modal-parent button:focus-visible {outline:2px solid var(--accent)}
    #modal-parent .modal-video-connect-options {gap:8px;flex-wrap:wrap}
    #sidebar-root,.video-stats,#notification-list {display:none!important}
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
  // Intercept before the native keyboard proxy and the viewer's document handlers.
  const blocked=()=>handlers.controls.blocking||document.querySelector('dialog[open]');
  for(const type of ['keydown','keyup','beforeinput','input','compositionend','paste','wheel','mousedown','mouseup','click']){
    frame.contentWindow.addEventListener(type,event=>{
      if(!blocked()||event.code==='Escape'||controlsShortcut(event))return;
      event.preventDefault();
      event.stopImmediatePropagation();
    },{capture:true,passive:false,signal:handlers.signal});
  }
  guardDocumentZoom(doc,handlers.signal);
  const input=viewerInput(frame,handlers.signal,()=>handlers.inputChanged?.(),handlers.blockTouch,handlers.touchPreferences);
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
  const diagnostics=doc.getElementById('notification-list');
  if(diagnostics){
    // Retain viewer diagnostics locally without copying host data into Remote logs.
    const observer=new MutationObserver(records=>{
      for(const record of records)for(const item of record.addedNodes){
        const text=item.textContent||'';
        const topic=['audio','video','network','input','decoder','connection'].find(key=>text.toLowerCase().includes(key));
        console.debug('Streaming viewer notification',topic||'client',/error|fail/i.test(text)?'error':'notice');
      }
    });
    observer.observe(diagnostics,{childList:true});
    handlers.signal.addEventListener('abort',()=>observer.disconnect(),{once:true});
  }
  const modalParent=doc.getElementById('modal-parent');
  if(modalParent){
    const overlay=doc.getElementById('modal-overlay');
    const connectionResult=()=>{
      const modal=modalParent.querySelector('.modal-video-connect');
      // The viewer hides its overlay without unmounting the dialog. Its
      // visibility transition leaves client rectangles even after connection.
      const visible=!overlay?.classList.contains('modal-disabled')&&!!modal?.getClientRects().length;
      frame.classList.toggle('connection-dialog',visible);
      const message=modal?.querySelector(':scope > p')?.textContent||'';
      // Moonlight Web copies addDebugLine into the progress paragraph as well
      // as Show Logs. Leave both the original text and fatal results intact.
      const progress=/received data channel with label:|^(?:\[?(?:debug|info|trace)\]?[: ]|connecting|gathering|received (?:track|offer)|ice (?:state|candidate)|setting (?:local|remote) description)/i;
      modal?.toggleAttribute('data-progress',progress.test(message.trim())&&!/warn|error|fail|lost|unable|denied|fatal|timeout|could not|no connection/i.test(message));
      if(message.includes('Tried all configured transport options but no connection was possible')){
        connectionObserver.disconnect();handlers.failure?.('WebRTC could not establish a connection. Check the PC connection and try again.',true);
      }else if(message.includes('The stream connection was lost')){
        connectionObserver.disconnect();handlers.failure?.('The video connection was interrupted.',false);
      }
    };
    const connectionObserver=new MutationObserver(connectionResult);
    connectionObserver.observe(modalParent,{subtree:true,childList:true,characterData:true});
    if(overlay)connectionObserver.observe(overlay,{attributeFilter:['class']});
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
        if (handlers.controls.close()){
          overlayPointers.add(event.pointerId);
          if(event.pointerType==='touch'&&handlers.touchPreferences?.()?.touchMode==='directPointer')
            input.suppressDirectTouch();
        }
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

// Report interval values only for comparable snapshots of the same inbound stream.
export function videoDiagnostics(previous,row){
  const comparable=previous&&previous.id===row.id&&previous.ssrc===row.ssrc&&
    Number.isFinite(previous.timestamp)&&Number.isFinite(row.timestamp);
  const elapsed=comparable?row.timestamp-previous.timestamp:NaN;
  function delta(key){
    if(!(elapsed>0)||!Number.isFinite(previous[key])||!Number.isFinite(row[key]))return NaN;
    const change=row[key]-previous[key];
    return change>=0?change:NaN;
  }
  function average(time,count){
    const frames=delta(count);
    return frames>0?1000*delta(time)/frames:NaN;
  }
  const fps=key=>1000*delta(key)/elapsed;
  const decoded=fps('framesDecoded');
  const packets=delta('packetsReceived'),lost=delta('packetsLost');
  return {
    received:fps('framesReceived'),
    decoded:Number.isFinite(decoded)?decoded:row.framesPerSecond,
    rendered:fps('framesRendered'),
    bitrate:.008*delta('bytesReceived')/elapsed,
    buffer:average('jitterBufferDelay','jitterBufferEmittedCount'),
    decode:average('totalDecodeTime','framesDecoded'),
    loss:packets+lost>0?100*lost/(packets+lost):NaN
  };
}

// A callback describes a frame submitted to the compositor, not panel scanout.
// Never divide a skipped callback across frames: that would hide uneven pacing.
export function presentationMeter(video){
  let handle,previous,missed=0,stopped=false;
  const intervals=[],media=[];
  function schedule(){
    try{handle=video.requestVideoFrameCallback(observe);}
    catch{stopped=true;}
  }
  function change(frame,key){
    return Number.isFinite(frame[key])&&Number.isFinite(previous[key])?frame[key]-previous[key]:NaN;
  }
  function observe(now,frame){
    if(stopped)return;
    if(previous){
      const step=change(frame,'presentedFrames');
      if(step>1)missed+=step-1;
      if(step===1||!Number.isFinite(step)){
        const dt=change(frame,'expectedDisplayTime');
        const pts=1000*change(frame,'mediaTime');
        if(intervals.length<1024&&dt>=0)intervals.push(dt);
        if(media.length<1024&&pts>=0)media.push(pts);
      }
    }
    previous=frame;
    schedule();
  }
  if(typeof video.requestVideoFrameCallback==='function')schedule();
  function p95(samples){
    if(!samples.length)return NaN;
    samples.sort((a,b)=>a-b);
    return samples[Math.ceil(samples.length*.95)-1];
  }
  let baseline,started;
  return {
    video,
    stop(){
      stopped=true;
      if(handle!==undefined)video.cancelVideoFrameCallback?.(handle);
    },
    sample(now){
      const count=stopped?undefined:previous?.presentedFrames;
      const presented=Number.isFinite(count)&&Number.isFinite(baseline)&&count>=baseline&&now>started?1000*(count-baseline)/(now-started):NaN;
      baseline=count;
      started=now;
      const mean=intervals.reduce((sum,n)=>sum+n,0)/intervals.length;
      const report={presented,mean,p95:p95(intervals),mediaP95:p95(media),missed};
      intervals.length=media.length=missed=0;
      return report;
    }
  };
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
