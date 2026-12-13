// Standard Gamepad API positions, independent of the labels printed on a controller.
const names = ['a','b','x','y','lb','rb',null,null,'back','play','lsClk','rsClk','up','down','left','right','special'];
const labels = ['A','B','X','Y','LB','RB','LT','RT','View','Menu','L3','R3','▲','▼','◀','▶','Guide'];
const clamp = (x,low,high) => Number.isFinite(x) ? Math.min(high,Math.max(low,x)) : 0;
const neutral = () => ({buttons:0,axes:[0,0,0,0],triggers:[0,0]});
const active = s => s.buttons || s.axes.some(Boolean) || s.triggers.some(Boolean);

export function standardPad(pad) {
  // A raw device ID is not a mapping. Reject ambiguous layouts.
  if (!pad || pad.connected === false || pad.mapping !== 'standard' ||
      pad.buttons.length < 16 || pad.axes.length < 4) return null;
  const state = neutral();
  names.forEach((key,i) => {
    if (key && pad.buttons[i]?.pressed) state.buttons |= 1 << i;
  });
  state.axes = state.axes.map((_,i) => Math.round(clamp(pad.axes[i],-1,1)*32767));
  state.triggers = [6,7].map(i => Math.round(clamp(pad.buttons[i].value,0,1)*255));
  return state;
}

export function mergePads(physical,touch) {
  const result = neutral();
  result.buttons = physical.buttons | touch.buttons;
  for (let i=0;i<2;i++) {
    result.triggers[i] = Math.max(physical.triggers[i],touch.triggers[i]);
    // Keep x/y from the same stick, including when a touch returns to center.
    const axes = touch.sticks?.has(i) ? touch.axes : physical.axes;
    result.axes[i*2] = axes[i*2];
    result.axes[i*2+1] = axes[i*2+1];
  }
  return result;
}

const capabilities = {analogTriggers:true,rumble:false,triggerRumble:false,touchpad:false,
  accel:false,gyro:false,batteryState:false,rgbLed:false,dualTouchpad:false};
const buttonFlags = buttons => Object.fromEntries([...names,'paddle1','paddle2','paddle3','paddle4','touchpad','misc']
  .flatMap((key,i) => key ? [[key, i < names.length && !!(buttons & (1<<i))]] : []));

// Use the pinned viewer's existing authenticated control channel. Its sender
// handles the Moonlight Y inversion. Never translate positions a second time.
export function streamingSink(frame) {
  const attached = new Map(), physical = new Map();
  const send = (state,index) => {
    const input = frame.contentWindow?.app?.stream?.getInput?.();
    if (!input?.connected || !input.controlStream) return false;
    if (attached.get(index) !== input) {
      if (!state) return true;
      const pad = physical.get(index);
      const features = {...capabilities};
      // Keep the pinned viewer's haptic feedback without its second input poll.
      if (pad && input.collectActuators && input.refreshGamepadRumble) {
        for (const actuator of input.collectActuators(pad)) {
          features.rumble ||= !!(actuator.playEffect || actuator.pulse);
          features.triggerRumble ||= !!actuator.effects?.includes('trigger-rumble');
        }
        if (features.rumble) {
          input.gamepads[index] = {gamepadIndex:index};
          input.gamepadRumbleCurrent[index] = {lowFrequencyMotor:0,highFrequencyMotor:0,leftTrigger:0,rightTrigger:0};
        }
      }
      input.sendControllerAdd(index,buttonFlags(0x1ffff),features);
      attached.set(index,input);
    }
    const {buttons,axes,triggers} = state || neutral();
    input.sendController(index,{buttonFlags:buttonFlags(buttons),
      leftTrigger:triggers[0]/255,rightTrigger:triggers[1]/255,
      leftStickX:axes[0]/32767,leftStickY:axes[1]/32767,
      rightStickX:axes[2]/32767,rightStickY:axes[3]/32767});
    if (!state) {
      input.sendControllerRemove(index);
      if (input.gamepads?.[index]) input.gamepads[index] = null;
      attached.delete(index);
      physical.delete(index);
    }
    return true;
  };
  let refreshed = -Infinity;
  send.sample = (sources,pads,time) => {
    physical.clear();
    for (const [id,{index}] of sources) {
      const pad = pads[id];
      physical.set(index,pad);
      const input = attached.get(index);
      const rumble = input?.gamepads?.[index] && input.gamepadRumbleCurrent[index];
      if (time-refreshed >= 50 && rumble && Object.values(rumble).some(Boolean)) {
        try { input.refreshGamepadRumble(rumble,pad); } catch { /* Optional device feedback. */ }
      }
    }
    if (time-refreshed >= 50) refreshed = time;
  };
  return send;
}

