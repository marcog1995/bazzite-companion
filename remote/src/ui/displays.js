export function connectedDisplays(pc, state, h) {
  const panel = card(node('h2', {}, 'Connected Displays'));
  panel.id = 'connected-displays';
  const live = state.connected;
  const online = state.connection === 'Online';
  if (!live || !online) {
    panel.append(notice(online ? 'Reading connected displays…' : 'Connect to the PC to see its active displays.'));
    return panel;
  }
  if (live.message) panel.append(notice(live.message));
  if (!live.connected?.length) panel.append(notice('No physical displays are currently detected.'));
  for (const display of live.connected ?? []) {
    const details = [display.label && display.name, display.mode, display.enabled ? 'Active' : 'Inactive',
      display.primary && 'Primary', live.canSelect && !display.output && 'Selection unavailable'].filter(Boolean).join(' · ');
    const canSwitch = live.canSelect && display.output && pc.scopes.includes('control');
    panel.append(node('div', {class:'item toolbar spread'},
      node('div', {}, node('h3', {}, display.label || display.name), notice(details)),
      live.canSelect && button('Use this display', () => h.selectDisplay(display.id), {
        disabled:!canSwitch || Boolean(state.selectingDisplay) })));
  }
  return panel;
}

export function canApplyDisplay(pc, state, name, editor=false) {
  return state.connection === 'Online' && !state.applyingProfile && pc?.scopes.includes('control') &&
    (editor ? pc.scopes.includes('configuration') :
      Object.hasOwn(pc.draft?.displays ?? {}, name) && equal(pc.draft.displays[name], pc.base?.displays[name]));
}

export function gameModeDisplayPanel(pc, state, h) {
  const panel = card(node('div', {class:'toolbar spread'}, node('h2', {}, 'Game Mode Display'),
    state.gameModeDisplay?.sessionMode && status(state.gameModeDisplay.sessionMode === 'game' ? 'Game Mode' : 'Desktop Mode',
      state.gameModeDisplay.sessionMode === 'game' ? 'online' : '')));
  panel.id = 'gamemode-display-panel';
  const online = state.connection === 'Online';
  const gm = state.gameModeDisplay;
  if (!online) {
    panel.append(notice('Connect to the PC to configure the default Game Mode display.'));
    return panel;
  }
  if (!gm) {
    panel.append(notice('Reading Game Mode display settings…'));
    return panel;
  }
  const cur = gm.selected || '';
  const opts = [['', 'Automatic (Bazzite default)'], ...[...new Set([...(gm.outputs || []), ...(cur ? [cur] : [])])].map(v => [v, v])];
  const picker = select(opts, cur, {'aria-label':'Default Game Mode display', disabled:!gm.supported || !pc.scopes.includes('configuration')});
  const saveBtn = button('Save Game Mode display', () => h.saveGameModeDisplay(picker.value),
    {kind:'primary', disabled:!gm.supported || !pc.scopes.includes('configuration')});
  panel.append(field('Default Game Mode display', picker), row(saveBtn, button('', h.refreshDisplaysExtras, {symbol:'sync',title:'Refresh','aria-label':'Refresh'})),
    notice(gm.supported ? (gm.liveSwitchNote || '') : 'gamescope-session-plus is not detected on this PC.'));
  return panel;
}

