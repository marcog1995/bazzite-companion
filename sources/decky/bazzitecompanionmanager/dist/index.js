/* Bazzite Companion — compact Game Mode mapping editor.
 * All selections happen inside our own route: Steam popup dropdowns may reset
 * the surrounding Decky panel. Native Focusable rows preserve D-pad traversal.
 */
const React = window.SP_REACT;
const UI = window.DFL;
const factory = window.__DECKY_SECRET_INTERNALS_DO_NOT_USE_OR_YOU_WILL_BE_FIRED_deckyLoaderAPIInit;
if (!React || !UI || !factory) throw new Error('Decky Loader frontend API unavailable');
let api;
try { api = factory.connect(2, 'Bazzite Companion'); }
catch (_) { api = factory.connect(1, 'Bazzite Companion'); }
const getMappings = api.callable('get_mappings');
const saveMappings = api.callable('save_mappings');
const getReference = api.callable('get_reference');
const { useState, useEffect, useRef } = React;
const h = React.createElement;
const { ButtonItem, TextField, ToggleField, SliderField, PanelSection, PanelSectionRow, Focusable } = UI;
const ROUTE = '/bazzite-companion-manager/controller-editor';
const PICKER_ROUTE = ROUTE + '/picker';
const HOME_ROUTE = '/bazzite-companion-manager/home';
const REFERENCE_ROUTE = '/bazzite-companion-manager/view-mappings';
// Steam's B/Circle button navigates the route history, not React's local state.
// The landing page, editor and picker therefore each occupy one route step.
let editorCache = null;
let activePicker = null;
let autoOpenDestination = null;
const PAGE_SIZE = 24;
const CONTROLLERS = [
  { data: 'steam', label: 'Steam' }, { data: 'dualsense', label: 'DualSense' },
  { data: 'dualshock4', label: 'DualShock 4' }, { data: 'xbox', label: 'Xbox' },
];
const buttonNames = {
  dualsense: { MOD: 'Create', MENU: 'Options', L3: 'L3', R3: 'R3', A: 'Cross', B: 'Circle', X: 'Square', Y: 'Triangle' },
  dualshock4: { MOD: 'Share', MENU: 'Options', L3: 'L3', R3: 'R3', A: 'Cross', B: 'Circle', X: 'Square', Y: 'Triangle' },
  xbox: { MOD: 'View', MENU: 'Menu', L1: 'LB', R1: 'RB', L2: 'LT', R2: 'RT', L3: 'L3', R3: 'R3' },
  steam: { QAM: 'Quick Access', VIEW: 'View', MENU: 'Menu', LT: 'LT', RT: 'RT', L3: 'L3', R3: 'R3' },
};
const buttonLabel = (button, kind) => buttonNames[kind]?.[button] || String(button).replaceAll('_', ' ');
const copy = data => ({ ...data, bindings: (data.bindings || []).map(b => ({ ...b, buttons: [...b.buttons] })) });
const shortcutName = action => Array.from(action.name || action.label).slice(0,100).join('');
const keyOf = buttons => [...buttons].sort().join('+');
const txt = (text, color = '#b8c8d9') => h('div', { style: { color, fontSize: 14, lineHeight: 1.45, margin: '5px 0' }, role: 'status' }, text);
const section = (title, child, extra = {}) => h('div', { style: { marginBottom: 14, ...extra } },
  h('div', { style: { color: '#b8c8d9', fontWeight: 600, fontSize: 13, marginBottom: 7 } }, title), child);
const row = (...children) => h(Focusable || 'div', { 'flow-children': 'row', style: {
  display: 'flex', flexDirection: 'row', flexWrap: 'wrap', gap: 10, alignItems: 'center', width: '100%',
} }, ...children);
const button = (text, callback, disabled = false, key = null) => h(ButtonItem, {
  key: key || text, layout: 'below', disabled, onClick: callback,
}, text);
const choiceGrid = (options, picker, onSelect, current) => h(Focusable || 'div', {
  'flow-children': 'column', style: { display: 'flex', flexDirection: 'column', gap: 4, marginBottom: 8 },
}, ...options.map((opt, index) => h(ButtonItem, {
  key: 'opt-' + opt.id, layout: 'below', onClick: () => onSelect(opt),
  preferredFocus: index === 0, autoFocus: index === 0,
  style: { minHeight: 32, maxHeight: 37, height: 35, padding: '3px 10px', width: '100%',
    fontSize: 13, textAlign: 'left', border: opt.id === current ? '1px solid #8bb8ff' : '1px solid rgba(255,255,255,.13)' },
}, (opt.id === current ? '✓ ' : '') + opt.label + (opt.detail ? ' · ' + opt.detail : ''))));