export function gamepads(send,signal,{streaming=false,warning=()=>{}}={}) {
  const sources = new Map(), sent = new Map();
  let touch, frame, lastSample = -Infinity, heartbeat, retry, warned = false, suspended = false;
  function emit(index,state,force=false) {
    const previous = sent.get(index);
    if (!state && !previous) return;
    if (!force && previous && state && previous.buttons === state.buttons &&
        previous.axes.every((v,i)=>v===state.axes[i]) && previous.triggers.every((v,i)=>v===state.triggers[i])) return;
    let delivered;
    try { delivered = send(state,index); }
    catch {
      if (!warned && !signal.aborted) warning('Controller input was interrupted. Reconnect if it does not resume.');
      warned = true;
    }
    if (!delivered) {
      if (!retry && !signal.aborted && !document.hidden) retry = setTimeout(()=>{retry=0; publish();},100);
      return;
    }
    if (state) sent.set(index,state); else sent.delete(index);
    if (!streaming) {
      clearTimeout(heartbeat);
      // Renew only held state. The independent worker neutralizes a stale pad.
      if (state && active(state) && !signal.aborted) heartbeat = setTimeout(()=>publish(true),600);
    }
  }
  function publish(force=false) {
    const slots = new Map();
    for (const {index,state} of sources.values()) slots.set(index,state);
    if (touch) slots.set(0,mergePads(slots.get(0) || neutral(),touch));
    for (const index of sent.keys()) if (!slots.has(index)) emit(index,null);
    for (const [index,state] of slots) emit(index,state,force);
  }
  function read() {
    try { return Array.from(navigator.getGamepads?.() || []); }
    catch { return []; }
  }
  function sample(time) {
    frame = 0;
    if (suspended || document.hidden || signal.aborted) return;
    if (time-lastSample >= 1000/90) {
      lastSample = time;
      const pads = read();
      for (const [id,source] of sources) {
        const pad = pads[id];
        if (!pad || !pad.connected || pad.id !== source.id) sources.delete(id);
      }
      for (const pad of pads) {
        if (!pad?.connected) continue;
        const state = standardPad(pad);
        if (!state) {
          sources.delete(pad.index);
          if (!warned) warning('This browser does not provide a standard layout for this controller.');
          warned = true;
          continue;
        }
        let source = sources.get(pad.index);
        if (!source) {
          const used = new Set([...sources.values()].map(item => item.index));
          let index = 0;
          while (used.has(index)) index++;
          if (index >= (streaming ? 16 : 1)) continue;
          source = {index,id:pad.id};
          sources.set(pad.index,source);
        }
        source.state = state;
      }
      send.sample?.(sources,pads,time);
      publish();
    }
    if (sources.size) frame = requestAnimationFrame(sample);
  }
  function scan() {
    if (!suspended && !frame && !signal.aborted && !document.hidden) {
      lastSample = -Infinity;
      frame = requestAnimationFrame(sample);
    }
  }
  function release() {
    suspended = true;
    cancelAnimationFrame(frame);
    frame = 0;
    clearTimeout(heartbeat);
    clearTimeout(retry);
    retry = 0;
    sources.clear();
    send.sample?.(sources,[],0);
    touch = null;
    publish();
  }
  const resume = () => { suspended = false; scan(); };
  for (const type of ['gamepadconnected','gamepaddisconnected','focus'])
    window.addEventListener(type,scan,{signal});
  window.addEventListener('pageshow',resume,{signal});
  document.addEventListener('visibilitychange',()=>document.hidden ? release() : resume(),{signal});
  window.addEventListener('pagehide',release,{signal});
  signal.addEventListener('abort',release,{once:true});
  scan();
  return state => {
    if (suspended || signal.aborted || document.hidden) return;
    touch = state;
    publish();
  };
}

