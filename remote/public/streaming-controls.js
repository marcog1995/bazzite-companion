// Device-local settings and one command catalogue for both floating surfaces.
const keys=(names)=>names.map(name=>[name.toLowerCase(),name,{key:name==='Esc'?'Escape':name==='Space'?'Space':name}]);
export const commandGroups={
  Clipboard:[['copy','Copy',{key:'KeyC',mods:['Ctrl']}],['paste','Paste',{key:'KeyV',mods:['Ctrl']}]],
  Keyboard:[['keyboard','Keyboard'],...keys(['Esc','Tab','Enter','Backspace','Delete','Insert','Space'])],
  Modifiers:['Ctrl','Shift','Alt','Super','AltGr'].map(name=>[name.toLowerCase(),name,{modifier:name}]),
  Navigation:[['up','Arrow Up',{key:'ArrowUp'}],['down','Arrow Down',{key:'ArrowDown'}],
    ['left','Arrow Left',{key:'ArrowLeft'}],['right','Arrow Right',{key:'ArrowRight'}],
    ...keys(['Home','End']),['pageup','Page Up',{key:'PageUp'}],['pagedown','Page Down',{key:'PageDown'}]],
  'Function keys':keys(Array.from({length:12},(_,i)=>'F'+(i+1))),
  Shortcuts:[['cut','Cut (Ctrl+X)',{key:'KeyX',mods:['Ctrl']}],['select-all','Select All',{key:'KeyA',mods:['Ctrl']}],['undo','Undo',{key:'KeyZ',mods:['Ctrl']}],
    ['redo','Redo',{key:'KeyY',mods:['Ctrl']}],['alt-tab','Alt+Tab',{key:'Tab',mods:['Alt']}],
    ['alt-f4','Alt+F4',{key:'F4',mods:['Alt']}],['task-manager','Ctrl+Shift+Esc',{key:'Escape',mods:['Ctrl','Shift']}]],
  View:[['zoom-in','Zoom In'],['zoom-out','Zoom Out'],['move','Move View'],['fullscreen','Fullscreen']],
  Input:[['mouse','Mouse Mode'],['touch','Touch Mode'],['gamepad','Virtual Gamepad']],
  Streaming:[['audio','Mute Audio'],['stats','Statistics'],['settings','Settings'],['menu','Quick Menu'],
    ['bar','Function Bar'],['minimize','Picture-in-Picture'],['disconnect','Disconnect']]
};
export const barGroups={
  'group:functions':{label:'Functions (F1–F12)',short:'F1–12',icon:null,layout:'grid',summary:'F1–F12',
    items:Array.from({length:12},(_,i)=>'f'+(i+1))},
  'group:navigation':{label:'Navigation',short:'Nav',icon:'move',layout:'grid',keepOpen:true,summary:'Arrows, Home, End, PgUp, PgDn',
    items:['up','down','left','right','home','end','pageup','pagedown']},
  'group:clipboard':{label:'Clipboard',short:'Clip',icon:'clipboard',layout:'list',summary:'Copy, Paste, Device',
    items:['copy','copy-device','paste-pc','paste-device']},
  'group:shortcuts':{label:'Shortcuts',short:'Keys',icon:'command',layout:'list',summary:'Cut, Undo, Alt+Tab, Alt+F4, Task Mgr',
    items:['cut','select-all','undo','redo','alt-tab','alt-f4','task-manager']},
  'group:keyboard':{label:'Keyboard',short:'Key',icon:'keycap',layout:'grid',summary:'Keyboard, Esc, Tab, Enter, Backspace',
    items:['keyboard','esc','tab','enter','backspace','delete','insert','space']},
  'group:modifiers':{label:'Modifiers',short:'Mod',icon:null,layout:'grid',keepOpen:true,summary:'Ctrl, Shift, Alt, Super, AltGr',
    items:['ctrl','shift','alt','super','altgr']},
  'group:view':{label:'View',short:'View',icon:'fullscreen',layout:'list',summary:'Zoom, Move View, Fullscreen',
    items:['zoom-in','zoom-out','move','fullscreen']},
  'group:input':{label:'Input',short:'In',icon:'controllers',layout:'list',summary:'Mouse, Touch, Gamepad',
    items:['mouse','touch','gamepad']},
  'group:streaming':{label:'Streaming',short:'Strm',icon:'settings',layout:'list',summary:'Audio, Stats, Settings, PiP, Disconnect',
    items:['audio','stats','settings','minimize','disconnect']},
};
export const isBarGroup=id=>Object.hasOwn(barGroups,id);
export const commands={...Object.fromEntries(Object.values(commandGroups).flat().map(([id,label,info])=>[id,{label,...info}])),
  ...Object.fromEntries(Object.entries(barGroups).map(([id,info])=>[id,{label:info.label,group:true,items:info.items}])),
  'paste-pc':{label:'Paste',key:'KeyV',mods:['Ctrl']},'paste-device':{label:'Paste from Device'},
  'copy-device':{label:'Copy to Device'},'reset-view':{label:'Reset View'}};
