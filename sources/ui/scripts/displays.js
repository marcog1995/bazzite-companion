
function screenChoices(){let keys=Object.keys(screens.profiles);$('screenNew').disabled=keys.length>=10;$('screenSelect').innerHTML=keys.length?keys.map(k=>`<option value="${esc(k)}">${esc(k)}</option>`).join(''):'<option value="">No profiles yet</option>';if(!Object.hasOwn(screens.profiles,curScreen))curScreen=keys[0]||'';$('screenSelect').value=curScreen||''}
function currentDisplay(id){return detectedDisplays.find(d=>d.name===id)}
function canonicalScreenMode(id,setting){
 const raw=String(setting||''); if(!raw)return '';
 const modes=currentDisplay(id)?.modes||[];
 if(/^\d+$/.test(raw))return raw; // Offline or disconnected output: do not guess a display mode.
 if(modes.some(m=>m.value===raw))return raw;
 const original=/^(\d+x\d+)@([0-9.]+)$/.exec(raw);
 if(original){let found=modes.find(m=>m.resolution===original[1] && Math.abs(Number(m.refresh)-Number(original[2]))<0.01);
   if(found)return found.value;
   if(Number(original[2])===Math.trunc(Number(original[2])))return `${original[1]}@${Math.trunc(Number(original[2]))}`;
 }
 return raw;
}
function screenOptions(id,setting){let d=currentDisplay(id);let modes=d?.modes||[];let selected=canonicalScreenMode(id,setting);
 if(selected&&!modes.some(x=>x.value===selected))modes=[{value:selected,label:/^\d+$/.test(selected)?'Outdated display mode ID '+selected+' — choose resolution and refresh rate':selected,preferred:false,current:false},...modes];
 return `<option value="">Unchanged</option>`+modes.map(m=>`<option value="${esc(m.value)}" ${m.value===selected?'selected':''}>${esc(m.label||m.value)}${m.preferred?' ★ preferred':''}${m.current?' (current)':''}</option>`).join('');}
