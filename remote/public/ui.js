import {PROFILE, KINDS, LABELS, KEYS, MODIFIERS, equal, mergeDisplayEdit, localId, destinations, quickChoices, quickAccess, searchActions, favoriteEntries} from './model.js';
import './display-layout.js';
import {secureSettings} from './notifications.js';
import './companion.js';
import {filePanels} from './file-transfer.js';
import {textEdit} from './streaming-keyboard.js';
import {remoteMic, remoteMicAvailable} from './remote-mic.js';

/* include ui/dom.js */
/* include ui/permissions.js */
const REMOTE_NAV_GROUPS = [
  ['dashboard'],
  ['remote-input','streaming','clipboard','file-transfer','steam-library'],
  ['displays','devices-wake','actions','launcher','shortcuts'],
  ['settings'],
];
export function chrome(route, streaming, pc, state) {
  const navigation=document.getElementById('navigation');
  const eligible = navigationChoices(pc,state,streaming);
  const editor = document.getElementById('quick-editor');
  if (editor) {
    if (route!=='dashboard' || !pc || editor.dataset.pc!==pc.id) editor.close();
    else editor.refreshChoices(quickPages(eligible,pc,state));
  }
  const sections=menuPages(eligible).filter(id=>eligible[id].essential || !pc?.hiddenSections?.includes(id));
  const key=JSON.stringify([route,sections]);
  if(navigation.dataset.key===key)return;
  navigation.dataset.key=key;
  const known=new Set(REMOTE_NAV_GROUPS.flat());
  const extras=sections.filter(id=>!known.has(id));
  const groups=REMOTE_NAV_GROUPS.map((group,index)=>index===2?[...group.filter(id=>sections.includes(id)),...extras]:group.filter(id=>sections.includes(id))).filter(group=>group.length);
  const items=[];
  groups.forEach((group,index)=>{
    if(index>0)items.push(node('hr',{class:'nav-separator','aria-hidden':'true'}));
    for(const id of group){
      items.push(node('a', {href:'#' + id, 'aria-current':route === id ? 'page' : null,
        onclick:() => { if (!matchMedia('(min-width: 1000px)').matches) document.getElementById('mobile-menu').open = false; }}, icon(destinations[id].icon || id), destinations[id].name));
    }
  });
  navigation.replaceChildren(...items);
}

/* include ui/streaming.js */
/* include ui/dashboard.js */
/* include ui/preferences.js */
function showDialog(dialog) {
  dialog.addEventListener('close',() => dialog.remove(),{once:true});
  document.body.append(dialog);
  bcmCompanion.showDialog(dialog);
}

const guideTopics = /* guide topics */ [];

