function cacheSnapshot(snapshot) {
  const {protocol,manager,configuration,revision,catalogStamp,catalog,defaults,components,
    componentEnabled,controllers,glyphs} = snapshot;
  if (typeof revision !== 'string' || !revision || !Array.isArray(catalog?.groups) ||
      !Array.isArray(catalog.targets) || !Array.isArray(catalog.selectable) ||
      !glyphs || !KINDS.every(kind => Array.isArray(controllers?.[kind]?.buttons)))
    throw Error('Manager sent an incomplete snapshot. The previous information is still available.');
  validateConfig(configuration,snapshot,configuration);
  return {protocol,manager,configuration,revision,catalogStamp,catalog,defaults,components,
    componentEnabled,controllers,glyphs};
}

async function updateScopes(pc, scopes) {
  if (!Array.isArray(scopes) || scopes.some(scope => typeof scope !== 'string') || equal(pc.scopes,scopes)) return pc;
  const updated = {...pc,scopes};
  if(!scopes.includes('remote-mic')&&remoteMic.pc?.id===pc.id&&remoteMic.isActive())remoteMic.stop('Microphone access ended.');
  if(!scopes.includes('automation')||pc.scopes.includes('open-path')!==scopes.includes('open-path'))delete updated.ruleCache;
  if (!scopes.includes('configuration')) {
    for (const field of ['snapshot','base','draft','pendingPush','restoreAll','wakeOnLan','lastSync'])
      delete updated[field];
  }
  const runtime = state(pc.id);
  runtime.actionCatalogKey = runtime.actionCatalog = runtime.actionGroups = undefined;
  if (!scopes.includes('streaming') && activeStream?.pc.id===pc.id) stopStreaming('Streaming access ended.');
  if (!scopes.includes('remote-input') && remoteInputSession?.pc.id === pc.id) {
    closePad();
    stopRemoteInput();
  }
  return save(updated);
}

function accept(pc, snapshot, draft = snapshot.configuration) {
  const {configuration} = snapshot;
  if (configuration.favorites) {
    const {favorites, ...preferences} = pc;
    pc = preferences;
  }
  return save({...pc, snapshot:{...snapshot,scopes:pc.scopes},base:configuration,
    draft,pendingPush:null,lastSync:Date.now()});
}

function refreshVisibleCatalog(pc,runtime,latest) {
  if (pc.id===selected && latest.catalogStamp!==runtime.launcherStamp) {
    runtime.launcherStamp=latest.catalogStamp;
    document.querySelectorAll('.tool-host').forEach(host=>host.refreshCatalog?.());
  }
}