const symbols = {
  8:'M9 8h12v11H9z M6 15H3V5h12',
  9:'M4 6h16M4 12h16M4 18h16',
  16:'M3 11l9-8 9 8M5 10v10h5v-6h4v6h5V10',
};
const padNames = [...labels,'Left stick','Right stick'];
const parts = [17,18,12,0,1,2,3,4,5,6,7,10,11,8,9,16];
const partName = index => index===12 ? 'D-pad' : padNames[index];

function padIcon(index) {
  const svg = document.createElementNS('http://www.w3.org/2000/svg','svg');
  svg.setAttribute('viewBox','0 0 24 24');
  svg.setAttribute('aria-hidden','true');
  const path = document.createElementNS(svg.namespaceURI,'path');
  path.setAttribute('d',symbols[index]);
  svg.append(path);
  return svg;
}

// Coordinates and radius are in the same CSS pixels as PointerEvent.clientX/Y.
// Anchor the gesture at contact so touching the edge alone never causes motion.
export function stickAxes(dx,dy,radius) {
  const distance = Math.hypot(dx,dy);
  if (distance<=1 || radius<=1) return [0,0];
  const fraction = Math.min(1,(distance-1)/(radius-1));
  const gain = fraction*(.35+.65*fraction)/distance;
  return [dx*gain,dy*gain];
}

export function padDefaults(width,height,landscape) {
  const base = {};
  const pair = (a,b,x,y,w,h=w)=>{
    base[a] = {x:x*width,y:y*height,w,h};
    base[b] = {...base[a],x:(1-x)*width};
  };
  const small = Math.min(54,width*.1,height*.13);
  const cluster = landscape ? Math.min(width*.218,height*.50,210) : Math.min(width*.44,height*.30,234);
  const stick = landscape ? Math.min(width*.201,height*.47,190) : Math.min(width*.39,height*.26,215);
  const shoulder = (a,b,x)=>pair(a,b,x,landscape ? .125 : .083,
    Math.min(96,width*(landscape ? .115 : .207)),Math.min(56,height*(landscape ? .148 : .125)));
  shoulder(6,7,landscape ? .074 : .13);
  shoulder(4,5,landscape ? .205 : .37);
  pair(8,9,landscape ? .395 : .29,landscape ? .133 : .535,small);
  base[16] = {...base[8],x:width/2};
  pair(10,11,landscape ? .25 : .385,landscape ? .305 : .936,Math.min(58,width*.113,height*.129));
  pair(17,18,landscape ? .123 : .25,landscape ? .657 : .754,stick);
  const x = width*(landscape ? .358 : .25), y = height*(landscape ? .66 : .31);
  base[12]={x,y,w:cluster,h:cluster};
  const pitch = cluster/3;
  for (const [i,dx,dy] of [[0,0,1],[1,1,0],[2,-1,0],[3,0,-1]]) {
    base[i]={x:width-x+dx*pitch,y:y+dy*pitch,w:pitch*.97,h:pitch*.97};
  }
  return base;
}

