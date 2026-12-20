// Adapt the pinned Moonlight viewer's existing input channel. No second input session.
const modifiers={
  Ctrl:['ControlLeft','Control','ctrlKey'],Shift:['ShiftLeft','Shift','shiftKey'],
  Alt:['AltLeft','Alt','altKey'],Super:['MetaLeft','Meta','metaKey'],AltGr:['AltRight','AltGraph','altKey']
};

export function viewerInput(frame,signal,changed=()=>{},blockTouch=()=>false) {
  const doc=frame.contentDocument;
  const engine=()=>frame.contentWindow?.app?.stream?.getInput?.();
  const states=new Map(), held=new Map(), mouse=new Set(), touches=new Map();
  let lastTouch=0;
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
  function cancelPointer(){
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
  listen(doc,'mousedown',e=>{if(!blockTouch()||!(e.sourceCapabilities?.firesTouchEvents||!e.sourceCapabilities&&Date.now()-lastTouch<650))mouse.add(e.button);});
  listen(doc,'mouseup',e=>mouse.delete(e.button));
  listen(doc,'touchstart',e=>{lastTouch=Date.now();if(!blockTouch())for(const t of e.changedTouches)touches.set(t.identifier,t);});
  listen(doc,'touchmove',e=>{if(!blockTouch())for(const t of e.changedTouches)touches.set(t.identifier,t);});
  for(const name of ['touchend','touchcancel'])listen(doc,name,e=>{
    lastTouch=Date.now();for(const t of e.changedTouches)touches.delete(t.identifier);
  });
  const onBlur=()=>queueMicrotask(()=>{if(!document.hasFocus())release();});
  listen(frame.contentWindow,'blur',onBlur);
  listen(window,'blur',onBlur);
  listen(document,'visibilitychange',()=>{if(document.hidden)release();});
  listen(doc,'pointercancel',cancelPointer);
  signal.addEventListener('abort',release,{once:true});
  return {states,ready,toggle,combination,release,cancelPointer,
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
    syntheticMouse:e=>e.sourceCapabilities?.firesTouchEvents===true||
      (!e.sourceCapabilities&&Date.now()-lastTouch<650),
    mouseMode:()=>engine()?.getConfig?.().mouseMode,
  };
}