function scaleOptions(selected){
 const current=Number(selected);
 const scales=[0.5,0.75,1,1.25,1.5,1.75,2,2.5,3,4];
 if(Number.isFinite(current)&&current>0&&!scales.includes(current))scales.push(current);
 return '<option value="">Unchanged</option>'+scales.sort((a,b)=>a-b).map(value=>
  `<option value="${value}" ${value===current?'selected':''}>${window.CompanionDisplayLayout.formatScale(value)}</option>`).join('');
}
function displayBooleanOptions(value){
 return '<option value="">Unchanged</option>'+[[true,'Yes'],[false,'No']].map(([option,label])=>
  `<option value="${option}" ${value===option?'selected':''}>${label}</option>`).join('');
}
const disabledDisplayDrafts=new WeakMap();
function sameAudioTarget(a,b){if(!a||!b)return false;if(a.sink_name&&b.sink_name&&a.sink_name===b.sink_name&&(a.port_name||'')===(b.port_name||''))return true;if(a.card_name&&b.card_name&&a.card_name===b.card_name&&a.port_name&&a.port_name===b.port_name)return true;return false}
function renderAudioControls(p){
 const modeEl=$('screenAudioMode'),devEl=$('screenAudioDevice'),moveEl=$('screenAudioMoveStreams'),chip=$('screenAudioStatusChip'),summary=$('screenAudioSummary');
 if(!modeEl)return;
 audioOptionTargets=new Map();
 for(const id of ['screenAudioMode','screenAudioDevice','screenAudioCapture','screenAudioTest','screenAudioMoveStreams'])$(id).disabled=!p;
 if(!p){devEl.innerHTML='<option value="">No profile selected</option>';chip.textContent='—';summary.textContent='Create or capture a display profile to configure its automatic audio output.';return;}
 const hasCfg=Boolean(p.audio&&typeof p.audio==='object');
 const mode=hasCfg?(p.audio.mode||'auto'):'keep';
 const moveStreams=hasCfg?(p.audio.move_streams!==false):true;
 const savedTarget=hasCfg?(p.audio.target||null):null;
 modeEl.value=mode;moveEl.checked=moveStreams;
 const opts=[];
 opts.push({key:'',label:mode==='auto'?'Auto-detect enabled display HDMI/DP audio':mode==='display'?'Auto-detect enabled display HDMI/DP audio':'No target audio device selected',target:null});
 let matchedLiveKey='';
 const liveOutputs=detectedAudio?.outputs||[];
 for(const item of liveOutputs){
  const tags=[];
  if(item.active)tags.push('Active');
  if(!item.available)tags.push('unplugged');
  if(item.target?.display_output)tags.push(item.target.display_output);
  const label=item.label+(tags.length?' ['+tags.join(', ')+']':'');
  opts.push({key:item.id,label,target:item.target});
  audioOptionTargets.set(item.id,item.target);
  if(savedTarget&&!matchedLiveKey&&sameAudioTarget(savedTarget,item.target))matchedLiveKey=item.id;
 }
 if(savedTarget&&!matchedLiveKey){
  const offlineLabel=(savedTarget.label||savedTarget.sink_name||'Saved output')+' (Saved · currently offline)';
  opts.splice(1,0,{key:'__saved__',label:offlineLabel,target:savedTarget});
  audioOptionTargets.set('__saved__',savedTarget);
  matchedLiveKey='__saved__';
 }
 devEl.innerHTML=opts.map(o=>`<option value="${esc(o.key)}">${esc(o.label)}</option>`).join('');
 devEl.value=matchedLiveKey||'';
 devEl.disabled=(mode==='keep'||mode==='display');
 moveEl.disabled=(mode==='keep');
 $('screenAudioTest').disabled=(mode==='keep');
 const chipLabels={auto:'Automatic',display:'Display Audio',device:'Fixed Device',keep:hasCfg?'Keep Current':'Not Configured'};
 chip.textContent=chipLabels[mode]||mode;
 if(mode==='keep'){
  summary.textContent=hasCfg?'Audio output will stay unchanged when applying this display profile.':'No audio rule configured yet (keeps current audio). Click "Capture current audio" or switch behavior to Automatic.';
 }else if(mode==='display'){
  summary.textContent='Automatically resolves and switches to the HDMI/DP audio output of the enabled primary display using EDID & PipeWire hardware matching.';
 }else if(savedTarget){
  const tLabel=savedTarget.label||savedTarget.sink_name||'captured output';
  summary.textContent=(mode==='auto'?'Automatic target: ':'Strict target: ')+tLabel+(matchedLiveKey==='__saved__'?' (currently offline — will wait on hotplug'+(mode==='auto'?' or fall back to display audio)':'') : ' (matched on this PC)')+'.';
 }else{
  summary.textContent=mode==='auto'?'No fixed device saved — will automatically follow the enabled display HDMI/DP audio, or click "Capture current audio" to save the current device.':'Choose a target audio output or click "Capture current audio".';
 }
}
function readScreen(){if(!screens||!screens.profiles[curScreen])return;const profile=screens.profiles[curScreen];
 if($('screenDescription').value||Object.hasOwn(profile,'description'))profile.description=$('screenDescription').value;
 const modeEl=$('screenAudioMode'),devEl=$('screenAudioDevice'),moveEl=$('screenAudioMoveStreams');
 if(modeEl){
  const mode=modeEl.value||'auto';
  const prevAudio=screens.profiles[curScreen].audio;
  if(mode==='keep'&&!prevAudio){delete screens.profiles[curScreen].audio;}
  else{
   const cfg={mode,move_streams:Boolean(moveEl.checked)};
   if(mode==='auto'||mode==='device'){
    const chosen=audioOptionTargets.get(devEl.value);
    if(chosen)cfg.target=JSON.parse(JSON.stringify(chosen));
   }
   screens.profiles[curScreen].audio=cfg;
  }
 }
 const outputs=screens.profiles[curScreen].outputs;
 $('screenOutputs').querySelectorAll('[data-output]').forEach(row=>{
  const id=row.dataset.output;
  const field=name=>row.querySelector(`[data-f="${name}"]`);
  const value=name=>field(name).value;
  if(!field('enabled').checked){
   if(Object.keys(outputs[id]).some(key=>key!=='enabled')){
    const disabled=disabledDisplayDrafts.get(outputs)||new Map();
    disabled.set(id,outputs[id]);
    disabledDisplayDrafts.set(outputs,disabled);
   }
   outputs[id]={enabled:false};
   return;
  }
  const output={enabled:true};
  if(value('mode'))output.mode=canonicalScreenMode(id,value('mode').trim());
  if(value('scale'))output.scale=Number(value('scale'));
  if(value('orientation'))output.orientation=value('orientation');
  if(value('posX')!==''||value('posY')!=='')output.position=`${Number(value('posX'))||0},${Number(value('posY'))||0}`;
  if(value('hdr'))output.hdr=value('hdr')==='true';
  if(value('primary'))output.primary=value('primary')==='true';
  if(value('mirror'))output.mirror=value('mirror')===':'?'':value('mirror');
  if(output.mirror&&output.primary)delete output.primary;
  if(value('vrr'))output.vrr=value('vrr');
  if(output.primary){
   for(const [other,settings] of Object.entries(outputs)){
    if(other!==id&&settings.primary)delete settings.primary;
   }
  }
  outputs[id]=output;
 });
}

