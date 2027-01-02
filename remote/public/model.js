export function physicalMode(pref){
  return ['off','keep','custom'].includes(pref?.physicalMode)?pref.physicalMode:pref?.isolate===true?'off':'keep';
}

export const KINDS = ['steam', 'xbox', 'dualsense', 'dualshock4'];
export const LABELS = {steam:'Steam Controller', xbox:'Xbox', dualsense:'DualSense', dualshock4:'DualShock 4', keyboard:'Keyboard', ssh:'SSH Commands'};
export const MODIFIERS = ['CTRL', 'ALT', 'SHIFT'];
export const KEYS = [...'ABCDEFGHIJKLMNOPQRSTUVWXYZ', ...Array.from({length:12}, (_, i) => 'F' + (i + 1))];
const ID = /^[0-9a-f]{32}$/;
const HOTKEY = /^[a-z][a-z0-9-]{0,40}$/;
const FAVORITE_ID = /^[a-z]+-[a-f0-9]{12}$/;
const AUDIO_TARGET = ['sink_name','port_name','port_description','port_type','card_name','card_profile',
  'card_description','alsa_card_name','product_name','node_nick','description','device_serial','vendor_id',
  'product_id','bus','display_output','label'];
export const PROFILE = /^[A-Za-z](?:[A-Za-z0-9 _-]{0,39}[A-Za-z0-9_-])?$/;

export function equal(a, b) {
  if (a === b) return true;
  if (!a || !b || typeof a !== 'object' || typeof b !== 'object' || Array.isArray(a) !== Array.isArray(b)) return false;
  const keys = Object.keys(a);
  return keys.length === Object.keys(b).length && keys.every(k => Object.hasOwn(b, k) && equal(a[k], b[k]));
}

function collection(base, local, remote, path, conflicts, choices) {
  const merged = Object.create(null);
  for (const id of new Set([...Object.keys(remote), ...Object.keys(local), ...Object.keys(base)])) {
    const get = source => Object.hasOwn(source, id) ? source[id] : undefined;
    const value = reconcile(get(base), get(local), get(remote), [...path, id], conflicts, choices);
    if (value !== undefined) merged[id] = value;
  }
  return merged;
}

function reconcile(base, local, remote, path, conflicts, choices) {
  if (equal(base, local)) return remote;
  if (equal(base, remote) || equal(local, remote)) return local;
  const key = path.join('/');
  if (choices[key]) return choices[key] === 'phone' ? local : remote;
  conflicts.push({key, base, local, remote});
  return local;
}

export function mergeDisplayEdit(base, local, current) {
  if (!current) throw Error('This profile was removed on the PC. Your editor is still open.');
  const conflicts = [];
  const profile = {
    outputs: collection(base.outputs, local.outputs, current.outputs, ['outputs'], conflicts, {}),
    description: reconcile(base.description, local.description, current.description, ['description'], conflicts, {})
  };
  const audio = reconcile(base.audio, local.audio, current.audio, ['audio'], conflicts, {});
  if (conflicts.length) throw Error('The saved profile changed in the same settings. Your edits are still open.');
  if (audio !== undefined) profile.audio = audio;
  return profile;
}

export function merge(base, local, remote, choices = {}) {
  const conflicts = [];
  const config = {
    controllers: Object.fromEntries(KINDS.map(kind => [kind,
      collection(base.controllers[kind], local.controllers[kind], remote.controllers[kind], ['controllers', kind], conflicts, choices)])),
    keyboard: collection(base.keyboard, local.keyboard, remote.keyboard, ['keyboard'], conflicts, choices),
    displays: collection(base.displays, local.displays, remote.displays, ['displays'], conflicts, choices),
    preferred: reconcile(base.preferred, local.preferred, remote.preferred, ['preferred'], conflicts, choices),
    controllerSync: reconcile(base.controllerSync, local.controllerSync, remote.controllerSync, ['controllerSync'], conflicts, choices),
  };
  if (remote.streamingProfiles || local.streamingProfiles || base.streamingProfiles)
    config.streamingProfiles = collection(base.streamingProfiles ?? {},local.streamingProfiles ?? {},
      remote.streamingProfiles ?? {},['streamingProfiles'],conflicts,choices);
  if (remote.favorites) config.favorites = collection(base.favorites ?? {},local.favorites ?? {},
    remote.favorites,['favorites'],conflicts,choices);
  return {config, conflicts};
}