export function openGuide(topicId) {
  if (document.getElementById('bcm-guide')) return;
  const route = typeof topicId === 'string' ? topicId : location.hash.slice(1).replace(/^launch\//,'').split('/')[0];
  topicId = {launcher:'apps--automation',controllers:'shortcuts',keyboard:'shortcuts','controllers-and-shortcuts':'shortcuts',
    'devices-wake':'devices--wake','virtual-pad':'remote-input',streaming:'remote-streaming'}[route] || route;
  const topicIcons = {steam:'steam-library','apps--automation':'automation','moving-between-pages':'guide','https-and-compatibility':'privacy',
    notifications:'bell','android-launcher-shortcuts':'launcher','external-integrations':'puzzle',dashboard:'dashboard',actions:'actions',shortcuts:'shortcuts','devices--wake':'devices-wake',
    displays:'displays',clipboard:'clipboard','file-transfer':'file-transfer','remote-input':'remote-input',
    'remote-streaming':'streaming',settings:'settings','sync-permissions-and-offline-use':'sync'};
  const content = node('article',{class:'guide-content',tabindex:'0','aria-label':'Guide topic'});
  const index = node('nav',{class:'guide-index','aria-label':'Guide topics'});
  const picker = select(guideTopics.map(topic => [topic.id,topic.title]),guideTopics[0]?.id,
    {'aria-label':'Guide topic',onchange:event => reveal(event.target.value)});
  const dialog = node('dialog',{id:'bcm-guide',class:'card','aria-labelledby':'bcm-guide-title'},
    row(node('h2',{id:'bcm-guide-title'},'Remote Guide'),button('Close',() => dialog.close())),
    node('div',{class:'guide-picker'},picker),
    node('div',{class:'guide-body'},index,content));
  for (const topic of guideTopics) {
    const control = button(topic.title,() => reveal(topic.id),{symbol:topicIcons[topic.id] || 'guide'});
    control.dataset.topic = topic.id;
    index.append(control);
  }
  content.addEventListener('click', event => {
    const link = event.target.closest('a[data-guide="remote-app"]');
    if (!link) return;
    event.preventDefault();
    const anchor = link.dataset.anchor;
    const topic = guideTopics.find(item => item.anchors.includes(anchor));
    if (!topic) return;
    reveal(topic.id);
    document.getElementById('guide-' + anchor)?.scrollIntoView({block:'start'});
  });
  reveal(guideTopics.some(t=>t.id===topicId)?topicId:guideTopics[0]?.id);
  showDialog(dialog);

  function reveal(id) {
    const topic = guideTopics.find(item => item.id === id);
    if (!topic) return;
    picker.value = id;
    for (const button of index.querySelectorAll('button'))
      button.setAttribute('aria-current',button.dataset.topic === id ? 'true' : 'false');
    // The build escapes and renders the packaged Markdown before embedding it.
    content.innerHTML = topic.html;
    for(const label of content.querySelectorAll('p > strong:first-child')){
      if(['Limit','Requirement','Recovery'].includes(label.textContent))label.parentElement.classList.add('guide-note');
    }
    content.scrollTop = 0;
  }
}

export function actionSearch(current,state,h,streamingPanel=false) {
  if (document.getElementById('action-search-dialog')) return;
  const title=streamingPanel?'Actions':'Search Actions';
  const text = input('',{type:'search',autocorrect:'off',autocapitalize:'none',spellcheck:'false',placeholder:'Name, alias or category','aria-label':'Search actions'});
  const list = node('div',{class:'action-search-results','aria-live':'polite'});
  const dialog = node('dialog',{id:'action-search-dialog',class:'card','aria-label':title},
    node('div',{class:'action-search-head'},
      node('h2',{},streamingPanel&&icon('actions'),title),
      node('button',{class:'btn icon-only search-close',type:'button','aria-label':'Close search',
        onclick:() => dialog.close()},icon('clear')),text),
    list);
  let previous;
  const update = () => {
    const pc = current();
    const online = state().connection === 'Online';
    const favorites = new Set(favoriteEntries(pc).map(item => item.id));
    const matches = online && pc ? searchActions(actionGroups(pc,state()),text.value,pc.scopes,streamingPanel&&!text.value.trim()?favorites:null,streamingPanel) : [];
    const next = [pc?.id,online,text.value,matches.map(({action,category}) => [action,category,favorites.has(action.id)])];
    if (equal(previous,next)) return;
    previous = next;
    const focus = document.activeElement?.dataset.favorite;
    list.replaceChildren(...(matches.length ? matches.map(({action,category}) =>
      node('div',{class:'action-search-result'},
        node('div',{class:'search-action-copy'},node('strong',{},action.name),
          node('span',{class:'search-category'},category),action.shortCommand&&node('code',{class:'search-alias'},action.shortCommand)),
        node('div',{class:'search-result-controls'},
          favoriteButton(action,favorites.has(action.id),h,true),
          button(action.openTimer ? 'Open' : action.clipboard === 'insert' ? 'Open Clipboard' : 'Run',
            () => { dialog.close(); h.action(action); },{kind:'search-run',symbol:actionIcon(action)})))) :
      [notice(!online ? 'Connect to the PC to search available actions.' :
        text.value.trim() ? 'No matching actions.' : streamingPanel?'Search for actions and use the star to add favorites.': 'Enter an action name, alias or category.')]));
    if (focus) [...list.querySelectorAll('[data-favorite]')].find(item => item.dataset.favorite === focus)?.focus({preventScroll:true});
  };
  const events = new AbortController();
  const viewport = window.visualViewport;
  const fit = () => {
    const kb = navigator.virtualKeyboard?.boundingRect;
    const rawHeight = viewport?.height || window.innerHeight;
    const height = Math.max(110, rawHeight - (kb?.height > 0 ? kb.height : 0));
    const width = viewport?.width || window.innerWidth;
    const top = viewport?.offsetTop || 0;
    const left = viewport?.offsetLeft || 0;
    const keyboardOpen = (window.innerHeight - height) > 70 || (kb?.height || 0) > 0;
    const compact = height < 420 || (width > height && height < 520);
    dialog.classList.toggle('search-compact', compact);
    dialog.classList.toggle('search-keyboard-open', keyboardOpen);
    dialog.style.setProperty('--search-viewport-height', height + 'px');
    dialog.style.setProperty('--search-viewport-width', width + 'px');
    dialog.style.setProperty('--search-viewport-top', top + 'px');
    dialog.style.setProperty('--search-viewport-left', left + 'px');
  };
  for (const event of ['resize','scroll']) viewport?.addEventListener(event,fit,{signal:events.signal});
  window.addEventListener('resize',fit,{signal:events.signal});
  window.addEventListener('orientationchange',fit,{signal:events.signal});
  screen.orientation?.addEventListener?.('change',fit,{signal:events.signal});
  navigator.virtualKeyboard?.addEventListener?.('geometrychange',fit,{signal:events.signal});
  document.documentElement.classList.add('search-dialog-open');
  dialog.addEventListener('close',() => {
    document.documentElement.classList.remove('search-dialog-open');
    events.abort();
  },{once:true});
  dialog.addEventListener('actions-update',update);
  text.addEventListener('input',() => { list.scrollTop = 0; update(); });
  fit();
  update();
  showDialog(dialog);
  if(!streamingPanel)text.focus({preventScroll:true});
  requestAnimationFrame(fit);
}

function favoriteButton(action,active,h,compact = false) {
  const label = active ? 'Remove favorite' : 'Add favorite';
  return node('button',{class:'btn favorite-toggle'+(compact ? ' icon-only' : ''),type:'button',
    'aria-label':label+': '+action.name,title:label,'aria-pressed':String(active),'data-favorite':action.id,
    onclick:async event => {
      const control = event.currentTarget;
      control.disabled = true;
      try { await h.toggleFavorite(action.id,!active); }
      finally { control.disabled = false; }
    }},icon('star'),compact ? null : label);
}

function visibleFavorites(pc,state) {
  const actions = new Map(actionGroups(pc,state).flatMap(group => group.entries.map(action => [action.id,action])));
  return favoriteEntries(pc).flatMap(fav => actions.has(fav.id) ? [{...fav,action:actions.get(fav.id)}] : []);
}

function favorites(pc, state, h, pinned) {
  return node('div', {class:'favorite-grid'}, pinned.map(({id,label,action}) => {
    const name = action.custom ? action.name : label || action.name;
    const available = action?.clipboard
      ? state.connection === 'Online' && pc.scopes.includes('clipboard') &&
        (!action.custom || pc.scopes.includes('custom'))
      : canRun(pc,state,action);
    return node('div', {class:'favorite-entry'},
      button(name, () => h.action(action), {symbol:actionIcon(action), disabled:!available}),
      favoriteButton({id,name},true,h,true));
  }));
}

export function padAllowed(pc,state) {
  return remoteInputAvailable(pc,state) && pc.endpoint===location.origin && state.connection==='Online' &&
    state.remoteInputReady && state.gamepadReady && state.componentEnabled?.['bcm-remote']!==false;
}

function padButtons(h,compact=false) {
  return node('div',{class:'toolbar pad-buttons'},
    button(compact?'':'Open Virtual Pad',h.openPad,{symbol:'controllers',id:'open-virtual-pad',title:'Open Virtual Pad'}),
    button(compact?'':'Edit Pad Layout',h.editPad,{symbol:compact?'edit':undefined,id:'edit-pad-layout',title:'Edit Pad Layout'}));
}

/* include ui/shortcut-tools.js */
/* include ui/devices.js */
/* include ui/mappings.js */
function actionIcon(action) {
  const name=bcmCompanion.actionIcon(action);
  return Object.hasOwn(paths,name)?name:'actions';
}
function activeSession(state,action){
  if(action?.component!=='session'||state.connection!=='Online')return false;
  const mode={game:'game',wayland:'plasma',x11:'plasma'}[state.session];
  return mode&&action.command?.endsWith('/session-switch '+mode);
}
function canRun(pc, state, action) {
  return state.connection === 'Online' && pc.scopes.includes('control') && action?.runnable && !activeSession(state,action) &&
    (!action.custom || pc.scopes.includes('custom'));
}

export function audioControlsAvailable(pc,state) {
  const components = state.components || pc.snapshot?.components;
  const enabled = state.componentEnabled || pc.snapshot?.componentEnabled;
  return pc.scopes.includes('control') && components?.audio === true &&
    enabled?.audio !== false && enabled?.['system-audio'] !== false;
}

export function powerControlsAvailable(pc,state) {
  const components = state.components || pc?.snapshot?.components;
  const enabled = state.componentEnabled || pc?.snapshot?.componentEnabled;
  return Boolean(pc?.scopes.includes('control') && components?.power === true &&
    enabled?.power !== false && enabled?.['system-power'] !== false);
}

function sleepTimerCard(state,h) {
  const active = Number.isFinite(state.sleepTimer);
  const actionText = state.sleepTimerAction === 'shutdown' ? 'Shut down' : 'Suspend';
  const statusText = state.timerUnknown ? 'Timer status unknown. Retry cancellation.' : active
    ? `${actionText} ${sleepTimerLabel(state.sleepTimer)}`
    : sleepTimerLabel(state.sleepTimer);
  const stateLabel = state.timerUnknown ? 'Unknown' : active ? 'Active' : 'Off';
  const isAuto = active && state.sleepTimerOrigin === 'automation';
  const originText = isAuto ? (state.sleepTimerOwnerLabel ? `Automation · ${state.sleepTimerOwnerLabel}` : 'Automation') : '';
  const initialMinutes = active && Number.isInteger(state.sleepTimerMinutes) ? state.sleepTimerMinutes : 30;
  const actionSelect = select([['suspend','Suspend'],['shutdown','Shut down']], state.sleepTimerAction || 'suspend',
    {id:'sleep-timer-action','aria-label':'Timer action'});
  const minutesInput = input(String(initialMinutes), {
    type:'number', id:'sleep-timer-minutes', min:1, max:1440, step:1, required:true,
    'aria-label':'Minutes (1–1440)', inputmode:'numeric',
  });
  const presetButtons = bcmCompanion.timerMinutes.map(minutes => {
    const btn = button(minutes + ' min', () => {
      minutesInput.value = String(minutes);
      syncPresets();
    }, {'aria-pressed':String(minutes === initialMinutes)});
    btn.classList.add('timer-preset');
    btn.dataset.timerMinutes = String(minutes);
    return btn;
  });
  const syncPresets = () => {
    const val = Number(minutesInput.value);
    for (const btn of presetButtons) {
      const match = Number.isInteger(val) && Number(btn.dataset.timerMinutes) === val;
      btn.setAttribute('aria-pressed', String(match));
      btn.classList.toggle('primary', match);
    }
  };
  minutesInput.addEventListener('input', syncPresets);
  syncPresets();
  const startBtn = button('Start', () => {
    if (!minutesInput.reportValidity()) return;
    const minutes = minutesInput.valueAsNumber;
    if (!Number.isInteger(minutes) || minutes < 1 || minutes > 1440) return;
    return h.sleepTimer({minutes, action:actionSelect.value});
  }, {id:'sleep-timer-start', kind:'primary'});
  const stateChip = status(stateLabel, state.timerUnknown ? 'warn' : active ? 'online' : '');
  stateChip.id = 'sleep-timer-state';
  return node('section',{class:'card sleep-timer-card',id:'sleep-timer-card','aria-label':'Power Timer'},
    node('div',{class:'toolbar spread sleep-timer-head'},
      node('h3',{},icon('timer'),'Power Timer'),
      stateChip),
    node('div',{class:'sleep-timer-active'+(active||state.timerUnknown?' is-active':''),id:'sleep-timer-active'},
      node('div',{class:'sleep-timer-active-info'},
        node('span',{id:'sleep-timer-remaining',class:'sleep-timer-status',role:'status'},statusText),
        node('span',{id:'sleep-timer-origin',class:'badge neutral',hidden:!isAuto},originText)),
      button('Cancel', () => h.sleepTimer({cancel:true}), {id:'sleep-timer-cancel',
        kind:'danger', disabled:!state.timerUnknown&&!active})),
    node('div',{class:'sleep-timer-config',role:'group','aria-label':'Configure Power Timer'},
      node('div',{class:'sleep-timer-presets',role:'group','aria-label':'Duration presets'},...presetButtons),
      node('div',{class:'sleep-timer-controls'},
        field('Action',actionSelect),
        field('Minutes',minutesInput),
        startBtn)),
    notice('Presets only select the duration. Press Start to begin the countdown. Starting a timer replaces any active timer.'));
}

export function launcherPage(pc,state,h) {
  const host=node('div',{});
  if(state.connection==='Online'||pc.ruleCache) bcmCompanion.actions(host,data=>h.companion(pc,'automation',data),
    state.connection==='Online'?'launch':'profile');
  else host.append(notice('Connect to the PC to use these tools.'));
  return node('div',{class:'stack'},title('Apps & Automation'),node('div',{'data-automations':''},host));
}

export function actionPage(pc,state,h,expanded,category) {
  const groups = actionGroups(pc,state).filter(group => group.id !== 'aliases' && (!category || category===group.id));
  const audio = pc && audioControlsAvailable(pc,state);
  const online = state.connection === 'Online';
  const power = online && powerControlsAvailable(pc,state);
  const audioLabels = {output:'Output',volume:'Volume',mute:'Output mute',microphone:'Microphone',
    micMute:'Microphone mute',media:'Playback'};
  const audioState = audio && card(row(button('Select Audio',()=>quickPicker(pc,state,h,'audio-output','Select Audio'),
    {disabled:!online,symbol:'audio'}),button('Refresh Audio',h.audio,{disabled:!online,symbol:'sync'})),
    online && state.audio && grid(Object.entries(audioLabels).map(([key,label]) =>
      node('div',{},node('h4',{},label),notice(state.audio[key] || 'Unavailable')))));
  const sections = groups.map(group => {
    const {id,title:label} = group;
    return node('details',{class:'action-category',open:expanded.has(id),'data-action-category':id},
      node('summary',{},icon(id==='displays'?'display-actions':Object.hasOwn(paths,id) ? id : actionIcon(group.entries[0])),node('span',{},label)),
      node('div',{class:'stack'},id==='audio' && audio && online && state.nowPlaying && systemVolume(state,h),
        id === 'audio' && audioState,
        id==='steam' && pc.scopes.includes('steam-view') && (state.components||pc.snapshot?.components)?.decky &&
          button('Steam Controls',()=>quickPicker(pc,state,h,'steam-control','Steam Controls'),{disabled:!online,symbol:'steam-library'}),
        id === 'displays' && displayPickerAvailable(pc,state) && displayTools(),
        id === 'power' && power && sleepTimerCard(state,h),
        node('div',{class:'action-list'},group.entries.filter(action => !action.openTimer).map(action => renderAction(group,action)))));
  });
  return node('div',{class:'stack'},title('Actions'),category && link('All actions','actions'),sections.length ? sections :
    card(notice('There are no actions available for this device.')));

  function displayTools(){
    const report=node('output',{class:'small',role:'status'});
    const refresh=button('Refresh Displays',async()=>{
      refresh.disabled=true;
      report.textContent='Scanning…';
      try{
        const data=await h.displayInventory(pc);
        report.textContent=(data.connected||[]).map(d=>[d.label||d.name,d.mode,d.enabled?'Active':'Inactive'].filter(Boolean).join(' · ')).join(' / ')||data.message||'No connected displays.';
      }catch(error){report.textContent=error.message||'Could not refresh displays.';}
      finally{refresh.disabled=false;}
    },{disabled:!online,symbol:'sync'});
    return node('div',{class:'stack'},row(button('Select Display',()=>quickPicker(pc,state,h,'display-profile','Select Display'),
      {disabled:!online,symbol:'select-display'}),refresh),report);
  }

  function renderAction(group,action) {
    const favorite = favoriteEntries(pc).some(fav => fav.id === action.id);
    const command = action.shortCommand || action.command;
    return node('article',{class:'item action-entry'},
      node('div',{class:'action-primary'},node('h4',{},icon(actionIcon(action)),action.name),
        action.runnable ? button(activeSession(state,action)?'Active':'Run',() => h.action(action),{disabled:!canRun(pc,state,action),symbol:'Play'}) :
          status(action.clipboard?'Clipboard':action.command?.endsWith('/display-profiles configure')?'PC only':'Reference',''),
        action.runnable && favoriteButton(action,favorite,h,true)),
      node('details',{'data-group':'action:'+action.id},
        node('summary',{},'Details'),
        action.description && notice(action.description), action.input && notice(action.input),
        command && node('code',{class:'code'},command),
        action.custom && !command && notice('Fixed arguments are managed on the PC.'),
        row(action.runnable && button('Preview',() => h.previewAction(action),{disabled:!canRun(pc,state,action)}),
          command && button('Copy',() => h.copy(command)),
          group.id === 'custom' && button('View command and arguments',() => h.details(action),{
            disabled:!online || !pc.scopes.includes('custom')}))));

  }
}

// A narrow card may wrap the address, but only before the port.
function endpointHost(endpoint) {
  const {hostname,port} = new URL(endpoint);
  return port ? [hostname,node('wbr'),node('span',{class:'endpoint-port'},':'+port)] : [hostname];
}

export function clipboardPanel(pc, state, h) {
  const allowed = clipboardAvailable(pc,state);
  if (!allowed) return null;
  const enabled = payload => payload.componentEnabled?.['remote-clipboard'] !== false &&
    payload.componentEnabled?.clipboard !== false && payload.clipboard !== false;
  let active = enabled(state);
  let online = state.connection === 'Online';
  const box = node('textarea', {id:'clipboard-text', rows:6, spellcheck:'false', autocomplete:'off',
    autocapitalize:'off', maxlength:32768, placeholder:'Type or paste text here',value:state.clipboardDraft || ''});
  const access = node('output', {'aria-live':'polite', class:'small'});
  let busy = false;
  let noticeTimer;
  const update = () => {
    read.disabled = phone.disabled = !online || !active || busy;
    send.disabled = !online || !active || busy || !box.value;
    copy.disabled = busy || !box.value;
    clear.disabled = busy || !box.value;
    box.readOnly = busy;
  };
  const report = (text, error = false, temporary = false) => {
    clearTimeout(noticeTimer);
    access.textContent = text;
    access.classList.toggle('bad', error);
    if (temporary) noticeTimer = setTimeout(() => { access.textContent = ''; }, 4000);
  };
  async function transfer(operation, source, fromPhone = false) {
    if (busy) return;
    if (!active) { report('Clipboard is disabled in Manager Settings.',true); return; }
    if (!online) { report('Connect to the PC to exchange clipboard text.',true); return; }
    busy = true;
    const release = h.holdUpdate?.();
    try {
      // Start the clipboard read in the button gesture. Keep the button and
      // focus intact while Safari presents its native Paste permission.
      const pendingText = source?.();
      if (fromPhone) {
        phone.setAttribute('aria-busy', 'true');
        report('Choose Paste or Allow if your browser asks.');
      } else {
        update();
        report(operation === 'read' ? 'Reading the PC clipboard…' : 'Sending text to the PC…');
      }
      const text = await pendingText;
      if (!box.isConnected) return;
      if (operation !== 'read' && !text) { report('The clipboard has no text to send.'); return; }
      update();
      if (fromPhone) report('Sending text to the PC…');
      const result = await h.clipboard(pc, operation, text);
      if (operation === 'read') box.value = result.text;
      report(operation === 'read' ? (result.text ? 'PC clipboard loaded.' : 'The PC clipboard is empty.') :
        (result.message || 'Text sent.'), false, true);
    } catch (error) {
      if (fromPhone && ['NotAllowedError','SecurityError'].includes(error.name)) {
        report('Clipboard access was denied. Tap Send Phone Clipboard again and choose Paste or Allow when prompted.', true);
      } else report(error instanceof TypeError || error.name === 'AbortError' ?
        'Could not reach the PC. Check that it is on and connected to Wi-Fi.' : error.message, true);
    } finally { busy = false; phone.removeAttribute('aria-busy'); update(); release?.(); }
  }
  const read = button('Read PC Clipboard', () => transfer('read'), {symbol:'clipboard',id:'clipboard-read'});
  const send = button('Send Text to PC', () => transfer('insert', () => box.value), {kind:'primary'});
  const canReadPhone = globalThis.isSecureContext && (typeof navigator.clipboard?.readText==='function' ||
    typeof navigator.clipboard?.read==='function');
  const phone = button('Send Phone Clipboard', () => transfer('insert', readPhoneClipboard, true));
  const copy = button('Copy to Phone Clipboard', async () => {
    if (busy) return;
    try { await navigator.clipboard.writeText(box.value); report('Copied to this device.', false, true); }
    catch { box.focus(); box.select(); report('Use the phone’s Copy menu to copy the selected text.'); }
  });
  const clear = node('button',{class:'btn',type:'button','aria-label':'Clear text',title:'Clear text',
    onclick:() => { box.value = ''; update(); h.editorChanged?.(); }},icon('clear'));
  box.addEventListener('input', update);
  update();
  const panel = node('section',{id:'clipboard-panel',class:'card stack remote-clipboard-panel'},
    field('Text', box), row(read, canReadPhone && phone),
    row(send, copy, clear), access,
    notice(!active ? 'Clipboard is installed but disabled in Manager Settings. Enable it there to exchange text with the PC.' :
      canReadPhone ? 'Select a text field on the PC. Send Phone Clipboard transfers the phone’s copied text directly.' :
      'Paste or type text in the box. Direct clipboard access needs HTTPS and browser support.'));
  panel.addEventListener('clipboardchange',event => {
    active = enabled(event.detail);
    online = event.detail.connection === 'Online';
    if (!phone.hasAttribute('aria-busy') || !online || !active) update();
  });
  return panel;
}

export function fileTransferPage(pc,state,h) {
  return node('div',{class:'stack file-transfer-page'},title('File Transfer'),
    state.fileTransfer && pc ? filePanels(pc,state,h,node) : notice('Connect to the PC to load your transfers.'));
}

export function clipboardPage(pc,state,h) {
  return node('div',{class:'stack clipboard-page'},title('Clipboard'),
    clipboardPanel(pc,state,h));
}

export function readPhoneClipboard() {
  const clipboard = navigator.clipboard;
  if (typeof clipboard?.readText === 'function') return clipboard.readText();
  if (typeof clipboard?.read === 'function') {
    return clipboard.read().then(items => {
      const plain = items.find(item => item.types.includes('text/plain'));
      return plain ? plain.getType('text/plain').then(blob => blob.text()) : '';
    });
  }
  throw Error('This browser does not support direct clipboard access.');
}

/* include ui/input.js */
/* include ui/displays.js */
function settingsDraft(control) {
  control.dataset.settingsDraft = '';
  if (control.type !== 'file') {
    control.defaultValue = control.value;
    control.defaultChecked = control.checked;
  }
  return control;
}

export function settingsHaveDrafts(view) {
  return [...view.querySelectorAll('[data-settings-draft]')].some(control =>
    control.type === 'file' ? control.files.length :
      control.type === 'checkbox' ? control.checked !== control.defaultChecked : control.value !== control.defaultValue);
}

function settingsGroup(key, heading, ...children) {
  return node('details',{class:'card settings-group','data-group':key},
    node('summary',{},heading),node('div',{class:'stack'},children));
}

export function settingsPage(pc, state, h, pcs) {
  const picker = select([...(pc ? [] : [['','Select a PC']]), ...pcs.map(entry => [entry.id,entry.name]), ['add','+ Pair a PC']],
    pc?.id || '', {id:'pc-picker', 'aria-label':'Selected PC', onchange:event => h.choose(event.target.value)});
  const invitation = state.invitation;
  const code = settingsDraft(input('', {type:'password', maxlength:43, spellcheck:'false', autocapitalize:'off'}));
  const device = settingsDraft(input(/iPad/.test(navigator.userAgent) || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1)
    ? 'iPad' : /iPhone/.test(navigator.userAgent) ? 'iPhone' : /Android/.test(navigator.userAgent) ? 'Android device' : 'This device',
    {maxlength:64}));
  const invite = settingsDraft(input('', {type:'url', spellcheck:'false', autocapitalize:'off'}));
  const theme = select([['auto','System'],['light','Light'],['dark','Dark']], state.theme, {onchange:e => h.theme(e.target.value)});
  const secure = globalThis.isSecureContext === true && location.protocol === 'https:';
  const scanner = secure && typeof globalThis.CanvasRenderingContext2D === 'function';
  const manual = node('div', {class:'stack'}, field('Pairing link', invite),
    row(button('Continue', () => h.invitation(invite.value.trim()))));
  const pair = settingsGroup('pair',node('h2', {}, 'Pair a PC'),
    invitation ? node('div', {class:'stack'},
      notice('Pair with ' + invitation.name),
      !invitation.code && field('Pairing code', code), field('Device name', device),
      row(button('Pair and synchronize', async event => {
        event.currentTarget.disabled = true;
        const submit = event.currentTarget;
        await h.pair({...invitation, code:invitation.code || code.value.trim(), deviceName:device.value.trim()});
        submit.disabled = false;
      }, {kind:'primary', disabled:state.pairing}), button('Use another invitation', () => h.invitation(null))))
      : node('div', {class:'stack'},
        notice('In the desktop Manager, open Remote and create a pairing invitation. Keep that section open until pairing finishes.'),
        scanner && row(button('Scan QR code', h.scan, {kind:'primary', symbol:'clipboard'})),
        !scanner && notice('Scan the Manager QR with your device camera or QR reader and open its link. For an installed web app, paste the pairing link here if the scan opens a separate browser.'),
        secure ? node('details', {}, node('summary', {}, 'Use a pairing link and code'), manual) : manual));
  pair.open = !pc || !!invitation;
  const httpStatus = !secure && location.protocol === 'http:' &&
    card(node('h2', {}, 'Local HTTP'), notice('Use a trusted local network. Pair with a link or your device camera and send clipboard text manually. Live camera access, browser clipboard and the offline app require HTTPS.'));
  return node('div', {class:'stack settings-page'}, title('Settings'),
    card(node('div',{class:'toolbar spread'},node('h2',{},'Paired PCs'),button('Guide',openGuide)),
      field('Selected PC',picker)), httpStatus, pair,
    node('h2',{class:'settings-scope'},'This device'),
    pc && navigationSettings(pc,state,h),
    settingsGroup('appearance',node('h2', {}, 'Appearance'), field('Theme',theme),
      field('Start page',select(Object.entries(destinations).filter(([,entry])=>!entry.dialog)
        .map(([id,entry])=>[id,entry.name]),state.startPage,{onchange:event=>h.startPage(event.target.value)})),
      notice('Remote __REMOTE_VERSION__'), state.offlineReady && notice('Offline interface ready on this device.'),
      state.install && button('Install Remote',h.install)),
    pc && node('div',{id:'device-notifications',class:'stack'}),
    pc && node('h2',{class:'settings-scope'},'Selected PC'),
    pc && node('div',{id:'secure-settings',class:'stack'}),
    pc && pcSettings(pc),
    node('div',{id:'settings-host',class:'stack'}));

  function pcSettings(pc) {
    const name = settingsDraft(input(pc.name, {maxlength:64}));
    const [autoLabel, auto] = check('Send saved edits automatically while the app is open', pc.autoSync);
    settingsDraft(auto);
    const file = settingsDraft(input('', {type:'file', accept:'application/json,.json'}));
    const sections = [...KINDS,'keyboard','ssh'].map(k => check(LABELS[k], true));
    const heading = node('h2', {}, pc.name);
    return node('div', {class:'stack'},
      settingsGroup('pc',heading, notice(pc.endpoint + ' · ' + (pc.snapshot?.manager ? 'Manager ' + pc.snapshot.manager : 'Awaiting first sync')),
        field('Name', name), autoLabel,
        row(button('Save PC settings', async () => {
          const submittedName = name.value;
          const prefs = {name:submittedName.trim(), autoSync:auto.checked};
          if (!await h.preferences(prefs)) return;
          heading.textContent = prefs.name;
          picker.selectedOptions[0].textContent = prefs.name;
          name.defaultValue = prefs.name;
          if (name.value === submittedName) name.value = prefs.name;
          auto.defaultChecked = prefs.autoSync;
          h.editorChanged();
        },
          {kind:'primary'}), button('Remove PC from this device',h.remove,{kind:'danger'}))),
      pc.draft && settingsGroup('backup',node('h2', {}, 'Backup & reference'), row(
        button('Export configuration',h.backup), field('Restore configuration',file),
        button('Import backup', () => h.restore(file.files[0]))),
        node('h3', {}, 'PDF sections'), row(sections.map(([label]) => label)),
        button('Download PDF', () => h.pdf([...KINDS,'keyboard','ssh'].filter((_, i) => sections[i][1].checked)))));
  }
}