async function synchronize(id, choices, expectedRevision, automatic = false, profileId = '') {
  const done = completionNotice({returnToTop:true});
  let pc = paired.find(item => item.id === id);
  if (!pc) return;
  if (inFlight.has(id)) {
    if (automatic) followupSync.add(id);
    return;
  }
  let finishSync;
  inFlight.set(id,new Promise(resolve=>{finishSync=resolve;}));
  const runtime = state(id);
  const device = pc.device;
  runtime.syncError = false;
  runtime.syncing = true;
  if (runtime.connection !== 'Online') runtime.connection = 'Connecting';
  let connected = false;
  if (id === selected && !automatic) { show(''); draw(); }
  try {
    if (automatic || !pc.scopes.includes('configuration')) {
      const generation = runtime.recoveryGeneration;
      const read=runtime.timerRead;
      const latest = await request(pc, 'status');
      pc = paired.find(item => item.id === id);
      if (pc?.device !== device) return;
      pc = await updateScopes(pc,latest.scopes);
      if(read!==runtime.timerRead)delete latest.sleepTimer;
      learnHost(pc, latest,generation);
      connected = true;
      runtime.connection = 'Online';
      if (!pc.scopes.includes('configuration')) {
        await refreshActionCatalog(pc,latest);
        runtime.checkedAt = Date.now();
        return;
      }
      refreshVisibleCatalog(pc,runtime,latest);
      if (pc.autoSync && runtime.conflict && latest.revision === runtime.conflict.revision) return;
      const needsPush = pc.autoSync && (pc.pendingPush || !equal(pc.base,pc.draft));
      if (!runtime.conflict && !needsPush && latest.revision && latest.revision === pc.snapshot?.revision &&
          latest.catalogStamp === pc.snapshot.catalogStamp && equal(pc.scopes,pc.snapshot.scopes)) {
        await refreshActionCatalog(pc,latest);
        runtime.checkedAt = Date.now();
        return;
      }
    }
    for (let tries = 0; tries < 3; tries++) {
      const generation = runtime.recoveryGeneration;
      const current = await request(pc,'snapshot');
      pc = paired.find(item => item.id === id);
      if (pc?.device !== device) return;
      const cached = cacheSnapshot(current);
      pc = await updateScopes(pc,current.scopes);
      if (!pc.scopes.includes('configuration')) return;
      learnHost(pc, current,generation);
      connected = true;
      if (!automatic) {
        runtime.connection = 'Synchronizing';
        if (id === selected) draw();
      }
      const remote = current.configuration;
      const migrating = remote.favorites && !pc.draft?.favorites && pc.favorites?.length;
      const local = migrating ? {...(pc.draft ?? remote),favorites:favoriteMap(pc.favorites)} : pc.draft;
      const acknowledged = pc.pendingPush && pc.pendingPush.id === current.receipt ? pc.pendingPush : null;
      if ((!migrating && !pc.base) || (acknowledged && equal(acknowledged.submitted,local))) {
        await accept(pc,cached);
        break;
      }
      const base = acknowledged ? acknowledged.submitted : pc.base ?? {...remote,favorites:{}};
      const result = merge(base, local, remote, current.revision === expectedRevision ? choices : {});
      if (automatic && !pc.autoSync) {
        if (result.conflicts.length || (pc.pendingPush && !acknowledged))
          await save({...pc,snapshot:{...cached,scopes:pc.scopes},lastSync:Date.now()});
        else await accept(pc,cached,result.config);
        break;
      }
      if (result.conflicts.length) {
        runtime.conflict = {revision:current.revision, items:result.conflicts};
        if (id === selected) show('Resolve the conflicting changes before synchronizing.', true);
        return;
      }
      runtime.conflict = null;
      if (equal(result.config, remote)) { await accept(pc,cached); break; }
      // Save & Apply must not publish unrelated local edits with automatic send disabled.
      const profileOnly=profileId&&!pc.autoSync;
      const retained=profileOnly?result.config:undefined;
      if(profileOnly){
        const profile=result.config.streamingProfiles?.[profileId];
        if(!profile)return;
        result.config={...remote,streamingProfiles:{...remote.streamingProfiles,[profileId]:profile}};
        if(equal(result.config,remote)){await accept(pc,cached,retained);break;}
      }
      validateConfig(result.config, current, local);
      const kinds = KINDS.filter(kind => !equal(result.config.controllers[kind],remote.controllers[kind]));
      const syncSource = result.config.controllerSync && kinds.length === 1 && !pc.restoreAll &&
        equal(base.controllers, remote.controllers) ? kinds[0] : undefined;
      const transaction = localId().replaceAll('-','');
      pc = await save({...pc, pendingPush:{id:transaction, submitted:profileOnly?result.config:local}});
      try {
        const generation = runtime.recoveryGeneration;
        const updated = await request(pc,'sync',{transaction, revision:current.revision,
          configuration:result.config, ...(syncSource ? {syncSource} : {})});
        if (paired.find(item => item.id === id)?.device !== device) return;
        learnHost(pc,updated,generation);
        await accept(profileOnly?pc:{...pc,restoreAll:false},cacheSnapshot(updated),retained);
        break;
      } catch (error) {
        if (error.status === 409 && error.code === 'revision_conflict' && tries < 2) continue;
        throw error;
      }
    }
    runtime.conflict = null;
    runtime.checkedAt = Date.now();
    if (id === selected && !automatic&&!profileId) done('Synchronization complete.');
    return true;
  } catch (error) {
    if(!paired.some(entry=>entry.id===id&&entry.device===device))return;
    if (error.name === 'StalePCError') {
      connected=true;
      runtime.connection='Online';
      followupSync.add(id);
      return;
    }
    runtime.syncError = true;
    if (error.status === 401) {
      runtime.connection = 'Authentication required';
      runtime.controllerDevices = [];
      runtime.controllerBatteries = [];
      const saved = paired.find(item => item.id === id);
      if (saved?.device === device) await updateScopes(saved,[]).catch(() => {});
    }
    else if (!connected || error instanceof TypeError || error.name === 'AbortError' ||
        [403,426,503].includes(error.status)) {
      runtime.connection = 'Unreachable';
      runtime.controllerDevices = [];
      runtime.controllerBatteries = [];
    }
    throw error;
  } finally {
    inFlight.delete(id);
    finishSync();
    runtime.syncing = false;
    updates.changed();
    const again = followupSync.delete(id);
    if (paired.find(item => item.id === id)?.device === device) {
      if (['Synchronizing','Connecting','Online'].includes(runtime.connection))
        runtime.connection = navigator.onLine && connected ? 'Online' : 'Unreachable';
      const latest=paired.find(p=>p.id===id);
      if(runtime.connection==='Online'&&latest?.scopes.includes('automation')&&latest.ruleQueue?.length&&
          (!automatic||latest.autoSync&&!latest.ruleError))
        void flushAutomations(latest).catch(()=>show('Automation edits pending. Retry sync.'));
      if (id === selected) draw();
      if (again) queueAutoSync(id,0);
      if (!foregroundPending) scheduleRefresh(id,runtime.syncError ? 4_000 : 45_000);
    }
  }
}

