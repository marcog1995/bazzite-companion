import {KINDS, LABELS, KEYS, MODIFIERS, equal, mergeDisplayEdit, localId, destinations, quickChoices, quickAccess, searchActions, favoriteEntries} from './model.js';
import './display-layout.js';
import {secureSettings} from './notifications.js';
import './companion.js';
import {filePanels} from './file-transfer.js';
import {textEdit} from './streaming-keyboard.js';

const paths = {
  ...bcmCompanion.paths,
  copy:'M8 8h12v13H8z M16 8V3H4v13h4',
  cut:'M5 4l14 16M19 4 5 20 M7 18a3 3 0 1 1-3-3m13 3a3 3 0 1 0 3-3',
  'paste-device':'M5 3h8v14H5z M16 12h6m-3-3 3 3-3 3 M8 14h2',
  volume:'M4 10v4m4-8v12m4-15v18m4-13v8m4-6v4',
  'copy-device':'M11 3h8v14h-8z M2 12h6m-3-3 3 3-3 3 M14 14h2',
  'function-bar':'M2 7h20v10H2z M7 10v4m5-4v4m5-4v4',
  'quick-menu':'M6 4a2 2 0 1 0 0 4 2 2 0 0 0 0-4z M18 4a2 2 0 1 0 0 4 2 2 0 0 0 0-4z M6 16a2 2 0 1 0 0 4 2 2 0 0 0 0-4z M18 16a2 2 0 1 0 0 4 2 2 0 0 0 0-4z',
  grip:'M9 5h.01M15 5h.01M9 12h.01M15 12h.01M9 19h.01M15 19h.01',
  collapse:'M5 12h14',
  up:'M12 19V5m-6 6 6-6 6 6',
  down:'M12 5v14m-6-6 6 6 6-6',
  left:'M19 12H5m6-6-6 6 6 6',
  right:'M5 12h14m-6-6 6 6-6 6',
  'zoom-in':'M15 15l6 6M10 3a7 7 0 1 0 0 14 7 7 0 0 0 0-14z M7 10h6m-3-3v6',
  'zoom-out':'M15 15l6 6M10 3a7 7 0 1 0 0 14 7 7 0 0 0 0-14z M7 10h6',
  mouse:'M7 3h10a3 3 0 0 1 3 3v12a3 3 0 0 1-3 3H7a3 3 0 0 1-3-3V6a3 3 0 0 1 3-3z M12 3v7M4 10h16',
  touch:'M9 12V5a2 2 0 0 1 4 0v7l1-2q2-1 3 2 4-1 4 3l-2 6H8l-5-7q0-3 3-2l3 3',
  enter:'M20 5v9H4m5-5-5 5 5 5',
  backspace:'M8 5h13v14H8L2 12z M12 9l6 6m0-6-6 6',
  undo:'M9 5 3 11l6 6M3 11h11a6 6 0 0 1 6 6',
  redo:'M15 5l6 6-6 6m6-6H10a6 6 0 0 0-6 6',
  'select-all':'M3 3h5m8 0h5v5m0 8v5h-5m-8 0H3v-5M3 8V3 M7 7h10v10H7z',
  stats:'M3 20h18M6 16V9m6 7V4m6 12v-5',

  Pause:'M7 4h3v16H7z M14 4h3v16h-3z',
  Previous:'M5 5v14 M19 5 8 12l11 7z',
  Next:'M19 5v14 M5 5l11 7-11 7z',
  warning:'M12 3 2 21h20L12 3zm0 6v5m0 3v.2',
  guide:'M12 6Q7 2 2 5v15q5-3 10 1 5-4 10-1V5q-5-3-10 1v15',
  dashboard:'M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z',
  keyboard:'M4 5h16a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2Z M6 9h1m3 0h1m3 0h1m3 0h1M6 13h1m3 0h1m3 0h1m3 0h1M8 16h8',
  keycap:'M5 3h14a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2Z M7.5 6h9a1 1 0 0 1 1 1v7a1 1 0 0 1-1 1h-9a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1Z M10 10.5h4',
  command:'M15 6v12a3 3 0 1 0 3-3H6a3 3 0 1 0 3 3V6a3 3 0 1 0-3 3h12a3 3 0 1 0-3-3',
  activity:'M22 12h-4l-3 9L9 3l-3 9H2',
  clipboard:'M9 5H6a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7a2 2 0 0 0-2-2h-3 M10 3h4a1 1 0 0 1 1 1v3H9V4a1 1 0 0 1 1-1Z M8 12h8m-8 4h6',
  microphone:'M9 5a3 3 0 0 1 6 0v7a3 3 0 0 1-6 0z M6 11v1a6 6 0 0 0 12 0v-1 M12 18v4m-4 0h8',
  'remote-input':'M5 5a2 2 0 0 1 2-2h10a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2z M8 8h.01m4 0h.01m4 0h.01M8 12h.01m4 0h.01m4 0h.01',
  'view-controls':'M15 15l6 6M10 3a7 7 0 1 0 0 14 7 7 0 0 0 0-14z',
  fullscreen:'M9 3H3v6m12-6h6v6M3 15v6h6m12-6v6h-6',
  clear:'M6 6l12 12M18 6 6 18',
  stop:'M6 6h12v12H6z',
  'input-stop':'M7 5h10a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2z',
  'input-device':'M8 2h8a2 2 0 0 1 2 2v16a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2z M10 5h4M11 19h2',
  pointer:'M5 3l14 11-7 1-3 6z',
  'mouse-left':'M12 3a7 7 0 0 0-7 7v4a7 7 0 0 0 14 0v-4a7 7 0 0 0-7-7z M12 3v8H5m7 0h7',
  'mouse-right':'M12 3a7 7 0 0 0-7 7v4a7 7 0 0 0 14 0v-4a7 7 0 0 0-7-7z M12 3v8H5m7 0h7',
  gear:'M10 3h4l.6 2.4 1.5.9 2.4-.7 2 3.5-1.8 1.7v1.9l1.8 1.7-2 3.5-2.4-.7-1.5.9-.6 2.4h-4l-.6-2.4-1.5-.9-2.4.7-2-3.5 1.8-1.7v-1.9L3.5 9.1l2-3.5 2.4.7 1.5-.9L10 3Z M15 12a3 3 0 1 1-6 0 3 3 0 0 1 6 0Z',
  plus:'M12 5v14M5 12h14',
  edit:'m4 16 11-11 4 4L8 20H4z M13 7l4 4',
  move:'M12 3v18M3 12h18 M9 6l3-3 3 3m-6 12 3 3 3-3 M6 9l-3 3 3 3m12-6 3 3-3 3',
  minimize:'M3 5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5Z M12 12h7v5h-7z',
  expand:'M12 5v14M5 12h14',
  star:'m12 2 3 6 7 1-5 5 1 7-6-3-6 3 1-7-5-5 7-1z',
};
const SVG = 'http://www.w3.org/2000/svg';

export function node(tag, attrs = {}, ...children) {
  const part = document.createElement(tag);
  for (const [key, val] of Object.entries(attrs)) {
    if (key.startsWith('on')) part.addEventListener(key.slice(2), val);
    else if (['checked','disabled','selected','open','value','required'].includes(key)) part[key] = val;
    else if (val != null && val !== false) part.setAttribute(key, val);
  }
  part.append(...children.flat(Infinity).filter(x => x != null && x !== false));
  return part;
}

function svg(tag, attrs) {
  const element = document.createElementNS(SVG, tag);
  for (const [key, value] of Object.entries(attrs)) element.setAttribute(key, value);
  return element;
}

export function icon(section) {
  const pic = svg('svg', {viewBox:'0 0 24 24', class:'icon', fill:'none', stroke:'currentColor',
    'stroke-width':1.65, 'stroke-linecap':'round', 'stroke-linejoin':'round', 'aria-hidden':'true'});
  pic.append(svg('path', {d:paths[section]}));
  if(section==='mouse-left'||section==='mouse-right')pic.append(svg('path',{fill:'currentColor',stroke:'none',
    d:section==='mouse-left'?'M12 3a7 7 0 0 0-7 7v1h7z':'M12 3a7 7 0 0 1 7 7v1h-7z'}));
  return pic;
}

function glyph(pc, kind, token) {
  const pic = svg('svg', {viewBox:'0 0 32 32', class:'glyph', fill:'none', stroke:'currentColor',
    'stroke-width':2, role:'img', 'aria-label':token});
  const shapes = pc.snapshot.glyphs[kind]?.[token] || [['t', token]];
  for (const [type, ...p] of shapes) {
    if (type === 'r') pic.append(svg('rect', {x:p[0], y:p[1], width:p[2], height:p[3], rx:2}));
    if (type === 'c') pic.append(svg('circle', {cx:p[0], cy:p[1], r:p[2]}));
    if (type === 'l') pic.append(svg('line', {x1:p[0], y1:p[1], x2:p[2], y2:p[3]}));
    if (type === 'p') pic.append(svg('polygon', {points:p.join(' ')}));
    if (type === 't') {
      const t = svg('text', {x:16, y:19, 'text-anchor':'middle', 'font-size':String(p[0]).length > 2 ? 8 : 13,
        stroke:'none', fill:'currentColor', 'font-weight':700});
      t.textContent = p[0]; pic.append(t);
    }
  }
  return pic;
}

function button(label, fn, options = {}) {
  const {kind = '', disabled = false, symbol, id, title} = options;
  return node('button', {id, class:'btn ' + kind+(!label&&symbol?' icon-only':''), disabled, hidden:options.hidden, type:'button', title, 'aria-pressed':options['aria-pressed'], 'aria-label':options['aria-label']||(!label?title:undefined), onclick:fn}, symbol && icon(symbol), label);
}
function link(label, route) { return node('a', {class:'btn', href:'#' + route}, paths[route] && icon(route), label); }
function card(...children) { return node('section', {class:'card stack'}, children); }
function row(...children) { return node('div', {class:'toolbar'}, children); }
function grid(...children) { return node('div', {class:'grid'}, children); }
function field(label, control) { return node('label', {class:'field'}, label, control); }
function check(label, checked) {
  const input = node('input', {type:'checkbox', checked});
  return [node('label', {class:'check'}, input, label), input];
}
function input(value = '', props = {}) { return node('input', {value, autocomplete:'off', ...props}); }
function select(values, selected, attrs = {}) {
  return node('select', attrs, values.map(entry => {
    const [value, label] = Array.isArray(entry) ? entry : [entry, entry];
    return node('option', {value, selected:value === selected}, label);
  }));
}
function title(name, description) {
  return node('div', {class:'page-title'}, node('h1', {}, name), description && node('p', {}, description));
}
function notice(text) { return node('p', {class:'small muted'}, text); }
function stamp(value) { return value ? new Date(value).toLocaleString(undefined, {dateStyle:'medium',timeStyle:'short'}) : 'Never'; }
function status(text, appearance = '') { return node('span', {class:'pill ' + appearance}, text); }

export function permittedSection(id,pc,state,streaming) {
  if (['dashboard','settings','guide'].includes(id)) return true;
  if (!pc) return false;
  const scopes = pc.scopes;
  const components = state.components || pc.snapshot?.components;
  const enabled = state.componentEnabled || pc.snapshot?.componentEnabled;
  if (enabled?.['bcm-remote'] === false || enabled?.[id] === false) return false;
  if (id === 'streaming') return streaming && scopes.includes('streaming') && enabled?.['remote-streaming'] !== false &&
    components?.['remote-streaming'] !== false;
  if (id === 'clipboard') return clipboardAvailable(pc,state);
  if (id === 'virtual-pad') return padAllowed(pc,state);
  if (id === 'remote-input') return remoteInputAvailable(pc,state);
  if (id === 'shortcuts' || id === 'devices-wake' || id === 'controllers') {
    const {controllers,keyboard} = shortcutAvailability(components,enabled);
    return scopes.includes('configuration') && (controllers || (id==='shortcuts' && keyboard));
  }
  if (id === 'file-transfer') return scopes.includes('file-transfer') && state.fileTransfer === true && enabled?.[id] !== false;
  if (id === 'actions') return actionGroups(pc,state).some(group => group.id !== 'aliases');
  return scopes.includes('configuration') && (!components||components[id]);
}

export function clipboardAvailable(pc,state) {
  const components=state.components || pc?.snapshot?.components;
  return Boolean(pc?.scopes.includes('clipboard') &&
    (state.componentEnabled || pc.snapshot?.componentEnabled)?.['remote-clipboard'] !== false &&
    (components?.clipboard ?? state.clipboard ?? true));
}

function remoteInputAvailable(pc,state) {
  return Boolean(pc?.scopes.includes('remote-input') &&
    (state.componentEnabled || pc.snapshot?.componentEnabled)?.['remote-input'] !== false &&
    (state.components || pc.snapshot?.components)?.['remote-input'] === true);
}

function actionGroups(pc,state) {
  if (!pc) return [];
  const components = state.components || pc.snapshot?.components;
  const enabled = state.componentEnabled || pc.snapshot?.componentEnabled;
  const groups = (state.actionGroups || pc.snapshot?.catalog?.groups || []).map(group => ({...group,
    entries:group.entries.filter(action => action.installed !== false &&
      (!action.custom || pc.scopes.includes('custom')) &&
      enabled?.[action.component === 'clipboard' ? 'remote-clipboard' : action.component] !== false &&
      (action.clipboard || action.component === 'clipboard' ? clipboardAvailable(pc,state) :
        pc.scopes.includes('control') && components?.[action.component] !== false)),
  })).filter(group => group.entries.length);
  const power = groups.find(group => group.id === 'power');
  if (power && powerControlsAvailable(pc,state)) {
    power.entries.push({id:'power-6e6b05797cdd',name:'Sleep Timer',component:'power',
      shortCommand:'SleepTimer',runnable:true,openTimer:true});
  }
  return bcmCompanion.actionGroups(groups);
}

export function hasSearchableActions(pc,state) {
  return actionGroups(pc,state).length > 0;
}