export const defaultQuick=['keyboard','gamepad','bar','move','minimize','settings','disconnect'];
export const defaultBar=['esc','ctrl','copy','paste','tab','keyboard'];
const quickLibrary=['keyboard','gamepad','bar','move','settings','minimize','disconnect','mouse','touch','zoom-in','zoom-out','fullscreen','audio','stats','copy','paste'];
const barLibrary=[...Object.values(commandGroups).flat().map(([key])=>key).filter(key=>!['bar','menu'].includes(key)),...Object.keys(barGroups)];
const mandatoryQuick=['bar','settings','disconnect'];
const limit=(n,min,max)=>Math.min(max,Math.max(min,n));
const point=(value,fallback)=>value&&Number.isFinite(value.x)&&Number.isFinite(value.y)?
  {x:limit(value.x,0,1),y:limit(value.y,0,1)}:{...fallback};
const defaults={collapsed:{x:1,y:.5},bar:{x:.5,y:0}};
export function nearestBarEdge(p,width,height,previous){
  const distances={left:p.x*width,right:(1-p.x)*width,top:p.y*height,bottom:(1-p.y)*height};
  const nearest=Object.keys(distances).reduce((a,b)=>distances[a]<=distances[b]?a:b);
  return previous&&distances[previous]<=distances[nearest]+12?previous:nearest;
}
const edgeAxis=edge=>['left','right'].includes(edge)?'vertical':'horizontal';
export function streamingPreferences(value){
  value=value||{};
  function list(input,available,fallback){
    return Array.isArray(input)?[...new Set(input.map(key=>key==='copy-device'?'copy':['paste-pc','paste-device'].includes(key)?'paste':key).filter(key=>available.includes(key)))]:[...fallback];
  }
  const quick=list(value.quick,quickLibrary,defaultQuick);
  for(const key of mandatoryQuick)if(!quick.includes(key))quick.push(key);
  const positions={};
  for(const orientation of ['portrait','landscape']){
    positions[orientation]={};
    for(const mode of ['collapsed','bar'])positions[orientation][mode]=point(value.positions?.[orientation]?.[mode],defaults[mode]);
  }
  return {quick,bar:list(value.bar,barLibrary,defaultBar),defaultInterface:value.defaultInterface==='bar'?'bar':'menu',
    hold:['bar','keyboard','menu','none'].includes(value.hold)?value.hold:'bar',
    orientation:['vertical','horizontal'].includes(value.orientation)?value.orientation:'auto',
    size:Number.isFinite(value.size)?limit(value.size,44,64):44,
    opacity:Number.isFinite(value.opacity)?limit(value.opacity,30,100):80,snap:value.snap!==false,
    cursor:value.cursor==='browser'?'browser':'auto',
    mouseMode:['relative','follow','localCursor','pointAndDrag'].includes(value.mouseMode)?value.mouseMode:'follow',
    touchMode:['directPointer','touch','mouseRelative','localCursor','pointAndDrag'].includes(value.touchMode)?value.touchMode:'mouseRelative',
    pointerOffset:Number.isFinite(value.pointerOffset)?2*Math.round(limit(value.pointerOffset,0,60)/2):24,positions};
}
function el(tag,attrs={},...children){
  const node=document.createElement(tag);
  for(const [key,value] of Object.entries(attrs)){
    if(key.startsWith('on'))node.addEventListener(key.slice(2),value);
    else if(['disabled','checked','value'].includes(key))node[key]=value;
    else if(value!=null)node.setAttribute(key,value);
  }
  node.append(...children.flat().filter(child=>child!=null));
  return node;
}
const button=(text,handler,label=text)=>el('button',{class:'btn',type:'button','aria-label':label,title:label,onclick:handler},text);
const field=(label,control)=>el('label',{class:'field'},label,control);
const commandIcons={keyboard:'keyboard',gamepad:'controllers',bar:'function-bar',menu:'quick-menu',
  move:'move',minimize:'minimize',fullscreen:'fullscreen',audio:'audio',settings:'gear',stats:'stats',disconnect:'power',
  'zoom-in':'zoom-in','zoom-out':'zoom-out','reset-view':'sync',mouse:'mouse',touch:'touch',
  copy:'copy',cut:'cut',paste:'clipboard','paste-pc':'clipboard','paste-device':'paste-device','copy-device':'copy-device',
  up:'up',down:'down',left:'left',right:'right',enter:'enter',backspace:'backspace',delete:'clear',
  'select-all':'select-all',undo:'undo',redo:'redo','alt-tab':'sessions','task-manager':'activity'};