export function httpsAddress(value, originOnly = true) {
  const url = new URL(value.trim());
  if (url.protocol !== 'https:' || url.username || url.password || url.search || url.hash ||
      (originOnly && url.pathname !== '/') || url.hostname.length > 253 ||
      !/^(?:[a-z0-9-]+\.)+[a-z0-9-]+$/.test(url.hostname) || /\.(local|internal|localhost)$/.test(url.hostname) ||
      /^\d+(?:\.\d+){3}$/.test(url.hostname)) throw Error('Use an HTTPS address with a DNS name and a trusted certificate.');
  return originOnly ? url.origin : url.href;
}

export function connectionAddress(value, appOrigin = globalThis.location?.origin) {
  const parsed = new URL(value.trim());
  if (parsed.protocol === 'https:') return httpsAddress(value);
  if (parsed.protocol === 'http:' && parsed.origin === appOrigin && parsed.pathname === '/' &&
      !parsed.username && !parsed.password && !parsed.search && !parsed.hash) return parsed.origin;
  throw Error('Open the Local HTTP address on this PC, or enter a trusted HTTPS address.');
}

export function localId() {
  if (typeof crypto.randomUUID === 'function') return crypto.randomUUID();
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  bytes[6] = (bytes[6] & 15) | 64;
  bytes[8] = (bytes[8] & 63) | 128;
  const id = Array.from(bytes, value => value.toString(16).padStart(2,'0')).join('');
  return id.replace(/^(.{8})(.{4})(.{4})(.{4})/,'$1-$2-$3-$4-');
}

function object(value, keys, max = 256) {
  if (!value || typeof value !== 'object' || Array.isArray(value) ||
      Object.keys(value).length > max || Object.keys(value).some(key => keys && !keys.includes(key))) {
    throw Error('Invalid configuration format.');
  }
}
function text(value, limit) { return typeof value === 'string' && Array.from(value).length <= limit && !/[\x00-\x1f\x7f]/.test(value); }
function number(value, min, max) { return Number.isInteger(value) && value >= min && value <= max; }

