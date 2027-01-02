// Shared Manager and Remote components. Transport and authority stay with the host.
globalThis.bcmCompanion = (()=>{
  const paths=Object.freeze(/* shared icons */ {
  "steam-library": "M2 12a10 10 0 1 1 1 4 M2 12l7 3a2 2 0 1 1-2 3l-5-2 M6 13.7a3.6 3.6 0 1 1-1 5 M9 13l3-5a4 4 0 1 1 4 4l-4 4 M18 8a2 2 0 1 1-4 0 2 2 0 0 1 4 0",
  "puzzle": "M3 3h6a3 3 0 1 1 6 0h5v6a3 3 0 1 1 0 6v6h-6a3 3 0 1 0-5 0H3v-6a3 3 0 1 0 0-6Z",
  "preview": "M2 12Q12 -3 22 12Q12 27 2 12Z M15 12a3 3 0 1 1-6 0 3 3 0 1 1 6 0",
  "search-actions": "M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0M15 15l6 6",
  "streaming": "M3 8V4h18v15h-7 M3 12a8 8 0 0 1 8 8 M3 16a4 4 0 0 1 4 4 M3 20h.1",
  "launcher": "M7 14C9 8 15 3 21 3c0 6-5 12-11 14z M10 9H6l-3 4 4 1 M15 14v4l-4 3-1-4 M6 17l-3 4 4-2 M16 7a1.5 1.5 0 1 0 0 3 1.5 1.5 0 0 0 0-3",
  "timer": "M10 2h4m-2 0v3 M18 7l2-2 M12 9v5l3 2 M12 5a8 8 0 1 0 0 16 8 8 0 0 0 0-16",
  "start-streaming": "M3 8V4h18v15h-7 M3 12a8 8 0 0 1 8 8 M3 16a4 4 0 0 1 4 4 M3 20h.1 M12 7l5 3-5 3Z",
  "file-transfer": "M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8l-5-5Z M14 3v5h5 M9 13h6m-2-2 2 2-2 2 M15 17H9m2-2-2 2 2 2",
  "mouse": "M5 10a7 7 0 0 1 14 0v5a7 7 0 0 1-14 0z M12 3v6",
  "receiver": "M8 3h8v9H8z M10.5 6v2m3-2v2 M6 12h12v7a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2z M11 17h2",
  "peripheral": "M5 5h14v14H5z M9 9h6v6H9z M9 2v3m6-3v3M9 19v3m6-3v3M2 9h3m-3 6h3m14-6h3m-3 6h3",
  "controllers": "M7.5 7h9c2.4 0 4 2.2 4.7 5.2l.6 2.7c.5 2.3-2.2 3.8-3.8 2.1l-2.3-2.3H8.3L6 17c-1.6 1.7-4.3.2-3.8-2.1l.6-2.7C3.5 9.2 5.1 7 7.5 7Z M6 11h4m-2-2v4m7-2h.01m3 2h.01",
  "hardware-keyboard": "M4 5h16a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2 M6 9h.2m3.8 0h.2m3.8 0h.2m3.8 0h.2 M6 12h.2m3.8 0h.2m3.8 0h.2m3.8 0h.2 M8 15h8",
  "select-audio": "M3 16v-4a9 9 0 0 1 18 0v4 M3 13h4v7H5a2 2 0 0 1-2-2z M21 13h-4v7h2a2 2 0 0 0 2-2z",
  "shortcuts": "M3 4h18a1 1 0 0 1 1 1v7a1 1 0 0 1-1 1H3a1 1 0 0 1-1-1V5a1 1 0 0 1 1-1Z M6 8h1m3 0h1m3 0h1m3 0h1M8 10.5h8 M7 15h10l1.5 4.5c.3 1-1.2 1.8-2 .9L15 19H9l-1.5 1.4c-.8.9-2.3.1-2-.9L7 15Z",
  "devices-wake": "M7.5 7h9c2.4 0 4 2.2 4.7 5.2l.6 2.7c.5 2.3-2.2 3.8-3.8 2.1l-2.3-2.3H8.3L6 17c-1.6 1.7-4.3.2-3.8-2.1l.6-2.7C3.5 9.2 5.1 7 7.5 7Z M6 11h4m-2-2v4m7-2h.01m3 2h.01 M12 2v3",
  "audio": "M3 9h4l5-4v14l-5-4H3z M16 9a4 4 0 0 1 0 6m2-8a7 7 0 0 1 0 10",
  "mic": "M12 2a3 3 0 0 0-3 3v7a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3z M5 11a7 7 0 0 0 14 0 M12 18v4 M8 22h8",
  "mic-off": "M9 9v3a3 3 0 0 0 5.12 2.12 M15 9.34V5a3 3 0 0 0-5.94-.6 M19 11a7 7 0 0 1-1.36 4.16 M5 11a7 7 0 0 0 10.6 6 M12 18v4 M8 22h8 M3 3l18 18",
  "displays": "M3 3h18v14H3z M8 21h8m-4-4v4 M15 10a3 3 0 1 1-6 0 3 3 0 1 1 6 0 M12 5v2m0 6v2M7 10h2m6 0h2M8.5 6.5l1.4 1.4m4.2 4.2 1.4 1.4m0-7-1.4 1.4m-4.2 4.2-1.4 1.4",
  "automation": "M3 7h6v6H3z M15 3h6v6h-6z M15 15h6v6h-6z M9 10h3V6h3 M12 10v8h3",
  "select-display": "M3 3h18v14H3z M8 21h8m-4-4v4 M7 10l3 3 7-7",
  "display-actions": "M3 3h18v14H3z M8 21h8m-4-4v4 M10 6l6 4-6 4z",
  "application": "M3 4h18v16H3z M3 9h18 M6 6.5h.2",
  "actions": "m13 2-9 12h7l-1 8 10-12h-7z",
  "settings": "M4 5h16M4 12h16M4 19h16 M8 3v4m8 3v4m-6 3v4",
  "sessions": "M4 8h15m-4-4 4 4-4 4M20 16H5m4-4-4 4 4 4",
  "power": "M12 2v9m-5.3-6a8 8 0 1 0 10.6 0",
  "steam": "M2 12a10 10 0 1 1 1 4 M2 12l7 3a2 2 0 1 1-2 3l-5-2 M6 13.7a3.6 3.6 0 1 1-1 5 M9 13l3-5a4 4 0 1 1 4 4l-4 4 M18 8a2 2 0 1 1-4 0 2 2 0 0 1 4 0",
  "system": "M9 4H4v16h16V4h-5 M9 2h6v4H9z M7 11h10M7 15h10m-7-6v4m4 0v4",
  "custom": "M4 4h16a1 1 0 0 1 1 1v14a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V5a1 1 0 0 1 1-1Z M7 9l3 3-3 3m6 0h4",
  "key": "M14 10a5 5 0 1 0-3-3L2 16v5h5v-3h3v-3Z M17 6h.1",
  "sync": "M20 8a8 8 0 0 0-13-3L4 8m0-5v5h5m-5 8a8 8 0 0 0 13 3l3-3m0 5v-5h-5",
  "Play": "M6 4v16l13-8z",
  "qr-pairing": "M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h3v3h4v4h-7z",
  "remote-input": "M5 5a2 2 0 0 1 2-2h10a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2z M8 8h.01m4 0h.01m4 0h.01M8 12h.01m4 0h.01m4 0h.01",
  "clipboard": "M9 5H6a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7a2 2 0 0 0-2-2h-3 M10 3h4a1 1 0 0 1 1 1v3H9V4a1 1 0 0 1 1-1Z M8 12h8m-8 4h6",
  "close": "M18 6 6 18M6 6l12 12",
  "edit": "M12 20h9M16.5 3.5a2.12 2.12 0 1 1 3 3L7 19l-4 1 1-4Z",
  "trash": "M3 6h18M8 6V4h8v2M19 6l-1 14H6L5 6M10 11v6M14 11v6",
  "download": "M12 3v12m0 0-4-4m4 4 4-4M4 17v2a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-2",
  "pause": "M6 4h4v16H6zM14 4h4v16h-4z",
  "copy": "M9 9h10v10H9zM5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1",
  "guide": "M12 5c-2-2-5-3-9-2v16c4-1 7 0 9 2m0-16c2-2 5-3 9-2v16c-4-1-7 0-9 2m0-16v16",
  "star": "M12 2l3.09 6.26L22 9.27l-5 4.87 1.18 6.88L12 17.77l-6.18 3.25L7 14.14 2 9.27l6.91-1.01L12 2z",
  "star-filled": "M12 2l3.09 6.26L22 9.27l-5 4.87 1.18 6.88L12 17.77l-6.18 3.25L7 14.14 2 9.27l6.91-1.01L12 2z"
});
  function symbol(name,css='bc-symbol'){
    const svg=document.createElementNS('http://www.w3.org/2000/svg','svg');
    for(const [key,value] of Object.entries({class:css,viewBox:'0 0 24 24',width:18,height:18,
      'aria-hidden':'true',fill:name==='star-filled'?'currentColor':'none',stroke:'currentColor','stroke-width':1.65,
      'stroke-linecap':'round','stroke-linejoin':'round'}))svg.setAttribute(key,value);
    const path=document.createElementNS(svg.namespaceURI,'path');
    path.setAttribute('d',paths[name]||paths.actions);
    svg.append(path);
    return svg;
  }
  function physicalController(device){
    return device.classification==='Controller' && device.connection!=='Wireless receiver' &&
      !device.steamReceiver && device.deviceType!=='Wireless Receiver' && device.deviceTypeOverride!=='Wireless Receiver';
  }
  function deviceSymbol(device){
    const type=device.deviceTypeOverride||device.deviceType||(device.steamReceiver?'Wireless Receiver':device.classification);
    return symbol(({Controller:'controllers',Keyboard:'hardware-keyboard',Mouse:'mouse','Audio Device':'audio',
      'Wireless Receiver':'receiver'})[type]||'peripheral');
  }
  function actionIcon(action){
    if(action?.categoryIcon)return action.categoryIcon;
    if(action?.openTimer)return 'timer';
    if(action?.appKind)return action.appKind==='Game'?'controllers':'application';
    if(action?.component==='session'&&action.command?.endsWith('/session-switch game'))return 'controllers';
    return ({displays:'display-actions',session:'sessions','display-manager':'system'})[action?.component]||action?.component||'actions';
  }
  // Group for presentation only. The catalog IDs and component gates stay intact.
  function actionGroups(groups){
    const labels={audio:'Audio',displays:'Display',steam:'Steam',system:'System',power:'Power',sessions:'Session',clipboard:'Clipboard',custom:'Custom'};
    const rows=groups.map(group=>({...group,title:Object.hasOwn(labels,group.id)?labels[group.id]+' Actions':group.title,
      entries:group.entries.map(entry=>group.id==='sessions'&&entry.name==='Switch to KDE Plasma'?
        {...entry,name:'Switch to Desktop Mode'}:entry)}));
    const display=rows.find(group=>group.id==='displays');
    const audio=rows.find(group=>group.id==='audio');
    if(display&&audio)display.entries=display.entries.filter(entry=>{
      if(!entry.command?.endsWith('/display-profiles audio-list'))return true;
      audio.entries.push({...entry,categoryIcon:'audio'});
      return false;
    });
    return rows.filter(group=>group.entries.length);
  }
  function customTimer(start){
    const minutes=input('number','');
    Object.assign(minutes,{min:1,max:1440,step:1,required:true,placeholder:'Minutes'});
    minutes.setAttribute('aria-label','Minutes (1–1440)');
    minutes.style.width='7em';
    return line(minutes,button('Start',()=>{if(minutes.reportValidity())return start(minutes.valueAsNumber);}));
  }
  const timerMinutes=[15,30,60,90,120];
  // Native selects can keep matching :focus-visible after a pointer click.
  document.addEventListener('pointerdown', () => document.documentElement.toggleAttribute('data-pointer-input', true), true);
  document.addEventListener('keydown', () => document.documentElement.removeAttribute('data-pointer-input'), true);
  const sections='.subtabs,.reference-preview-tabs,.stream-section-tabs,.method-selector,.monitor-selector,.section-pills';
  function revealSection(bar){
    const active=bar.querySelector('[aria-selected=true],[aria-pressed=true]');
    if(!active||bar.scrollWidth<=bar.clientWidth)return;
    const rect=active.getBoundingClientRect(),bounds=bar.getBoundingClientRect();
    bar.scrollLeft+=Math.min(0,rect.left-bounds.left-3)+Math.max(0,rect.right-bounds.right+3);
  }
  function sectionChanged(bar){
    if(bar.clientWidth)revealSection(bar);
    else requestAnimationFrame(()=>{if(bar.isConnected)revealSection(bar);});
  }
  window.addEventListener('resize',()=>document.querySelectorAll(sections).forEach(sectionChanged));
  document.addEventListener('wheel',event=>{
    const bar=event.target.closest(sections);
    if(!bar||event.ctrlKey||event.shiftKey||event.deltaX||bar.scrollWidth<=bar.clientWidth)return;
    const left=bar.scrollLeft;
    bar.scrollLeft+=event.deltaY*(event.deltaMode===1?16:1);
    if(left!==bar.scrollLeft)event.preventDefault();
  },{passive:false});
  // Visual navigation is opt-in. A render, resize or restored open attribute is not a user gesture.
  function reveal(target){
    if(!target)return;
    const modal=target.closest('dialog');
    requestAnimationFrame(()=>requestAnimationFrame(()=>{
      if(!target.isConnected||!target.getClientRects().length||target.matches('details:not([open])'))return;
      if(!modal&&document.querySelector('dialog[open]'))return;
      const behavior=matchMedia('(prefers-reduced-motion: reduce)').matches?'auto':'smooth';
      const viewport=window.visualViewport;
      const top=viewport?.offsetTop||0,bottom=top+(viewport?.height||innerHeight);
      const rect=target.getBoundingClientRect();
      let y=rect.top;
      for(let root=target.parentElement;root;root=root.parentElement){
        const page=root===document.scrollingElement;
        if(!page&&root!==modal&&!/(auto|scroll)/.test(getComputedStyle(root).overflowY))continue;
        if(page&&(modal||target.closest('#streaming-stage,.remote-input-page,#mainNav,.masthead')))break;
        const bounds=page?{top,bottom}:root.getBoundingClientRect();
        let start=bounds.top+10,end=bounds.bottom-10;
        if(page)start=Math.max(start,(document.querySelector('.masthead')?.getBoundingClientRect().bottom||0)+10);
        else{
          for(const bar of root.querySelectorAll(':scope > header,:scope > .toolbar,:scope > .sp-footer,.stream-section-tabs')){
            if(bar.contains(target)||!bar.getClientRects().length)continue;
            const style=getComputedStyle(bar);
            if(style.position!=='sticky')continue;
            if(style.top!=='auto')start=Math.max(start,bounds.top+parseFloat(style.top)+bar.offsetHeight+6);
            if(style.bottom!=='auto')end=Math.min(end,bounds.bottom-bar.offsetHeight-6);
          }
        }
        const delta=y<start||rect.height>end-start?y-start:Math.max(0,y+rect.height-end);
        const shift=Math.max(-root.scrollTop,Math.min(delta,root.scrollHeight-root.clientHeight-root.scrollTop));
        if(Math.abs(shift)>1){
          root.scrollBy({top:shift,behavior});
          y-=shift;
        }
        if(page||root===modal||getComputedStyle(root).position==='fixed')break;
      }
    }));
  }
  function showDialog(dialog){
    dialog.toggleAttribute('data-nested',!!document.querySelector('dialog[open]:not(#streaming-stage):not(.pad-screen)'));
    const heading=dialog.querySelector('h1,h2,h3,.sp-header,[data-calibration-heading]')||dialog;
    if(heading!==dialog)heading.tabIndex=-1;
    heading.setAttribute('autofocus','');
    const origin=document.activeElement;
    const top=scrollY,left=scrollX,route=location.href;
    if(origin?.matches('input,textarea,[contenteditable=true]'))origin.blur();
    if(document.querySelector('meta[name="bcm-remote-build"]'))enhanceSelects(dialog);
    dialog.dispatchEvent(new CustomEvent('bcm-dialog-opening',{bubbles:true}));
    dialog.addEventListener('close',()=>{
      if(route===location.href&&!document.querySelector('dialog[open]')&&!document.documentElement.classList.contains('streaming-active'))
        window.scrollTo(left,top);
    },{once:true});
    dialog.showModal();
    if(document.activeElement!==heading)heading.focus({preventScroll:true});
    dialog.scrollTop=0;
  }
  function result(origin,message,error=false){
    if(!origin?.isConnected||!message)return;
    origin.dispatchEvent(new CustomEvent('bcm-result',{bubbles:true,detail:{message,error}}));
  }
  function showError(target,message){
    target.textContent=message;
    target.hidden=false;
    reveal(target);
  }
  function modalError(message){
    const dialog=[...document.querySelectorAll('dialog[open]')].at(-1);
    if(!dialog)return false;
    let alert=dialog.querySelector('[data-operation-error]');
    if(!alert){
      alert=el('p','','operation-error');
      alert.setAttribute('role','alert');
      alert.dataset.operationError='';
      dialog.prepend(alert);
      dialog.addEventListener('close',()=>alert.remove(),{once:true});
    }
    showError(alert,message);
    return true;
  }
  document.addEventListener('click',event=>{
    const trigger=event.target.closest('summary,button,[aria-expanded]');
    if(!trigger||trigger.closest('#mobile-menu'))return;
    if(trigger.matches('summary')&&!trigger.parentElement.open)reveal(trigger.parentElement);
    if(trigger.getAttribute('aria-expanded')==='false'){
      requestAnimationFrame(()=>{
        if(trigger.getAttribute('aria-expanded')==='true')
          reveal(document.getElementById(trigger.getAttribute('aria-controls'))||trigger.nextElementSibling);
      });
    }
  },true);
  document.addEventListener('bcm-reveal',event=>reveal(event.target));
  document.addEventListener('invalid',event=>reveal(event.target),true);
  const metricNames={cpu:'CPU',gpu:'GPU',memory:'Memory',storage:'Storage',uptime:'Uptime'};
  const names={launch:'App Launcher',routine:'Routines',schedule:'Scheduled Actions',profile:'Automations'};
  const WAKE_EVENTS=new Set(['wake','wake-any','wake-selected','wake-none','wake-none-selected']);
  const MODE_FILTERS=[['any','Any mode'],['desktop','Desktop Mode'],['game','Game Mode']];
  const DELAY_CHOICES=[[0,'No additional delay'],[2,'2 seconds'],[5,'5 seconds'],[10,'10 seconds'],[30,'30 seconds']];
  function el(tag,text='',cls=''){
    const n=document.createElement(tag);
    n.className=cls;
    n.textContent=text;
    return n;
  }
  function box(cls,...children){
    const n=el('div','',cls);
    n.append(...children);
    return n;
  }
  const line=(...children)=>box('tool-line',...children);
  const stack=(...children)=>box('tool-stack',...children);
  function details(title,...children){
    const d=el('details');
    d.append(el('summary',title),...children);
    return d;
  }
  function field(title,input){
    const label=el('label',title,'tool-field');
    label.append(input);
    return label;
  }
  function check(name,value){
    const input=el('input');
    input.type='checkbox';
    input.checked=value;
    const label=el('label','','tool-line');
    label.append(input,name);
    return label;
  }
  function input(type,value=''){
    const n=el('input');
    n.type=type;
    n.value=value;
    return n;
  }
  function select(entries,current){
    const n=el('select');
    for(const [key,name] of entries)n.add(new Option(name,key,false,key===current));
    return n;
  }
  function gameImage(source,width,desktop=false){
    const art=el('img');
    art.width=width;art.alt='';art.artSource=source;
    const fallback=()=>width===112?art.replaceWith(symbol('controllers')):art.remove();
    if(desktop){art.onerror=fallback;art.src=source;return art;}
    try {
      const [header,encoded]=source.split(',',2);
      const bytes=Uint8Array.from(atob(encoded),c=>c.charCodeAt(0));
      const url=URL.createObjectURL(new Blob([bytes],{type:header.slice(5,-7)}));
      art.onload=()=>URL.revokeObjectURL(url);
      art.onerror=()=>{URL.revokeObjectURL(url);fallback();};
      art.src=url;
    } catch {art.hidden=true;}
    return art;
  }
  // Keep the native option and its accessible label intact. Only break at catalog separators.
  function deviceLabel(text){
    const status=text.match(/ (?:\(current\)|— Currently unavailable)$/)?.[0]||'';
    const [name,...parts]=text.slice(0,text.length-status.length).split(' · ');
    const content=el('span','','step-copy');
    content.append(el('span',name));
    if(parts.length)content.append(el('small',parts.join(' · ')));
    if(status){
      const note=el('small',status);
      if(status===' (current)')note.dataset.tone='success';
      content.append(note);
    }
    return content;
  }
  function deviceFields(data,params,changed=()=>{},labels={}){
    const fields=stack();
    for(const [key,title] of [['output','Audio output'],['input','Audio input'],['display','Display']]){
      const rows=data[key];
      if(!rows)continue;
      const available=rows.filter(row=>!row.ambiguous&&(row.available||row.known)&&(!row.systemAlias||row.id===params[key]));
      const matched=available.find(row=>row.aliases?.includes(params[key]));
      if(matched)params[key]=matched.id;
      if(key==='input'&&!available.length&&!params.input){fields.append(el('small','No audio input connected.'));continue;}
      const current=rows.filter(row=>row.current&&!row.systemAlias).map(row=>row.label).join(', ');
      const choices=[['',key==='display'?'Choose a display':'Keep unchanged']];
      for(const row of available)choices.push([row.id,row.label+(!row.available?' — Currently unavailable':row.current?' (current)':'')]);
      if(params[key]&&!available.some(row=>row.id===params[key]))choices.push([params[key],(labels[key]||'Saved device')+' — Currently unavailable']);
      const menu=select(choices,params[key]||'');
      menu.disabled=!available.length&&!params[key];
      menu.onchange=()=>{
        if(menu.value)params[key]=menu.value;
        else delete params[key];
        changed();
      };
      menu.dataset.parameter=key;
      const label=key==='display'&&data.sessionMode==='game'?'Game Mode default':'Current';
      fields.append(stack(field(title,menu),el('small',label+': '+(current||'Unknown')+
        (available.length?'':' · No available devices.'))));
    }
        if(data.display)fields.append(el('small',data.message||'Desktop uses only this display. Game Mode saves the default for its next start.'));
    enhanceSelects(fields);
    return fields;
  }

  function deviceForm(data,submit,reload){
    const params={};
    const status=el('output');
    status.setAttribute('role','status');
    const apply=el('button','Apply','btn primary');
    apply.type='button';
    const update=()=>{apply.disabled=!Object.keys(params).length;};
    let fields=deviceFields(data,params,update);
    const refresh=el('button',data.display?'Refresh Displays':'Refresh Audio','btn');
    refresh.type='button';
    refresh.prepend(symbol('sync'));
    refresh.onclick=async()=>{
      refresh.disabled=apply.disabled=fields.inert=true;
      status.textContent='Refreshing…';
      try{
        const fresh=await reload();
        const next=deviceFields(fresh,params,update);
        fields.replaceWith(next);
        fields=next;
        data=fresh;
        status.textContent='Devices refreshed.';
      }catch(error){showError(status,error.message||'Refresh failed.');}
      finally{refresh.disabled=fields.inert=false;update();}
    };
    update();
    apply.onclick=async()=>{
      if(data.display&&!await bcmCompanion.ask(data.sessionMode==='game'?'Set this display for the next Game Mode start?':
        'Use only this display? Other physical displays will be disabled.'))return;
      refresh.disabled=apply.disabled=true;
      fields.inert=true;
      try{await submit({...params});}
      catch(error){showError(status,error.message||'Selection failed. Scan again.');}
      finally{refresh.disabled=fields.inert=false;update();}
    };
    return stack(fields,reload?line(apply,refresh):apply,status);
  }

  function parameterLabels(step){
    const p=step.params||{};
    if(typeof p.id==='number')return [step.labels?.id||'Saved Steam game',
      'folder' in p?step.labels?.folder||'Saved drive':'','index' in p?'Position '+(p.index+1):''].filter(Boolean);
    if('percent' in p)return [p.percent+'%'];
    if('minutes' in p)return [p.action==='shutdown'?'Power off':'Suspend',duration(p.minutes)];
    if('path' in p||'url' in p||'title' in p)return [p.path||p.url||p.title||''].map(s=>s.slice(0,80));
    return null;
  }
  function duration(m){return [m>=60&&Math.floor(m/60)+' h',m%60&&m%60+' min'].filter(Boolean).join(' ');}
  function stepPicker(actions,step,request,title){
    const options=stack();
    async function render(id){
      options.replaceChildren();
      const action=actions.find(a=>a.id===id);
      if(action?.parameter){
        const values=step.params??={};
        const add=(key,title,type='text',initial='',min=0,max=100)=>{
          const control=type==='choice'?select([['suspend','Suspend'],['shutdown','Power off']],values[key]??initial):
            input(type,values[key]??initial);
          if(type==='number')Object.assign(control,{min,max,step:1,required:true});
          const update=()=>{
            values[key]=type==='number'?control.valueAsNumber:control.value;
            picker.refreshSummary?.();
          };
          control.oninput=control.onchange=update;
          options.append(field(title,control));
          update();
          return control;
        };
        if(action.parameter.startsWith('steam')){
          const search=input('search'),hint=el('small','Loading Steam…'),games=stack();
          search.placeholder='Search games';search.setAttribute('aria-label',search.placeholder);
          options.append(search,hint,games);
          try{
            const data=await request({op:'steamOptions'});
            if(step.params!==values||!options.contains(games))return;
            const draw=()=>{
              const matches=(data.items||[]).filter(r=>r.name.toLowerCase().includes(search.value.trim().toLowerCase()));
              const current=data.items?.find(r=>r.id===values.id);
              if(current)(step.labels??={}).id=current.name;
              hint.textContent=current?'Selected · '+current.name:matches.length?'Select a game':data.status;
              games.replaceChildren(...matches.slice(0,12).map(r=>button(r.name,()=>{
                values.id=r.id;draw();picker.refreshSummary?.();
                options.dispatchEvent(new Event('change',{bubbles:true}));
              })));
            };
            search.oninput=draw;draw();
            if(action.parameter==='steamInstall'){
              const drive=steamDrives(data,values.folder);
              drive.onchange=()=>{
                if(drive.value){values.folder=Number(drive.value);(step.labels??={}).folder=drive.selectedOptions[0].textContent;}
                else delete values.folder;
                picker.refreshSummary?.();
              };
              options.append(field('Install to',drive));
              enhanceSelects(options);
            }
            if(action.parameter==='steamMove')add('index','Queue index (0 is first)','number',0,0,65535);
          }catch(e){hint.textContent=e.message;}
          return;
        }
        switch(action.parameter){
          case 'timer': add('minutes','Minutes','number',5,1,1440);add('action','Action','choice','suspend');break;
          case 'volume':case 'micVolume':add('percent','Volume (%)','number',50);break;
          case 'notify':add('title','Title');add('message','Message');break;
          case 'url':add('url','URL','url');break;
          default:{
            const path=add('path','PC path');
            if(action.browse)options.append(button('Browse',async()=>{
              const result=await request({op:'pickPath',folder:action.parameter==='folder'});
              if(result.path){path.value=result.path;path.oninput();}
            }));
          }
        }
        return;
      }
      if(!action?.selector)return;
      const params=step.params??={};
      const host=stack(el('small','Loading devices…'));
      options.append(host);
      try{
        const data=await request({op:'devices',action:id});
        const selector=actions.find(a=>a.id===id)?.selector;
        if(selector==='display')data.message='Use only this display in the active desktop session.';
        if(selector==='gameDisplay')data.message='Save the default display for the next Game Mode session.';
        host.replaceChildren(deviceFields(data,params,()=>picker.refreshSummary?.(),step.labels));
        picker.refreshSummary?.();
      }catch(error){host.replaceChildren(el('small',error.message));}
    }
    const picker=actionPicker(()=>step.savedAlias?.id===step.id?
      [...actions.filter(a=>a.id!==step.savedAlias.canonicalId),step.savedAlias]:actions,step.id,id=>{
      if(step.id!==id){delete step.retry;delete step.savedAlias;}
      step.id=id;
      picker.updateRetry?.();
      delete step.params;
      delete step.labels;
      render(id);
      picker.refreshSummary?.();
    },title,step.name&&!step.id?step.name:undefined);
    render(step.id);
    picker.parameters=options;
    picker.wrap.append(options);
    return picker;
  }

  function savedStep({id,delay=0,params,onFailure,retry}){
    const step=params?{id,delay,params}:{id,delay};
    if(onFailure==='continue')step.onFailure=onFailure;
    if(retry&&retry.mode!=='automatic')step.retry={...retry};
    return step;
  }

  let activeComboClose=null;
  let suppressGhostClickUntil=0;
  function createCombobox(menu,opts={}){
    if(menu.parentElement?.classList.contains('bcm-combo')){
      if(menu._bcmComboConfig&&opts.searchable===true){
        menu._bcmComboConfig.searchable=true;
        if(opts.placeholder)menu._bcmComboConfig.placeholder=opts.placeholder;
        if(opts.emptyText)menu._bcmComboConfig.emptyText=opts.emptyText;
      }
      menu._syncCombobox?.();
      return menu.parentElement;
    }
    if(menu.multiple||menu.hasAttribute('data-native-select')||menu.classList.contains('media-player-select'))return menu;
    const cfg={searchable:opts.searchable!==false,placeholder:opts.placeholder||'Search…',emptyText:opts.emptyText||'No matching options'};
    menu._bcmComboConfig=cfg;
    const wrap=el('div','','bcm-combo');
    if(menu.parentElement)menu.before(wrap);
    const isRemote=Boolean(document.querySelector('meta[name="bcm-remote-build"]'));
    menu.classList.add('bcm-combo-native');
    menu.tabIndex=-1;
    menu.setAttribute('aria-hidden','true');
    if(isRemote)menu.inert=true;
    const blockNative=ev=>{ev.preventDefault();ev.stopPropagation();if(isRemote&&ev.type==='focus')menu.blur();};
    for(const type of ['pointerdown','touchstart','mousedown','click',...(isRemote?['focus']:[])])menu.addEventListener(type,blockNative,{capture:true});

    const trigger=el('button','','bcm-combo-trigger');
    trigger.type='button';
    trigger.setAttribute('role','combobox');
    trigger.setAttribute('aria-haspopup','listbox');
    trigger.setAttribute('aria-expanded','false');
    const ariaLabel=menu.getAttribute('aria-label');
    if(ariaLabel)trigger.setAttribute('aria-label',ariaLabel);
    const valueSpan=el('span','','bcm-combo-value');
    const arrow=el('span','','bcm-combo-arrow');
    arrow.setAttribute('aria-hidden','true');
    arrow.innerHTML='<svg viewBox="0 0 16 16" width="14" height="14" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M4 6l4 4 4-4"/></svg>';
    trigger.append(valueSpan,arrow);
    // Keep trigger BEFORE hidden select so wrapping <label> never forwards clicks to native <select>.
    wrap.append(trigger,menu);

    const syncTrigger=()=>{
      const selected=menu.selectedOptions?.[0];
      const text=selected?selected.text:(menu.options[0]?.text||'Select…');
      const shortText=selected?.dataset?.shortLabel||text;
      valueSpan.textContent=shortText;
      valueSpan.classList.toggle('is-placeholder',!menu.value);
      trigger.disabled=Boolean(menu.disabled);
      trigger.title=text;
      const curLabel=menu.getAttribute('aria-label');
      if(curLabel)trigger.setAttribute('aria-label',curLabel);
      else if(menu.id){
        const lab=document.querySelector(`label[for="${CSS.escape(menu.id)}"]`);
        if(lab)trigger.setAttribute('aria-label',lab.textContent.trim());
      }
    };
    menu._syncCombobox=syncTrigger;
    menu._bcmCombo=wrap;
    menu.addEventListener('change',syncTrigger);
    if(typeof MutationObserver!=='undefined'){
      const obs=new MutationObserver(()=>{syncTrigger();});
      obs.observe(menu,{childList:true,subtree:true,attributes:true,attributeFilter:['disabled','selected','label','aria-label']});
    }
    syncTrigger();

    let panel=null,backdrop=null,search=null,listEl=null,activeIdx=-1,visibleBtns=[],life=null,typeBuf='',typeTimer=null;

    const readOptions=()=>{
      const groups=[];
      for(const child of menu.children){
        if(child.tagName==='OPTGROUP'){
          const items=[...child.children].filter(o=>o.tagName==='OPTION'&&!o.disabled).map(o=>({
            value:o.value,
            text:o.text,
            shortLabel:o.dataset?.shortLabel||'',
            description:o.dataset?.description||'',
            group:child.label,
            search:[child.label,o.text,o.dataset?.search||'',o.value].join(' ').toLowerCase(),
          }));
          if(items.length)groups.push({label:child.label,items});
        }else if(child.tagName==='OPTION'&&!child.disabled){
          const last=groups.at(-1);
          const item={
            value:child.value,
            text:child.text,
            shortLabel:child.dataset?.shortLabel||'',
            description:child.dataset?.description||'',
            group:'',
            search:[child.text,child.dataset?.search||'',child.value].join(' ').toLowerCase(),
          };
          if(last&&!last.label)last.items.push(item);
          else groups.push({label:'',items:[item]});
        }
      }
      return groups;
    };

    const setActive=idx=>{
      visibleBtns.forEach(b=>b.classList.remove('is-active'));
      activeIdx=idx;
      const focusTarget=search||listEl;
      if(idx>=0&&idx<visibleBtns.length){
        const btn=visibleBtns[idx];
        btn.classList.add('is-active');
        btn.scrollIntoView({block:'nearest'});
        if(btn.id)focusTarget?.setAttribute('aria-activedescendant',btn.id);
      }else{
        focusTarget?.removeAttribute('aria-activedescendant');
      }
    };

    const renderList=(query='')=>{
      if(!listEl)return;
      const q=query.trim().toLowerCase();
      const current=menu.value;
      const groups=readOptions();
      const frag=document.createDocumentFragment();
      visibleBtns=[];
      let matchCount=0;
      const listId='bcm-opt-'+Math.random().toString(36).slice(2,8);
      for(const g of groups){
        const items=g.items.filter(item=>{
          if(!q)return true;
          if(item.value===''&&!g.label)return false;
          return item.search.includes(q);
        });
        if(!items.length)continue;
        matchCount+=items.length;
        if(g.label){
          const heading=el('div',g.label,'bcm-combo-group-label');
          heading.setAttribute('role','presentation');
          frag.append(heading);
        }
        for(const item of items){
          const btn=el('button','','bcm-combo-option');
          btn.type='button';
          btn.id=listId+'-'+visibleBtns.length;
          btn.setAttribute('role','option');
          const isSelected=item.value===current;
          btn.setAttribute('aria-selected',String(isSelected));
          if(isSelected)btn.classList.add('is-selected');
          btn.dataset.value=item.value;
          const labelSpan=el('span',item.text,'bcm-combo-option-text');
          if(menu.dataset.parameter||menu.id==='screenAudioDevice')labelSpan.replaceChildren(deviceLabel(item.text));
          else if(item.shortLabel&&item.description){
            btn.classList.add('has-description');
            labelSpan.replaceChildren(
              el('span',item.shortLabel,'bcm-combo-option-title'),
              el('small',item.description,'bcm-combo-option-desc')
            );
          }
          btn.append(labelSpan);
          if(isSelected){
            const check=el('span','✓','bcm-combo-check');
            check.setAttribute('aria-hidden','true');
            btn.append(check);
          }
          btn.addEventListener('click',ev=>{
            ev.stopPropagation();
            choose(item.value);
          });
          frag.append(btn);
          visibleBtns.push(btn);
        }
      }
      if(!matchCount){
        const empty=el('div',cfg.emptyText,'bcm-combo-empty');
        empty.setAttribute('role','status');
        frag.append(empty);
      }
      listEl.replaceChildren(frag);
      activeIdx=-1;
      (search||listEl)?.removeAttribute('aria-activedescendant');
    };

    const stage=trigger.closest('dialog.floating-editor')?.closest('#streaming-stage');
    const position=()=>{
      if(!panel||!trigger.isConnected)return;
      if(stage){
        const bounds=stage.querySelector('#streaming-controls-area').getBoundingClientRect();
        const rect=trigger.getBoundingClientRect(),gap=4;
        const width=Math.min(Math.max(rect.width,cfg.searchable?240:160),Math.max(0,bounds.width-2*gap));
        const left=Math.max(bounds.left+gap,Math.min(rect.left,bounds.right-width-gap));
        const above=Math.min(bounds.bottom,rect.top)-bounds.top-2*gap;
        const below=bounds.bottom-Math.max(bounds.top,rect.bottom)-2*gap;
        const up=below<200&&above>below;
        const height=Math.max(0,Math.min(340,up?above:below));
        Object.assign(panel.style,{width:width+'px',left:left+'px',bottom:'auto',maxHeight:height+'px'});
        const top=up?Math.min(rect.top,bounds.bottom)-gap-panel.offsetHeight:Math.max(rect.bottom,bounds.top)+gap;
        panel.style.top=top+'px';
        panel.dataset.placement=up?'top':'bottom';
        return;
      }
      const vv=window.visualViewport;
      const vpTop=vv?.offsetTop||0;
      const vpLeft=vv?.offsetLeft||0;
      const vpHeight=vv?.height||window.innerHeight;
      const vpWidth=vv?.width||window.innerWidth;
      const vpBottom=vpTop+vpHeight;
      const rect=trigger.getBoundingClientRect();
      const pad=8;
      const desiredW=Math.min(Math.max(rect.width,cfg.searchable?240:160),vpWidth-pad*2);
      const left=Math.max(vpLeft+pad,Math.min(rect.left,vpLeft+vpWidth-desiredW-pad));
      panel.style.width=desiredW+'px';
      panel.style.left=left+'px';
      const spaceBelow=vpBottom-rect.bottom-pad;
      const spaceAbove=rect.top-vpTop-pad;
      const openUp=spaceBelow<200&&spaceAbove>spaceBelow;
      const avail=Math.max(0,Math.min(340,vpHeight-2*pad,(openUp?spaceAbove:spaceBelow)-4));
      panel.style.maxHeight=avail+'px';
      if(openUp){
        panel.style.top='auto';
        panel.style.bottom=(window.innerHeight-Math.min(rect.top,vpBottom-pad)+4)+'px';
        panel.dataset.placement='top';
      }else{
        panel.style.bottom='auto';
        panel.style.top=(Math.max(rect.bottom,vpTop+pad)+4)+'px';
        panel.dataset.placement='bottom';
      }
    };

    const close=(restoreFocus=false)=>{
      if(!panel)return;
      life?.abort();
      life=null;
      clearTimeout(typeTimer);
      typeBuf='';
      backdrop?.remove();
      backdrop=null;
      panel.remove();
      panel=null;
      search=null;
      listEl=null;
      visibleBtns=[];
      activeIdx=-1;
      trigger.setAttribute('aria-expanded','false');
      if(activeComboClose===close)activeComboClose=null;
      if(restoreFocus&&trigger.isConnected)trigger.focus({preventScroll:true});
    };

    const choose=val=>{
      const changed=menu.value!==val;
      menu.value=val;
      syncTrigger();
      close(true);
      if(changed)menu.dispatchEvent(new Event('change',{bubbles:true}));
    };

    const handleKeydown=ev=>{
      if(ev.key==='ArrowDown'){
        ev.preventDefault();
        if(visibleBtns.length)setActive(activeIdx<visibleBtns.length-1?activeIdx+1:0);
      }else if(ev.key==='ArrowUp'){
        ev.preventDefault();
        if(visibleBtns.length)setActive(activeIdx>0?activeIdx-1:visibleBtns.length-1);
      }else if(ev.key==='Home'&&visibleBtns.length){
        ev.preventDefault();setActive(0);
      }else if(ev.key==='End'&&visibleBtns.length){
        ev.preventDefault();setActive(visibleBtns.length-1);
      }else if(ev.key==='Enter'||(!cfg.searchable&&ev.key===' ')){
        ev.preventDefault();
        if(activeIdx>=0&&visibleBtns[activeIdx])choose(visibleBtns[activeIdx].dataset.value);
      }else if(ev.key==='Escape'){
        ev.preventDefault();
        ev.stopPropagation();
        close(true);
      }else if(ev.key==='Tab'){
        close(false);
      }else if(!cfg.searchable&&ev.key.length===1&&!ev.ctrlKey&&!ev.metaKey&&!ev.altKey){
        typeBuf+=ev.key.toLowerCase();
        clearTimeout(typeTimer);
        typeTimer=setTimeout(()=>{typeBuf='';},600);
        const idx=visibleBtns.findIndex(b=>(b.textContent||'').trim().toLowerCase().startsWith(typeBuf));
        if(idx>=0)setActive(idx);
      }
    };

    const open=()=>{
      if(trigger.disabled)return;
      if(panel){close(true);return;}
      if(activeComboClose)activeComboClose(false);
      life=new AbortController();
      const sig=life.signal;
      backdrop=el('div','','bcm-combo-backdrop');
      backdrop.setAttribute('aria-hidden','true');
      const dismissOutside=ev=>{
        ev.preventDefault();
        ev.stopPropagation();
        // Suppress trailing iOS Safari ghost click after outside tap.
        suppressGhostClickUntil=Date.now()+400;
        const swallow=e=>{
          if(Date.now()<=suppressGhostClickUntil){e.preventDefault();e.stopPropagation();}
          document.removeEventListener('click',swallow,true);
        };
        document.addEventListener('click',swallow,true);
        setTimeout(()=>document.removeEventListener('click',swallow,true),450);
        close(false);
      };
      for(const type of ['pointerdown','touchstart','mousedown','click'])backdrop.addEventListener(type,dismissOutside);

      panel=el('div','','bcm-combo-panel'+(cfg.searchable?'':' no-search'));
      panel.setAttribute('role','dialog');
      panel.setAttribute('aria-label',ariaLabel||cfg.placeholder);
      listEl=el('div','','bcm-combo-list');
      listEl.setAttribute('role','listbox');
      if(cfg.searchable){
        const searchWrap=el('div','','bcm-combo-search-wrap');
        search=input('search','');
        search.className='bcm-combo-search';
        search.placeholder=cfg.placeholder;
        search.setAttribute('aria-label',cfg.placeholder);
        search.setAttribute('aria-autocomplete','list');
        search.autocomplete='off';
        search.spellcheck=false;
        search.dataset.selectorSearch='1';
        searchWrap.append(search);
        panel.append(searchWrap,listEl);
      }else{
        listEl.tabIndex=-1;
        panel.append(listEl);
      }

      const host=trigger.closest('dialog')||document.body;
      host.append(backdrop,panel);
      renderList('');
      position();
      trigger.setAttribute('aria-expanded','true');
      activeComboClose=close;

      if(search){
        search.addEventListener('input',()=>{
          // Real-time filtering NEVER mutates menu.value or auto-selects the first result.
          renderList(search.value);
        });
        search.addEventListener('keydown',handleKeydown);
      }else{
        const selIdx=visibleBtns.findIndex(b=>b.classList.contains('is-selected'));
        if(selIdx>=0)setActive(selIdx);
        listEl.addEventListener('keydown',handleKeydown);
      }

      const onOutside=ev=>{
        if(panel&&!panel.contains(ev.target)&&!trigger.contains(ev.target))dismissOutside(ev);
      };
      document.addEventListener('pointerdown',onOutside,{capture:true,signal:sig});
      if(stage){
        stage.addEventListener('streaming-viewport',position,{signal:sig});
        host.addEventListener('close',()=>close(false),{once:true,signal:sig});
        const observer=new ResizeObserver(position);
        for(const element of [host,trigger,panel])observer.observe(element);
        sig.addEventListener('abort',()=>observer.disconnect(),{once:true});
      }
      window.addEventListener('resize',position,{signal:sig});
      window.addEventListener('scroll',position,{capture:true,signal:sig});
      window.visualViewport?.addEventListener('resize',position,{signal:sig});
      window.visualViewport?.addEventListener('scroll',position,{signal:sig});

      requestAnimationFrame(()=>{
        const focusEl=search||listEl;
        if(focusEl&&focusEl.isConnected)focusEl.focus({preventScroll:true});
      });
    };

    trigger.addEventListener('click',open);
    trigger.addEventListener('keydown',ev=>{
      if(ev.key==='ArrowDown'||ev.key==='ArrowUp'){
        ev.preventDefault();
        if(!panel)open();
      }else if(ev.key==='Escape'&&panel){
        ev.preventDefault();
        close(true);
      }
    });

    return wrap;
  }

  function enhanceSelects(root=document,{searchable=false}={}){
    if(!root?.querySelectorAll)return;
    for(const menu of root.querySelectorAll('select')){
      if(menu.multiple||menu.hasAttribute('data-native-select')||menu.classList.contains('media-player-select'))continue;
      if(menu.parentElement?.classList.contains('bcm-combo')){
        menu._syncCombobox?.();
        continue;
      }
      createCombobox(menu,{searchable});
    }
  }

  function actionPicker(getChoices,initialId,onSelect,labelText='Action',emptyLabel='Select an action or routine'){
    const menu=el('select');
    menu.setAttribute('aria-label',labelText);
    let selected=initialId||'';
    const order=['Audio','Display','Displays','Power','Session','Sessions','Steam','System','Desktop','Apps','Routines','Custom'];
    const labelOf=a=>a.appKind?appLabel(a.appKind,a.name):a.name;
    const fill=()=>{
      const all=getChoices();
      const seen=new Set();
      const unique=[];
      for(const a of all){
        if(!a||!a.id||seen.has(a.id))continue;
        seen.add(a.id);
        unique.push(a);
      }
      const groups=new Map();
      for(const action of unique){
        const label=action.appKind?'Apps':action.group||'Other';
        if(!groups.has(label)){
          const group=el('optgroup');
          group.label=label;
          groups.set(label,group);
        }
        const opt=new Option(labelOf(action)+(action.risk?' (confirmation required)':''),action.id);
        const aliases=Array.isArray(action.aliases)?action.aliases.join(' '):'';
        opt.dataset.search=[label,action.name,labelOf(action),aliases,action.id].filter(Boolean).join(' ').toLowerCase();
        groups.get(label).append(opt);
      }
      const orderedGroups=[...groups.entries()].sort(([a],[b])=>{
        const ia=order.indexOf(a),ib=order.indexOf(b);
        return (ia<0?99:ia)-(ib<0?99:ib)||a.localeCompare(b);
      }).map(([,g])=>g);
      menu.replaceChildren(new Option(emptyLabel,''),...orderedGroups);
      if(selected&&[...menu.options].some(o=>o.value===selected))menu.value=selected;
      else if(!selected)menu.value='';
      menu._syncCombobox?.();
    };
    menu.onchange=()=>{selected=menu.value;onSelect?.(selected);fill();};
    fill();
    const combo=createCombobox(menu,{placeholder:'Search actions or routines',emptyText:'No matching actions or routines'});
    const wrap=stack(box('tool-field',el('span',labelText),combo));
    return {wrap,menu,fill,value:()=>selected||menu.value};
  }
  function button(label,fn,primary=false){
    const n=el('button',label,'btn'+(primary?' primary':''));
    n.type='button';
    n.onclick=async()=>{
      n.disabled=true;
      const out=n.closest('.tool-host')?.querySelector('output');
      if(out)out.textContent='';
      try{await fn();}
      catch(error){if(out)result(out,error.message,true);}
      finally{n.disabled=false;}
    };
    return n;
  }
  function checks(labels,selected,change){
    const controls=Object.entries(labels).map(([k,name])=>{
      const label=check(name,selected.includes(k));
      label.firstChild.value=k;
      return label;
    });
    const panel=line(...controls);
    panel.values=()=>controls.filter(c=>c.firstChild.checked).map(c=>c.firstChild.value);
    panel.onchange=()=>change?.(panel.values());
    return panel;
  }
  function metrics(selected,change){
    const defaults=Object.keys(metricNames);
    const group=checks(metricNames,selected||defaults,change);
    return details('PC Status metrics',group,button('Show all metrics',()=>{
      group.querySelectorAll('input').forEach(n=>n.checked=true);
      change(defaults);
    }));
  }
  function compact(label,fn,glyph){
    const control=button('',fn);
    control.classList.add('compact-icon');
    if(label.startsWith('Launch '))control.replaceChildren(symbol('Play'));
    else if(glyph instanceof Node)control.replaceChildren(glyph);
    else control.textContent=glyph;
    control.title=label;
    control.setAttribute('aria-label',label);
    return control;
  }
  function quitControl(game,control,refresh,message){
    const note=message||el('small');
    note.setAttribute('role','status');
    const quit=button('Quit Game',async()=>{
      if(!await bcmCompanion.ask('Quit the active game? Unsaved progress may be lost.',undefined,'Quit Game',{confirmLabel:'Confirm'}))return;
      try{
        const response=await control({action:'steam-798ca80fb189',confirmation:'EXECUTE'});
        note.textContent=response.message;
        await refresh?.();
      }catch(error){note.textContent=error.message;}
    });
    return message?quit:stack(quit,note);
  }
  const steamBytes=n=>n>=1073741824?(n/1073741824).toFixed(1)+' GiB':(n/1048576).toFixed(1)+' MiB';
  function steamDrives(data,current){
    const choices=select([['','Choose a drive'],...(data.folders||[]).map(d=>[String(d.index),
      d.name+' · '+(!d.mounted?'Offline':Number.isFinite(d.free)&&d.free>=0?steamBytes(d.free)+' free':'Space unknown')+(d.primary?' · Default':'')])],String(current??''));
    choices.setAttribute('aria-label','Steam destination');
    (data.folders||[]).forEach((d,i)=>choices.options[i+1].disabled=!d.mounted);
    return choices;
  }
  async function steamCommand(request,command,note,refresh){
    if(note.dataset.pending)return;
    note.dataset.pending='true';
    if(command.action==='install')note.dataset.install='true';else delete note.dataset.install;
    note.textContent='Request sent…';
    try{
      const answer=await request({op:'steamCommand',command});
      note.textContent=answer.message;
      await refresh();
    }catch(error){
      note.textContent=error.message;
      if(command.action==='install')await refresh();
    }finally{delete note.dataset.pending;}
  }
  function installDialog(game,data,cover,submit){
    const dialog=el('dialog','','card bcm-question steam-install');
    const destination=steamDrives(data,data.folders?.find(f=>f.primary&&f.mounted)?.index);
    const error=el('output'),cancel=button('Cancel',()=>dialog.close());
    const space=el('small');
    function describe(){
      const selected=data.folders?.find(f=>String(f.index)===destination.value);
      space.textContent=selected?destination.selectedOptions[0].textContent:'';
    }
    destination.addEventListener('change',describe);describe();
    const accept=button('Install',async()=>{
      if(!destination.value||destination.selectedOptions[0]?.disabled){
        error.textContent='Choose an available Steam library.';return;
      }
      const folder=Number(destination.value);
      dialog.close();
      await submit(folder);
    },true);
    dialog.append(el('h3','Install game'),line(cover(game.id),el('strong',game.name)),
      field('Steam library',destination),space,el('small','Steam checks required space and licenses before installation.'),
      error,line(cancel,accept));
    dialog.onclose=()=>dialog.remove();
    document.body.append(dialog);enhanceSelects(dialog);showDialog(dialog);
  }
  function cancelInstallation(game,request,message,refresh){
    return button('Cancel Installation',async()=>{
      if(await ask('Remove the partial installation of '+game.name+'?',undefined,'Cancel installation?',{destructive:true,confirmLabel:'Remove files'}))
        await steamCommand(request,{action:'cancel',id:game.id,confirmed:true},message,refresh);
    });
  }
  function licenseStatus(data){
    return data.awaiting?(data.awaiting.name||'Steam installation')+' · Awaiting license acceptance. Review each agreement in Steam on the PC.':'';
  }
  function downloadList(request,refresh,open,cover){
    const note=el('output'),tools=line(),rows=stack(),summary=el('small'),host=stack(note,tools,summary,rows);
    let controls;
    const entries=new Map();
    function draw(data){
      const pending=open&&entries.size&&['starting','reconnecting'].includes(data.connection);
      rows.inert=!!pending;
      rows.classList.toggle('sample-paused',!!pending);
      if(pending){
        summary.textContent=data.status;
        for(const button of tools.children)button.disabled=true;
        controls=null;
        return;
      }
      const caps=data.caps||[], queue=(data.downloads||[]).filter(r=>!r.complete);
      const current=queue.find(r=>r.working)||queue[0];
      const items=open?(current?[current]:[]):data.downloads||[];
      summary.textContent=open?[licenseStatus(data),queue.length>1?(queue.length-1)+' more pending':''].filter(Boolean).join(' · '):'';
      const allPaused=Boolean(queue.length&&(data.paused||queue.every(r=>r.paused||r.error)));
      const key=JSON.stringify([caps,allPaused,items.some(r=>!r.complete)]);
      if(key!==controls){
        controls=key;
        tools.replaceChildren();
        const all=allPaused?'resumeAll':'pauseAll';
        if(caps.includes(all)&&(allPaused||items.some(r=>!r.complete))){
          const allBtn=button(allPaused?'Resume all':'Pause all',()=>steamCommand(request,{action:all},note,refresh));
          allBtn.prepend(symbol(allPaused?'Play':'pause'));
          tools.append(allBtn);
        }
        if(open){
          const openBtn=button('Open Steam',open);
          openBtn.prepend(symbol('steam-library'));
          tools.append(openBtn);
        }
      }
      const ids=new Set(items.map(r=>r.id));
      for(const [id,entry] of entries)if(!ids.has(id)){entry.root.remove();entries.delete(id);}
      if(!items.length){rows.textContent=!data.downloads?data.status||'Download state unknown.':data.awaiting?'':data.idle?'No downloads.':'Waiting for queue details…';return;}
      if(!entries.size)rows.replaceChildren();
      const last=Math.max(...items.map(r=>r.index));
      items.forEach((r,i)=>{
        const id=r.id;
        let entry=entries.get(id);
        if(!entry){
          const title=el('strong'),phase=el('small'),stats=el('small'),bar=el('progress'),actions=line();
          bar.max=100;bar.setAttribute('aria-label','Overall progress');
          const message=el('small');
          const root=box('automation-entry steam-transfer',stack(title,phase,bar,stats,message),actions);
          if(cover)root.prepend(cover(id));
          entry={root,title,phase,stats,bar,actions,message};entries.set(id,entry);
        }
        if(rows.children[i]!==entry.root)rows.insertBefore(entry.root,rows.children[i]||null);
        entry.title.textContent=(r.index>=0?(r.index+1)+'. ':'')+r.name;
        const measured=Number.isFinite(r.pct)&&r.pct>=0&&r.pct<=100;
        entry.phase.dataset.tone=r.error?'error':r.complete?'success':r.paused?'warning':'';
        entry.phase.textContent=r.phase+(measured?' · Overall '+Number(r.pct.toFixed(2))+'%':'');
        entry.bar.hidden=!measured;
        if(measured)entry.bar.value=r.pct;
        entry.stats.textContent=[r.total>0&&r.done>=0&&r.done<=r.total?'Transfer '+steamBytes(r.done)+' / '+steamBytes(r.total):'',
          r.working&&r.network>0?'Network '+steamBytes(r.network)+'/s':'',
          r.working&&r.disk>0?'Disk '+steamBytes(r.disk)+'/s':'',
          r.working&&Number.isFinite(r.eta)&&r.eta>0&&r.eta<604800?'ETA '+Math.floor(r.eta/60)+'m '+r.eta%60+'s':''].filter(Boolean).join(' · ');
        const signature=JSON.stringify([key,r.index,last,r.paused,r.active,r.cancelable,r.complete,r.error,r.name]);
        if(signature===entry.signature)return;
        entry.signature=signature;entry.actions.replaceChildren();
        function add(label,action,index,glyph){
          if(!caps.includes(action))return;
          const b=button(label,async()=>{
            const cmd={action,id};
            if(index!=null)cmd.index=index;
            await steamCommand(request,cmd,entry.message,refresh);
          });
          if(glyph){
            b.replaceChildren(symbol(glyph));
            b.classList.add('compact-icon');
            b.title=label;
            b.setAttribute('aria-label',label+' '+r.name);
          }
          entry.actions.append(b);
        }
        if(r.complete){add('Clear completed','clear');return;}
        if(!data.paused){
          if(r.paused||r.error)add('Resume','resume',undefined,'Play');
          else if(r.active||r.index>=0)add('Pause','pause',undefined,'pause');
        }
        if(open)return;
        if(!r.paused||data.paused){
          if(r.index<0)add('Queue','queue');
          if(r.index>0)add('Prioritize','move',0);
          if(r.index>1)add('Move up','move',r.index-1);
          if(r.index>=0&&r.index<last)add('Move down','move',r.index+1);
        }
        if(r.cancelable&&caps.includes('cancel'))entry.actions.append(cancelInstallation(r,request,entry.message,refresh));
      });
    }
    return {host,draw};
  }
  function steamPage(root,request,launch,control,desktop=false,initial='Library',review=[]){
    let section=initial,data={},version='',timer,serial=0;
    const search=input('search'),filter=select([['all','All games'],['yes','Installed'],['no','Not installed']]);
    search.placeholder='Search games';search.setAttribute('aria-label',search.placeholder);
    filter.setAttribute('aria-label','Installation');
    const owner=select([['all','Any owner'],['mine','Owned'],['shared','Shared']]);
    owner.setAttribute('aria-label','Ownership');
    const sort=select([['az','Title A–Z'],['za','Title Z–A'],['installed','Installed first']]);
    sort.setAttribute('aria-label','Sort games');
    const tools=box('steam-filters',search,filter,owner,sort),list=stack(),status=el('small'),note=el('output');
    const start=button('Launch Steam',async()=>{
      const response=await request({op:'launchSteam'});
      note.textContent=response.message;
      await refresh();
      if(data.connection!=='closed')note.textContent='';
    },true);
    const detail=el('small');
    const info=details('Connection details',detail);
    const tabs=box(desktop?'subtabs':'subtabs steam-remote-tabs'),downloads=downloadList(request,refresh,null,cover);
    const licenseTools=line(...review);
    licenseTools.hidden=true;
    const body=stack(tabs,line(status,start),licenseTools,note,tools,list,downloads.host,info);
    body.classList.add('steam-tools');
    const artQueue=new Map(),cache=new Map(),messages=new Map();
    function cover(id){
      const icon=el('span','','steam-art');
      const key=String(id);
      icon.dataset.game=key;
      icon.append(symbol('controllers'));
      if(cache.get(key))icon.replaceChildren(gameImage(cache.get(key),48,desktop));
      else if(!cache.has(key))observer.observe(icon);
      return icon;
    }
    let limit=30,artTimer;
    const scheduleArt=ms=>{if(!artTimer)artTimer=setTimeout(()=>{artTimer=null;paintArt();},ms);};
    let loading=false;
    async function paintArt(){
      if(loading||!body.isConnected||!artQueue.size)return;
      loading=true;
      const group=[...artQueue].slice(0,8);
      for(const [icon] of group)artQueue.delete(icon);
      try{
        const art=await request({op:'steamArt',ids:group.map(([,id])=>id)});
        for(const [icon,id] of group){
          observer.unobserve(icon);
          if(cache.size>=64)cache.delete(cache.keys().next().value);
          cache.set(id,art[id]||'');
          if(art[id]&&icon.isConnected)icon.replaceChildren(gameImage(art[id],48,desktop));
        }
      }catch{/* Local covers are optional. */}
      loading=false;
      if(artQueue.size)scheduleArt(450);
    }
    const observer=new IntersectionObserver(entries=>{
      for(const e of entries){
        if(!e.isIntersecting)artQueue.delete(e.target);
        else if(e.target.dataset.game)artQueue.set(e.target,e.target.dataset.game);
        else if(e.target.isConnected){observer.unobserve(e.target);e.target.remove();e.target.more();}
      }
      if(artQueue.size)scheduleArt(180);
    });
    function draw(force=false){
      for(const b of tabs.children){b.setAttribute('aria-selected',String(b.textContent===section));b.tabIndex=b.textContent===section?0:-1;}
      const unavailable=data.connection&&data.connection!=='connected';
      tools.hidden=section!=='Library'||!!unavailable;
      list.hidden=section==='Downloads'||!!unavailable;
      downloads.host.hidden=section!=='Downloads'||!!unavailable;
      licenseTools.hidden=!data.awaiting||!review.length;
      status.textContent=licenseStatus(data)||data.status||'Connecting to Steam…';
      list.classList.toggle('steam-library-grid',section==='Library');
      start.hidden=!control||data.connection!=='closed';
      info.hidden=!data.detail;detail.textContent=data.detail||'';
      if(unavailable){version='';return;}
      if(section==='Downloads'){downloads.draw(data);return;}
      const game=data.game;
      const signature=JSON.stringify([section,data.items,data.caps,data.folders?.map(f=>[f.index,f.mounted]),game?.instance,
        game?.runningIds,data.awaiting,data.downloads?.filter(d=>!d.complete).map(d=>[d.id,d.cancelable,d.paused])]);
      if(!force&&signature===version){
        if(section==='Library')status.textContent+=' · '+list.dataset.count+' games';
        return;
      }
      version=signature;
      for(const node of list.querySelectorAll('.steam-art,.steam-more')){
        observer.unobserve(node);artQueue.delete(node);
      }
      list.replaceChildren();
      const transfers=new Map(data.downloads?.filter(d=>!d.complete).map(d=>[d.id,d]));
      const running=new Set((game?.runningIds||[game?.id]).map(String));
      const query=search.value.toLowerCase().trim();
      const rows=(data.items||[]).filter(r=>section==='Running'?running.has(String(r.id)):
        (filter.value==='all'||r.installed===(filter.value==='yes'))&&(owner.value==='all'||r.shared===(owner.value==='shared'))&&
        r.name.toLowerCase().includes(query));
      if(sort.value==='za')rows.reverse();
      if(sort.value==='installed')rows.sort((a,b)=>Number(b.installed)-Number(a.installed));
      list.dataset.count=rows.length;if(section==='Library'&&data.items)status.textContent+=' · '+rows.length+' games';
      if(section==='Running'&&game?.id&&!rows.some(r=>String(r.id)===game.id))rows.unshift(game);
      if(!rows.length){list.append(el('small',section==='Running'?'No running game detected.':data.items?.length?'No matching games.':'Waiting for the Steam library.'));return;}
      let offset=0;
      function more(){
        if(offset)limit+=30;
        for(const r of rows.slice(offset,limit)){
          const id=r.id, icon=cover(id),active=running.has(String(id))||r.running;

          const pending=transfers.get(id);
          const waiting=data.awaiting?.id===id;
          const copy=box('automation-entry-copy',el('strong',r.name),el('small',
            [active?'Running':waiting?'Awaiting license acceptance':pending?pending.phase||'In downloads':r.installed?'Installed':'Not installed',r.shared?'Shared':'Owned',
              active&&game?.minutes!=null?game.minutes+' min':''].filter(Boolean).join(' · ')));
          if(!messages.has(id))messages.set(id,el('small'));
          const message=messages.get(id);
          if(message.dataset.install&&(waiting||pending||r.ready))message.textContent='';
          const actions=line();
          const row=box('automation-entry steam-game',icon,copy,actions,message);
          if(section==='Running'){
            if(control&&String(id)===game?.id)actions.append(quitControl(game,control,refresh,message));
          }else if(!active&&pending?.cancelable&&data.caps?.includes('cancel')){
            actions.append(cancelInstallation(r,request,message,refresh));
          }else if(!active&&!pending&&!waiting){
            if(r.installed&&launch)actions.append(compact('Launch '+r.name,async()=>{
              if(await ask('Launch '+r.name+' through Steam?',undefined,'Launch game?',{confirmLabel:'Launch'})){
                try{note.textContent=(await launch({op:'launch',app:'steam-'+id})).message;}
                catch(e){note.textContent=e.message;}
              }
            }));
            if(!r.installed&&!data.awaiting&&data.caps?.includes('install'))actions.append(button('Install',()=>{
              if(!message.dataset.pending)installDialog(r,data,cover,folder=>
                steamCommand(request,{action:'install',id,folder},message,refresh));
            }));
            if(r.installed&&r.ready&&data.caps?.includes('uninstall'))actions.append(button('Uninstall',async()=>{
              if(await ask('Remove local game files for '+r.name+'?',undefined,'Uninstall game?',{destructive:true,confirmLabel:'Uninstall'}))
                await steamCommand(request,{action:'uninstall',id,confirmed:true},message,refresh);
            }));
          }
          list.append(row);
        }
        offset=limit;
        if(offset<rows.length){const next=el('span','Loading more…','steam-more');next.more=more;list.append(next);observer.observe(next);}
      }
      more();
    }
    search.oninput=filter.onchange=owner.onchange=sort.onchange=()=>{limit=30;draw(true);};
    tabs.setAttribute('role','tablist');
    tabs.setAttribute('aria-label','Steam sections');
    tabs.onkeydown=event=>{
      const buttons=[...tabs.children],i=buttons.indexOf(event.target);
      const next={ArrowLeft:(i+2)%3,ArrowRight:(i+1)%3,Home:0,End:2}[event.key];
      if(next==null||i<0)return;
      event.stopPropagation();event.preventDefault();buttons[next].click();buttons[next].focus();
    };
    for(const key of ['Library','Downloads','Running']){
      const b=button(key,async()=>{if(section===key)return;section=key;version='';draw(true);sectionChanged(tabs);await refresh();});
      if(desktop)b.className='';
      b.setAttribute('role','tab');tabs.append(b);
    }
    root.replaceChildren(body);
    enhanceSelects(tools);
    async function refresh(){
      clearTimeout(timer);
      const token=++serial;
      try{
        const next=await request({op:section==='Downloads'?'downloads':'steam'});
        if(token!==serial||!body.isConnected)return;
        data=section==='Downloads'?{...next,items:data.items,game:data.game}:next;draw();
      }catch{
        if(token!==serial||!body.isConnected)return;
        data={connection:'unavailable',status:'Steam connection unavailable'};draw();
      }
      timer=setTimeout(()=>{
        if(body.isConnected&&body.getClientRects().length)refresh();else observer.disconnect();
      },data.connection==='starting'||data.connection==='reconnecting'?2500:section==='Downloads'?2000:6000);
    }
    draw();sectionChanged(tabs);refresh();
  }
  let timer,generation=0,resume;
  function monitor(root,request,preferences,arrange,desktop=false,downloads=null,control=null){
    clearTimeout(timer);
    document.removeEventListener("visibilitychange",resume);
    const version=++generation;
    const panels=Object.fromEntries([...root.querySelectorAll(':scope > [data-panel=game],:scope > [data-panel=status]')]
      .map(panel=>[panel.dataset.panel,panel]));
    let lastGame,metricKey;
    const cells=[];
    const running=stack(),panel=downloads&&downloadList(request,async()=>panel.draw(await request({op:'downloads'})),downloads);
    const steam=stack(running);
    if(panel)steam.append(panel.host);
    function paint(key,title,node){
      if(!node){panels[key]?.remove();return;}
      const panel=panels[key] ||= el('section','',desktop?'panel':'card');
      panel.dataset.panel=key;
      if(panel.lastElementChild!==node)panel.replaceChildren(el(desktop?'h3':'h2',title),node);
      if(!panel.isConnected)root.append(panel);
    }
    function unavailable(key,title){
      if(!panels[key]?.isConnected)paint(key,title,el('small'));
      const panel=panels[key];
      panel.classList.add('sample-missing');
      panel.lastElementChild.inert=true;
      panel.firstElementChild.textContent=title+' · Temporarily unavailable';
    }
    function ready(key,title){
      const panel=panels[key];
      if(!panel?.classList.contains('sample-missing'))return;
      panel.classList.remove('sample-missing');
      panel.lastElementChild.inert=false;
      panel.firstElementChild.textContent=title;
    }
    let artKey='',artData='';
    const tick=async()=>{
      if(version!==generation || !root.isConnected)return;
      const prefs=preferences();
      if(document.hidden || !prefs)return;
      if(!root.parentElement?.getClientRects().length){
        timer=setTimeout(run,2000);
        return;
      }
      const visible=k=>!prefs.hidden?.includes(k)&&(k==='game'?prefs.showSteam:prefs.showStatus)!==false;
      const selection=prefs.metrics||Object.keys(metricNames);
      const enabled=visible('status')&&selection.length>0;
      if(!visible('game'))paint('game','',null);
      if(!enabled)paint('status','',null);
      if(!enabled&&!visible('game'))return;
      try{
        const data=await request({metrics:enabled,game:visible('game'),steam:visible('game')&&!!downloads,artKey});
        if(version!==generation||!root.isConnected)return;
        const rows=data.rows.filter(row=>selection.includes(row.group));
        if(enabled&&rows.length){
          const ordered=[...rows.filter(r=>r.percent!=null),...rows.filter(r=>r.percent==null)];
          const key=JSON.stringify(ordered.map(r=>[r.name,r.percent!=null]));
          if(key!==metricKey||!panels.status?.isConnected){
            metricKey=key;
            cells.length=0;
            const summary=box('metric-sections');
            for(const name of ['Utilization','Telemetry']){
              const grid=box('metric-grid');
              for(const row of ordered){
                if((row.percent!=null)!==(name==='Utilization'))continue;
                const value=el('strong'),block=stack(el('small',row.name),value);
                let meter;
                if(row.percent!=null){
                  meter=el('progress');meter.max=100;meter.setAttribute('aria-label',row.name);
                  block.append(meter);
                }
                cells.push({value,meter});
                grid.append(block);
              }
              if(grid.childElementCount)summary.append(box('metric-section',el('small',name),grid));
            }
            paint('status','PC Status',summary);
          }
          ready('status','PC Status');
          ordered.forEach((row,i)=>{
            const {value,meter}=cells[i];
            const label=row.value+(meter&&!row.value.endsWith('%')?' · '+row.percent+'%':'');
            if(value.textContent!==label)value.textContent=label;
            if(meter&&meter.value!==row.percent)meter.value=row.percent;
          });
        }else if(enabled)unavailable('status','PC Status');
        const game=visible('game')?data.game:null;
        if(!game?.id){artKey='';artData='';}
        else if(Object.hasOwn(game,'art')){artKey=game.artKey||'';artData=game.art||'';}
        if(game&&artKey===game.artKey)game.art=artData;
        const gameKey=JSON.stringify([game?.id,game?.name,game?.minutes,game?.instance,game?.artKey||game?.art]);
        if(gameKey!==lastGame || game&&!panels.game?.isConnected){
          lastGame=gameKey;
          const previous=panels.game?.querySelector('img');
          const info=game?.name&&line(stack(el('strong',game.name),el('small',(game.source||'Steam')+' · Running · '+game.minutes+' min')));
          if(info&&/^data:image\/(?:jpeg|png|webp);base64,/.test(game.art||'')){
            if(previous?.artSource===game.art)info.prepend(previous);
            else {
              info.prepend(gameImage(game.art,112,desktop));
            }
          }else if(info)info.prepend(symbol('controllers'));
          const message=el('small');
          if(info&&control)info.append(quitControl(game,control,resume,message));
          info?.classList.add('steam-running');
          running.replaceChildren(...(info?[info,message]:[el('small','No running game detected.')]));
          running.hidden=prefs.gameAccess===false;
        }
        if(visible('game')){
          ready('game','Steam Status');
          panel?.draw(data.downloads||{});
          if(!steam.isConnected)paint('game','Steam Status',steam);
        }
        arrange?.();
      }catch{
        if(version!==generation)return;
        if(enabled)unavailable('status','PC Status');
        if(visible('game'))unavailable('game','Steam Status');
      }
      if(version===generation&&!document.hidden)timer=setTimeout(run,enabled?2000:4000);
    };
    let busy=false;
    const run=async()=>{if(busy)return;busy=true;try{await tick();}finally{busy=false;}};
    resume=()=>{clearTimeout(timer);if(!document.hidden)run();};
    document.addEventListener('visibilitychange',resume);
    timer=setTimeout(run,0);
  }

  async function desktop(root,request,changed){
    const startup=document.getElementById('startMaximized')?.parentElement;
    if(startup)document.getElementById('startupHolder').append(startup);
    const out=el('output');
    root.classList.add('tool-host');
    root.replaceChildren(out);
    try{
      const data=await request({op:'get'});
      const flags={};
      const flag=(key,text)=>flags[key]=check(text,data[key]);
      const categories=checks({steam:'Steam Downloads',files:'File transfers',connect:'Device connections',pair:'New pairings',battery:'Low battery',timer:'Power Timer',warnings:'Connection failures'},data.categories);
      const selected=checks(metricNames,data.metrics);
      root.prepend(stack(details('System tray and startup',stack(
        ...(startup?[startup]:[]),flag('autostart','Start the Manager window at KDE login'),flag('minimized','Start in the tray at login'),
        flag('closeToTray','Close Manager to the system tray'),
        flag('compactTray','Open compact Quick Panel from the tray icon'),
        el('small','Services start independently. Without a tray, Manager opens and closes normally.'))),
        details('Desktop Notifications',stack(flag('notify','Enable desktop notifications'),categories,
          el('small','Requires the running Remote service. Received file names can appear in notification history.'),
          line(button('Send test',async()=>{await request({op:'test'});out.textContent='Sent to the desktop.';})))),
        details('Dashboard',stack(line(flag('showStatus','PC Status'),flag('showSteam','Steam Status')),
          details('PC Status metrics',selected))),
        line(button('Save desktop settings',async()=>{
          const values=Object.fromEntries(Object.entries(flags).map(([key,label])=>[key,label.firstChild.checked]));
          const saved=await request({...values,op:'save',categories:categories.values(),metrics:selected.values()});
          changed(saved);out.textContent='Desktop settings saved.';result(out,out.textContent);
        },true))));
      const dependencies=()=>{
        flags.minimized.firstChild.disabled=!flags.autostart.firstChild.checked;
        categories.querySelectorAll('input').forEach(input=>input.disabled=!flags.notify.firstChild.checked);
      };
      flags.autostart.firstChild.onchange=flags.notify.firstChild.onchange=dependencies;
      dependencies();
      changed(data);
    }catch(error){out.textContent=error.message;}
  }

  async function changeVisibility(device,send){
    if(!device.hidden){
      const warning=device.referenced?' A saved automation uses this device and will be blocked.':'';
      if(!await bcmCompanion.ask('Hide '+device.name+' from controls, wake and automations?'+warning+' Shared hardware can still wake the PC.'))return;
    }
    return send({id:device.id,action:device.hidden?'show':'hide',confirmed:true});
  }
  function activation(item,op){
    if(item.recoverable)return button('Recover',async()=>{
      if(await bcmCompanion.ask('Recover '+item.name+' using your current permissions? It will stay disabled until you enable it.'))return op('recover',{confirm:true});
    });
    const toggle=document.createElement('input');
    toggle.type='checkbox';
    toggle.setAttribute('role','switch');
    toggle.checked=Boolean(item.enabled);
    const label=(item.enabled?'Disable ':'Enable ')+item.name;
    toggle.setAttribute('aria-label',label);
    toggle.title=item.enabled?'Enabled — click to disable':'Disabled — click to enable';
    toggle.onchange=async()=>{
      const want=toggle.checked;
      toggle.checked=Boolean(item.enabled);
      if(want&&item.risk&&!await bcmCompanion.ask('Allow the reviewed disruptive or custom actions to run?'))return;
      toggle.disabled=true;
      try{
        await op(want?'enable':'disable',{confirm:true});
      }catch(error){
        toggle.checked=Boolean(item.enabled);
        const out=toggle.closest('.tool-host')?.querySelector('output');
        if(out)result(out,error.message||'Could not update state.',true);
      }finally{
        if(toggle.isConnected)toggle.disabled=false;
      }
    };
    return toggle;
  }
  const natural=new Intl.Collator('en',{numeric:true,sensitivity:'base'});
  const byName=(a,b)=>natural.compare(a.name.toLowerCase(),b.name.toLowerCase());
  const ordered=values=>Object.entries(values).sort((a,b)=>natural.compare(a[1].toLowerCase(),b[1].toLowerCase()));
  function parameterFields(kind,item){
    const controls=[];
    const values={};
    function add(key,label,type,initial,max){
      const node=input(type,item[key]??initial);
      if(max){node.min=1;node.max=max;}
      controls.push(field(label,node));
      values[key]=()=>max?Number(node.value):node.value;
    }
    if(['controller','battery'].includes(kind))add('threshold','Below (%)','number',15,100);
    if(kind==='idle')add('minutes','Idle for (minutes)','number',5,1440);
    if(kind==='time'){
      add('start','From (PC time)','time','18:00');
      add('end','Until','time','23:00');
    }
    return {controls,read:()=>Object.fromEntries(Object.entries(values).map(([k,v])=>[k,v()]))};
  }
  // WebKitGTK can display a neighbouring option as an optgroup heading.
  // Keep the native picker, with a disabled row for each nonempty category.
  const ruleGroups=[
    ['System & Session',['desktop','game','locked+','locked-','idle+','idle-'],['desktop','game','locked','unlocked','idle','time']],
    ['Startup & Wake',['startup','wake','both'],[]],
    ['Audio',['output+','input+'],['output','notOutput','input','notInput','outputAvailable','outputUnavailable','inputAvailable','inputUnavailable']],
    ['Power Timer',[],['timer','noTimer']],
    ['Devices',['device+','device-','controllerBattery+'],['connected','absent','controller']],
    ['Steam',['download+','finished+','allFinished+'],['downloadsActive','downloadsInactive']],
    ['Applications & Games',['app+','app-','game+','game-'],['running','stopped']],
    ['Streaming & Remote',['stream+','stream-','remote+','remote-'],['stream','offline']],
    ['Display, Network & Power',['display+','display-','layout+','network+','network-','ac+','battery+'],
      ['display','missing','layout','network','ac','battery']]
  ];
  const CATEGORY_ORDER=['audio','clipboard','displays','power','session','steam','system','apps','routines','custom'];
  function shortcutMenu(menu,targets){
    const initial=menu.value;
    const seen=new Set();
    const entries=[];
    const targetList=Array.isArray(targets)?targets:[];
    for(const option of [...menu.options]){
      if(seen.has(option.value))continue;
      seen.add(option.value);
      const target=targetList.find(t=>(t.id||'target:'+t.target)===option.value);
      if(!target){
        entries.push({value:option.value,label:option.text,category:'other',search:option.text.toLowerCase(),unavailable:true});
        continue;
      }
      const category=String(target.category||'custom').toLowerCase();
      const label=target.label||option.text;
      const aliases=[...(Array.isArray(target.aliases)?target.aliases:[]),target.alias].filter(Boolean);
      const search=[category,label,...aliases,option.value].join(' ').toLowerCase();
      entries.push({value:option.value,label,category,search,unavailable:false});
    }
    const groups=new Map();
    for(const item of entries){
      const key=item.unavailable?'unavailable':item.category;
      if(!groups.has(key))groups.set(key,[]);
      groups.get(key).push(item);
    }
    const orderedGroups=[...groups.entries()].sort(([a],[b])=>{
      if(a==='unavailable')return -1;
      if(b==='unavailable')return 1;
      const ia=CATEGORY_ORDER.indexOf(a),ib=CATEGORY_ORDER.indexOf(b);
      return (ia<0?99:ia)-(ib<0?99:ib)||a.localeCompare(b);
    }).map(([key,items])=>{
      const group=el('optgroup');
      group.label=key==='unavailable'?'Unavailable':key[0].toUpperCase()+key.slice(1);
      for(const item of items.sort((a,b)=>a.label.localeCompare(b.label))){
        const opt=new Option(item.label,item.value);
        opt.dataset.search=item.search;
        group.append(opt);
      }
      return group;
    });
    menu.replaceChildren(...orderedGroups);
    menu.value=initial;
    const combo=createCombobox(menu,{placeholder:'Search actions or aliases',emptyText:'No matching actions'});
    menu._syncCombobox?.();
    return combo;
  }
  function searchable(menu,label){
    return createCombobox(menu,{placeholder:label,emptyText:'No matching options'});
  }
  function ruleMenu(catalog,current,condition=false){
    const menu=select(condition?[['','Choose condition']]:[]);
    for(const [title,events,states] of ruleGroups){
      const keys=(condition?states:events).filter(key=>catalog[key]);
      if(!keys.length)continue;
      const group=el('optgroup');
      group.label=title;
      for(const key of keys)group.append(new Option(catalog[key],key,false,key===current));
      menu.append(group);
    }
    if(current&&menu.value!==current){
      const name=({'idle+':'System idle','idle-':'System active',idle:'System is idle'})[current];
      menu.add(new Option((name||(condition?'Condition':'Event'))+' — Currently unavailable',current,false,true));
    }
    return menu;
  }
  function removeButton(label,remove){
    const b=button('×',remove);
    b.title=label;
    b.setAttribute('aria-label',label);
    b.classList.add('rule-remove');
    return b;
  }
  function conditionEditor(state,item,request,out,changed){
    const sources={running:'games',stopped:'games',connected:'devices',absent:'devices',display:'display',
      missing:'display',layout:'layout',notInput:'input',notOutput:'output',inputAvailable:'input',inputUnavailable:'input',outputAvailable:'output',outputUnavailable:'output',input:'input',output:'output'};
    function leaf(saved,remove){
      const kind=ruleMenu(state.conditions||{},saved.kind,true);
      kind.setAttribute('aria-label','Condition');
      const params=box('rule-params');
      let read;
      function draw(){
        const k=kind.value,source=sources[k],initial=k===saved.kind?saved:{};
        const fields=parameterFields(k,initial);
        params.replaceChildren(...fields.controls);
        read=()=>({kind:k,...fields.read()});
        if(!source)return;
        if(source==='devices'){
          const filter=conditionFields({value:'device+'},{...initial,event:'device+',targets:initial.ids,targetNames:initial.labels},
            state,request,out);
          params.append(...filter.nodes);
          read=preview=>{
            const {deviceType,targets,targetName}=filter.values(preview);
            return {kind:k,deviceType,ids:targets,...(preview===true&&targetName?{labels:{selection:targetName}}:{})};
          };
          return;
        }
        const any={games:'Any Game',display:'Any Display'}[source];
        const menu=select([['',any||'Select source']]);
        menu.disabled=true;
        params.append(field('Source',menu));
        enhanceSelects(params);
        read=preview=>{
          if(preview==='dirty')return {kind:k,ids:menu.disabled?initial.ids||[]:menu.value?[menu.value]:[]};
          if(preview)return {kind:k,labels:{source:menu.selectedOptions[0]?.text||'Unavailable'}};
          if(menu.disabled||!any&&!menu.value)throw Error('Choose an available condition source.');
          return {kind:k,ids:menu.value?[menu.value]:[]};
        };
        request({op:'sources',source}).then(({targets})=>{
          const id=initial.ids?.[0];
          if(id&&!targets[id])targets[id]=(initial.labels?.[id]||'Saved source')+' — Currently unavailable';
          for(const [key,name] of ordered(targets))menu.add(new Option(name,key,false,id===key));
          menu.disabled=false;
        }).catch(error=>out.textContent=error.message);
      }
      kind.onchange=draw;
      draw();
      return {node:box('rule-row',searchable(kind,'Search conditions'),params,removeButton('Remove condition',remove)),read:preview=>{
        if(!preview&&!kind.value)throw Error('Choose a condition or remove the empty row.');
        return read(preview);
      }};
    }
    function group(saved,nested=false,remove=null){
      let match=saved.match||'all';
      const policy=box('rule-match');
      policy.setAttribute('role','group');
      policy.setAttribute('aria-label',nested?'Subgroup logic':'Main group logic');
      function choose(value){
        match=value;
        for(const b of policy.children)b.setAttribute('aria-pressed',String(b.value===match));
      }
      for(const [value,title] of [['all','All (AND)'],['any','Any (OR)']]){
        const b=el('button',title,'btn');
        b.type='button';b.value=value;b.onclick=()=>{
          choose(value);
          policy.dispatchEvent(new Event('change',{bubbles:true}));
        };
        policy.append(b);
      }
      choose(match);
      const list=stack(),rows=[];
      const add=button('Add condition',()=>append({}));
      const subgroup=button('Add subgroup',()=>append({items:[{}]}));
      const controls=line(add);
      const header=line(policy);
      if(nested){
        header.prepend(el('strong','Subgroup'));
        header.append(removeButton('Remove subgroup',remove));
      }else controls.append(subgroup);
      function update(){
        policy.hidden=rows.length<2;
        header.hidden=!nested&&policy.hidden;
        add.hidden=rows.length>=(nested?2:12);
        subgroup.hidden=add.hidden||rows.some(r=>r.group);
        controls.hidden=add.hidden;
        list.hidden=!rows.length;
        if(!nested)changed?.(rows.length>0);
      }
      function append(data,editing=true){
        if(editing&&(add.hidden||data.items&&subgroup.hidden))return;
        const drop=()=>{
          rows.splice(rows.indexOf(row),1);
          row.node.remove();
          if(nested&&!rows.length)remove();
          update();
          list.dispatchEvent(new Event('change',{bubbles:true}));
        };
        const row=data.items?group(data,true,drop):leaf(data,drop);
        rows.push(row);
        list.append(row.node);
        update();
        if(editing){
          list.dispatchEvent(new Event('change',{bubbles:true}));
          reveal(row.node);
        }
      }
      for(const row of saved.items||[])append(row,false);
      update();
      const node=stack(header,list,controls);
      if(nested)node.classList.add('rule-subgroup');
      return {node,group:true,read:preview=>{
        if(!preview&&nested&&!rows.length)throw Error('Add a condition or remove the empty subgroup.');
        return {match,items:rows.map(r=>r.read(preview))};
      }};
    }
    return group(item.conditions||{});
  }
  function describeConditions(tree,state){
    const values=tree.items.map(c=>c.items?'('+describeConditions(c,state)+')':
      [state.conditions?.[c.kind]||(c.kind==='idle'?'System is idle — unavailable':'Unavailable condition'),c.deviceType&&state.deviceTypes?.[c.deviceType],
       ...Object.values(c.labels||{}),c.threshold&&c.threshold+'%',c.minutes&&c.minutes+' min',c.start&&c.start+'–'+c.end].filter(Boolean).join(' · '));
    return values.join(tree.match==='any'?' OR ':' AND ');
  }

  function conditionFields(event,item,state,request,out,changed){
    const type=select(Object.entries(state.deviceTypes||{}),item.deviceType||'any');
    const typeField=field('Device Type',type);
    const target=select([]),single=field('Source',target),multiple=stack();
    const sources=details('Select devices',multiple);
    let boxes=[],serial=0,ready=false;
    const filter=select([['any','Any Device'],['type','Device Type'],['selected','Selected Devices']],
      item.selectDevices||item.targets?.length||item.event==='wake-selected'||item.event==='wake-none-selected'?'selected':item.deviceType&&item.deviceType!=='any'?'type':'any');
    const filterField=field('Device Filter',filter);
    function describeDevices(){
      const names=boxes.filter(b=>b.checked).map(b=>b.parentElement.textContent);
      const copy=el('span','','step-copy');
      copy.append(el('strong',names.length?'Selected Devices':'Select devices'),...names.map(deviceLabel));
      sources.firstChild.replaceChildren(copy);
    }
    multiple.onchange=describeDevices;
    const selected=()=>!filterField.hidden&&filter.value==='selected';
    const filters=()=>filterField.hidden?{}:typeField.hidden?{deviceType:'any'}:{deviceType:type.value,
      legacyAudio:Boolean(item.legacyAudio&&type.value==='Audio Device'&&event.value.startsWith('device'))};
    async function refresh(){
      const id=++serial,ev=event.value;
      filterField.hidden=!(ev.startsWith('device')||ev.startsWith('wake-'));
      const specific=selected();
      typeField.hidden=filterField.hidden||filter.value==='any';
      single.hidden=!/^(game|app|display|layout|input|output)[+-]$/.test(ev);
      sources.hidden=multiple.hidden=!specific;
      boxes=[];
      describeDevices();
      target.replaceChildren(new Option(ev.startsWith('game')?'Any Game':ev.startsWith('app')?'Any Application':'Any',''));
      ready=single.hidden&&!specific;
      if(ready)return;
      target.disabled=true;
      multiple.replaceChildren(el('small','Loading devices…'));
      try{
        const data=await request({op:'targets',event:specific&&ev.startsWith('wake-')?'wake-selected':ev,...filters()});
        if(id!==serial)return;
        const same=typeField.hidden?item.event===ev:item.deviceType===type.value;
        const known={...data.targets};
        if(specific){
          const saved=new Set(same?item.targets||[]:[]);
          for(const k of saved)if(!known[k])known[k]=(item.targetNames?.[k]||'Saved device')+' — Currently unavailable';
          multiple.replaceChildren(el('strong','Source'));
          for(const [k,v] of ordered(known)){
            const label=check(data.offline?.includes(k)?v+' — Currently unavailable':v,saved.has(k));
            label.firstChild.value=k;
            boxes.push(label.firstChild);
            multiple.append(label);
          }
          describeDevices();
          if(!boxes.length)multiple.append(el('small','No matching devices. Check Devices & Wake.'));
        }else{
          const saved=same&&item.event?.slice(0,-1)===ev.slice(0,-1)?item.target:'';
          if(saved&&!known[saved])known[saved]=(item.targetName||'Saved source')+' — Currently unavailable';
          for(const [k,v] of ordered(known))target.add(new Option(v,k,false,k===saved));
          target.disabled=false;
        }
        ready=true;
      }catch(error){if(id===serial){multiple.replaceChildren();out.textContent=error.message;}}
    }
    filter.onchange=type.onchange=refresh;
    event.onchange=()=>{changed?.();return refresh();};
    event.onchange();
    return {nodes:[filterField,typeField,single,sources],values(preview=false){
      if(!preview&&!ready)throw Error('Wait for event sources or select the event again.');
      const targets=boxes.filter(b=>b.checked).map(b=>b.value);
      if(!preview&&selected()&&!targets.length)throw Error('Select at least one device for this trigger.');
      if(!preview&&!filterField.hidden&&filter.value==='type'&&type.value==='any')throw Error('Select a device type.');
      const trigger=selected()?({'wake-any':'wake-selected','wake-none':'wake-none-selected'})[event.value]:null;
      const targetName=selected()?boxes.filter(b=>b.checked).map(b=>b.parentElement.textContent).join(', ')||'Choose devices':
        single.hidden?'':target.selectedOptions[0]?.text;
      if(preview==='dirty'){
        const pending=!ready&&(typeField.hidden?item.event===event.value:item.deviceType===type.value);
        return {event:trigger||event.value,...filters(),filter:filterField.hidden?'':filter.value,
          targets:[...(pending&&selected()?item.targets||[]:targets)].sort(),
          target:single.hidden?'':pending?item.target||'':target.value};
      }
      return {event:trigger||event.value,...filters(),targets,target:single.hidden?'':target.value,...(preview?{targetName}:{})};
    }};
  }

  function retryText(step){
    if(step.retry?.mode==='off')return 'Retry off';
    if(step.retry?.mode==='custom')return step.retry.count+' retries · '+step.retry.interval+'s apart';
    return '';
  }

  function retryFields(picker,step,actions,options){
    const mount=box('retry-options');
    options.append(mount);
    picker.updateRetry=()=>{
      mount.replaceChildren();
      if(!actions.find(a=>a.id===step.id)?.retryable)return;
      const menu=select([['automatic','Automatic'],['off','Off'],['custom','Custom']],step.retry?.mode||'automatic');
      const count=input('number',step.retry?.count??3),interval=input('number',step.retry?.interval??1);
      Object.assign(count,{min:1,max:10,step:1});
      Object.assign(interval,{min:.1,max:10,step:.1});
      const custom=box('retry-custom',field('Extra retries',count),field('Interval (s)',interval));
      const update=()=>{
        custom.hidden=menu.value!=='custom';
        if(menu.value==='automatic')delete step.retry;
        else step.retry=custom.hidden?{mode:'off'}:{mode:'custom',count:Number(count.value),interval:Number(interval.value)};
        picker.refreshSummary?.();
      };
      count.oninput=interval.oninput=menu.onchange=update;
      custom.hidden=menu.value!=='custom';
      mount.append(field('Auto Retry',menu),custom);
      enhanceSelects(mount);
    };
    picker.updateRetry();
  }

  // Project only the mounted catalog and a draft snapshot. No requests or validation.
  function sequenceModel(row,state,path=[],root=row){
    const wake=WAKE_EVENTS.has(row.event);
    const cycle={wake:'After Wake',startup:'After Startup',both:'After Startup or Wake'};
    const weekdays=['Mon','Tue','Wed','Thu','Fri','Sat','Sun'];
    const join=parts=>parts.filter(Boolean).join(' · ');
    const when=row.kind==='routine'?(path.length?'Called by parent':'On demand'):
      row.kind==='schedule'?join([row.repeat,row.repeat==='once'?row.date:row.repeat==='weekly'?row.days?.map(d=>weekdays[d]).join(', '):'',
        row.time||'Choose a time',state.zone||'PC time']):
      join([wake&&cycle[row.cycle||'wake'],state.events[row.event]||row.eventLabel||({'idle+':'System idle','idle-':'System active'}[row.event]||'Event')+' — unavailable',
        row.deviceType&&state.deviceTypes?.[row.deviceType],row.targetName||Object.values(row.targetNames||{}).join(', '),row.minutes&&row.minutes+' min',row.threshold&&'Below '+row.threshold+'%',
        row.modeFilter&&row.modeFilter!=='any'&&MODE_FILTERS.find(([id])=>id===row.modeFilter)?.[1]+(wake?' at startup or before sleep':' after delays')]);
    const condition=row.conditions?.items.length?describeConditions(row.conditions,state):'';
    const fork=!!row.elseSteps?.length;
    const chain=[...path,row.id];
    function branch(title,steps){
      const actions=steps.map(s=>state.actions.find(a=>a.id===s.id));
      return {title,nodes:steps.map((step,i)=>{
        const action=actions[i];
        const child=state.items.find(r=>r.kind==='routine'&&r.id===step.id);
        const optional=step.onFailure==='continue';
        const policy=step.retry?.mode||'automatic';
        const retryable=action?.retryable||step.retry;
        const seconds=WAKE_EVENTS.has(root.event)?6:root.event==='desktop'&&action?.selector==='audio'?10:3;
        const more=[];
        if(retryable&&policy!=='off'){
          more.push(policy==='custom'?retryText(step)+' at most for temporary failures.':
            'Temporary failures may be retried for up to '+seconds+'s as resources become ready.');
          if(optional&&action?.needs?.length){
            for(let j=i+1;j<actions.length;j++){
              const next=actions[j];
              if(!next?.writes?.length||next.writes.some(w=>action.writes.includes(w)))break;
              if(next.provides.some(p=>action.needs.includes(p))){
                more.push('Retries may be deferred until step '+(j+1)+' succeeds, within the same budget.');
                break;
              }
            }
          }
        }
        if(action?.transition&&WAKE_EVENTS.has(root.event))more.push('Matching switches are shared after preparation. Conflicting requests block the switch.');
        const target=parameterLabels(step)||Object.keys(step.params||{}).map(k=>step.labels?.[k]||'Saved '+k+' · availability unknown');
        if(action?.selector&&!target.length)target.push('Choose a device');
        const node={title:(i+1)+'. '+(action?.name||child?.name||step.name||'Choose action'),
          subtitle:join([...target,!action&&'Unavailable',step.delay&&'Pre-run delay '+step.delay+'s'+(!i&&!fork&&condition?' before IF':''),
            optional?'Continue on failure':'Required',retryable&&'Auto Retry · '+({automatic:'Automatic',custom:'Custom',off:'Off'})[policy]]),
          more};
        if(child){
          if(chain.includes(child.id)||chain.length>1)more.push('Circular or unsupported routine reference. Execution blocked.');
          else node.child=sequenceModel(child,state,chain,root);
        }else if(action?.group==='Routines'||step.id?.startsWith('routine-')||/^[a-f0-9]{32}$/.test(step.id))more.push('Routine or saved app unavailable. Check the reference.');
        return node;
      })};
    }
    return {name:row.name||'Unsaved sequence',when,condition,delay:row.executionDelay,
      info:join([row.enabled===false&&'Disabled',row.blocked,wake&&'Positive matches can start early. Absence needs the full observation window.',
        condition&&!fork&&row.steps[0]?.delay&&'First step delay precedes IF']),
      branches:[branch('THEN',row.steps),...(fork?[branch('ELSE',row.elseSteps)]:[])],nested:!!path.length};
  }

  function flowDiagram(model){
    const node=(title,text)=>box('flow-node',el('strong',title),el('span',text));
    const flow=box('sequence-flow',node('WHEN',model.when));
    if(model.info)flow.firstChild.append(el('small',model.info));
    if(model.delay)flow.append(node('Execution Delay',model.delay+'s'));
    if(model.condition){
      const gate=node('IF',model.condition);
      gate.append(el('small',model.branches.length>1?'True → THEN · False → ELSE · Any unknown → skip':
        'True → THEN · False → '+(model.nested?'return to parent':'skip')+' · Indeterminate → stop'));
      flow.append(gate);
    }
    const branches=box('flow-branches');
    for(const branch of model.branches){
      const lane=box('flow-lane',el('strong',branch.title));
      for(const step of branch.nodes){
        const card=node(step.title,step.subtitle);
        if(step.more.length){
          const execDetails=details('Execution details',...step.more.map(t=>el('p',t)));
          execDetails.classList.add('step-detail');
          card.append(execDetails);
        }
        if(step.child)card.append(details('Routine · '+step.child.name,flowDiagram(step.child)));
        lane.append(card);
      }
      if(!branch.nodes.length)lane.append(node('No steps','Choose an action in the editor.'));
      branches.append(lane);
    }
    if(model.branches.length>1)branches.classList.add('flow-fork');
    flow.append(branches,node(model.nested?'RETURN':'END','Required failure stops the sequence. Optional execution errors are recorded and the sequence continues. Safety checks always apply.'));
    return flow;
  }

  function previewButton(read,state){
    const control=button('',()=>{
      const model=sequenceModel(read(),state);
      const dialog=el('dialog','','sequence-preview');
      dialog.setAttribute('aria-label','Sequence Preview');
      const body=box('flow-scroll',el('h4',model.name),flowDiagram(model));
      body.tabIndex=0;
      dialog.append(box('flow-header',el('h3','Sequence Preview'),compact('Close',()=>dialog.close(),symbol('close'))),body);
      const syncHeight=()=>{
        const vh=Math.round(window.visualViewport?.height||window.innerHeight);
        if(vh>0)dialog.style.setProperty('--preview-vh',vh+'px');
      };
      const vp=window.visualViewport;
      dialog.onclose=()=>{
        window.removeEventListener('resize',syncHeight);
        vp?.removeEventListener('resize',syncHeight);
        vp?.removeEventListener('scroll',syncHeight);
        dialog.remove();
      };
      document.body.append(dialog);
      syncHeight();
      window.addEventListener('resize',syncHeight);
      vp?.addEventListener('resize',syncHeight);
      vp?.addEventListener('scroll',syncHeight);
      showDialog(dialog);
      body.scrollTop=0;
      requestAnimationFrame(()=>{syncHeight();body.scrollTop=0;});
    });
    control.title='Preview';
    control.setAttribute('aria-label','Preview');
    control.classList.add('flow-preview-button');
    control.append(symbol('preview'));
    return control;
  }

  function sequenceEditor({root,page,kind,state,request,send,load,out,item,afterWake=false}){
      root.dataset.editing='true';
      delete root.dataset.dirty;
      const name=input('text',item.name);
      name.maxLength=64;
      const enabled=check('Enabled',item.enabled??true);
      enabled.firstChild.setAttribute('role','switch');
      const steps=structuredClone(item.steps||[{id:'',delay:0}]);
      const powerNotice=el('small',downloadWarning);
      const sequence=stack(),alternative=stack(),otherwise=structuredClone(item.elseSteps||[]);
      let hasIf=false,elseSection,addElse;
      const syncElse=()=>{
        if(!elseSection)return;
        addElse.hidden=!hasIf||!!otherwise.length;
        elseSection.hidden=!hasIf||!otherwise.length;
      };
      let available,baseline=null;
      page.refreshChoices=()=>draw();
      const draw=()=>{
        available=state.actions.filter(a=>a.automatable!==false&&(kind!=='routine'||a.group!=='Routines') &&
          (kind!=='profile'||event.value!=='stream+'||a.safeAudio));
        powerNotice.hidden=kind!=='profile'||event.value!=='allFinished+'||
          !steps.some(s=>available.some(a=>a.id===s.id&&a.parameter==='timer'));
        drawBranch(steps,sequence);
        if(kind==='profile')drawBranch(otherwise,alternative);
        syncElse();
        enhanceSelects(sequence);
        enhanceSelects(alternative);
        if(baseline!==null)syncDirty();
      };
      function drawBranch(steps,sequence){
        const open=steps.filter(step=>step.expanded);
        sequence.replaceChildren(...steps.map((step,i)=>{
          const picker=stepPicker(available,step,request,kind==='routine'?'Step '+(i+1):'Action');
          const part=stack(picker.wrap);
          if(kind==='profile'&&event.value==='stream+')part.append(el('small','Only built-in audio actions can run during capture.'));
          if(step.id&&!picker.value())part.append(el('small','Unavailable. Choose another action.'));
          {
            const delay=input('number',step.delay);
            delay.min=0;delay.max=60;
            delay.oninput=()=>{step.delay=Number(delay.value);picker.refreshSummary();};
            const policy=select([['required','Required'],['continue','Continue on failure']],step.onFailure||'required');
            policy.onchange=()=>{step.onFailure=policy.value;picker.refreshSummary();};
            const options=box('step-options',field('Failure policy',policy));
            retryFields(picker,step,available,options);
            options.append(field('Pre-run delay (s)',delay));
            const move=delta=>{
              const b=button(delta===1?'↓':'↑',()=>{[steps[i],steps[i+delta]]=[steps[i+delta],step];draw();});
              b.disabled=!steps[i+delta];b.setAttribute('aria-label','Move step '+(i+1)+(delta===1?' down':' up'));return b;
            };
            part.classList.add('tool-entry');
            options.append(box('tool-line routine-order',move(-1),move(1),
              compact('Remove step',()=>{steps.splice(i,1);draw();},symbol('trash'))));
            part.append(options);
          }
          const summary=()=>{
            const copy=el('span','','step-copy');
            copy.append(el('strong',(i+1)+'. '+(available.find(a=>a.id===step.id)?.name||step.name||'Select action')));
            const targets=parameterLabels(step)||Object.keys(step.params||{}).map(key=>picker.parameters.querySelector('select[data-parameter="'+CSS.escape(key)+'"]')?.selectedOptions[0]?.textContent||step.labels?.[key]||'Saved device');
            copy.append(...targets.map(deviceLabel));
            const policy=[step.delay?'Pre-run delay '+step.delay+'s':'',step.onFailure==='continue'?'Continue on failure':'',retryText(step)].filter(Boolean).join(' · ');
            if(policy)copy.append(el('small',policy));
            return copy;
          };
          const row=details('',part);
          row.classList.add('step-detail');
          row.open=!step.id||open.includes(step);
          picker.refreshSummary=()=>row.firstChild.replaceChildren(summary());
          picker.refreshSummary();
          row.ontoggle=()=>{step.expanded=row.open;picker.refreshSummary();};
          return row;
        }));
      };
      const isNew=!item.id;
      const showEnabled=isNew||kind==='routine';
      page.replaceChildren(el('h3',(item.id?'Edit ':'New ')+({routine:'routine',schedule:'scheduled action',profile:'automation'})[kind]),field('Name',name));
      if(kind==='profile'){
        page.classList.add('rule-editor');
        const idNodes=[page.lastChild];
        if(showEnabled)idNodes.push(enabled);
        page.append(box('rule-identity',...idNodes));
      }else if(kind==='schedule'){
        page.classList.add('rule-editor');
        const idNodes=[page.lastChild];
        if(showEnabled)idNodes.push(enabled);
        page.append(box('rule-identity',...idNodes));
      }
      reveal(page);
      const repeat=select([['once','Once'],['daily','Daily'],['weekly','Weekly']],item.repeat);
      const date=input('date',item.date||state.today||new Date().toLocaleDateString('sv-SE'));
      date.onchange=()=>date.blur();
      const clock=input(matchMedia('(pointer:coarse)').matches?'time':'text',item.time);
      clock.placeholder='HH:MM';
      clock.maxLength=5;
      clock.inputMode='numeric';
      const normalizeTime=()=>{
        const match=/^(\d{1,2}):?(\d{2})$/.exec(clock.value.trim());
        if(match)clock.value=match[1].padStart(2,'0')+':'+match[2];
      };
      clock.onblur=normalizeTime;
      const days=checks(['Mon','Tue','Wed','Thu','Fri','Sat','Sun'],(item.days||[]).map(String));
      if(kind==='schedule'){
        const day=field('Date',date);
        repeat.onchange=()=>{day.hidden=repeat.value!=='once';days.hidden=repeat.value!=='weekly';};
        repeat.onchange();
        const zone=el('small','PC time · '+state.zone);
        const schedFields=box('rule-fields',field('Repeat',repeat),day,field('Time',clock));
        const schedSection=el('div','','rule-section');
        const schedHead=el('strong','Schedule','rule-heading');
        schedHead.prepend(symbol('timer'));
        schedSection.append(schedHead,schedFields,days,zone);
        page.append(schedSection);
      }
      const cycles={startup:'After Startup',wake:'After Wake',both:'After Startup or Wake'};
      const wake=WAKE_EVENTS.has(item.event);
      const hasWake=Object.keys(state.events).some(id=>WAKE_EVENTS.has(id));
      const current=wake?item.cycle||'wake':item.event||(afterWake?'wake':'');
      const when=ruleMenu({...(afterWake?{}:state.events),...(hasWake?cycles:{})},current);
      const detection=select([['wake','Always'],['wake-any','Device Present'],['wake-none','Device Not Present']],
        ({'wake-selected':'wake-any','wake-none-selected':'wake-none'})[item.event]||item.event);
      const detectionField=field('Detection',detection);
      const event={get value(){return cycles[when.value]?detection.value:when.value;}};
      let conditions,parameters;
      const eventParams=box('rule-params');
      const predicates=conditionEditor(state,item,request,out,present=>{hasIf=present;syncElse();});
      const modeFilter=select(MODE_FILTERS,item.modeFilter||'any');
      const execDelay=select(DELAY_CHOICES.map(([v,l])=>[String(v),l]),String(item.executionDelay||0));
      const advanced=details('Advanced Options',box('rule-fields',field('Execution Delay',execDelay)));
      if(modeFilter.value!=='any'){
        const legacy=line(el('small','Legacy mode restriction · '+modeFilter.selectedOptions[0].text+
          (wake?' at startup or before sleep':' after delays')),button('Remove restriction',()=>{
            modeFilter.value='any';legacy.remove();syncDirty();
          }));
        advanced.append(legacy);
      }
      execDelay.onchange=()=>advanced.firstChild.textContent='Advanced Options'+(Number(execDelay.value)?' · '+execDelay.value+'s delay':'');
      execDelay.onchange();
      function section(title,icon,...children){
        const heading=el('strong',title,'rule-heading');
        heading.prepend(symbol(icon));
        return box('rule-section',heading,...children);
      }
      if(kind==='profile'){
        conditions=conditionFields(event,item,state,request,out,()=>{
          draw();
          parameters=parameterFields(event.value==='controllerBattery+'?'controller':event.value.slice(0,-1),item);
          eventParams.replaceChildren(...parameters.controls);
        });
        when.setAttribute('aria-label','When');
        const whenCombo=searchable(when,'Search events');
        page.append(section('When','timer',box('rule-fields',whenCombo,...conditions.nodes,eventParams)));
        if(cycles[when.value])whenCombo.after(detectionField);
        when.onchange=()=>{
          if(cycles[when.value])whenCombo.after(detectionField);
          else detectionField.remove();
          return event.onchange();
        };
        detection.onchange=()=>event.onchange();
      }
      function addAction(branch,host){
        if(branch.length>=16)throw Error('Each branch supports up to 16 actions.');
        branch.push({id:'',delay:0});
        draw();
        reveal(host.lastElementChild);
      }
      const addStep=line(button('Add step',()=>addAction(steps,sequence)));
      if(kind==='profile'){
        addElse=button('Add Else',()=>addAction(otherwise,alternative));
        addStep.append(addElse);
        elseSection=section('Else','actions',alternative,line(button('Add step',()=>addAction(otherwise,alternative)),
          button('Remove Else',async()=>{
            if(otherwise.some(step=>step.id)&&!await bcmCompanion.ask('Remove all Else actions?'))return;
            otherwise.length=0;draw();
          })));
        page.append(section('If (optional)','automation',predicates.node),
          section('Then','actions',powerNotice,sequence,addStep),elseSection,advanced);
      }else if(kind==='schedule'){
        page.append(section('If (optional)','automation',predicates.node),
          section('Then','actions',sequence,addStep));
      }else{
        page.append(el('strong','Conditions (optional)'),predicates.node,el('strong','Then'),sequence,addStep);
        if(showEnabled)page.append(enabled);
      }
      draw();
      function draft(preview=false){
        function snapshot(branch,host){
          return branch.map((step,i)=>{
            if(!preview||preview==='dirty')return savedStep(step);
            const labels={...step.labels};
            for(const menu of host.children[i].querySelectorAll('select[data-parameter]')){
              if(menu.value)labels[menu.dataset.parameter]=menu.selectedOptions[0].text;
            }
            return {...step,labels};
          });
        }
        const data={op:'save',id:item.id,kind,name:name.value,steps:snapshot(steps,sequence),stamp:item.stamp,confirm:true};
        if(showEnabled)data.enabled=enabled.firstChild.checked;
        if(kind==='routine')data.register=showEnabled?enabled.firstChild.checked:Boolean(item.enabled);
        if(hasIf&&otherwise.length)data.elseSteps=snapshot(otherwise,alternative);
        if(kind==='schedule')Object.assign(data,{repeat:repeat.value,date:date.value,time:clock.value,days:days.values().map(Number)});
        if(kind==='profile'){
          Object.assign(data,conditions.values(preview),parameters.read());
          if(cycles[when.value])data.cycle=when.value;
          else if(preview===true)data.eventLabel=when.selectedOptions[0]?.text;
          Object.assign(data,{modeFilter:modeFilter.value,executionDelay:Number(execDelay.value)||0});
        }
        const tree=predicates.read(preview);
        if(tree.items.length)data.conditions=tree;
        return data;
      }
      const submit=async(checkOnly=false)=>{
        const all=[...steps,...(hasIf?otherwise:[])];
        if(!name.value.trim()||!steps.length||all.some(s=>s.savedAlias?.id!==s.id&&!available.some(a=>a.id===s.id)))throw Error('Enter a name and select each action.');
        for(const step of all){
          const type=(step.savedAlias||available.find(a=>a.id===step.id)).parameter;
          const valid=(n,min,max)=>Number.isInteger(n)&&n>=min&&n<=max;
          if(type==='timer'&&!valid(step.params?.minutes,1,1440))throw Error('Choose 1 to 1440 whole minutes.');
          if(['volume','micVolume'].includes(type)&&!valid(step.params?.percent,0,100))throw Error('Choose a whole percentage from 0 to 100.');
        }
        if(otherwise.length&&!hasIf){
          if(checkOnly)throw Error('Restore a condition or save without Else.');
          if(!await bcmCompanion.ask('Save without conditions and remove all Else actions?'))return;
        }
        if(!checkOnly&&all.some(s=>(s.savedAlias||available.find(a=>a.id===s.id)).risk)&&!await bcmCompanion.ask('Allow disruptive or custom actions to run without another prompt?'))return;
        if(kind==='schedule'){
          normalizeTime();
          if(!/^(?:[01]\d|2[0-3]):[0-5]\d$/.test(clock.value))throw Error('Enter PC time as HH:MM.');
          if(repeat.value==='once'&&!date.value)throw Error('Choose a date for a one-time action.');
        }
        const data=draft();
        if(checkOnly){
          const checked=await request({...data,op:'validate'});
          result(out,checked.message);
          return;
        }
        return send(data);
      };
      const syncDirty=()=>syncDirtyFlag(root,baseline,draft('dirty'));
      page.oninput=page.onchange=event=>{
        if(event.target?.matches?.('input[type="search"],[data-selector-search]'))return;
        syncDirty();
      };
      page.append(line(button(kind==='routine'?'Save as action':'Save',()=>submit(),true),
        previewButton(()=>draft(true),state),button('Check sequence',()=>submit(true)),
        button('Cancel',async()=>{
          syncDirty();
          if(root.dataset.dirty&&!await bcmCompanion.ask('Discard unsaved changes?'))return;
          delete root.dataset.dirty;
          delete root.dataset.editing;
          return load();
        })));
      enhanceSelects(page);
      baseline=canonicalSnapshot(draft('dirty'));
    }
  const downloadWarning='After all downloads succeed, the Power Timer runs even if Steam disconnects. A detected new download cancels this timer. Offline downloads may go undetected.';
  function presets(state){
    const list=[],actions=state.actions.filter(a=>a.automatable!==false);
    const game=actions.find(a=>a.transition==='game');
    const audio=actions.find(a=>a.selector==='audio');
    const controller={deviceType:'Controller',selectDevices:true};
    const headphones={deviceType:'Audio Device',selectDevices:true};
    let category='Gaming';
    function add(name,icon,description,event,conditions,steps,options={},reason=''){
      const unavailable=reason||(!state.events[event]||conditions.some(k=>!state.conditions?.[k])||
        steps.some(step=>!step)||options.deviceType&&!state.deviceTypes?.[options.deviceType]?
        'Unavailable with current permissions or components.':'');
      list.push({name,icon,category,description,event,unavailable,...options,
        conditions:{match:'all',items:conditions.map(kind=>({kind}))},
        steps:steps.map(action=>({id:action?.id||'',name:action?.hint,expanded:!!action?.selector,delay:0}))});
    }
    add('Switch to Game Mode','controllers','Start Game Mode when a selected controller is present at startup or wake.',
      'wake-any',['desktop'],[game],{...controller,cycle:'both'});
    add('Switch to Game Mode when Locked','controllers','Switch when a selected controller connects while Desktop is locked.',
      'device+',['desktop','locked'],[game],controller);
    add('Living Room Gaming','select-display','Choose a controller, Game Mode display and audio output. Switch sessions last.',
      'device+',['desktop'],[actions.find(a=>a.selector==='gameDisplay'),audio,game],controller);
    add('Pause Steam Downloads when a Game Starts','steam-library','Pause the Steam queue when a game starts.',
      'game+',[],[actions.find(a=>a.name==='Pause All Steam Downloads'&&a.id.startsWith('steam-'))]);
    category='Display & Audio';
    add('Restore Desktop Setup','displays','Apply a saved display profile and output on entering Desktop Mode.',
      'desktop',[],[{hint:'Choose a display profile'},audio],{},
      actions.some(a=>a.profileApply)?'':'Save a Standard display profile first.');
    add('Automatic Headphones Audio','audio','Choose headphones and their playback output to use on connection.',
      'device+',[],[audio],headphones);
    add('Restore Speaker Audio','select-audio','Switch to the chosen output when selected headphones disconnect.',
      'device-',[],[audio],headphones);
    category='Power';
    add('Power Off After Downloads','timer',downloadWarning,
      'allFinished+',[],[actions.find(a=>a.parameter==='timer')]);
    list.at(-1).steps[0].params={minutes:5,action:'shutdown'};
    category='Desktop & Privacy';
    add('Lock Desktop on Startup or Wake','system','Lock an unlocked Desktop session at startup or wake.',
      'wake',['desktop','unlocked'],[actions.find(a=>a.name==='Screen Lock'&&a.id.startsWith('system-'))],{cycle:'both'});
    add('Launch Apps on Startup','launcher','Choose saved apps to open at Desktop startup. Add one step per app.',
      'wake',['desktop'],[{hint:'Choose a saved app'}],{cycle:'startup'},
      actions.some(a=>a.appKind==='App')?'':'Save an app in App Launcher first.');
    add('Mute Microphone when Screen Locks','audio','Mute the microphone when the screen locks.',
      'locked+',[],[actions.find(a=>a.name==='Mute Microphone'&&a.safeAudio)]);
    return list;
  }
  function presetDialog(choices,edit){
    const dialog=el('dialog','','card preset-dialog');
    dialog.setAttribute('aria-label','Automation Presets');
    const rows=box('preset-list');
    dialog.append(line(el('h3','Automation Presets'),compact('Close',()=>dialog.close(),symbol('close'))),rows);
    let category,selected;
    for(const preset of choices){
      if(category!==preset.category)rows.append(el('h4',category=preset.category));
      const choice=button('',()=>{selected=preset;dialog.close();});
      choice.disabled=!!preset.unavailable;
      choice.append(symbol(preset.icon),box('automation-entry-copy',el('strong',preset.name),
        el('small',[preset.description,preset.unavailable].filter(Boolean).join(' '))));
      rows.append(choice);
    }
    dialog.onclose=()=>{
      dialog.remove();
      if(selected){
        edit(selected);
        const title=document.querySelector('[data-editing] .rule-editor h3');
        if(title){title.tabIndex=-1;title.focus({preventScroll:true});}
      }
    };
    document.body.append(dialog);showDialog(dialog);
  }
  function runStatus(text,cls=''){
    const label=el('small',text,cls);
    if(/^(Failed|Error|Blocked)/i.test(text))label.dataset.tone='error';
    else if(/^(Skipped|Stopped|Partial|Completed with errors)/i.test(text))label.dataset.tone='warning';
    else if(/^(Completed|Enabled|Running)/i.test(text))label.dataset.tone='success';
    return label;
  }
  async function actions(root,request,initial='launch',manager=false,quick=false,wakeOptions=null){
    let filterMode=wakeOptions?'wake':'all';
    const out=el('output');
    out.setAttribute('role','status');
    const page=stack();
    let state,kind=initial,serial=0,painted=0;
    const refreshBtn=compact('Refresh',async()=>{if(!root.dataset.dirty||await bcmCompanion.ask('Discard this unsaved editor?'))return load();},symbol('sync'));
    const tabBar=box('subtabs automation-subtabs');
    tabBar.setAttribute('role','tablist');
    tabBar.setAttribute('aria-label','Apps and automation sections');
    const tabButtons=Object.entries(names).map(([key,label])=>{
      const btn=el('button',label);
      btn.type='button';
      btn.dataset.automationTab=key;
      btn.setAttribute('role','tab');
      btn.onclick=async()=>{
        if(key===kind)return;
        if(root.dataset.dirty&&!await bcmCompanion.ask('Discard this unsaved editor?'))return;
        kind=key;
        syncTabs();
        load();
      };
      return btn;
    });
    const syncTabs=()=>{
      for(const btn of tabButtons){
        const active=btn.dataset.automationTab===kind;
        btn.setAttribute('aria-selected',String(active));
        btn.tabIndex=active?0:-1;
        if(active)sectionChanged(tabBar);
      }
    };
    tabBar.append(...tabButtons);
    tabBar.addEventListener('keydown',event=>{
      if(!['ArrowLeft','ArrowRight','Home','End'].includes(event.key))return;
      const idx=tabButtons.indexOf(document.activeElement);
      if(idx<0)return;
      event.preventDefault();
      const next=event.key==='Home'?0:event.key==='End'?tabButtons.length-1:
        (idx+(event.key==='ArrowRight'?1:-1)+tabButtons.length)%tabButtons.length;
      tabButtons[next].click();
      tabButtons[next].focus();
    });
    syncTabs();
    root.classList.add('tool-host');
    root.replaceChildren(stack(box('tool-line automation-toolbar',tabBar),page,out));
    const launcherPrefs={search:'',filter:''};
    const states=new Map();
    function appSymbol(kind,app){
      const symbol=el('span','','app-symbol');
      const fallback=bcmCompanion.symbol(kind==='Game'?'controllers':'application');
      symbol.append(fallback);
      if(/^data:image\/(png|jpeg);base64,/.test(app?.icon||'')){
        // Remote permits blob images. Manager permits data images.
        const image=manager?new Image(24,24):gameImage(app.icon,24);
        image.alt='';
        image.height=24;
        image.addEventListener('load',()=>symbol.replaceChildren(image),{once:true});
        if(manager)image.src=app.icon;
      }
      symbol.title=kind==='Game'?'Game':'Application';
      return symbol;
    }
    root.refreshCatalog=async()=>{
      if(!root.isConnected||!page.isConnected||!root.getClientRects().length)return;
      if(!root.dataset.editing)return load('',Boolean(state));
      const current=++serial;
      const fresh=await request({op:'list'}).catch(()=>null);
      if(fresh&&current===serial&&root.dataset.editing){
        state.actions=fresh.actions;
        state.items=fresh.items;
        page.refreshChoices?.();
      }
    };
    if(quick||wakeOptions)tabBar.remove();
    async function load(message='',background=false){
      const id=++serial;
      syncTabs();
      root.dataset.editing='';
      delete root.dataset.dirty;
      page.oninput=page.onchange=page.refreshChoices=null;
      page.classList.remove('rule-editor');

      const openKeys=()=>new Set([...page.querySelectorAll('details[open][data-key]')].map(d=>d.dataset.key));
      const savedOpen=background?null:openKeys();
      if(!background)page.replaceChildren(el('p','Loading…'));
      try{
        const [catalog,apps]=await Promise.all([request({op:'list'}),kind==='launch'?request({op:'apps'}):null]);
        if(id!==serial||root.dataset.editing)return;
        if(background&&kind!=='launch'&&catalog.catalogVersion&&state?.catalogVersion===catalog.catalogVersion&&
          JSON.stringify(state.items)===JSON.stringify(catalog.items)&&JSON.stringify(state.actions)===JSON.stringify(catalog.actions))return;
        const open=savedOpen||openKeys();
        const previous=page.querySelector('.automation-list:not([hidden])')?.scrollTop||0;
        const focused=page.querySelector('input[type=search]:focus');
        painted=id;
        state=catalog;
        states.clear();
        const list=box('automation-list');
        page.replaceChildren(list);
        out.textContent='';
        if(message)result(out,message);
        if(catalog.pendingCount)page.prepend(line(el('small',catalog.pendingError||catalog.pendingCount+' pending sync'),
          button('Discard local edits',async()=>{
            if(await bcmCompanion.ask('Discard all pending automation, routine and schedule edits for this PC?'))
              return send({op:'discardDrafts'});
          })));
        const entries=state.items.filter(item=>(!quick||kind==='launch'||item.enabled)&&item.kind===kind&&
          (kind!=='profile'||filterMode==='all'||WAKE_EVENTS.has(item.event)===(filterMode==='wake')));
        if(kind==='profile'&&!wakeOptions){
          const filter=select([['all','All'],['system','System & Devices'],['wake','Startup & Wake']],filterMode);
          filter.onchange=()=>{filterMode=filter.value;load();};
          const filterField=field('Filter',filter);
          filterField.classList.add('automation-filter');
          page.prepend(filterField);
        }
        if(wakeOptions){
          const preset=presets(state).find(p=>!p.unavailable&&p.event==='wake-any');
          const tools=box('tool-line wake-toolbar');
          tools.append(button('Add automation',()=>edit(),true));
          if(preset)tools.append(button('Game Mode Switch',()=>edit(preset)));
          if(wakeOptions.onManageAll){
            const manage=button('Manage All Automations',wakeOptions.onManageAll);
            manage.id='wakeOpenAutomations';
            manage.dataset.goto='automation';
            tools.append(manage);
          }
          tools.append(refreshBtn);
          page.prepend(tools);
          const topToolbar=root.querySelector('.automation-toolbar');
          if(topToolbar&&!topToolbar.children.length)topToolbar.remove();
        }
        if(kind==='launch'){
          list.classList.add('saved-app-results');
          entries.sort(byName);
          launcher(apps.apps.sort(byName),entries,list,id);
          if(!quick&&!wakeOptions)page.querySelector('.launcher-fields')?.append(refreshBtn);
        }else{
          if(!wakeOptions){
            const opBar=line(button('Add '+({routine:'routine',profile:'automation',schedule:'schedule'})[kind],()=>edit(),true));
            page.prepend(opBar,el('small',kind==='schedule'?'PC time · '+catalog.zone+' · Missed runs are skipped.':
              kind==='profile'?'Runs on system, device, startup or wake events.':'Runs steps in order.'));
          }else page.children[0].after(el('small','Runs on system, device, startup or wake events.'));
        }
        if(kind==='profile'&&!wakeOptions){
          const choices=presets(state);
          page.firstChild.append(button('Presets',()=>presetDialog(choices,edit)));
        }
        if(kind!=='launch'&&!wakeOptions){
          page.firstChild.append(refreshBtn);
        }
        if(!entries.length&&kind!=='launch')list.append(el('small','No entries yet.'));
        for(const item of entries){
          const catalogVersion=state.catalogVersion;
          const op=(op,extra={})=>send({op,id:item.id,stamp:item.stamp,copies:item.copies,catalogVersion,...extra});
          const controls=box('automation-controls');
          const app=apps?.apps.find(a=>a.id===item.app||a.legacyIds?.includes(item.app));
          if(!item.blocked&&['routine','launch'].includes(kind)&&item.enabled){
            if(kind==='launch')controls.append(launchButton(app,item,id));
            else controls.append(button('Run',async()=>{if(!item.risk||await bcmCompanion.ask('Run this disruptive action now?'))return op('run',{confirm:true});},true));
            if(kind==='routine')controls.append(button('Stop',()=>op('cancel')));
          }
          if(!quick&&kind!=='launch')controls.append(previewButton(()=>item,state));
          if(item.local&&kind!=='launch'){
            controls.append(compact('Edit '+item.name,()=>edit(item),symbol('edit')));
            if(kind==='routine')controls.append(button('Duplicate',()=>edit({...item,id:undefined,name:item.name+' copy'})));
          }
          if(!quick&&!item.blocked&&(item.local||manager)&&item.enabled&&!item.registered&&['routine','launch'].includes(kind))
            controls.append(kind==='launch'?compact('Save as action',()=>op('register'),symbol('star')):button('Save as action',()=>op('register')));
          const rowToggle=(!quick&&kind!=='launch')?activation(item,op):null;
          if(quick&&kind==='launch'){
            const unstar=compact('Remove '+item.name+' from saved apps',()=>removeSaved(item,()=>op('remove')),symbol('star-filled'));
            unstar.classList.add('bcm-star-btn','is-saved');
            unstar.setAttribute('aria-pressed','true');
            controls.append(unstar);
          }
          if(!quick&&kind==='launch')controls.append(compact('Rename',async()=>{
            const name=await bcmCompanion.ask('Saved application name',item.name);
            if(name&&name!==item.name)return op('rename',{name});
          },symbol('edit')));
          if(!quick)controls.append(compact('Delete '+item.name,async()=>{
            const kindLabel=({routine:'Routine',profile:'Automation',schedule:'Schedule',launch:'Saved App'})[kind]||'Entry';
            const displayName=(item.copies>1?'all '+item.copies+' saved copies of ':'')+item.name;
            const detail=(kind==='launch'?'The app will stay installed.':'')+(['routine','launch'].includes(kind)?' Its generated actions and shortcut assignments will be removed. Dependent automation will be paused.':'');
            if(await bcmCompanion.confirmDelete({type:kindLabel,name:displayName,detail:detail.trim()}))return op('remove');
          },symbol('trash')));
          const block=box('automation-entry-copy',el('strong',item.name));
          if(item.event==='allFinished+'&&item.steps.some(s=>state.actions.some(a=>a.id===s.id&&a.parameter==='timer')))
            block.append(el('small',downloadWarning));
          const count=item.steps.length+(item.elseSteps?.length||0);
          const detail=details('Automation details · '+count+(count===1?' action':' actions'));
          function disclosure(node,key){
            node.dataset.key=item.id+'-'+key;
            node.open=open.has(node.dataset.key);
            node.classList.add('run-disclosure',key);
            block.append(node);
          }
          if(kind==='launch'&&!item.enabled){
            block.append(el('small','Disabled in saved configuration'));
            if(!quick&&!item.blocked)controls.prepend(activation(item,op));
          }
          if(item.pending)block.append(el('small','Pending sync'));
          if(item.blocked)block.append(runStatus('Blocked · '+item.blocked));
          if(item.unavailable)block.append(el('small','Unavailable action — edit the sequence.'));
          if(kind==='profile'){
            const triggerText=(WAKE_EVENTS.has(item.event)?({startup:'After Startup',wake:'After Wake',both:'After Startup or Wake'}[item.cycle||'wake']+' · '):'')+(state.events[item.event]||({'idle+':'System Idle','idle-':'System Active'}[item.event]||'Unavailable event')+' — Currently unavailable');
            const targetText=item.targetName?' · '+item.targetName:(/^(app|game|layout|display|device)[+-]$/.test(item.event)?' · Any':'');
            const extras=item.deviceType?[state.deviceTypes[item.deviceType]]:[];
            if(item.modeFilter&&item.modeFilter!=='any')extras.push(item.modeFilter==='game'?'Game Mode only':'Desktop Mode only');
            if(item.executionDelay>0)extras.push(item.executionDelay+'s delay');
            if(item.threshold)extras.push('Below '+item.threshold+'%');
            if(item.minutes)extras.push(item.minutes+' min');
            block.append(el('small',triggerText));
            detail.append(el('small',triggerText+targetText+(extras.length?' · '+extras.join(' · '):'')));
          }
          if(kind==='schedule')detail.append(el('small',[item.repeat,item.date,item.time,item.days?.join(', ')].filter(Boolean).join(' · ')));
          if(item.conditions)detail.append(el('small','If '+describeConditions(item.conditions,state)));
          for(const [branch,steps] of [['Then',item.steps],['Else',item.elseSteps||[]]]){
           if(item.elseSteps?.length)detail.append(el('strong',branch));
           for(const [index,step] of steps.entries()){
            const labels=parameterLabels(step)||Object.values(step.labels||{});
            const missing=!state.actions.some(a=>a.id===step.id&&a.automatable!==false);
            const stepText=el('small');
            const paint=names=>stepText.textContent=[(index+1)+'. '+step.name,...names,'Pre-run delay '+step.delay+'s',step.onFailure==='continue'?'Continue on failure':'Required',retryText(step),missing?'Unavailable — edit this step':''].filter(Boolean).join(' · ');
            paint(labels);
            detail.append(stepText);
            if(step.params&&!parameterLabels(step)&&!missing)detail.addEventListener('toggle',async()=>{
              if(!detail.open)return;
              const live=await request({op:'devices',action:step.id}).catch(()=>({}));
              paint(Object.entries(step.params).map(([field,id])=>{
                const match=live[field]?.find(r=>r.available&&(r.id===id||r.aliases?.includes(id)));
                return match?.label||(step.labels?.[field]||'Saved device')+' — Currently unavailable';
              }));
            });
           }
          }
          if(kind!=='launch'){
            disclosure(detail,'steps');
            detail.firstChild.addEventListener('click',()=>{if(!detail.open)reveal(detail);});
          }
          if(!item.blocked&&item.enabled&&item.nextText)block.append(el('small','Next · '+item.nextText));
          if(kind==='launch')block.append(appState(app));
          if(!quick&&item.trace?.length&&!(kind==='launch'&&item.trace.join(' ')==='launch'))(kind==='launch'?block:detail).append(el('small',item.trace.join(' → ')));
          if(kind!=='launch'&&item.last)block.append(runStatus(item.result,'latest-run'));
          if(!quick&&kind!=='launch'&&item.history?.length)disclosure(details('Recent runs',...item.history.map(entry=>{
            const record=el('small');
            const meta=[entry.at,...(entry.trace||[]),...(entry.timings||[]),entry.durationMs!=null?entry.durationMs+' ms total':''].filter(Boolean);
            record.append(runStatus(entry.result),meta.length?' · '+meta.join(' · '):'');
            return record;
          })),'runs');
          let row;
          if(kind==='launch'){
            row=box('automation-entry',block,controls);
            row.prepend(appSymbol(app?.kind||item.appKind||'App',app));
          }else{
            const headMain=box('sequence-row-title',block.firstChild);
            const subNodes=[...block.children].filter(n=>!n.classList.contains('run-disclosure')&&!n.classList.contains('latest-run'));
            headMain.append(...subNodes);
            const head=box('sequence-row-head',...(rowToggle?[rowToggle]:[]),headMain,controls);
            const body=box('sequence-row-body',...block.children);
            row=box('automation-entry sequence-row',head,body);
          }
          row.dataset.name=item.name.toLowerCase();
          row.dataset.kind=app?.kind||item.appKind||'App';
          list.append(row);
        }
        if(kind==='launch')page.querySelector('input[type=search]').oninput();
        if(background){
          const visible=page.querySelector('.automation-list:not([hidden])');
          if(visible)visible.scrollTop=previous;
          if(focused&&document.activeElement===document.body)page.querySelector('input[type=search]')?.focus({preventScroll:true});
        }
      }catch(error){if(!background&&id===serial)page.replaceChildren(el('p',error.message));}
    }
    async function send(data){
      const result=await request(data);
      wakeOptions?.onChanged?.();
      await load(result.message);
    }
    function appState(app){
      const label=el('small',states.get(app?.id)||
        (app?.running?'Running':!app?'Unavailable':''));
      label.dataset.appState=app?.id||'';
      label.setAttribute('role','status');
      if(app?.desktopOnly)label.append((label.textContent?' · ':'')+'Requires Desktop Mode');
      return label;
    }
    function launchButton(app,item,id){
      function setStatus(value){
        if(id!==painted)return;
        states.set(app.id,value);
        if(['Failed','Status unavailable'].includes(value))setTimeout(()=>{
          if(states.get(app.id)===value)setStatus('');
        },4000);
        for(const label of page.querySelectorAll('[data-app-state]')){
          if(label.dataset.appState!==app.id)continue;
          label.textContent=value;
          label.closest('.automation-entry').querySelector('[data-launch]').disabled=value==='Launching';
        }
      }
      const launch=compact('Launch '+(item||app).name,async()=>{
        if(!await bcmCompanion.ask('Open '+(item||app).name+' on the PC?'))return;
        setStatus('Launching');
        try{
          await request(item?{op:'run',id:item.id,confirm:true}:{op:'launch',app:app.id});
        }catch(error){
          setStatus('Failed');
          out.textContent=error.message||'Launch failed. Try again.';
          clearTimeout(out.dismiss);
          out.dismiss=setTimeout(()=>{out.textContent='';},4500);
          return;
        }
        // Bound checks to the current launcher and update only the requested app.
        for(const delay of [4100,8000,16000]){
          await new Promise(resolve=>setTimeout(resolve,delay));
          if(id!==painted||!page.isConnected)return;
          try{
            const live=(await request({op:'apps'})).apps.find(a=>a.id===app.id);
            if(live?.running){setStatus('Running');return;}
            if(!live){setStatus('Failed');return;}
          }catch{setStatus('Status unavailable');return;}
        }
        setStatus('');
        if(item){
          const saved=(await request({op:'list'}).catch(()=>null))?.items.find(s=>s.id===item.id);
          if(saved?.result?.startsWith('Stopped'))setStatus('Failed');
        }
      },'▶');
      launch.dataset.launch='';
      launch.disabled=!app||app.desktopOnly||states.get(app.id)==='Launching';
      return launch;
    }
    async function removeSaved(item,remove){
      if(await bcmCompanion.confirmDelete({type:'Saved App',name:item.name,
        detail:'The app stays installed. Removing saved copies clears shortcut assignments and pauses dependent automations.'}))return remove();
    }
    function launcher(apps,saved,list,id){
      const search=input('search',launcherPrefs.search);
      search.placeholder='Search apps and games';
      search.setAttribute('aria-label',search.placeholder);
      search.spellcheck=false;
      search.autocapitalize='none';
      const section=select([['saved','Saved'],['all','All Applications']],launcherPrefs.section||(saved.length?'saved':'all'));
      section.setAttribute('aria-label','Applications');
      const filter=select([['','All'],['Game','Games'],['App','Apps']],launcherPrefs.filter);
      filter.setAttribute('aria-label','Type');
      const results=box('app-results automation-list');
      const catalogVersion=state.catalogVersion;
      const pins=new Set(saved.map(s=>s.app));
      let limit=30;
      const draw=()=>{
        Object.assign(launcherPrefs,{search:search.value,filter:filter.value,section:section.value});
        const query=search.value.trim().toLowerCase();
        const pinned=section.value==='saved';
        for(const row of list.children)row.hidden=!row.dataset.name.includes(query)||
          Boolean(filter.value&&filter.value!==row.dataset.kind);
        list.hidden=!pinned;
        results.hidden=pinned;
        const rows=apps.filter(a=>a.name?.trim()&&!(a.kind==='Game'&&/^(?:steam[-_ ]*)?(?:app(?:id)?[-_ ]*)?\d+$/i.test(a.name.trim()))&&
          (!filter.value||a.kind===filter.value)&&a.name.toLowerCase().includes(query));
        results.replaceChildren(...rows.slice(0,limit).map(a=>{
          const savedApp=state.items.find(item=>item.kind==='launch'&&(a.id===item.app||a.legacyIds?.includes(item.app)));
          const launch=launchButton(a,null,id);
          if(savedApp?.enabled===false)launch.disabled=true;
          const controls=box('automation-controls',launch);
          const isSaved=Boolean(savedApp||pins.has(a.id)||a.legacyIds?.some(k=>pins.has(k)));
          if(!isSaved){
            const starBtn=compact(quick?'Save '+a.name:'Save as action',()=>send({op:'save',kind,catalogVersion,name:a.name.slice(0,64),app:a.id,register:true}),symbol('star'));
            starBtn.classList.add('bcm-star-btn');
            starBtn.setAttribute('aria-pressed','false');
            controls.append(starBtn);
          }else if(quick&&savedApp){
            const unstarBtn=compact('Remove '+a.name+' from saved apps',()=>removeSaved(savedApp,()=>send({op:'remove',id:savedApp.id,stamp:savedApp.stamp,copies:savedApp.copies,catalogVersion})),symbol('star-filled'));
            unstarBtn.classList.add('bcm-star-btn','is-saved');
            unstarBtn.setAttribute('aria-pressed','true');
            controls.append(unstarBtn);
          }
          return box('automation-entry',appSymbol(a.kind,a),box('automation-entry-copy',el('strong',a.name),appState(a)),controls);
        }));
        empty.hidden=pinned?[...list.children].some(row=>!row.hidden):!!rows.length;
        if(rows.length>limit)results.append(button('Show more',()=>{limit+=30;draw();}));
      };
      const empty=el('small','No matching applications.');
      section.onchange=filter.onchange=search.oninput=()=>{limit=30;draw();};
      page.replaceChildren(box('launcher-fields',section,filter,search),list,results,empty);
    }
    function edit(item={}){
      if(kind==='profile'&&filterMode==='wake'&&!item.event)item.event='wake-any';
      sequenceEditor({root,page,kind,state,request,send,load,out,item,afterWake:!!wakeOptions});
    }
    await load();
    if(quick&&manager){
      const timer=setInterval(async()=>{
        if(!page.isConnected){clearInterval(timer);return;}
        if(!document.hidden&&root.getClientRects().length){
          const fresh=await request({op:'version'}).catch(()=>null);
          if(fresh&&fresh.catalogVersion!==state?.catalogVersion)root.refreshCatalog();
        }
      },4000);
    }
  }

  async function wakeAutomations(root,request,opts={}){
    return actions(root,request,'profile',false,false,opts);
  }
  function appLabel(kind,name){
    return (kind==='Game'?'Game · ':'App · ')+name;
  }
const BUTTON_SYMBOLS={
 steam:{QAM:['⋯','Quick Access'],VIEW:['▱','View'],MENU:['≡','Menu'],L4:['L4','Rear'],L5:['L5','Rear'],R4:['R4','Rear'],R5:['R5','Rear'],LB:['LB','Bumper'],RB:['RB','Bumper'],LT:['LT','Trigger click'],RT:['RT','Trigger click'],L3:['L3','Left stick click'],R3:['R3','Right stick click']},
 dualsense:{MOD:['⫶','Create'],MENU:['≡','Options'],L1:['L1','Shoulder'],R1:['R1','Shoulder'],L2:['L2','Trigger'],R2:['R2','Trigger'],L3:['L3','Left stick click'],R3:['R3','Right stick click'],A:['✕','Cross'],B:['◯','Circle'],X:['□','Square'],Y:['△','Triangle']},
 dualshock4:{MOD:['↗','Share'],MENU:['≡','Options'],L1:['L1','Shoulder'],R1:['R1','Shoulder'],L2:['L2','Trigger'],R2:['R2','Trigger'],L3:['L3','Left stick click'],R3:['R3','Right stick click'],A:['✕','Cross'],B:['◯','Circle'],X:['□','Square'],Y:['△','Triangle']},
 xbox:{MOD:['▣','View'],MENU:['≡','Menu'],L1:['LB','Bumper'],R1:['RB','Bumper'],L2:['LT','Trigger'],R2:['RT','Trigger'],L3:['L3','Left stick click'],R3:['R3','Right stick click']}
};
function buttonVisual(button,which){
 const arrow={DPAD_UP:['↑','D-pad'],DPAD_DOWN:['↓','D-pad'],DPAD_LEFT:['←','D-pad'],DPAD_RIGHT:['→','D-pad']};
 return (BUTTON_SYMBOLS[which]||{})[button]||arrow[button]||[button,'Button'];
}
function chordOverlapWarnings(bindings){
 const enabled=bindings.filter(b=>b.enabled!==false);
 const list=[];
 for(const pair of enabled.filter(b=>b.buttons.length===2)){
  for(const triple of enabled.filter(b=>b.buttons.length===3)){
   if(pair.buttons.every(k=>triple.buttons.includes(k))){
    list.push(`${pair.name||pair.buttons.join(' + ')} / ${triple.name||triple.buttons.join(' + ')}`);
   }
  }
 }
 return [...new Set(list)];
}
  function isLowBattery(row){
    return Number.isInteger(row?.capacity)&&row.capacity>=0&&row.capacity<=15&&
      !['Charging','Full'].includes(row.status);
  }
  async function copyText(text,source){
    try{await navigator.clipboard.writeText(text);return;}catch{}
    const field=source||document.createElement('textarea');
    const previous=document.activeElement;
    if(!source){
      field.value=text;field.readOnly=true;
      (document.querySelector('dialog[open]:last-of-type')||document.body).append(field);
    }
    try{
      field.focus();field.select();
      if(!document.execCommand('copy'))throw Error('Use Copy on the selected value.');
      previous?.focus({preventScroll:true});
    }finally{if(!source)field.remove();}
  }
  function ask(message,initial,title='Enter a name',options={}){
    return new Promise(resolve=>{
      const dialog=el('dialog','','card bcm-question');
      const entry=initial===undefined?null:input('text',initial);
      const isDestructive=Boolean(options?.destructive);
      const confirmLabel=options?.confirmLabel||(entry?'Save':(isDestructive?'Delete':'Continue'));
      const accept=button(confirmLabel,()=>dialog.close('ok'),!isDestructive);
      if(isDestructive)accept.classList.add('danger');
      const cancel=button(options?.cancelLabel||'Cancel',()=>dialog.close());
      dialog.append(el('h3',entry?title:(options?.title||title||'Confirm action')),el('p',message));
      if(entry){
        entry.setAttribute('aria-label',message);
        entry.onkeydown=e=>{if(e.key==='Enter'&&!e.isComposing)accept.click();};
        dialog.append(entry);
      }
      dialog.append(line(cancel,accept));
      dialog.onclose=()=>{
        dialog.remove();
        resolve(dialog.returnValue==='ok'?(entry?entry.value:true):null);
      };
      document.body.append(dialog);
      showDialog(dialog);

    });
  }
  function confirmDelete({type='item',name='',detail='',confirmLabel='Delete'}={}){
    const title=`Delete ${type}?`;
    const target=name?`"${name}"`:`this ${type.toLowerCase()}`;
    const message=`Delete ${target}?`+(detail?` ${detail}`:'');
    return bcmCompanion.ask(message,undefined,title,{destructive:true,confirmLabel,title});
  }
  function canonicalValue(value){
    if(Array.isArray(value))return value.map(canonicalValue);
    if(value&&typeof value==='object'){
      const out={};
      for(const key of Object.keys(value).sort()){
        if(value[key]!==undefined)out[key]=canonicalValue(value[key]);
      }
      return out;
    }
    return value;
  }
  function canonicalSnapshot(value){
    return JSON.stringify(canonicalValue(value));
  }
  function syncDirtyFlag(node,baseline,current){
    if(!node)return false;
    const base=typeof baseline==='string'?baseline:canonicalSnapshot(baseline);
    const dirty=canonicalSnapshot(current)!==base;
    if(dirty)node.dataset.dirty='1';
    else delete node.dataset.dirty;
    return dirty;
  }
  function wakeDetails(adapter,copy){
    const rows=[['Hostname',adapter.hostname],['Ethernet',adapter.interface],['MAC',adapter.mac],
      ['Local IPv4',adapter.ip],['Prefix',adapter.prefix==null?'':'/'+adapter.prefix],
      ['Broadcast',adapter.broadcast],['UDP port',adapter.port||9]].filter(([,value])=>value);
    const host=box('wake-network');
    for(const [key,value] of rows){
      const label=el('small',key),text=el('code',String(value));
      host.append(label,text,compact('Copy '+key,()=>copy(String(value)),symbol('copy')));
    }
    const all=rows.map(([key,value])=>key+': '+value).join('\n');
    return stack(host,line(button('Copy all details',()=>copy(all)),
      button('Copy wakeonlan command',()=>copy('wakeonlan '+adapter.mac))));
  }
  return {wakeDetails,sectionChanged,paths,buttonVisual,chordOverlapWarnings,copyText,isLowBattery,physicalController,changeVisibility,deviceSymbol,actionIcon,actionGroups,symbol,shortcutMenu,enhanceSelects,canonicalSnapshot,syncDirtyFlag,duration,customTimer,timerMinutes,appLabel,ask,confirmDelete,reveal,showDialog,result,modalError,showError,deviceForm,actions,wakeAutomations,desktop,metrics,monitor,steamPage,quitControl};
})();
