function renderCaptureDisplays() {
  const picker = document.getElementById('streaming-display');
  if (!picker) return;
  const displays = state().captureDisplays || [];
  const active = activeStream?.display?.id;
  const selectedDisplay = activeStream ? (active || '') :
    state().session==='game'?'':state().layoutPreference?.display??picker.value;
  picker.replaceChildren(node('option',{value:'',selected:!selectedDisplay},'Automatic (primary display)'),...displays.map(display => node('option',{value:display.id,selected:selectedDisplay===display.id},
      [display.label, display.connector !== display.label && display.connector, display.mode,
       ['left','right'].includes(display.orientation) && 'Portrait',
       display.primary && 'Primary', active===display.id && 'Streaming'].filter(Boolean).join(' · '))));
  qualityField('display-label').hidden=qualityField('virtual').value==='virtual'||displays.length===0||
    (!activeStream&&qualityField('configuration').value!=='current');
}

function streamProfiles(pc=current()){
  return pc?.scopes.includes('configuration')&&pc.draft?.streamingProfiles || state().streamLayouts?.streamingProfiles || {};
}

const TEMP_PROFILE_VALUE = '__temporary__';
const APPLIED_PROFILE_VALUE = '__applied__';
const sessionProfile=id=>id===TEMP_PROFILE_VALUE||id===APPLIED_PROFILE_VALUE;

function profileContext(editingId=''){
  const pc=current(),runtime=state(),setup=route==='streaming';
  const live=setup?activeStream?.liveLayout?.physical||runtime.streamLayouts?.physical:runtime.displays||runtime.streamLayouts?.physical;
  const editable=!!pc?.scopes.includes('configuration')&&!!pc?.draft;
  const liveVirtual=!!(setup&&activeStream?.options?.virtualDisplay&&runtime.session!=='game');
  const fromSession=liveVirtual&&sessionProfile(editingId);
  const stream=activeStream;
  const initialProfile=fromSession?stream.options.streamingSnapshot:undefined;
  let staged;
  async function saveProfile(id,p,previous){
    if(current()?.id!==pc.id||!current().scopes.includes('configuration'))throw Error('Check the selected PC and the Shared settings permission.');
    await edit(config=>{
      config.streamingProfiles??={};
      if(!equal(config.streamingProfiles[id],staged??previous)&&!equal(config.streamingProfiles[id],p))throw Error('This profile changed. Close the editor and review the latest version.');
      if(p)config.streamingProfiles[id]=p;else delete config.streamingProfiles[id];
    },false,setup);
    if(!setup||!p)return;
    staged=p;
    // Join any running refresh before requesting a confirmed PC copy.
    while(inFlight.has(pc.id))await inFlight.get(pc.id);
    if(current()?.id!==pc.id||stream!==activeStream)throw Error('The streaming session changed.');
    const synced=await attempt(()=>synchronize(pc.id,undefined,undefined,false,id),pc.id);
    if(current()?.id!==pc.id||stream!==activeStream)throw Error('The streaming session changed.');
    if(!synced||!equal(current().base?.streamingProfiles?.[id],p))
      throw Error('Profile saved on this device. Check the connection or conflicting changes and retry '+(liveVirtual?'Save & Apply.':'Save.'));
  }
  return {profiles:streamProfiles(),standard:pc.draft?.displays||{},inventory:live||pc.displayInventory||[],
    live:runtime.connection==='Online'&&!!live,
    canSave:editable,
    ...(initialProfile?{initialProfile}:{}),
    size(){
      const pref=runtime.layoutPreference||{},key=pref.virtualSize||'auto';
      const pixels=key==='custom'?[Number(pref.virtualWidth),Number(pref.virtualHeight)]:presetPixels[key]||[1920,1080];
      return {pixels:virtualDisplayDimensions(areaViewport(displayAreaGeometry(),key==='auto'),pixels,pref.orientation||'auto',key==='auto'),
        scale:virtualScale(pref.virtualScale)/100,hz:pref.virtualRefresh||60};
    },
    async save(id,p,previous){
      await saveProfile(id,p,previous);
      if(!setup&&route==='displays'){
        const preview=view.querySelector('[data-stream-preview="'+CSS.escape(id)+'"]');
        if(preview)preview.open=false;
      }
      if(setup&&route==='streaming'&&current()?.id===pc.id){
        runtime.layoutPreference={...runtime.layoutPreference,streamingProfile:id};
        await putSetting('streaming-layout:'+pc.id,runtime.layoutPreference);
        refreshStreamProfiles();
        renderDisplayArea();
        updateStreaming();
        completionNotice()('Streaming profile saved and synchronized with PC.');
      }
    },
    ...(liveVirtual?{
      async liveApply(p,{save,id,previous}){
        if(stream!==activeStream||current()?.id!==pc.id)throw Error('The streaming session changed.');
        if(save){
          await saveProfile(id,p,previous);
          try{
            await applyLiveStreamingLayout({
              physicalMode:'custom',
              streamingProfile:id,
              streamingSnapshot:p,
              temporary:false,
              rethrow:true,
            });
          }catch(error){
            throw Error('Profile saved, but could not apply live: '+message(error));
          }
          return;
        }
        const baseProfileId=fromSession?stream.baseStreamingProfile:(streamProfiles()[id]?id:'');
        await applyLiveStreamingLayout({
          physicalMode:'custom',
          streamingProfile:'',
          streamingSnapshot:p,
          temporary:true,
          baseProfileId,
          rethrow:true,
        });
      },
    }:{})};
}