export function validateConfig(config, snapshot, previous) {
  object(config, ['controllers', 'keyboard', 'displays', 'preferred', 'controllerSync', 'favorites', 'streamingProfiles']);
  if (Object.hasOwn(config,'favorites')) {
    object(config.favorites,null,256);
    if (Object.entries(config.favorites).some(([id,label]) => !FAVORITE_ID.test(id) || !text(label,64)))
      throw Error('Invalid action favorites.');
  }
  object(config.controllers, KINDS);
  if (!KINDS.includes(config.preferred) || typeof config.controllerSync !== 'boolean') throw Error('Invalid controller preference.');
  const available = new Set(snapshot.catalog.supported ?? snapshot.catalog.selectable);
  const known = new Map(snapshot.catalog.targets.map(target => ['target:' + target.target, target]));
  const knownAction = (row, old) => available.has(row.action) || (old && old.action === row.action);
  for (const kind of KINDS) {
    object(config.controllers[kind], null, 80);
    const used = new Set();
    for (const [id, row] of Object.entries(config.controllers[kind])) {
      object(row, ['name','buttons','action','hold_ms','cooldown_ms','enabled','sync_id']);
      const min = snapshot.catalog.minHoldMs?.[row.action] ?? known.get(row.action)?.minHoldMs ?? 100;
      const chord = Array.isArray(row.buttons) && [...row.buttons].sort().join('+');
      if (!text(row.name ?? '',100)) throw Error('Controller name must be at most 100 printable characters.');
      if (!ID.test(id) || !chord || ![2,3].includes(row.buttons.length) ||
          new Set(row.buttons).size !== row.buttons.length || row.buttons.some(b => !snapshot.controllers[kind].buttons.includes(b)) ||
          !number(row.hold_ms, min, 15000) || !number(row.cooldown_ms ?? 1000, 0, 60000) ||
          !knownAction(row, previous?.controllers[kind][id]) || typeof (row.enabled ?? true) !== 'boolean' ||
          (row.sync_id != null && !ID.test(row.sync_id))) throw Error('Check the buttons, action and timing in ' + LABELS[kind] + '.');
      if (used.has(chord)) throw Error('Duplicate button combination in ' + LABELS[kind] + '.');
      used.add(chord);
    }
  }
  object(config.keyboard, null, 64);
  const combos = new Set();
  for (const [id, row] of Object.entries(config.keyboard)) {
    object(row, ['id','name','key','modifiers','action','enabled','hold_ms']);
    const minimum = snapshot.catalog.minHoldMs?.[row.action] ?? known.get(row.action)?.minHoldMs ?? 100;
    if (row.hold_ms !== undefined && !number(row.hold_ms,minimum,15000))
      throw Error('Keyboard Hold Time must be between ' + minimum + ' and 15000 ms.');
    if (!text(row.name ?? '',70)) throw Error('Keyboard shortcut name must be at most 70 printable characters.');
    if (!HOTKEY.test(id) || row.id !== id || !KEYS.includes(row.key) ||
        !Array.isArray(row.modifiers) || row.modifiers.length < 2 || new Set(row.modifiers).size !== row.modifiers.length ||
        row.modifiers.some(m => !MODIFIERS.includes(m)) || !knownAction(row, previous?.keyboard[id]) ||
        typeof (row.enabled ?? true) !== 'boolean') throw Error('Choose a supported key, at least two modifiers and an action.');
    const combo = [...row.modifiers].sort().join('+') + '+' + row.key;
    if (combos.has(combo)) throw Error('Duplicate key combination ' + combo + '.');
    combos.add(combo);
  }
  object(config.displays, null, 10);
  const names = new Set();
  const streams = config.streamingProfiles === undefined ? {} : config.streamingProfiles;
  object(streams,null,10);
  for (const [id,p] of [...Object.entries(config.displays),...Object.entries(streams)]) {
    const streaming = Object.hasOwn(streams,id) && streams[id]===p;
    const name = streaming ? p?.name : id;
    const profile = streaming ? {outputs:p?.outputs} : p;
    if (streaming) {
      object(p,['name','outputs','identities','virtualPrimary','anchor']);
      object(p.identities,null,32);
      object(p.outputs,null,32);
      object(p.anchor,['reference','side','align','offset']);
      const {reference,side,align,offset}=p.anchor;
      const refs=Object.keys(p.outputs).filter(k=>p.outputs[k]?.enabled&&!p.outputs[k].mirror);
      if(!Object.keys(p.outputs).length||!ID.test(id)||typeof name!=='string'||typeof p.virtualPrimary!=='boolean'||
         !(refs.length?refs:['']).includes(reference)||!['left','right','top','bottom'].includes(side)||
         !['start','center','end'].includes(align)||!Number.isInteger(offset)||Math.abs(offset)>99999||
         Object.keys(p.outputs).length!==Object.keys(p.identities).length||
         Object.keys(p.outputs).some(k=>!/^[A-Za-z]/.test(k)||k.startsWith('Virtual-')||
          !/^[a-f0-9]{64}$/.test(p.identities[k])||p.outputs[k]?.mirror&&p.outputs[k]?.primary))
        throw Error('Review the streaming profile displays and anchor.');
    }
    object(profile, ['description','outputs','audio']);
    if (!text(profile.description ?? '',300)) throw Error('Display description must be at most 300 printable characters.');
    if (name.trim() !== name || !PROFILE.test(name)) throw Error('Use a profile name that starts with a letter and contains letters, digits, spaces, - or _.');
    const uniqueKey=(streaming?'stream:':'standard:')+name.toLowerCase();
    if (names.has(uniqueKey)) throw Error('A profile already uses this name.');
    names.add(uniqueKey);
    object(profile.outputs, null, 32);
    let primary = 0;
    for (const [output, opt] of Object.entries(profile.outputs)) {
      object(opt, ['enabled','primary','mode','position','scale','orientation','hdr','mirror','vrr']);
      if (!/^[A-Za-z0-9_-]{1,60}$/.test(output) || typeof opt.enabled !== 'boolean' ||
          (opt.primary != null && typeof opt.primary !== 'boolean') || (opt.primary && !opt.enabled) ||
          (opt.mode != null && !/^\d{3,5}x\d{3,5}@\d+(?:\.\d+)?$/.test(opt.mode) &&
           (streaming || opt.mode !== previous?.displays[name]?.outputs[output]?.mode)) ||
          (opt.orientation != null && !['normal','left','right','inverted'].includes(opt.orientation)) ||
          (opt.position != null && !/^-?\d+,-?\d+$/.test(opt.position)) ||
          (opt.scale != null && (typeof opt.scale !== 'number' || opt.scale < 0.5 || opt.scale > 4)) ||
          (opt.hdr != null && typeof opt.hdr !== 'boolean') ||
          (opt.vrr != null && !['','never','automatic','always'].includes(opt.vrr)) ||
          (opt.mirror != null && (typeof opt.mirror !== 'string' || (opt.mirror && !/^[A-Za-z0-9_-]{1,60}$/.test(opt.mirror)))))
        throw Error('Check the display settings for ' + output + '.');
      if (opt.enabled && opt.mirror) {
        if (opt.mirror === output) throw Error(output + ' cannot replicate itself.');
        const src = profile.outputs[opt.mirror];
        if (!src || src.enabled !== true) throw Error('Replication source ' + opt.mirror + ' must be enabled in this profile.');
        if (src.mirror) throw Error('Chained or circular display replication is not allowed for ' + output + '.');
      }
      if (opt.primary) primary++;
    }
    if (streaming ? primary+Number(p.virtualPrimary)!==1 : primary > 1 || !Object.values(profile.outputs).some(output => output.enabled)) throw Error('Enable a display and choose at most one primary output.');
    if (profile.audio != null) {
      object(profile.audio, ['mode','move_streams','target']);
      if (!['auto','display','device','keep'].includes(profile.audio.mode ?? 'auto') ||
          typeof (profile.audio.move_streams ?? true) !== 'boolean') throw Error('Choose a valid display audio rule.');
      if (profile.audio.target != null) {
        object(profile.audio.target, AUDIO_TARGET);
        if (!Object.values(profile.audio.target).every(value => text(value, 256))) throw Error('Invalid audio output.');
      }
    }
  }
  return config;
}

