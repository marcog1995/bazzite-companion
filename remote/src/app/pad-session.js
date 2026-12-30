let standalone, inputPads, inputStopped = false;
function bindInputPads() {
  const session = remoteInputSession;
  const runtime = state();
  if (standalone?.editing || !session || session.state!=='Connected' ||
      (!runtime.gamepadReady&&!runtime.gamepadTransition)) {
    inputPads?.lifetime.abort();
    inputPads = null;
    standalone?.pad?.reset();
    return;
  }
  if (runtime.gamepadTransition) {
    // A session probe may be temporarily inconclusive. Release held input
    // without destroying the controller owned by the still-authorized socket.
    if(inputPads&&!inputPads.paused){
      inputPads.send.editing(true);
      inputPads.paused=true;
      standalone?.pad?.reset();
    }
    return;
  }
  if (inputPads) {
    if(inputPads.paused){
      inputPads.paused=false;
      inputPads.send.editing(false);
      standalone?.pad?.reset();
    }
    return;
  }
  const lifetime = new AbortController();
  const rawSend = value => session.send(value ? {type:'gamepad',...value} : {type:'gamepad-close'});
  const send = gamepads(rawSend,
    lifetime.signal,{congested:()=>session.socket?.bufferedAmount>0,
      warning:message=>updateRemoteInputUI(session.state,message)});
  inputPads = {lifetime,send,paused:false};
  standalone?.pad?.reset();
}

function padContextMode(pcId, stream = null) {
  if (stream) return stream.game ? 'game' : 'desktop';
  const session = state(pcId).session;
  return session === 'wayland' || session === 'x11' || session === 'desktop' ? 'desktop' : 'game';
}

function mountVirtualPad({surface, send, signal, overlay, pcId, stream = null, qam = false, onQam = () => {}}) {
  return touchPad(
    surface,
    send,
    signal,
    overlay,
    state(pcId).padPreference,
    qam,
    onQam,
    () => padContextMode(pcId, stream),
  );
}

function closePad(back=true) {
  if (!standalone) return;
  const {lifetime,dialog,keepInput,editing,stream} = standalone;
  standalone = null;
  lifetime.abort();
  dialog.close();
  dialog.remove();
  if (stream) {
    if (stream===activeStream) {
      stream.frame.inert=false;
      stream.padSend.editing(false);
      if (stream.padEnabled) setStreamPad(stream);
      stream.controls.reveal();
    }
  } else if (!keepInput) stopRemoteInput();
  else if (editing) bindInputPads();
  if (back && history.state?.virtualPad) history.back();
  updates.changed();
}

function canOpenPad() {
  return !standalone && ['remote-input','dashboard'].includes(route) && padAllowed(current(),state());
}

function padDialog(editing,stream) {
  document.querySelector('.remote-input-page')?.dispatchEvent(new Event('open-pad'));
  const lifetime = new AbortController();
  const message = node('span',{role:'status'},editing?'':'Connecting…');
  const bar = node('div',{class:'pad-head'});
  const surface = node('div',{});
  const dialog = node('dialog',{class:'pad-screen'+(editing?' pad-editor':''),
    'aria-label':editing?'Edit Pad Layout':'Virtual Pad'},bar,surface);
  (stream?document.getElementById('streaming-stage'):document.body).append(dialog);
  bcmCompanion.showDialog(dialog);
  history.pushState({virtualPad:true},'',location.href);
  standalone = {dialog,lifetime,message,editing,stream,keepInput:route==='remote-input' && !!remoteInputSession?.desired};
  dialog.addEventListener('cancel',event=>{event.preventDefault(); closePad();});
  updates.changed();
  return {bar,surface,lifetime,message,dialog};
}

