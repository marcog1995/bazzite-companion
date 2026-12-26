// Standard Gamepad API positions, independent of the labels printed on a controller.
const names = ['a','b','x','y','lb','rb',null,null,'back','play','lsClk','rsClk','up','down','left','right','special'];
const labels = ['A','B','X','Y','LB','RB','LT','RT','View','Menu','L3','R3','▲','▼','◀','▶','Home'];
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

export function orderedPadStates(previous,state){
  const before=previous?.buttons||0,after=state?.buttons||0,guide=1<<16,a=1;
  const chord=guide|a;
  // Steam recognizes Guide then A, followed by A release then Guide release.
  // Distinct reports preserve both edges even for a very short touch.
  if(!(before&chord)&&(after&chord)===chord)return [{...state,buttons:after&~a},state];
  if((before&chord)===chord&&!(after&chord)){
    const interim={...(state||neutral()),buttons:after|guide};
    return [interim,state];
  }
  return [state];
}

export function gamepads(send,signal,{streaming=false,warning=()=>{},congested=()=>false}={}) {
  const sources = new Map(), sent = new Map();
  let touch, frame, lastSample = -Infinity, heartbeat, retry, warned = false, suspended = false;
  let deferred;
  function emit(index,state,force=false) {
    const previous = sent.get(index);
    if (!state && !previous) return;
    if (!force && previous && state && previous.buttons === state.buttons &&
        previous.axes.every((v,i)=>v===state.axes[i]) && previous.triggers.every((v,i)=>v===state.triggers[i])) return;
    // Keep only the latest continuous motion while the browser is still sending.
    // Send button edges, stick stops and reversals immediately.
    if (!force && previous && state && previous.buttons===state.buttons &&
        previous.triggers.every((v,i)=>v===state.triggers[i]) &&
        state.axes.every((v,i)=>!previous.axes[i] || v*previous.axes[i]>0) && congested()) {
      if (!deferred) deferred=requestAnimationFrame(()=>{
        deferred=0;
        if (!suspended && !signal.aborted) publish();
      });
      return;
    }
    if (deferred) {
      cancelAnimationFrame(deferred);
      deferred=0;
    }
    for(const report of orderedPadStates(previous,state)){
      let delivered;
      try { delivered = send(report,index); }
      catch {
        if (!warned && !signal.aborted) warning('Controller input was interrupted. Reconnect if it does not resume.');
        warned = true;
      }
      if (!delivered) {
        if (!retry && !suspended && !signal.aborted && !document.hidden) retry = setTimeout(()=>{retry=0; publish();},100);
        return;
      }
      if (report) sent.set(index,report); else sent.delete(index);
    }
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
    cancelAnimationFrame(deferred);
    deferred=0;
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
  let editing=false;
  const resume = () => { if (!editing) { suspended = false; scan(); } };
  for (const type of ['gamepadconnected','gamepaddisconnected','focus'])
    window.addEventListener(type,scan,{signal});
  window.addEventListener('pageshow',resume,{signal});
  document.addEventListener('visibilitychange',()=>document.hidden ? release() : resume(),{signal});
  window.addEventListener('pagehide',release,{signal});
  signal.addEventListener('abort',release,{once:true});
  scan();
  const update = state => {
    if (suspended || signal.aborted || document.hidden) return;
    touch = state;
    publish();
  };
  update.editing=value=>{
    editing=value;
    if (!editing) {resume();return;}
    suspended=true;
    cancelAnimationFrame(frame);
    frame=0;
    clearTimeout(retry);
    retry=0;
    clearTimeout(heartbeat);
    touch=null;
    sources.clear();
    send.sample?.(sources,[],0);
    for (const index of sent.keys()) emit(index,neutral());
  };
  return update;
}

const symbols = {
  8:'M9 8h12v11H9z M6 15H3V5h12',
  9:'M4 6h16M4 12h16M4 18h16',
  16:'M3 11l9-8 9 8M5 10v10h5v-6h4v6h5V10',
  19:'M5 12h.01M12 12h.01M19 12h.01',
};
const padNames = [...labels,'Left stick','Right stick','Quick Access Menu'];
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

// Normalize against the rendered touch area, in PointerEvent client coordinates.
// Unified dual-purpose curve: fine precision in inner travel for pointer and
// aiming, smooth ramp to full deflection at outer travel for gaming.
const stickDefaults = {dead:7,sensitivity:100,curve:'progressive'};
export function stickGeometry(rect) {
  return {x:rect.left+rect.width/2,y:rect.top+rect.height/2,rx:rect.width/2,ry:rect.height/2};
}
const testRadius = () => clamp(Math.min(innerWidth,innerHeight)*.18,58,96);
export function stickAxes(dx,dy,radius,settings=stickDefaults) {
  const distance = Math.hypot(dx,dy);
  const dead = clamp(settings.dead ?? stickDefaults.dead,0,30)/100;
  if (!Number.isFinite(distance) || radius<=0 || distance<=radius*dead) return [0,0];
  const gain = clamp(settings.sensitivity ?? 100,50,175)/100;
  const fraction = Math.min(1,(distance/radius-dead)/(1-dead)*Math.max(1,gain));
  // Smooth dual-zone progressive response: gentle low-speed inner region for
  // accurate desktop pointer control and micro-aiming, smooth midrange above
  // Steam Input's deadzone, and full travel at the outer rim without a steep cliff.
  const shaped = settings.curve==='linear' ? fraction :
    0.52 * fraction * fraction + 0.48 * fraction;
  // Lower sensitivity softens the midrange while retaining full boundary travel.
  const scale = (shaped+Math.min(0,gain-1)*shaped*(1-shaped))/distance;
  return [dx*scale,dy*scale];
}

// Framerate-independent analog pointer stepping with dead zone, smooth dual-zone
// precision floor + progressive response curve, speed modifiers, hard speed cap,
// immediate reversal, and zero residual drift.
const pointerStickDefaults = {dead:8,sensitivity:100,minSpeed:24,maxSpeed:760,curve:2.05};
export function analogPointerStep(dx,dy,dtMs,settings=pointerStickDefaults) {
  const dt = Math.min(33,Math.max(0,Number.isFinite(dtMs)?dtMs:0))/1000;
  if (dt<=0) return [0,0];
  const distance = Math.hypot(dx,dy);
  const dead = clamp(settings.dead ?? pointerStickDefaults.dead,0,30)/100;
  if (!Number.isFinite(distance) || distance<=dead) return [0,0];
  const clamped = Math.min(1,distance);
  const normalized = (clamped-dead)/(1-dead);
  const exponent = clamp(settings.curve ?? pointerStickDefaults.curve,1,4);
  const gain = clamp(settings.sensitivity ?? pointerStickDefaults.sensitivity,25,200)/100;
  const mult = clamp(settings.multiplier ?? 1,0.2,2.5);
  const minSpeed = clamp(settings.minSpeed ?? pointerStickDefaults.minSpeed,0,120)*gain*mult;
  const maxSpeed = clamp(settings.maxSpeed ?? pointerStickDefaults.maxSpeed,150,1500);
  const cap = Math.min(1500,maxSpeed*Math.max(1,mult));
  const rawSpeed = minSpeed + Math.pow(normalized,exponent)*Math.max(0,maxSpeed*gain*mult - minSpeed);
  const speed = Math.min(cap,rawSpeed);
  const step = speed*dt/distance;
  return [dx*step,dy*step];
}

export function createAnalogPointerLoop(sendMove,signal,settings=pointerStickDefaults) {
  let sx = 0, sy = 0, mult = 1, remX = 0, remY = 0, raf = 0, last = 0;
  const nowMs = () => typeof performance !== 'undefined' ? performance.now() : Date.now();
  function stop() {
    if (raf && typeof cancelAnimationFrame === 'function') cancelAnimationFrame(raf);
    raf = 0;
    last = 0;
    sx = 0; sy = 0; mult = 1;
    remX = 0; remY = 0;
  }
  function tick(now) {
    raf = 0;
    if (signal?.aborted || (sx === 0 && sy === 0)) { remX = 0; remY = 0; last = 0; return; }
    const dt = last ? Math.min(33, Math.max(0, now - last)) : 16;
    last = now;
    const [stepX, stepY] = analogPointerStep(sx, sy, dt, {...settings, multiplier: mult});
    if (stepX === 0 && stepY === 0) {
      remX = 0; remY = 0; last = 0;
      return;
    }
    // Immediate direction reversal: drop opposite-sign subpixel remainder.
    if (stepX * remX < 0) remX = 0;
    if (stepY * remY < 0) remY = 0;
    remX += stepX;
    remY += stepY;
    const ix = Math.trunc(remX);
    const iy = Math.trunc(remY);
    remX -= ix;
    remY -= iy;
    if (ix !== 0 || iy !== 0) sendMove(ix, iy);
    if (typeof requestAnimationFrame === 'function') raf = requestAnimationFrame(tick);
  }
  function setAxis(x, y, speedMultiplier = 1) {
    const nx = clamp(x, -1, 1);
    const ny = clamp(y, -1, 1);
    if (nx * sx < 0) remX = 0;
    if (ny * sy < 0) remY = 0;
    sx = nx; sy = ny;
    mult = Number.isFinite(speedMultiplier) ? speedMultiplier : 1;
    const dead = clamp(settings.dead ?? pointerStickDefaults.dead, 0, 30) / 100;
    if (Math.hypot(sx, sy) <= dead) {
      stop();
      return;
    }
    if (!raf && !signal?.aborted && typeof requestAnimationFrame === 'function') {
      last = nowMs();
      raf = requestAnimationFrame(tick);
    }
  }
  signal?.addEventListener?.('abort', stop, {once:true});
  globalThis.window?.addEventListener?.('blur', stop, {signal});
  globalThis.document?.addEventListener?.('visibilitychange', () => { if (globalThis.document?.hidden) stop(); }, {signal});
  return {setAxis, stop};
}

export function createGamepadPointerController({move,setButtons,scroll,passState,onModeChange,signal,settings=pointerStickDefaults}) {
  let enabled = false;
  let heldMouse = new Set();
  let scrollTimer = 0, scrollDx = 0, scrollDy = 0;
  let viewHoldTimer = 0, viewHeldOnly = false, viewSwallowed = false;
  const loop = createAnalogPointerLoop((dx, dy) => {
    if (enabled) move?.(dx, dy);
  }, signal, settings);
  const stopScroll = () => {
    if (scrollTimer && typeof clearInterval === 'function') clearInterval(scrollTimer);
    scrollTimer = 0;
    scrollDx = 0;
    scrollDy = 0;
  };
  const clearViewHold = () => {
    clearTimeout(viewHoldTimer);
    viewHoldTimer = 0;
    viewHeldOnly = false;
  };
  const releaseMouse = () => {
    stopScroll();
    if (heldMouse.size) {
      const prev = heldMouse;
      heldMouse = new Set();
      setButtons?.(heldMouse, prev);
    }
  };
  function setEnabled(next) {
    const target = !!next;
    if (target === enabled) return enabled;
    enabled = target;
    loop.stop();
    releaseMouse();
    if (enabled) passState?.(neutral());
    try { globalThis.navigator?.vibrate?.(14); } catch {}
    onModeChange?.(enabled);
    return enabled;
  }
  function updateScroll(dx, dy) {
    if (dx === scrollDx && dy === scrollDy) return;
    stopScroll();
    scrollDx = dx;
    scrollDy = dy;
    if (dx !== 0 || dy !== 0) {
      scroll?.(dx, dy);
      if (typeof setInterval === 'function') {
        scrollTimer = setInterval(() => {
          if (enabled && (scrollDx !== 0 || scrollDy !== 0)) scroll?.(scrollDx, scrollDy);
          else stopScroll();
        }, 95);
      }
    }
  }
  function handle(state, index = 0) {
    if (index !== 0) return passState?.(state, index);
    if (!state) {
      clearViewHold();
      viewSwallowed = false;
      loop.stop();
      releaseMouse();
      return passState?.(null, index);
    }
    const viewMask = 1 << 8;
    const onlyView = state.buttons === viewMask &&
      state.axes.every(a => Math.abs(a) < 4500) &&
      state.triggers.every(t => t < 30);
    if (onlyView && !viewHeldOnly && !viewSwallowed) {
      viewHeldOnly = true;
      viewHoldTimer = setTimeout(() => {
        viewHoldTimer = 0;
        if (viewHeldOnly && !signal?.aborted) {
          viewSwallowed = true;
          setEnabled(!enabled);
        }
      }, 600);
    } else if (!onlyView) {
      clearViewHold();
      if (!(state.buttons & viewMask)) viewSwallowed = false;
    }
    if (!enabled) {
      if (viewSwallowed && (state.buttons & viewMask)) {
        return passState?.({...state, buttons: state.buttons & ~viewMask}, index);
      }
      return passState?.(state, index);
    }
    const lx = (state.axes[0] || 0) / 32767, ly = (state.axes[1] || 0) / 32767;
    const rx = (state.axes[2] || 0) / 32767, ry = (state.axes[3] || 0) / 32767;
    const lMag = Math.hypot(lx, ly), rMag = Math.hypot(rx, ry);
    const mult = (state.buttons & (1 << 4)) ? 0.35 : (state.buttons & (1 << 5)) ? 1.75 : 1;
    const dualStickScroll = rMag > 0.08 && lMag > 0.22;
    const [px, py] = dualStickScroll || rMag >= lMag ? [rx, ry] : [lx, ly];
    loop.setAxis(px, py, mult);

    const nextMouse = new Set();
    if ((state.buttons & 1) || (state.triggers[1] || 0) > 110) nextMouse.add('left');
    if ((state.buttons & 2) || (state.triggers[0] || 0) > 110) nextMouse.add('right');
    if (state.buttons & 4) nextMouse.add('middle');
    if (nextMouse.size !== heldMouse.size || [...nextMouse].some(b => !heldMouse.has(b))) {
      const prev = heldMouse;
      heldMouse = nextMouse;
      setButtons?.(heldMouse, prev);
    }

    let sdx = (state.buttons & (1 << 15) ? 1 : 0) - (state.buttons & (1 << 14) ? 1 : 0);
    let sdy = (state.buttons & (1 << 12) ? 1 : 0) - (state.buttons & (1 << 13) ? 1 : 0);
    if (!sdx && !sdy && dualStickScroll) {
      if (Math.abs(ly) > 0.25) sdy = ly < 0 ? 1 : -1;
      else if (Math.abs(lx) > 0.25) sdx = lx > 0 ? 1 : -1;
    }
    updateScroll(sdx, sdy);
    return passState?.(neutral(), index);
  }
  signal?.addEventListener?.('abort', () => {
    clearViewHold();
    loop.stop();
    releaseMouse();
  }, {once:true});
  return {
    handle,
    setEnabled,
    toggle: () => setEnabled(!enabled),
    isEnabled: () => enabled,
  };
}

export function makePointerToggleButton(controller, onActivate) {
  const btn = document.createElement('button');
  btn.type = 'button';
  btn.className = 'btn pad-pointer-toggle';
  btn.setAttribute('aria-pressed', String(controller.isEnabled()));
  btn.title = 'Toggle Gamepad Pointer Mode (or hold View for 0.6s). A/RT: click & drag · B/LT: right-click · LB: slow · RB: fast · D-pad: scroll';
  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  svg.setAttribute('viewBox', '0 0 24 24');
  svg.setAttribute('aria-hidden', 'true');
  const path = document.createElementNS(svg.namespaceURI, 'path');
  path.setAttribute('d', 'M5 3l14 8-6.5 2L9 20z');
  svg.append(path);
  const text = document.createElement('span');
  const sync = active => {
    btn.setAttribute('aria-pressed', String(active));
    text.textContent = active ? 'Pointer: On' : 'Pointer';
  };
  sync(controller.isEnabled());
  btn.append(svg, text);
  btn.addEventListener('pointerdown', e => e.stopPropagation());
  btn.addEventListener('click', e => {
    e.preventDefault();
    e.stopPropagation();
    controller.toggle();
    onActivate?.(controller.isEnabled());
  });
  return {button: btn, sync};
}

export function stickOutput(x,y,geometry,settings) {
  if (!geometry.rx || !geometry.ry) return [0,0];
  return stickAxes((x-geometry.x)/geometry.rx,(y-geometry.y)/geometry.ry,1,settings)
    .map(v=>Math.round(v*32767));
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
  base[19] = {...base[16],y:height*(landscape?.33:.64)};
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
  const layoutParts=controls[19]?[...parts,19]:parts;
  const elements = layoutParts.map(id=>[id,id===12 ? cross : controls[id]]);
  let width, height, base, orientation, current, resized, rootRect;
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
    if(controls[19])current[19]=nearest(fit(19,settings[19]),Object.values(current))||{...fit(19,settings[19]),hidden:true};
    for (const [id,el] of elements) place(el,current[id]);
  }
  function resize() {
    if (!root.clientWidth || !root.clientHeight) return;
    const nextOrientation=root.closest('#streaming-stage')?.streamingArea?.orientation||(innerWidth>innerHeight?'landscape':'portrait');
    const rect=root.getBoundingClientRect();
    const transformed=rootRect&&['left','top','width','height'].some(key=>rootRect[key]!==rect[key]);
    rootRect=rect;
    if (width===root.clientWidth && height===root.clientHeight && orientation===nextOrientation) {
      if(transformed)onResize();
      return;
    }
    width=root.clientWidth;
    height=root.clientHeight;
    orientation=nextOrientation;
    base=padDefaults(width,height,orientation==='landscape');
    render();
    onResize();
    resized?.();
  }
  const observer=new ResizeObserver(resize);
  observer.observe(root);
  root.closest('#streaming-stage')?.addEventListener('streaming-viewport',resize,{signal});
  signal.addEventListener('abort',()=>observer.disconnect(),{once:true});
  resize();
  return {elements,box:id=>current[id],render,
    onResize(callback){ resized=callback; },
    reset(){ delete preferences[orientation]; render(); },
    move(ids,dx,dy,commit) {
      const boxes=ids.map(id=>current[id]);
      const limit=(delta,key,size,length)=>clamp(delta,
        Math.max(...boxes.map(b=>b[size]/2-b[key])),Math.min(...boxes.map(b=>length-b[size]/2-b[key])));
      dx=limit(dx,'x','w',width);
      dy=limit(dy,'y','h',height);
      const others=Object.values(current).filter(b=>!boxes.includes(b));
      const moved=boxes.map(box=>({...box,x:box.x+dx,y:box.y+dy}));
      if (!commit) {
        for (const [id,el] of elements) if (ids.includes(id)) place(el,moved[ids.indexOf(id)]);
        return;
      }
      if (!moved.every(box=>free(box,others))) {render();return false;}
      const saved=preferences[orientation]??={};
      moved.forEach(({x,y,scale},i)=>{saved[ids[i]]={x:x/width,y:y/height,scale};});
      render();
      return true;
    },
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
  let drag,multiple=false;
  const selected=new Set([17]);
  const select=bar.querySelector('select'), visibility=bar.querySelector('[data-hide]');
  const size=bar.querySelector('input[type=range]'), note=bar.querySelector('[role=status]');
  const multi=bar.querySelector('[data-multiple]'), clear=bar.querySelector('[data-clear]');
  const layout=touchPad(root,null,signal,false,preferences,true);
  function refresh(ok=true) {
    for (const [id,el] of layout.elements) {
      el.classList.toggle('selected',selected.has(id));
      select.querySelector('[value="'+id+'"]').textContent=partName(id)+(layout.box(id).hidden?' (hidden)':'');
    }
    const [id]=selected;
    const single=selected.size===1;
    select.value=single?String(id):'';
    size.value=String(single?layout.box(id).scale:1);
    visibility.textContent=single&&layout.box(id).hidden?'Show':'Hide';
    visibility.disabled=!selected.size;
    size.disabled=!single||!!layout.box(id).hidden;
    multi.setAttribute('aria-pressed',String(multiple));
    clear.disabled=!multiple || !selected.size;
    note.textContent=!ok?'Make space first.':multiple?selected.size+' selected':'';
  }
  function choose(id) {
    selected.clear();
    if (id!=null) selected.add(id);
    refresh();
  }
  multi.onclick=()=>{multiple=!multiple;choose(multiple?null:17);};
  clear.onclick=()=>choose(null);
  for (const [id,el] of layout.elements) {
    select.add(new Option(partName(id),String(id)));
    el.addEventListener('pointerdown',event=>{
      if (drag || event.button!==0) return;
      event.preventDefault();
      try { el.setPointerCapture(event.pointerId); } catch { if (event.isTrusted) return; }
      const deselect=multiple&&selected.has(id);
      if (!multiple || [...selected].some(key=>layout.box(key).hidden)) selected.clear();
      selected.add(id);
      drag={pointer:event.pointerId,x:event.clientX,y:event.clientY,deselect,ids:[...selected]};
      refresh();
    },{signal});
    el.addEventListener('pointermove',event=>{
      if (event.pointerId!==drag?.pointer) return;
      layout.move(drag.ids,event.clientX-drag.x,event.clientY-drag.y,false);
    },{signal});
    for (const type of ['pointerup','pointercancel','lostpointercapture']) el.addEventListener(type,event=>{
      if (event.pointerId!==drag?.pointer) return;
      const {x,y,ids,deselect}=drag;
      drag=null;
      const dx=event.clientX-x,dy=event.clientY-y;
      if (type==='pointerup' && Math.hypot(dx,dy)>3) {
        refresh(ids.length===1 ? layout.change(id,{x:(layout.box(id).x+dx)/root.clientWidth,
          y:(layout.box(id).y+dy)/root.clientHeight}) : layout.move(ids,dx,dy,true));
      } else {
        if (type==='pointerup' && deselect) selected.delete(id);
        layout.render();
        refresh();
      }
    },{signal});
    el.addEventListener('click',e=>{if (!e.detail && !multiple) choose(id);},{signal});
  }
  select.onchange=()=>choose(Number(select.value));
  visibility.onclick=()=>{
    const [id]=selected;
    const hidden=!layout.box(id).hidden;
    for (const key of selected) if (!layout.change(key,{hidden})) return refresh(false);
    choose(id);
  };
  size.oninput=()=>refresh(layout.change([...selected][0],{scale:size.valueAsNumber}));
  bar.querySelector('[data-default]').onclick=()=>{layout.reset();choose(17);};
  layout.onResize(()=>{drag=null;choose(17);});
  refresh();
}

// Preview uses the exact signed values sent to both input transports.
export function calibrate(panel,preferences,signal) {
  const picker=panel.querySelector('select'), field=panel.querySelector('[data-stick-test]');
  const inputs=[...panel.querySelectorAll('[data-setting]')];
  let touch,geometry,point,previewRadius;
  function measure() {
    field.style.setProperty('--diameter',2*testRadius()+'px');
    const next=stickGeometry(field.getBoundingClientRect());
    const changed=!geometry||Object.keys(next).some(key=>next[key]!==geometry[key]);
    geometry=next;
    previewRadius=[field.clientWidth/2,field.clientHeight/2];
    return changed;
  }
  function paint() {
    const index=Number(picker.value);
    const settings={...stickDefaults,...preferences.sticks?.[index]};
    const [px,py]=point||[geometry.x,geometry.y];
    const [x,y]=stickOutput(px,py,geometry,settings);
    const dx=geometry.rx?(px-geometry.x)/geometry.rx:0,dy=geometry.ry?(py-geometry.y)/geometry.ry:0;
    const magnitude=Math.hypot(dx,dy), ratio=Math.max(1,magnitude);
    field.style.setProperty('--dead',settings.dead+'%');
    const dot=(selector,a,b)=>field.querySelector(selector).style.transform=
      'translate('+a*previewRadius[0]+'px,'+b*previewRadius[1]+'px)';
    dot('.raw',dx/ratio,dy/ratio);
    dot('.result',x/32767,y/32767);
    panel.querySelector('output').textContent='Touch '+Math.round(100*magnitude/ratio)+'% · Output '+
      Math.min(100,Math.round(Math.hypot(x,y)*100/32767))+'% · X '+x+' · Y '+y;
    for (const el of inputs) if (el.type==='range') el.nextSibling.textContent=el.value+'%';
  }
  function reset() {touch=null;point=null;paint();}
  function load() {
    const settings={...stickDefaults,...preferences.sticks?.[picker.value]};
    for (const el of inputs) el.value=settings[el.dataset.setting];
    reset();
  }
  for (const el of inputs) el.oninput=()=>{
    const sticks=preferences.sticks??={};
    sticks[picker.value]=Object.fromEntries(inputs.map(input=>
      [input.dataset.setting,input.type==='range'?input.valueAsNumber:input.value]));
    paint();
  };
  picker.onchange=load;
  panel.querySelector('[data-reset-stick]').onclick=()=>{delete preferences.sticks?.[picker.value];load();};
  field.onpointerdown=e=>{
    if (touch) return;
    try {field.setPointerCapture(e.pointerId);} catch {if(e.isTrusted)return;}
    measure();
    touch={id:e.pointerId};
    point=[e.clientX,e.clientY];paint();
  };
  field.onpointermove=e=>{
    if (touch?.id!==e.pointerId) return;
    point=[e.clientX,e.clientY];paint();
  };
  field.onpointerup=field.onpointercancel=field.onlostpointercapture=e=>{if(touch?.id===e.pointerId)reset();};
  const resize=()=>{if(measure())reset();};
  const observer=new ResizeObserver(resize);
  observer.observe(field);
  signal.addEventListener('abort',()=>observer.disconnect(),{once:true});
  window.addEventListener('resize',resize,{signal});
  window.addEventListener('blur',reset,{signal});
  panel.addEventListener('close',reset);
  measure();load();
}

export function touchPad(root,send,signal,overlay=false,preferences={},qam=false,onQam=()=>{}) {
  const touches = new Map();
  let timer, pending, hidden = false;
  root.classList.add('pad-surface');
  if(Number.isFinite(preferences.opacity))root.style.setProperty('--pad-opacity',String(Math.min(100,Math.max(30,preferences.opacity))/100));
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
      if (i===17 || i===18) {
        const stick = i-17;
        const [x,y] = touch?.value || [0,0];
        if (touch) state.sticks.add(stick);
        state.axes.splice(stick*2,2,x,y);
        el.firstChild.style.transform = 'translate('+x*65/32767+'%,'+y*65/32767+'%)';
      } else if (touch && (i===6 || i===7)) state.triggers[i-6] = touch.value;
      else if (touch) state.buttons |= touch.value;
    }
    send(state);
  }
  function up(event) {
    const touch=touches.get(event.pointerId);
    if (!touches.delete(event.pointerId)) return;
    event.stopPropagation();
    if(touch.index===19&&event.type==='pointerup'){
      const {left,right,top,bottom}=touch.box;
      if(event.clientX>=left&&event.clientX<=right&&event.clientY>=top&&event.clientY<=bottom)onQam();
    }
    flush();
    scheduleHide();
  }
  function move(event) {
    const touch = touches.get(event.pointerId);
    if (!touch) return;
    event.stopPropagation();
    const {box,index} = touch;
    if (index===17 || index===18) {
      const previous=touch.value;
      let geom = touch.geometry;
      if (touch.dynamic) {
        const dx = event.clientX - touch.anchorX, dy = event.clientY - touch.anchorY;
        const dist = Math.hypot(dx, dy);
        if (dist > touch.leash) {
          const pull = (dist - touch.leash) / dist;
          touch.anchorX += dx * pull;
          touch.anchorY += dy * pull;
        }
        geom = {x: touch.anchorX, y: touch.anchorY, rx: touch.leash, ry: touch.leash};
      }
      touch.value = stickOutput(event.clientX,event.clientY,geom,preferences.sticks?.[index-17]);
      if (previous?.some((v,i)=>v && v*touch.value[i]<=0) ||
          (previous?.some(Boolean) && !touch.value.some(Boolean))) return flush();
    } else if (index===6 || index===7) {
      // A normal tap is a full pull. Slide upward to modulate the trigger.
      touch.value = Math.round(255*clamp(1+(event.clientY-touch.start)/box.height,0,1));
    } else if (index>=12 && index<=15) {
      const rect = touch.cross;
      const x = (event.clientX-rect.left)/rect.width-.5, y = (event.clientY-rect.top)/rect.height-.5;
      const threshold = Math.max(.075,Math.hypot(x,y)*.4);
      touch.value = (Math.abs(x)>threshold ? 1<<(x<0?14:15) : 0) | (Math.abs(y)>threshold ? 1<<(y<0?12:13) : 0);
    } else touch.value = index===19 ? 0 : 1<<index;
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
    if(index===19&&!qam)continue;
    const button = document.createElement('button');
    button.type = 'button';
    button.setAttribute('aria-pressed','false');
    button.className = 'pad-key pad-k'+index;
    button.setAttribute('aria-label',({12:'Up',13:'Down',14:'Left',15:'Right'})[index] || label);
    if (index===17||index===18) button.append(document.createElement('span'));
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
      const box=button.getBoundingClientRect();
      const geom=stickGeometry(box);
      const dynamic=(index===17||index===18)&&event.pointerType==='touch';
      touches.set(event.pointerId,{index,control:button,box,geometry:geom,
        dynamic,anchorX:event.clientX,anchorY:event.clientY,leash:Math.max(geom.rx,geom.ry)*1.15,
        cross:index>=12 && index<=15 ? cross.getBoundingClientRect() : null,
        start:event.clientY});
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