function navigationChoices(pc,state,streaming) {
  const pages=Object.fromEntries(quickChoices(id=>permittedSection(id,pc,state,streaming))
    .map(id=>[id,destinations[id]]));
  if (pages.actions) for (const group of actionGroups(pc,state)) {
    if (group.id==='aliases') continue;
    pages['category:'+group.id]={name:group.title,category:group.id,
      icon:group.id==='displays'?'display-actions':Object.hasOwn(paths,group.id)?group.id:actionIcon(group.entries[0])};
  }
  return pages;
}

function displayPickerAvailable(pc,state){
  return pc?.scopes.includes('control')&&permittedSection('displays',pc,state,false);
}

function quickPages(pages,pc,state) {
  pages=Object.fromEntries(Object.entries(pages).map(([id,entry])=>[id,{...entry,
    group:entry.category?'Action Categories':entry.dialog?'Quick Controls':'Application Menus',
    name:entry.category||entry.dialog?entry.name:
      (id==='displays'?'Display':id==='keyboard'?'Keyboard Shortcuts':entry.name)}]));
  if(pages.streaming)pages['start-streaming']={name:'Start Streaming',group:'Quick Controls',icon:'start-streaming'};
  if(pages['file-transfer'])pages['file-transfer-menu']={name:'File Transfer Menu',group:'Application Menus',icon:'file-transfer-menu',target:'file-transfer'};
  if(pages['file-transfer'])pages['file-transfer']={name:'File Transfer',icon:'file-transfer',picker:true,group:'Quick Controls'};
  if(pc?.scopes.includes('automation'))pages.launcher={name:'Apps & Automation',icon:'automation',category:'launcher',group:'Action Categories'};
  if(pc&&audioControlsAvailable(pc,state)){
    pages['audio-output']={name:'Select Audio',icon:'audio',picker:true,group:'Quick Controls'};
    pages['system-volume']={name:'System Volume',icon:'volume',span:'full',inline:true,group:'Quick Controls'};
  }
  if(displayPickerAvailable(pc,state))
    pages['display-profile']={name:'Select Display',icon:'select-display',picker:true,group:'Quick Controls'};
  if(pc?.scopes.includes('automation'))
    pages['app-launcher']={name:'App Launcher',icon:'launcher',picker:true,group:'Quick Controls'};
  if(powerControlsAvailable(pc,state))
    pages['sleep-timer']={name:'Sleep Timer',icon:'timer',picker:true,group:'Quick Controls'};
  return pages;
}

function menuPages(pages) {
  return Object.keys(pages).filter(id=>Object.hasOwn(destinations,id)&&!pages[id].dialog&&!pages[id].category);
}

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
  navigation.replaceChildren(...sections.map(id =>
    node('a', {href:'#' + id, 'aria-current':route === id ? 'page' : null,
      onclick:() => { if (!matchMedia('(min-width: 1000px)').matches) document.getElementById('mobile-menu').open = false; }}, icon(id), destinations[id].name)));

}

const streamingModeNotes={
  'touch-mode':{
    directPointer:'One finger moves the PC pointer directly. Tap for left-click, double-tap for double-click, hold then slide to drag. Two-finger tap right-clicks; two-finger slide scrolls.',
    mouseRelative:'Slide to move the PC pointer like a trackpad. Tap to click, quick double-tap and hold or hold then slide to drag. Hold or two-finger tap for right-click; two-finger slide scrolls.',
    touch:'Send native touch contacts to the PC. Tap, swipe and use multiple fingers as supported by the host application.',
    localCursor:'Slide to move a client-side cursor and the PC pointer together. Use the same tap, drag, right-click and scroll gestures as Trackpad.',
    pointAndDrag:'Tap to place the PC pointer and click; slide to drag immediately. Two-finger tap right-clicks; two-finger slide scrolls.'},
  'mouse-mode':{
    follow:'Move the PC pointer to the matching video position. Click, drag and scroll normally.',
    relative:'Send relative mouse movement. Click, drag and scroll normally; use Lock Mouse for continuous movement in games.',
    localCursor:'Move a client-side cursor and the PC pointer together. Click, drag and scroll normally.',
    pointAndDrag:'Click to position the PC pointer; move with a button held to drag. Scroll normally.'},
  cursor:{auto:'Hide the browser pointer and use the cursor included in the PC capture, when available.',
    browser:'Show the browser pointer over the video. The captured PC cursor may also be visible.'}
};
export function streamingInputNotes(content){
  for(const [id,notes] of Object.entries(streamingModeNotes)){
    const field=content.querySelector('#streaming-'+id);
    const note=content.querySelector('#streaming-'+id+'-note');
    if(field&&note){
      note.textContent=notes[field.value]||'';
      if(id==='touch-mode'&&['mouseRelative','localCursor','pointAndDrag'].includes(field.value))
        note.textContent+=' Three-finger swipe opens or closes the keyboard.';
    }
  }
  content.querySelector('#streaming-pointer-offset-settings').hidden=content.querySelector('#streaming-touch-mode').value!=='directPointer';
  content.querySelector('#streaming-pointer-offset-value').textContent=content.querySelector('#streaming-pointer-offset').value+' CSS px';
}

export function selectStreamSection(content,sectionId){
  const picker=content?.querySelector('#streaming-settings-section');
  if(!picker)return;
  const tabs=[...picker.querySelectorAll('[role=tab]')];
  if(!tabs.length)return;
  const target=tabs.find(tab=>tab.dataset.section===sectionId)||tabs[0];
  const activeId=target.dataset.section;
  const changed=picker.dataset.value!==activeId;
  picker.dataset.value=activeId;
  for(const tab of tabs){
    const selected=tab===target;
    tab.setAttribute('aria-selected',String(selected));
    tab.tabIndex=selected?0:-1;
  }
  for(const section of content.querySelectorAll('[data-stream-section]'))
    section.hidden=section.dataset.streamSection!==activeId;
  if(changed)picker.dispatchEvent(new Event('stream-section-change',{bubbles:true}));
  const tab=target.getBoundingClientRect(),bar=picker.getBoundingClientRect();
  const offset=picker.scrollLeft+tab.left-bar.left;
  if(offset+tab.width+3<=bar.width)picker.scrollLeft=0;
  else picker.scrollLeft+=Math.min(0,tab.left-bar.left-3)+Math.max(0,tab.right-bar.right+3);
}

export function collapseStreamingDetails(content){
  if(!content)return;
  for(const detail of content.querySelectorAll('details'))detail.open=false;
}

export function streamingSettingsMode(content,active){
  streamingInputNotes(content);
  const picker=content.querySelector('#streaming-settings-section');
  if(picker.dataset.live===String(active))return;
  const choices=[...content.querySelectorAll('[data-stream-section]')].map(section=>[section.dataset.streamSection,section.dataset.streamLabel])
    .filter(([id])=>active||!['keyboard','view','audio'].includes(id));
  picker.replaceChildren(...choices.map(([id,label])=>node('button',{
    type:'button',class:'stream-section-tab',role:'tab','data-section':id,'aria-selected':'false',tabindex:'-1',
    onclick:()=>selectStreamSection(content,id),
  },label)));
  picker.dataset.live=String(active);
  collapseStreamingDetails(content);
  selectStreamSection(content,'display');
  for(const id of ['gamepad','show-stats','retry-video','apply-display','apply-layout','apply-quality','live-display-note'])
    content.querySelector('#streaming-'+id).hidden=!active;
  if(!active)for(const id of ['lock-mouse','send-keycode'])content.querySelector('#streaming-'+id).hidden=true;
  content.querySelector('#streaming-quality-note').textContent=active?
    'Select Apply and Restart to change the active video. Automatic bitrate is a recommendation.':
    'Video settings apply when the stream starts. Automatic bitrate is a recommendation.';
}
export function streamingStage(h) {
  const controls=node('section',{id:'streaming-controls',hidden:'','aria-label':'Streaming Settings'},
    node('div',{class:'streaming-control-panel'},
      node('div',{class:'toolbar spread'},node('h2',{},'Streaming Settings'),
        button('Close',h.closeControls,{id:'streaming-settings-close'})),
      node('div',{id:'streaming-active-quality'})));
  const miniControls=node('div',{id:'streaming-mini-controls',class:'streaming-mini-controls',hidden:'','aria-label':'Minimized stream controls'},
    node('button',{id:'streaming-mini-expand',class:'streaming-mini-btn',type:'button','aria-label':'Expand stream',title:'Expand',onclick:h.expand},
      icon('fullscreen')),
    node('button',{id:'streaming-mini-hide',class:'streaming-mini-btn',type:'button','aria-label':'Hide Mini Player',title:'Hide Mini Player',onclick:h.hide},icon('minimize')),
    node('button',{id:'streaming-mini-close',class:'streaming-mini-btn danger',type:'button','aria-label':'Stop Streaming',title:'Stop Streaming',onclick:h.stop},
      icon('stop')));
  return node('section',{id:'streaming-stage',hidden:'','aria-label':'Remote Streaming'},
    node('div',{id:'streaming-viewer'},
      node('video',{id:'streaming-pip-video',class:'streaming-pip-video',playsinline:'',muted:'',autoplay:'','aria-hidden':'true'}),
      node('div',{id:'streaming-pan',hidden:'','aria-label':'Drag to move the local view'})),
    miniControls,
    node('div',{id:'streaming-poor',role:'status',hidden:''},icon('warning'),'Connection quality'),
    node('pre',{id:'streaming-statistics',hidden:'','aria-label':'Statistics'}),
    node('p',{id:'streaming-live-status',class:'streaming-live-status',role:'status'}),
    node('div',{id:'streaming-controls-shield',hidden:'','aria-hidden':'true'}),
    node('div',{id:'streaming-controls-area'},
      node('button',{id:'streaming-controls-toggle',class:'streaming-float-button',type:'button','aria-label':'Streaming controls',
        'aria-expanded':'false'},icon('quick-menu')),
      node('section',{id:'streaming-shortcuts',class:'floating-quick-menu',hidden:'','aria-label':'Quick Menu'}),
      node('section',{id:'streaming-function-bar',class:'function-bar',hidden:'','aria-label':'Function Bar'}),
      node('section',{id:'streaming-secondary',class:'streaming-popover',hidden:''}),controls));
}

