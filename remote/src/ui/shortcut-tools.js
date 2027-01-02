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
            if(file && await bcmCompanion.ask('Replace this section on the PC with the selected profile?') &&
               await h.profile(section,file))close();
          };
          picker.click();
        }, {disabled:!online}),
        button('', close, {symbol:'close','aria-label':'Close',title:'Close'}))));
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
    button('PDF', () => openPdfPickerDialog(active === 'keyboard' ? 'keyboard' : currentController, sections => h.pdf(sections)), {symbol:'download','aria-label':'Download PDF',title:'Download PDF'}))) : null;
}

export function shortcutsPage(pc, state, h, subtab, currentController) {
  const components = state.components || pc?.snapshot?.components;
  const enabled = state.componentEnabled || pc?.snapshot?.componentEnabled;
  const {controllers:ctrlOk,keyboard:kbOk} = shortcutAvailability(components,enabled);
  const active = (subtab === 'keyboard' && kbOk) || !ctrlOk ? 'keyboard' : 'controllers';
  const tabs = node('div', {class:'subtabs', role:'group', 'aria-label':'Shortcuts sections'},
    ctrlOk && button('Controller Mappings', () => h.shortcutsTab('controllers'), {kind:active === 'controllers' ? 'primary' : '', 'aria-pressed':String(active === 'controllers')}),
    kbOk && button('Keyboard Shortcuts', () => h.shortcutsTab('keyboard'), {kind:active === 'keyboard' ? 'primary' : '', 'aria-pressed':String(active === 'keyboard')}));
  bcmCompanion.sectionChanged(tabs);
  const exportBar = shortcutTools(pc,state,h,active,currentController);
  const body = mappings(pc, state, h, active === 'keyboard' ? 'keyboard' : currentController, true);
  return node('div', {class:'stack'},
    title('Shortcuts', 'Manage controller mappings and keyboard shortcuts. Edits sync to your PC.'),
    tabs, exportBar, body);
}