export function wakeInfo(pc,state,h) {
  const data = pc.wakeOnLan;
  const verified = state.connection === 'Online' && state.wakeChecked;
  return node('section',{id:'wake-on-lan-info',class:'stack'},
    data && notice((verified ? 'Last PC query' : 'Saved from the last successful check')+' · '+stamp(data.checked)),
    !data ? notice('Connect to the PC to check its wired Ethernet adapters.') :
      !data.adapters.length ? notice('No active physical Ethernet adapter was detected.') :
      data.adapters.map(adapter => node('div',{class:'item'},
        node('h3',{},adapter.interface),
        notice(adapter.supported === false ? 'Magic Packet wake is not supported.' : adapter.supported === null ?
          'Live driver status could not be verified.' : adapter.enabled ? 'Supported · Enabled' : 'Supported · Disabled'),
        adapter.source === 'saved' && notice('Last verified driver setting · ' + stamp(adapter.checked * 1000)),
        adapter.source === 'unverified' && adapter.profileMagic != null &&
          notice(adapter.profileMagic ? 'The saved Ethernet profile requests Magic Packet wake.' :
            'The saved Ethernet profile does not request Magic Packet wake.'),
        row(node('code',{},adapter.mac),
          button('Copy MAC',() => h.copy(adapter.mac)),
          button('Copy wakeonlan command',() => h.copy('wakeonlan ' + adapter.mac))))),
    notice('On your local network, send a Magic Packet (UDP port 9) from a phone app, router, shortcut or another device. Wake depends on BIOS or UEFI settings, the adapter, the PC power state and the network.'),
    notice('Away from home, use an authorized router or another online device on the local network to send the packet. Tailscale on a powered-off PC cannot receive it.'));
}