function editPad() {
  const pc=current();
  const stream=route==='streaming'?activeStream:null;
  if (stream) {
    if (!stream.ready || stream.switching || !stream.padSend || standalone) return;
    stream.controls.close();
    stream.keyboard?.viewerInput?.release();
    stream.padSend.editing(true);
    stream.padLife?.abort();
    stream.pad=null;
    stream.frame.inert=true;
  } else if(!canOpenPad()&&!(route==='streaming'&&hasStreaming(pc)&&!standalone))return;
  const draft=structuredClone(state().padPreference || {});
  const {bar,surface,lifetime,message,dialog}=padDialog(true,stream);
  if(!stream)dialog.dataset.qamAvailable=String(state().session==='game');
  // Release the physical pad while editing without taking a second input lease.
  bindInputPads();
  const cancel=node('button',{class:'btn',type:'button',onclick:()=>closePad()},'Cancel');
  const save=node('button',{class:'btn primary',type:'button',onclick:async()=>{
    if (save.disabled) return;
    save.disabled=true;
    const value=structuredClone(draft);
    try {
      await putSetting('pad-layout:'+pc.id,value);
      state(pc.id).padPreference=value;
      if (!lifetime.signal.aborted) closePad();
    } catch {
      message.textContent='Cannot save this layout. Check device storage.';
      save.disabled=false;
    }
  }},'Save');
  bar.append(cancel,save,node('select',{'aria-label':'Control'}),
    node('label',{},'Size',node('input',{type:'range',min:'.75',max:'1.35',step:'.05','aria-label':'Size'})),
    node('button',{class:'btn',type:'button','data-hide':''}),
    node('button',{class:'btn',type:'button','data-default':''},'Reset to Default'));
  const opacity=node('input',{type:'range',min:30,max:100,value:draft.opacity??72,'aria-label':'Gamepad opacity',
    oninput:event=>{draft.opacity=Number(event.target.value);surface.style.setProperty('--pad-opacity',String(draft.opacity/100));}});
  surface.style.setProperty('--pad-opacity',String((draft.opacity??72)/100));
  const appearance=node('details',{},node('summary',{},'Appearance'),node('label',{},'Opacity',opacity));
  bar.append(appearance);
  if (typeof navigator.vibrate==='function') {
    appearance.append(node('label',{},node('input',{type:'checkbox',checked:!!draft.haptics,
      onchange:event=>{draft.haptics=event.target.checked;}}),'Haptics'));
  }
  bar.append(node('button',{class:'btn',type:'button','data-multiple':''},'Multi-select'),
    node('button',{class:'btn',type:'button','data-clear':''},'Clear'),
    node('button',{class:'btn',type:'button',onclick:()=>{bcmCompanion.showDialog(panel);panel.querySelector('[data-calibration-heading]').focus({preventScroll:true});}},'Analog sticks'),message);
  const option=(value,label)=>node('option',{value},label);
  const slider=(key,label,min,max)=>node('label',{},label,
    node('input',{type:'range','data-setting':key,min,max}),node('span'));
  const panel=node('dialog',{class:'stick-calibration preferences','aria-label':'Analog sticks'},
    node('h2',{tabindex:'-1',autofocus:'','data-calibration-heading':''},'Analog sticks'),node('div',{class:'toolbar spread'},node('select',{'aria-label':'Stick'},
      option('0','Left stick'),option('1','Right stick')),
      node('button',{class:'btn primary',onclick:()=>panel.close()},'Done')),
    node('div',{class:'stick-grid'},
      node('div',{class:'stack'},slider('dead','Dead zone',0,30),slider('sensitivity','Sensitivity',50,175),
        node('label',{},'Response',node('select',{'data-setting':'curve'},option('progressive','Progressive'),option('linear','Linear'))),
        node('button',{class:'btn','data-reset-stick':''},'Reset this stick')),
      node('div',{class:'stick-test'},node('div',{'data-stick-test':''},node('i',{class:'raw'}),node('i',{class:'result'})),
        node('output'),node('small',{},'Drag from the center. The ring shows touch and the solid dot shows output.'))));
  dialog.append(panel);
  panel.addEventListener('cancel',e=>e.stopPropagation());
  calibrate(panel,draft,lifetime.signal,padContextMode(pc.id,stream));
  if(stream)surface.classList.add('pad-overlay');
  bar.classList.add('folded');
  const tools=node('button',{class:'btn',type:'button','aria-expanded':'false',onclick:()=>{
    const folded=bar.classList.toggle('folded');
    tools.setAttribute('aria-expanded',String(!folded));
    tools.textContent=folded?'Show tools ▾':'Hide tools ▴';
    bar.scrollTop=0;
  }},'Show tools ▾');
  save.after(tools);
  editLayout(surface,bar,draft,lifetime.signal,!stream||Boolean(stream.game&&stream.qamAvailable));
}