function pendingLayoutChange(){
  const stream=activeStream;
  const liveVirtual=!!(stream?.options?.virtualDisplay&&state().session!=='game');
  if(!liveVirtual||!qualityField('isolate'))return {liveVirtual,pending:false,valid:true};
  const selMode=qualityField('isolate').value;
  const activeMode=physicalMode(stream.options);
  const profiles=streamProfiles();
  const selId=selMode==='custom'?(qualityField('custom-profile')?.value||''):'';
  const activeId=stream.options.streamingProfile||'';
  let valid=true,pending=false;
  if(selMode==='custom'){
    if(sessionProfile(selId)){
      valid=!!stream.options.streamingSnapshot;
    }else if(selId){
      valid=!!profiles[selId]&&(!current().scopes.includes('configuration')||equal(profiles[selId],current().base?.streamingProfiles?.[selId]));
      pending=selMode!==activeMode||stream.layoutTemporary||selId!==activeId||!equal(profiles[selId],stream.options.streamingSnapshot);
    }else{
      valid=false;
      pending=true;
    }
  }else{
    pending=selMode!==activeMode;
  }
  return {liveVirtual,pending,valid};
}

function updateLayoutAction(){
  const liveBar=qualityField('live-layout-bar');
  const liveBtn=qualityField('apply-layout');
  const liveStatus=qualityField('live-layout-status');
  if(!liveBar||!liveBtn||!liveStatus)return;
  liveBar.hidden=!activeStream;
  if(!activeStream){
    liveBtn.hidden=true;
    liveBtn.disabled=true;
    liveBtn.textContent='Apply Layout';
    delete liveStatus.dataset.tone;
    return;
  }
  const {liveVirtual,pending,valid}=pendingLayoutChange();
  if(!liveVirtual){
    liveBtn.hidden=true;
    liveBtn.disabled=true;
    delete liveStatus.dataset.tone;
    liveStatus.textContent=state().session==='game'
      ?'Live layout switching is unavailable in Game Mode.'
      :'Live layout switching requires an active Virtual Display stream.';
    return;
  }
  const busy=!!activeStream.layoutApplying||!!activeStream.switching;
  liveBtn.hidden=false;
  liveBtn.disabled=busy||!activeStream.ready||!pending||!valid;
  liveBtn.textContent=activeStream.layoutApplying?'Applying…':'Apply Layout';
  if(activeStream.layoutError){
    liveStatus.dataset.tone='error';
    liveStatus.textContent=activeStream.layoutError;
  }else if(activeStream.layoutStatus){
    delete liveStatus.dataset.tone;
    liveStatus.textContent=activeStream.layoutStatus;
  }else{
    delete liveStatus.dataset.tone;
    liveStatus.textContent=pending
      ?'Unapplied layout change. Select Apply Layout to update this session.'
      :activeStream.layoutTemporary
        ?'Temporary layout active. Original desktop restores on exit.'
        :'Applies layout changes without restarting when supported.';
  }
}

