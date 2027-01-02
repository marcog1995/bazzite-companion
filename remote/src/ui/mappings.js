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
  const resolveTarget = id => catalog.targets.find(t => 'target:' + t.target === id);
  const actions = catalog.selectable.map(id => {
    const target = resolveTarget(id);
    return [id, target?.appKind?bcmCompanion.appLabel(target.appKind,target.label):target?.label || (id.includes('user-bcm-')?'Unavailable automation':id)];
  });
  const actionAliases = id => {
    const target = resolveTarget(id);
    return Array.isArray(target?.aliases) ? target.aliases.join(' ') : '';
  };
  const control = keyboard ? null : card(
    node('div',{class:'grid mapping-pickers'},field('Controller', select(KINDS.map(k => [k,LABELS[k]]), kind, {onchange:event => h.controller(event.target.value)})),
      field('Preferred controller', select(KINDS.map(k => [k,LABELS[k]]), config.preferred, {onchange:event =>
        h.edit(doc => { doc.preferred = event.target.value; })}))),
    node('label', {class:'check'}, node('input', {type:'checkbox', checked:config.controllerSync, onchange:event =>
      h.edit(doc => { doc.controllerSync = event.target.checked; })}), 'Synchronize mapping changes across controllers'),
    button('Restore default controller mappings', h.defaults));
  const saved=Object.values(rows);
  const editors = Object.entries(rows).map(([id, binding]) => editor(id, binding));
  let filters, warning;
  {
    const search=input('',{type:'search',placeholder:'Search shortcuts','aria-label':'Search shortcuts','data-selector-search':'1'});
    const filter=select([['all','All'],['enabled','Enabled'],['disabled','Disabled']],'all',{'aria-label':'Shortcut status'});
    const empty=notice('No matching shortcuts.');
    const savedEditors=editors.slice();
    const update=()=>{
      const query=search.value.trim().toLowerCase();
      savedEditors.forEach((element,index)=>{
        const binding=saved[index];
        const combo=keyboard
          ? [...(binding.modifiers||[]), binding.key||''].join(' ')
          : (binding.buttons||[]).map(key=>bcmCompanion.buttonVisual(key,kind).join(' ')).join(' ');
        const description=[binding.name,actions.find(([id])=>id===binding.action)?.[1]||binding.action,
          actionAliases(binding.action),combo].join(' ');
        element.hidden=!description.toLowerCase().includes(query)||
          filter.value!=='all'&&(filter.value==='enabled')!==(binding.enabled!==false);
      });
      empty.hidden=!saved.length||savedEditors.some(element=>!element.hidden);
    };
    search.oninput=filter.onchange=update;
    update();
    filters=node('div',{class:'mapping-filter'},search,filter,empty);
    if(!keyboard){
      const overlaps=bcmCompanion.chordOverlapWarnings(saved);
      if(overlaps.length)warning=node('p',{class:'warning',role:'status'},
        'Overlapping shortcuts: '+overlaps.join(', ')+'. Complete three buttons before the two-button hold expires.');
    }
  }
  if (state.newMapping) {
    const id = keyboard ? 'k-' + makeId() : makeId();
    const first = actions[0]?.[0] ?? '';
    editors.unshift(editor(id, keyboard ? {id, name:'', key:'A', modifiers:['CTRL','ALT'], action:first, enabled:true}
      : {name:'', buttons:[], action:first, hold_ms:1800, cooldown_ms:1500, enabled:true}, true));
  }
  const view = node('div', {class:'stack'}, page, control, card(
    node('div', {class:'toolbar spread'}, node('h2', {}, keyboard ? 'Saved shortcuts' : LABELS[kind]),
      row(keyboard && button('Restore default keyboard shortcuts',h.keyboardDefaults,{disabled:state.connection!=='Online'}),
        button('Add shortcut', h.addMapping, {kind:'primary', disabled:!actions.length || state.newMapping}))),
    pending && node('div', {}, status('Pending Changes','warn')),
    filters, warning, editors.length ? editors : notice('No mappings saved.')));
  bcmCompanion.enhanceSelects(view);
  return view;

  function editor(id, binding, fresh = false) {
    const rawName = binding.name || '';
    const displayName = (typeof rawName === 'string' && ['switch to plasma', 'switch to kde plasma'].includes(rawName.trim().toLowerCase()) && ['target:builtin:PlasmaDesktop', 'session-plasma', 'desktop-mode'].includes(String(binding.action || '').trim()))
      ? 'Switch to Desktop Mode' : rawName;
    const name = input(displayName);
    const savedTarget = resolveTarget(binding.action);
    const savedLabel = savedTarget
      ? (savedTarget.appKind?bcmCompanion.appLabel(savedTarget.appKind,savedTarget.label):savedTarget.label)
      : (binding.action === 'target:builtin:PlasmaDesktop' ? 'Switch to Desktop Mode' : binding.action);
    const options = actions.some(([key]) => key === binding.action) ? actions : [[binding.action, savedLabel], ...actions];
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
      const inputs = [0,1,2].map(i => select([['',i === 2 ? 'None' : 'Choose'], ...btns.map(key=>{
        const [symbol,label]=bcmCompanion.buttonVisual(key,kind);
        return [key,label==='Button'?symbol:label+' · '+symbol];
      })], binding.buttons[i] ?? ''));
      comboInput = grid(inputs.map((control, i) => field(i === 2 ? 'Third button (optional)' : 'Button ' + (i + 1), control)));
      const minimum=()=>catalog.minHoldMs?.[action.value] ??
        catalog.targets.find(target=>'target:'+target.target===action.value)?.minHoldMs ?? 100;
      const hold = input(binding.hold_ms, {type:'number', min:minimum(), max:15000});
      const cooldown = input(binding.cooldown_ms ?? 1000, {type:'number', min:0, max:60000});
      timing = grid(field('Hold (ms)', hold), field('Cooldown (ms)', cooldown));
      action.addEventListener('change', () => {
        hold.min=minimum();
        if(Number(hold.value)<Number(hold.min))hold.value=hold.min;
      });
      getRow = () => ({...binding, buttons:inputs.map(control => control.value).filter(Boolean),
        hold_ms:Number(hold.value), cooldown_ms:Number(cooldown.value)});
      summary = row(binding.buttons.map(b => glyph(pc, kind, b)));
    }
    const currentState = () => ({
      ...getRow(),
      name: name.value.trim(),
      action: action.value,
      enabled: enabled.checked,
    });
    const save = () => h.edit(doc => {
      const current = keyboard ? doc.keyboard : doc.controllers[kind];
      current[id] = currentState();
      if (!keyboard && !doc.controllerSync && current[id].action !== binding.action) delete current[id].sync_id;
    }, true);
    const baseline = fresh ? null : bcmCompanion.canonicalSnapshot(currentState());
    const identityGrid = grid(field('Name', name), field('Action', bcmCompanion.shortcutMenu(action,catalog.targets)));
    identityGrid.classList.add('mapping-identity-grid');
    enabled.setAttribute('role', 'switch');
    const delBtn = button(fresh ? 'Cancel' : '', fresh ? h.cancelMapping : async () => {
      if (await bcmCompanion.confirmDelete({type:keyboard ? 'Keyboard Shortcut' : 'Controller Shortcut', name: displayName || binding.action})) h.edit(doc => {
        delete (keyboard ? doc.keyboard : doc.controllers[kind])[id];
      }, true);
    }, {kind:'danger'});
    if (!fresh) {
      delBtn.replaceChildren(bcmCompanion.symbol('trash'));
      delBtn.title = 'Delete shortcut';
      delBtn.setAttribute('aria-label', 'Delete shortcut');
    }
    const details = node('details', {open:fresh,'data-editor-key':kind+'-'+id,...(fresh?{'data-new-editor':''}:{})}, node('summary', {}, displayName || (fresh ? 'New shortcut' : binding.action),
      node('span', {class:'shortcut-state ' + (binding.enabled === false ? 'is-disabled' : 'is-enabled')}, binding.enabled === false ? 'Disabled' : 'Enabled')),
      node('div', {class:'stack'}, summary, identityGrid, comboInput, timing,
        enabledLabel, row(button('Save locally', save, {kind:'primary'}), delBtn)));
    enabled.addEventListener("change",()=>{
      const state=details.querySelector(".shortcut-state");
      state.textContent=enabled.checked?"Enabled":"Disabled";
      state.className="shortcut-state "+(enabled.checked?"is-enabled":"is-disabled");
    });
    details._syncDirty = () => {
      if (fresh) { details.dataset.dirty = '1'; return; }
      bcmCompanion.syncDirtyFlag(details, baseline, currentState());
    };
    return details;
  }
}