export function streamingPage(h) {
  const displayArea=node('div',{class:'stack'},
    field('Display Area',select([['full','Full Screen'],['safe','Safe Area (Recommended)'],['custom','Custom']],'safe',
      {id:'streaming-area-mode','aria-describedby':'streaming-area-note',onchange:()=>h.displayArea?.()})),
    node('p',{id:'streaming-area-note',class:'small muted'}),
    node('div',{id:'streaming-area-custom',hidden:true},
      node('p',{id:'streaming-area-orientation',class:'small muted'}),
      ...['top','bottom','left','right'].map(side=>node('div',{class:'display-area-margin'},
        node('label',{for:'streaming-area-'+side},side[0].toUpperCase()+side.slice(1)),
        input('0',{id:'streaming-area-'+side,type:'range',min:0,max:0,step:1,
          oninput:event=>h.displayArea?.(side,event.target.value,false),onchange:event=>h.displayArea?.(side,event.target.value)}),
        input('0',{id:'streaming-area-'+side+'-number',type:'number',inputmode:'numeric',min:0,max:0,step:1,
          'aria-label':side+' margin in CSS pixels',onchange:event=>h.displayArea?.(side,event.target.value)}))),
      button('Reset Margins',()=>h.displayArea?.('reset'))),
    node('details',{id:'streaming-area-details',ontoggle:h.preview},node('summary',{},'Display Area Preview'),
    node('div',{class:'display-area-preview'},
      node('div',{id:'streaming-area-preview','aria-hidden':'true'},node('div')),
      node('p',{id:'streaming-area-size',class:'small muted'}))));
  const option = (label,id,choices,initial,fields) => {
    const manual = node('div',{class:'streaming-manual',hidden:''},fields.map(([name,caption,value,min,step])=>
      field(caption,node('input',{id:'streaming-'+name,type:'number',inputmode:step===1?'numeric':'decimal',
        value,min,step,required:true,onchange:h.qualityChanged}))));
    const picker = select([...choices,['custom','Custom']],initial,{id:'streaming-'+id,onchange:()=>{
      manual.hidden = picker.value !== 'custom';
      h.qualityChanged?.();
    }});
    return node('div',{class:'field'},field(label,picker),manual);
  };
  const quality = node('fieldset', {id:'streaming-quality'}, node('legend',{},'Stream Quality'),
    node('div', {class:'streaming-options'},
      option('Stream Resolution','size',[['display','Match Display'],['auto','Automatic'],['720p','720p'],['1080p','1080p'],['1440p','1440p'],['4k','4K']],
        '720p',[['width','Width',1920,128,2],['height','Height',1080,128,2]]),
      option('Stream FPS','fps',[30,45,60,90,120,144].map(v=>[String(v),v+' FPS']),'30',[['rate','FPS',60,2,1]]),
      option('Bitrate','bitrate',[['auto','Automatic'],...[2,4,8,12,20].map(v=>[String(v*1000),v+' Mbps'])],
        '4000',[['mbps','Mbps',15,.001,.001]])),
    node('p',{id:'streaming-measurements',class:'small muted',hidden:''}),
    node('p',{id:'streaming-decoder-note',class:'small',role:'status',hidden:''}),
    node('p',{id:'streaming-quality-error',class:'small',role:'alert',hidden:''}),
    button('Apply and Restart',h.quality,{id:'streaming-apply-quality'}));
  const settingsContent=node('div',{id:'streaming-settings-content',class:'stack'});
  const sections=[
    ['display','Display',[
      node('section',{id:'streaming-display-group',class:'streaming-group','aria-label':'Display Settings'},
        field('Display Source',select([['physical','Physical Display'],['virtual','Virtual Display']],'physical',
          {id:'streaming-virtual','aria-describedby':'streaming-virtual-note',onchange:h.configuration})),
        node('label',{class:'field',id:'streaming-config-label'},'Display Configuration',
          select([['adaptive','Adaptive Streaming'],['current','Current Configuration'],['profile','Display Profile']],
            'current',{id:'streaming-configuration',onchange:h.configuration})),
        node('label',{class:'field',id:'streaming-profile-label',hidden:''},'Display Profile',
          select([['','Select a profile']],'',{id:'streaming-profile',onchange:h.configuration})),
        node('details',{id:'streaming-display-settings'},
          node('summary',{},'Display Settings',node('small',{id:'streaming-settings-summary'})),
        node('div',{id:'streaming-virtual-options',class:'stack',hidden:''},
          field('Display Resolution',select([['auto','Match Device'],['720p','1280 × 720'],['1080p','1920 × 1080'],
            ['1440p','2560 × 1440'],['4k','3840 × 2160'],['custom','Custom Resolution']],'auto',
            {id:'streaming-virtual-size',onchange:h.configuration}))),
        displayArea,
        node('div',{id:'streaming-virtual-details',class:'stack',hidden:''},
          node('div',{id:'streaming-virtual-custom',class:'grid',hidden:''},
            field('Width',input('1920',{id:'streaming-virtual-width',type:'number',min:128,max:3840,step:2,onchange:h.configuration})),
            field('Height',input('1080',{id:'streaming-virtual-height',type:'number',min:128,max:3840,step:2,onchange:h.configuration}))),
          field('Orientation',select([['auto','Automatic'],['landscape','Landscape'],['portrait','Portrait']],'auto',
            {id:'streaming-orientation',onchange:h.configuration})),

          node('fieldset',{class:'stack',id:'streaming-scale-settings'},node('legend',{},'Scale'),
            node('div',{class:'streaming-range-row'},
              button('−',()=>h.scale?.(Number(document.getElementById('streaming-virtual-scale').value)-5),{'aria-label':'Decrease scale'}),
              input('100',{id:'streaming-virtual-scale',type:'range',min:50,max:300,step:5,'aria-label':'Virtual Display scale',
                oninput:event=>h.scale?.(Number(event.target.value))}),
              button('+',()=>h.scale?.(Number(document.getElementById('streaming-virtual-scale').value)+5),{'aria-label':'Increase scale'}),
              node('output',{id:'streaming-virtual-scale-value',for:'streaming-virtual-scale'},'100%')),
            node('div',{class:'sp-presets'},...[100,125,150,175,200].map(value=>button(value+'%',()=>h.scale?.(value)))),
            node('div',{class:'small muted'},node('div',{id:'streaming-virtual-resolution'}),node('div',{id:'streaming-logical-resolution'}))),
          field('Display Refresh Rate',select([60,90,120,144,165].map(hz=>[String(hz),hz+' Hz']),'60',{id:'streaming-virtual-refresh',onchange:h.configuration})),
        )),
        node('p',{id:'streaming-virtual-note',class:'small muted'}),
        node('p',{id:'streaming-layout-note',class:'small muted',role:'status'}),
        node('label',{class:'field',id:'streaming-display-label'},'Physical Display',
          select([['','Automatic (primary display)']],'',{id:'streaming-display',onchange:h.display})),
        button('Apply and Restart',h.quality,{id:'streaming-apply-display'}),
        node('p',{id:'streaming-live-display-note',class:'small muted'},'Applies Display Area, resolution, refresh rate and scale by restarting the stream.')),
      node('section',{id:'streaming-layout-group',class:'streaming-group',hidden:true,'aria-label':'Streaming Profile'},
        node('h3',{class:'streaming-group-title'},'Streaming Profile'),
        node('label',{id:'streaming-physical-mode',class:'field',hidden:true},'Physical Displays',
          select([['off','Turn Off'],['keep','Keep Current Layout'],['custom','Custom Layout']],'keep',{id:'streaming-isolate',onchange:h.configuration})),
        node('p',{id:'streaming-physical-description',class:'small muted'}),
        node('div',{id:'streaming-custom',hidden:true},
          row(node('strong',{},'Profile'),
            button('',()=>h.editProfile(''),{id:'streaming-create',symbol:'plus',title:'New streaming profile'}),
            button('',()=>h.editProfile(document.getElementById('streaming-custom-profile').value),
              {id:'streaming-edit',symbol:'edit',title:'Edit streaming profile'})),
          select([], '',{id:'streaming-custom-profile','aria-label':'Streaming Profile',onchange:h.configuration}),
          node('p',{id:'streaming-custom-warning',class:'small',role:'status'})),
        node('details',{id:'streaming-layout-preview',hidden:true,ontoggle:h.preview},
          node('summary',{},'Layout Preview',node('small',{id:'streaming-layout-summary'})),
          svg('svg',{id:'streaming-layout-svg',class:'sp-map sp-map-compact','aria-label':'Planned layout'}),
          node('p',{id:'streaming-layout-info',class:'small'}),
          node('p',{id:'streaming-layout-detail',class:'small'})),
        node('div',{id:'streaming-live-layout-bar',class:'stack',hidden:true},
          button('Apply Layout',h.applyLayout,{id:'streaming-apply-layout',kind:'primary',disabled:true}),
          node('p',{id:'streaming-live-layout-status',class:'small muted',role:'status'})))]],
    ['video','Video & Quality',[quality,node('p',{id:'streaming-quality-note',class:'small muted'}),
      button('Statistics',()=>h.command?.('stats'),{id:'streaming-show-stats'}),
      button('Retry video',h.retryVideo,{id:'streaming-retry-video'}),
      node('p',{id:'streaming-settings-status',class:'small',role:'status'}),
      node('p',{id:'streaming-diagnostic-values',class:'small',role:'status'})]],
    ['floating','Floating Controls',[field('Default Control Interface',select([['menu','Quick Menu'],['bar','Function Bar']],'menu',{id:'streaming-default-interface',onchange:event=>h.defaultInterface?.(event.target.value)})),
      field('Long Press Action',select([['menu','Open Quick Menu'],['bar','Open Function Bar'],['keyboard','Open Keyboard'],['gamepad','Open Gamepad'],['app-launcher','Open App Launcher'],['favorite-actions','Open Actions'],['audio-output','Open Select Audio'],['file-transfer','Open File Transfer'],['none','None']],
        'bar',{id:'streaming-long-press',onchange:event=>h.longPress?.(event.target.value)})),
      node('strong',{class:'small muted'},'Customization'),
      button('Edit Quick Menu',()=>h.editFloating?.('quick')),
      button('Edit Function Bar',()=>h.editFloating?.('bar')),
      node('hr',{class:'floating-divider'}),button('Reset Position',()=>h.resetPosition?.())]],
    ['mouse','Mouse & Touch',[
      field('Touchscreen',select([['mouseRelative','Trackpad'],['directPointer','Direct Pointer'],['pointAndDrag','Point and Drag'],['localCursor','Local Cursor']],'mouseRelative',
        {id:'streaming-touch-mode',onchange:event=>h.inputMode?.('touchMode',event.target.value)})),
      node('p',{id:'streaming-touch-mode-note',class:'small muted'}),
      node('div',{id:'streaming-pointer-offset-settings',class:'stack'},
        field('Pointer Offset',input('24',{id:'streaming-pointer-offset',type:'range',min:0,max:60,step:2,
          oninput:event=>h.inputMode?.('pointerOffset',Number(event.target.value))})),
        row(node('output',{id:'streaming-pointer-offset-value',for:'streaming-pointer-offset'},'24 CSS px'),
          button('Reset',()=>h.inputMode?.('pointerOffset',24),{'aria-label':'Reset Pointer Offset'})),
        notice('Position the PC pointer above your finger. The offset decreases near the visible edges.')),
      field('Physical Mouse & Trackpad',select([['follow','Absolute Pointer'],['relative','Relative Mouse'],['localCursor','Local Cursor']],'follow',
        {id:'streaming-mouse-mode',onchange:event=>h.inputMode?.('mouseMode',event.target.value)})),
      node('p',{id:'streaming-mouse-mode-note',class:'small muted'}),
      button('Lock Mouse',null,{id:'streaming-lock-mouse',hidden:true}),
      field('Cursor Appearance',select([['auto','Host cursor'],['browser','Show browser pointer']],'auto',
        {id:'streaming-cursor',onchange:event=>h.cursor?.(event.target.value)})),
      node('p',{id:'streaming-cursor-note',class:'small muted'})]],
    ['keyboard','Keyboard & Clipboard',[button('Keyboard',h.keyboard,{id:'streaming-keyboard',symbol:'keyboard'}),
      button('Send Keycode',null,{id:'streaming-send-keycode',hidden:true}),
      row(button('Paste from Device',()=>h.command?.('paste-device'),{id:'streaming-paste-device',symbol:'paste-device'}),button('Copy to Device',()=>h.command?.('copy-device'),{id:'streaming-copy-device',symbol:'copy-device'})),
      notice('Cross-device clipboard access requires Clipboard permission and browser support.')]],
    ['gamepad','Gamepad',[button('Gamepad',h.gamepad,{id:'streaming-gamepad',symbol:'controllers'}),
      button('Edit Gamepad',h.editPad,{id:'streaming-edit-pad',symbol:'edit'}),
      notice('Touch input stays with the pad while it is visible.')]],
    ['view','Zoom & View',[row(button('Zoom In',()=>h.command?.('zoom-in'),{id:'streaming-zoom-in'}),button('Zoom Out',()=>h.command?.('zoom-out'),{id:'streaming-zoom-out'}),
      node('output',{id:'streaming-zoom-level'},'100%')),
      row(button('Move View',h.move,{id:'streaming-move',symbol:'move'}),
        button('Reset View',h.center,{id:'streaming-reset-view'}),
        button('Fullscreen',h.fullscreen,{id:'streaming-fullscreen',symbol:'fullscreen'})),
      notice('Fit is 100%. Zoom and Move View affect only the client picture. Pinch while moving the view.')]],
    ['audio','Audio',[button('Mute Audio',h.audio,{id:'streaming-audio'}),
      node('p',{id:'streaming-audio-status',class:'small',role:'status'})]],
  ];
  const sectionPicker=node('div',{id:'streaming-settings-section',class:'stream-section-tabs',role:'tablist','aria-label':'Streaming settings section',onkeydown:event=>{
    const tabs=[...event.currentTarget.querySelectorAll('[role=tab]')];
    const index=tabs.indexOf(document.activeElement);
    if(index<0||!tabs.length)return;
    let next=index;
    if(event.key==='ArrowRight')next=(index+1)%tabs.length;
    else if(event.key==='ArrowLeft')next=(index-1+tabs.length)%tabs.length;
    else if(event.key==='Home')next=0;
    else if(event.key==='End')next=tabs.length-1;
    else return;
    event.preventDefault();
    selectStreamSection(settingsContent,tabs[next].dataset.section);
    tabs[next].focus();
  }});
  settingsContent.append(sectionPicker,
    ...sections.map(([id,label,children])=>node('section',{class:'stack','data-stream-section':id,'data-stream-label':label,hidden:id!=='display'},children)));
  streamingSettingsMode(settingsContent,false);
  return node('div',{id:'streaming-screen'},title('Streaming'),
    node('div',{id:'streaming-setup'},card(node('p',{id:'streaming-status',class:'small muted',role:'status'}),
      node('section',{id:'streaming-waiting',class:'stack',hidden:''},
        node('h2',{},'Waiting for reconnection'),
        node('p',{class:'small'},'The PC is keeping your streaming display configuration. ',node('span',{id:'streaming-countdown'})),
        button('Resume Streaming',h.resume,{id:'streaming-resume',kind:'primary'}),
        button('Restore Previous Display Configuration',h.restore,{id:'streaming-restore'})),
      node('section',{id:'streaming-recovery',class:'notice',hidden:'','aria-label':'Display Recovery'},
        node('p',{id:'streaming-recovery-message',role:'status'}),
        row(button('Retry Display Recovery',h.recover,{id:'streaming-recover'}),button('Keep Current Display Layout',h.keepLayout,{id:'streaming-keep-layout'}))),
      location.protocol==='http:'&&notice('Local HTTP is unencrypted. Clipboard and other browser features may require HTTPS.'),
      button('Cancel',h.stop,{id:'streaming-cancel-switch',hidden:true}),
      button('Start Streaming',h.start,{id:'streaming-start',kind:'primary'}),
      node('div',{id:'streaming-setup-quality'},settingsContent))));
}