export function refreshSettingsHost(pc,state,h) {
  const tools=document.getElementById('secure-settings');
  if (pc && tools) secureSettings(tools,pc,state,h,()=>openGuide('https-and-compatibility'),'integrations');
  const notifications=document.getElementById('device-notifications');
  if(pc&&notifications)secureSettings(notifications,pc,state,h,()=>openGuide('https-and-compatibility'),'notifications');
  const menu=document.getElementById('navigation-settings');
  if (pc && menu) {
    const next=navigationSettings(pc,state,h,menu);
    if (menu!==next) {
      for (const input of menu.querySelectorAll('input')) {
        const replacement=next.querySelector('[data-section="'+CSS.escape(input.dataset.section)+'"]');
        if (replacement) replacement.checked=input.checked;
      }
      next.open=menu.open;
      menu.replaceWith(next);
    }
  }
  const host = document.getElementById('settings-host');
  if (!pc?.scopes.includes('configuration')) {
    if (host.firstChild) host.replaceChildren();
    return;
  }
  if (!host.firstChild) host.append(settingsGroup('wake',node('h2',{},'Wake-on-LAN (Ethernet)'),
    wakeInfo(pc,state,h)), ...hostSettings(h));
  const profileSection = host.querySelector('#profile-section');
  const components = state.components || pc.snapshot?.components;
  for (const option of profileSection.options) option.hidden = option.disabled = components?.[option.value] === false;
  if (profileSection.selectedOptions[0]?.disabled)
    profileSection.value = [...profileSection.options].find(option=>!option.disabled)?.value || '';
  profileSection.closest('.card').hidden = !profileSection.value;
  const savedAliases = host.querySelector('#saved-aliases');
  const editor = host.querySelector('#alias-editor');
  const offline = state.connection !== 'Online';
  const save = editor.querySelector('button.primary');
  if (save) save.disabled = offline;
  savedAliases.hidden = !editor.hidden || (!offline && !savedAliases.dataset.revision);
  const aliases = (pc.snapshot?.catalog?.targets || []).filter(target =>
    target.aliases?.length && (pc.scopes.includes('custom') || !target.target.startsWith('custom:')));
  const aliasKey = JSON.stringify(aliases);
  if (!savedAliases.hidden && savedAliases.dataset.revision !== aliasKey) {
    savedAliases.dataset.revision = aliasKey;
    savedAliases.replaceChildren(aliases.length ? aliasFields(aliases,target =>
      input(target.aliases.join(', '),{readOnly:true,onclick:event => event.currentTarget.select()})) :
      notice('No synchronized aliases are available.'));
  }
  for (const control of host.querySelectorAll('[data-host-command]')) {
    control.disabled = state.connection !== 'Online' ||
      (control.dataset.hostCommand === 'diagnostics' && !pc.scopes.includes('control'));
  }
}