function stopChangeMonitor() {
  state().media=null;
  delete state().volumeRevision;
  view.querySelector('.now-playing')?.remove();
  refreshVolume(view,null);
  changeMonitor?.abort();
  changeMonitor = null;
}

function mediaMode(pc) {
  if (!pc || document.hidden || !navigator.onLine || !pc.scopes.includes('control') ||
      state(pc.id).connection!=='Online' || !state(pc.id).nowPlaying) return '';
  if (route==='actions') return !viewChanged && view.querySelector('[data-action-category=audio][open] .system-volume')?'only':'';
  if (route!=='dashboard') return '';
  const {hidden}=dashboardLayout(pc);
  const volume=!hidden.includes('quick') && quickAccess(pc.quickAccess).includes('system-volume');
  if (hidden.includes('media')) return volume?'only':'';
  return volume?'both':'players';
}

function reconcileMedia(pc) {
  const mode=mediaMode(pc);
  const runtime=state();
  if (!mode) {
    runtime.media=null;
    if (runtime.connection!=='Online') runtime.restoreVolume?.clear();
  }
  if (mode===(changeMonitor?.media || '')) return;
  if(changeMonitor)stopChangeMonitor();
  if (pc && runtime.connection==='Online') watchChanges(pc.id,runtime.cursor);
}

view.addEventListener('toggle',event=>{
  if (route==='actions' && event.target.matches('[data-action-category=audio]') && view.contains(event.target))
    reconcileMedia(current());
},true);

function renderMedia(runtime) {
  refreshVolume(view,runtime.media?.systemVolume);
  updateMedia(view.querySelector('.dash-panels'),current(),runtime,handlers);
}

function watchChanges(id, cursor) {
  const pc = current();
  const canWatch = pc?.scopes.some(scope => ['configuration','clipboard','control','remote-input','streaming','file-transfer'].includes(scope));
  if (id !== selected || !canWatch || !cursor || !navigator.onLine || document.visibilityState === 'hidden') return false;
  if (changeMonitor) return true;
  const controller = new AbortController();
  const opened = performance.now();
  changeMonitor = controller;
  const runtime=state(id);
  controller.media=mediaMode(pc);
  const extra=controller.media?'&media='+(runtime.media?.revision || '0')+
    (controller.media==='players'?'':'&volume='+controller.media):'';
  request(pc,'changes?since='+encodeURIComponent(cursor)+extra,undefined,fetch,controller.signal).then(reply => {
    if (changeMonitor !== controller) return;
    changeMonitor = null;
    if (controller.media && controller.media===mediaMode(current()) && selected===id && pc.device===current().device) {
      if (runtime.volumeRevision && reply.media && BigInt(reply.media.revision)<BigInt(runtime.volumeRevision)) {
        // Only one watch can predate the command. A restarted backend has a fresh revision seed.
        delete runtime.volumeRevision;
        watchChanges(id,cursor);
        return;
      }
      delete runtime.volumeRevision;
      const players=reply.media?.players || [];
      if (controller.media!=='only') {
        if (!players.some(p=>p.id===runtime.mediaChoice)) runtime.mediaChoice='';
        const previous=runtime.restoreVolume;
        runtime.restoreVolume=new Map(players.map(p=>[p.id,p.volume || previous?.get(p.id) || .5]));
      }
      const changed=runtime.media?.revision!==reply.media?.revision ||
        !equal(runtime.media?.systemVolume,reply.media?.systemVolume);
      runtime.media=reply.media && {...reply.media,received:performance.now()};
      if (!runtime.volumePending && (changed || players.length)) renderMedia(runtime);
    }
    if(reply.cursor!==cursor)void refreshSleepTimer(true);
    if (reply.cursor !== cursor && route === 'settings') state(id).wakeAttempt = 0;
    // An unchanged cursor is the long poll's heartbeat. Check reachability
    // and revisions before opening the next notification request.
    if (reply.cursor !== cursor) scheduleRefresh(id,180);
    else if (reply.media || performance.now()-opened >= 1000) watchChanges(id,cursor);
    else scheduleRefresh(id,45_000);
  }).catch(error => {
    if (changeMonitor !== controller) return;
    changeMonitor = null;
    if (controller.media && id===selected) {
      runtime.media=null;
      renderMedia(runtime);
    }
    // Older servers and busy watcher slots still support lightweight status checks.
    scheduleRefresh(id,error.status && error.status < 500 && error.status !== 401 ? 45_000 : 3_000);
  });
  return true;
}