function batteryRows(value) {
  return Array.isArray(value) ? value.filter(row => row && typeof row === 'object' &&
    (typeof row.name === 'string' || typeof row.model === 'string' || typeof row.deviceName === 'string')) : [];
}
function controllerDevices(value) {
  return Array.isArray(value) ? value.filter(row => row && typeof row === 'object' &&
    typeof row.id === 'string' && typeof row.name === 'string' &&
    (row.classification === undefined || row.classification === 'Controller') &&
    !/receiver/i.test(typeof row.connection === 'string' ? row.connection : '') &&
    row.present !== false && row.connected !== false).slice(0, 32) : [];
}
function batteryName(row) {
  return (typeof row.model === 'string' && row.model) || (typeof row.name === 'string' && row.name) || 'Controller';
}
function batteryCapacityText(row) {
  return Number.isInteger(row.capacity) && row.capacity >= 0 && row.capacity <= 100 ?
    row.capacity + '%' : 'Battery level unavailable';
}
function batteryStatus(row) {
  return typeof row.status === 'string' && row.status && row.status !== 'Unknown' ? row.status : '';
}
function batteryLevel(row) {
  const level = batteryCapacityText(row);
  const status = batteryStatus(row);
  return status ? level + ' · ' + status : level;
}
function batteryText(row) {
  return batteryName(row) + ' · ' + batteryLevel(row);
}
function isLowBattery(row) {
  return Boolean(row && Number.isInteger(row.capacity) && row.capacity >= 0 && row.capacity <= 15 &&
    !['Charging','Full'].includes(batteryStatus(row)));
}
function controllerBatteryEntries(state) {
  const devices = controllerDevices(state?.controllerDevices);
  const batteries = batteryRows(state?.controllerBatteries);
  const entries = [];
  for (const device of devices) {
    const battery = batteries.find(row => row.deviceId === device.id) || null;
    entries.push({
      id: device.id,
      name: device.name || battery?.deviceName || battery?.name || device.originalName || 'Controller',
      battery,
      unassociated: false,
    });
  }
  return entries;
}
export function controllerBatterySection(state) {
  if (!state || state.connection !== 'Online') return null;
  const entries = controllerBatteryEntries(state);
  if (!entries.length) return null;
  return node('section',{class:'card stack controller-battery-card',id:'controller-battery-card','aria-label':'Controller batteries'},
    node('h2',{},'Controller batteries'),
    node('div',{class:'controller-battery-list'}, entries.map(entry => {
      const row = entry.battery;
      const statusText = row ? batteryStatus(row) : '';
      const low = isLowBattery(row);
      const level = row ? batteryCapacityText(row) : 'Battery level unavailable';
      const content = node('div',{class:'controller-battery-copy'},
        node('strong',{class:'controller-battery-name'}, entry.name),
        row && Number.isInteger(row.capacity) && node('meter',{min:0,max:100,low:16,optimum:100,value:row.capacity,'aria-label':'Battery level'}),
        node('span',{class:'controller-battery-level'}, level));
      const badges = node('div',{class:'controller-battery-badges'},
        entry.unassociated && status('Unassociated reading','warn'),
        statusText && status(statusText, statusText === 'Charging' || statusText === 'Full' ? 'online' : ''),
        low && status('Low battery','warn'));
      return node('div',{class:'controller-battery-row'+(entry.unassociated ? ' unassociated' : ''),
        'data-controller-battery':entry.id || 'unassociated',
        'data-battery-device':entry.id || '',
        'data-battery-low':low ? '1' : null},
        content, badges);
    })));
}

export function sleepTimerLabel(deadline, now = Date.now()) {
  if (!Number.isFinite(deadline)) return 'No timer set.';
  const remaining = Math.max(0, deadline * 1000 - now);
  if (remaining <= 0) return 'now';
  const seconds=Math.ceil(remaining/1000);
  return 'in '+Math.floor(seconds/60)+':'+String(seconds%60).padStart(2,'0');
}

export function dashboard(pc, state, h, existing) {
  const syncing = state.syncing || ['Connecting','Synchronizing'].includes(state.connection);
  const pending = pc?.base && !equal(pc.base, pc.draft);
  const online = state.connection === 'Online';
  const method = {http:'Local HTTP',https:'Local HTTPS',tailscale:'Tailscale'}[state.mode];
  const session = {game:'Game Mode',desktop:'Desktop Mode',wayland:'Desktop Mode',x11:'Desktop Mode'}[state.session];
  const meta = (label,value) => node('div',{},node('dt',{},label),node('dd',{},value));
  const offlineWake = !online && !syncing && pc?.wakeOnLan?.adapters?.find(a => a.mac && a.enabled !== false)
    || (!online && !syncing && pc?.wakeOnLan?.adapters?.find(a => a.mac));
  const hero = node('section', {class:'pc-summary'},
    node('div', {class:'pc-summary-head'},
      node('div',{class:'pc-identity'},
        node('div',{},node('h2',{},pc?.name || 'Connect your Bazzite PC'),
          node('p',{},...(pc ? endpointHost(pc.endpoint) : ['Pair a PC to use its shortcuts, profiles and actions.'])))),
      pc ? status(online ? session || 'Connected' : syncing ? 'Connecting' : 'Disconnected',
        online ? 'online' : syncing ? 'warn' : 'offline') :
        link('Pair a PC','settings')),
    pc && node('dl',{class:'pc-summary-details'},
      meta('Connection', method || (new URL(pc.endpoint).protocol === 'http:' ? 'Local HTTP' : 'HTTPS'))),
    pc && row(pc.scopes.includes('configuration') && node('details',{class:'sync-details','data-group':'dashboard-sync'},
      node('summary',{},state.conflict ? 'Sync conflict' : state.syncError && online ? 'Synchronization failed' :
        pending ? 'Pending changes' : 'Sync details'),
      node('dl',{class:'pc-summary-details'},
      meta('Last sync',stamp(Math.max(pc.lastSync || 0,state.checkedAt || 0))),
      meta('Configuration',state.conflict ? 'Sync conflict' :
        syncing ? 'Synchronizing' : state.syncError && online ? 'Synchronization failed' :
        pending ? 'Pending changes' : !online && pc.lastSync ? 'Saved on this device' :
        online && state.checkedAt ? 'Synchronized' : 'Awaiting first sync'))),
      online && state.incomingCount > 0 && button(state.incomingCount === 1 ? '1 file ready to download' :
      state.incomingCount+' files ready to download', h.openFiles, {symbol:'file-transfer'}),
      state.conflict && button('Review sync conflict',h.review,{kind:'primary'}),
      offlineWake && button('Copy WoL MAC',() => h.copy(offlineWake.mac),{symbol:'power'}),
      button('Sync now',h.sync,{disabled:syncing,symbol:'sync'})));
  const pages = quickPages(navigationChoices(pc,state,h.streaming),pc,state);
  const pinned = visibleFavorites(pc,state);
  const selected = quickAccess(pc?.quickAccess);
  const quick = card(node('div',{class:'toolbar spread'},node('h2',{},'Quick Access'),
    pc && button('Edit Quick Access',() => editQuickAccess(pc.id,selected,pages,h),{symbol:'edit'})),
    node('div',{class:'quick'},selected.filter(key => Object.hasOwn(pages,key)).map(key => {
      const entry=pages[key];
      if (entry.inline) {
        const control=systemVolume(state,h);
        control.dataset.span=entry.span;
        return control;
      }
      if(key==='start-streaming')return button(entry.name,h.startStreaming,{kind:'quick-link',symbol:entry.icon,disabled:!online});
      if(entry.picker)return button(entry.name,()=>quickPicker(pc,state,h,key,entry.name),
        {kind:'quick-link',symbol:entry.icon,disabled:!online});
      const target=entry.dialog ? {type:'button',onclick:key==='virtual-pad'?h.openPad:openGuide} :
        {href:'#'+(entry.category?'actions/'+encodeURIComponent(entry.category):entry.target||key)};
      return node(entry.dialog?'button':'a',{class:'quick-link',...target},
        icon(entry.icon || key),node('span',{},entry.name));
    })));
  const layout=dashboardLayout(pc);
  const identity=JSON.stringify([pc?.id,pc?.device,pc?.endpoint]);
  const root=existing?.dataset.pc===identity ? existing : node('div',{class:'stack dashboard','data-pc':identity});
  const panels=root.querySelector('.dash-panels') || node('div',{class:'dash-panels'});
  // Only replace changed regions. Keep panel DOM, focus and scroll during sync.
  const replaceRegion=(old,next,key)=>{
    if (next && old?.regionKey===key) return;
    if (!next) {old?.remove();return;}
    next.regionKey=key;
    if (!old) {panels.append(next);return;}
    const active=old.contains(document.activeElement)?document.activeElement:null;
    const controls=[...old.querySelectorAll('button,a,input,select,summary')];
    const index=controls.indexOf(active);
    for(const detail of old.querySelectorAll('details[data-group][open]')) {
      const replacement=next.querySelector('[data-group="'+CSS.escape(detail.dataset.group)+'"]');
      if(replacement)replacement.open=true;
    }
    const y=window.scrollY;
    old.replaceWith(next);
    if(index>=0)next.querySelectorAll('button,a,input,select,summary')[index]?.focus({preventScroll:true});
    if(window.scrollY!==y)window.scrollTo(window.scrollX,y);
  };
  const sameShape=(left,right)=>left.nodeName===right.nodeName&&left.childNodes.length===right.childNodes.length&&
    (left.nodeName!=='BUTTON'||left.textContent===right.textContent)&&
    [...left.childNodes].every((child,index)=>sameShape(child,right.childNodes[index]));
  const patchSummary=(left,right)=>{
    if(left.nodeType===Node.TEXT_NODE){
      if(left.nodeValue!==right.nodeValue)left.nodeValue=right.nodeValue;
      return;
    }
    for(const attr of [...left.attributes])if(attr.name!=='open'&&!right.hasAttribute(attr.name))left.removeAttribute(attr.name);
    for(const attr of right.attributes)if(attr.name!=='open'&&left.getAttribute(attr.name)!==attr.value)
      left.setAttribute(attr.name,attr.value);
    [...left.childNodes].forEach((child,index)=>patchSummary(child,right.childNodes[index]));
  };
  const heroKey=JSON.stringify([hero.outerHTML,offlineWake?.mac]);
  const oldHero=root.querySelector('.pc-summary');
  hero.wakeMac=offlineWake?.mac;
  if(oldHero&&oldHero.wakeMac===hero.wakeMac&&sameShape(oldHero,hero)){
    if(oldHero.regionKey!==heroKey)patchSummary(oldHero,hero);
    oldHero.regionKey=heroKey;
  }else if(oldHero)replaceRegion(oldHero,hero,heroKey);
  else {hero.regionKey=heroKey;root.append(hero);}
  const favoritePanel=pinned.length && !layout.hidden.includes('favorites') ?
    card(node('h2', {}, 'Favorites'),favorites(pc,state,h,pinned)) : null;
  if(favoritePanel)favoritePanel.dataset.panel='favorites';
  replaceRegion(panels.querySelector('[data-panel="favorites"]'),favoritePanel,
    JSON.stringify([favoritePanel?.outerHTML,pinned]));
  quick.dataset.panel='quick';
  const visibleQuick=pc&&!layout.hidden.includes('quick')?quick:null;
  replaceRegion(panels.querySelector('[data-panel="quick"]'),visibleQuick,
    JSON.stringify([selected,pages,online,visibleQuick!==null,pc?.scopes,pc?.draft?.displays,pc?.base?.displays]));
  root.liveLayout=layout;
  root.livePC=pc;
  if(!panels.isConnected&&!root.contains(panels)){
    const heading=title('Dashboard');
    if(pc)heading.append(button('Edit Layout',()=>editDashboard(root.livePC,h),{symbol:'edit'}));
    root.prepend(heading);
    root.append(panels);
  }
  applyLayout(panels,layout);
  updateMedia(panels,pc,state,h);
  const monitoring=online&&pc?.scopes.includes('control')&&['status','game'].some(k=>!layout.hidden.includes(k));
  const monitorKey=JSON.stringify([monitoring,layout.hidden,layout.metrics]);
  if(root.monitorKey!==monitorKey){
    root.monitorKey=monitorKey;
    for(const panel of panels.querySelectorAll('[data-panel="status"],[data-panel="game"]'))
      if(!monitoring||layout.hidden.includes(panel.dataset.panel))panel.remove();
    bcmCompanion.monitor(panels,data=>h.companion(pc,'pc-status',data),()=>monitoring?root.liveLayout:null,
      ()=>applyLayout(panels,root.liveLayout));
  }
  return root;
}

export async function quickPicker(pc,state,h,key,name){
  if(document.getElementById('quick-picker'))return;
  const content=node('div',{class:'stack','aria-live':'polite'},notice('Loading…'));
  const dialog=node('dialog',{id:'quick-picker',class:'card quick-picker-dialog','aria-label':name},
    node('div',{class:'toolbar spread'},node('h2',{},name),button('Close',()=>dialog.close())),
    content);
  showDialog(dialog);
  try {
    if(key==='file-transfer'){
      if(!permittedSection(key,pc,state,false)){dialog.close();return;}
      content.removeAttribute('aria-live');
      content.replaceChildren(filePanels(pc,state,h,node,true));
      return;
    }
    if(key==='app-launcher'){
      if(!globalThis.bcmCompanion?.actions||!h.companion||!pc?.scopes?.includes('automation')){
        content.replaceChildren(notice('App Launcher is unavailable on this connection.'));
        return;
      }
      content.replaceChildren();
      content.removeAttribute('aria-live');
      const fit=()=>{
        const viewport=window.visualViewport;
        dialog.style.setProperty('--picker-top',(viewport?.offsetTop||0)+'px');
        dialog.style.setProperty('--picker-height',(viewport?.height||innerHeight)+'px');
      };
      const life=new AbortController();
      window.addEventListener('resize',fit,{signal:life.signal});
      for(const event of ['resize','scroll'])window.visualViewport?.addEventListener(event,fit,{signal:life.signal});
      dialog.addEventListener('close',()=>life.abort(),{once:true});
      fit();
      const loading=globalThis.bcmCompanion.actions(content,data=>h.companion(pc,'automation',data),'launch',false,true);
      const tools=content.querySelector('.automation-toolbar');
      dialog.querySelector('.toolbar button').before(tools.firstElementChild);
      tools.remove();
      await loading;
      return;
    }
    if(key==='sleep-timer'){
      if(h.refreshSleepTimer)state=await h.refreshSleepTimer(true)||state;
      if(!dialog.isConnected)return;
      content.replaceChildren(sleepTimerCard(state,h));
      if(state.timerStale||state.connection!=='Online')content.prepend(notice('Last known timer status. Reconnect to verify.'));
      return;
    }
    if(key==='display-profile'){
      const data=await h.displayInventory(pc);
      if(!dialog.isConnected)return;
      const profiles=data.sessionMode==='game'?[]:Object.keys(pc.draft?.displays||{}).filter(name=>canApplyDisplay(pc,state,name));
      const displays=(data.connected||[]).filter(display=>data.canSelect&&display.output);
      const choice=node('select',{'aria-label':name},node('option',{value:''},data.sessionMode==='game'?'Default for next Game Mode start':'Choose a display or profile'));
      if(profiles.length)choice.append(node('optgroup',{label:'Display Profiles'},profiles.map(profile=>node('option',{value:'profile:'+profile},profile))));
      if(displays.length)choice.append(node('optgroup',{label:'Individual Displays'},displays.map(display=>
        node('option',{value:'display:'+display.id},[display.label||display.name,display.label&&display.name,display.mode,display.enabled?'Active':'Inactive'].filter(Boolean).join(' · ')))));
      if(!profiles.length&&!displays.length){content.replaceChildren(notice(data.message||'No selectable displays or saved profiles.'));return;}
      const apply=button(data.sessionMode==='game'?'Save default':'Apply',async ()=>{
        const value=choice.value;
        if(!value)return;
        const promptText=data.sessionMode==='game'
          ? 'Set this display as the default Game Mode output? It will take effect the next time Game Mode starts.'
          : 'Use only this physical display? Other physical displays will be disabled.';
        if(value.startsWith('display:')&&!confirm(promptText))return;
        apply.disabled=true;
        try{
          const ok=await (value.startsWith('profile:')?h.apply(value.slice(8),pc.id):h.selectDisplay(value.slice(8),pc.id));
          if(ok)dialog.close();
          else if(!dialog.querySelector('[data-operation-error]'))bcmCompanion.result(content,'Could not apply the selection. Check the connection and try again.',true);
        }finally{apply.disabled=!choice.value;}
      },{kind:'primary',disabled:true});
      choice.onchange=()=>apply.disabled=!choice.value;
      content.replaceChildren(choice,apply);
      if(data.message)content.append(notice(data.message));
      return;
    }
    const data=await h.audioInventory(pc);
    if(!dialog.isConnected)return;
    if(key==='audio-output'){
      if(!data.selection)throw Error('Update the PC to use Select Audio.');
      content.replaceChildren(bcmCompanion.deviceForm(data.selection,async params=>{
        await h.selectAudio(params,pc.id);
        dialog.close();
      },async()=> (await h.audioInventory(pc)).selection));
      return;
    }
  }catch(error){content.replaceChildren(notice(error.message||'Could not load choices.'));}
}

