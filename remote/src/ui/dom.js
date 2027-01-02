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
  privacy:'M5 10h14v11H5z M8 10V7a4 4 0 0 1 8 0v3 M12 14v3',
  bell:'M4 17h16l-2-3V9a6 6 0 0 0-12 0v5z M10 20q2 3 4 0',
  guide:'M12 6Q7 2 2 5v15q5-3 10 1 5-4 10-1V5q-5-3-10 1v15',
  dashboard:'M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z',
  keyboard:'M4 5h16a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2Z M6 9h1m3 0h1m3 0h1m3 0h1M6 13h1m3 0h1m3 0h1m3 0h1M8 16h8',
  keycap:'M5 3h14a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2Z M7.5 6h9a1 1 0 0 1 1 1v7a1 1 0 0 1-1 1h-9a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1Z M10 10.5h4',
  command:'M15 6v12a3 3 0 1 0 3-3H6a3 3 0 1 0 3 3V6a3 3 0 1 0-3 3h12a3 3 0 1 0-3-3',
  activity:'M22 12h-4l-3 9L9 3l-3 9H2',
  microphone:'M9 5a3 3 0 0 1 6 0v7a3 3 0 0 1-6 0z M6 11v1a6 6 0 0 0 12 0v-1 M12 18v4m-4 0h8',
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
  close:'M18 6 6 18M6 6l12 12',
  download:'M12 3v12m0 0-4-4m4 4 4-4M4 17v2a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-2',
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