export function backup(config, preferences) {
  const copy = structuredClone(config);
  for (const profile of Object.values(copy.displays)) delete profile.audio;
  return {format:'bcm-remote-configuration', schema:1, configuration:copy,
    ...(preferences ? {preferences:backupPreferences(preferences)} : {})};
}

// Navigation order and initial pins live together. Existing PCs retain their own order.
export const destinations = {
  dashboard:{name:'Dashboard',essential:true},
  'remote-input':{name:'Remote Input'},
  streaming:{name:'Streaming',pin:6},
  clipboard:{name:'Clipboard',pin:3},
  'file-transfer':{name:'File Transfer'},
  'steam-library':{name:'Steam',icon:'steam-library'},
  displays:{name:'Displays',pin:5},
  'devices-wake':{name:'Devices & Wake',pin:2},
  actions:{name:'Actions',pin:4},
  launcher:{name:'Apps & Automation',icon:'automation'},
  shortcuts:{name:'Shortcuts',pin:1},
  settings:{name:'Settings',essential:true},
  guide:{name:'Guide',dialog:true},
  'virtual-pad':{name:'Gamepad',dialog:true,icon:'controllers'},
};

export function destinationId(key) {
  if (['audio','system','steam'].includes(key)) return 'actions';
  if (['actions/launcher','actions/automations','category:launcher','category:automations'].includes(key)) return 'launcher';
  if (key === 'desktop') return 'streaming';
  if (['controllers','keyboard'].includes(key)) return 'shortcuts';
  if (['devices','wake'].includes(key)) return 'devices-wake';
  return key;
}