function mediaTime(seconds) {
  const total=Math.floor(seconds);
  return Math.floor(total/60)+':'+String(total%60).padStart(2,'0');
}

async function thumbnail(source, image) {
  let blob;
  if (source.startsWith('data:')) {
    const [header,data]=source.split(',');
    blob=new Blob([Uint8Array.from(atob(data),c=>c.charCodeAt(0))],{type:header.slice(5,-7)});
  } else {
    // The host accepts only identifier-only artwork paths. Do not follow redirects or send credentials.
    const response=await fetch(source,{credentials:'omit',referrerPolicy:'no-referrer',redirect:'error',
      signal:AbortSignal.timeout(5000)});
    const size=Number(response.headers.get('Content-Length'));
    if (!response.ok || !(size>0 && size<=512000) || !/^image\/(png|jpeg|webp)$/.test(response.headers.get('Content-Type'))) {
      await response.body?.cancel();
      return;
    }
    blob=await response.blob();
  }
  if (!image.isConnected || blob.size>512000) return;
  const url=URL.createObjectURL(blob);
  image.onload=()=>{URL.revokeObjectURL(url);image.hidden=false;};
  image.onerror=()=>URL.revokeObjectURL(url);
  image.src=url;
}

function paintVolume(control,output,preview=false) {
  if (!preview) control.output=output;
  if (!output) delete control.dataset.adjusting;
  control.hidden=!Number.isFinite(output?.volume);
  if (control.hidden) return;
  const percent=Math.round(output.volume*100);
  const slider=control.querySelector('input');
  if (!preview) slider.max=Math.max(100,percent);
  if (+slider.value!==percent) slider.value=percent;
  control.firstChild.textContent='System volume · '+percent+'%'+(output.muted?' · Muted':'');
  const mute=control.querySelector('button');
  mute.textContent=output.muted?'Unmute':'Mute';
  mute.setAttribute('aria-pressed',String(Boolean(output.muted)));
  mute.setAttribute('aria-label','Mute system audio');
}

export function refreshVolume(root,output) {
  const editing=output && root.querySelector('.system-volume[data-adjusting]');
  for (const control of root.querySelectorAll('.system-volume')) {
    if (editing) control.output=output;
    else paintVolume(control,output);
  }
}

function systemVolume(state,h,player) {
  const slider=input('',{type:'range',min:0,max:100,'aria-label':'System volume'});
  const send=(action,value)=>h.media({...player,action,value});
  const control=node(player?'details':'div',{class:'system-volume','data-group':player?'app-volume':null},
    node(player?'summary':'strong'),row(slider,button('',()=>send('SystemMute'))));
  const root=()=>control.closest('main') || control.parentElement;
  slider.onpointerdown=()=>{control.dataset.adjusting='';};
  slider.oninput=()=>{
    control.dataset.adjusting='';
    const output={...control.output,volume:+slider.value/100};
    for (const el of root().querySelectorAll('.system-volume')) paintVolume(el,output,true);
  };
  slider.onchange=()=>{
    delete control.dataset.adjusting;
    send('SystemVolume',+slider.value/100);
  };
  slider.onpointerup=()=>requestAnimationFrame(()=>{
    if (control.isConnected && control.hasAttribute('data-adjusting') && !slider.matches(':active'))
      slider.onpointercancel();
  });
  slider.onpointercancel=slider.onblur=()=>{
    if (control.hasAttribute('data-adjusting')) {
      delete control.dataset.adjusting;
      refreshVolume(root(),control.output);
    }
  };
  paintVolume(control,state.connection==='Online' && state.media?.systemVolume);
  return control;
}

export function updateMedia(panels,pc,state,h) {
  if (!panels) return;
  const previous=panels.querySelector('.now-playing');
  const layout=dashboardLayout(pc);
  const players=state.connection==='Online' && pc?.scopes.includes('control') &&
    !layout.hidden.includes('media') && state.nowPlaying && state.media?.players || [];
  const selected=players.find(p=>p.id===state.mediaChoice);
  const player=selected || players[0];
  if (!player) {previous?.remove();return;}
  const {id,token,app,title,artist,status,art,actions,duration,position,rate,volume}=player;
  if (previous?.dataset.adjusting===id || panels.querySelector('.system-volume[data-adjusting]')) return;
  const picker=previous?.querySelector('select');
  // Leave the native popup and its options alone until the user finishes choosing.
  if (picker && document.activeElement===picker) return;
  const received=state.media.received;
  const volumePinned=!!panels.querySelector('[data-panel=quick] .system-volume');
  const mediaKey=JSON.stringify([volumePinned,player,players.map(p=>[p.id,p.app,p.title]),state.mediaChoice,received,state.media.output]);
  if(previous?.renderKey===mediaKey){applyLayout(panels,layout);return;}
  const send=(action,value)=>h.media({id,token,action,value});
  const focus=previous?.contains(document.activeElement) && document.activeElement;
  const open=!!previous?.querySelector('details[open]');
  const existing=art && previous?.artSource===art && previous.querySelector('img');
  const panel=previous || card();
  panel.artSource=art;
  panel.renderKey=mediaKey;
  panel.classList.add('now-playing');
  panel.dataset.panel='media';
  const heading=node('div',{class:'toolbar spread'},node('h2',{},'Media Controls'),node('span',{class:'small'},status));
  if (picker && players.length>1) {
    panel.firstElementChild.replaceWith(heading);
    while (picker.nextSibling) picker.nextSibling.remove();
  } else panel.replaceChildren(heading);
  if (players.length>1) {
    const choices=[['','Automatic'],...players.map(p=>[p.id,[p.app,p.title].filter(Boolean).join(' · ')])];
    const menu=picker || select([], '',{'aria-label':'Media player'});
    if (!equal(menu.choices,choices)) {
      menu.choices=choices;
      menu.replaceChildren(...choices.map(([value,label])=>node('option',{value},label)));
    }
    menu.value=selected?.id || '';
    menu.onchange=()=>{
      const value=menu.value;
      menu.blur();
      h.choosePlayer(value);
    };
    if (!picker) panel.append(menu);
  }
  const info=node('div',{class:'media-info'},node('div',{},node('strong',{},title || app),
    node('div',{class:'small muted'},[artist,title && app].filter(Boolean).join(' · '))));
  if (art) {
    const img=existing || node('img',{hidden:'',alt:'',width:52,height:52});
    info.prepend(img);
    if (!existing) queueMicrotask(()=>thumbnail(art,img).catch(()=>{}));
  }
  panel.append(info);
  const controls=row();
  for (const action of ['Previous','Play','Pause','Next']) {
    if (!actions.includes(action)) continue;
    const main=['Play','Pause'].includes(action);
    const control=button('',()=>send(action),{kind:main?'primary':'',symbol:action,title:action});
    control.setAttribute('aria-label',action);
    controls.append(control);
  }
  if (controls.childElementCount) panel.append(controls);
  if (duration) {
    const time=node('span',{class:'small'});
    const seek=actions.includes('Seek');
    const bar=seek?input(position,{type:'range',min:0,max:duration,step:'any','aria-label':'Playback position'}):
      node('progress',{max:duration,'aria-label':'Playback progress'});
    let dragging=false;
    const show=t=>{time.textContent=mediaTime(t)+' / '+mediaTime(duration);};
    bar.oninput=()=>{dragging=true;show(+bar.value);};
    bar.onchange=()=>{dragging=false;send('Seek',+bar.value);};
    bar.onpointercancel=()=>{dragging=false;};
    const tick=()=>{
      const seconds=(performance.now()-received)/1000;
      const t=Math.min(duration,position+(status==='Playing'?seconds*rate:0));
      if (!dragging) {bar.value=t;show(t);}
      if (status==='Playing' && t<duration) setTimeout(()=>{if(bar.isConnected && !document.hidden) tick();},1000);
    };
    tick();
    panel.append(node('div',{class:'media-progress'},bar,time));
  }
  if (!actions.includes('Volume')&&!volumePinned) {
    const control=systemVolume(state,h,{id,token});
    control.open=open;
    panel.append(control);
  } else if (actions.includes('Volume')&&Number.isFinite(volume)) {
    const output=player;
    const name='Application volume';
    const percent=Math.round(output.volume*100);
    const muted=volume===0;
    const slider=input(percent,{type:'range',min:0,max:Math.max(100,Math.round((output.volumeMax || output.volume)*100)),
      'aria-label':name});
    slider.value=percent;
    const label=node('summary',{},name+' · '+percent+'%'+(muted?' · Muted':''));
    slider.onpointerdown=()=>{panel.dataset.adjusting=id;};
    slider.oninput=()=>{panel.dataset.adjusting=id;label.textContent=name+' · '+slider.value+'%';};
    const release=()=>{delete panel.dataset.adjusting;};
    slider.onpointercancel=slider.onpointerup=slider.onblur=release;
    slider.onchange=()=>{release();send('Volume',+slider.value/100);};
    const mute=button(muted?'Unmute':'Mute',()=>send('Volume',muted?state.restoreVolume?.get(id) || .5:0));
    panel.append(node('details',{'data-group':'app-volume',open},
      label,row(slider,mute)));
  }
  if (!previous) panels.append(panel);
  applyLayout(panels,layout);
  if (focus) {
    const key=focus.getAttribute('aria-label');
    const target=key ? [...panel.querySelectorAll('[aria-label]')].find(el=>el.getAttribute('aria-label')===key) :
      panel.querySelector(focus.matches('summary')?'summary':'details button');
    (target || panel.querySelector('.primary'))?.focus({preventScroll:true});
  }
}

const panelNames={media:'Media Controls',favorites:'Favorites',quick:'Quick Access',status:'PC Status',game:'Currently Playing'};

export function dashboardLayout(pc) {
  const saved=pc?.dashboardLayout || {};
  const keys=Object.keys(panelNames);
  const valid=key=>keys.includes(key);
  let order,hidden;
  if (Array.isArray(saved.order)) {
    order=[...new Set([...saved.order.filter(valid),...keys])];
    hidden=Array.isArray(saved.hidden)?saved.hidden.filter(valid):[];
  } else {
    order=saved.quickFirst?['quick','favorites']:['favorites','quick'];
    order.splice(saved.mediaPosition ?? 0,0,'media');
    hidden=saved.nowPlaying===false?['media']:[];
  }
  for (const id of ['status','game']){
    if(!saved.order?.includes(id)&&!hidden.includes(id))hidden.push(id);
    if(!order.includes(id))order.push(id);
  }
  const metrics=saved.metrics||['cpu','gpu','memory','storage','uptime'];
  return {order,hidden,metrics,split:['equal','wide','narrow'].includes(saved.split)?saved.split:'stack'};
}

function applyLayout(container,layout) {
  container.dataset.split=layout.split;
  const children=[...container.children];
  let index=0;
  for (const key of layout.order) {
    const element=children.find(el=>el.dataset.panel===key);
    if (!element) continue;
    if (element!==container.children[index]) container.insertBefore(element,container.children[index]);
    index++;
  }
}