async function applyLiveStreamingLayout(override){
  const stream=activeStream;
  if(!stream?.lease||!stream.options?.virtualDisplay||state().session==='game'){
    const msg='Live layout changes require an active Virtual Display stream in KDE Plasma Wayland.';
    streamNotice(msg);
    if(override?.rethrow)throw Error(msg);
    return false;
  }
  if(stream.layoutApplying||stream.switching||!stream.ready){
    if(override?.rethrow)throw Error('Wait for the viewer to be ready and try again.');
    return false;
  }
  const mode=override?.physicalMode??qualityField('isolate').value;
  const rawProfileId=override?.streamingProfile??(mode==='custom'?qualityField('custom-profile').value:'');
  if(sessionProfile(rawProfileId))return false;
  const temporary=mode==='custom'&&override?.temporary===true;
  const profileId=temporary?'':rawProfileId;
  const snapshot=override?.streamingSnapshot??(mode==='custom'?streamProfiles()[profileId]:undefined);
  if(mode==='custom'&&!snapshot){
    const msg='Select a saved streaming profile or edit a temporary layout.';
    streamNotice(msg);
    if(override?.rethrow)throw Error(msg);
    return false;
  }
  stream.layoutApplying=true;
  stream.layoutStatus='Applying layout…';
  stream.layoutError='';
  clearTimeout(stream.timer);
  updateLayoutAction();
  try{
    const result=await request(stream.pc,'streaming-layout',{
      lease:stream.lease,
      inputId:stream.inputId,
      physicalMode:mode,
      streamingProfile:mode==='custom'&&!temporary?profileId:'',
      ...(mode==='custom'?{streamingSnapshot:snapshot}:{}),
      temporary,
    });
    if(stream!==activeStream)return false;
    const activeProfile=result.streamingProfile||'';
    stream.options={
      ...stream.options,
      physicalMode:mode,
      turnOffMonitors:mode==='off',
      streamingProfile:activeProfile,
      ...(mode==='custom'?{streamingSnapshot:snapshot}:{}),
    };
    if(mode!=='custom')delete stream.options.streamingSnapshot;
    stream.exclusive=mode==='off'||mode==='custom';
    stream.layoutTemporary=temporary&&mode==='custom';
    if(temporary&&mode==='custom'){
      stream.baseStreamingProfile=override?.baseProfileId??stream.baseStreamingProfile??'';
    }else{
      stream.baseStreamingProfile=mode==='custom'?activeProfile:'';
    }
    refreshStreamProfiles(true);
    if(!temporary){
      const runtime=state(stream.pc.id);
      runtime.layoutPreference={...runtime.layoutPreference,physicalMode:mode,streamingProfile:activeProfile};
      void putSetting('streaming-layout:'+stream.pc.id,runtime.layoutPreference).catch(()=>{});
    }
    stream.layoutError='';
    stream.layoutStatus=temporary
      ?'Temporary layout applied. Original desktop restores on exit.'
      :result.realign
        ?'Realigning capture with the updated layout…'
        :'Layout applied.';
    if(result.realign){
      await changeStreaming('align');
      if(stream===activeStream)stream.layoutStatus='Layout applied.';
    }else if(stream===activeStream&&stream.ready){
      stream.timer=setTimeout(()=>keepStreaming(stream),8500);
    }
    refreshStreamProfiles();
    renderDisplayArea();
    void loadCaptureDisplays(stream.pc);
    if(qualityField('controls').hidden)streamNotice(temporary?'Temporary layout applied.':'Display layout applied.');
    return true;
  }catch(error){
    if(stream===activeStream){
      stream.layoutStatus='';
      stream.layoutError=message(error);
      if(!override?.rethrow&&qualityField('controls').hidden)streamNotice(message(error));
      if(stream.ready&&!stream.switching)stream.timer=setTimeout(()=>keepStreaming(stream),8500);
    }
    if(override?.rethrow)throw error;
    return false;
  }finally{
    if(stream===activeStream){
      stream.layoutApplying=false;
      refreshStreamProfiles();
      updateLayoutAction();
    }
  }
}