const panel = (children, css = {}) => h('div', { style: {
  borderRadius: 12, border: '1px solid rgba(255,255,255,.12)', background: 'rgba(24,33,45,.8)',
  padding: 18, marginBottom: 14, ...css,
} }, children);
function validate(data) {
  if (!data?.installed) return 'Install the controller readers in the KDE Manager first.';
  const used = new Set();
  for (const b of data.bindings) {
    if (!b.name?.trim()) return 'Enter a shortcut name.';
    if (b.buttons.length < 2 || b.buttons.length > 3 || new Set(b.buttons).size !== b.buttons.length)
      return 'Choose two or three different buttons.';
    if (!b.buttons.every(key => data.buttons.includes(key))) return 'A button is not available on this controller.';
    const action = data.actions.find(a => a.id === b.action);
    if (!action &&
        !(data.dormantActions || []).includes(b.action)) return 'Choose an available action.';
    if (!Number.isInteger(b.hold_ms) || b.hold_ms < 100 || b.hold_ms > 15000) return 'Hold time must be 100–15000 ms.';
    const minReq = action?.minHoldMs ?? data.dormantHoldMs?.[b.action] ?? 100;
    if (b.hold_ms < minReq) return `${b.name}: requires at least ${minReq} ms hold time.`;
    if (!Number.isInteger(b.cooldown_ms) || b.cooldown_ms < 0 || b.cooldown_ms > 60000) return 'Cooldown must be 0–60000 ms.';
    const code = keyOf(b.buttons);
    if (used.has(code)) return 'A different shortcut already uses these buttons.';
    used.add(code);
  }
  return '';
}
const drafts = new Map();
function EditorPage(props) {
  // The picker is a real Steam navigation entry. B/Circle returns to the
  // previous editor route instead of closing the entire plugin.
  const pickerRoute = props?.pickerRoute === true;
  const [which, setWhich] = useState(() => editorCache?.which ?? null);
  const [data, setData] = useState(() => editorCache?.data ? copy(editorCache.data) : null);
  const [selected, setSelected] = useState(() => editorCache?.selected ?? 0);
  const [dirty, setDirty] = useState(() => Boolean(editorCache?.dirty));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [picker, setPicker] = useState(() => pickerRoute ? activePicker : null); // one route level per picker
  const [search, setSearch] = useState('');
  const [page, setPage] = useState(0);
  const [confirmRemove, setConfirmRemove] = useState(false);
  const [confirmDiscard, setConfirmDiscard] = useState(false);
  const seq = useRef(0);
  const mounted = useRef(false);
  const load = async kind => {
    const token = ++seq.current;
    setBusy(true); setError(''); setNotice(''); setPicker(null); setConfirmRemove(false); setConfirmDiscard(false);
    try {
      const response = await (kind ? getMappings(kind) : getMappings());
      if (!mounted.current || token !== seq.current) return;
      kind = response.which;
      const saved = drafts.get(kind);
      const next = saved?.data || response;
      const selection = saved?.selected ?? 0;
      editorCache = { data: copy(next), which: kind, selected: selection, dirty: Boolean(saved) };
      setData(copy(next)); setWhich(kind); setSelected(selection); setDirty(Boolean(saved));
      if (saved) setNotice('Unsaved changes restored.');
    } catch (ex) {
      if (mounted.current && token === seq.current) setError(String(ex?.message || ex));
    } finally {
      if (mounted.current && token === seq.current) setBusy(false);
    }
  };
  useEffect(() => {
    mounted.current = true;
    if (!pickerRoute) activePicker = null; // also handles native B/Circle back
    if (!editorCache?.data) load();
    return () => {
      mounted.current = false; ++seq.current;
      // Keep the draft when navigating editor -> picker, but not after exit.
      if (pickerRoute) activePicker = null;
      else if (!activePicker) editorCache = null;
    };
  }, []);
  useEffect(() => {
    if (data) editorCache = { data: copy(data), which, selected, dirty };
    if (dirty && data) drafts.set(which, { data: copy(data), selected });
  }, [data, which, selected, dirty]);
  const apply = patch => {
    if (!data?.bindings[selected] || busy) return;
    const next = copy(data);
    next.bindings[selected] = { ...next.bindings[selected], ...patch };
    drafts.set(which,{ data: next, selected });
    editorCache = { data: copy(next), which, selected, dirty: true };
    setData(next); setDirty(true); setError(''); setNotice(''); setConfirmRemove(false);
  };
  const chooseController = kind => {
    if (busy || kind === which) return;
    if (dirty) { setError('Save or discard your changes before switching controllers.'); return; }
    load(kind);
  };
  const chooseMapping = index => {
    setSelected(index); setConfirmRemove(false); setError('');
    if (data) editorCache = { data: copy(data), which, selected: index, dirty };
    if (dirty && data) drafts.set(which,{ data: copy(data), selected: index });
    closePicker();
  };
  const openPicker = (type, slot) => {
    if (!data) return;
    editorCache = { data: copy(data), which, selected, dirty };
    activePicker = { type, slot };
    setSearch(''); setPage(0); setError('');
    UI.Navigation.Navigate(PICKER_ROUTE);
  };
  const closePicker = () => {
    activePicker = null;
    setPicker(null); setSearch(''); setPage(0);
    if (pickerRoute) UI.Navigation.NavigateBack();
  };
  const add = () => {
    if (!data?.installed || !data.actions.length || busy || data.bindings.length >= 80) return;
    const used = new Set(data.bindings.map(b => keyOf(b.buttons)));
    let pair;
    for (let i = 0; i < data.buttons.length && !pair; i++)
      for (let j = i + 1; j < data.buttons.length && !pair; j++) {
        const candidate = [data.buttons[i], data.buttons[j]];
        if (!used.has(keyOf(candidate))) pair = candidate;
      }
    if (!pair) { setError('No unused button combination is available.'); return; }
    const next = copy(data);
    const initialAction = next.actions[0];
    next.bindings.push({ name: shortcutName(initialAction), autoName: true, buttons: pair,
      action: initialAction.id, hold_ms: Math.max(1800, initialAction.minHoldMs ?? 100),
      cooldown_ms: 1500, enabled: true });
    const index = next.bindings.length - 1;
    drafts.set(which,{ data: next, selected: index });
    editorCache = { data: copy(next), which, selected: index, dirty: true };
    setData(next); setSelected(index); setDirty(true); setError(''); setNotice(''); setConfirmRemove(false);
    activePicker = { type: 'action' };
    UI.Navigation.Navigate(PICKER_ROUTE);
  };
  const remove = () => {
    if (!confirmRemove) { setConfirmRemove(true); return; }
    const next = copy(data);
    next.bindings.splice(selected, 1);
    const index = Math.max(0, Math.min(selected, next.bindings.length - 1));
    drafts.set(which,{ data: next, selected: index });
    editorCache = { data: copy(next), which, selected: index, dirty: true };
    setData(next); setSelected(index); setDirty(true); setConfirmRemove(false); setError(''); setNotice(''); closePicker();
  };
  const save = async () => {
    if (!data || !dirty || busy) return;
    const problem = validate(data);
    if (problem) { setError(problem); return; }
    setBusy(true); setError(''); setNotice('');
    try {
      const bindings = data.bindings.map(({ autoName, ...binding }) => binding);
      const result = await saveMappings(which, bindings, data.revision);
      if (!mounted.current) return;
      drafts.delete(which);
      editorCache = { data: copy(result.state), which, selected: Math.min(selected, Math.max(0, result.state.bindings.length - 1)), dirty: false };
      setData(copy(result.state)); setSelected(n => Math.min(n, Math.max(0, result.state.bindings.length - 1)));
      setDirty(false); setNotice(result.message || 'Changes saved and synchronized.'); closePicker();
    } catch (ex) { if (mounted.current) setError(String(ex?.message || ex)); }
    finally { if (mounted.current) setBusy(false); }
  };
  const discard = () => {
    if (dirty && !confirmDiscard) { setConfirmDiscard(true); return; }
    drafts.delete(which); setConfirmDiscard(false); load(which);
  };
  const binding = data?.bindings[selected] || null;
  const action = data?.actions.find(a => a.id === binding?.action);
  const minHold = action?.minHoldMs ?? data?.dormantHoldMs?.[binding?.action] ?? 100;
  const slots = [binding?.buttons[0] || '', binding?.buttons[1] || '', binding?.buttons[2] || ''];
  const chooseButton = value => {
    const next = [...slots];
    if (value && next.some((v, i) => v === value && i !== picker.slot)) {
      setError('That button is already used in this shortcut. Choose a different button.'); return;
    }
    next[picker.slot] = value;
    apply({ buttons: next.filter(Boolean) }); closePicker();
  };
  const pickerOptions = !picker ? [] : picker.type === 'mapping'
    ? data.bindings.map((b, i) => ({ id: String(i), label: b.name || b.action,
      detail: b.buttons.map(key => buttonLabel(key, which)).join(' + '), index: i }))
    : picker.type === 'action' ? data.actions
    : [ ...(picker.slot === 2 ? [{ id: '', label: 'None (two-button shortcut)' }] : []),
      ...data.buttons.map(b => ({ id: b, label: buttonLabel(b, which) })) ];
  const term = search.toLowerCase().trim();
  const filtered = pickerOptions.filter(opt => (opt.label + ' ' + (opt.detail || '') + ' ' + opt.id).toLowerCase().includes(term));
  const maxPage = Math.max(0, Math.ceil(filtered.length / PAGE_SIZE) - 1);
  const shown = filtered.slice(Math.min(page, maxPage) * PAGE_SIZE, (Math.min(page, maxPage) + 1) * PAGE_SIZE);
  const selectChoice = opt => {
    if (picker.type === 'mapping') chooseMapping(opt.index);
    else if (picker.type === 'action') {
      const nextHold = Math.max(binding?.hold_ms || 1800, opt.minHoldMs ?? 100);
      apply({ action: opt.id, hold_ms: nextHold,
        name: binding.autoName ? shortcutName(opt) : binding.name });
      closePicker();
    }
    else chooseButton(opt.id);
  };
  return h(Focusable || 'div', { 'flow-children': 'column', style: {
    width: '100%', height: 'calc(100dvh - 84px)', maxHeight: 'calc(100dvh - 84px)',
    minHeight: 0, boxSizing: 'border-box', color: '#f2f6fc',
    padding: '68px 22px 104px', overflowY: 'auto', overflowX: 'hidden',
    scrollPaddingTop: 70, scrollPaddingBottom: 110, overscrollBehavior: 'contain', fontFamily: 'inherit',
  } },
    row(h('div', { style: { flex: '1 1 320px' } },
      h('h1', { style: { margin: '0 0 5px', fontSize: 25 } }, picker ? 'Choose an option' : 'Controller Mapping Editor'),
      !picker && txt('Game Mode · Controller shortcuts')),
      !picker && button('Back', () => UI.Navigation?.NavigateBack?.(), false, 'back'),
      !picker && button(dirty ? 'Save changes *' : 'Saved', save, busy || !dirty || !data?.installed, 'save')),
    !picker && panel(h(React.Fragment, null,
      row(...[...CONTROLLERS].sort((a,b)=>{
        const order=data?.controllerOrder||CONTROLLERS.map(x=>x.data);
        return order.indexOf(a.data)-order.indexOf(b.data);
      }).map(controller => button(
        (controller.data === which ? '● ' : '') + controller.label,
        () => chooseController(controller.data), busy || controller.data === which, controller.data))),
      data && txt(`${data.bindings.length} shortcuts · ${data.installed ? 'Readers installed' : 'Readers not installed'}`),
      dirty && txt('Unsaved changes — use Save changes to synchronize all controller profiles.', '#ffcf7d'),
      data && data.bindings.some(a => a.enabled !== false && a.buttons.length === 2 && data.bindings.some(b => b.enabled !== false && b.buttons.length === 3 && a.buttons.every(k => b.buttons.includes(k)))) &&
        txt('Overlapping shortcuts: a three-button chord has priority when completed first; shared pairs wait at least 650 ms.', '#ffcf7d'),
      busy && txt('Loading or saving…'),
      error && txt('Error: ' + error, '#ffa2a2'),
      notice && txt(notice, '#a9efb8'))),
    data && (picker ? panel(h(React.Fragment, null,
      h('h2', { style: { margin: '0 0 10px', fontSize: 20 } },
        picker.type === 'mapping' ? 'Choose shortcut' : picker.type === 'action' ? 'Choose action' : `Choose button ${picker.slot + 1}`),
      choiceGrid(shown, picker, selectChoice,
        picker.type === 'mapping' ? String(selected) : picker.type === 'action' ? binding?.action : slots[picker.slot]),
      !shown.length && txt('No matching choices.'),
      maxPage > 0 && row(button('Previous page', () => setPage(Math.max(0, page - 1)), page <= 0, 'page-prev'),
        txt(`Page ${Math.min(page, maxPage) + 1} / ${maxPage + 1} · ${filtered.length} choices`),
        button('Next page', () => setPage(Math.min(maxPage, page + 1)), page >= maxPage, 'page-next')),
      picker.type === 'action' && pickerOptions.length > PAGE_SIZE &&
        section('Optional search', h(TextField, { value: search, placeholder: 'Filter actions by name',
          onChange: v => { setSearch(String(v?.target?.value ?? v ?? '')); setPage(0); } })),
      button('Back to editor', closePicker, false, 'picker-back')
    )) : panel(h(React.Fragment, null,
      row(button(`Shortcut: ${binding?.name || 'Choose a shortcut'} ▾`, () => openPicker('mapping'),
        busy || !data.bindings.length, 'choose-mapping'),
      button('+ Add', add, busy || !data.installed || data.bindings.length >= 80, 'add'),
      button(confirmRemove ? 'Confirm delete' : 'Delete', remove, busy || !binding, 'delete'),
      button(confirmDiscard ? 'Confirm discard' : 'Discard', discard, busy || !dirty, 'discard')),
      confirmRemove && txt('Select Confirm delete again to delete this shortcut.', '#ffcf7d'),
      confirmDiscard && txt('Select Confirm discard again to reload saved settings.', '#ffcf7d'),
      binding ? h(React.Fragment, null,
        section('Shortcut name', h(TextField, { value: binding.name || '', disabled: busy,
          onChange: v => apply({ name: String(v?.target?.value ?? v ?? ''), autoName: false }) }),
          { maxWidth: 650 }),
        section('Action', row(button(`${action?.label || (binding.action ? 'Unavailable · ' + binding.action : 'Select action')} ▾`, () => openPicker('action'), busy, 'action-picker'))),
        section('Button combination · select two or three', row(...slots.map((key, index) =>
          button(`Button ${index + 1}: ${key ? buttonLabel(key, which) : 'None'} ▾`,
            () => openPicker('button', index), busy, `slot-${index}`)))),
        row(h('div', { style: { flex: '1 1 250px' } },
          section('Hold time', h(SliderField, { label: `${binding.hold_ms} ms`, min: minHold, max: 15000,
            step: 50, value: binding.hold_ms, showValue: true, disabled: busy,
            onChange: v => apply({ hold_ms: Math.max(minHold, Math.min(15000, Math.round(v))) }) }))),
          h('div', { style: { flex: '1 1 250px' } },
          section('Cooldown', h(SliderField, { label: `${binding.cooldown_ms ?? 0} ms`, min: 0, max: 60000,
            step: 100, value: binding.cooldown_ms ?? 0, showValue: true, disabled: busy,
            onChange: v => apply({ cooldown_ms: Math.max(0, Math.min(60000, Math.round(v))) }) })))),
        h(ToggleField, { label: 'Shortcut enabled', checked: binding.enabled !== false, disabled: busy,
          onChange: value => apply({ enabled: value }) })
      ) : txt('Add a shortcut or select an existing one to start editing.'),
      txt('Changes use the existing synchronized Manager configuration; no separate plugin settings.')))),
  );
}
function MappingGlyph({ kind, token, glyphs }) {
  const ops = glyphs?.[kind]?.[token] || [['r',5,9,22,14],['t',String(token)]];
  return h('span', { title: String(token), style: { flex: '0 0 34px', width: 34, height: 34,
    display: 'inline-flex', alignItems: 'center', justifyContent: 'center',
    border: '1px solid #7394ba', borderRadius: 9, background: '#dce8f8', color: '#123453' } },
    h('svg', { width: 27, height: 27, viewBox: '0 0 32 32', fill: 'none', stroke: 'currentColor',
      strokeWidth: 2.0, strokeLinecap: 'round', strokeLinejoin: 'round', 'aria-label': String(token) },
      ...ops.map((op,i) => {
        if (op[0] === 'l') return h('line',{key:i,x1:op[1],y1:op[2],x2:op[3],y2:op[4]});
        if (op[0] === 'r') return h('rect',{key:i,x:op[1],y:op[2],width:op[3],height:op[4],rx:2});
        if (op[0] === 'c') return h('circle',{key:i,cx:op[1],cy:op[2],r:op[3]});
        if (op[0] === 'p') return h('polygon',{key:i,points:op.slice(1).reduce((out,n,j)=>{
          if (j%2===0)out.push(n+','+op[j+2]);return out;
        },[]).join(' ')});
        if (op[0] === 't') return h('text',{key:i,x:16,y:16,stroke:'none',fill:'currentColor',
          fontSize:String(op[1]).length>2?9:12,textAnchor:'middle',dominantBaseline:'central',
          fontFamily:'system-ui,Arial',fontWeight:700},String(op[1]));
        return null;
      })));
}
function MappingReferencePage() {
  const [reference, setReference] = useState(null);
  const [index, setIndex] = useState(0);
  const [error, setError] = useState('');
  const scrollRef = useRef(null);
  // These are Steam navigation buttons, distinct from browser Gamepad API indices.
  const pad = UI.GamepadButton || {
    BUMPER_LEFT: 5, BUMPER_RIGHT: 6, DIR_UP: 9, DIR_DOWN: 10, DIR_LEFT: 11, DIR_RIGHT: 12,
  };
  const order = reference?.controllerOrder ?? [];
  const selected = order[index];
  const section = reference?.sections?.[selected];
  const entries = section?.entries ?? [];
  const change = direction => {
    if (order.length > 1) setIndex(current => (current + direction + order.length) % order.length);
  };
  const scroll = distance => {
    if (scrollRef.current) scrollRef.current.scrollTop += distance;
  };
  const refresh = async () => {
    setError('');
    try {
      const response = await getReference();
      setReference(response);
      setIndex(Math.max(0,response.controllerOrder.indexOf(response.preferredController)));
    } catch (ex) {
      setError(String(ex?.message || ex));
    }
  };
  useEffect(() => { void refresh(); }, []);
  useEffect(() => {
    if (scrollRef.current) scrollRef.current.scrollTop = 0;
  }, [selected]);

  const onButtonDown = event => {
    const { button, is_repeat } = event.detail;
    if (button !== pad.BUMPER_LEFT && button !== pad.BUMPER_RIGHT) return;
    event.preventDefault();
    event.stopPropagation();
    if (!is_repeat) change(button === pad.BUMPER_LEFT ? -1 : 1);
  };
  const onDirection = event => {
    switch (event.detail.button) {
      case pad.DIR_UP: scroll(-76); break;
      case pad.DIR_DOWN: scroll(76); break;
      case pad.DIR_LEFT: if (!event.detail.is_repeat) change(-1); break;
      case pad.DIR_RIGHT: if (!event.detail.is_repeat) change(1); break;
      default: return false;
    }
    event.preventDefault();
    event.stopPropagation();
  };
  const onKeyDown = event => {
    switch (event.key) {
      case 'ArrowUp': scroll(-76); break;
      case 'ArrowDown': scroll(76); break;
      case 'ArrowLeft': case 'PageUp': if (!event.repeat) change(-1); break;
      case 'ArrowRight': case 'PageDown': if (!event.repeat) change(1); break;
      default: return;
    }
    event.preventDefault();
    event.stopPropagation();
  };
  const profileButton = (text, label, direction) => h(ButtonItem, {
    layout: 'below', onClick: () => change(direction), 'aria-label': label, title: label,
    style: { minHeight: 34, minWidth: 42, padding: '4px 10px', textAlign: 'center' },
  }, text);

  return h(Focusable || 'div', {
    'flow-children': 'column', onButtonDown, onGamepadDirection: onDirection, onKeyDown,
    actionDescriptionMap: { [pad.BUMPER_LEFT]: 'Previous profile', [pad.BUMPER_RIGHT]: 'Next profile' },
    style: { width: '100%', height: 'calc(100dvh - 84px)', minHeight: 0,
      boxSizing: 'border-box', display: 'flex', flexDirection: 'column', padding: '68px 24px 0',
      color: '#f2f6fc' },
  }, h('div', {
    ref: scrollRef, role: 'region', 'aria-label': 'Controller mappings',
    style: { flex: 1, minHeight: 0, overflowY: 'auto', overscrollBehavior: 'contain',
      scrollbarGutter: 'stable', padding: '0 4px 28px' },
  },
  h('header', {
    style: { position: 'sticky', top: 0, zIndex: 1, background: '#182331',
      padding: '5px 12px 9px', borderRadius: 9, marginBottom: 8 },
  },
  h('h1', { style: { margin: '0 0 4px', fontSize: 16 } }, 'View Mappings'),
  section && h(Focusable || 'div', {
    'flow-children': 'row', style: { display: 'flex', alignItems: 'center', gap: 12 },
  },
  profileButton('‹', 'Previous controller profile (L1 / LB)', -1),
  h('div', { 'aria-live': 'polite', style: { flex: 1, minWidth: 0 } },
    h('strong', { style: { fontSize: 18 } }, section.title),
    h('div', { style: { fontSize: 12, color: '#b8c8d9' } },
      index + 1, ' / ', order.length, ' · ', entries.length, ' shortcuts · L1/R1 or ←/→ · ↑/↓ to scroll')),
  profileButton('›', 'Next controller profile (R1 / RB)', 1))),
  error ? h('div', null, txt(error, '#ffa2a2'), button('Retry', refresh))
    : !reference ? txt('Loading saved mappings…')
    : !entries.length ? txt('No saved mappings for this controller.')
    : h('ul', {
      style: { listStyle: 'none', margin: 0, padding: 0, display: 'grid', gap: 7 },
    }, entries.map((entry, i) => h('li', {
      key: i, style: { display: 'flex', alignItems: 'center', gap: 12, flexWrap: 'wrap',
        minHeight: 54, padding: '8px 12px', borderRadius: 8,
        border: '1px solid rgba(255,255,255,.14)', background: '#172231' },
    },
    h('div', { style: { display: 'flex', flex: '0 0 138px', gap: 4, alignItems: 'center' } },
      ...entry.tokens.flatMap((token, j) => [
        ...(j ? [h('span', { key: 'plus-' + j, 'aria-hidden': true }, '+')] : []),
        h(MappingGlyph, { key: token, kind: selected, token, glyphs: reference.glyphs }),
      ])),
    h('strong', { style: { flex: '1 1 190px', overflowWrap: 'anywhere' } }, entry.action),
    h('span', { style: { fontSize: 13, color: '#b8c8d9' } },
      [entry.hold, entry.enabled === false && 'Disabled', entry.available === false && 'Unavailable']
        .filter(Boolean).join(' · ')))))));
}

