// Adapt the pinned Moonlight viewer's existing input channel. No second input session.
const modifiers={
  Ctrl:['ControlLeft','Control','ctrlKey'],Shift:['ShiftLeft','Shift','shiftKey'],
  Alt:['AltLeft','Alt','altKey'],Super:['MetaLeft','Meta','metaKey'],AltGr:['AltRight','AltGraph','altKey']
};

// Use CSS coordinates from the pinned viewer's transformed, aspect-corrected
// video rectangle. Ease the offset to zero at both visible vertical edges.
export function directPointerPosition(touch,rect,offset,viewportHeight){
  const top=Math.max(0,rect.top),bottom=Math.min(viewportHeight,rect.bottom);
  if(rect.width<=0||bottom<=top)return null;
  const x=Math.min(rect.right,Math.max(rect.left,touch.clientX));
  const y=Math.min(bottom,Math.max(top,touch.clientY));
  const shift=Math.min(offset,(y-top)/2,(bottom-y)/2);
  return [x,y-shift];
}

export function directPointerGesture({move,button,scroll,resetScroll}){
  const points=new Map();
  const tapTime=350,slop=5;
  let mode='idle',started=0,moved=false,held=false,centroid=null;
  const center=()=>{
    const [a,b]=points.values();
    return [(a.x+b.x)/2,(a.y+b.y)/2];
  };
  function releaseButton(){
    if(held)button(false,0);
    held=false;
  }
  function cancel(){
    releaseButton();
    points.clear();
    mode='idle';
    resetScroll();
  }
  function click(code){button(true,code);button(false,code);}
  function handle(type,event,time){
    if(type==='touchcancel'){cancel();return;}
    if(type==='touchstart'){
      const first=!points.size;
      if(first){
        // A cancelled or intercepted gesture must wait for a fresh touch.
        if(event.touches.length!==event.changedTouches.length)return;
        started=time;moved=false;mode='single';
      }
      for(const touch of event.changedTouches)points.set(touch.identifier,{
        x:touch.clientX,y:touch.clientY,startX:touch.clientX,startY:touch.clientY
      });
      if(first&&!move(event.changedTouches[0],true))mode='cancelled';
      if(points.size===1&&mode==='single')return;
      if(points.size===2&&mode==='single'){
        releaseButton();
        mode='two';
        centroid=center();
        resetScroll();
      }else{
        releaseButton();mode='cancelled';
      }
      return;
    }
    const previousMode=mode;
    for(const touch of event.changedTouches){
      const point=points.get(touch.identifier);
      if(!point)continue;
      const beyondSlop=Math.hypot(touch.clientX-point.startX,touch.clientY-point.startY)>slop;
      if(type==='touchmove'&&mode==='single'){
        if(beyondSlop&&!moved&&time-started>=tapTime){
          held=button(true,0)!==false;
          mode='drag';
        }
        move(touch);
      }else if(type==='touchmove'&&mode==='drag'){
        move(touch);
      }
      if(beyondSlop)moved=true;
      point.x=touch.clientX;point.y=touch.clientY;
    }
    if(type==='touchmove'&&mode==='two'&&points.size===2&&moved){
      const next=center();
      scroll(centroid[0]-next[0],next[1]-centroid[1]);
      centroid=next;
    }
    if(type!=='touchend')return;
    if(previousMode==='single'&&!moved&&time-started<tapTime&&points.size===1&&points.has(event.changedTouches[0]?.identifier)){
      // The click occurs at the same offset position as the cursor.
      if(move(event.changedTouches[0]))click(0);
    }
    if(previousMode==='drag')releaseButton();
    for(const touch of event.changedTouches)points.delete(touch.identifier);
    if(!points.size){
      if(mode==='two'&&!moved&&time-started<tapTime)click(2);
      cancel();
    }
  }
  return {handle,cancel};
}