export function hdmiCecPanel(pc, state, h) {
  const labels = {enabled:'Enabled', disabled:'Disabled', hardware_unavailable:'No hardware', unsupported_operation:'Unsupported', error:'Error'};
  const cec = state.hdmiCec;
  const panel = card(node('div', {class:'toolbar spread'}, node('h2', {}, 'HDMI-CEC'),
    cec && status(labels[cec.status] || cec.status, cec.status === 'enabled' ? 'online' : '')));
  panel.id = 'hdmi-cec-panel';
  const online = state.connection === 'Online';
  if (!online) {
    panel.append(notice('Connect to the PC to manage native Bazzite HDMI-CEC.'));
    return panel;
  }
  if (!cec) {
    panel.append(notice('Checking native Bazzite HDMI-CEC status…'));
    return panel;
  }
  panel.append(notice(cec.message || ''));
  const canConfig = pc.scopes.includes('configuration');
  const canControl = pc.scopes.includes('control');
  const canToggle = canConfig && cec.status !== 'hardware_unavailable' && cec.serviceEnabled !== 'masked';
  const controls = [button('Refresh CEC status', h.refreshDisplaysExtras, {symbol:'sync'})];
  if (canToggle && cec.status === 'disabled') controls.push(button('Enable HDMI-CEC', () => h.cecCommand({action:'enable'}), {kind:'primary'}));
  if (canToggle && cec.status === 'enabled') controls.push(button('Disable HDMI-CEC', () => h.cecCommand({action:'disable'}), {kind:'danger'}));
  panel.append(row(...controls));
  const ops = new Set(cec.supportedOperations || []);
  const opLabels = [['power-on','Power On TV'],['standby','Standby TV'],['active-source','Select Input'],
    ['volume-up','Volume Up'],['volume-down','Volume Down'],['mute','Mute']];
  const visibleOps = opLabels.filter(([key]) => cec.actionsAvailable && ops.has(key));
  if (visibleOps.length && canControl) {
    panel.append(node('h3', {}, 'Direct Controls'),
      row(...visibleOps.map(([key, label]) => button(label, () => h.cecCommand({action:key})))));
  }
  const settingEntries = Object.entries(cec.settings || {});
  if (settingEntries.length && canConfig) {
    panel.append(node('h3', {}, 'Bazzite HDMI-CEC Settings'),
      node('div', {class:'stack'}, ...settingEntries.map(([key, item]) => {
        const [lbl, box] = check(item.label, Boolean(item.enabled));
        box.onchange = () => h.cecCommand({action:'setting', setting:key, value:box.checked});
        return lbl;
      })));
  }
  if (cec.detectedDevices?.length) {
    panel.append(node('h3', {}, 'Detected CEC Devices'),
      node('div', {class:'stack'}, ...cec.detectedDevices.map(d =>
        notice([d.name || d.type, `Logical ${d.logicalAddress}`, d.powerStatus].filter(Boolean).join(' · ')))));
  }
  panel.append(node('details', {}, node('summary', {}, 'HDMI-CEC diagnostics'),
    node('pre', {}, JSON.stringify({
      status:cec.status, cecMode:cec.cecMode, service:cec.service, serviceEnabled:cec.serviceEnabled,
      serviceActive:cec.serviceActive, devices:cec.devices, usbAdapters:cec.usbAdapters,
      probeStatus:cec.probeStatus, usbProbeStatus:cec.usbProbeStatus, physicalAddress:cec.physicalAddress, supportedOperations:cec.supportedOperations
    }, null, 2))));
  return panel;
}

export function displaySummary(id,s){
  if(id==='connected-displays')return s.connected?.connected?.length??'Unknown';
  if(id==='gamemode-display-panel')return s.gameModeDisplay?s.gameModeDisplay.selected||'Automatic':'Unknown';
  return s.hdmiCec?.status?.replaceAll('_',' ')||'Unknown';
}

