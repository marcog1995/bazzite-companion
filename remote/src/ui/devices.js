export function devicesWakePage(pc, state, h, subtab = 'devices') {
  const active = subtab === 'wake' ? 'wake' : 'devices';
  const tabs = node('div', {class:'subtabs', role:'group', 'aria-label':'Devices and Wake sections'},
    button('Devices', () => h.devicesTab('devices'), {kind:active === 'devices' ? 'primary' : '', 'aria-pressed':String(active === 'devices')}),
    button('Wake Settings', () => h.devicesTab('wake'), {kind:active === 'wake' ? 'primary' : '', 'aria-pressed':String(active === 'wake')}),
  );
  bcmCompanion.sectionChanged(tabs);
  const root = node('div', {class:'stack', id:'devices-wake-page'},
    title('Devices & Wake', 'Manage detected peripherals, device types, wake permissions and Startup & Wake rules.'),
    node('div',{class:'toolbar'},tabs,button('', () => h.refreshDevicesWake(true), {symbol:'sync',title:'Refresh Devices','aria-label':'Refresh Devices', disabled:state.connection !== 'Online'})));
  const online = state.connection === 'Online';
  if (!online) {
    root.append(card(notice('Connect to the PC to view and manage devices, wake permissions and Startup & Wake rules.')));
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
    const sections=[...categories,'Hidden Devices'];
    const byCat = new Map(sections.map(c => [c, []]));
    for (const dev of sortDevs(devices)) {
      const cat = dev.hidden?'Hidden Devices':dev.category || (dev.classification === 'Controller' ? 'Controllers' : 'Uncategorized');
      (byCat.get(cat) || byCat.get('Uncategorized') || byCat.get('Other Devices')).push(dev);
    }
    let renderedAny = false;
    for (const cat of sections) {
      const items = byCat.get(cat) || [];
      if (!items.length) continue;
      renderedAny = true;
      const section = node('details', {class:'card stack',open:cat!=='Uncategorized'&&cat!=='Hidden Devices','data-group':'category-'+cat},
        node('summary', {}, `${cat} (${items.length})`));
      for (const d of items) {
        const visibility=button(d.hidden?'Show':'Hide',()=>bcmCompanion.changeVisibility(d,h.deviceAction));
        if(d.hidden){section.append(row(node('strong',{},d.name),visibility));continue;}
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
                node('small',{},d.connection || 'Unknown'),
                status(connected ? 'Connected' : 'Disconnected', connected ? 'online' : ''),
                batText && status('Battery ' + batText, isLowBattery(bat) ? 'warn' : 'online')))),
          node('details', {'data-group':'device-'+d.id}, node('summary', {}, 'Device Details'),
            node('div', {class:'stack'},
            d.present !== false && button('Rename', async () => {
              const next = await bcmCompanion.ask('Device name (leave empty to restore original)', d.alias || d.name);
              if (next !== null) void h.deviceAction({action:'rename', id:d.id, name:next});
            }, {symbol:'edit'}),
              visibility,field('Device Type', typeSelect),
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
  const wakeEligible = devices.filter(d=>!d.hidden).filter(d => d.classification === 'Controller' ||
    Boolean(d.manualClassification) || Boolean(d.deviceTypeOverride) || d.canToggle || d.enabled);
  const wakeSection = card(node('h2', {}, 'Wake from Sleep'),
    notice('Hardware wake permissions are independent of device type and Startup & Wake actions.'));
  if (!wakeEligible.length) {
    wakeSection.append(notice('No wake-eligible controllers or peripherals detected.'));
  }
  for (const d of wakeEligible) {
    const connected = isConnected(d);
    const wakeBox=node('input',{type:'checkbox',role:'switch','aria-label':'Enable wake for '+d.name,checked:Boolean(d.enabled)});
    wakeBox.disabled = !d.canToggle || Boolean(d.managerOnly) || state.pendingWake?.has(d.id);
    wakeBox.onchange = async () => {
      if (wakeBox.checked && (d.requiresWakeConfirmation || d.hubWake?.shared)) {
        if (!await bcmCompanion.ask('Enabling wake on a shared USB hub can allow other devices on that hub to wake the PC. Continue?')) {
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
    const controls = d.canToggle&&!d.managerOnly?[wakeBox]:[];
    if (d.canTest && inv.sessionSwitch?.canTest) {
      controls.push(button('Verify Wake', () => h.deviceAction({action:'test', id:d.id})));
    }
    const wakeState=d.state==='Disconnected'||!d.state?'Unknown':d.state;
    const diagnostic=[d.diagnostic,d.hubWake&&[d.hubWake.name,d.hubWake.location].filter(Boolean).join(' · '),
      typeof d.hardwareEnabled==='boolean'&&d.hubWake&&'Hub wake permission: '+(d.hardwareEnabled?'Enabled':'Disabled')].filter(Boolean);
    wakeSection.append(node('article',{class:'item wake-item'},
      node('div',{},node('strong',{class:'toolbar'},bcmCompanion.deviceSymbol(d),d.name),
        notice([d.connection,connected?'Connected':'Disconnected'].filter(Boolean).join(' · ')),
        d.canToggle&&!d.managerOnly&&['Enabled','Disabled'].includes(wakeState)?
          notice('Wake from Sleep'):notice('Wake · '+wakeState+(d.managerOnly?' · Manager only':''))),
      node('div',{class:'stack'},controls),
      diagnostic.length?node('details',{'data-group':'wake-hub-'+d.id},node('summary',{},'Details & verification'),diagnostic.map(text=>notice(text))):null));
  }
  root.append(wakeSection);

  const wakeAutoHost = node('div', {class:'stack','data-automations':''});
  if (globalThis.bcmCompanion?.wakeAutomations && pc.scopes.includes('automation')) {
    void globalThis.bcmCompanion.wakeAutomations(wakeAutoHost, data => h.companion(pc, 'automation', data), {
      onManageAll: () => { location.hash = '#launcher'; },
    });
  } else {
    wakeAutoHost.append(notice('Grant Apps and automation in Manager to edit Startup & Wake rules from Remote.'));
  }
  root.append(card(
    node('h2', {}, 'Startup & Wake'),
    notice('Runs after the first ready user session of a boot or after resume. Startup observes connected devices for 10 seconds after login is ready; Wake observes reconnections for 6 seconds after resume.'),
    wakeAutoHost));

  // Advanced Wake Settings (collapsed).
  const adv = node('details', {class:'card'}, node('summary', {}, 'Advanced Wake Settings'));
  const advBody = node('div', {class:'stack'});
  const modes = inv.sleep?.modes?.length ? inv.sleep.modes : (inv.sleep?.states || []);
  if (modes.length) advBody.append(notice(`Kernel suspend modes: ${modes.join(', ')}${inv.sleep?.active ? ' · Active: ' + inv.sleep.active : ''}`));
  advBody.append(notice(`Observation windows: 10 seconds after Startup, ${inv.resumeWindow || 6} seconds after Wake.`));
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