export function quickChoices(permitted) {
  return Object.keys(destinations).filter(permitted);
}

export function quickAccess(values) {
  const valid = Array.isArray(values) ? values.map(key =>
    typeof key === 'string' && /^run:custom-[a-f0-9]{12}$/.test(key) ? 'category:custom' : key==='microphone'?'audio-output':destinationId(key)).filter(key =>
    typeof key === 'string' && (Object.hasOwn(destinations,key) || ['start-streaming','file-transfer-menu','system-volume','audio-output','remote-mic','display-profile','app-launcher','steam-control','sleep-timer'].includes(key) || /^category:.{1,256}$/.test(key))) :
    quickChoices(key => destinations[key].pin).sort((a,b) => destinations[a].pin-destinations[b].pin);
  return [...new Set(valid)];
}

export function favoriteEntries(pc) {
  return pc?.draft?.favorites ? Object.entries(pc.draft.favorites).map(([id,label]) => ({id,label})) : pc?.favorites ?? [];
}

export function favoriteMap(entries) {
  return Object.fromEntries((Array.isArray(entries) ? entries : []).filter(item =>
    item && typeof item.id === 'string' && FAVORITE_ID.test(item.id) && text(item.label || '',64)
  ).map(item => [item.id,item.label || '']));
}

export function searchActions(groups, query, scopes, favorites, allRunnable=false) {
  const tokens = query.toLowerCase().trim().split(/\s+/).filter(Boolean);
  if (!tokens.length && !favorites) return [];
  const matches = groups.flatMap(group => group.entries.flatMap(action => {
    if(favorites&&!favorites.has(action.id))return [];
    const alias = action.shortCommand;
    if ((!alias && !action.custom && !favorites && !allRunnable) || action.installed === false || (action.custom && !scopes.includes('custom'))) return [];
    if (action.clipboard ? !scopes.includes('clipboard') : !action.runnable || !scopes.includes('control')) return [];
    const text = [alias, action.name, action.description, action.component, group.title, group.id]
      .filter(Boolean).join(' ').toLowerCase();
    return tokens.every(token => text.includes(token)) ? [{action,category:group.title,group:group.id}] : [];
  }));
  const shown = new Set(matches.filter(item => item.group !== 'aliases' && item.action.shortCommand).map(item => item.action.shortCommand));
  return matches.filter(item => item.group !== 'aliases' || !shown.has(item.action.shortCommand));
}