export function viewerInput(frame,signal,changed=()=>{},blockTouch=()=>false,touchPreferences=()=>({})) {
  const doc=frame.contentDocument;
  const engine=()=>frame.contentWindow?.app?.stream?.getInput?.();
  const states=new Map(), held=new Map(), mouse=new Set(), touches=new Map();
  let lastTouch=0,lastPhysicalMouse=0,directTarget=null,directChannel=null,skipDirectTouch=false,directOwned=false;
  const ready=()=>{const target=engine();return !!target?.connected&&!!target.controlStream&&
    typeof target.onKeyDown==='function'&&typeof target.onKeyUp==='function';};
  const event=(code,key,flags={})=>({code,key,...flags});
  function dispatch(down,value){
    const target=engine();
    if(!ready()||!target?.onKeyDown||!target?.onKeyUp)return false;
    (down?target.onKeyDown:target.onKeyUp).call(target,value);
    return true;
  }
  function toggle(name,lock=false){
    if(!Object.hasOwn(modifiers,name))return;
    if(lock&&states.get(name)!=='locked')states.set(name,'locked');
    else if(states.has(name))states.delete(name);
    else states.set(name,'armed');
    changed();
  }
  function flags(names){
    return Object.fromEntries(names.map(name=>[modifiers[name][2],true]));
  }
  function combination(code,key=code,extra=[],ignoreArmed=false){
    if(!ready())return false;
    const names=[...new Set([...(ignoreArmed?[]:states.keys()),...extra])];
    const activeFlags=flags(names);
    for(const name of names)dispatch(true,event(...modifiers[name].slice(0,2),activeFlags));
    dispatch(true,event(code,key,activeFlags));
    dispatch(false,event(code,key,activeFlags));
    for(const name of [...names].reverse())dispatch(false,event(...modifiers[name].slice(0,2),activeFlags));
    if(!ignoreArmed)for(const [name,state] of states)if(state==='armed')states.delete(name);
    changed();
    return true;
  }
  const directMode=()=>touchPreferences()?.touchMode==='directPointer';
  const direct=directPointerGesture({
    move(touch,first){
      const app=frame.contentWindow?.app,target=engine(),rect=app?.getStreamRect?.();
      if(!target?.connected||!target.controlStream||!rect||!target.sendMousePositionClientCoordinates)return false;
      if(first){
        if(touch.clientX<rect.left||touch.clientX>rect.right||touch.clientY<rect.top||touch.clientY>rect.bottom)return false;
        directTarget=target;
        directChannel=target.controlStream;
        app.onUserInteraction?.();
      }
      if(directTarget!==target||directChannel!==target.controlStream)return false;
      const point=directPointerPosition(touch,rect,touchPreferences()?.pointerOffset??24,doc.documentElement.clientHeight);
      if(!point)return false;
      target.sendMousePositionClientCoordinates(...point,rect);
      return true;
    },
    // The pinned viewer uses the DOM button numbering for its button enum.
    button(down,code){
      if(!directChannel||directTarget?.controlStream!==directChannel||down&&(!directTarget.connected||directTarget!==engine()))return false;
      directTarget.sendMouseButton?.(down,code);
      return true;
    },
    scroll(x,y){if(directTarget===engine()&&directTarget?.connected&&directTarget.controlStream===directChannel)directTarget.sendAccumulatedScroll?.(x,y);},
    resetScroll(){directTarget?.resetScrollRemainder?.();}
  });
  const syntheticMouse=e=>e.sourceCapabilities?.firesTouchEvents===true||e.pointerType==='touch'||
    (!e.sourceCapabilities&&lastTouch>lastPhysicalMouse&&Date.now()-lastTouch<650);
  function cancelPointer(){
    direct.cancel();
    directTarget=null;
    directChannel=null;
    // Continue consuming the remainder of an intercepted gesture after
    // cancellation, including when geometry or the selected mode changed.
    skipDirectTouch=directOwned;
    const target=engine();
    for(const button of mouse)target?.onMouseUp?.({button});
    mouse.clear();
    if(touches.size||target?.touchTracker?.size){
      const rect=frame.contentWindow?.app?.getStreamRect?.()||doc.querySelector('.video-stream')?.getBoundingClientRect();
      if(rect)target?.onTouchCancel?.({changedTouches:[...touches.values()]},rect);
    }
    touches.clear();
  }
  function release(){
    engine()?.raiseAllKeys?.();
    cancelPointer();
    states.clear();
    held.clear();
    changed();
  }
  // Release only input owned by this viewer, including native touch gestures.
  const listen=(target,type,fn)=>target?.addEventListener(type,fn,{capture:true,signal});
  for(const type of ['pointerdown','pointermove'])listen(doc,type,e=>{
    if(e.pointerType==='mouse')lastPhysicalMouse=Date.now();
    if(type==='pointerdown'&&e.pointerType==='touch'&&e.isPrimary)skipDirectTouch=false;
  });
  const suppressMouse=e=>(blockTouch()||directMode())&&syntheticMouse(e);
  listen(doc,'mousedown',e=>{if(!suppressMouse(e))mouse.add(e.button);});
  listen(doc,'mouseup',e=>{if(!suppressMouse(e))mouse.delete(e.button);});
  for(const type of ['mousedown','mousemove','mouseup','click','contextmenu'])listen(doc,type,e=>{
    if(suppressMouse(e)){e.preventDefault();e.stopImmediatePropagation();}
  });
  for(const type of ['touchstart','touchmove','touchend','touchcancel'])doc.addEventListener(type,e=>{
    lastTouch=Date.now();
    if(blockTouch()){direct.cancel();return;}
    // Moonlight listens on document as well as #input. The video renderer is
    // mounted under its sibling #root, so the actual hit target can be video,
    // canvas, or their containing surface. Keep viewer UI and keyboard input.
    if(type==='touchstart'&&e.touches.length===e.changedTouches.length){
      directOwned=directMode()&&!e.target.closest?.('#modal-overlay,#sidebar-root,#notification-list,button,input,textarea,select,[contenteditable=true]');
    }
    if(directOwned){
      e.preventDefault();e.stopImmediatePropagation();
      if(!skipDirectTouch)direct.handle(type,e,performance.now());
      if(!e.touches.length||type==='touchcancel'){skipDirectTouch=false;directOwned=false;}
      return;
    }
    for(const t of e.changedTouches){
      if(type==='touchstart'||type==='touchmove')touches.set(t.identifier,t);
      else touches.delete(t.identifier);
    }
  },{capture:true,passive:false,signal});
  const onBlur=()=>queueMicrotask(()=>{if(!document.hasFocus())release();});
  listen(frame.contentWindow,'blur',onBlur);
  listen(window,'blur',onBlur);
  listen(document,'visibilitychange',()=>{if(document.hidden)release();});
  listen(doc,'pointercancel',e=>{if(e.pointerType!=='touch'||!directOwned)cancelPointer();});
  signal.addEventListener('abort',release,{once:true});
  return {states,ready,toggle,combination,release,cancelPointer,
    suppressDirectTouch(){direct.cancel();skipDirectTouch=true;},
    physical(e){
      if(e.type==='keyup'&&held.delete(e.code))return true;
      // Mobile IMEs can report Unidentified or no physical key code.
      // Let committed text through instead of swallowing it while a
      // modifier is armed. The next eligible physical key consumes it.
      if(!states.size||e.isComposing||!e.code||e.code==='Unidentified'||
          Object.values(modifiers).some(([code])=>code===e.code))return false;
      if(e.type==='keydown'){
        if(!e.repeat&&e.code){combination(e.code,e.key);held.set(e.code,true);}
        return true;
      }
      return held.delete(e.code);
    },
    syntheticMouse,
    mouseMode:()=>engine()?.getConfig?.().mouseMode,
  };
}