let selectedOutputId='';
function monitorIdsForProfile(p){
 const ids=[];
 for(const key of Object.keys(p?.outputs||{}))if(!ids.includes(key))ids.push(key);
 for(const display of detectedDisplays)if(!ids.includes(display.name))ids.push(display.name);
 return ids;
}
function monitorStateLabel(id,p){
 const output=p?.outputs?.[id];
 if(!output)return 'Not in profile';
 if(!output.enabled)return 'Disabled';
 if(output.mirror)return 'Replica of '+output.mirror;
 if(output.primary)return 'Primary';
 return 'Enabled';
}
function renderMonitorSelector(p){
 const bar=$('displayMonitorBar');
 if(!bar)return;
 const ids=p?monitorIdsForProfile(p):[];
 if(!ids.length){
  bar.replaceChildren();
  return;
 }
 bar.replaceChildren(...ids.map(id=>{
  const button=document.createElement('button');
  button.type='button';
  button.className='monitor-pill'+(p.outputs[id]&&!p.outputs[id].enabled?' disabled-monitor':'');
  button.id='monitor-pill-'+id;
  button.dataset.monitorSelect=id;
  button.tabIndex=id===selectedOutputId?0:-1;
  button.setAttribute('role','tab');
  button.setAttribute('aria-selected',String(id===selectedOutputId));
  button.setAttribute('aria-controls','screenOutputs');
  const name=document.createElement('span');
  name.className='monitor-name';
  name.textContent=id;
  const state=document.createElement('span');
  state.className='monitor-state';
  const output=p.outputs[id];
  state.textContent=monitorStateLabel(id,p)+(output&&output.mode?' · '+String(output.mode).split('@')[0]:'');
  button.append(name,state);
  button.onclick=()=>selectMonitor(id);
  return button;
 }));
 bcmCompanion.sectionChanged(bar);
}
function highlightPreviewSelection(){
 const svg=$('displayLayoutSvg');
 if(!svg)return;
 svg.querySelectorAll('[data-layout-output]').forEach(group=>{
  group.classList.toggle('selected',group.dataset.layoutOutput===selectedOutputId);
 });
}
function selectMonitor(id){
 if(!screens?.profiles?.[curScreen])return;
 if(id===selectedOutputId){
  highlightPreviewSelection();
  return;
 }
 readScreen();
 selectedOutputId=id;
 const p=screens.profiles[curScreen];
 renderMonitorSelector(p);
 renderSelectedOutput(p);
 highlightPreviewSelection();
}
function selectedOutputHTML(k,v,p){
 const d=currentDisplay(k);
 const enabled=v.enabled;
 if(!enabled)v=disabledDisplayDrafts.get(p.outputs)?.get(k)||v;
 const pos=(v.position||',').split(',');
 const orientation=v.orientation||'';
 const mirrorSources=monitorIdsForProfile(p).filter(id=>id!==k&&p?.outputs?.[id]?.enabled===true&&!p?.outputs?.[id]?.mirror);
 const mirrorVal=v.mirror??'';
 const mirrorSupported=d?.replicationSupported!==false;
 const isMirror=Boolean(mirrorVal);
 const vrrSupported=Boolean(d?.vrrSupported||v.vrr);
 const vrrVal=v.vrr??'';
 const mirrorOptions=`<option value="">Unchanged</option><option value=":" ${v.mirror===''?'selected':''}>None (Independent)</option>`+mirrorSources.map(id=>`<option value="${esc(id)}" ${id===mirrorVal?'selected':''}>${esc(id)}</option>`).join('')+(mirrorVal&&!mirrorSources.includes(mirrorVal)?`<option value="${esc(mirrorVal)}" selected>${esc(mirrorVal)} (unavailable)</option>`:'');
 const vrrOptions=`<option value="">Unchanged</option>`+[['never','Never'],['automatic','Automatic'],['always','Always']].map(([val,label])=>`<option value="${val}" ${val===vrrVal?'selected':''}>${label}</option>`).join('');
 return `<div class="display-detail" data-output="${esc(k)}"><div class="topline"><strong>${esc(k)} ${d?'· connected':'· not currently detected'}${isMirror?' · Replica of '+esc(mirrorVal):''}</strong><button class="btn tiny ghost" data-del-output="${esc(k)}">Remove</button></div>
 <label class="check"><input data-f="enabled" type="checkbox" ${enabled?'checked':''}> Enabled</label>
 <div class="displayitem" ${enabled?'':'hidden'}>
 <div class="field"><label for="display-primary">Primary</label><select id="display-primary" data-f="primary" ${isMirror?'disabled':''}>${displayBooleanOptions(v.primary)}</select></div>
 <div class="field"><label for="display-hdr">HDR</label><select id="display-hdr" data-f="hdr">${displayBooleanOptions(v.hdr)}</select></div>
 <div class="field"><label for="display-orientation">Rotation</label><select id="display-orientation" data-f="orientation"><option value="">Unchanged</option>${['normal','left','right','inverted'].map(x=>`<option ${x===orientation?'selected':''} value="${x}">${x}</option>`).join('')}</select></div>
 <div class="field wide"><label for="display-mode">Resolution and refresh rate</label><select id="display-mode" data-f="mode">${screenOptions(k,v.mode)}</select></div>
 <div class="field"><label for="display-scale">Scale</label><select id="display-scale" data-f="scale">${scaleOptions(v.scale)}</select></div>
 <div class="field"><label for="display-mirror">Replica of</label><select id="display-mirror" data-f="mirror" ${mirrorSupported?'':'disabled'}>${mirrorOptions}</select></div>
 <div class="field"><label for="display-vrr">VRR / Adaptive Sync</label><select id="display-vrr" data-f="vrr" ${vrrSupported?'':'disabled title="Not reported as supported by this display"'}>${vrrOptions}</select></div>
 <div class="field"><label for="display-posX">Horizontal position</label><input id="display-posX" data-f="posX" type="number" step="1" value="${esc(pos[0])}" placeholder="Unchanged" ${isMirror?'disabled title="Position is managed by the replicated source display"':''}></div>
 <div class="field"><label for="display-posY">Vertical position</label><input id="display-posY" data-f="posY" type="number" step="1" value="${esc(pos[1])}" placeholder="Unchanged" ${isMirror?'disabled title="Position is managed by the replicated source display"':''}></div>
 </div></div>`;
}
function addOutputToProfile(name){
 readScreen();
 const p=screens?.profiles?.[curScreen];
 if(!p)throw Error('Select a display profile first.');
 if(!name)throw Error('Refresh detected displays from KDE first.');
 if(p.outputs[name])throw Error('That display is already in the profile.');
 let d=currentDisplay(name);
 if(!d)throw Error('That display is no longer detected. Refresh detected displays.');
 p.outputs[name]={enabled:true};
 selectedOutputId=name;
 syncScreenDraftState();
 displayScreen();
 revealContext($('screenOutputs'),{initial:true});
}
function renderSelectedOutput(p){
 const container=$('screenOutputs');
 if(!p){
  container.innerHTML='<div class="empty">No profiles created. Choose <strong>New Profile</strong> to capture or configure a layout.</div>';
  return;
 }
 if(!selectedOutputId){
  container.innerHTML='<div class="empty">This profile has no displays. Select a detected display in the preview list or add one below.</div>';
  return;
 }
 if(!p.outputs[selectedOutputId]){
  const display=currentDisplay(selectedOutputId);
  container.innerHTML=`<div class="display-detail" data-detected-only="${esc(selectedOutputId)}"><div class="topline"><strong>${esc(selectedOutputId)}</strong><span class="chip">Not in this profile</span></div><p class="mini-note">${display?esc((display.currentMode||'No active mode')+' · '+(display.enabled?'enabled in KDE':'disabled in KDE')):'This saved display is not currently detected.'}</p><div class="controls"><button class="btn" type="button" data-add-selected-output="${esc(selectedOutputId)}">Add to profile</button></div></div>`;
  container.querySelector('[data-add-selected-output]')?.addEventListener('click',()=>run(()=>addOutputToProfile(selectedOutputId)));
  return;
 }
 container.innerHTML=selectedOutputHTML(selectedOutputId,p.outputs[selectedOutputId],p);
 container.querySelectorAll('[data-del-output]').forEach(b=>b.onclick=()=>{
  readScreen();
  delete screens.profiles[curScreen].outputs[b.dataset.delOutput];
  disabledDisplayDrafts.get(screens.profiles[curScreen].outputs)?.delete(b.dataset.delOutput);
  syncScreenDraftState();
  const ids=monitorIdsForProfile(screens.profiles[curScreen]);
  selectedOutputId=ids[0]||'';
  displayScreen();
 });
 container.querySelectorAll('[data-output] input,[data-output] select').forEach(el=>el.addEventListener('input',()=>{
  readScreen();
  syncScreenDraftState();
  renderMonitorSelector(screens.profiles[curScreen]);
  if(el.dataset.f==='scale'||el.dataset.f==='mode'||el.dataset.f==='orientation'||el.dataset.f==='posX'||el.dataset.f==='posY')layoutPreview();
 }));
 container.querySelectorAll('[data-output] input,[data-output] select').forEach(el=>el.addEventListener('change',()=>{
  readScreen();
  syncScreenDraftState();
  renderMonitorSelector(screens.profiles[curScreen]);
  if(el.dataset.f==='mirror'||el.dataset.f==='enabled')renderSelectedOutput(screens.profiles[curScreen]);
  layoutPreview();
 }));
}
function discardScreenDraft(){
 if(!screenBaseline)return;
 ++screensLoadEpoch;
 screens=structuredClone(screenBaseline);
 if(!Object.hasOwn(screens.profiles,curScreen))curScreen=Object.keys(screens.profiles)[0]||'';
 selectedOutputId='';
 syncScreenDraftState();
}
$('screenDiscard').onclick=()=>run(async()=>{
 if(changedSections.has('screens')&&await bcmCompanion.ask('Discard unsaved display profile changes?')){
  discardScreenDraft();
  displayScreen();
 }
});
function canonicalScreenData(doc){
 return JSON.stringify(doc,(_,value)=>value&&typeof value==='object'&&!Array.isArray(value)
  ?Object.fromEntries(Object.keys(value).sort().map(key=>[key,value[key]])):value);
}
function syncScreenDraftState(){
 if(!screens||!screenBaseline)return;
 const dirty=canonicalScreenData(screens)!==canonicalScreenData(screenBaseline);
 $('screenDiscard').disabled=!dirty;
 if(dirty){changedSections.add('screens');changedSections.add('screens-profiles');}
 else{changedSections.delete('screens');changedSections.delete('screens-profiles');}
}
let screensLoadEpoch=0,layoutRetryFrame=0;
function displayPreviewDebug(event,info){
 try{
  if(typeof console!=='undefined'&&typeof console.debug==='function'){
   console.debug('[displays-preview]',event,info);
  }
 }catch(_){}
}
function showStreamProfiles(){
 if(!screenBaseline||!screens||$('streamProfiles').hidden)return;
 const baseline=screenBaseline;
 CompanionDisplayLayout.streamingList($('streamProfiles'),{
  profiles:baseline.streamingProfiles||{},standard:screens.profiles,inventory:detectedDisplays,live:!!detectedDisplays.length,
  async save(id,p){
   const next={...baseline.streamingProfiles};
   if(p)next[id]=p;else delete next[id];
   const r=await api('/api/screens/save',{doc:{...baseline,streamingProfiles:next},baseline});
   screenBaseline=r.doc;
   screens.streamingProfiles=structuredClone(r.doc.streamingProfiles);
   syncScreenDraftState();
   const preview=$('streamProfiles').querySelector('[data-stream-preview="'+CSS.escape(id)+'"]');
   if(preview)preview.open=false;
   detailsState.delete('stream-preview:'+id);
   showStreamProfiles();completed(r.message);
  }
 });
}
function setProfileVisibility(stream){
 $('standardProfiles').hidden=stream;
 $('streamProfiles').hidden=!stream;
 $('standardType').setAttribute('aria-pressed',String(!stream));
 $('streamType').setAttribute('aria-pressed',String(stream));
}
function switchProfileType(stream){
 if(stream&&screens&&!$('standardProfiles').hidden)readScreen();
 setProfileVisibility(stream);
 if(stream)showStreamProfiles();else if(screens)displayScreen();
}
$('streamType').onclick=()=>switchProfileType(true);
$('standardType').onclick=()=>switchProfileType(false);
function screenEditorIdle(){
 if($('screenProfileDialog').open||document.querySelector(".sp-dialog[open]"))return false;
 return (currentTab==='screens'||currentTab==='screens-profiles')&&
  !changedSections.has('screens')&&!changedSections.has('screens-profiles')&&
  !document.activeElement?.closest('#screens-profiles input,#screens-profiles select,#screens-profiles textarea');
}
function setLayoutPreviewFallback(message){
 const svg=$('displayLayoutSvg'),fallback=$('displayLayoutFallback');
 const hasMessage=Boolean(message);
 if(fallback){
  fallback.hidden=!hasMessage;
  fallback.textContent=message||'';
 }
 if(svg)svg.hidden=hasMessage;
}
function layoutPreview(allowRetry=true){
 if(layoutRetryFrame){cancelAnimationFrame(layoutRetryFrame);layoutRetryFrame=0;}
 const svg=$('displayLayoutSvg'),details=$('displayLayoutDetails');
 if(!svg||!details)return;
 const renderer=window.CompanionDisplayLayout?.render;
 if(typeof renderer!=='function'){
  displayPreviewDebug('missing-renderer',{hasScreens:Boolean(screens)});
  setLayoutPreviewFallback('Display layout preview is unavailable. Reload Manager to retry.');
  return;
 }
 if(!screens){
  setLayoutPreviewFallback('Loading display layout…');
  return;
 }
 const p=screens?.profiles?.[curScreen];
 if(!p){
  svg.replaceChildren();
  details.textContent='';
  setLayoutPreviewFallback('No display profile selected. Choose New Profile to get started.');
  return;
 }
 let result;
 try{
  result=renderer(svg,details,p.outputs,detectedDisplays,(id,x,y)=>{
   if(!screens?.profiles?.[curScreen]?.outputs?.[id])return;
   const row=[...$('screenOutputs').querySelectorAll('[data-output]')].find(item=>item.dataset.output===id);
   if(row){
    row.querySelector('[data-f="posX"]').value=x;
    row.querySelector('[data-f="posY"]').value=y;
   }else{
    screens.profiles[curScreen].outputs[id].position=x+','+y;
   }
   readScreen();
   syncScreenDraftState();
   layoutPreview();
  },()=>$('screenSnap').checked,selectMonitor,selectedOutputId);
 }catch(error){
  displayPreviewDebug('render-error',{message:error?.name||'Error',detected:detectedDisplays.length});
  svg.replaceChildren();
  setLayoutPreviewFallback('Display layout preview could not be rendered. Click Refresh detected displays to retry.');
  return;
 }
 if(result&&!result.ok){
  displayPreviewDebug('render-fallback',{reason:result.reason,profile:Boolean(p),detected:detectedDisplays.length});
  if(result.reason==='empty'){
   setLayoutPreviewFallback('No enabled displays in this profile. Enable a display below to arrange it.');
  }else{
   setLayoutPreviewFallback('Display layout preview is temporarily unavailable. Click Refresh detected displays to retry.');
  }
  return;
 }
 setLayoutPreviewFallback('');
 highlightPreviewSelection();
 if(allowRetry&&(currentTab==='screens'||currentTab==='screens-profiles')){
  const rect=svg.getBoundingClientRect();
  if(rect.width===0||rect.height===0){
   displayPreviewDebug('zero-size-retry',{w:rect.width,h:rect.height});
   layoutRetryFrame=requestAnimationFrame(()=>layoutPreview(false));
  }
 }
}
function displayScreen(){screenChoices();const p=screens.profiles[curScreen];$('screenAlias').textContent=p?`SSH command: ${curScreen.split(/[-_ ]+/).filter(Boolean).map(x=>x[0].toUpperCase()+x.slice(1)).join('')} · Uniqueness is checked when you save the profile.`:'Profile aliases can be reviewed and edited under Aliases & SSH.';
 for(const id of ['screenCapture','screenDescription','screenRemove','screenAddOutput','screenPreview','screenApply','screenArrangeH','screenArrangeV'])$(id).disabled=!p;
 $('screenOutputChoice').innerHTML=detectedDisplays.length?detectedDisplays.map(d=>`<option value="${esc(d.name)}">${esc(d.name)} (${esc(d.currentMode||'connected')})</option>`).join(''):'<option value="">No detected displays</option>';
 renderAudioControls(p);
 if(!p){$('screenDescription').value='';selectedOutputId='';renderMonitorSelector(null);renderSelectedOutput(null);layoutPreview();return;}
 $('screenDescription').value=p.description||'';
 const ids=monitorIdsForProfile(p);
 const savedIds=Object.keys(p.outputs);
 if(!ids.includes(selectedOutputId)){
  selectedOutputId=savedIds.find(id=>p.outputs[id]?.enabled&&p.outputs[id]?.primary)||savedIds.find(id=>p.outputs[id]?.enabled)||savedIds[0]||ids[0]||'';
 }
 renderMonitorSelector(p);
 renderSelectedOutput(p);
 bcmCompanion.enhanceSelects(document.querySelector('[data-page="screens"]')||document.body);
 layoutPreview();}
