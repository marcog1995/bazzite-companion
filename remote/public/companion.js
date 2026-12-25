// Shared Manager and Remote components. Transport and authority stay with the host.
globalThis.bcmCompanion = (()=>{
  const metricNames={cpu:'CPU',gpu:'GPU',memory:'Memory',storage:'Storage',uptime:'Uptime'};
  const names={launch:'App Launcher',routine:'Routines',schedule:'Scheduled Actions',profile:'Automatic Profiles'};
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
  function button(label,fn,primary=false){
    const n=el('button',label,'btn'+(primary?' primary':''));
    n.type='button';
    n.onclick=async()=>{
      n.disabled=true;
      const out=n.closest('.tool-host')?.querySelector('output');
      if(out)out.textContent='';
      try{await fn();}
      catch(error){if(out)out.textContent=error.message;}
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
          const info=game?.name&&line(stack(el('strong',game.name),el('small','Steam · '+game.minutes+' min')));
          if(info&&/^data:image\/(?:jpeg|png);base64,/.test(game.art||'')){
            if(previous?.artSource===game.art)info.prepend(previous);
            else {
              const art=el('img');
              art.width=112;art.alt='';art.artSource=game.art;
              try {
                const [header,encoded]=game.art.split(',',2);
                const bytes=Uint8Array.from(atob(encoded),c=>c.charCodeAt(0));
                const url=URL.createObjectURL(new Blob([bytes],{type:header.slice(5,-7)}));
                art.onload=()=>URL.revokeObjectURL(url);
                art.onerror=()=>{URL.revokeObjectURL(url);art.remove();};
                art.src=url;
              } catch {art.hidden=true;}
              info.prepend(art);
            }
          }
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
        flag('autostart','Start the Manager window at KDE login'),flag('minimized','Start in the tray at login'),
        flag('closeToTray','Close Manager to the system tray'),
        flag('compactTray','Open compact Quick Panel from the tray icon'),
        el('small','Without a tray, Manager opens and closes normally.'))),
        details('Desktop Notifications',stack(flag('notify','Enable desktop notifications'),categories,
          el('small','Requires the running Remote service. Received file names can appear in notification history.'),
          line(button('Send test',async()=>{await request({op:'test'});out.textContent='Sent to the desktop.';})))),
        details('PC Status metrics',selected),
        line(button('Save desktop settings',async()=>{
          const values=Object.fromEntries(Object.entries(flags).map(([key,label])=>[key,label.firstChild.checked]));
          const saved=await request({...values,op:'save',categories:categories.values(),metrics:selected.values()});
          changed(saved);out.textContent='Desktop settings saved.';
        },true))));
      changed(data);
    }catch(error){out.textContent=error.message;}
  }

  async function actions(root,request,initial='launch',manager=false){
    const out=el('output');
    out.setAttribute('role','status');
    const page=stack();
    const picker=select(Object.entries(names),initial);
    root.classList.add('tool-host');
    root.replaceChildren(stack(box('tool-line automation-toolbar',field('Tools',picker),button('Refresh',()=>{if(!root.dataset.editing||confirm('Discard this unsaved editor?'))return load();})),page,out));
    let state,kind=initial,serial=0;
    const launcherPrefs={search:'',filter:'',savedSearch:''};
    async function load(message=''){
      const id=++serial;
      kind=picker.value;
      root.dataset.editing='';
      page.replaceChildren(el('p','Loading…'));
      try{
        const [catalog,apps]=await Promise.all([request({op:'list'}),kind==='launch'?request({op:'apps'}):null]);
        if(id!==serial)return;
        state=catalog;
        const list=box('automation-list');
        page.replaceChildren(list);
        out.textContent=message;
        const entries=state.items.filter(item=>item.kind===kind);
        if(kind==='launch'){
          const savedSearch=input('search',launcherPrefs.savedSearch);
          savedSearch.placeholder='Search saved apps';
          savedSearch.setAttribute('aria-label','Search saved apps');
          list.classList.add('saved-app-results');
          const saved=stack(line(el('h3','Saved Apps'),savedSearch),list);
          page.replaceChildren(saved);
          launcher(apps.apps,entries);
          savedSearch.oninput=()=>{
            launcherPrefs.savedSearch=savedSearch.value;
            for(const row of list.children)row.hidden=!row.dataset.name?.includes(savedSearch.value.trim().toLowerCase());
          };
        }else page.prepend(line(button('Add '+({routine:'routine',profile:'profile',schedule:'schedule'})[kind],()=>edit(),true)),
          el('small',kind==='schedule'?'PC time · '+catalog.zone+' · Missed runs are skipped.':
            kind==='profile'?'Runs when an event occurs. Requires the Remote service.':'Runs steps in order.'));
        if(!entries.length)list.append(el('small',kind==='launch'?'No saved apps.':'No entries yet.'));
        for(const item of entries){
          const op=(op,extra={})=>send({op,id:item.id,...extra});
          const controls=box('automation-controls');
          if(item.enabled&&['routine','launch'].includes(kind)){
            controls.append(button(kind==='launch'?'Launch':'Run',()=>{if(!item.risk||confirm('Run this disruptive action now?'))return op('run',{confirm:true});},true));
            if(kind==='routine')controls.append(button('Stop',()=>op('cancel')));
          }
          if(item.local&&kind==='launch'&&!item.enabled)
            controls.append(button('Enable and save',()=>confirm('Enable '+item.name+' if still installed?')&&op('save',{kind,name:item.name,app:item.app,enabled:true,register:true}),true));
          if(item.local&&kind!=='launch'){
            controls.append(button('Edit',()=>edit(item)));
            if(kind==='routine')controls.append(button('Duplicate',()=>edit({...item,id:undefined,name:item.name+' copy'})));
          }
          if((item.local||manager)&&item.enabled&&!item.registered&&['routine','launch'].includes(kind))
            controls.append(button('Save as action',()=>op('register')));
          if(item.enabled&&['profile','schedule'].includes(kind))controls.append(button('Disable',()=>op('disable')));
          controls.append(button('Delete',()=>{if(confirm('Delete '+item.name+'?'+(['routine','launch'].includes(kind)?' Its generated actions and shortcut assignments will be removed. Dependent automation will be paused.':'')))return op('remove');}));
          const block=box('automation-entry-copy',el('strong',item.name));
          if(!item.enabled)block.append(el('small','Disabled'));
          if(kind==='profile')block.append(el('small',state.events[item.event]+(item.targetName?' · '+item.targetName:' · Any')));
          if(item.steps.length)block.append(el('small',item.steps.map(s=>(s.delay?s.delay+'s → ':'')+s.name).join(' → ')));
          if(item.enabled&&item.nextText)block.append(el('small','Next · '+item.nextText));
          if(item.last)block.append(el('small',item.last+' · '+item.result));
          const row=box('automation-entry',block,controls);
          row.dataset.name=item.name.toLowerCase();
          if(kind==='launch')row.hidden=!row.dataset.name.includes(launcherPrefs.savedSearch.trim().toLowerCase());
          list.append(row);
        }
      }catch(error){page.replaceChildren(el('p',error.message));}
    }
    async function send(data){
      const result=await request(data);
      await load(result.message);
    }
    picker.onchange=()=>{
      if(root.dataset.editing&&!confirm('Discard this unsaved editor?')){picker.value=kind;return;}
      load();
    };
    function launcher(apps,saved){
      const search=input('search',launcherPrefs.search);
      search.placeholder='Search apps and games';
      const filter=select([['','Show All'],['App','Apps'],['Game','Steam games']],launcherPrefs.filter);
      const results=box('app-results automation-list');
      let limit=30;
      const draw=()=>{
        launcherPrefs.search=search.value;
        launcherPrefs.filter=filter.value;
        const rows=apps.filter(a=>(!filter.value||a.kind===filter.value)&&a.name.toLowerCase().includes(search.value.trim().toLowerCase()));
        results.replaceChildren(...rows.slice(0,limit).map(a=>{
          const alreadySaved=saved.some(s=>s.app===a.id||a.legacyIds?.includes(s.app));
          const controls=box('automation-controls',button('Launch',async()=>{
            if(confirm('Open '+a.name+' on the PC?'))out.textContent=(await request({op:'launch',app:a.id})).message;
          }));
          if(!alreadySaved)controls.append(button('Save as action',()=>send({op:'save',kind,name:a.name.slice(0,64),app:a.id,register:true}),true));
          return box('automation-entry',box('automation-entry-copy',el('strong',a.name),el('small',alreadySaved?'Saved':a.kind==='Game'?'Steam game':'App')),controls);
        }));
        if(!rows.length)results.append(el('p','No matching applications.'));
        if(rows.length>limit)results.append(button('Show more',()=>{limit+=30;draw();}));
      };
      filter.onchange=search.oninput=()=>{limit=30;draw();};
      page.append(stack(el('h3','Browse apps and games'),line(field('Search',search),field('Show',filter)),results));
      draw();
    }
    function edit(item={}){
      root.dataset.editing='true';
      const name=input('text',item.name);
      name.maxLength=64;
      const enabled=check('Enabled',item.enabled??true);
      const steps=(item.steps||[{id:'',delay:0}]).map(s=>({...s}));
      const sequence=stack();
      let available;
      const draw=()=>{
        available=state.actions.filter(a=>(kind!=='routine'||a.group!=='Routines') &&
          (kind!=='profile'||event.value!=='stream+'||a.safeAudio));
        sequence.replaceChildren(...steps.map((step,i)=>{
          const menu=select([['','Select an action'],...available.map(a=>[a.id,a.group+' · '+a.name+(a.risk?' ⚠':'')])],step.id);
          const full=el('small');
          const describe=()=>full.textContent=menu.value&&menu.selectedOptions[0].text.length>30?menu.selectedOptions[0].text:'';
          menu.onchange=()=>{step.id=menu.value;describe();};
          describe();
          const part=stack(field(kind==='routine'?'Step '+(i+1):'Action',menu),full);
          if(kind==='profile'&&event.value==='stream+')part.append(el('small','Only built-in audio actions can run during capture.'));
          if(step.id&&!menu.value)part.append(el('small','Unavailable. Choose another action.'));
          if(kind==='routine'){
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
      page.replaceChildren(el('h3',(item.id?'Edit ':'New ')+({routine:'routine',schedule:'scheduled action',profile:'automatic profile'})[kind]),field('Name',name));
      if(manager)page.dispatchEvent(new CustomEvent('bcm-reveal',{bubbles:true,detail:{focus:true}}));
      const repeat=select([['once','Once'],['daily','Daily'],['weekly','Weekly']],item.repeat);
      const date=input('date',item.date);
      const clock=input('time',item.time);
      const days=checks(['Mon','Tue','Wed','Thu','Fri','Sat','Sun'],(item.days||[]).map(String));
      if(kind==='schedule'){
        const day=field('Date',date);
        repeat.onchange=()=>{day.hidden=repeat.value!=='once';days.hidden=repeat.value!=='weekly';};
        repeat.onchange();
        page.append(el('small','PC time · '+state.zone),field('Repeat',repeat),day,days,field('Time',clock));
      }
      const event=select(Object.entries(state.events),item.event);
      const target=select([]);
      if(kind==='profile'){
        const group=field('Source',target);
        event.onchange=async()=>{
          const selected=event.value;
          draw();
          group.hidden=true;
          target.disabled=false;
          target.replaceChildren(new Option('Any',''));
          if(!/^(controller|game|audio)[+-]$/.test(selected))return;
          group.hidden=false;
          target.disabled=true;
          try{
            const data=await request({op:'targets',event:selected});
            if(event.value!==selected)return;
            for(const [k,v] of Object.entries(data.targets))target.add(new Option(v,k,false,k===item.target));
            if(item.target&&item.event===selected&&!target.value)target.add(new Option(item.targetName||'Saved source',item.target,true,true));
            target.disabled=false;
            group.hidden=false;
          }catch(error){out.textContent=error.message;}
        };
        page.append(field('When',event),group);
        event.onchange();
      }
      page.append(sequence);
      if(kind==='routine')page.append(line(button('Add step',()=>{if(steps.length<16){steps.push({id:'',delay:0});draw();if(manager)sequence.lastElementChild?.dispatchEvent(new CustomEvent('bcm-reveal',{bubbles:true,detail:{focus:true}}));}})));
      else page.append(enabled);
      draw();
      page.append(line(button(kind==='routine'?'Save as action':'Save',()=>{
        if(kind==='profile'&&target.disabled)throw Error('Wait for event sources or select the event again.');
        if(!name.value.trim()||!steps.length||steps.some(s=>!available.some(a=>a.id===s.id)))throw Error('Enter a name and select each action.');
        if(steps.some(s=>available.find(a=>a.id===s.id).risk)&&!confirm('Allow disruptive or custom actions to run without another prompt?'))return;
        const data={op:'save',id:item.id,kind,name:name.value,steps:steps.map(({id,delay})=>({id,delay})),enabled:kind==='routine'||enabled.firstChild.checked,register:kind==='routine',confirm:true};
        if(kind==='schedule')Object.assign(data,{repeat:repeat.value,date:date.value,time:clock.value,days:days.values().map(Number)});
        if(kind==='profile')Object.assign(data,{event:event.value,target:target.value});
        return send(data);
      },true),button('Cancel',()=>load())));
    }
    await load();
  }
  return {actions,desktop,metrics,monitor};
})();