function editDashboard(pc,h) {
  let draft=dashboardLayout(pc);
  const list=node('div',{class:'panel-order'});
  const preview=node('div',{class:'dash-panels layout-preview','aria-label':'Layout preview'});
  const split=select([['stack','Stacked'],['equal','Equal widths'],['wide','Wider first panel'],
    ['narrow','Wider second panel']],draft.split);
  const available=key=>!['media','status','game'].includes(key)||pc.scopes.includes('control');
  const refresh=()=>{
    split.value=draft.split;
    const visible=draft.order.filter(key=>available(key)&&!draft.hidden.includes(key));
    preview.replaceChildren(...visible.map(key=>node('strong',{'data-panel':key},panelNames[key])));
    applyLayout(preview,draft);
  };
  const render=focus=>{
    const keys=draft.order.filter(available);
    list.replaceChildren(...keys.map((key,index)=>{
      const name=panelNames[key];
      const [label,toggle]=check(name,!draft.hidden.includes(key));
      toggle.onchange=()=>{
        draft.hidden=toggle.checked?draft.hidden.filter(item=>item!==key):[...draft.hidden,key];
        refresh();
      };
      const move=direction=>{
        const other=keys[index+direction];
        const control=button(direction<0?'↑':'↓',()=>{
          const a=draft.order.indexOf(key),b=draft.order.indexOf(other);
          [draft.order[a],draft.order[b]]=[other,key];
          render(key);
        },{disabled:!other});
        control.setAttribute('aria-label','Move '+name+(direction<0?' up':' down'));
        return control;
      };
      const entry=node('div',{'data-layout':key},label,move(-1),move(1));
      if(key==='status'){
        const config=bcmCompanion.metrics(draft.metrics,values=>draft.metrics=values);
        config.style.gridColumn='1/-1';
        config.hidden=!toggle.checked;
        toggle.addEventListener('change',()=>config.hidden=!toggle.checked);
        entry.append(config);
      }
      return entry;
    }));
    refresh();
    if (focus) list.querySelector('[data-layout="'+focus+'"] input').focus();
  };
  split.onchange=()=>{draft.split=split.value;refresh();};
  const editor=node('dialog',{class:'card preferences','aria-label':'Dashboard layout'},
    node('h2',{},'Dashboard layout'),list,field('Arrangement',split),preview,
    notice('Panels stack on narrow screens. Empty panels stay hidden.'),
    row(button('Save',async()=>{if(await h.appearance(pc.id,{dashboardLayout:draft}))editor.close();},{kind:'primary'}),
      button('Cancel',()=>editor.close()),button('Reset to default',()=>{draft=dashboardLayout();render();})));
  render();
  showDialog(editor);
}

function navigationSettings(pc,state,h,current) {
  const pages=navigationChoices(pc,state,state.streaming);
  const hidden=new Set(pc.hiddenSections || []);
  const eligible=menuPages(pages).filter(id=>!pages[id].essential);
  const key=JSON.stringify(eligible);
  if (current?.dataset.pages===key) return current;
  const choices=eligible.map(id=>{
    const [label,toggle]=check(pages[id].name,!hidden.has(id));
    settingsDraft(toggle);
    toggle.dataset.section=id;
    return label;
  });

  const editor=node('details',{class:'card settings-group',id:'navigation-settings','data-pages':key,hidden:choices.length?null:''},
    node('summary',{},node('h2',{},'Navigation Menu')),notice('Choose which pages appear in the menu. Quick Access stays available.'),
    node('div',{class:'navigation-options'},choices),
    button('Save menu',async()=>{
      const next=new Set(hidden);
      for (const input of editor.querySelectorAll('input[data-section]')) {
        if (input.checked) next.delete(input.dataset.section);
        else next.add(input.dataset.section);
      }
      if(await h.appearance(pc.id,{hiddenSections:[...next]})) {
        for (const input of editor.querySelectorAll('input[data-section]'))
          input.defaultChecked=!next.has(input.dataset.section);
        editor.open=settingsHaveDrafts(editor);
      }
    },{kind:'primary'}));
  return editor;
}

function editQuickAccess(pcId, selected, pages, h) {
  let available=Object.keys(pages);
  const order = [...new Set(selected)];
  let saving=false;
  const list = node('div',{class:'quick-grid'});
  const preview=node('div',{class:'quick','aria-label':'Quick Access preview'});
  const ordered=node('div',{class:'quick-order','aria-label':'Dashboard order'});
  const render = focusKey => {
    const enabled = order.filter(key => available.includes(key));
    preview.replaceChildren(...enabled.map(key=>{
      const entry=pages[key];
      return node('div',{class:'quick-link','data-span':entry.span},icon(entry.icon || key),node('span',{},entry.name),
        entry.inline && node('input',{type:'range',disabled:true,'aria-label':entry.name}));
    }));
    ordered.replaceChildren(...enabled.map((key,index)=>{
      const move=direction=>{
        const first=order.indexOf(key),second=order.indexOf(enabled[index+direction]);
        [order[first],order[second]]=[order[second],order[first]];
        render(key);
        ordered.querySelector('[data-quick-order="'+CSS.escape(key)+'"] button:not([disabled])')?.focus({preventScroll:true});
      };
      return node('div',{class:'item quick-order-row','data-quick-order':key},icon(pages[key].icon||key),node('span',{},pages[key].name),
        button('',()=>move(-1),{symbol:'up',disabled:index===0,'aria-label':'Move '+pages[key].name+' up'}),
        button('',()=>move(1),{symbol:'down',disabled:index===enabled.length-1,'aria-label':'Move '+pages[key].name+' down'}));
    }));
    list.replaceChildren(...['Application Menus','Action Categories','Quick Controls'].map(group=>{
      const choices=available.filter(key=>pages[key].group===group);
      if(!choices.length)return null;
      return node('section',{class:'stack quick-catalog-group'},node('h3',{},group),choices.map(key=>{
        const [label,toggle]=check(pages[key].name,order.includes(key));
        toggle.onchange=()=>{
          if(toggle.checked)order.push(key);
          else order.splice(order.indexOf(key),1);
          render(key);
        };
        return node('div',{class:'item quick-choice-row','data-quick-choice':key},icon(pages[key].icon||key),label);
      }));
    }).filter(Boolean));
    if(focusKey)list.querySelector('[data-quick-choice="'+CSS.escape(focusKey)+'"] input')?.focus({preventScroll:true});
  };
  const editor = node('dialog',{id:'quick-editor','data-pc':pcId,class:'card','aria-label':'Edit Quick Access'},
    node('h2',{},'Edit Quick Access'),node('div',{class:'quick-scroll'},
      node('details',{},node('summary',{},'Preview'),preview),node('h3',{},'Dashboard order'),ordered,node('h3',{},'Choose shortcuts'),list),row(button('Save',async event => {
      if(saving)return;
      saving=true;
      const submit=event.currentTarget;
      submit.disabled=true;
      try {if(await h.quick(pcId,[...order]))editor.close();}
      finally {saving=false;submit.disabled=false;}
    },{kind:'primary'}),button('Cancel',() => editor.close())));
  editor.refreshChoices = next => {
    if (equal(pages,next)) return;
    pages=next;
    available=Object.keys(next);
    render(document.activeElement?.closest('[data-quick-choice]')?.dataset.quickChoice);
  };
  render();
  showDialog(editor);
}

function showDialog(dialog) {
  dialog.addEventListener('close',() => dialog.remove(),{once:true});
  document.body.append(dialog);
  bcmCompanion.showDialog(dialog);
}

const guideTopics = /* guide topics */ [];