export function backupPreferences(values) {
  if (!values) return {};
  object(values,['theme','autoSync','favorites','quickAccess','dashboardLayout','virtualDisplay']);
  const result = {};
  if (typeof values.virtualDisplay === 'boolean') result.virtualDisplay = values.virtualDisplay;
  if(values.dashboardLayout){
    const layout=values.dashboardLayout;
    object(layout,['order','hidden','metrics','split']);
    const allowed=['media','favorites','quick','status','game'];
    for(const key of ['order','hidden','metrics']){
      const valid=key==='metrics'?['cpu','gpu','memory','storage','uptime']:allowed;
      if(!Array.isArray(layout[key])||layout[key].length>5||layout[key].some(k=>!valid.includes(k)))throw Error('Invalid Dashboard layout.');
    }
    if(!['equal','wide','narrow','stack'].includes(layout.split))throw Error('Invalid Dashboard arrangement.');
    result.dashboardLayout=structuredClone(layout);
  }
  if (Array.isArray(values.quickAccess)) result.quickAccess = quickAccess(values.quickAccess);
  if (values.theme !== undefined && ['auto','light','dark'].includes(values.theme)) result.theme = values.theme;
  if (typeof values.autoSync === 'boolean') result.autoSync = values.autoSync;
  if (Array.isArray(values.favorites) && values.favorites.length <= 256) {
    result.favorites = values.favorites.filter(item =>
      item && text(item.id,150) && text(item.label || '',64)).map(item => ({id:item.id,label:item.label || ''}));
  }
  return result;
}

function portableProfile(file, current) {
  object(file, ['format','schema','section','data']);
  if (file.schema !== 1) throw Error('Unsupported Manager profile version.');
  const result = structuredClone(current);
  if (file.section === 'displays') {
    object(file.data, ['version','profiles','streamingProfiles']);
    if(file.data.streamingProfiles)result.streamingProfiles=file.data.streamingProfiles;
    object(file.data.profiles, null, 10);
    result.displays = file.data.profiles;
    for (const profile of Object.values(result.displays)) {
      object(profile, ['description','outputs','audio']);
      delete profile.audio;
    }
  } else if (file.section === 'keyboard') {
    object(file.data, ['version','bindings']);
    if (!Array.isArray(file.data.bindings) || file.data.bindings.length > 64) throw Error('Invalid keyboard backup.');
    result.keyboard = Object.fromEntries(file.data.bindings.map(row => [row.id, row]));
    if (Object.keys(result.keyboard).length !== file.data.bindings.length) throw Error('Duplicate keyboard identities.');
  } else if (file.section === 'controllers') {
    object(file.data, KINDS);
    for (const kind of KINDS) {
      const rows = file.data[kind];
      if (!Array.isArray(rows) || rows.length > 80) throw Error('Invalid controller backup.');
      const currentRows = Object.entries(current.controllers[kind]);
      result.controllers[kind] = Object.fromEntries(rows.map(row => {
        object(row, ['name','buttons','action','hold_ms','cooldown_ms','enabled','sync_id','remote_id']);
        const prior = currentRows.find(([, old]) => equal(old.buttons, row.buttons));
        const key = row.remote_id || row.sync_id || prior?.[0] || localId().replaceAll('-', '');
        delete row.remote_id;
        return [key,row];
      }));
      if (Object.keys(result.controllers[kind]).length !== rows.length) throw Error('Duplicate controller identities.');
    }
  } else throw Error('Unsupported Manager profile section.');
  return result;
}

export function importBackup(file, current, snapshot) {
  object(file);
  let candidate;
  if (file.format === 'bazzite-companion-manager-profile') candidate = portableProfile(structuredClone(file), current);
  else {
    object(file, ['format','schema','configuration','preferences']);
    if (file.format !== 'bcm-remote-configuration' || file.schema !== 1) throw Error('Unsupported backup format.');
    candidate = structuredClone(file.configuration);
    object(candidate);
    object(candidate.displays, null, 10);
    for (const profile of Object.values(candidate.displays)) object(profile, ['description','outputs']);
  }
  for (const [name, profile] of Object.entries(candidate.displays)) {
    if (current.displays[name]?.audio !== undefined) profile.audio = current.displays[name].audio;
  }
  if(current.streamingProfiles&&!candidate.streamingProfiles)candidate.streamingProfiles=current.streamingProfiles;
  if (current.favorites && !candidate.favorites) {
    candidate.favorites = file.preferences?.favorites ? favoriteMap(file.preferences.favorites) : current.favorites;
  } else if (!current.favorites) delete candidate.favorites;
  for (const row of Object.values(candidate.keyboard ?? {})) {
    const fallback=snapshot.catalog.defaultHoldMs?.[row?.action];
    if(row && row.hold_ms===undefined && fallback!==undefined)row.hold_ms=fallback;
  }
  return validateConfig(candidate, snapshot, current);
}