const shortLabels={pageup:'PgUp',pagedown:'PgDn',insert:'Ins',space:'Space','alt-f4':'Alt+F4'};
function commandContent(key,makeIcon){
  const group=barGroups[key];
  if(group)return makeIcon&&group.icon?makeIcon(group.icon):group.short||group.label;
  return makeIcon&&commandIcons[key]?makeIcon(commandIcons[key]):shortLabels[key]||commands[key].label;
}
function groupSummary(id){
  return barGroups[id]?.summary||'';
}
function structuralIcon(key,makeIcon){
  return makeIcon?makeIcon(key):({grip:'Drag','quick-menu':'Menu',collapse:'Hide'}[key]||key);
}
export function editFloatingPreferences(parent,kind,current,save,makeIcon){
  const draft=streamingPreferences(current);
  const quick=kind==='quick';
  let order=draft[kind];
  const preview=el('div',{class:quick?'floating-preview quick-preview':'floating-preview bar-preview','aria-label':'Layout preview'});
  const previewFrame=el('div',{class:quick?'quick-preview-frame':'bar-preview-frame'},preview);
  const previewArea=el('div',{class:'floating-preview-area'},previewFrame);
  const selected=el('div',{class:'stack floating-editor-list'});
  const library=el('select',{'aria-label':quick?'Available commands':'Single command'},el('option',{value:''},'Choose a command'));
  const groupLibrary=quick?null:el('select',{'aria-label':'Command group'},el('option',{value:''},'Choose a group'));
  const dialog=el('dialog',{class:'card preferences floating-editor','aria-label':quick?'Edit Quick Menu':'Edit Function Bar'});
  let dragging;
  const appearance=[];
  function fitPreview(){
    if(quick)return;
    const screenOrientation=innerWidth>innerHeight?'landscape':'portrait';
    const axis=draft.orientation==='auto'?edgeAxis(nearestBarEdge(draft.positions[screenOrientation].bar,innerWidth,innerHeight)):draft.orientation;
    previewArea.dataset.orientation=axis;
    preview.dataset.orientation=axis;
  }
  function paint(updateOrder=true){
    for(const refresh of appearance)refresh();
    if(updateOrder)preview.replaceChildren(el('span',{},structuralIcon(quick?'quick-menu':'grip',makeIcon)),
      ...order.map(key=>el('span',{'aria-label':commands[key].label,'data-command':key,'data-group':isBarGroup(key)?'true':null},commandContent(key,makeIcon))),
      ...(!quick?[el('span',{},structuralIcon('quick-menu',makeIcon)),el('span',{},structuralIcon('collapse',makeIcon))]:[]));
    preview.dataset.orientation=quick?'horizontal':draft.orientation;
    preview.style.setProperty('--bar-size',draft.size+'px');
    preview.style.setProperty('--bar-opacity',String(draft.opacity/100));
    fitPreview();
    if(!updateOrder)return;
    selected.replaceChildren(...order.map((key,index)=>{
      const move=delta=>{const target=index+delta;[order[index],order[target]]=[order[target],order[index]];paint();};
      const up=button(structuralIcon('up',makeIcon),()=>move(-1),'Move '+commands[key].label+' up');
      const down=button(structuralIcon('down',makeIcon),()=>move(1),'Move '+commands[key].label+' down');
      up.disabled=index===0;down.disabled=index===order.length-1;
      const remove=button(structuralIcon('clear',makeIcon),()=>{order.splice(index,1);paint();},'Remove '+commands[key].label);
      remove.disabled=quick&&mandatoryQuick.includes(key);
      const iconKey=isBarGroup(key)?barGroups[key].icon:commandIcons[key];
      const badge=isBarGroup(key)?el('span',{class:'pill floating-group-badge'},'Group'):null;
      const row=el('div',{class:'item toolbar floating-editor-row',draggable:'true'},
        el('span',{class:'floating-editor-name'},iconKey&&makeIcon?makeIcon(iconKey):null,commands[key].label,badge),up,down,remove);
      row.ondragstart=e=>{dragging=index;e.dataTransfer.setData('text/plain',String(index));};
      row.ondragover=e=>e.preventDefault();
      row.ondrop=e=>{e.preventDefault();if(Number.isInteger(dragging)){order.splice(index,0,order.splice(dragging,1)[0]);dragging=undefined;paint();}};
      return row;
    }));
    library.replaceChildren(el('option',{value:''},'Choose a command'));
    for(const [group,entries] of Object.entries(commandGroups)){
      const options=entries.filter(([key])=>quick?quickLibrary.includes(key):barLibrary.includes(key));
      if(options.length)library.append(el('optgroup',{label:group},options.map(([key,title])=>{
        const added=order.includes(key);
        return el('option',{value:key,disabled:added},added?title+' (Added)':title);
      })));
    }
    library.value='';
    if(groupLibrary){
      groupLibrary.replaceChildren(el('option',{value:''},'Choose a group'));
      for(const [id,info] of Object.entries(barGroups)){
        const added=order.includes(id);
        const summary=groupSummary(id);
        const label=summary&&!info.label.includes(summary)?info.label+' — '+summary:info.label;
        groupLibrary.append(el('option',{value:id,disabled:added},added?label+' (Added)':label));
      }
      groupLibrary.value='';
    }
  }
  const add=button('Add',()=>{if(library.value&&!order.includes(library.value)){order.push(library.value);paint();}});
  const addControls=quick?el('div',{class:'toolbar'},library,add):
    el('div',{class:'stack floating-add-controls'},
      field('Single command',el('div',{class:'toolbar'},library,add)),
      field('Expandable group',el('div',{class:'toolbar'},groupLibrary,
        button('Add Group',()=>{if(groupLibrary.value&&!order.includes(groupLibrary.value)){order.push(groupLibrary.value);paint();}},'Add group'))));
  const body=el('div',{class:'stack floating-editor-body'},previewArea,addControls,selected);
  if(!quick){
    const select=el('select',{},el('option',{value:'auto'},'Automatic'),el('option',{value:'horizontal'},'Horizontal'),el('option',{value:'vertical'},'Vertical'));
    appearance.push(()=>select.value=draft.orientation);
    select.value=draft.orientation;select.onchange=()=>{draft.orientation=select.value;paint(false);};
    const range=(key,title,min,max)=>{
      const output=el('output',{},String(draft[key]));
      const input=el('input',{type:'range',min,max,step:1,value:draft[key]});
      appearance.push(()=>{input.value=draft[key];output.textContent=String(draft[key]);});
      input.oninput=()=>{draft[key]=input.valueAsNumber;paint(false);};
      return field(title,el('div',{class:'toolbar'},input,output));
    };
    const snap=el('input',{type:'checkbox',checked:draft.snap,onchange:e=>draft.snap=e.target.checked});
    appearance.push(()=>snap.checked=draft.snap);
    body.prepend(el('div',{class:'grid'},field('Orientation',select),range('size','Button size (px)',44,64),
      range('opacity','Background opacity (%)',30,100),el('label',{class:'check'},snap,'Snap to screen edges'),
      button('Reset Position',()=>{for(const pos of Object.values(draft.positions))pos.bar={...defaults.bar};paint(false);})));
  }
  const saveButton=button('Save',()=>{save(streamingPreferences(draft));dialog.close();});
  saveButton.classList.add('primary');
  dialog.append(el('h2',{tabindex:'-1',autofocus:''},quick?'Edit Quick Menu':'Edit Function Bar'),body,
    el('div',{class:'toolbar floating-editor-footer'},button('Restore Defaults',()=>{
      order=draft[kind]=[...(quick?defaultQuick:defaultBar)];
      if(!quick)Object.assign(draft,{orientation:'auto',size:44,opacity:80,snap:true});
      paint();
    }),button('Cancel',()=>dialog.close()),saveButton));
  for(const type of ['contextmenu','selectstart','dragstart']){
    dialog.addEventListener(type,event=>{
      if(!event.target.closest('input,textarea,select,option,[contenteditable=true]')&&
          !(type==='dragstart'&&event.target.closest('[draggable=true]')))event.preventDefault();
    });
  }
  const observer=new ResizeObserver(fitPreview);
  dialog.addEventListener('close',()=>{observer.disconnect();dialog.remove();},{once:true});
  parent.append(dialog);paint();dialog.showModal();dialog.querySelector('h2').focus({preventScroll:true});
  observer.observe(previewArea);fitPreview();
}