function padLayout(root,controls,cross,preferences,signal,onResize) {
  const elements = parts.map(id=>[id,id===12 ? cross : controls[id]]);
  let width, height, base, orientation, current, resized;
  const place = (el,box) => {
    el.hidden = !!box.hidden;
    Object.assign(el.style,{left:box.x+'px',top:box.y+'px',width:box.w+'px',height:box.h+'px'});
  };
  function fit(id,config) {
    const defaults = base[id];
    const scale = clamp(config?.scale ?? 1,.75,1.35);
    const w = Math.min(width,Math.max(28,defaults.w*scale));
    const h = Math.min(height,Math.max(28,defaults.h*scale));
    const x = Number.isFinite(config?.x) ? config.x*width : defaults.x;
    const y = Number.isFinite(config?.y) ? config.y*height : defaults.y;
    return {x:clamp(x,w/2,width-w/2),y:clamp(y,h/2,height-h/2),w,h,hidden:config?.hidden,scale};
  }
  function free(box,others) {
    return box.hidden || others.every(other=>other.hidden ||
      Math.abs(other.x-box.x)>=(other.w+box.w)/2-.01 ||
      Math.abs(other.y-box.y)>=(other.h+box.h)/2-.01);
  }
  // Prefer the nearest open edge if a different viewport or restoring a
  // hidden control would produce a collision. Never write adaptations back.
  function nearest(box,others) {
    if (free(box,others)) return box;
    const xs=[box.x,box.w/2,width-box.w/2], ys=[box.y,box.h/2,height-box.h/2];
    for (const other of others) {
      if (other.hidden) continue;
      for (const dir of [-1,1]) {
        xs.push(other.x+dir*(box.w+other.w)/2);
        ys.push(other.y+dir*(box.h+other.h)/2);
      }
    }
    let best, distance=Infinity;
    for (const x of xs) for (const y of ys) {
      if (x<box.w/2 || x>width-box.w/2 || y<box.h/2 || y>height-box.h/2) continue;
      const d=(x-box.x)**2+(y-box.y)**2;
      if (d<distance && free({...box,x,y},others)) {
        best={...box,x,y};
        distance=d;
      }
    }
    return best;
  }
  function render() {
    const settings=preferences[orientation] || {};
    current={};
    // Keep untouched controls anchored and resolve large groups first.
    for (const id of [...parts].sort((a,b)=>Number(!!settings[a])-Number(!!settings[b]))) {
      const box = nearest(fit(id,settings[id]),Object.values(current));
      if (!box) {
        current=Object.fromEntries(parts.map(i=>[i,{...fit(i),hidden:settings[i]?.hidden}]));
        break;
      }
      current[id]=box;
    }
    for (const [id,el] of elements) place(el,current[id]);
  }
  function resize() {
    if (!root.clientWidth || !root.clientHeight) return;
    if (width===root.clientWidth && height===root.clientHeight) return;
    width=root.clientWidth;
    height=root.clientHeight;
    orientation=innerWidth>innerHeight?'landscape':'portrait';
    base=padDefaults(width,height,orientation==='landscape');
    render();
    onResize();
    resized?.();
  }
  const observer=new ResizeObserver(resize);
  observer.observe(root);
  signal.addEventListener('abort',()=>observer.disconnect(),{once:true});
  resize();
  return {elements,box:id=>current[id],render,
    onResize(callback){ resized=callback; },
    reset(){ delete preferences[orientation]; render(); },
    change(id,values) {
      const old=current[id];
      const box=fit(id,{x:old.x/width,y:old.y/height,hidden:old.hidden,scale:old.scale,...values});
      const others=Object.values(current).filter(b=>b!==old);
      const next=nearest(box,others);
      if (!next) return false;
      const saved = preferences[orientation] ??= {};
      saved[id]={x:next.x/width,y:next.y/height,scale:next.scale,hidden:!!next.hidden};
      render();
      return true;
    },
  };
}