function PluginIcon() {
  return h('img', { src: '__COMPANION_DECKY_ICON__', alt: '', width: 22, height: 22 });
}
function PluginHome() {
  useEffect(() => {
    if (autoOpenDestination) {
      const target=autoOpenDestination;
      autoOpenDestination=null;
      UI.Navigation.Navigate(target);
    }
  }, []);
  return h(Focusable || 'div', { 'flow-children': 'column',
    style: { padding: '28px 24px 96px', color: '#f2f6fc' } },
    h('h1', null, 'Bazzite Companion'),
    txt('View saved shortcuts or open the mapping editor.'),
    button('Open Mapping Editor', () => { editorCache = null; UI.Navigation.Navigate(ROUTE); }, false, 'reopen-editor'),
    button('View Mappings', () => UI.Navigation.Navigate(REFERENCE_ROUTE), false, 'view-reference'),
    button('Back', () => UI.Navigation.NavigateBack?.(), false, 'leave-plugin'));
}
// One adapter per SharedJSContext. No dependency on React mount or panel lifetime.
function steamAdapter() {
  const send=api.callable('steam_state'), receive=api.callable('steam_next');
  const context=Date.now()+'-'+Math.random(), subs=[];
  const client=window.SteamClient, D=client?.Downloads, I=client?.Installs, F=client?.InstallFolder;
  const methods={pause:'PauseAppUpdate',resume:'ResumeAppUpdate',queue:'QueueAppUpdate',
    move:'SetQueueIndex',pauseAll:'EnableAllDownloads',resumeAll:'EnableAllDownloads',clear:'RemoveFromDownloadList'};
  const status={client:!!client,backend:false,count:0,last:0,error:''};
  let stopped=false, rows=null, overview=null, folders=[], games=new Map(), dirty=true;
  let wake, lastLibrary='', serialized='', lastScan=0, chain=Promise.resolve();
  const wait=ms=>new Promise(resolve=>setTimeout(resolve,ms));
  // Only the command consumer waits. Native callbacks and heartbeat stay live.
  let notify;
  function changeOrTimeout(ms){
    return new Promise(resolve=>{
      const timer=setTimeout(()=>{notify=null;resolve();},ms);
      notify=()=>{clearTimeout(timer);notify=null;resolve();};
    });
  }
  function changed(library=false){
    notify?.();
    if(stopped)return;
    dirty ||= library;
    if(!wake)wake=setTimeout(()=>{wake=null;publish().catch(()=>{});},180);
  }
  function subscribe(object,key,callback){
    try{
      const handle=object?.[key]?.(callback);
      if(handle)subs.push(handle);
    }catch{status.error='Some Steam APIs unavailable';}
  }
  subscribe(D,'RegisterForDownloadItems',(_,groups)=>{
    const local=groups.find(g=>String(g.remote_client_id)==='0');
    if(!Array.isArray(local?.item_data)){rows=null;changed(true);return;}
    const previous=new Map((rows||[]).map(r=>[r.appid,r.completed_time]));
    rows=local.item_data;
    changed(previous.size!==rows.length||rows.some(r=>!previous.has(r.appid)||r.completed_time!==previous.get(r.appid)));
  });
  subscribe(D,'RegisterForDownloadOverview',value=>{
    if(String(value.remote_client_id)==='0'){overview=value;changed();}
  });
  subscribe(client?.Apps,'RegisterForAppOverviewChanges',()=>changed(true));
  async function drives(){
    try{
      const list=await F.GetInstallFolders();
      const valid=list.filter(f=>Number.isInteger(f.nFolderIndex)&&f.nFolderIndex>=0&&f.nFolderIndex<65536);
      if(new Set(valid.map(f=>f.nFolderIndex)).size!==valid.length)throw Error();
      folders=valid.map(f=>{
        const label=f.strUserLabel?.trim(), index=f.nFolderIndex;
        // strDriveName can be the CEF process directory on Linux.
        const name=label&&!label.includes('/')?label:'Library '+(index+1);
        return {index,name,mounted:f.bIsMounted===true,primary:f.bIsDefaultFolder===true,
          free:f.nFreeSpace==null?null:Number(f.nFreeSpace)};
      });
    }catch{folders=[];}
    changed();
  }
  // Steam owns the global wizard and its sequence of agreements. A separate
  // MarkEulaAccepted + ContinueInstall pair cannot bind a decision to that UI.
  let license=null,wizardRevision=0;
  function observeWizard(m){
    wizardRevision++;
    if(m?.eInstallState===8){
      const id=m.currentAppID||m.rgApps?.[0]?.nAppID;
      license={id:Number.isInteger(id)?id:null};
    }else if(Number.isInteger(m?.eInstallState))license=null;
  }
  async function syncWizard(){
    const revision=wizardRevision;
    try{
      const m=await I?.GetInstallManagerInfo?.();
      if(revision===wizardRevision&&!stopped){observeWizard(m);changed();}
    }catch{}
  }
  subscribe(I,'RegisterForShowInstallWizard',m=>{
    if(m){observeWizard(m);changed();}else syncWizard();
  });
  subscribe(F,'RegisterForInstallFolderChanges',drives);
  status.count=subs.length;
  drives();
  function library(){
    const next=new Map();
    for(const a of window.appStore?.allApps||[]){
      if(a.app_type!==1||!a.appid||!(a.BIsOwned?.()||a.BIsBorrowed?.()))continue;
      const local=a.per_client_data?.find(c=>String(c.clientid)==='0')||a.local_per_client_data;
      next.set(a.appid,{id:a.appid,name:a.display_name||a.name||'Steam game',shared:!!a.BIsBorrowed?.(),
        installed:!!local?.installed,ready:local?.display_status===11,
        running:!!(local?.running||a.running||local?.display_status===13)});
    }
    games=next;
    serialized=JSON.stringify([...games.values()]);
    lastScan=Date.now();
    dirty=false;
  }
  function snapshot(){
    if(dirty||!games.size||Date.now()-lastScan>30000)library();
    const o=overview, known=!!(rows&&o&&typeof o.paused==='boolean'&&typeof o.update_state==='string');
    const caps=known?Object.keys(methods).filter(k=>typeof D?.[methods[k]]==='function'):[];
    if(known&&!license&&folders.some(f=>f.mounted)&&['CancelInstall','OpenInstallWizard','GetInstallManagerInfo','SetInstallFolder','ContinueInstall']
        .every(k=>typeof I?.[k]==='function'))caps.push('install');
    if(known&&typeof I?.OpenUninstallWizard==='function')caps.push('uninstall','cancel');
    const held=rows?.some(r=>r.paused&&!r.completed);
    if((held&&typeof D?.PauseAppUpdate!=='function')||(o?.paused&&typeof D?.EnableAllDownloads!=='function')){
      for(const op of ['queue','move'])if(caps.includes(op))caps.splice(caps.indexOf(op),1);
    }
    const downloads=known?rows.map(r=>{
      const id=r.appid, game=games.get(id), current=o.update_appid===id;
      // Native pause and queue preemption retain result 2 or 4 without an error.
      const interrupted=[2,4].includes(r.update_result)&&!r.completed&&(r.paused||o.paused||r.queue_index>=0);
      const error=!!(r.update_result&&!interrupted||r.update_error||current&&o.update_error);
      const complete=r.completed===true&&r.active===false&&r.completed_time>0&&r.queue_index===-1&&
        r.update_result===0&&!error&&!r.paused&&(!current||o.update_state==='None');
      // Steam's native download store uses update_is_install for the current
      // item and the base/target build pair for deferred or paused content.
      const freshBuild=r.buildid===0&&r.target_buildid>0;
      const installing=current&&typeof o.update_is_install==='boolean'?
        o.update_is_install&&!o.update_is_workshop&&!o.update_is_shader&&!(r.buildid>0):freshBuild;
      const paused=!complete&&(r.paused||o.paused);
      const phase=error?'Error · Check Steam':complete?'Completed':paused?'Paused':current&&o.update_state!=='None'?
        o.update_state:r.active?'Preparing':r.deferred_time?'Scheduled':'Queued';
      const progress=current&&o.progress?.[2]?.bytes_total?[o.progress[2]]:(r.update_type_info||[]).map(t=>t.progress?.[2]).filter(Boolean);
      const sum=k=>progress.reduce((n,p)=>n+Number(p[k]||0),0);
      return {id,name:game?.name||r.name||window.appStore?.GetAppOverviewByAppID?.(id)?.display_name||'Steam content',
        index:r.queue_index,phase,complete,error,paused:!!r.paused,active:!!r.active,
        working:!!(current&&r.active&&!paused&&!error&&!complete&& !['None','Stopping'].includes(o.update_state)),
        cancelable:!!(installing&&game&&!complete&&!game.ready&&!game.running&&!r.completed),
        pct:complete?100:(current?o:r).overall_percent_complete??null,done:sum('bytes_in_progress'),total:sum('bytes_total'),
        eta:current?o.overall_estimated_time_remaining_sec??-1:-1,
        network:current?o.update_network_bytes_per_second:0,disk:current?o.update_disc_bytes_per_second:0};
    }).sort((a,b)=>(a.index<0?Infinity:a.index)-(b.index<0?Infinity:b.index)):null;
    const awaiting=license&&{...license,name:games.get(license.id)?.name||'Steam installation'};
    return {awaiting,status:!client?'Steam client unavailable':!known?'Waiting for compatible download events':
      !games.size?'Steam library unavailable':'Connected',downloads,caps,folders,paused:o?.paused===true,
      idle:known&&o.update_state==='None'&&!o.update_appid&&!rows.some(r=>r.active)};
  }
  function publish(reply,error){
    const task=chain.then(async()=>{
      if(stopped)return;
      const state=snapshot(), key=serialized;
      const packet={context,state,reply,error};
      if(lastLibrary!==key||Date.now()-status.last>10000)packet.items=[...games.values()];
      if(!await send(packet))await send({...packet,items:[...games.values()]});
      lastLibrary=key;
      status.last=Date.now();status.backend=true;status.error=state.status==='Connected'?'':state.status;
    });
    chain=task.catch(()=>{status.backend=false;status.error='Backend disconnected';lastLibrary='';});
    return task;
  }
  async function run(cmd){
    const expires=Date.now()+9500;
    async function wizard(method,...args){
      if(stopped||Date.now()>=expires)throw Error('unconfirmed');
      let timer;
      try{
        return await Promise.race([I[method](...args),new Promise((_,reject)=>{
          timer=setTimeout(()=>reject(Error('unconfirmed')),expires-Date.now());
        })]);
      }finally{clearTimeout(timer);}
    }
    const {action:a,id,folder,index}=cmd;
    dirty=true;
    const before=snapshot(), game=games.get(id), row=before.downloads?.find(r=>r.id===id);
    if(!before.caps.includes(a))throw Error();
    let test;
    if(a==='install'){
      if(!game||game.installed||game.running||row&&!row.complete||!folders.some(f=>f.mounted&&f.index===folder))throw Error();
      // GetInstallManagerInfo keeps the last terminal result, even after removal.
      // Complete, Failed and Canceled are reusable. Never take over an active dialog.
      const existing=await wizard('GetInstallManagerInfo');
      if(![0,14,15,16].includes(existing?.eInstallState)||stopped)throw Error('busy');
      const matches=m=>m?.eInstallState===7&&m.rgApps?.length===1&&m.rgApps[0].nAppID===id;
      await wizard('OpenInstallWizard',[id],'0');
      const until=Date.now()+3600;
      async function configuration(selected){
        while(!stopped){
          const m=await wizard('GetInstallManagerInfo');
          if(m?.eInstallState===8){observeWizard(m);throw Error('license');}
          if(matches(m)&&(!selected||m.iInstallFolder===folder))return m;
          if(Date.now()>=until||![0,1,2,3,5,7].includes(m?.eInstallState)||
              m.eInstallState===7&&!matches(m))throw Error('wizard');
          await changeOrTimeout(450);
        }
        throw Error('unconfirmed');
      }
      await configuration(false);
      if(stopped)throw Error('unconfirmed');
      try{
        await wizard('SetInstallFolder',folder);
        const info=await configuration(true);
        const required=Number(info.nDiskSpaceRequired), available=Number(info.nDiskSpaceAvailable);
        if(stopped||!Number.isSafeInteger(required)||required<0||!Number.isSafeInteger(available)||
            available<0||!folders.some(f=>f.mounted&&f.index===folder))throw Error('wizard');
        if(required>available)throw Error('space');
      }catch(error){
        // Release only our own configuration, never a license or another game's wizard.
        if(!stopped&&error.message!=='unconfirmed'&&matches(await wizard('GetInstallManagerInfo')))await wizard('CancelInstall');
        throw error;
      }
      const selected=await wizard('GetInstallManagerInfo');
      if(!matches(selected)||selected.iInstallFolder!==folder)throw Error('wizard');
      await wizard('ContinueInstall');
      test=(s,r,g)=>!s.awaiting&&!!(r&&!r.complete&&!r.error||g?.ready);
    }else if(a==='cancel'||a==='uninstall'){
      if(!cmd.confirmed||!game||game.running||(a==='cancel'?!row?.cancelable:!game.installed||!game.ready||row&&!row.complete))throw Error();
      await wizard('OpenUninstallWizard',[id],'0',true);
      test=(s,r,g)=>g&&!g.installed&&!g.ready&&!g.running&&(a==='cancel'?!r:!r||r.complete);
    }else if(a==='pauseAll'||a==='resumeAll'){
      D.EnableAllDownloads(a==='resumeAll','0');
      test=s=>s.paused===(a==='pauseAll');
    }else{
      if(!row||row.complete!==(a==='clear'))throw Error();
      if(a==='move'||a==='queue'){
        if(a==='move'&&!before.downloads.some(r=>r.index===index))throw Error();
        if(row.paused&&!before.paused)throw Error('paused');
        const paused=before.downloads.filter(r=>r.paused&&!r.complete);
        if(a==='move')D.SetQueueIndex(id,index,'0');
        else D.QueueAppUpdate(id,'0');
        if(before.paused)D.EnableAllDownloads(false,'0');
        for(const item of paused)D.PauseAppUpdate(item.id,'0');
        test=(s,r)=>s.paused===before.paused&&r&&(a==='move'?r.index===index:r.index>=0)&&
          paused.every(p=>s.downloads.some(t=>t.id===p.id&&t.paused));
      }else{
        if(a==='resume'&&before.paused)throw Error('paused');
        D[methods[a]](id,'0');
        test=(s,r)=>a==='clear'?!r:r&&!r.error&&(a==='pause'?r.paused&&!r.active:!r.paused&&(r.active||r.index>=0||r.complete));
      }
    }
    const deadline=Math.min(expires,Date.now()+5000);
    while(!stopped){
      if(a==='install'||a==='cancel'||a==='uninstall')dirty ||= Date.now()-lastScan>750;
      const state=snapshot(), r=state.downloads?.find(t=>t.id===id);
      if(state.downloads&&test(state,r,games.get(id))){
        return;
      }
      if(Date.now()>=deadline)break;
      if(a==='install'){
        const m=await wizard('GetInstallManagerInfo');
        if(m?.currentAppID===id||m?.rgApps?.[0]?.nAppID===id){
          if(m.eInstallState===15)throw Error('failed');
          if(m.eInstallState===16)throw Error('cancelled');
          if(m.eInstallState===8){observeWizard(m);throw Error('license');}
          if([4,6,11,13].includes(m.eInstallState))throw Error('wizard');
        }
      }
      await changeOrTimeout(650);
    }
    throw Error(a==='install'?'wizard':'unconfirmed');
  }
  async function listen(){
    while(!stopped){
      try{
        if(!status.backend||Date.now()-status.last>4200){
          if(license||!status.backend)syncWizard();
          await publish();
        }
        const job=await receive(context);
        if(stopped)return;
        if(job===false)throw Error();
        if(!job)continue;
        if(job.context!==context||Date.now()>job.expires)continue;
        let error='';
        try{await run(job.command);}catch(e){error=e.message||'unconfirmed';}
        await publish(job.ticket,error);
      }catch{status.backend=false;lastLibrary='';await wait(3000);}
    }
  }
  listen();
  return {status,stop(){
    stopped=true;notify?.();clearTimeout(wake);
    for(const handle of subs){try{typeof handle==='function'?handle():handle.unregister();}catch{}}
    subs.length=0;
  }};
}
let steam;
function SteamStatus(){
  const [,refresh]=useState(0);
  useEffect(()=>{const timer=setInterval(()=>refresh(Date.now()),2000);return ()=>clearInterval(timer);},[]);
  const s=steam.status;
  return h(PanelSection,{title:'Steam Integration'},h(PanelSectionRow,null,
    txt(['Steam Client '+(s.client?'connected':'unavailable'),'BC Backend '+(s.backend?'connected':'connecting'),
      s.count+' subscriptions',s.last?'Last sync '+new Date(s.last).toLocaleTimeString():'Waiting for sync',s.error].filter(Boolean).join(' · '))));
}