export function openGuide(topicId) {
  if (document.getElementById('bcm-guide')) return;
  const route = typeof topicId === 'string' ? topicId : location.hash.slice(1).replace(/^launch\//,'').split('/')[0];
  topicId = {controllers:'shortcuts',keyboard:'shortcuts','controllers-and-shortcuts':'shortcuts',
    'devices-wake':'devices--wake','virtual-pad':'remote-input',streaming:'remote-streaming'}[route] || route;
  const topicIcons = {dashboard:'dashboard',actions:'actions',shortcuts:'shortcuts','devices--wake':'devices-wake',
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
    const control = button(topic.title,() => reveal(topic.id),{symbol:topicIcons[topic.id] || 'actions'});
    control.dataset.topic = topic.id;
    index.append(control);
  }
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

function openPdfPickerDialog(defaultSection, onDownload) {
  const existing = document.getElementById('shortcuts-pdf-dialog');
  if (existing) existing.remove();
  const options = [...KINDS, 'keyboard', 'ssh'];
  const boxes = options.map(key => {
    const [label, input] = check(LABELS[key] || key, key === defaultSection || (defaultSection === 'controllers' && KINDS.includes(key)));
    return [key, input, label];
  });
  const dialog = node('dialog', {class:'preferences', id:'shortcuts-pdf-dialog', 'aria-label':'Choose PDF sections'});
  const close = () => { if (dialog.open) dialog.close(); dialog.remove(); };
  const downloadBtn = button('Download PDF', () => {
    const chosen = boxes.filter(([, input]) => input.checked).map(([key]) => key);
    if (!chosen.length) return;
    close();
    onDownload(chosen);
  }, {kind:'primary'});
  const selectAllBtn = button('Select All', () => {
    const allChecked = boxes.every(([, input]) => input.checked);
    boxes.forEach(([, input]) => { input.checked = !allChecked; });
  });
  dialog.append(
    node('div', {class:'stack'},
      node('h2', {}, 'Download PDF Reference'),
      node('p', {class:'muted'}, 'Choose which controller, keyboard or command sections to include in the PDF.'),
      node('div', {class:'stack pdf-section-list'}, ...boxes.map(([,, label]) => label)),
      row(downloadBtn, selectAllBtn, button('Cancel', close))));
  dialog.addEventListener('cancel', close);
  document.body.append(dialog);
  bcmCompanion.showDialog(dialog);
}

function openJsonExchangeDialog(section, online, h) {
  const existing = document.getElementById('shortcuts-json-dialog');
  if (existing) existing.remove();
  const dialog = node('dialog', {class:'preferences', id:'shortcuts-json-dialog', 'aria-label':'Export or import configuration'});
  const close = () => { if (dialog.open) dialog.close(); dialog.remove(); };
  dialog.append(
    node('div', {class:'stack'},
      node('h2', {}, 'Import / Export Configuration'),
      node('p', {class:'muted'}, `Export or import ${section === 'keyboard' ? 'keyboard shortcuts' : 'controller mappings'} as a portable JSON file.`),
      row(
        button('Export Configuration', () => { close(); h.profile(section); }, {kind:'primary', disabled:!online}),
        button('Import Configuration', () => {
          const picker=node('input',{type:'file',accept:'.json,application/json'});
          picker.onchange=async()=>{
            const file=picker.files[0];
            if(file && confirm('Replace this section on the PC with the selected profile?') &&
               await h.profile(section,file))close();
          };
          picker.click();
        }, {disabled:!online}),
        button('Close', close))));
  dialog.addEventListener('cancel', close);
  document.body.append(dialog);
  bcmCompanion.showDialog(dialog);
}

function shortcutAvailability(components,enabled) {
  return {
    controllers:enabled?.['controller-input'] !== false && components?.controllers !== false &&
      components?.['controller-runtime'] !== false,
    keyboard:enabled?.keyboard !== false && components?.keyboard !== false
  };
}

function shortcutTools(pc,state,h,active,currentController) {
  return pc?.draft ? node('div', {class:'toolbar'},
    button('Import / Export Configuration', () => openJsonExchangeDialog(active, state.connection === 'Online', h), {disabled:state.connection !== 'Online'}),
    button('Download PDF', () => openPdfPickerDialog(active === 'keyboard' ? 'keyboard' : currentController, sections => h.pdf(sections)))) : null;
}

export function shortcutsPage(pc, state, h, subtab, currentController) {
  const components = state.components || pc?.snapshot?.components;
  const enabled = state.componentEnabled || pc?.snapshot?.componentEnabled;
  const {controllers:ctrlOk,keyboard:kbOk} = shortcutAvailability(components,enabled);
  const active = (subtab === 'keyboard' && kbOk) || !ctrlOk ? 'keyboard' : 'controllers';
  const tabs = node('div', {class:'toolbar', role:'group', 'aria-label':'Shortcuts sections'},
    ctrlOk && button('Controller Mappings', () => h.shortcutsTab('controllers'), {kind:active === 'controllers' ? 'primary' : '', 'aria-pressed':String(active === 'controllers')}),
    kbOk && button('Keyboard Shortcuts', () => h.shortcutsTab('keyboard'), {kind:active === 'keyboard' ? 'primary' : '', 'aria-pressed':String(active === 'keyboard')}));
  const exportBar = shortcutTools(pc,state,h,active,currentController);
  const body = mappings(pc, state, h, active === 'keyboard' ? 'keyboard' : currentController, true);
  return node('div', {class:'stack'},
    title('Shortcuts', 'Manage controller mappings and keyboard shortcuts. Edits sync to your PC.'),
    tabs, exportBar, body);
}

export function devicesWakePage(pc, state, h, subtab = 'devices') {
  const active = subtab === 'wake' ? 'wake' : 'devices';
  const tabs = node('div', {class:'toolbar', role:'group', 'aria-label':'Devices and Wake sections'},
    button('Devices', () => h.devicesTab('devices'), {kind:active === 'devices' ? 'primary' : '', 'aria-pressed':String(active === 'devices')}),
    button('Wake Settings', () => h.devicesTab('wake'), {kind:active === 'wake' ? 'primary' : '', 'aria-pressed':String(active === 'wake')}),
    button('Refresh Devices', () => h.refreshDevicesWake(true), {symbol:'sync', disabled:state.connection !== 'Online'}));
  const root = node('div', {class:'stack', id:'devices-wake-page'},
    title('Devices & Wake', 'Manage detected peripherals, device types, wake permissions and post-wake automations.'),
    tabs);
  const online = state.connection === 'Online';
  if (!online) {
    root.append(card(notice('Connect to the PC to view and manage devices, wake permissions and wake automations.')));
    return root;
  }
  const inv = state.devicesWake;
  if (!inv) {
    const batCard = controllerBatterySection(state);
    if (batCard) root.append(batCard);
    if (state.devicesWakeError) root.append(card(notice(state.devicesWakeError)));
    else if (!batCard) root.append(card(notice('Loading detected devices and wake status…')));
    return root;
  }
  const devices = Array.isArray(inv.devices) ? inv.devices : [];
  const batteries = Array.isArray(state.controllerBatteries) ? state.controllerBatteries
    : (Array.isArray(inv.controllerBatteries) ? inv.controllerBatteries : []);
  const isConnected = d => !(d.present === false || d.connected === false || d.state === 'Disconnected');
  const batteryOf = d => d.classification === 'Controller' ? batteries.find(b => b.deviceId === d.id) : null;
  const deviceTypes = Array.isArray(inv.deviceTypes) && inv.deviceTypes.length ? inv.deviceTypes
    : ['Automatic','Controller','Wireless Receiver','Mouse','Keyboard','Audio Device','Other Device'];

  if (active === 'devices') {
    const categories = Array.isArray(inv.categories) && inv.categories.length ? inv.categories
      : ['Controllers','Wireless Receivers','Mice','Keyboards','Audio Devices','Other Devices','Uncategorized'];
    const sortDevs = list => [...list].sort((a, b) => (isConnected(b) ? 1 : 0) - (isConnected(a) ? 1 : 0) || String(a.name || '').localeCompare(String(b.name || '')));
    const byCat = new Map(categories.map(c => [c, []]));
    for (const dev of sortDevs(devices)) {
      const cat = dev.category || (dev.classification === 'Controller' ? 'Controllers' : 'Uncategorized');
      (byCat.get(cat) || byCat.get('Uncategorized') || byCat.get('Other Devices')).push(dev);
    }
    let renderedAny = false;
    for (const cat of categories) {
      const items = byCat.get(cat) || [];
      if (!items.length) continue;
      renderedAny = true;
      const section = node('details', {class:'card stack',open:cat!=='Uncategorized','data-group':'category-'+cat},
        node('summary', {}, `${cat} (${items.length})`));
      for (const d of items) {
        const connected = isConnected(d);
        const bat = batteryOf(d);
        const batText = bat && Number.isInteger(bat.capacity) ? `${bat.capacity}%${bat.status ? ' · ' + bat.status : ''}` : '';
        const selectedType = d.manualClassification ? (d.deviceTypeOverride || d.deviceType || 'Controller') : 'Automatic';
        const detectedLabel = d.detectedCategory === 'Controllers' ? 'Controller'
          : d.detectedCategory === 'Wireless Receivers' ? 'Wireless Receiver' : 'Uncategorized';
        const typeSelect = select(deviceTypes.map(opt => [opt, opt === 'Automatic' ? `Automatic (${detectedLabel})` : opt]),
          selectedType, {'aria-label':'Device type for ' + d.name, disabled:!d.canClassify,
            onchange:e => h.deviceAction({action:'classify', id:d.id, name:e.target.value})});
        const audio = d.audio || {};
        const isBtHid = audio.transport === 'bluetooth' && audio.mode === 'bluetooth_hid';
        const canAudio = d.classification === 'Controller' && audio.supported && audio.available;
        let audioBox = null;
        if (audio.supported || audio.note || audio.enabled) {
          const body = node('div', {class:'device-audio-body'});
          const noteText = audio.note || (isBtHid && audio.available
            ? 'Routes audio output (3.5 mm headphone jack or built-in speaker) over Bluetooth through a managed PipeWire output, without blocking gamepad input.'
            : '');
          if (noteText) body.append(notice(noteText));
          if (canAudio) {
            const [outLbl, outBox] = check('Enable Audio Output', Boolean(audio.enabled));
            outBox.onchange = () => h.deviceAction({action:'audio', id:d.id, enabled:outBox.checked});
            const outRow = node('div', {class:'device-audio-row'}, outLbl);
            if (isBtHid && audio.enabled) {
              const curTarget = ['auto','jack','speaker'].includes(audio.outputTarget) ? audio.outputTarget : 'auto';
              const targetSel = select([['auto','Auto'],['jack','3.5 mm Jack'],['speaker','Built-in Speaker']], curTarget, {
                'aria-label':'Output Target for ' + d.name,
                onchange:e => h.deviceAction({action:'audio', id:d.id, enabled:true, outputTarget:e.target.value}),
              });
              outRow.append(node('label', {class:'device-audio-inline'}, node('span', {}, 'Output Target'), targetSel));
            }
            body.append(outRow);
          }
          audioBox = node('details', {class:'device-audio-box','data-group':'device-audio-'+d.id},
            node('summary', {}, 'Audio Configuration'), body);
        }
        const detailsList = node('dl', {class:'pc-summary-details'},
          node('div', {}, node('dt', {}, 'Original name'), node('dd', {}, d.originalName || d.name)),
          d.alias && node('div', {}, node('dt', {}, 'Custom name'), node('dd', {}, d.alias)),
          node('div', {}, node('dt', {}, 'Connection'), node('dd', {}, d.connection || 'Unknown')),
          d.location && node('div', {}, node('dt', {}, 'Location'), node('dd', {}, d.location)),
          Array.isArray(d.usbModel) && d.usbModel.length && node('div', {}, node('dt', {}, 'USB VID:PID'), node('dd', {}, d.usbModel.join(':'))),
          node('div', {}, node('dt', {}, 'Wake capability'), node('dd', {}, d.state || 'Unknown')),
          d.diagnostic && node('div', {}, node('dt', {}, 'Diagnostics'), node('dd', {}, d.diagnostic)));
        const rowItem = node('div', {class:'item stack device-item'},
          node('div', {class:'toolbar spread'},
            node('div', {}, node('strong', {class:'toolbar'}, bcmCompanion.deviceSymbol(d), d.name),
              items.some(other=>other!==d&&other.name===d.name)&&d.location&&node('small',{},' · '+d.location),
              node('div', {class:'toolbar'},
                status(d.connection || 'Unknown', ''),
                status(connected ? 'Connected' : 'Disconnected', connected ? 'online' : ''),
                batText && status('Battery ' + batText, bat.capacity <= 15 ? 'warn' : 'online')))),
          node('details', {'data-group':'device-'+d.id}, node('summary', {}, 'Device Details'),
            node('div', {class:'stack'},
            d.present !== false && button('Rename', async () => {
              const next = await bcmCompanion.ask('Device name (leave empty to restore original)', d.alias || d.name);
              if (next !== null) void h.deviceAction({action:'rename', id:d.id, name:next});
            }, {symbol:'edit'}),
              field('Device Type', typeSelect),
              audioBox,
              detailsList)));
        section.append(rowItem);
      }
      root.append(section);
    }
    if (!renderedAny) root.append(card(notice('No devices detected yet. Connect a controller or peripheral and tap Refresh Devices.')));
    const batCard = controllerBatterySection({
      ...state,
      controllerBatteries: batteries,
      controllerDevices: Array.isArray(state.controllerDevices) ? state.controllerDevices : devices,
    });
    if (batCard) root.append(batCard);
    return root;
  }

  // Wake Settings tab: Wake from Sleep, After Wake, Advanced Wake Settings (collapsed).
  const wakeEligible = devices.filter(d => d.classification === 'Controller' ||
    Boolean(d.manualClassification) || Boolean(d.deviceTypeOverride) || d.canToggle || d.enabled);
  const wakeSection = card(node('h2', {}, 'Wake from Sleep'),
    notice('Hardware wake permissions are independent of device type and After Wake actions.'));
  if (!wakeEligible.length) {
    wakeSection.append(notice('No wake-eligible controllers or peripherals detected.'));
  }
  for (const d of wakeEligible) {
    const connected = isConnected(d);
    const [wakeLabel, wakeBox] = check('Enable Wake', Boolean(d.enabled));
    wakeBox.disabled = !d.canToggle || Boolean(d.managerOnly) || state.pendingWake?.has(d.id);
    wakeBox.onchange = async () => {
      if (wakeBox.checked && (d.requiresWakeConfirmation || d.hubWake?.shared)) {
        if (!confirm('Enabling wake on a shared USB hub can allow other devices on that hub to wake the PC. Continue?')) {
          wakeBox.checked = false;
          return;
        }
      }
      const desired=wakeBox.checked;
      wakeBox.checked=Boolean(d.enabled);
      wakeBox.disabled=true;
      try {
        const result=await h.deviceAction({action:desired ? 'enable' : 'disable', id:d.id, confirmed:true});
        if(typeof result?.enabled==='boolean')wakeBox.checked=result.enabled;
      } finally { wakeBox.disabled=!d.canToggle||Boolean(d.managerOnly); }
    };
    const controls = [wakeLabel];
    if (d.canTest && inv.sessionSwitch?.canTest) {
      controls.push(button('Verify Wake', () => h.deviceAction({action:'test', id:d.id})));
    }
    wakeSection.append(node('div', {class:'item stack'},
      node('div', {class:'toolbar spread'},
        node('div', {}, node('strong', {class:'toolbar'}, bcmCompanion.deviceSymbol(d), d.name),
          notice([...new Set([d.connection, connected ? 'Connected' : 'Disconnected', d.state].filter(Boolean))].join(' · '))),
        row(...controls)),
      d.managerOnly && notice('Change this permission in Manager → Devices & Wake.'),
      typeof d.hardwareEnabled==='boolean' && notice((d.hubWake?'Hub':'Hardware')+' wake permission: '+(d.hardwareEnabled?'Enabled':'Disabled')+'. Physical wake support depends on the device and PC.'),
      d.hubWake && node('details',{'data-group':'wake-hub-'+d.id},node('summary',{},'Shared USB hub'),notice([d.hubWake.name,d.hubWake.location].filter(Boolean).join(' · '))),
      d.diagnostic && notice(d.diagnostic)));
  }
  root.append(wakeSection);

  // After Wake section: Switch to Game Mode + Allowed Controllers + Wake Automations.
  const setting = inv.sessionSwitch || {};
  const [gmLabel, gmBox] = check('Switch to Game Mode after Wake', Boolean(setting.enabled));
  gmBox.disabled = !setting.enabled && !setting.available;
  gmBox.onchange = () => {
    if (gmBox.checked && !confirm('An allowed controller reconnecting within 6 seconds after resume can close desktop apps and switch to Steam Game Mode. Enable this option?')) {
      gmBox.checked = false;
      return;
    }
    void h.deviceAction({action:'wake-session', enabled:gmBox.checked, confirmed:true});
  };
  const physicalControllers = devices.filter(d => d.classification === 'Controller' && d.connection !== 'Wireless receiver' && !d.steamReceiver);
  const allowedDetails = physicalControllers.length && setting.available ? node('details', {'data-group':'allowed-controllers'},
    node('summary', {}, 'Allowed Controllers'),
    node('div', {class:'stack'}, ...physicalControllers.map(d => {
      const [lbl, box] = check(`${d.name} (${isConnected(d) ? 'Connected' : 'Disconnected'})`, Boolean(d.gameModeEnabled));
      box.onchange = () => h.deviceAction({action:'session', id:d.id, enabled:box.checked});
      return lbl;
    }))) : null;
  const wakeAutoHost = node('div', {class:'stack'});
  if (globalThis.bcmCompanion?.wakeAutomations && pc.scopes.includes('automation')) {
    void globalThis.bcmCompanion.wakeAutomations(wakeAutoHost, data => h.companion(pc, 'automation', data), {
      onManageAll: () => { location.hash = '#actions'; },
    });
  } else {
    wakeAutoHost.append(notice('Grant Automation permission in Manager to edit Wake Automations from Remote.'));
  }
  root.append(card(
    node('h2', {}, 'After Wake'),
    gmLabel,
    notice(setting.available
      ? 'Allowed controllers can switch to Game Mode within 6 seconds after resume. Switching may close open desktop apps.' + (setting.last ? ' ' + setting.last : '')
      : 'Requires Controller support and Desktop / Game Mode Switch.'),
    allowedDetails,
    node('h3', {}, 'Wake Automations'),
    wakeAutoHost));

  // Advanced Wake Settings (collapsed).
  const adv = node('details', {class:'card'}, node('summary', {}, 'Advanced Wake Settings'));
  const advBody = node('div', {class:'stack'});
  const modes = inv.sleep?.modes?.length ? inv.sleep.modes : (inv.sleep?.states || []);
  if (modes.length) advBody.append(notice(`Kernel suspend modes: ${modes.join(', ')}${inv.sleep?.active ? ' · Active: ' + inv.sleep.active : ''}`));
  advBody.append(notice(`Shared reconnection window: ${inv.resumeWindow || 6} seconds.`));
  if (Array.isArray(inv.adapters) && inv.adapters.length) {
    advBody.append(node('h3', {}, 'Bluetooth Adapters'),
      ...inv.adapters.map(a => notice(`${a.name} (${a.location || 'Unavailable'}) · ${a.state}${a.diagnostic ? ' · ' + a.diagnostic : ''}`)));
  }
  if (Array.isArray(inv.diagnostics) && inv.diagnostics.length) {
    advBody.append(node('h3', {}, 'Diagnostics'), ...inv.diagnostics.map(m => notice(m)));
  }
  if (inv.wakeOnLan?.adapters?.length) {
    advBody.append(node('h3', {}, 'Wake-on-LAN Adapters (read-only)'),
      ...inv.wakeOnLan.adapters.map(a => notice(`${a.name || a.interface} · MAC ${a.mac || 'Unknown'} · ${a.driverState || a.state || ''}`)));
  }
  adv.append(advBody);
  root.append(adv);
  return root;
}

export function mappings(pc, state, h, kind, embedded = false) {
  const keyboard = kind === 'keyboard';
  const page = embedded ? null : title(keyboard ? 'Keyboard shortcuts' : 'Controllers',
    'Edits are saved on this device. Sync to validate and apply them on the PC.');
  if (!pc?.draft) return node('div', {}, page, card(notice('Pair a PC and complete the first sync.')));
  const config = pc.draft;
  const makeId = () => localId().replaceAll('-', '');
  const rows = keyboard ? config.keyboard : config.controllers[kind];
  const pending = !equal(rows, keyboard ? pc.base.keyboard : pc.base.controllers[kind]);
  const catalog = Array.isArray(state.actionCatalog?.selectable) ? state.actionCatalog : pc.snapshot.catalog;
  const actions = catalog.selectable.map(id => {
    const target = catalog.targets.find(t => 'target:' + t.target === id);
    return [id, target?.appKind?bcmCompanion.appLabel(target.appKind,target.label):target?.label || (id.includes('user-bcm-')?'Unavailable automation':id)];
  });
  const control = keyboard ? null : card(
    node('div',{class:'grid mapping-pickers'},field('Controller', select(KINDS.map(k => [k,LABELS[k]]), kind, {onchange:event => h.controller(event.target.value)})),
      field('Preferred controller', select(KINDS.map(k => [k,LABELS[k]]), config.preferred, {onchange:event =>
        h.edit(doc => { doc.preferred = event.target.value; })}))),
    node('label', {class:'check'}, node('input', {type:'checkbox', checked:config.controllerSync, onchange:event =>
      h.edit(doc => { doc.controllerSync = event.target.checked; })}), 'Synchronize mapping changes across controllers'),
    button('Restore default controller mappings', h.defaults));
  const editors = Object.entries(rows).map(([id, binding]) => editor(id, binding));
  if (state.newMapping) {
    const id = keyboard ? 'k-' + makeId() : makeId();
    const first = actions[0]?.[0] ?? '';
    editors.unshift(editor(id, keyboard ? {id, name:'', key:'A', modifiers:['CTRL','ALT'], action:first, enabled:true}
      : {name:'', buttons:[], action:first, hold_ms:1800, cooldown_ms:1500, enabled:true}, true));
  }
  return node('div', {class:'stack'}, page, control, card(
    node('div', {class:'toolbar spread'}, node('h2', {}, keyboard ? 'Saved shortcuts' : LABELS[kind]),
      row(keyboard && button('Restore default keyboard shortcuts',h.keyboardDefaults,{disabled:state.connection!=='Online'}),
        button('Add shortcut', h.addMapping, {kind:'primary', disabled:!actions.length || state.newMapping}))),
    pending && node('div', {}, status('Pending Changes','warn')),
    editors.length ? editors : notice('No mappings saved.')));

  function editor(id, binding, fresh = false) {
    const name = input(binding.name || '');
    const options = actions.some(([key]) => key === binding.action) ? actions : [[binding.action,binding.action], ...actions];
    const action = select(options, binding.action);
    if (fresh) {
      const suggestedName = () => Array.from(action.selectedOptions[0]?.textContent || '').slice(0,keyboard?70:100).join('');
      let customized = false;
      name.value = suggestedName();
      name.addEventListener('input', () => { customized = Boolean(name.value.trim()) && name.value !== suggestedName(); });
      action.addEventListener('change', () => { if (!customized) name.value = suggestedName(); });
    }
    const [enabledLabel, enabled] = check('Enabled', binding.enabled !== false);
    let comboInput, getRow, summary, timing;
    if (keyboard) {
      const key = select(KEYS, binding.key);
      const minimum = () => catalog.minHoldMs?.[action.value] ?? 100;
      const defaultHold = () => catalog.defaultHoldMs?.[action.value] ?? Math.max(1800,minimum());
      const hold = input(binding.hold_ms ?? defaultHold(), {type:'number',min:minimum(),max:15000});
      timing = field('Hold Time (ms)',hold);
      action.addEventListener('change',()=>{hold.min=minimum();hold.value=defaultHold();});
      const mods = MODIFIERS.map(m => check(m, binding.modifiers.includes(m)));
      comboInput = grid(field('Key', key), row(mods.map(([label]) => label)));
      getRow = () => ({...binding, id, hold_ms:Number(hold.value), key:key.value, modifiers:MODIFIERS.filter((_, i) => mods[i][1].checked)});
      summary = [...binding.modifiers, binding.key].join(' + ');
    } else {
      const btns = pc.snapshot.controllers[kind].buttons;
      const inputs = [0,1,2].map(i => select([['',i === 2 ? 'None' : 'Choose'], ...btns], binding.buttons[i] ?? ''));
      comboInput = grid(inputs.map((control, i) => field(i === 2 ? 'Third button (optional)' : 'Button ' + (i + 1), control)));
      const hold = input(binding.hold_ms, {type:'number', min:100, max:15000});
      const cooldown = input(binding.cooldown_ms ?? 1000, {type:'number', min:0, max:60000});
      timing = grid(field('Hold (ms)', hold), field('Cooldown (ms)', cooldown));
      action.addEventListener('change', () => {
        const target = catalog.targets.find(target => 'target:' + target.target === action.value);
        if (target && Number(hold.value) < target.minHoldMs) hold.value = target.minHoldMs;
      });
      getRow = () => ({...binding, buttons:inputs.map(control => control.value).filter(Boolean),
        hold_ms:Number(hold.value), cooldown_ms:Number(cooldown.value)});
      summary = row(binding.buttons.map(b => glyph(pc, kind, b)));
    }
    const save = () => h.edit(doc => {
      const current = keyboard ? doc.keyboard : doc.controllers[kind];
      current[id] = {...getRow(), name:name.value.trim(), action:action.value, enabled:enabled.checked};
      if (!keyboard && !doc.controllerSync && current[id].action !== binding.action) delete current[id].sync_id;
    }, true);
    return node('details', {open:fresh,'data-editor-key':kind+'-'+id,...(fresh?{'data-new-editor':''}:{})}, node('summary', {}, binding.name || (fresh ? 'New shortcut' : binding.action),
      node('span', {class:'muted'}, binding.enabled === false ? ' · Disabled' : '')),
      node('div', {class:'stack'}, summary, grid(field('Name', name), field('Action', action)), comboInput, timing,
        enabledLabel, row(button('Save locally', save, {kind:'primary'}),
          button(fresh ? 'Cancel' : 'Delete', fresh ? h.cancelMapping : () => {
            if (confirm('Delete this shortcut?')) h.edit(doc => {
              delete (keyboard ? doc.keyboard : doc.controllers[kind])[id];
            }, true);
          }, {kind:'danger'}))));
  }
}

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
  const actionSelect = select([['suspend','Suspend'],['shutdown','Shut down']], state.sleepTimerAction || 'suspend',
    {id:'sleep-timer-action','aria-label':'Timer action','data-deadline':String(state.sleepTimer)});
  const actionText = state.sleepTimerAction === 'shutdown' ? 'Shut down' : 'Suspend';
  const statusText = state.timerUnknown ? 'Timer status unknown. Retry cancellation.' : Number.isFinite(state.sleepTimer)
    ? `${actionText} ${sleepTimerLabel(state.sleepTimer)}`
    : sleepTimerLabel(state.sleepTimer);
  return node('section',{class:'card stack',id:'sleep-timer-card','aria-label':'Sleep timer'},
    node('div',{class:'toolbar spread'},node('h3',{},icon('timer'),'Sleep Timer'),
      node('span',{id:'sleep-timer-remaining',class:'small muted',role:'status'},statusText)),
    field('Action',actionSelect),
    node('div',{class:'toolbar'},
      ...bcmCompanion.timerMinutes.map(minutes => button(minutes + ' min', () => h.sleepTimer({minutes, action:actionSelect.value}),
        {title:'Run after ' + minutes + ' minutes'})),
      button('Cancel', () => h.sleepTimer({cancel:true}), {id:'sleep-timer-cancel',
        disabled:!state.timerUnknown&&!Number.isFinite(state.sleepTimer)})),
    notice('Suspends or shuts down the PC after the selected delay. Starting a new timer replaces the current one.'));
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
        id === 'displays' && displayPickerAvailable(pc,state) && displayTools(),
        id === 'power' && power && sleepTimerCard(state,h),
        node('div',{class:'action-list'},group.entries.filter(action => !action.openTimer).map(action => renderAction(group,action)))));
  });
  if (pc?.scopes.includes('automation') && (!category || category==='launcher')) {
    const host=node('div',{});
    const group=node('details',{class:'action-category','data-automations':'','data-action-category':'launcher',
      open:category==='launcher'||expanded.has('launcher')},
      node('summary',{},icon('automation'),node('span',{},'Apps & Automation')),host);
    group.ontoggle=()=>{
      if(!group.open)return;
      if(host.childElementCount){host.refreshCatalog?.();return;}
      if(!online){host.textContent='Connect to the PC to use these tools.';return;}
      bcmCompanion.actions(host,data=>h.companion(pc,'automation',data));
    };
    sections.unshift(group);
  }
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