function padExit(signal) {
  const close=node('button',{class:'btn pad-exit',type:'button',
    'aria-label':'Hold for two seconds to close Virtual Pad',title:'Hold for 2 seconds'},'Close');
  let owner, timer;
  function cancel() {
    clearTimeout(timer);
    owner=undefined;
    close.classList.remove('holding');
  }
  function begin(id) {
    if (owner!==undefined) return;
    owner=id;
    close.classList.add('holding');
    timer=setTimeout(()=>closePad(),2000);
  }
  close.addEventListener('pointerdown',event=>{
    if (event.button!==0 || owner!==undefined) return;
    if (event.isTrusted) close.setPointerCapture(event.pointerId);
    begin(event.pointerId);
  });
  close.addEventListener('pointermove',event=>{
    if (owner!==event.pointerId) return;
    const rect=close.getBoundingClientRect();
    if (event.clientX<rect.left || event.clientX>rect.right ||
        event.clientY<rect.top || event.clientY>rect.bottom) cancel();
  });
  for (const type of ['pointerup','pointercancel','lostpointercapture','pointerleave'])
    close.addEventListener(type,event=>{if (owner===event.pointerId) cancel();});
  close.addEventListener('contextmenu',event=>event.preventDefault());
  close.addEventListener('keydown',event=>{
    if (event.key===' ' || event.key==='Enter') {
      event.preventDefault();
      if (!event.repeat) begin(event.key);
    }
  });
  close.addEventListener('keyup',event=>{if (owner===event.key) cancel();});
  close.addEventListener('blur',()=>{if (typeof owner==='string') cancel();});
  window.addEventListener('blur',cancel,{signal});
  document.addEventListener('visibilitychange',cancel,{signal});
  signal.addEventListener('abort',cancel,{once:true});
  return close;
}

function openPad() {
  if (!canOpenPad()) return;
  const {bar,surface,lifetime,message,dialog}=padDialog(false);
  if (!standalone.keepInput) startRemoteInput();
  bar.append(message, padExit(lifetime.signal));
  dialog.dataset.qamAvailable=String(state().session==='game');
  standalone.pad = mountVirtualPad({
    surface,
    send: padState => { inputPads?.send(padState); },
    signal: lifetime.signal,
    overlay: false,
    pcId: current().id,
    qam: true,
    onQam: () => {
      if(!remoteInputSession?.send({type:'qam'})) show('Quick Access Menu could not be sent.');
    },
  });
  if (standalone.keepInput) updateRemoteInputUI(remoteInputSession.state,remoteInputSession.message);
}

function updateRemoteInputUI(inputState,message='') {
  if (standalone && !standalone.editing) standalone.message.textContent =
    inputState==='Connected'&&state().gamepadTransition?'Waiting for the PC session…':
    inputState==='Connected'&&(!message||message==='Connected securely to this PC.')?'':message||inputState;
  const padReady=padAllowed(current(),state());
  for (const id of ['open-virtual-pad','edit-pad-layout']) {
    const button=view.querySelector('.remote-input-actions #'+id);
    if(button)button.hidden=!padReady;
  }
  const badge=document.getElementById('remote-input-status');
  if (!badge) return;
  badge.textContent=inputState;
  badge.classList.toggle('online',inputState==='Connected');
  badge.classList.toggle('warn',inputState!=='Connected');
  const detail=document.getElementById('remote-input-detail');
  if (detail) {
    detail.textContent=message;
    detail.hidden=!message || message==='Connected securely to this PC.' || message==='Input stopped.';
  }
  const connected=inputState==='Connected';
  const connect=document.getElementById('remote-input-connect');
  const disconnect=document.getElementById('remote-input-disconnect');
  if (connect) connect.disabled=connected||inputState==='Connecting'||inputState==='Reconnecting'||state().connection!=='Online'||state().remoteInputReady!==true;
  if (disconnect) {
    disconnect.disabled = !remoteInputSession?.desired;
    disconnect.hidden = disconnect.disabled;
    if (connect) connect.hidden = !disconnect.hidden;
  }
  const pad = document.getElementById('remote-touchpad');
  if (pad && (pad.dataset.connection!==inputState||pad.classList.contains('connected') !== connected)) {
    pad.dataset.connection=inputState;
    pad.classList.toggle('connected',connected);
    document.querySelector('.remote-input-page')?.dispatchEvent(
      new CustomEvent('inputconnection',{detail:connected}));
  }
  if (inputState==='Disconnected') {
    if (!remoteInputSession?.desired) updates.changed();
  }
}

function stopRemoteInput() {
  const session=remoteInputSession;
  inputPads?.lifetime.abort();
  inputPads = null;
  remoteInputSession=null;
  if (session) session.disconnect();
  if (state().inputState!=='Disconnected') state().inputState='Disconnected';
  updateRemoteInputUI('Disconnected','Input stopped.');
}

function startRemoteInput() {
  const pc=current();
  if (!pc || standalone?.editing || (route!=='remote-input'&&!standalone)) return;
  if (remoteInputSession?.desired && remoteInputSession.pc.id===pc.id) {
    void remoteInputSession.resume().catch(()=>{});
    return;
  }
  stopRemoteInput();
  const session=new RemoteInputSession(pc,(inputState,message)=>{
    if (remoteInputSession!==session||pc.id!==selected) return;
    state(pc.id).inputState=inputState;
    bindInputPads();
    updateRemoteInputUI(inputState,message);
    if(inputState==='Connected')scheduleRefresh(pc.id,0);
  });
  remoteInputSession=session;
  void session.connect().catch(()=>{});
}