function refreshStreamProfiles(restoreApplied=false){
  const picker=qualityField('custom-profile');
  if(!picker)return;
  const profiles=streamProfiles();
  const liveVirtual=!!(activeStream?.options?.virtualDisplay&&state().session!=='game');
  const applied=activeStream?.options?.streamingProfile;
  const snapshot=activeStream?.options?.streamingSnapshot;
  const changed=liveVirtual&&applied&&snapshot&&!equal(snapshot,profiles[applied]);
  // Rebuild options before selecting a newly created ID or the temporary entry.
  let id=state().layoutPreference?.streamingProfile||'';
  if(activeStream){
    id=picker.value;
    if(restoreApplied){
      qualityField('isolate').value=physicalMode(activeStream.options);
      id=activeStream.layoutTemporary?TEMP_PROFILE_VALUE:changed?APPLIED_PROFILE_VALUE:(applied||'');
    }
  }
  const custom=qualityField('isolate').value==='custom'&&!qualityField('physical-mode').hidden;
  const supported=!!state().streamLayouts?.streamingProfiles;
  const liveBlocked=!!activeStream&&!liveVirtual;
  qualityField('isolate').querySelector('[value=custom]').disabled=!supported;
  qualityField('custom').hidden=!custom;
  const choices=Object.entries(profiles).map(([k,p])=>[k,p.name]);
  if(changed)choices.unshift([APPLIED_PROFILE_VALUE,snapshot.name+' (applied version)']);
  else if(id===APPLIED_PROFILE_VALUE)id=applied||'';
  const hasTemp=!!(liveVirtual&&activeStream.layoutTemporary&&snapshot);
  if(hasTemp){
    const baseName=activeStream.baseStreamingProfile&&profiles[activeStream.baseStreamingProfile]?.name;
    choices.unshift([TEMP_PROFILE_VALUE,baseName?'Temporary layout (based on '+baseName+')':'Temporary layout']);
  }
  if(id&&!sessionProfile(id)&&!profiles[id])choices.unshift([id,'Selected profile unavailable']);
  const signature=JSON.stringify(choices);
  if(picker.dataset.list!==signature){
    picker.replaceChildren(new Option(choices.length?'Select a profile':'No streaming profiles',''),
      ...choices.map(([k,label])=>new Option(label,k)));
    picker.dataset.list=signature;
  }
  picker.value=choices.some(([k])=>k===id)?id:'';
  picker.disabled=qualityField('isolate').disabled=liveBlocked;
  const editable=current()?.scopes.includes('configuration')&&!!current()?.draft;
  const fromSession=sessionProfile(picker.value);
  qualityField('create').disabled=!supported||liveBlocked||(!liveVirtual&&!editable);
  qualityField('edit').disabled=!supported||liveBlocked||(!liveVirtual&&!editable)||(!profiles[picker.value]&&!fromSession);
  const pending=editable&&!fromSession&&profiles[picker.value]&&!equal(profiles[picker.value],current().base?.streamingProfiles?.[picker.value]);
  const warning=qualityField('custom-warning');
  warning.textContent=custom?(!supported?'Custom layouts require a compatible Manager.':
    (!profiles[picker.value]&&!fromSession)?'Select a saved streaming profile.':
    (!liveVirtual&&pending)?'Open Edit and save this profile to the PC before starting.':
    (liveVirtual&&pending)?'Unsynced changes: open Edit and choose Save & Apply or Apply temporarily.':''):'';
  warning.hidden=!warning.textContent;
  picker.setCustomValidity(warning.textContent);
  updateLayoutAction();
}