function QuickPanel() {
  const launch=(route)=>{
    if(route===ROUTE)editorCache=null;
    autoOpenDestination=route;
    UI.Navigation.Navigate(HOME_ROUTE);
    UI.Navigation.CloseSideMenus?.();
  };
  return h(React.Fragment,null,h(SteamStatus),h(PanelSection, { title: 'Controller Mappings' },
    h(PanelSectionRow, null, button('Open Mapping Editor', () => launch(ROUTE))),
    h(PanelSectionRow, null, button('View Mappings', () => launch(REFERENCE_ROUTE)))));
}
export default function defineCompanionPlugin() {
  if (!api.routerHook?.addRoute || !UI.Navigation?.Navigate || !UI.Navigation.NavigateBack)
    throw new Error('Decky full-screen route API is unavailable');
  // Register the more-specific picker route before the editor route.
  api.routerHook.addRoute(PICKER_ROUTE, () => h(EditorPage, { pickerRoute: true }));
  api.routerHook.addRoute(ROUTE, EditorPage);
  api.routerHook.addRoute(HOME_ROUTE, PluginHome);
  api.routerHook.addRoute(REFERENCE_ROUTE, MappingReferencePage);
  steam?.stop();steam=steamAdapter();
  return { name: 'Bazzite Companion',
    titleView: h('div', { style: { padding: 8, fontWeight: 'bold' } }, 'Bazzite Companion'),
    icon: h(PluginIcon), content: h(QuickPanel),
    onDismount() {
      steam?.stop();
      api.routerHook.removeRoute(PICKER_ROUTE);
      api.routerHook.removeRoute(ROUTE);
      api.routerHook.removeRoute(HOME_ROUTE);
      api.routerHook.removeRoute(REFERENCE_ROUTE);
      editorCache = null; activePicker = null; drafts.clear(); autoOpenDestination = null;
    },
  };
}