async function loadDetectedAudio(){try{detectedAudio=await api('/api/screens/audio')}catch(_){detectedAudio={available:false,outputs:[],current:null}}if(screens&&screenEditorIdle())renderAudioControls(screens.profiles[curScreen]);return detectedAudio}
async function loadDetected(refreshEditor=true){let r=await api('/api/screens/detect');detectedDisplays=r.displays||[];$('connectedSummary').textContent=String(detectedDisplays.length);if(refreshEditor)showStreamProfiles();$('displayDiscovery').innerHTML=`<p>${esc(r.message)}</p>`+(detectedDisplays.length?`<div class="display-detected">${detectedDisplays.map(d=>`<div class="display-token"><strong>${esc(d.name)}</strong><div>${esc(d.currentMode||'No mode')} · ${d.modes.length} modes · ${d.enabled?'enabled':'disabled'}</div></div>`).join('')}</div>`:'');if(screens&&refreshEditor&&(currentTab==='screens'||currentTab==='screens-profiles')){readScreen();displayScreen()}return r}
async function loadScreens(live=false){
 const epoch=++screensLoadEpoch;
 if(!screens&&(currentTab==='screens'||currentTab==='screens-profiles')){
  setLayoutPreviewFallback('Loading display layout…');
 }
 let r;
 try{
  r=await api('/api/screens');
 }catch(error){
  if(epoch===screensLoadEpoch&&!screens){
   displayPreviewDebug('load-failed',{live,name:error?.name||'Error'});
   setLayoutPreviewFallback('Could not load display profiles. Refresh or reopen Displays to retry.');
  }
  throw error;
 }
 if(epoch!==screensLoadEpoch)return;
 if(live&&!screenEditorIdle()){deferredEditors.add('screens-profiles');return;}
 if(r.recoveredModes?.length)notify('Updated outdated display modes to the active monitor settings. Review the profiles before applying.');
 await Promise.all([
  loadDetected(false).catch(()=>{displayPreviewDebug('detect-failed',{live});return null;}),
  loadDetectedAudio()
 ]);
 if(epoch!==screensLoadEpoch)return;
 if(live&&!screenEditorIdle()){deferredEditors.add('screens-profiles');return;}
 screens=r.doc;
 screenBaseline=structuredClone(r.doc);
 syncScreenDraftState();
 showStreamProfiles();
 curScreen=Object.hasOwn(screens.profiles,curScreen)?curScreen:Object.keys(screens.profiles)[0]||'';
 if(currentTab==='screens'||currentTab==='screens-profiles')displayScreen();
}
function validNewProfile(name){
 return name.trim()===name&&/^[A-Za-z](?:[A-Za-z0-9 _-]{0,39}[A-Za-z0-9_-])?$/.test(name)&&
   !Object.keys(screens.profiles).some(saved=>saved.toLowerCase()===name.toLowerCase());
}
function fromLive(d){return {enabled:d.enabled, ...(d.enabled?{mode:d.currentMode,position:d.position,scale:d.scale,orientation:d.orientation,hdr:d.hdr,primary:d.primary,...(d.mirror?{mirror:d.mirror}:{}),...(d.vrr?{vrr:d.vrr}:{})}:{})}}
function uniqueProfile(prefix){let i=1,n=prefix;while(!validNewProfile(n))n=prefix+'-'+(++i);return n}
$('screenSelect').onchange=()=>{readScreen();curScreen=$('screenSelect').value;displayScreen()};
$('screenDescription')?.addEventListener('input',()=>{readScreen();syncScreenDraftState();});
if($('screenAudioMode'))$('screenAudioMode').onchange=()=>{readScreen();syncScreenDraftState();renderAudioControls(screens?.profiles?.[curScreen])};
if($('screenAudioDevice'))$('screenAudioDevice').onchange=()=>{readScreen();syncScreenDraftState();renderAudioControls(screens?.profiles?.[curScreen])};
if($('screenAudioMoveStreams'))$('screenAudioMoveStreams').onchange=()=>{readScreen();syncScreenDraftState();renderAudioControls(screens?.profiles?.[curScreen])};
if($('screenAudioRefresh'))$('screenAudioRefresh').onclick=()=>run(async()=>{readScreen();const inv=await loadDetectedAudio();notify(inv.available?inv.message:'Audio daemon unavailable.',!inv.available)});
if($('screenAudioCapture'))$('screenAudioCapture').onclick=()=>run(async()=>{readScreen();if(!screens?.profiles?.[curScreen])throw Error('Select a display profile first.');const inv=await loadDetectedAudio();if(!inv.available||!inv.current?.target)throw Error('No active audio output detected on this PC.');const curMode=$('screenAudioMode').value;screens.profiles[curScreen].audio={mode:curMode==='device'?'device':'auto',move_streams:$('screenAudioMoveStreams').checked,target:JSON.parse(JSON.stringify(inv.current.target))};syncScreenDraftState();displayScreen();notify('Captured active audio output: '+inv.current.label+'. Click Save profiles to keep it.')});
if($('screenAudioTest'))$('screenAudioTest').onclick=()=>run(async()=>{readScreen();if(!screens?.profiles?.[curScreen])throw Error('Select a display profile first.');const r=await api('/api/screens/audio/test',{name:curScreen,doc:screens});output('screenLog',r.message);notify(r.message,r.status==='warning'||r.status==='unavailable')});
function openScreenProfile(create){
 const doc=screens,selected=curScreen,profile=doc?.profiles[selected];
 if(!doc||(!create&&!profile))return;
 const dialog=$('screenProfileDialog'),form=$('screenProfileForm'),input=$('screenProfileName');
 const confirm=$('screenProfileConfirm');
 form.reset();
 $('screenProfileTitle').textContent=create?'New Profile':'Capture Current Layout';
 const fields=$('screenCreateFields');
 fields.hidden=!create;
 fields.inert=false;
 input.disabled=!create;
 input.value=create?uniqueProfile('my-layout'):'';
 $('screenReplaceMessage').hidden=create;
 $('screenReplaceMessage').textContent=create?'':`Replace the layout of “${selected}” with the current KDE display layout? Its description and audio settings will stay unchanged. Choose Save Profiles to keep the change.`;
 confirm.textContent=create?'Create':'Replace Layout';
 confirm.disabled=false;
 $('screenProfileCancel').onclick=()=>dialog.close();
 form.onsubmit=async function submit(event){
  event.preventDefault();
  if(confirm.disabled)return;
  const name=create?input.value.trim():selected;
  if(create&&!validNewProfile(name))return bcmCompanion.modalError('Choose a unique name starting with a letter. Use letters, numbers, spaces, underscores or hyphens.');
  const capture=!create||form.elements.layout.value==='capture';
  confirm.disabled=true;
  fields.inert=true;
  const active=()=>dialog.open&&form.onsubmit===submit;
  try{
   let outputs={};
   const audio={mode:'auto',move_streams:true};
   if(capture){
    const live=await loadDetected(false);
    if(!active())return;
    if(!live.available||!live.displays?.some(d=>d.enabled)||live.displays.some(d=>d.enabled&&!d.currentMode))
     throw Error('Could not capture an active KDE layout. Check connected displays in Plasma and try again.');
    outputs=Object.fromEntries(live.displays.map(d=>[d.name,fromLive(d)]));
    if(create){
     const inv=await loadDetectedAudio();
     if(!active())return;
     if(inv.available&&inv.current?.target)audio.target=structuredClone(inv.current.target);
    }
   }
   if(screens!==doc||curScreen!==selected||doc.profiles[selected]!==profile)
    throw Error('Profiles changed. Close this dialog and select the profile again.');
   if(create){
    if(Object.keys(doc.profiles).length>=10)throw Error('Maximum 10 display profiles.');
    doc.profiles[name]={description:capture?'Captured from KDE Plasma':'',outputs,audio};
    curScreen=name;
   }else profile.outputs=outputs;
  }catch(error){
   if(active()){fields.inert=false;confirm.disabled=false;bcmCompanion.modalError(error.message);}
   return;
  }
  dialog.close();
  selectedOutputId='';
  syncScreenDraftState();
  displayScreen();
  completed(create?'Profile created. Save Profiles to keep it.':'Layout captured. Review it before saving.',$('standardProfiles'));
 };
 bcmCompanion.showDialog(dialog);
}
$('screenNew').onclick=()=>openScreenProfile(true);
$('screenCapture').onclick=()=>openScreenProfile(false);
$('screenRemove').onclick=()=>run(async()=>{readScreen();if(!await bcmCompanion.confirmDelete({type:'Display Profile',name:curScreen,detail:'Save to persist the removal.'}))return;delete screens.profiles[curScreen];syncScreenDraftState();curScreen=Object.keys(screens.profiles)[0]||'';displayScreen()});
$('screenAddOutput').onclick=()=>run(async()=>addOutputToProfile($('screenOutputChoice').value));
function arrangeScreens(vertical){
 readScreen();
 const outputs=screens?.profiles[curScreen]?.outputs||{};
 let offset=0;
 for(const [id,output] of Object.entries(outputs)){
  if(!output.enabled)continue;
  const geometry=window.CompanionDisplayLayout.geometry(id,output,currentDisplay(id));
  output.position=vertical?'0,'+offset:offset+',0';
  offset+=vertical?geometry.h:geometry.w;
 }
 syncScreenDraftState();
 displayScreen();
 notify('Positions arranged in the editor. Save to keep the layout.');
}
$('screenArrangeH').onclick=()=>run(async()=>arrangeScreens(false));
$('screenArrangeV').onclick=()=>run(async()=>arrangeScreens(true));
$('screenSave').onclick=()=>run(async()=>{readScreen();let r=await api('/api/screens/save',{doc:screens,baseline:screenBaseline});screenBaseline=r.doc;screens=structuredClone(r.doc);changedSections.delete('screens');changedSections.delete('screens-profiles');await loadScreens();completed(r.message,$('standardProfiles'))});
$('screenPreview').onclick=()=>run(async()=>{readScreen();let r=await api('/api/screens/preview',{name:curScreen,doc:screens});output('screenLog',r.command);notify('Preview generated. No profile saved or applied.')});
$('screenApply').onclick=()=>run(async()=>{
 const name=curScreen,profile=structuredClone(screens.profiles[name]);
 const draft=canonicalScreenData(profile)!==canonicalScreenData(screenBaseline.profiles[name]);
 const preview=await api('/api/screens/preview',{name,doc:{profiles:{[name]:profile}}});
 output('screenLog',preview.command);
 const note=draft?' This will not save your edits.':'';
 if(!await bcmCompanion.ask(`Apply "${name}" now? This can disable or rearrange screens.${note}\n\n${preview.command}`))return;
 const r=await api('/api/screens/apply',{name,profile,confirmed:true});
 output('screenLog',r.message||'Command executed');
 if(r.exit===0)completed(draft?'Layout applied. Changes remain unsaved.':'Display profile applied.',$('standardProfiles'));
 else notify('Display command returned an error.',true);
});
$('screenStatus').onclick=()=>run(async()=>{let r=await loadDetected();output('screenStatusLog',r.available?'Connected outputs and resolution lists refreshed.':r.message)});
async function loadGameModeAndCec(rescan=false){
 if(!installedModules.displays)return;
 if(currentTab==='screens-gamemode')try{
  const gm=await api('/api/screens/gamemode');
  const sel=$('gameModeDisplaySelect'),st=$('gameModeDisplayStatus'),badge=$('gameModeSessionBadge');
  if(badge)badge.textContent=gm.sessionMode==='game'?'Game Mode':'Desktop Mode';
  if(sel){
   const cur=gm.selected||'';
   $('gmSummary').textContent=cur||'Automatic';
   const opts=['',...new Set([...(gm.outputs||[]),...(cur?[cur]:[])])];
   sel.replaceChildren(...opts.map(v=>new Option(v||'Automatic (Bazzite default)',v,false,v===cur)));
   sel.disabled=!gm.supported;
  }
  if($('gameModeDisplaySave'))$('gameModeDisplaySave').disabled=!gm.supported;
  if(st)st.textContent=gm.supported?(gm.liveSwitchNote||''):'gamescope-session-plus is not detected on this system.';
 }catch(error){notify(error.message,true);}
 if(currentTab!=='screens-cec')return;
 try{
  const cec=await api(rescan===true?'/api/screens/cec?rescan=1':'/api/screens/cec').catch(()=>({
   status:'error',message:'Could not refresh HDMI-CEC status. Retry to check the adapter.'
  }));
  const badge=$('hdmiCecBadge'),st=$('hdmiCecStatus'),diag=$('hdmiCecDiagnostics');
  const labels={enabled:'Enabled',disabled:'Disabled',hardware_unavailable:'No hardware',unsupported_operation:'Unsupported',error:'Error'};
  $('cecSummary').textContent=labels[cec.status]||cec.status;
  if(badge)badge.textContent=labels[cec.status]||cec.status;
  if(st)st.textContent=cec.message||'';
  if(diag)diag.textContent=JSON.stringify({
   status:cec.status,cecMode:cec.cecMode,service:cec.service,serviceEnabled:cec.serviceEnabled,
   serviceActive:cec.serviceActive,steamosState:cec.steamosState,devices:cec.devices,
   usbAdapters:cec.usbAdapters,probeStatus:cec.probeStatus,usbProbeStatus:cec.usbProbeStatus,physicalAddress:cec.physicalAddress,
   tools:{cecCtl:cec.cecCtl,cecClient:cec.cecClient,steamosctl:cec.steamosctl},
   supportedOperations:cec.supportedOperations
  },null,2);
  const canToggle=cec.status!=='hardware_unavailable'&&cec.serviceEnabled!=='masked';
  if($('hdmiCecEnable'))$('hdmiCecEnable').hidden=!(canToggle&&cec.status==='disabled');
  if($('hdmiCecDisable'))$('hdmiCecDisable').hidden=!(canToggle&&cec.status==='enabled');
  const ops=new Set(cec.supportedOperations||[]);
  if($('hdmiCecDirectWrap'))$('hdmiCecDirectWrap').hidden=!cec.actionsAvailable||!ops.size;
  document.querySelectorAll('[data-cec-action]').forEach(btn=>{btn.hidden=!(cec.actionsAvailable&&ops.has(btn.dataset.cecAction));});
  const settingsWrap=$('hdmiCecSettingsWrap'),settingsHost=$('hdmiCecSettings');
  const entries=Object.entries(cec.settings||{});
  if(settingsWrap&&settingsHost){
   settingsWrap.hidden=!entries.length;
   settingsHost.replaceChildren(...entries.map(([key,item])=>{
    const label=document.createElement('label');label.className='check';
    const input=document.createElement('input');input.type='checkbox';input.checked=Boolean(item.enabled);
    input.onchange=()=>run(async()=>{
     await api('/api/screens/cec',{action:'setting',setting:key,value:input.checked});
     notify(`${item.label} ${input.checked?'enabled':'disabled'}.`,false);
     loadGameModeAndCec();
    });
    label.append(input,' ',item.label);
    return label;
   }));
  }
  const devWrap=$('hdmiCecDevicesWrap'),devHost=$('hdmiCecDevices');
  const devList=cec.detectedDevices||[];
  if(devWrap&&devHost){
   devWrap.hidden=!devList.length;
   devHost.replaceChildren(...devList.map(d=>{
    const row=document.createElement('div');row.className='mini-note';
    row.textContent=[d.name||d.type,`Logical ${d.logicalAddress}`,d.powerStatus].filter(Boolean).join(' · ');
    return row;
   }));
  }
 }catch{}
}
$('gameModeDisplaySave')?.addEventListener('click',()=>run(async()=>{
 const res=await api('/api/screens/gamemode',{output:$('gameModeDisplaySelect').value});
 completed(res.message||'Game Mode display saved.');
 loadGameModeAndCec();
}));
$('gameModeDisplayRefresh')?.addEventListener('click',()=>run(loadGameModeAndCec));
$('hdmiCecRefresh')?.addEventListener('click',()=>run(()=>loadGameModeAndCec(true)));
$('hdmiCecEnable')?.addEventListener('click',()=>run(async()=>{await api('/api/screens/cec',{action:'enable'});loadGameModeAndCec();}));
$('hdmiCecDisable')?.addEventListener('click',()=>run(async()=>{await api('/api/screens/cec',{action:'disable'});loadGameModeAndCec();}));
document.querySelectorAll('[data-cec-action]').forEach(btn=>{
 btn.addEventListener('click',()=>run(async()=>{
  await api('/api/screens/cec',{action:btn.dataset.cecAction});
  notify('HDMI-CEC command sent.',false);
 }));
});