export function displaysPage(pc, state, h) {
  if (!pc?.draft) return node('div', {}, title('Displays'), card(notice('Pair a PC and complete the first sync.')));
  const live = state.displays;
  const profiles = pc.draft.displays;
  const inventory = live ?? pc.displayInventory ?? [];
  const pending=state.newDisplay;
  const saved=Object.entries(profiles).filter(([name])=>name!==pending?.name)
    .map(([name,profile])=>displayEditor(name,profile));
  const standard=card(node('div', {class:'toolbar spread'}, node('h2', {}, 'Display Profiles'),
      button('New Profile',()=>layoutDialog(),{kind:'primary',disabled:!!pending||saved.length>=10})),
      pending && displayEditor(pending.name,pending.profile,true),
      saved.length ? saved : !pending && notice('No profiles saved.'));

  function layoutDialog(name,replace,owner=standard){
    const create=!replace,online=h.displayOnline(pc.id);
    const title=create?'New Profile':'Capture Current Layout';
    const entry=input('',{maxlength:41,required:true,placeholder:'Living Room'});
    const capture=node('input',{type:'radio',name:'layout',checked:online,disabled:!online});
    const manual=node('input',{type:'radio',name:'layout',checked:!online});
    const fields=node('div',{class:'stack'},field('Profile name',entry),
      node('label',{class:'check'},capture,'Capture Current Layout'),
      node('label',{class:'check'},manual,'Create Layout Manually'),
      !online&&notice('Connect to the PC to capture a live layout.'));
    const confirm=button(create?'Create':'Replace Layout',submit,{kind:'primary'});
    const dialog=node('dialog',{class:'card bcm-question display-question','aria-label':title},
      node('h3',{},title),create?fields:node('p',{},`Replace the layout of “${name}” with the current KDE layout? Your description and audio settings will stay unchanged. Save the profile to keep the change.`),
      node('div',{class:'tool-line'},button('Cancel',()=>dialog.close()),confirm));
    entry.onkeydown=e=>{if(e.key==='Enter'&&!e.isComposing)confirm.click();};
    showDialog(dialog);
    async function submit(){
      const id=create?entry.value.trim():name;
      if(create&&!PROFILE.test(id))return bcmCompanion.modalError('Start with a letter and use only letters, numbers, spaces, hyphens or underscores.');
      if(create&&Object.keys(profiles).some(key=>key.toLowerCase()===id.toLowerCase()))
        return bcmCompanion.modalError('A profile already uses this name.');
      confirm.disabled=fields.inert=true;
      try{
        const result=!create||capture.checked?await h.captureLayout(pc.id,create):null;
        if(!dialog.open)return;
        if(!owner.isConnected)throw Error('The editor changed. Close this dialog and try again.');
        if(create)h.addDisplay({name:id,inventory:result?.inventory,profile:{
          description:result?'Captured from KDE Plasma':'',outputs:result?.outputs??{},
          audio:result?.audio??{mode:'auto',move_streams:true}}});
        else replace(result);
        dialog.close();
      }catch(error){
        confirm.disabled=fields.inert=false;
        if(dialog.open)bcmCompanion.modalError(error.message);
      }
    }
  }
  const streaming=card(),first=button('Standard',()=>switchType(false)),second=button('Streaming',()=>switchType(true));
  function switchType(value){
    if(!value)for(const preview of streaming.querySelectorAll('details[open]'))preview.open=false;
    h.profileType?.(value);
    standard.hidden=value;streaming.hidden=!value;
    first.setAttribute('aria-pressed',String(!value));second.setAttribute('aria-pressed',String(value));
    if(value)CompanionDisplayLayout.streamingList(streaming,h.profileContext());
  }
  switchType(!!state.streamingTab);
  const section=(name,panel)=>node('details',{class:'card','data-display-info':'',open:!!state.displayPanels?.[panel.id],
    ontoggle:e=>e.target.isConnected&&h.displayPanel?.(panel.id,e.target.open)},node('summary',{},name,' · ',
      node('span',{id:panel.id+'-summary'},displaySummary(panel.id,state))),panel);
  return node('div',{class:'stack'},title('Displays','Edit saved layouts offline. Applying a layout requires KDE and a live PC.'),
    node('div',{class:'subtabs',role:'group','aria-label':'Display profiles'},first,second),standard,streaming,
    section('Connected Displays',connectedDisplays(pc,state,h)),
    section('Game Mode Display',gameModeDisplayPanel(pc,state,h)),
    section('HDMI-CEC',hdmiCecPanel(pc,state,h)),
    card(row(node('h2', {}, live ? 'Live layout inventory' : 'Saved layout inventory'),
      button('Detect displays', h.discover, {disabled:state.connection !== 'Online', symbol:'sync'})),
      inventory.length ? grid(inventory.map(d => node('div', {}, node('h3', {}, d.label || d.name),
        notice([d.name,d.currentMode,d.hdr ? 'HDR' : '', d.orientation,
          d.scale ? globalThis.CompanionDisplayLayout.formatScale(d.scale) : ''].filter(Boolean).join(' · ')))))
        : notice('No display inventory has been saved.')));

  function displayEditor(name, profile, editingNew=false) {
    let devices=editingNew ? pending.inventory??inventory : inventory;
    const names=new Set([...devices.map(d=>d.name),...Object.values(profiles).flatMap(p=>Object.keys(p.outputs))]);
    let displayBaseline=null;
    function changed(){
      if(editingNew||displayBaseline===null)editor.dataset.dirty='1';
      else bcmCompanion.syncDirtyFlag(editor,displayBaseline,collect());
      h.editorChanged?.();
    }
    const description = input(profile.description || '');
    const extraOutput = input('', {maxlength:60, placeholder:'HDMI-A-1'});
    const audio = profile.audio;
    const audioModes = [['keep','Keep current output'],['auto','Automatic'],['display','Follow display audio'],['device','Choose an output']];
    const audioMode = select(audioModes, audio?.mode ?? 'keep');
    const audioOutput = select([], '');
    const [moveLabel, moveStreams] = check('Move active playback', audio?.move_streams !== false);
    const audioStatus = node('output', {class:'small', 'aria-live':'polite'});
    let audioDirty = false;
    let soundTargets = new Map(audio?.target ? [['saved', audio.target]] : []);
    function enableAudioControls() {
      audioOutput.disabled = !['auto','device'].includes(audioMode.value);
      moveStreams.disabled = audioMode.value === 'keep';
    }
    function renderAudioOutputs(inventory) {
      const current = soundTargets.get(audioOutput.value) ?? audio?.target;
      const outputs = inventory?.outputs ?? [];
      soundTargets = new Map(outputs.map(output => [output.id, output.target]));
      const options = [['','No fixed output'], ...outputs.map(output => [output.id,
        output.label + (output.available ? '' : ' (Unavailable)')])];
      let selected = outputs.find(output => equal(output.target,current))?.id;
      if (current && !selected) {
        soundTargets.set('saved', current);
        options.push(['saved', (current.label || current.sink_name || 'Audio output') + ' (Saved)']);
        selected = 'saved';
      }
      audioOutput.replaceChildren(...options.map(([id,label]) => node('option', {value:id}, label)));
      audioOutput.value = selected ?? '';
      enableAudioControls();
    }
    renderAudioOutputs(state.audio?.inventory);
    for (const control of [audioMode, audioOutput, moveStreams]) control.addEventListener('change', () => {
      audioDirty = true;
      enableAudioControls();
    });
    const scanAudio = button('Scan audio outputs', async () => {
      scanAudio.disabled = true;
      try {
        const inventory = await h.audioOutputs(pc);
        renderAudioOutputs(inventory);
        audioStatus.textContent = inventory.message;
      } catch (error) { audioStatus.textContent = error.message; }
      finally { scanAudio.disabled = false; }
    }, {disabled:state.connection !== 'Online', symbol:'sync'});
    function editedAudio() {
      if (!audioDirty) return audio;
      const mode = audioMode.value;
      const target = !audioOutput.disabled && soundTargets.get(audioOutput.value);
      if (mode === 'device' && !target) throw Error('Scan for audio outputs and choose a device.');
      return {mode, move_streams:moveStreams.checked, ...(target ? {target} : {})};
    }
    const outputs = new Map();
    const list = node('div', {class:'stack'});
    const canvas = svg('svg',{class:'layout-stage', viewBox:'0 0 640 320', role:'group', 'aria-label':'Arrange displays'});
    const hint = node('p',{class:'small muted'});
    const [snapLabel, snap] = check('Snap to edges', true);
    const redrawLayout = () => {
      const current = Object.fromEntries([...outputs].map(([key,output]) => [key,output.collect()]).filter(([,value]) => value));
      globalThis.CompanionDisplayLayout.render(canvas,hint,current,devices,(id,x,y) => {
        outputs.get(id).setPosition(x,y);
        changed();
        redrawLayout();
      },() => snap.checked);
    };
    const addOutput = (connector, opt, included) => {
      if (!/^[A-Za-z0-9_-]{1,60}$/.test(connector) || outputs.has(connector)) return;
      const initialState = included ? (opt.enabled ? 'enabled' : 'disabled') : 'unchanged';
      const choices = ['enabled','disabled','unchanged'];
      const selectors = choices.map(value => node('input', {type:'radio', name:'display-'+JSON.stringify([name,connector]),
        value,checked:value===initialState}));
      const selectedState = () => selectors.find(control => control.checked).value;
      const selector = node('div',{class:'display-state','role':'radiogroup','aria-label':connector+' state'},
        selectors.map((control,i) => node('label',{},control,node('span',{},['Enabled','Disabled','Unchanged'][i]))));
      const explanation = node('p',{class:'small muted','aria-live':'polite'});
      const booleanSetting = (key,label) => select([['','Unchanged'],['true','Yes'],['false','No']],
        String(opt[key] ?? ''), {'aria-label':label+' for '+connector});
      const primary = booleanSetting('primary','Primary');
      const hdr = booleanSetting('hdr','HDR');
      const heading = node('h3', {}, connector);
      const liveInfo = devices.find(display => display.name === connector);
      const mirrorSources = [...names].filter(other => other !== connector);
      const mirror = select([['','Unchanged'],[':','None (Independent)'], ...mirrorSources.map(other => [other, other])],
        opt.mirror === '' ? ':' : opt.mirror ?? '',
        {'aria-label':'Replica of for ' + connector, disabled:liveInfo?.replicationSupported === false});
      if (opt.mirror && !mirrorSources.includes(opt.mirror)) {
        mirror.append(node('option', {value:opt.mirror, selected:true}, opt.mirror + ' (unavailable)'));
      }
      const vrrSupported = Boolean(liveInfo?.vrrSupported || opt.vrr);
      const vrr = select([['','Unchanged'],['never','Never'],['automatic','Automatic'],['always','Always']], opt.vrr ?? '',
        {'aria-label':'VRR for ' + connector, disabled:!vrrSupported});
      const detected = new Map((liveInfo?.modes || []).filter(m=>m.value).map(m=>[m.value,m]));
      const options = [['','Unchanged']];
      if(opt.mode&&!detected.has(opt.mode))options.push([opt.mode,opt.mode+' (saved · unavailable)']);
      for(const [value,m] of detected)options.push([value,(m.label||value)+(m.preferred?' ★ preferred':'')+(m.current?' (current)':'')]);
      const mode = select(options,opt.mode||'',{'aria-label':'Resolution and refresh rate for '+connector,disabled:options.length===1});
      const scaleSteps = [0.5, 0.75, 1, 1.25, 1.5, 1.75, 2, 2.5, 3, 4];
      const currentScale = Number(opt.scale);
      const hasScale = Number.isFinite(currentScale) && currentScale > 0;
      if (hasScale && !scaleSteps.includes(currentScale)) scaleSteps.push(currentScale);
      scaleSteps.sort((a,b) => a - b);
      const scale = select([['','Unchanged'], ...scaleSteps.map(v => [String(v), globalThis.CompanionDisplayLayout.formatScale(v)])],
        hasScale ? String(currentScale) : '', {'aria-label':'Scale for ' + connector});
      const orientation = select([['','Unchanged'],'normal','left','right','inverted'], opt.orientation ?? '');
      const [x,y] = (opt.position || ',').split(',');
      const coordinate = (value,label) => input(value, {type:'number', step:'1', placeholder:'Unchanged',
        'aria-label':label+' position for '+connector});
      const posX = coordinate(x,'Horizontal');
      const posY = coordinate(y,'Vertical');
      const setPosition = (x,y) => { posX.value=x; posY.value=y; };
      const mirrorNote = node('p',{class:'small muted',hidden:true});
      const settings = node('div',{class:'stack display-state-settings'},grid(field('Primary',primary),field('HDR',hdr)),
        field('Resolution and refresh rate',mode),
        grid(field('Scale',scale),field('Orientation',orientation)),
        grid(field('Replica of',mirror),field('VRR / Adaptive Sync',vrr)),
        mirrorNote,
        node('details',{},node('summary',{},'Coordinates'),grid(field('Horizontal position (X)',posX),field('Vertical position (Y)',posY))));
      function updateState() {
        const value=selectedState();
        settings.hidden=value!=='enabled';
        const mirrored=value==='enabled'&&Boolean(mirror.value)&&mirror.value!==':';
        heading.textContent=connector+(mirrored?' · Replica of '+mirror.value:'');
        posX.disabled=mirrored;
        posY.disabled=mirrored;
        primary.disabled=mirrored;
        if(mirrored&&primary.value==='true')primary.value='';
        mirrorNote.hidden=!mirrored;
        mirrorNote.textContent=mirrored?`Mirrors ${mirror.value}. Position and primary selection follow the source display.`:'';
        explanation.textContent={enabled:'Enable this display using the settings below.',
          disabled:'Turn off this display when applying the profile.',
          unchanged:'Keep this display in its current state.'}[value];
      }
      updateState();
      list.append(node('div',{class:'item stack display-profile-output'},heading,selector,explanation,settings));
      outputs.set(connector, {setPosition,primary,mirror,selectedState,collect:() => selectedState()!=='unchanged' ? {enabled:selectedState()==='enabled', ...(selectedState()==='enabled' ? {
        ...(primary.value ? {primary:primary.value==='true'} : {}),
        ...(hdr.value ? {hdr:hdr.value==='true'} : {}), ...(mode.value ? {mode:mode.value.trim()} : {}),
        ...(scale.value ? {scale:Number(scale.value)} : {}), ...(orientation.value ? {orientation:orientation.value} : {}),
        ...(mirror.value ? {mirror:mirror.value===':'?'':mirror.value} : {}),
        ...(vrr.value ? {vrr:vrr.value} : {}),
        ...(posX.value || posY.value ? {position:(Number(posX.value)||0)+','+(Number(posY.value)||0)} : {})} : {})} : null});
      for (const control of [...selectors,primary,hdr,mode,scale,orientation,mirror,vrr,posX,posY]) control.addEventListener('input', () => {
        updateState();
        if (control===mirror || selectors.includes(control)) refreshMirrorSources();
        if ((control===primary||selectors.includes(control)) && selectedState()==='enabled' && primary.value==='true') {
          for (const output of outputs.values()) if (output.primary!==primary && output.selectedState()==='enabled' && output.primary.value==='true') output.primary.value='';
        }
        redrawLayout();
      });
    };
    function refreshMirrorSources() {
      for (const {mirror} of outputs.values()) {
        for (const option of [...mirror.options].slice(2)) {
          const source = outputs.get(option.value);
          option.disabled = !source || source.selectedState()!=='enabled' ||
            Boolean(source.mirror.value && source.mirror.value!==':');
          option.textContent = option.value + (option.disabled ? ' (unavailable)' : '');
        }
      }
    }
    function renderOutputs(layout){
      outputs.clear();
      list.replaceChildren();
      for(const connector of names)addOutput(connector,layout[connector]??{},Object.hasOwn(layout,connector));
      refreshMirrorSources();
      redrawLayout();
    }
    renderOutputs(profile.outputs);
    function collect(){
      const edited={outputs:Object.create(null)};
      if(description.value||Object.hasOwn(profile,'description'))edited.description=description.value;
      for(const [key,output] of outputs){
        const opt=output.collect();
        if(opt)edited.outputs[key]=opt;
      }
      const currentAudio=editedAudio();
      if(currentAudio!==undefined)edited.audio=currentAudio;
      return edited;
    }
    let stagedProfile;
    const store = async () => {
      if (saveButton.disabled) return;
      const id = name;
      saveButton.disabled = true;
      saveButton.textContent = 'Saving…';
      try {
        await h.edit(doc => {
          if (editingNew && Object.hasOwn(doc.displays, id)&&!equal(stagedProfile,doc.displays[id])) throw Error('A profile with this name already exists.');
          const editedProfile=collect();
          stagedProfile=doc.displays[id] = editingNew ? editedProfile : mergeDisplayEdit(stagedProfile||profile, editedProfile,
            Object.hasOwn(doc.displays, id) ? doc.displays[id] : undefined);
        });
      } finally {
        saveButton.disabled = false;
        saveButton.textContent = 'Save profile';
      }
    };
    const saveButton = button('Save profile', store, {kind:'primary'});
    const applyButton = button('Apply', event => {
      event.preventDefault();
      event.stopPropagation();
      h.apply(name,pc.id,()=>({
        profile:editor.dataset.dirty?collect():profile,
        draft:!!editor.dataset.dirty||!equal(profile,pc.base?.displays[name])
      }));
    }, {disabled:!canApplyDisplay(pc,state,name,true),'aria-label':'Apply '+name});
    applyButton.dataset.applyProfile=name;
    const captureButton=button('Capture Current Layout',()=>layoutDialog(name,result=>{
      devices=result.inventory;
      for(const d of devices)names.add(d.name);
      renderOutputs(result.outputs);
      changed();
      bcmCompanion.reveal(canvas);
    },editor),{disabled:state.connection!=='Online'});
    captureButton.dataset.captureLayout='';
    const discard=button('Discard Changes',async()=>{
      if(await bcmCompanion.ask(`Discard unsaved changes to “${name}”? The active layout will stay unchanged.`)&&editor.isConnected)
        h.cancelDisplay(editor);
    });
    discard.classList.add('display-discard');
    const editor=node('details', {open:editingNew,'data-editor-key':'display-'+name,
      ...(editingNew?{'data-new-editor':'','data-dirty':'1'}:{})},
      node('summary',{class:'profile-summary'},node('span',{},name,node('small',{class:'display-unsaved'},'Unsaved changes')),applyButton),
      node('div', {class:'stack'},field('Description',description),
        row(!editingNew&&captureButton,discard),
        node('div', {class:'display-workspace'}, node('div',{class:'stack'},canvas,hint,snapLabel),list),
        node('details', {}, node('summary', {}, 'Audio output'),
          grid(field('Audio behavior', audioMode), field('Playback output', audioOutput)),
          row(moveLabel, scanAudio), audioStatus),
        row(field('Add connector', extraOutput), button('Add output', () => {
          addOutput(extraOutput.value.trim(), {enabled:true}, true);
          changed();
          redrawLayout();
        })),
        row(saveButton, !editingNew && pc.scopes.includes('control') && button('Preview saved layout',() => h.displayCheck(name,false)),
          !editingNew && pc.scopes.includes('control') && button('Test saved audio',() => h.displayCheck(name,true)),
          !editingNew &&
          button('Delete', async () => { if (await bcmCompanion.confirmDelete({type:'Display Profile',name})) h.edit(doc => {
            if (!equal(profile, doc.displays[name])) throw Error('The saved profile changed. Review it before deleting.');
            delete doc.displays[name];
          }); }, {kind:'danger'}))));
    bcmCompanion.enhanceSelects(editor);
    if(!editingNew)displayBaseline=bcmCompanion.canonicalSnapshot(collect());
    editor._syncDirty=changed;
    return editor;
  }
}