function showHostStatus(info) {
  const componentNames = {
    displays:'Displays & HDR', audio:'System Audio', clipboard:'Clipboard', power:'Power',
    system:'System Controls', session:'Session Control', steam:'Steam Controls',
    'display-manager':'Display Manager Control', 'bcm-remote':'Remote', 'remote-streaming':'Remote Streaming',
    'remote-input':'Remote Input', decky:'Decky Plugin', 'controller-input':'Controller Input',
    keyboard:'Keyboard Shortcuts', ssh:'SSH Commands',
  };
  const components = {...info.components, 'controller-input':info.controllers};
  const serviceStates = {
    active:'Running', inactive:'Stopped', failed:'Failed', activating:'Starting', deactivating:'Stopping',
    reloading:'Reloading', maintenance:'Maintenance', refreshing:'Refreshing',
  };
  const services = (key,title) => {
    const records = info.services?.[key] || [];
    return records.length ? section(title,records.map(item => [
      node('span',{},item.unit, node('small',{class:'muted'},item.scope === 'user' ? 'User service' : 'System service')),
      serviceStates[item.state] || 'Unknown',
    ])) : null;
  };
  const wake = (info.controllerWake?.devices || []).filter(device => device.classification === 'Controller');
  const hostDevices = controllerDevices(info.controllerDevices);
  const wakeDevices = wake.filter(device => typeof device.id === 'string' &&
    device.present !== false && device.connected !== false).map(device => ({
    id: device.id, name: device.name, originalName: device.originalName || device.name,
    connection: device.connection, present: device.present !== false, classification: device.classification,
  }));
  const batteries = controllerBatteryEntries({
    controllerDevices: Array.isArray(info.controllerDevices) ? hostDevices : wakeDevices,
    controllerBatteries: info.controllerBatteries,
  });
  const cert = info.httpsCertificate;
  const certRows = cert ? [
    ['Mode', cert.automatic ? 'Automatic renewal' : 'Provided certificate'],
    ...(cert.expires ? [['Expires', cert.expires]] : []),
    ...(cert.outcome === 'failed' ? [['Last renewal', cert.message || 'Failed']] :
        cert.outcome === 'renewed' ? [['Last renewal', 'Renewed automatically']] : []),
  ] : [];
  const dialog = node('dialog',{id:'host-status-report',class:'card','aria-label':'Host status'},
    row(node('h2',{},'Host status'),button('Close',() => dialog.close())),
    node('div',{class:'host-status-details'},
      section('Components',Object.entries(componentNames).map(([key,label]) => [
        label, components[key] === false ? 'Not installed' : components[key] !== true ? 'Unknown' :
          info.componentEnabled?.[key] === false ? 'Installed · Disabled' :
          info.componentEnabled?.[key] === true ? 'Installed · Enabled' : 'Installed',
      ])),
      services('managed','Bazzite Companion services'),
      services('dependencies','System services'),
      batteries.length ? section('Controller batteries',batteries.map(item => [
        item.name,
        (item.battery ? batteryLevel(item.battery) : 'Battery level unavailable') +
          (item.unassociated ? ' · Unassociated reading' : '') +
          (isLowBattery(item.battery) ? ' · Low battery' : ''),
      ])) : null,
      certRows.length ? section('Local HTTPS certificate',certRows) : null,
      wake.length ? section('Wake on Controller',wake.map(item => [item.name,item.state])) : null));
  showDialog(dialog);

  function section(title,values) {
    return node('section',{},node('h3',{},title),node('dl',{},values.map(([label,value]) =>
      node('div',{},node('dt',{},label),node('dd',{},value)))));
  }
}