export function canApplyDisplay(pc, state, name) {
  return state.connection === 'Online' && !state.applyingProfile && pc?.scopes.includes('control') &&
    Object.hasOwn(pc.draft?.displays ?? {}, name) && equal(pc.draft.displays[name], pc.base?.displays[name]);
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
  panel.append(field('Default Game Mode display', picker), row(saveBtn, button('Refresh', h.refreshDisplaysExtras, {symbol:'sync'})),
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
  const names = new Set([...inventory.map(display => display.name), ...Object.values(profiles).flatMap(p => Object.keys(p.outputs))]);
  const saved = Object.entries(profiles).map(([name, profile]) => displayEditor(name, profile));
  const standard=card(node('div', {class:'toolbar spread'}, node('h2', {}, 'Display Profiles'),
      button('New profile', h.addDisplay, {kind:'primary', disabled:state.newDisplay})),
      state.newDisplay && displayEditor('', {description:'', outputs:Object.fromEntries(inventory.map(d => [d.name, {
        enabled:d.enabled, primary:d.primary, scale:d.scale, orientation:d.orientation, position:d.position, mode:d.currentMode, hdr:d.hdr,
        ...(d.mirror ? {mirror:d.mirror} : {}), ...(d.vrr ? {vrr:d.vrr} : {}),
      }]))}), saved.length ? saved : notice('No profiles saved.'));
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
    node('div',{class:'sp-row'},first,second),standard,streaming,
    section('Connected Displays',connectedDisplays(pc,state,h)),
    section('Game Mode Display',gameModeDisplayPanel(pc,state,h)),
    section('HDMI-CEC',hdmiCecPanel(pc,state,h)),
    card(row(node('h2', {}, live ? 'Live layout inventory' : 'Saved layout inventory'),
      button('Detect displays', h.discover, {disabled:state.connection !== 'Online', symbol:'sync'})),
      inventory.length ? grid(inventory.map(d => node('div', {}, node('h3', {}, d.label || d.name),
        notice([d.name,d.currentMode,d.hdr ? 'HDR' : '', d.orientation,
          d.scale ? globalThis.CompanionDisplayLayout.formatScale(d.scale) : ''].filter(Boolean).join(' · ')))))
        : notice('No display inventory has been saved.')));

  function displayEditor(name, profile) {
    const editingNew = !name;
    const profileName = editingNew ? input('', {maxlength:41, placeholder:'living-room'}) : null;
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
      globalThis.CompanionDisplayLayout.render(canvas,hint,current,inventory,(id,x,y) => {
        outputs.get(id).setPosition(x,y);
        h.editorChanged?.();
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
      const liveInfo = inventory.find(display => display.name === connector);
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
      const mode = input(opt.mode || '', {placeholder:'1920x1080@60'});
      const availableModes = liveInfo?.modes || [];
      const modes = availableModes.length ? select([['','Use a detected mode'], ...availableModes.map(m => [m.value,m.label])], '',
        {'aria-label':'Detected modes for ' + connector, onchange:e => { if (e.target.value) mode.value = e.target.value; redrawLayout(); }}) : null;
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
        node('div',{class:'stack'},field('Resolution @ refresh rate',mode),modes && field('Detected mode',modes)),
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
    for (const connector of names) addOutput(connector, Object.hasOwn(profile.outputs, connector) ? profile.outputs[connector] : {}, Object.hasOwn(profile.outputs, connector));
    refreshMirrorSources();
    redrawLayout();
    let stagedProfile;
    const store = async () => {
      if (saveButton.disabled) return;
      const id = name || profileName.value;
      saveButton.disabled = true;
      saveButton.textContent = 'Saving…';
      try {
        await h.edit(doc => {
          if (editingNew && Object.hasOwn(doc.displays, id)&&!equal(stagedProfile,doc.displays[id])) throw Error('A profile with this name already exists.');
          const edited = Object.create(null);
          for (const [key, output] of outputs) { const opt = output.collect(); if (opt) edited[key] = opt; }
          const editedProfile = {description:description.value, outputs:edited};
          const currentAudio = editedAudio();
          if (currentAudio !== undefined) editedProfile.audio = currentAudio;
          stagedProfile=doc.displays[id] = editingNew ? editedProfile : mergeDisplayEdit(stagedProfile||profile, editedProfile,
            Object.hasOwn(doc.displays, id) ? doc.displays[id] : undefined);
        });
      } finally {
        saveButton.disabled = false;
        saveButton.textContent = 'Save profile';
      }
    };
    const saveButton = button('Save profile', store, {kind:'primary'});
    const applyButton = !editingNew && button('Apply', event => {
      event.preventDefault();
      event.stopPropagation();
      h.apply(name);
    }, {disabled:!canApplyDisplay(pc,state,name)});
    if (applyButton) {
      applyButton.dataset.applyProfile = name;
      applyButton.setAttribute('aria-label','Apply ' + name);
    }
    return node('details', {open:editingNew,'data-editor-key':'display-'+name,...(editingNew?{'data-new-editor':''}:{})}, node('summary', {class:applyButton && 'profile-summary'},
      applyButton ? node('span',{},name) : 'New profile', applyButton),
      node('div', {class:'stack'}, profileName && field('Profile name', profileName), field('Description', description),
        node('div', {class:'display-workspace'}, node('div',{class:'stack'},canvas,hint,snapLabel),list),
        node('details', {}, node('summary', {}, 'Audio output'),
          grid(field('Audio behavior', audioMode), field('Playback output', audioOutput)),
          row(moveLabel, scanAudio), audioStatus),
        row(field('Add connector', extraOutput), button('Add output', () => {
          addOutput(extraOutput.value.trim(), {enabled:true}, true);
          redrawLayout();
        })),
        row(saveButton, !editingNew && pc.scopes.includes('control') && button('Preview saved layout',() => h.displayCheck(name,false)),
          !editingNew && pc.scopes.includes('control') && button('Test saved audio',() => h.displayCheck(name,true)),
          editingNew ? button('Cancel',h.cancelDisplay) :
          button('Delete', () => { if (confirm('Delete this display profile?')) h.edit(doc => {
            if (!equal(profile, doc.displays[name])) throw Error('The saved profile changed. Review it before deleting.');
            delete doc.displays[name];
          }); }, {kind:'danger'}))));
  }
}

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
          if (file && confirm('Replace this section on the PC with the selected profile?') &&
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
      }),button('Close',() => {
        if (settingsHaveDrafts(aliasList) && !confirm('Discard unsaved alias edits?')) return;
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