function previewLayout(size){
  const panel=qualityField('layout-preview'),mode=qualityField('isolate').value;
  qualityField('physical-description').textContent={
    keep:'Leave physical monitors exactly as they are now, including any that are off.',
    off:'Disable physical monitors while streaming to the virtual display.',
    custom:'Apply the selected monitor settings and virtual display placement.'
  }[mode];
  const live=activeStream?.liveLayout;
  const inventory=live?.physical||state().streamLayouts?.physical||[];
  const selId=qualityField('custom-profile').value;
  const p=mode==='off'?{virtualPrimary:true,outputs:Object.fromEntries(inventory.map(d=>[d.name,{enabled:false}])),
    identities:Object.fromEntries(inventory.map(d=>[d.name,d.monitorKey]))}:mode==='custom'?(sessionProfile(selId)?activeStream?.options.streamingSnapshot:streamProfiles()[selId]):null;
  panel.hidden=qualityField('physical-mode').hidden||(mode==='custom'?!p:!inventory.length);
  if(panel.hidden)return;
  const count=inventory.filter(d=>(p?.outputs[d.name]||d).enabled).length;
  const active=activeStream?.options;
  const currentLayout=active?.virtualDisplay&&physicalMode(active)===mode&&
    (!activeStream.virtualSize||equal(size.pixels,activeStream.virtualSize))&&
    size.scale===virtualScale(active.virtualScale)/100&&size.hz===active.virtualRefresh&&
    (mode!=='custom'||sessionProfile(selId)||selId===active.streamingProfile&&equal(p,active.streamingSnapshot)&&!activeStream.layoutTemporary);
  qualityField('layout-summary').textContent=(currentLayout?(activeStream.layoutTemporary?'Temporary · ':'Active · '):'Preview · ')+
    count+' physical + 1 virtual · '+((p?.virtualPrimary??live?.primary)?'Virtual':'Physical')+' primary';
  if(!panel.open)return;
  if(panel.inventory===inventory&&panel.profile===p&&equal(panel.size,size))return;
  Object.assign(panel,{inventory,profile:p,size});
  const layout=CompanionDisplayLayout.project(p,inventory,size,true,mode==='keep'?live:null);
  const map=qualityField('layout-svg'),info=qualityField('layout-info');
  CompanionDisplayLayout.render(map,info,layout.outputs,layout.inventory,null);
  qualityField('layout-detail').textContent=[layout.note,layout.issue].filter(Boolean).join(' · ');
}

function showDisplayConfiguration() {
  const selector = document.getElementById('streaming-configuration');
  if (!selector) return;
  const preference = state().layoutPreference || {configuration:'current',profile:''};
  const layouts = state().streamLayouts;
  const game = state().session === 'game';
  const recovering = !!recoveryMessages[state().displayRecovery];
  const profiles = recovering ? [] : layouts?.profiles || [];
  const profile = document.getElementById('streaming-profile');
  selector.value = game || (preference.configuration === 'profile' && !profiles.length && layouts) ? 'adaptive' : preference.configuration;
  selector.disabled = game;
  selector.querySelector('option[value=current]').hidden = game;
  const profileOption = selector.querySelector('option[value=profile]');
  profileOption.hidden = game;
  profileOption.disabled = game || !profiles.length;
  const names=JSON.stringify(profiles);
  if(profile.dataset.list!==names){
    profile.replaceChildren(new Option('Select a profile',''),...profiles.map(name=>new Option(name,name)));
    profile.dataset.list=names;
  }
  profile.value=profiles.includes(preference.profile)?preference.profile:'';
  document.getElementById('streaming-profile-label').hidden = selector.value !== 'profile';
  const virtual = document.getElementById('streaming-virtual');
  const compatible = !game && selector.value !== 'profile';
  virtual.value=compatible&&preference.virtualDisplay?'virtual':'physical';
  virtual.querySelector('option[value=virtual]').disabled=!compatible||!layouts?.virtual||recovering;
  virtual.disabled=game||!!activeStream;
  qualityField('virtual-options').hidden=virtual.value!=='virtual';
  qualityField('virtual-details').hidden=virtual.value!=='virtual';
  qualityField('config-label').hidden=virtual.value==='virtual';
  if(!activeStream){
    qualityField('virtual-size').value=preference.virtualSize||'auto';
    for(const axis of ['width','height']){
      const input=qualityField('virtual-'+axis);
      if(input!==document.activeElement)input.value=preference[axis==='width'?'virtualWidth':'virtualHeight']||
        state().qualityPreference?.[axis]||(axis==='width'?1920:1080);
    }
    qualityField('orientation').value=preference.orientation||'auto';
    qualityField('isolate').value=physicalMode(preference);
    qualityField('virtual-refresh').value=String(preference.virtualRefresh||60);
    qualityField('virtual-scale').value=String(virtualScale(preference.virtualScale));
  }
  qualityField('physical-mode').hidden=virtual.value!=='virtual';
  if(qualityField('layout-group'))qualityField('layout-group').hidden=virtual.value!=='virtual';
  refreshStreamProfiles();
  qualityField('virtual-custom').hidden=qualityField('virtual-size').value!=='custom';
  renderDisplayArea();
  renderCaptureDisplays();
  document.getElementById('streaming-virtual-note').textContent = game ?
    'Virtual Display is available only in KDE Plasma Wayland Desktop Mode.' :
    !compatible ? 'Choose Adaptive Streaming or Current Configuration to use Virtual Display.' :
    recovering ? 'Finish display recovery before using Virtual Display.' :
    !layouts?.virtual ? 'Requires KDE Plasma Wayland with managed Sunshine and Automatic or KWin capture.' :
    '';
  document.getElementById('streaming-layout-note').textContent = virtual.value==='virtual' ? '' : game ? 'Game Mode keeps the current physical layout. Stream resolution and FPS are separate.' :
    selector.value === 'adaptive' && (recovering || (layouts && !layouts.adaptive))
    ? 'Temporary display changes are unavailable. Adaptive Streaming will use the current layout.'
    : selector.value==='adaptive' ? 'At startup, KDE may change the primary display mode and scale and turn off other outputs until streaming ends.'
    : selector.value==='current' ? 'Keeps the PC layout and refresh rate. Stream resolution and FPS are separate.' : '';
}