function clearRefresh() {
  clearTimeout(pollTimer);
  pollTimer = pollDue = undefined;
}

function scheduleRefresh(id = selected, delay = 0) {
  if (!id || id !== selected || document.visibilityState === 'hidden' || !navigator.onLine) return;
  const due = Date.now()+delay;
  if (pollTimer !== undefined && pollDue <= due) return;
  clearRefresh();
  pollDue = due;
  pollTimer = setTimeout(() => { clearRefresh(); void foreground(); },delay);
}

function queueAutoSync(id = selected, delay = 180) {
  scheduleRefresh(id,delay);
}

async function foreground() {
  const pc = current();
  if (!pc || document.visibilityState === 'hidden' || !navigator.onLine) return;
  if (foregroundPending) {
    foregroundAgain = pc.id;
    return;
  }
  clearRefresh();
  foregroundPending = pc.id;
  const runtime = state(pc.id);
  try {
    try { await synchronize(pc.id,undefined,undefined,true); }
    catch (error) {
      if (error.status === 426) updates.backend(pc.endpoint,undefined,true);
    }
    if (pc.id === selected && runtime.connection === 'Online') {
      if (route === 'streaming' && hasStreaming(pc)) void loadCaptureDisplays(pc);
      else if (route === 'displays') void refreshConnected(pc);
      else if (route === 'devices-wake') void refreshDevicesWake(false, pc);
    }
  } finally {
    foregroundPending = undefined;
    const next = foregroundAgain;
    foregroundAgain = undefined;
    if (next) scheduleRefresh(next);
    if (pc.id === selected) {
      if (runtime.connection === 'Online') watchChanges(pc.id,runtime.cursor);
      runtime.failures = runtime.syncError ? (runtime.failures || 0)+1 : 0;
      const sessionWaiting = runtime.connection==='Online' && (route==='remote-input'||standalone) &&
        ['transition','unavailable'].includes(runtime.session);
      runtime.sessionRetries = sessionWaiting ? (runtime.sessionRetries||0)+1 : 0;
      scheduleRefresh(pc.id,runtime.failures
        ? Math.min(60_000,4_000*2**Math.min(runtime.failures-1,4))
        : sessionWaiting ? Math.min(15_000,1500*2**Math.min(runtime.sessionRetries-1,4)) : 45_000);
    }
  }
}

