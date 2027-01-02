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
    .filter(([id])=>active||id!=='view');
  picker.replaceChildren(...choices.map(([id,label])=>node('button',{
    type:'button',class:'stream-section-tab',role:'tab','data-section':id,'aria-selected':'false',tabindex:'-1',
    onclick:()=>selectStreamSection(content,id),
  },label)));
  picker.dataset.live=String(active);
  collapseStreamingDetails(content);
  selectStreamSection(content,'display');
  for(const id of ['live-commands','gamepad','show-stats','retry-video','apply-display','apply-layout','apply-quality','live-display-note'])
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
        button('',h.closeControls,{id:'streaming-settings-close',symbol:'close','aria-label':'Close',title:'Close'})),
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
      field('Long Press Action',select([['menu','Open Quick Menu'],['bar','Open Function Bar'],['keyboard','Open Keyboard'],['gamepad','Open Gamepad'],['app-launcher','Open App Launcher'],['steam-control','Open Steam Controls'],['favorite-actions','Open Actions'],['audio-output','Open Select Audio'],['file-transfer','Open File Transfer'],['none','None']],
        'bar',{id:'streaming-long-press',onchange:event=>h.longPress?.(event.target.value)})),
      node('strong',{class:'small muted'},'Customization'),
      button('Edit Quick Menu',()=>h.editFloating?.('quick')),
      button('Edit Function Bar',()=>h.editFloating?.('bar')),
      node('hr',{class:'floating-divider'}),button('Reset Position',()=>h.resetPosition?.()),
      node('details',{id:'streaming-live-commands'},node('summary',{},'Live commands'),
        node('div',{class:'stack'},
          button('Keyboard',h.keyboard,{id:'streaming-keyboard',symbol:'keyboard'}),
          button('Send Keycode',null,{id:'streaming-send-keycode',hidden:true}),
          row(button('Paste from Device',()=>h.command?.('paste-device'),{id:'streaming-paste-device',symbol:'paste-device'}),button('Copy to Device',()=>h.command?.('copy-device'),{id:'streaming-copy-device',symbol:'copy-device'})),
          notice('Cross-device clipboard access requires Clipboard permission and browser support.'),
          button('Mute Audio',h.audio,{id:'streaming-audio'}),
          node('p',{id:'streaming-audio-status',class:'small',role:'status'})))]],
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
    ['gamepad','Gamepad',[button('Gamepad',h.gamepad,{id:'streaming-gamepad',symbol:'controllers'}),
      button('Edit Gamepad',h.editPad,{id:'streaming-edit-pad',symbol:'edit'}),
      notice('Touch input stays with the pad while it is visible.')]],
    ['view','Zoom & View',[row(button('Zoom In',()=>h.command?.('zoom-in'),{id:'streaming-zoom-in'}),button('Zoom Out',()=>h.command?.('zoom-out'),{id:'streaming-zoom-out'}),
      node('output',{id:'streaming-zoom-level'},'100%')),
      row(button('Move View',h.move,{id:'streaming-move',symbol:'move'}),
        button('Reset View',h.center,{id:'streaming-reset-view'}),
        button('Fullscreen',h.fullscreen,{id:'streaming-fullscreen',symbol:'fullscreen'})),
      notice('Fit is 100%. Zoom and Move View affect only the client picture. Pinch while moving the view.')]],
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