function virtualScale(value){
  return Number.isInteger(value)&&value>=50&&value<=300&&value%5===0?value:100;
}
function saveVirtualScale(pc,scale){
  const runtime=state(pc.id);
  if(runtime.layoutPreference?.virtualScale===scale)return;
  runtime.layoutPreference={...runtime.layoutPreference,virtualScale:scale};
  void putSetting('streaming-layout:'+pc.id,runtime.layoutPreference).catch(()=>streamNotice('Unable to save the virtual display scale.'));
}
function selectVirtualScale(value){
  const scale=Math.min(300,Math.max(50,5*Math.round(value/5)));
  qualityField('virtual-scale').value=String(scale);
  if(!activeStream&&current())saveVirtualScale(current(),scale);
  renderDisplayArea();
}

function saveAppliedDisplay(stream){
  const runtime=state(stream.pc.id),options=stream.options;
  if(stream.mode!=='desktop')return;
  const fields=options.virtualDisplay?{
    virtualSize:options.automaticResolution?'auto':presetPixels[options.virtualResolution]?options.virtualResolution:'custom',
    orientation:options.orientation,virtualRefresh:options.virtualRefresh,virtualScale:options.virtualScale,
  }:{display:qualityField('display').value};
  if(fields.virtualSize==='custom')[fields.virtualWidth,fields.virtualHeight]=options.virtualResolution.split('x');
  runtime.layoutPreference={...runtime.layoutPreference,...fields};
  void putSetting('streaming-layout:'+stream.pc.id,runtime.layoutPreference).catch(()=>streamNotice('Could not save the display settings.',true));
}

function selectDisplayConfiguration() {
  const pc = current();
  if (!pc) return;
  if (activeStream) {
    if(qualityField('isolate').value==='keep'&&activeStream.options?.virtualDisplay)void loadCaptureDisplays(pc);
    activeStream.layoutStatus = '';
    activeStream.layoutError = '';
    showDisplayConfiguration();
    updateStreaming();
    return;
  }
  const configuration = document.getElementById('streaming-configuration').value;
  const profile = document.getElementById('streaming-profile').value;
  if(state().session==='game')return;
  const virtual = document.getElementById('streaming-virtual');
  const virtualDisplay = virtual.disabled ? !!state().layoutPreference?.virtualDisplay : virtual.value==='virtual';
  state().layoutPreference = {...state().layoutPreference,configuration,profile,virtualDisplay,
    virtualSize:qualityField('virtual-size').value,virtualWidth:qualityField('virtual-width').value,
    virtualHeight:qualityField('virtual-height').value,orientation:qualityField('orientation').value,
    physicalMode:qualityField('isolate').value,streamingProfile:qualityField('custom-profile').value,virtualRefresh:Number(qualityField('virtual-refresh').value)};
  void putSetting('streaming-layout:'+pc.id,state().layoutPreference).catch(() => {});
  showDisplayConfiguration();
  updateStreaming();
}