// Keep configuration drafts inside the paired PC's revision-checked IndexedDB record.
// Never persist commands, runtime status, launch requests or history.
const automationWrites=new Set();
function automationPC(pc){
  const latest=paired.find(p=>p.id===pc.id);
  if(!latest||latest.device!==pc.device||latest.endpoint!==pc.endpoint||!latest.scopes.includes('automation'))
    throw Error('Review Apps & Automation permissions.');
  return latest;
}
function automationView(pc,catalog){
  const view=structuredClone(catalog);
  for(const entry of pc.ruleQueue||[]){
    const index=view.items.findIndex(r=>r.id===entry.key);
    if(['enable','disable'].includes(entry.data.op)){
      if(index>=0)Object.assign(view.items[index],{enabled:entry.data.op==='enable',pending:true});
      continue;
    }
    if(index>=0)view.items.splice(index,1);
    if(entry.data.op==='save')view.items.push({...entry.data,id:entry.key,local:true,pending:true});
  }
  view.pendingCount=pc.ruleQueue?.length||0;
  view.pendingError=pc.ruleError;
  return view;
}
async function automationRequest(pair,data){
  let pc=automationPC(pair);
  const onlinePC=state(pc.id).connection==='Online';
  const key=JSON.stringify(data);
  if(['list','sources','targets','devices'].includes(data.op)){
    if(onlinePC){
      const response=await request(pc,'automation',data);
      pc=automationPC(pair);
      const stored=structuredClone(response);
      for(const row of stored.items||[]){
        for(const field of ['last','history','trace','result','next','nextText'])delete row[field];
      }
      const cache={...pc.ruleCache,[key]:stored};
      const keys=Object.keys(cache).filter(k=>k!=='{"op":"list"}');
      while(keys.length>64)delete cache[keys.shift()];
      if(!equal(pc.ruleCache,cache)){
        try{pc=await save({...pc,ruleCache:cache});}
        catch(error){
          if(error.name!=='StalePCError')throw error;
          pc=automationPC(pair);
          if(!equal(pc.ruleCache?.[key],stored))pc=await save({...pc,ruleCache:{...pc.ruleCache,[key]:stored}});
        }
      }
      return data.op==='list'?automationView(pc,response):response;
    }
    const cached=pc.ruleCache?.[key];
    if(!cached)throw Error('Connect once to load this catalog.');
    return data.op==='list'?automationView(pc,cached):structuredClone(cached);
  }
  if(data.op==='apps'&&!onlinePC)return {apps:[]};
  const queue=pc.ruleQueue||[];
  const previous=queue.find(e=>e.key===data.id);
  if(data.op==='discardDrafts'){
    if(automationWrites.has(pc.id))throw Error('Synchronization in progress. Retry shortly.');
    await save({...pc,ruleQueue:[],ruleError:''});
    return {message:'Local edits discarded.'};
  }
  if(onlinePC&&!previous)return request(pc,'automation',data);
  const saved=pc.ruleCache?.['{"op":"list"}']?.items.find(i=>i.id===data.id);
  const kind=data.kind||previous?.data.kind||saved?.kind;
  if(data.id&&!previous&&!data.stamp)throw Error('Refresh this entry before editing offline.');
  if(!['profile','routine','schedule'].includes(kind)||!['save','remove','enable','disable'].includes(data.op))
    throw Error('Connect to the PC for this operation.');
  if(automationWrites.has(pc.id))throw Error('Synchronization in progress. Retry shortly.');
  const id=data.id||localId().replaceAll('-','');
  const pending=queue.filter(e=>e.key!==id);
  const creating=previous?.data.createKey||!data.id;
  let next={...data,stamp:previous?.data.stamp??data.stamp};
  if(['enable','disable'].includes(data.op)&&previous?.data.op==='save')
    next={...previous.data,enabled:data.op==='enable'};
  if(creating){delete next.id;next.createKey=id;}
  if(!(creating&&data.op==='remove'))pending.push({key:id,data:next});
  await save({...pc,ruleQueue:pending,ruleError:''});
  if(onlinePC&&pc.autoSync)queueAutoSync(pc.id,0);
  return {message:pending.length?'Saved locally · Pending sync':'Local draft removed.'};
}

async function flushAutomations(pair){
  if(automationWrites.has(pair.id))return;
  automationWrites.add(pair.id);
  try{
    let pc=automationPC(pair);
    while(pc.ruleQueue?.length){
      const entry=pc.ruleQueue[0];
      try{
        await request(pc,'automation',entry.data);
      }catch{
        pc=automationPC(pair);
        await save({...pc,ruleError:'Sync failed. Review changes and permissions on the PC. Local edits retained.'});
        break;
      }
      pc=automationPC(pair);
      if(!equal(pc.ruleQueue?.[0],entry))break;
      pc=await save({...pc,ruleQueue:pc.ruleQueue.slice(1),ruleError:''});
    }
    const host=selected===pc.id&&view.querySelector('[data-automations] .tool-host');
    if(host?.refreshCatalog)await host.refreshCatalog();
    else if(!pc.ruleQueue?.length)await automationRequest(pc,{op:'list'});
  }finally{automationWrites.delete(pair.id);}
}