export function editLayout(root,bar,preferences,signal) {
  let drag,selected=17;
  const select=bar.querySelector('select'), visibility=bar.querySelector('[data-hide]');
  const size=bar.querySelector('input[type=range]');
  const layout=touchPad(root,null,signal,false,preferences);
  function refresh() {
    for (const [id,el] of layout.elements) {
      el.classList.toggle('selected',selected===id);
      select.querySelector('[value="'+id+'"]').textContent=partName(id)+(layout.box(id).hidden?' (hidden)':'');
    }
    select.value=String(selected);
    size.value=String(layout.box(selected).scale);
    visibility.textContent=layout.box(selected).hidden?'Show':'Hide';
    size.disabled=!!layout.box(selected).hidden;
  }
  function change(values) {
    const ok=layout.change(selected,values);
    bar.querySelector('[role=status]').textContent=ok?'':'Make space first.';
    refresh();
  }
  for (const [id,el] of layout.elements) {
    select.add(new Option(partName(id),String(id)));
    el.addEventListener('pointerdown',event=>{
      if (drag || event.button!==0) return;
      event.preventDefault();
      try { el.setPointerCapture(event.pointerId); } catch { if (event.isTrusted) return; }
      selected=id;
      drag={pointer:event.pointerId,x:event.clientX,y:event.clientY,box:layout.box(id)};
      refresh();
    },{signal});
    el.addEventListener('pointermove',event=>{
      if (event.pointerId!==drag?.pointer || drag.box!==layout.box(id)) return;
      const {x,y,w,h}=drag.box;
      el.style.left=clamp(x+event.clientX-drag.x,w/2,root.clientWidth-w/2)+'px';
      el.style.top=clamp(y+event.clientY-drag.y,h/2,root.clientHeight-h/2)+'px';
    },{signal});
    for (const type of ['pointerup','pointercancel','lostpointercapture']) el.addEventListener(type,event=>{
      if (event.pointerId!==drag?.pointer) return;
      const previous=drag;
      drag=null;
      if (type==='pointerup' && previous.box===layout.box(id) &&
          (previous.x!==event.clientX || previous.y!==event.clientY)) {
        change({x:(previous.box.x+event.clientX-previous.x)/root.clientWidth,
                y:(previous.box.y+event.clientY-previous.y)/root.clientHeight});
      } else layout.render();
    },{signal});
    el.addEventListener('click',()=>{selected=id;refresh();},{signal});
  }
  select.onchange=()=>{selected=Number(select.value);refresh();};
  visibility.onclick=()=>change({hidden:!layout.box(selected).hidden});
  size.oninput=()=>change({scale:size.valueAsNumber});
  bar.querySelector('[data-default]').onclick=()=>{layout.reset();refresh();};
  layout.onResize(()=>{drag=null;refresh();});
  refresh();
}