function aliasFields(targets,control) {
  return node('div',{class:'grid alias-fields'},targets.map(target => field(target.label,control(target))));
}

function hostSettings(h) {
  const aliasList = node('div',{id:'alias-editor',class:'stack',hidden:''});
  const aliasCheck = hostButton('Check aliases',checkAliases);
  const section = select([['controllers','Controllers'],['keyboard','Keyboard'],['displays','Display profiles']],
    'controllers',{id:'profile-section'});
  const profile = settingsDraft(input('',{type:'file',accept:'application/json,.json'}));
  function hostButton(label, callback, command = '') {
    const control = button(label,callback);
    control.dataset.hostCommand = command;
    return control;
  }
  return [
    settingsGroup('host',node('h2',{},'Host status'),
      row(hostButton('Check components and services',async event => {
        const info = await checkHost(event.currentTarget,h.hostInfo);
        if (info) showHostStatus(info);
      }), hostButton('Run diagnostics', h.diagnostics,'diagnostics'))),
    settingsGroup('aliases',node('h2',{},'Action aliases'),
      row(aliasCheck), node('div',{id:'saved-aliases',hidden:''}),aliasList),
    settingsGroup('profiles',node('h2',{},'Individual profiles'), field('Section',section),
      row(hostButton('Export from PC',() => h.profile(section.value)),
        field('Profile file',profile),hostButton('Import to PC',async () => {
          const file = profile.files[0];
          if (file && await bcmCompanion.ask('Replace this section on the PC with the selected profile?') &&
              await h.profile(section.value,file) && profile.files[0] === file) {
            profile.value = '';
            h.editorChanged();
          }
        }))),
  ];

  async function checkHost(control,request) {
    if (control.hasAttribute('aria-busy')) return;
    control.setAttribute('aria-busy','true');
    try {
      const result = await request();
      if (control.isConnected) return result;
    } finally { control.removeAttribute('aria-busy'); }
  }

  async function checkAliases() {
    if (!aliasList.hidden) {
      bcmCompanion.reveal(aliasList);
      return;
    }
    let data = await checkHost(aliasCheck,h.aliases);
    if (!data) return;
    const entries = new Map(data.targets.map(target => [target.id,settingsDraft(input(target.aliases[0]||'',{maxlength:64}))]));
    const saved = document.getElementById('saved-aliases');
    saved.hidden = true;
    saved.replaceChildren();
    delete saved.dataset.revision;
    aliasList.hidden = false;
    bcmCompanion.reveal(aliasList);
    aliasList.replaceChildren(aliasFields(data.targets,target => entries.get(target.id)),
      row(button('Save aliases',async () => {
        const submitted = new Map([...entries].map(([id,field]) => [id,field.value]));
        const changes = Object.fromEntries([...submitted].filter(([id,value]) => value !== entries.get(id).defaultValue)
          .map(([id,value]) => [id,value.trim()]));
        if (!Object.keys(changes).length) return;
        const updated = await h.saveAliases(data.revision,changes);
        if (!updated) return;
        data = updated;
        for (const target of updated.targets) {
          const field = entries.get(target.id);
          if (!field) continue;
          const saved = target.aliases[0] || '';
          field.defaultValue = saved;
          if (field.value === submitted.get(target.id)) field.value = saved;
        }
        h.editorChanged();
      },{kind:'primary'}),button('Fill default aliases',() => {
        for (const target of data.targets) {
          const field = entries.get(target.id);
          if (field) field.value = target.defaultAlias || '';
        }
        h.editorChanged();
      }),button('Close',async () => {
        if (settingsHaveDrafts(aliasList) && !await bcmCompanion.ask('Discard unsaved alias edits?')) return;
        aliasList.hidden = true;
        aliasList.replaceChildren();
        aliasCheck.focus();
        h.editorChanged();
      })));
  }
}

export function conflictPage(conflicts, h) {
  const choices = new Map();
  function value(data) {
    return node('pre', {}, data === undefined ? '(Deleted)' : JSON.stringify(data, null, 2));
  }
  return node('div', {class:'stack'}, title('Sync Conflict', 'Choose what to keep for each item changed on both devices.'),
    conflicts.map(item => card(node('h2', {}, item.key),
      grid(node('div', {}, node('h3', {}, 'This device'), value(item.local)), node('div', {}, node('h3', {}, 'PC'), value(item.remote))),
      field('Keep', select([['','Choose a version'],['phone','This device'],['pc','PC']], '', {onchange:e => choices.set(item.key,e.target.value)})))),
    row(button('Apply choices and sync', () => h.resolve(Object.fromEntries(choices)), {kind:'primary'}), link('Back to dashboard','dashboard')));
}
