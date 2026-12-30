export function remoteInputPage(pc,state,h) {
  const available = remoteInputAvailable(pc,state);
  const enabled = state.componentEnabled?.['remote-input'] !== false;
  const ready = state.connection === 'Online' && available && enabled && state.remoteInputReady === true;
  const status = node('span',{id:'remote-input-status',class:'pill warn',role:'status'},!enabled?'Disabled':state.inputState || 'Disconnected');
  const detail = node('p',{id:'remote-input-detail',class:'small muted','aria-live':'polite',hidden:ready},
    !enabled ? 'Remote Input is installed but disabled in Manager Settings.' :
      ready ? '' : 'Connect to the PC to use Remote Input.');
  const connect = available && button('Connect to PC',() => h.connect(),{kind:'primary',disabled:!ready,id:'remote-input-connect'});
  const disconnect = button('',() => h.disconnect(),{symbol:'stop',title:'Stop input',disabled:true,id:'remote-input-disconnect'});
  const savedSensitivity = typeof state.pointerSensitivity === 'number' && Number.isFinite(state.pointerSensitivity)
    ? Math.max(.5,Math.min(3,Math.round(state.pointerSensitivity*4)/4)) : 1;
  const sensitivity = node('input',{type:'range',class:'range-control',min:'0.5',max:'3',step:'0.25',
    value:savedSensitivity,id:'remote-input-sensitivity',disabled:!enabled});
  const sensitivityValue = node('output',{for:sensitivity.id,class:'range-value'});
  const updateSensitivity = () => {
    const value = sensitivity.valueAsNumber;
    sensitivityValue.textContent = value+'×';
    sensitivity.setAttribute('aria-valuetext',value+' times');
    sensitivity.style.setProperty('--range-position',String((value-.5)/2.5));
    return value;
  };
  updateSensitivity();
  sensitivity.addEventListener('input',() => h.pointerSensitivity?.(pc,updateSensitivity(),false));
  sensitivity.addEventListener('change',() => h.pointerSensitivity?.(pc,updateSensitivity(),true));
  const pad = node('div',{class:'remote-touchpad'+(!enabled?' disabled':''),id:'remote-touchpad',role:'application',tabindex:'0',
    'aria-disabled':String(!enabled),
    'aria-label':'Remote touchpad. Drag to move, tap to click, use two fingers to scroll.'},
    node('span',{class:'remote-touchpad-label'},'Touchpad'),
    node('span',{class:'remote-touchpad-help'},'Drag to move · tap to click · two fingers to scroll'));
  const pointers = new Map();
  const held = new Map();
  let holdTimer;
  let startPoint;
  let movePoint;
  let twoFingerY;
  let scrollRemainder = 0;
  let motionX = 0, motionY = 0, motionTimer;
  const send = event => enabled && h.send(event);
  const flushMotion = () => {
    clearTimeout(motionTimer);
    motionTimer = undefined;
    const dx = Math.max(-180,Math.min(180,Math.round(motionX)));
    const dy = Math.max(-180,Math.min(180,Math.round(motionY)));
    motionX -= dx;
    motionY -= dy;
    if (dx || dy) send({type:'move',dx,dy});
  };
  pad.addEventListener('contextmenu',event => event.preventDefault());
  pad.addEventListener('pointerdown',event => {
    if (!enabled || event.button !== 0) return;
    event.preventDefault();
    if (document.activeElement !== deviceText) pad.focus({preventScroll:true});
    pad.setPointerCapture(event.pointerId);
    pointers.set(event.pointerId,{x:event.clientX,y:event.clientY});
    if (pointers.size === 1) {
      startPoint = {x:event.clientX,y:event.clientY,time:performance.now(),moved:held.size>0};
      movePoint = {x:event.clientX,y:event.clientY};
      twoFingerY = undefined;
    } else {
      flushMotion();
      if (startPoint) startPoint.moved = true;
      twoFingerY = [...pointers.values()].reduce((sum,point) => sum+point.y,0)/pointers.size;
    }
  });
  pad.addEventListener('pointermove',event => {
    if (!pointers.has(event.pointerId)) return;
    event.preventDefault();
    pointers.set(event.pointerId,{x:event.clientX,y:event.clientY});
    if (pointers.size >= 2) {
      const currentY = [...pointers.values()].reduce((sum,point) => sum+point.y,0)/pointers.size;
      const distance = twoFingerY === undefined ? 0 : currentY-twoFingerY;
      twoFingerY = currentY;
      if (startPoint) startPoint.moved = true;
      scrollRemainder += distance/30;
      const steps = Math.max(-5,Math.min(5,Math.trunc(scrollRemainder)));
      if (steps) { scrollRemainder -= steps; send({type:'scroll',delta:steps}); }
      return;
    }
    const dx = (event.clientX-movePoint.x)*sensitivity.valueAsNumber;
    const dy = (event.clientY-movePoint.y)*sensitivity.valueAsNumber;
    movePoint = {x:event.clientX,y:event.clientY};
    if (startPoint && Math.hypot(event.clientX-startPoint.x,event.clientY-startPoint.y)>8) startPoint.moved = true;
    motionX += dx;
    motionY += dy;
    // Keep high refresh touchscreens below the backend's input event limit.
    motionTimer ??= setTimeout(flushMotion,17);
  });
  const endPointer = event => {
    if (!pointers.has(event.pointerId)) return;
    const wasSingle = pointers.size === 1;
    const point = pointers.get(event.pointerId);
    pointers.delete(event.pointerId);
    try { pad.releasePointerCapture(event.pointerId); } catch {}
    if (wasSingle) {
      flushMotion();
      motionX = motionY = 0;
    }
    if (!held.size && wasSingle && startPoint && !startPoint.moved && performance.now()-startPoint.time<450 &&
        Math.hypot(point.x-startPoint.x,point.y-startPoint.y)<9) send({type:'click',button:'left'});
    startPoint = undefined;
    movePoint = pointers.size === 1 ? pointers.values().next().value : undefined;
    if (pointers.size < 2) { twoFingerY = undefined; scrollRemainder = 0; }
  };
  pad.addEventListener('pointerup',endPointer);
  const resetPointers = () => {
    if (held.size) {
      const buttons = [...held];
      held.clear();
      publishButtons();
      for (const [id,control] of buttons) {
        try { control.releasePointerCapture(id); } catch {}
      }
    }
    const captured = [...pointers.keys()];
    pointers.clear();
    for (const id of captured) {
      try { pad.releasePointerCapture(id); } catch {}
    }
    startPoint = movePoint = twoFingerY = undefined;
    scrollRemainder = 0;
    clearTimeout(motionTimer);
    motionTimer = undefined;
    motionX = motionY = 0;
  };
  for (const type of ['pointercancel','lostpointercapture']) pad.addEventListener(type,event => {
    if (pointers.has(event.pointerId)) resetPointers();
  });
  function publishButtons() {
    clearTimeout(holdTimer);
    const names = new Set([...held.values()].map(el=>el.dataset.mouse));
    for (const control of [left,right]) control.classList.toggle('held',names.has(control.dataset.mouse));
    if (send({type:'buttons',held:[...names]}) && held.size) holdTimer = setTimeout(publishButtons,600);
  }
  function mouseButton(name,label) {
    const control = button('',event=>{
      // Keyboard, assistive activation and older workers use an atomic click.
      if ((event.detail===0 || h.buttonHold?.()===false) && !held.size) send({type:'click',button:name});
    },{disabled:!ready,symbol:'mouse-'+name,title:label});
    control.dataset.mouse = name;
    control.addEventListener('mousedown',event=>{
      if (document.activeElement===deviceText) event.preventDefault();
    });
    control.addEventListener('contextmenu',event=>event.preventDefault());
    control.addEventListener('pointerdown',event=>{
      if (event.button!==0 || control.disabled || h.buttonHold?.()===false) return;
      event.preventDefault();
      try { control.setPointerCapture(event.pointerId); } catch { if (event.isTrusted) return; }
      flushMotion();
      if (startPoint) startPoint.moved = true;
      held.set(event.pointerId,control);
      publishButtons();
    });
    for (const type of ['pointerup','pointercancel','lostpointercapture']) {
      control.addEventListener(type,event=>{
        if (!held.delete(event.pointerId)) return;
        flushMotion();
        publishButtons();
      });
    }
    return control;
  }
  const left = mouseButton('left','Left click');
  const right = mouseButton('right','Right click');
  const controls = node('div',{class:'remote-input-bar'},
    node('div',{class:'remote-input-heading'},node('h1',{},'Remote Input'),status),detail);
  const pointerSettings = node('details',{class:'remote-pointer-settings'},
    node('summary',{'aria-label':'Pointer settings',title:'Pointer settings'},icon('pointer')),node('div',{class:'card remote-input-sensitivity'},
      node('label',{for:sensitivity.id},'Pointer sensitivity'),sensitivityValue,sensitivity));
  const clearModifiers = () => keyboard.querySelectorAll('.remote-key[aria-pressed=true]')
    .forEach(control => control.setAttribute('aria-pressed','false'));
  const closeKeyboard = () => {
    keyboard.hidden = true;
    deviceText.blur();
    deviceText.hidden = true;
    clearModifiers();
    modeButtons.querySelectorAll('[data-mode]').forEach(button => button.setAttribute('aria-pressed','false'));
    page.dispatchEvent(new Event('input-layout-change',{bubbles:true}));
  };
  const keyboard = node('section',{class:'card stack remote-virtual-keyboard',id:'remote-input-keyboard',hidden:true,
    'aria-label':'Remote Input keyboard'});
  const deviceText = node('textarea',{id:'remote-device-keyboard',class:'remote-device-keyboard',rows:'1',maxlength:'4096',
    autocomplete:'on',spellcheck:'true','aria-label':'Text for the PC',hidden:true,disabled:!enabled,tabindex:'-1'});
  let committedText = '';
  let composing = false;
  const resetText = () => { committedText = ''; deviceText.value = ''; composing = false; };
  deviceText.addEventListener('blur',()=>{
    resetText();
    deviceText.hidden = true;
    modeButtons.querySelector('[data-mode=device]').setAttribute('aria-pressed','false');
    page.dispatchEvent(new Event('input-layout-change',{bubbles:true}));
  });
  const sendDeviceEdit = () => {
    if (composing) return;
    const edit = textEdit(committedText,deviceText.value);
    if (!edit.erase && !edit.text) return;
    const bytes = new TextEncoder();
    let remaining = edit.erase;
    while (remaining > 40) {
      if (!send({type:'text',erase:40,text:''})) { resetText(); return; }
      remaining -= 40;
    }
    let chunk = '';
    for (const char of edit.text) {
      if (bytes.encode(chunk+char).length > 1200) {
        if (!send({type:'text',erase:remaining,text:chunk})) { resetText(); return; }
        chunk = '';
        remaining = 0;
      }
      chunk += char;
    }
    if (send({type:'text',erase:remaining,text:chunk})) committedText = deviceText.value;
    else resetText();
  };
  deviceText.addEventListener('compositionstart',() => { composing = true; });
  deviceText.addEventListener('compositionend',() => { composing = false; sendDeviceEdit(); });
  deviceText.addEventListener('input',event => { if (!event.isComposing && !composing) sendDeviceEdit(); });
  deviceText.addEventListener('keydown',event => {
    if (event.isComposing || composing) return;
    const map = {Enter:'ENTER',Tab:'TAB',Escape:'ESC',Delete:'DELETE',
      ArrowLeft:'LEFT',ArrowRight:'RIGHT',ArrowUp:'UP',ArrowDown:'DOWN',Home:'HOME',End:'END'};
    if (map[event.key]) {
      event.preventDefault(); sendDeviceEdit(); send({type:'key',keys:[map[event.key]]}); resetText();
    }
    else if (event.key === 'Backspace' && !deviceText.value) {
      event.preventDefault(); send({type:'key',keys:['BACKSPACE']});
    }
  });
  deviceText.addEventListener('beforeinput',event=>{
    if (event.isComposing || composing || !event.cancelable) return;
    if (event.inputType==='deleteContentBackward' && !deviceText.value) {
      event.preventDefault();
      send({type:'key',keys:['BACKSPACE']});
    }
  });
  const modeButtons = node('div',{class:'remote-keyboard-modes','role':'group','aria-label':'Keyboard mode'});
  const categorySelect = node('select',{class:'remote-keyboard-groups','aria-label':'BC Keyboard category'});
  const keyboardBody = node('div',{class:'remote-keyboard-body'});
  const key = (label,name,extra={}) => {
    const control = node('button',{type:'button',class:'remote-key'+(extra.wide?' wide':''),
      'aria-label':extra.label || label,disabled:!enabled},label);
    control.dataset.key = name;
    if (extra.modifier) control.setAttribute('aria-pressed','false');
    control.addEventListener('click',() => {
      if (extra.modifier) {
        control.setAttribute('aria-pressed',String(control.getAttribute('aria-pressed')!=='true'));
        return;
      }
      const modifiers = [...keyboard.querySelectorAll('.remote-key[aria-pressed=true]')].map(button => button.dataset.key);
      if (!modifiers.length && extra.text !== undefined) {
        send({type:'text',erase:0,text:extra.text});
      } else {
        send({type:'key',keys:[...modifiers,name]});
      }
      clearModifiers();
    });
    return control;
  };
  const keyRow = (...keys) => node('div',{class:'remote-key-row'},keys);
  const shortcut = (label,keys,description='') => button(label,() => {
    clearModifiers();
    send({type:'key',keys});
  },{disabled:!enabled,title:description});
  const literal = char => {
    const control = node('button',{type:'button',class:'remote-key','data-character':char,disabled:!enabled},char);
    control.addEventListener('click',() => {
      clearModifiers();
      send({type:'text',erase:0,text:char});
    });
    return control;
  };
  const groupViews = new Map();
  categorySelect.addEventListener('change',()=> {
    for (const [label,view] of groupViews) view.hidden = label !== categorySelect.value;
    keyboardBody.scrollTop = 0;
  });
  const makeGroup = (name,rows) => {
    const id = 'input-keys-'+name.toLowerCase().replace(/[^a-z]+/g,'-');
    const section = node('div',{class:'remote-key-group',id,hidden:true,'data-key-group':name},rows);
    groupViews.set(name,section);
    categorySelect.append(node('option',{value:name},name));
    keyboardBody.append(section);
  };
  const letters = (...rows) => rows.map(chars => keyRow(...[...chars].map(char =>
    key(char,char,{text:char.toLowerCase()}))));
  makeGroup('Main',[
    keyRow(key('Esc','ESC'),key('Tab','TAB'),key('⌫','BACKSPACE',{label:'Backspace'}),key('Del','DELETE'),key('Enter','ENTER',{wide:true})),
    ...letters('1234567890'),
    ...letters('QWERTYUIOP','ASDFGHJKL'),
    ...letters('ZXCVBNM'),
    keyRow(key('Space','SPACE',{wide:true}),key('Menu','MENU'),key('←','LEFT'),key('↑','UP'),key('↓','DOWN'),key('→','RIGHT')),
    keyRow(...[['-','MINUS'],['=','EQUAL'],['[','LEFTBRACE'],[']','RIGHTBRACE'],[';','SEMICOLON'],["'",'APOSTROPHE'],[',','COMMA'],['.','DOT'],['/','SLASH']].map(([label,name])=>key(label,name,{text:label}))),
  ]);
  makeGroup('Symbols',['?!.,:;-_','+=*/@#€%','&()[]{}<>',"\"'\\£$¥",'àèéìòù']
    .map(chars => keyRow(...[...chars].map(literal))));
  makeGroup('Navigation',[
    keyRow(key('Esc','ESC'),key('Tab','TAB'),key('Home','HOME'),key('End','END'),key('Page Up','PAGEUP'),key('Page Down','PAGEDOWN')),
    keyRow(key('Insert','INSERT'),key('Delete','DELETE'),key('Backspace','BACKSPACE'),key('Enter','ENTER')),
    keyRow(key('←','LEFT'),key('↑','UP'),key('↓','DOWN'),key('→','RIGHT'),key('Menu','MENU'),key('Pause','PAUSE')),
  ]);
  makeGroup('Function',[
    ...[1,7].map(start=>keyRow(...Array.from({length:6},(_,index)=>key('F'+(start+index),'F'+(start+index))))),
    keyRow(key('Print Screen','SYSRQ'),key('Pause / Break','PAUSE'),key('Esc','ESC'),key('Tab','TAB')),
  ]);
  makeGroup('Numpad',[
    keyRow(key('Num Lock','NUMLOCK'),key('/','KPSLASH'),key('*','KPASTERISK'),key('−','KPMINUS')),
    keyRow(key('7','KP7'),key('8','KP8'),key('9','KP9'),key('+','KPPLUS')),
    keyRow(key('4','KP4'),key('5','KP5'),key('6','KP6'),key('Enter','KPENTER')),
    keyRow(key('1','KP1'),key('2','KP2'),key('3','KP3'),key('0','KP0',{wide:true}),key('.','KPDOT')),
  ]);
  makeGroup('Media',[
    keyRow(key('Mute','MUTE'),key('Volume −','VOLUMEDOWN'),key('Volume +','VOLUMEUP')),
    keyRow(key('Previous','PREVIOUS'),key('Play / Pause','PLAYPAUSE'),key('Next','NEXT'),key('Stop','STOP')),
  ]);
  makeGroup('Linux / KDE',[
    notice('Common suggestions. Shortcuts depend on the active desktop and its keyboard settings.'),
    node('div',{class:'remote-shortcut-grid'},
      shortcut('Ctrl + Alt + T',['LEFTCTRL','LEFTALT','T'],'Often opens a terminal; desktop settings may differ.'),
      shortcut('Super',['LEFTMETA'],'Open the desktop launcher on many Linux desktops.'),
      shortcut('Alt + Tab',['LEFTALT','TAB'],'Switch windows.'),
      shortcut('Ctrl + C',['LEFTCTRL','C'],'Copy selected content.'),
      shortcut('Ctrl + X',['LEFTCTRL','X'],'Cut selected content.'),
      shortcut('Ctrl + V',['LEFTCTRL','V'],'Paste.'),
      shortcut('Ctrl + A',['LEFTCTRL','A'],'Select all.'),
      shortcut('Ctrl + Z',['LEFTCTRL','Z'],'Undo in applications that support it.'),
      shortcut('Ctrl + Shift + Z',['LEFTCTRL','LEFTSHIFT','Z'],'Redo in applications that use this combination.'),
      shortcut('Ctrl + Shift + Esc',['LEFTCTRL','LEFTSHIFT','ESC'],'System monitor shortcut varies by desktop.'),
      shortcut('Super + E',['LEFTMETA','E'],'File manager shortcut varies by desktop.')),
  ]);
  groupViews.get('Main').hidden = false;
  categorySelect.value = 'Main';
  const modifiers = node('div',{class:'remote-modifiers','role':'group','aria-label':'Modifiers for the next key'},
    keyRow(key('Ctrl','LEFTCTRL',{modifier:true}),key('Alt','LEFTALT',{modifier:true}),
      key('Shift','LEFTSHIFT',{modifier:true}),key('AltGr','RIGHTALT',{modifier:true}),
      key('Super','LEFTMETA',{modifier:true})));
  const switchMode = mode => {
    if (!enabled) return;
    if (modeButtons.querySelector('[data-mode='+mode+']').getAttribute('aria-pressed') === 'true') {
      closeKeyboard();
      return;
    }
    keyboard.hidden = mode !== 'system';
    modeButtons.querySelectorAll('[data-mode]').forEach(control=>control.setAttribute('aria-pressed',String(control.dataset.mode===mode)));
    keyboardBody.hidden = mode !== 'system';
    categorySelect.hidden = mode !== 'system';
    modifiers.hidden = mode !== 'system';
    deviceText.hidden = mode !== 'device';
    if (mode === 'device') deviceText.focus({preventScroll:true});
    else deviceText.blur();
    clearModifiers();
    page.dispatchEvent(new Event('input-layout-change',{bubbles:true}));
  };
  for (const [mode,label] of [['system','BC Keyboard'],['device','Device Keyboard']]) {
    const control = button(label,()=>switchMode(mode),{
      id:mode==='system' ? 'remote-input-keyboard-toggle' : 'remote-input-device-toggle',symbol:mode==='system'?'keyboard':'input-device',disabled:!enabled});
    control.addEventListener('pointerdown',event=>{
      if (document.activeElement===deviceText) event.preventDefault();
    });
    control.dataset.mode=mode;
    control.setAttribute('aria-controls',mode==='device'?deviceText.id:keyboard.id);
    control.setAttribute('aria-pressed','false');
    modeButtons.append(control);
  }
  const clipboardAllowed=clipboardAvailable(pc,state);
  let inputConnected=ready;
  function clipboardMenu(kind,anchor){
    const copy=kind==='copy';
    const dialog=node('dialog',{class:'card input-clipboard-menu','aria-label':copy?'Copy':'Paste'});
    const choose=(label,symbol,action,disabled=false)=>button(label,()=>{
      dialog.close();
      action();
    },{symbol,disabled});
    const local=choose(copy?'Copy':'Paste',copy?'copy':'clipboard',()=>send({type:'key',keys:['LEFTCTRL',copy?'C':'V']}));
    const device=choose(copy?'Copy to Device':'Paste from Device',copy?'copy-device':'paste-device',()=>h.inputClipboard?.(kind+'-device',page),!clipboardAllowed);
    dialog.append(local,device);
    anchor.setAttribute('aria-expanded','true');
    dialog.addEventListener('close',()=>{anchor.setAttribute('aria-expanded','false');dialog.remove();},{once:true});
    dialog.addEventListener('click',event=>{if(event.target===dialog){
      const rect=dialog.getBoundingClientRect();
      if(event.clientX<rect.left||event.clientX>rect.right||event.clientY<rect.top||event.clientY>rect.bottom)dialog.close();
    }});
    page.append(dialog);bcmCompanion.showDialog(dialog);
  }
  function clipboardButton(kind){
    const control=button('',()=>clipboardMenu(kind,control),{symbol:kind==='copy'?'copy':'clipboard',
      title:kind==='copy'?'Copy':'Paste',disabled:!inputConnected});
    control.dataset.inputClipboard=kind;
    control.setAttribute('aria-haspopup','dialog');
    control.setAttribute('aria-expanded','false');
    return control;
  }
  keyboard.append(node('div',{class:'remote-keyboard-header'},node('h2',{},icon('keyboard'),'BC Keyboard'),
    categorySelect,clipboardButton('paste'),button('',closeKeyboard,{symbol:'clear',title:'Close keyboard'})),modifiers,keyboardBody);
  const gamepadActions = [...padButtons(h,true).children];
  for (const control of gamepadActions) control.hidden=!padAllowed(pc,state);
  const actions = node('div',{class:'remote-input-actions'},gamepadActions,connect,disconnect);
  const dismiss = button('',closeKeyboard,{symbol:'clear',title:'Dismiss Device Keyboard',id:'dismiss-device-keyboard'});
  dismiss.addEventListener('pointerdown',event=>event.preventDefault());
  const page = node('div',{class:'remote-input-page'+(!available?' unavailable-input':'')},controls,actions,
    available && pad,available && node('div',{class:'remote-pointer-tools'},left,right,pointerSettings),
    available && node('div',{class:'remote-clipboard-tools'},clipboardButton('copy'),clipboardButton('paste')),
    available && modeButtons,available && keyboard,available && dismiss,deviceText);
  page.addEventListener('input-keyboard-dismissed',()=>{
    if (document.activeElement===deviceText) closeKeyboard();
  });
  page.addEventListener('reset-mouse',resetPointers);
  page.addEventListener('open-pad',()=>{ closeKeyboard(); resetPointers(); resetText(); });
  page.addEventListener('input-text-rejected',resetText);
  page.addEventListener('inputconnection',event => {
    left.disabled = right.disabled = !event.detail;
    inputConnected=event.detail;
    page.querySelectorAll('[data-input-clipboard]').forEach(control=>control.disabled=!event.detail);
    if(!event.detail)page.querySelector('.input-clipboard-menu[open]')?.close();
    if (event.detail) return;
    closeKeyboard();
    resetPointers();
    resetText();
    deviceText.blur();
  });
  return page;
}