export class ApiError extends Error {
  constructor(message, status, code) { super(message); this.status = status; this.code = code; }
}

function responseError(payload,status){
  const reason=[payload?.error,payload?.message].find(value=>typeof value==='string'&&value.trim());
  const safe=reason&&reason.length<=350&&!/[\x00-\x1f]|https?:\/\/|\/home\/|\/tmp\/|traceback|password|bearer |token[=: ]|secret|[\w-]{40,}/i.test(reason);
  const fallback={401:'Pair this device again in Manager.',403:'Check this device’s permissions in Manager.',
    409:'Refresh the PC state and try again.',429:'Wait before trying again.',503:'A required PC service is unavailable.'};
  return new ApiError(safe?reason.trim():fallback[status]||'Check the action, session and configuration in Manager.',status,payload?.code);
}

const requestsByPC=new Map();

export function cancelPCRequests(id){
  const pending=requestsByPC.get(id);
  requestsByPC.delete(id);
  for(const controller of pending||[])controller.abort();
}

export async function request(pc, route, body, fetcher = fetch, signal) {
  const headers = {'X-BCM-Remote':'1','Accept':'application/json; bcm-favorites=1'};
  if (body !== undefined) headers['Content-Type'] = 'application/json';
  if (pc.token) headers.Authorization = 'Bearer ' + pc.device + '.' + pc.token;
  const controller = new AbortController();
  const tracked=pc.id&&route!=='streaming-stop';
  const pending=tracked&&(requestsByPC.get(pc.id)||new Set());
  if(tracked){
    pending.add(controller);
    requestsByPC.set(pc.id,pending);
  }
  const abort = () => controller.abort();
  if (signal?.aborted) abort();
  else signal?.addEventListener('abort', abort, {once:true});
  const wait = route === 'streaming-start' ? 95_000 : route.startsWith('changes?') ? 60_000 :
    ['sync','streaming-stop','streaming-layout','streaming-recover','streaming-keep-layout'].includes(route) ? 45_000 :
    route === 'status' || route === 'streaming-refresh' ? 5_000 : 30_000;
  const timeout = setTimeout(abort, wait);
  try {
    const response = await fetcher(connectionAddress(pc.endpoint) + '/bcm/v1/' + route, {
      method: body === undefined ? 'GET' : 'POST',
      headers, body: body === undefined ? undefined : JSON.stringify(body),
      credentials:['streaming-start','file-ticket'].includes(route) ? 'same-origin' : 'omit', keepalive:route === 'streaming-stop'||(route==='streaming-refresh'&&body?.background===true),
      cache:'no-store', redirect:'error', referrerPolicy:'no-referrer', signal:controller.signal,
    });
    let payload;
    try { payload = await response.json(); } catch { throw new ApiError('The endpoint did not return Remote API v1 JSON.', response.status); }
    if (response.status === 404 || (payload?.protocol !== undefined && payload.protocol !== 1)) {
      throw new ApiError('This endpoint needs a Manager with Remote API v1.', 426);
    }
    if (!response.ok) throw responseError(payload,response.status);
    if (['pair','status','snapshot','sync'].includes(route) && payload.protocol !== 1) {
      throw new ApiError('Unsupported Remote protocol.', 426);
    }
    return payload;
  } finally {
    if(tracked){
      pending.delete(controller);
      if(!pending.size&&requestsByPC.get(pc.id)===pending)requestsByPC.delete(pc.id);
    }
    clearTimeout(timeout);
    signal?.removeEventListener('abort', abort);
  }
}