export function trackStreamingControls(stage,signal,options={}){
  const area=stage.querySelector('#streaming-controls-area'),trigger=stage.querySelector('#streaming-controls-toggle');
  const menu=stage.querySelector('#streaming-shortcuts'),bar=stage.querySelector('#streaming-function-bar');
  const settings=stage.querySelector('#streaming-controls'),shield=stage.querySelector('#streaming-controls-shield');
  const secondary=stage.querySelector('#streaming-secondary');
  let prefs=streamingPreferences(options.preferences),mode='collapsed',modal='',returnMode='collapsed',press,timer,skipClick=false,renderLife,secondaryLife,secondaryAnchor,dragFrame,pending=false;
  let orientation=innerWidth>innerHeight?'landscape':'portrait';
  let pointOverride=null,barEdge,edgeOrientation,idleTimer,asleep=false;
  const interactions=new Set();
  const pendingPresses=new Set();
  const cancelPresses=()=>{for(const cancel of pendingPresses)cancel();clearTimeout(timer);};
  const listen=(target,type,handler)=>target.addEventListener(type,handler,{signal});
  function currentOrientation(){
    if(stage.streamingArea)return stage.streamingArea.orientation;
    const keyboard=stage.classList.contains('streaming-keyboard-open')||stage.hasAttribute('data-manual-keyboard');
    if(keyboard){
      const type=screen.orientation?.type;
      if(type&&(navigator.maxTouchPoints||matchMedia('(pointer:coarse)').matches))return type.startsWith('landscape')?'landscape':'portrait';
      return orientation;
    }
    return stage.clientWidth>stage.clientHeight?'landscape':'portrait';
  }
  function armIdle(){
    clearTimeout(idleTimer);
    if(signal.aborted||modal||mode==='menu'||press||interactions.size||document.querySelector('dialog[open]'))return;
    idleTimer=setTimeout(()=>{
      if(modal||mode==='menu'||press||interactions.size||document.querySelector('dialog[open]'))return;
      asleep=true;area.dataset.asleep='';
    },5000);
  }
  function reveal(){
    const hidden=asleep;
    asleep=false;delete area.dataset.asleep;armIdle();
    return hidden;
  }
  function cancelDrag(){
    if(!press)return;
    const cancelled=press;
    prefs.positions[cancelled.orientation][cancelled.state]=cancelled.previous;
    clearTimeout(timer);cancelAnimationFrame(dragFrame);dragFrame=0;
    press=null;pointOverride=null;skipClick=true;
    interactions.delete(cancelled.id);
    try{if(cancelled.element.hasPointerCapture?.(cancelled.id))cancelled.element.releasePointerCapture(cancelled.id);}catch{}
  }
  function position(){
    const bounds=area.getBoundingClientRect(),{width,height}=bounds;
    if(!width||!height)return;
    const clampBox=(element,x,y)=>{
      const w=element.offsetWidth,h=element.offsetHeight;
      element.style.left=limit(x,8,Math.max(8,width-w-8))+'px';
      element.style.top=limit(y,8,Math.max(8,height-h-8))+'px';
    };
    const nextOrientation=currentOrientation();
    if(press&&(nextOrientation!==press.orientation||['left','top','width','height'].some(key=>
      Math.abs(bounds[key]-press.bounds[key])>1)))cancelDrag();
    orientation=nextOrientation;
    const p=pointOverride||prefs.positions[orientation].bar;
    if(edgeOrientation!==orientation){barEdge=null;edgeOrientation=orientation;}
    // Classify against the full stage, so keyboard occlusion does not change
    // the saved edge. A small hysteresis keeps corner drags stable.
    const full=stage.streamingArea?.controls;
    barEdge=nearestBarEdge(p,full?.width||stage.clientWidth||width,full?.height||stage.clientHeight||height,barEdge);
    const preferred=prefs.orientation==='auto'?edgeAxis(barEdge):prefs.orientation;
    const minimum=3*prefs.size+28;
    const axis=preferred==='vertical'&&height>=minimum||width<minimum&&height>width?'vertical':'horizontal';
    if(bar.dataset.orientation!==axis)bar.dataset.orientation=axis;
    bar.toggleAttribute('data-compact',(axis==='vertical'?height:width)<minimum+prefs.size);
    area.dataset.edge=barEdge;
    const anchor=prefs.positions[orientation].collapsed;
    const x=limit(anchor.x*width,30,Math.max(30,width-30)),y=limit(anchor.y*height,30,Math.max(30,height-30));
    clampBox(trigger,x-trigger.offsetWidth/2,y-trigger.offsetHeight/2);
    if(!menu.hidden){
      // The former circular tools expanded from the saved anchor. Select
      // an adjoining region that fits the ordered controls, or scroll there.
      const size=44,gap=6,step=size+gap;
      const anchorRect=trigger.getBoundingClientRect(),bounds=area.getBoundingClientRect();
      const cx=anchorRect.left-bounds.left+anchorRect.width/2,cy=anchorRect.top-bounds.top+anchorRect.height/2;
      const room=[width-cx-30,cx-30,height-cy-30,cy-30];
      const count=prefs.quick.length+Number(!!options.active?.('reset-view'));
      const regions=room.map((space,index)=>{
        const horizontal=index<2;
        const along=Math.max(size,space-8),across=(horizontal?height:width)-16;
        const slots=Math.max(1,Math.floor((along+gap)/step));
        const other=Math.max(1,Math.floor((across+gap)/step));
        const main=Math.min(count,slots);
        const cross=Math.ceil(count/main);
        return {index,horizontal,main,cross,along,across,available:space>=size+8,fits:space>=size+8&&cross<=other,capacity:slots*other,linear:main===count};
      });
      const nearestSide=Math.min(cx,width-cx)<Math.min(cy,height-cy);
      const followsEdge=region=>nearestSide?!region.horizontal:region.horizontal;
      regions.sort((a,b)=>Number(b.available)-Number(a.available)||Number(b.fits)-Number(a.fits)||Number(b.linear)-Number(a.linear)||
        Number(followsEdge(b))-Number(followsEdge(a))||room[b.index]-room[a.index]||b.capacity-a.capacity);
      const region=regions[0],direction=region.index;
      const columns=region.horizontal?region.main:region.cross;
      menu.style.gridTemplateColumns='repeat('+columns+',44px)';
      menu.style.maxWidth=Math.max(size,region.horizontal?region.along:region.across)+'px';
      menu.style.maxHeight=Math.max(size,region.horizontal?region.across:region.along)+'px';
      const w=menu.offsetWidth,h=menu.offsetHeight;
      const coords=[[cx+30,cy-h/2],[cx-30-w,cy-h/2],[cx-w/2,cy+30],[cx-w/2,cy-30-h]][direction];
      clampBox(menu,...coords);
    }
    if(!bar.hidden){
      clampBox(bar,p.x*width-bar.offsetWidth/2,p.y*height-bar.offsetHeight/2);
    }
    if(!settings.hidden)clampBox(settings,(width-settings.offsetWidth)/2,8);
    if(!secondary.hidden){
      if(!secondaryAnchor?.isConnected||secondaryAnchor.closest('[hidden]')){
        secondaryLife?.abort();secondaryLife=null;modal='';secondaryAnchor=null;secondary.hidden=true;
        syncPopoverExpanded();
      }else{
        secondary.style.maxWidth=Math.max(160,width-16)+'px';
        secondary.style.maxHeight=Math.max(120,height-16)+'px';
        const anchor=secondaryAnchor.getBoundingClientRect();
        const w=secondary.offsetWidth,h=secondary.offsetHeight;
        const x=anchor.left-bounds.left,y=anchor.top-bounds.top;
        const candidates=[[x,y+anchor.height+6],[x,y-h-6],[x+anchor.width+6,y],[x-w-6,y]];
        const fits=([left,top])=>left>=8&&top>=8&&left+w<=width-8&&top+h<=height-8;
        clampBox(secondary,...(candidates.find(fits)||candidates.sort((a,b)=>
          Math.max(0,8-a[0])+Math.max(0,8-a[1])+Math.max(0,a[0]+w-width+8)+Math.max(0,a[1]+h-height+8)-
          Math.max(0,8-b[0])-Math.max(0,8-b[1])-Math.max(0,b[0]+w-width+8)-Math.max(0,b[1]+h-height+8))[0]));
      }
    }
  }
  let preferredInterface=prefs.defaultInterface;
  function syncPopoverExpanded(){
    for(const el of area.querySelectorAll('[aria-haspopup="true"]'))
      el.setAttribute('aria-expanded',String(modal==='secondary'&&!secondary.hidden&&el===secondaryAnchor));
  }
  function show(next){
    if(!pending&&(next==='menu'||next==='bar'))preferredInterface=next;
    const changed=mode!==next;
    mode=next;
    reveal();
    if(pending||modal!=='secondary'){secondaryLife?.abort();secondaryLife=null;}
    trigger.hidden=(!pending&&mode==='bar')||modal==='settings';
    menu.hidden=mode!=='menu'||modal==='settings';
    bar.hidden=pending||mode!=='bar'||modal==='settings';
    settings.hidden=modal!=='settings';
    secondary.hidden=pending||modal!=='secondary';
    shield.hidden=mode!=='menu'&&!modal;
    // The local shield owns dismissal taps. Making the iframe inert
    // would blur its native keyboard proxy and dismiss the OS keyboard.
    trigger.setAttribute('aria-expanded',String(mode==='menu'));
    syncPopoverExpanded();
    area.dataset.view=modal||mode;
    if(changed){cancelPresses();options.modeChanged?.(mode);}
    position();refresh();
  }
  function setPending(value){
    const next=Boolean(value);
    if(next===pending)return;
    pending=next;
    if(pending){
      cancelPresses();
      if(modal==='secondary'){secondaryLife?.abort();secondaryLife=null;modal='';secondaryAnchor=null;}
    }
    show(mode);
  }
  function close(focus=false){
    if(modal){
      if(modal==='secondary'){secondaryLife?.abort();secondaryLife=null;secondaryAnchor=null;}
      modal='';show(returnMode);
    }
    else if(mode==='menu')show('collapsed');
    else return false;
    if(focus&&!trigger.hidden&&!stage.classList.contains('streaming-keyboard-open'))trigger.focus({preventScroll:true});
    return true;
  }
  function toggle(){if(!close())show(mode==='bar'?'menu':pending?'menu':preferredInterface);}
  function openSettings(section){
    cancelPresses();options.release?.();
    returnMode=mode==='bar'?'bar':'collapsed';modal='settings';
    if(section)options.section?.(section);
    show(mode);
  }
  function bindHoldRepeat(b,id,onTrigger,controlSignal){
    const info=commands[id];
    if(!info)return;
    let held=false,down=false,holdTimer,repeatTimer;
    const clear=()=>{down=false;clearTimeout(holdTimer);clearInterval(repeatTimer);delete b.dataset.holding;pendingPresses.delete(cancel);};
    const cancel=()=>{if(down)held=true;clear();};
    const repeatable=['up','down','left','right','backspace','delete'].includes(id);
    b.addEventListener('pointerdown',e=>{
      if(e.button!==0)return;
      held=false;down=true;
      const delay=info.modifier?550:repeatable?450:0;
      if(!delay)return;
      pendingPresses.add(cancel);
      b.dataset.holding='';
      b.style.setProperty('--hold-time',delay+'ms');
      holdTimer=setTimeout(()=>{
        held=true;
        if(repeatable){onTrigger(false);repeatTimer=setInterval(()=>onTrigger(false),100);}
        else onTrigger(true);
      },delay);
    },{signal:controlSignal});
    b.addEventListener('pointerup',clear,{signal:controlSignal});
    for(const event of ['pointercancel','pointerleave','lostpointercapture'])b.addEventListener(event,cancel,{signal:controlSignal});
    b.addEventListener('click',e=>{if(held){e.stopImmediatePropagation();held=false;}},{capture:true,signal:controlSignal});
    controlSignal.addEventListener('abort',clear,{once:true});
  }
  function secondaryMenu(key,anchor){
    secondaryLife?.abort();
    secondaryLife=new AbortController();
    const popoverSignal=secondaryLife.signal;
    if(modal!=='secondary')returnMode=mode;
    modal='secondary';secondaryAnchor=anchor;
    const group=barGroups[key];
    const items=key==='copy'?[['copy','Copy'],['copy-device','Copy to Device']]:
      key==='paste'?[['paste-pc','Paste'],['paste-device','Paste from Device']]:
      group?group.items.map(id=>[id,commands[id].label]):[];
    const layout=group?group.layout:'list';
    const keepOpen=!!group?.keepOpen;
    const title=group?group.label:key==='copy'?'Copy':'Paste';
    secondary.dataset.layout=layout;
    secondary.setAttribute('aria-label',title);
    const itemsBox=el('div',{class:'streaming-popover-items'},items.map(([id,label])=>{
      const triggerItem=async(hold=false)=>{
        if(['settings','mouse','touch','disconnect'].includes(id)){
          secondaryLife?.abort();secondaryLife=null;secondaryAnchor=null;
          run(id,hold);
          return;
        }
        const result=await options.command?.(id,hold);
        if(!keepOpen&&result!==false&&modal==='secondary'){
          secondaryLife?.abort();secondaryLife=null;secondaryAnchor=null;
          modal='';show(returnMode);
        }
        refresh();
      };
      const content=layout==='grid'?commandContent(id,options.icon):el('span',{},commandIcons[id]&&options.icon?options.icon(commandIcons[id]):null,label);
      const choice=button(content,()=>void triggerItem(false),label);
      choice.dataset.command=id;
      choice.disabled=options.available?!options.available(id):false;
      bindHoldRepeat(choice,id,hold=>void triggerItem(hold),popoverSignal);
      return choice;
    }));
    const parts=[];
    if(group){
      parts.push(el('div',{class:'streaming-popover-head'},
        el('span',{},title),
        button(structuralIcon('clear',options.icon),()=>close(),'Close group')));
    }
    parts.push(itemsBox);
    secondary.replaceChildren(...parts);
    show(mode);
  }
  function run(id,hold=false){
    if(id==='bar'){if(pending)return;modal='';show('bar');return;}
    if(id==='menu'){modal='';show('menu');return;}
    if(id==='settings'){openSettings();return;}
    if(id==='mouse'||id==='touch'){openSettings('mouse');return;}
    if(id==='disconnect'&&!(options.confirmDisconnect?options.confirmDisconnect():window.confirm('Disconnect this stream?')))return;
    if(mode==='menu'||(id==='gamepad'&&!options.active?.('gamepad')))show('collapsed');
    options.command?.(id,hold);
    refresh();
  }
  function control(id){
    const info=commands[id], b=el('button',{class:'btn',type:'button','aria-label':info.label,title:info.label},commandContent(id,options.icon));
    b.dataset.command=id;
    const opensPopover=id==='copy'||id==='paste'||isBarGroup(id);
    if(isBarGroup(id))b.dataset.group='true';
    if(opensPopover){b.setAttribute('aria-haspopup','true');b.setAttribute('aria-expanded','false');}
    b.onclick=()=>{
      if(modal==='secondary'&&secondaryAnchor===b){close();return;}
      if(opensPopover){secondaryMenu(id,b);return;}
      if(modal==='secondary'){close();return;}
      run(id);
    };
    if(!isBarGroup(id))bindHoldRepeat(b,id,hold=>run(id,hold),renderLife.signal);
    return b;
  }
  function refresh(){
    for(const b of area.querySelectorAll('[data-command]')){
      const id=b.dataset.command;
      if(id==='reset-view')b.hidden=!options.active?.(id);
      b.disabled=options.available?!options.available(id):false;
      const active=options.active?.(id);
      b.setAttribute('aria-pressed',String(!!active));
      if(active==='locked')b.dataset.locked='';else delete b.dataset.locked;
      const label=id==='keyboard'&&active?'Hide Keyboard':id==='audio'&&active?'Unmute Audio':
        id==='gamepad'&&active?'Hide Virtual Gamepad':['copy','paste'].includes(id)?commands[id].label+' options':commands[id].label;
      b.title=label;b.setAttribute('aria-label',label);

    }
  }
  function dragHandle(element,state){
    listen(element,'pointerdown',e=>{
      if(e.button!==0||press)return;
      skipClick=false;
      const center=state==='bar'?bar.getBoundingClientRect():trigger.getBoundingClientRect();
      press={element,orientation,bounds:area.getBoundingClientRect(),previous:{...prefs.positions[orientation][state]},id:e.pointerId,x:e.clientX,y:e.clientY,dx:center.left+center.width/2-e.clientX,dy:center.top+center.height/2-e.clientY,state,moved:false};
      e.preventDefault();
      try{element.setPointerCapture(e.pointerId);}catch{}
      if(state==='collapsed'&&mode==='collapsed')timer=setTimeout(()=>{
        if(!press||press.moved)return;
        skipClick=true;
        if(prefs.hold!=='none')run(prefs.hold);
      },550);
    });
    listen(element,'pointermove',e=>{
      if(press?.id!==e.pointerId||Math.hypot(e.clientX-press.x,e.clientY-press.y)<7&&!press.moved)return;
      clearTimeout(timer);press.moved=true;skipClick=true;
      const bounds=press.bounds;
      const p=point({x:(e.clientX+press.dx-bounds.left)/bounds.width,y:(e.clientY+press.dy-bounds.top)/bounds.height},defaults[state]);
      if(state==='bar')pointOverride=p;
      else prefs.positions[orientation].collapsed=p;
      if(!dragFrame)dragFrame=requestAnimationFrame(()=>{dragFrame=0;position();});
    });
    const end=e=>{
      if(press?.id!==e.pointerId)return;
      clearTimeout(timer);
      if(press.moved&&e.type==='pointerup'){
        const p=state==='bar'?pointOverride:prefs.positions[orientation].collapsed;
        if(prefs.snap){
          const {width,height}=area.getBoundingClientRect();
          const distance=[p.x*width,(1-p.x)*width,p.y*height,(1-p.y)*height];
          const edge=distance.indexOf(Math.min(...distance));
          if(edge===0)p.x=0;else if(edge===1)p.x=1;else if(edge===2)p.y=0;else p.y=1;
        }
        prefs.positions[orientation][state]=p;options.save?.(streamingPreferences(prefs));
      }else if(e.type!=='pointerup'){skipClick=true;prefs.positions[orientation][state]=press.previous;}
      cancelAnimationFrame(dragFrame);dragFrame=0;press=null;pointOverride=null;position();
    };
    for(const type of ['pointerup','pointercancel','lostpointercapture'])listen(element,type,end);
    listen(element,'contextmenu',e=>e.preventDefault());
  }
  bar.replaceChildren();
  const handle=button(structuralIcon('grip',options.icon),()=>{},'Drag Function Bar');
  const barMenu=button(structuralIcon('quick-menu',options.icon),()=>{modal='';secondaryAnchor=null;show('menu');},'Quick Menu');
  const collapse=button(structuralIcon('collapse',options.icon),()=>{options.release?.();modal='';secondaryAnchor=null;show('collapsed');},'Collapse Function Bar');
  const body=el('div',{class:'function-bar-items'});
  bar.append(handle,body,barMenu,collapse);
  listen(body,'scroll',()=>{if(modal==='secondary')position();});
  dragHandle(handle,'bar');dragHandle(trigger,'collapsed');
  function render(){
    if(modal==='secondary'){modal='';secondaryAnchor=null;show(returnMode);}
    renderLife?.abort();renderLife=new AbortController();
    menu.replaceChildren(...prefs.quick.map(id=>control(id)),control('reset-view'));
    body.replaceChildren(...prefs.bar.map(id=>control(id)),control('reset-view'));
    bar.dataset.orientation=prefs.orientation==='vertical'?'vertical':'horizontal';
    bar.style.setProperty('--bar-size',prefs.size+'px');
    bar.style.setProperty('--bar-opacity',String(prefs.opacity/100));
    stage.style.setProperty('--statistics-bar-offset',(prefs.size+24)+'px');
    position();refresh();
  }
  listen(trigger,'click',e=>{if(!skipClick||!e.detail){if(mode==='menu')close();else show(pending?'menu':preferredInterface);}skipClick=false;});
  listen(shield,'pointerdown',e=>e.preventDefault());
  listen(shield,'click',()=>close());
  listen(area,'pointerdown',event=>{
    if(event.target===area)return;
    interactions.add(event.pointerId);reveal();
  });
  for(const type of ['pointerup','pointercancel','lostpointercapture'])listen(window,type,event=>{
    if(interactions.delete(event.pointerId))armIdle();
  });
  listen(area,'focusin',reveal);
  listen(area,'click',armIdle);
  listen(area,'wheel',reveal);
  listen(stage,'pointerdown',event=>{
    if(event.target===stage||event.target.closest('#streaming-viewer,#streaming-pan'))reveal();
  });
  document.addEventListener('close',armIdle,{capture:true,signal});
  listen(stage,'streaming-viewport',()=>{
    position();
    if(!stage.classList.contains('streaming-keyboard-open')&&!stage.hasAttribute('data-manual-keyboard'))reveal();
  });
  listen(document,'visibilitychange',()=>{if(document.hidden){cancelPresses();cancelDrag();interactions.clear();clearTimeout(idleTimer);}else armIdle();});
  listen(window,'blur',()=>queueMicrotask(()=>{if(!document.hasFocus()){cancelPresses();cancelDrag();interactions.clear();armIdle();}}));
  listen(document,'keydown',e=>{
    if(e.key==='Escape'&&close(true)){e.preventDefault();return;}
    if(e.code==='F10'&&e.ctrlKey&&e.shiftKey){e.preventDefault();if(!e.repeat)toggle();}
  });
  const observer=new ResizeObserver(position);
  observer.observe(area);observer.observe(menu);observer.observe(bar);observer.observe(settings);observer.observe(secondary);
  signal.addEventListener('abort',()=>{cancelAnimationFrame(dragFrame);clearTimeout(idleTimer);cancelPresses();cancelDrag();secondaryLife?.abort();renderLife?.abort();observer.disconnect();modal='';show('collapsed');},{once:true});
  render();show('collapsed');
  return {close,toggle,reveal,setPending,collapse:()=>{modal='';show('collapsed');},openSettings,refresh,update(value){const next=streamingPreferences(value);const changed=JSON.stringify([prefs.quick,prefs.bar,prefs.orientation,prefs.size,prefs.opacity])!==JSON.stringify([next.quick,next.bar,next.orientation,next.size,next.opacity]);prefs=next;if(changed){barEdge=null;render();}else position();},get mode(){return mode;},get settingsOpen(){return modal==='settings';}};
}