export function touchPad(root,send,signal,overlay=false,preferences={}) {
  const touches = new Map();
  let timer, pending, hidden = false;
  root.classList.add('pad-surface');
  root.setAttribute('aria-label','Virtual Pad');
  const controls = [];
  function scheduleHide() {
    clearTimeout(timer);
    if (overlay && !touches.size && !signal.aborted) timer = setTimeout(()=>{
      hidden = true;
      root.classList.add('pad-asleep');
    },10000);
  }
  function reveal() {
    const wasHidden = hidden;
    hidden = false;
    root.classList.remove('pad-asleep');
    scheduleHide();
    return wasHidden;
  }
  function flush() {
    cancelAnimationFrame(pending);
    pending = 0;
    const state = neutral();
    state.sticks = new Set();
    const held = new Map(Array.from(touches.values(),touch=>[touch.index,touch]));
    for (const [i,el] of controls.entries()) {
      const touch = held.get(i);
      if (el.classList.contains('pressed') !== !!touch) {
        el.classList.toggle('pressed',!!touch);
        el.setAttribute('aria-pressed',String(!!touch));
      }
      if (i>=17) {
        const stick = i-17;
        const [x,y] = touch?.value || [0,0];
        if (touch) state.sticks.add(stick);
        state.axes.splice(stick*2,2,Math.round(x*32767),Math.round(y*32767));
        el.firstChild.style.transform = 'translate('+x*65+'%,'+y*65+'%)';
      } else if (touch && (i===6 || i===7)) state.triggers[i-6] = touch.value;
      else if (touch) state.buttons |= touch.value;
    }
    send(state);
  }
  function up(event) {
    if (!touches.delete(event.pointerId)) return;
    event.stopPropagation();
    flush();
    scheduleHide();
  }
  function move(event) {
    const touch = touches.get(event.pointerId);
    if (!touch) return;
    event.stopPropagation();
    const {box,index} = touch;
    if (index>=17) {
      touch.value = stickAxes(event.clientX-touch.originX,event.clientY-touch.start,box.width/2);
    } else if (index===6 || index===7) {
      // A normal tap is a full pull. Slide upward to modulate the trigger.
      touch.value = Math.round(255*clamp(1+(event.clientY-touch.start)/box.height,0,1));
    } else if (index>=12 && index<=15) {
      const rect = touch.cross;
      const x = (event.clientX-rect.left)/rect.width-.5, y = (event.clientY-rect.top)/rect.height-.5;
      const threshold = Math.max(.075,Math.hypot(x,y)*.4);
      touch.value = (Math.abs(x)>threshold ? 1<<(x<0?14:15) : 0) | (Math.abs(y)>threshold ? 1<<(y<0?12:13) : 0);
    } else touch.value = 1<<index;
    if (event.type==='pointerdown' || (index>=12 && index<=15)) flush();
    else if (!pending) pending = requestAnimationFrame(flush);
  }
  const group = name => {
    const div = document.createElement('div');
    div.className = 'pad-'+name;
    root.append(div);
    return div;
  };
  const cross = group('cross');
  for (const [index,label] of padNames.entries()) {
    const button = document.createElement('button');
    button.type = 'button';
    button.setAttribute('aria-pressed','false');
    button.className = 'pad-key pad-k'+index;
    button.setAttribute('aria-label',({12:'Up',13:'Down',14:'Left',15:'Right'})[index] || label);
    if (index>=17) button.append(document.createElement('span'));
    else if (symbols[index]) {
      button.title=label;
      button.append(padIcon(index));
    } else button.textContent = label;
    (index>=12 && index<=15 ? cross : root).append(button);
    controls.push(button);
    if (!send) continue;
    button.addEventListener('pointerdown',event=>{
      event.preventDefault();
      event.stopPropagation();
      if (hidden || event.button!==0 || [...touches.values()].some(t=>t.control===button)) return;
      clearTimeout(timer);
      try { button.setPointerCapture(event.pointerId); } catch { if (event.isTrusted) return; }
      touches.set(event.pointerId,{index,control:button,box:button.getBoundingClientRect(),
        cross:index>=12 && index<=15 ? cross.getBoundingClientRect() : null,
        originX:event.clientX,start:event.clientY});
      move(event);
      if (index<17 && preferences.haptics && event.pointerType==='touch') {
        try { navigator.vibrate?.(9); } catch { /* Optional browser capability. */ }
      }
    },{signal});
    button.addEventListener('pointermove',move,{signal});
    for (const type of ['pointerup','pointercancel','lostpointercapture']) button.addEventListener(type,up,{signal});

  }
  function reset() { touches.clear(); flush(); scheduleHide(); }
  const layout=padLayout(root,controls,cross,preferences,signal,()=>{
    if (touches.size) reset();
  });
  if (!send) return layout;
  for (const event of ['orientationchange','pagehide','blur']) window.addEventListener(event,reset,{signal});
  document.addEventListener('visibilitychange',reset,{signal});
  root.addEventListener('contextmenu',event=>event.preventDefault(),{signal});
  signal.addEventListener('abort',()=>{
    clearTimeout(timer);
    cancelAnimationFrame(pending);
    touches.clear();
    send(null);
    root.remove();
  },{once:true});
  reset();
  return {reveal,reset};
}
