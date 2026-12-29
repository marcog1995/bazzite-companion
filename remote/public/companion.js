// Shared Manager and Remote components. Transport and authority stay with the host.
globalThis.bcmCompanion = (()=>{
  const paths=Object.freeze({
    streaming:'M3 8V4h18v15h-7 M3 12a8 8 0 0 1 8 8 M3 16a4 4 0 0 1 4 4 M3 20h.1',
    launcher:'M7 14C9 8 15 3 21 3c0 6-5 12-11 14z M10 9H6l-3 4 4 1 M15 14v4l-4 3-1-4 M6 17l-3 4 4-2 M16 7a1.5 1.5 0 1 0 0 3 1.5 1.5 0 0 0 0-3',
    timer:'M10 2h4m-2 0v3 M18 7l2-2 M12 9v5l3 2 M12 5a8 8 0 1 0 0 16 8 8 0 0 0 0-16',
    'start-streaming':'M3 8V4h18v15h-7 M3 12a8 8 0 0 1 8 8 M3 16a4 4 0 0 1 4 4 M3 20h.1 M12 7l5 3-5 3Z',
    'file-transfer':'M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8l-5-5Z M14 3v5h5 M9 13h6m-2-2 2 2-2 2 M15 17H9m2-2-2 2 2 2',
    mouse:'M5 10a7 7 0 0 1 14 0v5a7 7 0 0 1-14 0z M12 3v6',
    receiver:'M8 3h8v9H8z M10.5 6v2m3-2v2 M6 12h12v7a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2z M11 17h2',
    peripheral:'M5 5h14v14H5z M9 9h6v6H9z M9 2v3m6-3v3M9 19v3m6-3v3M2 9h3m-3 6h3m14-6h3m-3 6h3',
    controllers:'M7.5 7h9c2.4 0 4 2.2 4.7 5.2l.6 2.7c.5 2.3-2.2 3.8-3.8 2.1l-2.3-2.3H8.3L6 17c-1.6 1.7-4.3.2-3.8-2.1l.6-2.7C3.5 9.2 5.1 7 7.5 7Z M6 11h4m-2-2v4m7-2h.01m3 2h.01',
    'hardware-keyboard':'M4 5h16a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2 M6 9h.2m3.8 0h.2m3.8 0h.2m3.8 0h.2 M6 12h.2m3.8 0h.2m3.8 0h.2m3.8 0h.2 M8 15h8',
    'select-audio':'M3 16v-4a9 9 0 0 1 18 0v4 M3 13h4v7H5a2 2 0 0 1-2-2z M21 13h-4v7h2a2 2 0 0 0 2-2z',
    shortcuts:'M3 4h18a1 1 0 0 1 1 1v7a1 1 0 0 1-1 1H3a1 1 0 0 1-1-1V5a1 1 0 0 1 1-1Z M6 8h1m3 0h1m3 0h1m3 0h1M8 10.5h8 M7 15h10l1.5 4.5c.3 1-1.2 1.8-2 .9L15 19H9l-1.5 1.4c-.8.9-2.3.1-2-.9L7 15Z',
    'devices-wake':'M7.5 7h9c2.4 0 4 2.2 4.7 5.2l.6 2.7c.5 2.3-2.2 3.8-3.8 2.1l-2.3-2.3H8.3L6 17c-1.6 1.7-4.3.2-3.8-2.1l.6-2.7C3.5 9.2 5.1 7 7.5 7Z M6 11h4m-2-2v4m7-2h.01m3 2h.01 M12 2v3',
    audio:'M3 9h4l5-4v14l-5-4H3z M16 9a4 4 0 0 1 0 6m2-8a7 7 0 0 1 0 10',
    displays:'M3 3h18v14H3z M8 21h8m-4-4v4 M15 10a3 3 0 1 1-6 0 3 3 0 1 1 6 0 M12 5v2m0 6v2M7 10h2m6 0h2M8.5 6.5l1.4 1.4m4.2 4.2 1.4 1.4m0-7-1.4 1.4m-4.2 4.2-1.4 1.4',
    automation:'M3 7h6v6H3z M15 3h6v6h-6z M15 15h6v6h-6z M9 10h3V6h3 M12 10v8h3',
    'select-display':'M3 3h18v14H3z M8 21h8m-4-4v4 M7 10l3 3 7-7',
    'display-actions':'M3 3h18v14H3z M8 21h8m-4-4v4 M10 6l6 4-6 4z',
    application:'M3 4h18v16H3z M3 9h18 M6 6.5h.2',
    actions:'m13 2-9 12h7l-1 8 10-12h-7z',
    settings:'M4 5h16M4 12h16M4 19h16 M8 3v4m8 3v4m-6 3v4',
    sessions:'M4 8h15m-4-4 4 4-4 4M20 16H5m4-4-4 4 4 4',
    power:'M12 2v9m-5.3-6a8 8 0 1 0 10.6 0',
    steam:'M12 3h7a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-3 M3 9V5a2 2 0 0 1 2-2h3 M18 9a3 3 0 1 1-6 0 3 3 0 0 1 6 0Z M11 16a2.5 2.5 0 1 1-5 0 2.5 2.5 0 0 1 5 0Z M10 14l3-3M7 15l-4-2',
    system:'M9 4H4v16h16V4h-5 M9 2h6v4H9z M7 11h10M7 15h10m-7-6v4m4 0v4',
    custom:'M4 4h16a1 1 0 0 1 1 1v14a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V5a1 1 0 0 1 1-1Z M7 9l3 3-3 3m6 0h4',
    sync:'M20 8a8 8 0 0 0-13-3L4 8m0-5v5h5m-5 8a8 8 0 0 0 13 3l3-3m0 5v-5h-5',
    Play:'M6 4v16l13-8z',
    'qr-pairing':'M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h3v3h4v4h-7z',
  });
  function symbol(name,css='bc-symbol'){
    const svg=document.createElementNS('http://www.w3.org/2000/svg','svg');
    for(const [key,value] of Object.entries({class:css,viewBox:'0 0 24 24',width:18,height:18,
      'aria-hidden':'true',fill:'none',stroke:'currentColor','stroke-width':1.65,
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
  const timerMinutes=[15,30,60,90,120];
  // Native selects can keep matching :focus-visible after a pointer click.
  document.addEventListener('pointerdown', () => document.documentElement.toggleAttribute('data-pointer-input', true), true);
  document.addEventListener('keydown', () => document.documentElement.removeAttribute('data-pointer-input'), true);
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
    const heading=dialog.querySelector('h1,h2,h3,.sp-header,[data-calibration-heading]')||dialog;
    if(heading!==dialog)heading.tabIndex=-1;
    heading.setAttribute('autofocus','');
    const origin=document.activeElement;
    const top=scrollY,left=scrollX,route=location.href;
    if(origin?.matches('input,textarea,[contenteditable=true]'))origin.blur();
    dialog.dispatchEvent(new CustomEvent('bcm-dialog-opening',{bubbles:true}));
    dialog.addEventListener('close',()=>{
      if(route===location.href&&!document.querySelector('dialog[open]')&&!document.documentElement.classList.contains('streaming-active'))
        window.scrollTo(left,top);
    },{once:true});
    dialog.showModal();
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
  function deviceFields(data,params,changed=()=>{}){
    const fields=stack();
    for(const [key,title] of [['output','Audio output'],['input','Audio input'],['display','Display']]){
      const rows=data[key];
      if(!rows)continue;
      const available=rows.filter(row=>row.available);
      if(key==='input'&&!available.length&&!params.input){fields.append(el('small','No audio input connected.'));continue;}
      const current=rows.filter(row=>row.current).map(row=>row.label).join(', ');
      const choices=[['',key==='display'?'Choose a display':'Keep unchanged']];
      for(const row of available)choices.push([row.id,row.label+(row.current?' (current)':'')]);
      if(params[key]&&!available.some(row=>row.id===params[key]))choices.push([params[key],'Saved device unavailable']);
      const menu=select(choices,params[key]||'');
      menu.disabled=!available.length&&!params[key];
      menu.onchange=()=>{
        if(menu.value)params[key]=menu.value;
        else delete params[key];
        changed();
      };
      const label=key==='display'&&data.sessionMode==='game'?'Game Mode default':'Current';
      fields.append(stack(field(title,menu),el('small',label+': '+(current||'Unknown')+
        (available.length?'':' · No available devices.'))));
    }
    if(data.display)fields.append(el('small',data.message||'Desktop uses only this display. Game Mode saves the default for its next start.'));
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

  function stepPicker(actions,step,request,title){
    const options=stack();
    async function render(id){
      options.replaceChildren();
      if(!actions.find(a=>a.id===id)?.selector)return;
      const params=step.params??={};
      const host=stack(el('small','Loading devices…'));
      options.append(host);
      try{
        const data=await request({op:'devices',action:id});
        host.replaceChildren(deviceFields(data,params));
      }catch(error){host.replaceChildren(el('small',error.message));}
    }
    const picker=actionPicker(()=>actions,step.id,id=>{
      step.id=id;
      delete step.params;
      render(id);
    },title);
    render(step.id);
    picker.wrap.append(options);
    return picker;
  }

  function savedStep({id,delay=0,params}){
    return params?{id,delay,params}:{id,delay};
  }

  function actionPicker(getChoices,initialId,onSelect,labelText='Action',emptyLabel='Select an action or routine'){
    const search=input('search','');
    search.placeholder='Filter actions or routines';
    search.setAttribute('aria-label','Filter '+labelText);
    const menu=el('select');
    const hint=el('small');
    let selected=initialId||'';
    const fill=()=>{
      const q=search.value.trim().toLowerCase();
      const all=getChoices();
      const filtered=all.filter(a=>!q||(a.group+' '+a.name+' '+(a.id||'')).toLowerCase().includes(q));
      const hasSelected=selected&&filtered.some(a=>a.id===selected);
      const next=hasSelected?selected:(q&&filtered.length?filtered[0].id:'');
      const groups=new Map();
      for(const action of filtered){
        const label=action.appKind?'Apps':action.group||'Other';
        if(!groups.has(label)){
          const group=el('optgroup');
          group.label=label;
          groups.set(label,group);
        }
        groups.get(label).append(new Option((action.appKind?appLabel(action.appKind,action.name):action.name)+
          (action.risk?' (confirmation required)':''),action.id));
      }
      menu.replaceChildren(new Option(filtered.length?emptyLabel:'No matching actions or routines',''),...groups.values());
      menu.value=next;
      if(next!==selected&&(q||next)){selected=next;onSelect?.(next);}
      if(q){
        hint.textContent=filtered.length
          ?(filtered.length===1?'1 matching action':'Showing '+filtered.length+' matching actions')
          :'No actions or routines match "'+search.value.trim()+'".';
      }else{
        const fullText=menu.value&&menu.selectedOptions[0]?.text;
        hint.textContent=fullText&&fullText.length>30?fullText:'';
      }
    };
    search.oninput=fill;
    menu.onchange=()=>{selected=menu.value;onSelect?.(selected);fill();};
    fill();
    const wrap=stack(field('Search Action / Routine',search),field(labelText,menu),hint);
    return {wrap,search,menu,fill,value:()=>menu.value};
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
  let timer,generation=0,resume;
  function monitor(root,request,preferences,arrange,desktop=false){
    clearTimeout(timer);
    document.removeEventListener("visibilitychange",resume);
    const version=++generation;
    const panels=Object.fromEntries([...root.querySelectorAll(':scope > [data-panel=game],:scope > [data-panel=status]')]
      .map(panel=>[panel.dataset.panel,panel]));
    let lastGame;
    function paint(key,title,node){
      if(!node){panels[key]?.remove();return;}
      const panel=panels[key] ||= el('section','',desktop?'panel':'card');
      panel.dataset.panel=key;
      panel.replaceChildren(el(desktop?'h3':'h2',title),node);
      if(!panel.isConnected)root.append(panel);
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
      const visible=k=>!prefs.hidden?.includes(k);
      const selection=prefs.metrics||Object.keys(metricNames);
      const enabled=visible('status')&&selection.length>0;
      if(!enabled&&!visible('game'))return;
      try{
        const data=await request({metrics:enabled,game:visible('game'),artKey});
        if(version!==generation||!root.isConnected)return;
        const summary=box('metric-sections');
        const rows=data.rows.filter(row=>selection.includes(row.group));
        for(const [name,metrics] of [['Utilization',rows.filter(row=>row.percent!=null)],
          ['Telemetry',rows.filter(row=>row.percent==null)]]){
          if(!metrics.length)continue;
          const values=box('metric-grid');
          for(const row of metrics){
            const block=stack(el('small',row.name),el('strong',row.value+(row.percent!=null&&!row.value.endsWith('%')?' · '+row.percent+'%':'')));
            if(row.percent!=null){
              const meter=el('progress');
              meter.max=100;
              meter.value=row.percent;
              meter.setAttribute('aria-label',row.name);
              block.append(meter);
            }
            values.append(block);
          }
          summary.append(box('metric-section',el('small',name),values));
        }
        paint('status','PC Status',enabled&&summary.childElementCount?summary:null);
        const game=visible('game')?data.game:null;
        if(!game?.id){artKey='';artData='';}
        else if(Object.hasOwn(game,'art')){artKey=game.artKey||'';artData=game.art||'';}
        if(game&&artKey===game.artKey)game.art=artData;
        const gameKey=JSON.stringify([game?.id,game?.name,game?.minutes,game?.artKey||game?.art]);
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
          paint('game','Currently Playing',info);
        }
        arrange?.();
      }catch{paint('status','',null);paint('game','',null);}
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
      const categories=checks({files:'File transfers',connect:'Device connections',pair:'New pairings',battery:'Low battery',timer:'Sleep Timer',warnings:'Connection failures'},data.categories);
      const selected=checks(metricNames,data.metrics);
      root.prepend(stack(details('System tray and startup',stack(
        ...(startup?[startup]:[]),flag('autostart','Start the Manager window at KDE login'),flag('minimized','Start in the tray at login'),
        flag('closeToTray','Close Manager to the system tray'),
        flag('compactTray','Open compact Quick Panel from the tray icon'),
        el('small','Services start independently. Without a tray, Manager opens and closes normally.'))),
        details('Desktop Notifications',stack(flag('notify','Enable desktop notifications'),categories,
          el('small','Requires the running Remote service. Received file names can appear in notification history.'),
          line(button('Send test',async()=>{await request({op:'test'});out.textContent='Sent to the desktop.';})))),
        details('PC Status metrics',selected),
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

  function activation(item,op){
    return button(item.enabled?'Disable':'Enable',async()=>{
      if(!item.enabled&&item.risk&&!await bcmCompanion.ask('Allow the reviewed disruptive or custom actions to run?'))return;
      return op(item.enabled?'disable':'enable',{confirm:true});
    });
  }
  function conditionFields(event,item,state,request,out,changed){
    const type=select(Object.entries(state.deviceTypes||{}),item.deviceType||'any');
    const typeField=field('Device Type',type);
    const target=select([]),single=field('Source',target),multiple=stack();
    let boxes=[],serial=0,ready=false;
    const filter=select([['any','Any Device'],['type','Device Type'],['selected','Selected Devices']],
      item.targets?.length||item.event==='wake-selected'||item.event==='wake-none-selected'?'selected':item.deviceType&&item.deviceType!=='any'?'type':'any');
    const filterField=field('Device filter',filter);
    const selected=()=>!filterField.hidden&&filter.value==='selected';
    const filters=()=>filterField.hidden?{}:typeField.hidden?{deviceType:'any'}:{deviceType:type.value,
      legacyAudio:Boolean(item.legacyAudio&&type.value==='Audio Device'&&event.value.startsWith('device'))};
    async function refresh(){
      const id=++serial,ev=event.value;
      filterField.hidden=!(ev.startsWith('device')||ev.startsWith('wake-'));
      const specific=selected();
      typeField.hidden=filterField.hidden||filter.value==='any';
      single.hidden=!/^game[+-]$/.test(ev);
      multiple.hidden=!specific;
      boxes=[];
      target.replaceChildren(new Option('Any',''));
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
          for(const k of saved)if(!known[k])known[k]=(item.targetNames?.[k]||k)+' (disconnected)';
          multiple.replaceChildren(el('strong','Source'));
          for(const [k,v] of Object.entries(known)){
            const label=check(v,saved.has(k));
            label.firstChild.value=k;
            boxes.push(label.firstChild);
            multiple.append(label);
          }
          if(!boxes.length)multiple.append(el('small','No matching devices. Check Devices & Wake.'));
        }else{
          const saved=same&&item.event?.slice(0,-1)===ev.slice(0,-1)?item.target:'';
          if(saved&&!known[saved])known[saved]=item.targetName||'Saved source';
          for(const [k,v] of Object.entries(known))target.add(new Option(v,k,false,k===saved));
          target.disabled=false;
        }
        ready=true;
      }catch(error){if(id===serial){multiple.replaceChildren();out.textContent=error.message;}}
    }
    filter.onchange=type.onchange=refresh;
    event.onchange=()=>{changed?.();return refresh();};
    event.onchange();
    return {nodes:[filterField,typeField,single,multiple],values(){
      if(!ready)throw Error('Wait for event sources or select the event again.');
      const targets=boxes.filter(b=>b.checked).map(b=>b.value);
      if(selected()&&!targets.length)throw Error('Select at least one device for this trigger.');
      if(!filterField.hidden&&filter.value==='type'&&type.value==='any')throw Error('Select a device type.');
      const trigger=selected()?({'wake-any':'wake-selected','wake-none':'wake-none-selected'})[event.value]:null;
      return {event:trigger||event.value,...filters(),targets,target:single.hidden?'':target.value};
    }};
  }

  function sequenceEditor({root,page,kind,state,request,send,load,out,item,afterWake=false}){
      root.dataset.editing='true';
      const name=input('text',item.name);
      name.maxLength=64;
      const enabled=check('Enabled',item.enabled??true);
      const steps=structuredClone(item.steps||[{id:'',delay:0}]);
      const sequence=stack();
      let available;
      page.refreshChoices=()=>draw();
      const draw=()=>{
        available=state.actions.filter(a=>(kind!=='routine'||a.group!=='Routines') &&
          (kind!=='profile'||event.value!=='stream+'||a.safeAudio));
        sequence.replaceChildren(...steps.map((step,i)=>{
          const picker=stepPicker(available,step,request,kind==='routine'?'Step '+(i+1):'Action');
          const part=stack(picker.wrap);
          if(kind==='profile'&&event.value==='stream+')part.append(el('small','Only built-in audio actions can run during capture.'));
          if(step.id&&!picker.value())part.append(el('small','Unavailable. Choose another action.'));
          {
            const delay=input('number',step.delay);
            delay.min=0;delay.max=60;
            delay.oninput=()=>step.delay=Number(delay.value);
            const move=delta=>{
              const b=button(delta===1?'↓':'↑',()=>{[steps[i],steps[i+delta]]=[steps[i+delta],step];draw();});
              b.disabled=!steps[i+delta];b.setAttribute('aria-label','Move step '+(i+1)+(delta===1?' down':' up'));return b;
            };
            part.classList.add('tool-entry');
            part.append(box('tool-line routine-order',field('Delay (s)',delay),move(-1),move(1),
              button('Remove',()=>{steps.splice(i,1);draw();})));
          }
          return part;
        }));
      };
      page.replaceChildren(el('h3',(item.id?'Edit ':'New ')+({routine:'routine',schedule:'scheduled action',profile:'automation'})[kind]),field('Name',name));
      reveal(page);
      const repeat=select([['once','Once'],['daily','Daily'],['weekly','Weekly']],item.repeat);
      const date=input('date',item.date);
      const clock=input('text',item.time);
      clock.placeholder='HH:MM';
      clock.maxLength=5;
      clock.inputMode='numeric';
      clock.oninput=()=>{
        if(/^\d{3,4}$/.test(clock.value))clock.value=clock.value.slice(0,2)+':'+clock.value.slice(2);
      };
      const days=checks(['Mon','Tue','Wed','Thu','Fri','Sat','Sun'],(item.days||[]).map(String));
      if(kind==='schedule'){
        const day=field('Date',date);
        repeat.onchange=()=>{day.hidden=repeat.value!=='once';days.hidden=repeat.value!=='weekly';};
        repeat.onchange();
        const zone=el('small','PC time · '+state.zone);
        page.append(field('Repeat',repeat),day,days,field('Time',clock));
        page.append(zone);
      }
      const events=Object.entries(state.events).filter(([id])=>WAKE_EVENTS.has(id)===afterWake&&!['wake-selected','wake-none-selected'].includes(id));
      const event=select(events,({'wake-selected':'wake-any','wake-none-selected':'wake-none'})[item.event]||item.event);
      let conditions;
      const modeFilter=select(MODE_FILTERS,item.modeFilter||'any');
      const execDelay=select(DELAY_CHOICES.map(([v,l])=>[String(v),l]),String(item.executionDelay||0));
      const wakeAdv=details('Advanced Options',field('Only run in',modeFilter),field('Execution delay',execDelay));
      wakeAdv.hidden=true;
      if(kind==='profile'){
        conditions=conditionFields(event,item,state,request,out,()=>{
          draw();
          wakeAdv.hidden=false;
        });
        page.append(field('When',event),...conditions.nodes,wakeAdv);
      }
      page.append(sequence);
      page.append(line(button('Add step',()=>{if(steps.length<16){steps.push({id:'',delay:0});draw();reveal(sequence.lastElementChild);}})));
      page.append(enabled);
      draw();
      page.append(line(button(kind==='routine'?'Save as action':'Save',async()=>{
        if(!name.value.trim()||!steps.length||steps.some(s=>!available.some(a=>a.id===s.id)))throw Error('Enter a name and select each action.');
        if(steps.some(s=>available.find(a=>a.id===s.id).risk)&&!await bcmCompanion.ask('Allow disruptive or custom actions to run without another prompt?'))return;
        const data={op:'save',id:item.id,kind,name:name.value,steps:steps.map(savedStep),enabled:enabled.firstChild.checked,register:kind==='routine'&&enabled.firstChild.checked,stamp:item.stamp,confirm:true};
        if(kind==='schedule'){
          if(!/^(?:[01]\d|2[0-3]):[0-5]\d$/.test(clock.value))throw Error('Enter PC time as HH:MM.');
          if(repeat.value==='once'&&!date.value)throw Error('Choose a date for a one-time action.');
          Object.assign(data,{repeat:repeat.value,date:date.value,time:clock.value,days:days.values().map(Number)});
        }
        if(kind==='profile'){
          Object.assign(data,conditions.values());
          Object.assign(data,{modeFilter:modeFilter.value,executionDelay:Number(execDelay.value)||0});
        }
        return send(data);
      },true),button('Cancel',()=>load())));
    }
  async function actions(root,request,initial='launch',manager=false,quick=false){
    const out=el('output');
    out.setAttribute('role','status');
    const page=stack();
    let state,kind=initial,serial=0,painted=0;
    const refreshBtn=button('Refresh',async()=>{if(!root.dataset.editing||await bcmCompanion.ask('Discard this unsaved editor?'))return load();});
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
        if(root.dataset.editing&&!await bcmCompanion.ask('Discard this unsaved editor?'))return;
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
        if(active&&tabBar.isConnected&&tabBar.scrollWidth>tabBar.clientWidth)tabBar.scrollLeft=btn.offsetLeft-tabBar.offsetLeft;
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
    root.replaceChildren(stack(box('tool-line automation-toolbar',tabBar,refreshBtn),page,out));
    const launcherPrefs={search:'',filter:''};
    const states=new Map();
    function compact(label,fn,glyph){
      const control=button(glyph,fn);
      if(label.startsWith('Launch '))control.replaceChildren(symbol('Play'));
      control.title=label;
      control.setAttribute('aria-label',label);
      return control;
    }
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
        page.refreshChoices?.();
      }
    };
    if(quick)tabBar.remove();
    async function load(message='',background=false){
      const id=++serial;
      syncTabs();
      root.dataset.editing='';

      if(!background)page.replaceChildren(el('p','Loading…'));
      try{
        const [catalog,apps]=await Promise.all([request({op:'list'}),kind==='launch'?request({op:'apps'}):null]);
        if(id!==serial||root.dataset.editing)return;
        const previous=page.querySelector('.automation-list:not([hidden])')?.scrollTop||0;
        const focused=page.querySelector('input[type=search]:focus');
        painted=id;
        state=catalog;
        states.clear();
        const list=box('automation-list');
        page.replaceChildren(list);
        out.textContent='';
        if(message)result(out,message);
        const entries=state.items.filter(item=>(!quick||item.enabled)&&item.kind===kind&&(kind!=='profile'||!WAKE_EVENTS.has(item.event)));
        if(kind==='launch'){
          list.classList.add('saved-app-results');
          launcher(apps.apps,entries,list,id);
        }else page.prepend(line(button('Add '+({routine:'routine',profile:'automation',schedule:'schedule'})[kind],()=>edit(),true)),
          el('small',kind==='schedule'?'PC time · '+catalog.zone+' · Missed runs are skipped.':
            kind==='profile'?'Runs when a system or wake event occurs.':'Runs steps in order.'));
        if(!entries.length&&kind!=='launch')list.append(el('small','No entries yet.'));
        for(const item of entries){
          const catalogVersion=state.catalogVersion;
          const op=(op,extra={})=>send({op,id:item.id,stamp:item.stamp,copies:item.copies,catalogVersion,...extra});
          const controls=box('automation-controls');
          const app=apps?.apps.find(a=>a.id===item.app||a.legacyIds?.includes(item.app));
          if(item.enabled&&['routine','launch'].includes(kind)){
            if(kind==='launch')controls.append(launchButton(app,item,id));
            else controls.append(button('Run',async()=>{if(!item.risk||await bcmCompanion.ask('Run this disruptive action now?'))return op('run',{confirm:true});},true));
            if(kind==='routine')controls.append(button('Stop',()=>op('cancel')));
          }
          if(item.local&&kind!=='launch'){
            controls.append(button('Edit',()=>edit(item)));
            if(kind==='routine')controls.append(button('Duplicate',()=>edit({...item,id:undefined,name:item.name+' copy'})));
          }
          if(!quick&&(item.local||manager)&&item.enabled&&!item.registered&&['routine','launch'].includes(kind))
            controls.append(kind==='launch'?compact('Save as action',()=>op('register'),'☆'):button('Save as action',()=>op('register')));
          if(!quick)controls.append(activation(item,op));
          if(!quick&&kind==='launch')controls.append(compact('Rename',async()=>{
            const name=await bcmCompanion.ask('Saved application name',item.name);
            if(name&&name!==item.name)return op('rename',{name});
          },'✎'));
          if(!quick)controls.append(compact('Delete',async()=>{if(await bcmCompanion.ask('Delete '+(item.copies>1?'all '+item.copies+' saved copies of ':'')+item.name+'?'+(kind==='launch'?' The app will stay installed.':'')+(['routine','launch'].includes(kind)?' Its generated actions and shortcut assignments will be removed. Dependent automation will be paused.':'')))return op('remove');},kind==='launch'?'×':'Delete'));
          const block=box('automation-entry-copy',el('strong',item.name));
          if(!item.enabled)block.append(el('small','Disabled'));
          if(kind==='profile'){
            const triggerText=state.events[item.event]||item.event;
            const targetText=item.targetName?' · '+item.targetName:(WAKE_EVENTS.has(item.event)?'':' · Any');
            const extras=item.deviceType?[state.deviceTypes[item.deviceType]]:[];
            if(item.modeFilter&&item.modeFilter!=='any')extras.push(item.modeFilter==='game'?'Game Mode only':'Desktop Mode only');
            if(item.executionDelay>0)extras.push(item.executionDelay+'s delay');
            block.append(el('small',triggerText+targetText+(extras.length?' · '+extras.join(' · '):'')));
          }
          if(item.steps.length)block.append(el('small',item.steps.map(s=>(s.delay?s.delay+'s → ':'')+s.name).join(' → ')));
          if(item.enabled&&item.nextText)block.append(el('small','Next · '+item.nextText));
          if(kind==='launch'&&item.enabled)block.append(appState(app));
          if(item.trace?.length)block.append(el('small',item.trace.join(' → ')));
          if(kind!=='launch'&&item.last)block.append(el('small',item.last+' · '+item.result));
          const row=box('automation-entry',block,controls);
          row.dataset.name=item.name.toLowerCase();
          row.dataset.kind=app?.kind||item.appKind||'App';
          if(kind==='launch')row.prepend(appSymbol(row.dataset.kind,app));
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
          const controls=box('automation-controls',savedApp&&!savedApp.enabled?el('small','Disabled'):launchButton(a,null,id));
          if(!quick&&!pins.has(a.id)&&!a.legacyIds?.some(k=>pins.has(k)))
            controls.append(compact('Save as action',()=>send({op:'save',kind,catalogVersion,name:a.name.slice(0,64),app:a.id,register:true}),'☆'));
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
      sequenceEditor({root,page,kind,state,request,send,load,out,item,afterWake:WAKE_EVENTS.has(item.event)});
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
    const out=el('output');
    out.setAttribute('role','status');
    const body=stack();
    root.classList.add('tool-host');
    root.replaceChildren(body,out);
    let state,serial=0;
    root.refreshCatalog=async()=>{
      if(!body.isConnected||!root.getClientRects().length)return;
      if(!body.refreshChoices)return load();
      const fresh=await request({op:'list'}).catch(()=>null);
      if(fresh&&body.refreshChoices){
        state.actions.splice(0,state.actions.length,...fresh.actions);
        body.refreshChoices();
      }
    };
    const wakeOnly=ev=>WAKE_EVENTS.has(ev);
    async function load(message=''){
      const id=++serial;
      root.dataset.editing='';
      body.refreshChoices=null;
      body.replaceChildren(el('p','Loading wake automations…'));
      try{
        const catalog=await request({op:'list'});
        if(id!==serial)return;
        state=catalog;
        out.textContent='';
        if(message)result(out,message);
        const entries=state.items.filter(item=>item.kind==='profile'&&wakeOnly(item.event));
        const headBtns=[button('Add Automation',()=>edit(),true)];
        const switchAction=state.actions.find(a=>a.transition==='game');
        if(switchAction)headBtns.push(button('Switch to Game Mode after wake',()=>{
          const existing=entries.find(r=>['wake-any','wake-selected'].includes(r.event)&&r.deviceType==='Controller'&&r.steps.some(s=>s.id===switchAction.id));
          edit(existing||{name:'Switch to Game Mode',event:'wake-any',deviceType:'Controller',modeFilter:'desktop',steps:[{id:switchAction.id,delay:0}]});
        }));
        if(typeof opts.onManageAll==='function')headBtns.push(button('Manage all automations',opts.onManageAll));
        const list=box('automation-list');
        if(!entries.length){
          list.append(el('small','No wake automations yet. Add one to run an action or routine after the PC resumes from sleep.'));
        }
        for(const item of entries){
          const op=(opName,extra={})=>send({op:opName,id:item.id,stamp:item.stamp,...extra});
          const controls=box('automation-controls',
            button('Edit',()=>edit(item)),
            activation(item,op),
            button('Delete',async()=>{if(await bcmCompanion.ask('Delete wake automation "'+item.name+'"?'))return op('remove');}));
          const trig=state.events[item.event]||item.event;
          const extras=item.deviceType?[state.deviceTypes[item.deviceType]]:[];
          if(item.targetName)extras.push(item.targetName);
          if(item.modeFilter&&item.modeFilter!=='any')extras.push(item.modeFilter==='game'?'Game Mode':'Desktop Mode');
          if(item.executionDelay>0)extras.push(item.executionDelay+'s delay');
          const stepSummary=item.steps.map(s=>s.name).join(' → ');
          const block=box('automation-entry-copy',
            el('small',trig+(extras.length?' · '+extras.join(' · '):'')),
            stepSummary?el('small','Run: '+stepSummary):el('small','No action selected'));
          if(item.trace?.length)block.append(el('small',item.trace.join(' → ')));
          if(item.last)block.append(el('small',item.last+' · '+item.result));
          const summary=el('summary','','automation-entry-summary');
          summary.append(el('strong',item.name),el('small',trig+(item.enabled?'':' · Disabled')));
          const card=el('details','','details-card compact-details automation-entry-details');
          card.append(summary,box('automation-entry-body',block,controls));
          list.append(card);
        }
        body.replaceChildren(line(...headBtns),list);
      }catch(error){
        body.replaceChildren(el('small',error.message||'Wake automations are unavailable on this connection.'));
      }
    }
    async function send(data){
      const result=await request(data);
      opts.onChanged?.();
      await load(result?.message||'');
    }
    function edit(item={}){
      sequenceEditor({root,page:body,kind:'profile',state,request,send,load,out,
        item:{event:'wake-any',...item},afterWake:true});
    }
    await load();
  }
  function appLabel(kind,name){
    return (kind==='Game'?'Game · ':'App · ')+name;
  }
  function ask(message,initial){
    return new Promise(resolve=>{
      const dialog=el('dialog','','card bcm-question');
      const entry=initial===undefined?null:input('text',initial);
      const accept=button(entry?'Save':'Continue',()=>dialog.close('ok'),true);
      dialog.append(el('h3',entry?'Enter a name':'Confirm action'),el('p',message));
      if(entry){
        entry.setAttribute('aria-label',message);
        entry.onkeydown=e=>{if(e.key==='Enter'&&!e.isComposing)accept.click();};
        dialog.append(entry);
      }
      dialog.append(line(button('Cancel',()=>dialog.close()),accept));
      dialog.onclose=()=>{
        dialog.remove();
        resolve(dialog.returnValue==='ok'?(entry?entry.value:true):null);
      };
      document.body.append(dialog);
      showDialog(dialog);
    });
  }
  return {paths,physicalController,deviceSymbol,actionIcon,actionGroups,symbol,timerMinutes,appLabel,ask,reveal,showDialog,result,modalError,showError,deviceForm,actions,wakeAutomations,desktop,metrics,monitor};
})();
