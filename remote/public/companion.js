// Shared Manager and Remote components. Transport and authority stay with the host.
globalThis.bcmCompanion = (()=>{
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
  function actionPicker(getChoices,initialId,onSelect,labelText='Action',emptyLabel='Select an action or routine'){
    const search=input('search','');
    search.placeholder='Filter actions or routines';
    const menu=el('select');
    const hint=el('small');
    let selected=initialId||'';
    const fill=()=>{
      const q=search.value.trim().toLowerCase();
      const all=getChoices();
      const filtered=all.filter(a=>!q||(a.group+' '+a.name+' '+(a.id||'')).toLowerCase().includes(q));
      const hasSelected=selected&&filtered.some(a=>a.id===selected);
      const next=hasSelected?selected:(q&&filtered.length?filtered[0].id:'');
      const opts=filtered.length
        ?[new Option(emptyLabel,''),...filtered.map(a=>new Option(a.group+' · '+a.name+(a.risk?' (confirmation required)':''),a.id))]
        :[new Option('No matching actions or routines','')];
      menu.replaceChildren(...opts);
      menu.value=next;
      if(next!==selected){selected=next;onSelect?.(next);}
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
    let state,kind=initial,serial=0;
    const refreshBtn=button('Refresh',()=>{if(!root.dataset.editing||confirm('Discard this unsaved editor?'))return load();});
    const picker=manager?null:select(Object.entries(names),initial);
    let tabBar=null,tabButtons=[];
    const syncTabs=()=>{
      if(!manager)return;
      for(const btn of tabButtons){
        const active=btn.dataset.automationTab===kind;
        btn.setAttribute('aria-selected',String(active));
        btn.tabIndex=active?0:-1;
      }
    };
    if(manager){
      tabBar=box('subtabs automation-subtabs');
      tabBar.setAttribute('role','tablist');
      tabBar.setAttribute('aria-label','Apps and automation sections');
      tabButtons=Object.entries(names).map(([key,label])=>{
        const btn=el('button',label);
        btn.type='button';
        btn.dataset.automationTab=key;
        btn.setAttribute('role','tab');
        btn.onclick=()=>{
          if(key===kind)return;
          if(root.dataset.editing&&!confirm('Discard this unsaved editor?'))return;
          kind=key;
          syncTabs();
          load();
        };
        return btn;
      });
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
    }
    root.classList.add('tool-host');
    root.replaceChildren(stack(box('tool-line automation-toolbar',manager?tabBar:field('Tools',picker),refreshBtn),page,out));
    const launcherPrefs={search:'',filter:'',savedSearch:''};
    async function load(message=''){
      const id=++serial;
      if(!manager)kind=picker.value;
      else syncTabs();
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
        }else page.prepend(line(button('Add '+({routine:'routine',profile:'automation',schedule:'schedule'})[kind],()=>edit(),true)),
          el('small',kind==='schedule'?'PC time · '+catalog.zone+' · Missed runs are skipped.':
            kind==='profile'?'Runs when a system or wake event occurs.':'Runs steps in order.'));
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
          if(kind==='profile'){
            const triggerText=state.events[item.event]||item.event;
            const targetText=item.targetName?' · '+item.targetName:(WAKE_EVENTS.has(item.event)?'':' · Any');
            const extras=[];
            if(item.modeFilter&&item.modeFilter!=='any')extras.push(item.modeFilter==='game'?'Game Mode only':'Desktop Mode only');
            if(item.executionDelay>0)extras.push(item.executionDelay+'s delay');
            block.append(el('small',triggerText+targetText+(extras.length?' · '+extras.join(' · '):'')));
          }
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
    if(picker)picker.onchange=()=>{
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
          const picker=actionPicker(()=>available,step.id,id=>{step.id=id;},kind==='routine'?'Step '+(i+1):'Action','Select an action or routine');
          const part=stack(picker.wrap);
          if(kind==='profile'&&event.value==='stream+')part.append(el('small','Only built-in audio actions can run during capture.'));
          if(step.id&&!picker.value())part.append(el('small','Unavailable. Choose another action.'));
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
      page.replaceChildren(el('h3',(item.id?'Edit ':'New ')+({routine:'routine',schedule:'scheduled action',profile:'automation'})[kind]),field('Name',name));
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
      const wakeTargetWrap=stack();
      wakeTargetWrap.hidden=true;
      let wakeTargetBoxes=[];
      const modeFilter=select(MODE_FILTERS,item.modeFilter||'any');
      const execDelay=select(DELAY_CHOICES.map(([v,l])=>[String(v),l]),String(item.executionDelay||0));
      const wakeAdv=details('Advanced Options',field('Only run in',modeFilter),field('Execution delay',execDelay));
      wakeAdv.hidden=true;
      if(kind==='profile'){
        const group=field('Source',target);
        event.onchange=async()=>{
          const selected=event.value;
          const isWake=WAKE_EVENTS.has(selected);
          const needsWakeControllers=selected==='wake-selected'||selected==='wake-none-selected';
          draw();
          group.hidden=true;
          wakeTargetWrap.hidden=!needsWakeControllers;
          wakeAdv.hidden=!isWake;
          target.disabled=false;
          target.replaceChildren(new Option('Any',''));
          if(needsWakeControllers){
            wakeTargetWrap.replaceChildren(el('small','Loading controllers…'));
            wakeTargetBoxes=[];
            try{
              const data=await request({op:'targets',event:selected});
              if(event.value!==selected)return;
              const savedIds=new Set(Array.isArray(item.targets)?item.targets:(item.target?[item.target]:[]));
              const known={...data.targets};
              for(const id of savedIds)if(!known[id])known[id]=(item.targetNames?.[id]||id)+' (disconnected)';
              const entries=Object.entries(known);
              if(!entries.length){
                wakeTargetWrap.replaceChildren(el('small','No controllers found. Connect a controller or check its classification in Devices & Wake.'));
              }else{
                wakeTargetWrap.replaceChildren(el('strong','Allowed Controllers'),...entries.map(([k,v])=>{
                  const row=check(v,savedIds.has(k));
                  row.firstChild.value=k;
                  wakeTargetBoxes.push(row.firstChild);
                  return row;
                }));
              }
            }catch(error){out.textContent=error.message;}
            return;
          }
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
        page.append(field('When',event),group,wakeTargetWrap,wakeAdv);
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
        if(kind==='profile'){
          if(WAKE_EVENTS.has(event.value)){
            const chosen=wakeTargetBoxes.filter(b=>b.checked).map(b=>b.value);
            if((event.value==='wake-selected'||event.value==='wake-none-selected')&&!chosen.length)
              throw Error('Select at least one controller for this wake trigger.');
            Object.assign(data,{event:event.value,targets:chosen,modeFilter:modeFilter.value,executionDelay:Number(execDelay.value)||0});
          }else Object.assign(data,{event:event.value,target:target.value});
        }
        return send(data);
      },true),button('Cancel',()=>load())));
    }
    await load();
  }

  async function wakeAutomations(root,request,opts={}){
    const out=el('output');
    out.setAttribute('role','status');
    const body=stack();
    root.classList.add('tool-host');
    root.replaceChildren(body,out);
    let state,serial=0;
    const wakeOnly=ev=>WAKE_EVENTS.has(ev);
    async function load(message=''){
      const id=++serial;
      body.replaceChildren(el('p','Loading wake automations…'));
      try{
        const catalog=await request({op:'list'});
        if(id!==serial)return;
        state=catalog;
        out.textContent=message;
        const entries=state.items.filter(item=>item.kind==='profile'&&wakeOnly(item.event));
        const headBtns=[button('Add Automation',()=>edit(),true)];
        if(typeof opts.onManageAll==='function')headBtns.push(button('Manage all automations',opts.onManageAll));
        const list=box('automation-list');
        if(!entries.length){
          list.append(el('small','No wake automations yet. Add one to run an action or routine after the PC resumes from sleep.'));
        }
        for(const item of entries){
          const op=(opName,extra={})=>send({op:opName,id:item.id,...extra});
          const controls=box('automation-controls',
            button('Edit',()=>edit(item)),
            item.enabled?button('Disable',()=>op('disable')):button('Enable',()=>{
              const risky=item.risk||item.steps.some(step=>state.actions.find(action=>action.id===step.id)?.risk);
              if(risky&&!confirm('Allow this disruptive or custom action to run automatically after wake?'))return;
              return op('save',{
                kind:'profile',name:item.name,event:item.event,targets:item.targets||[],
                modeFilter:item.modeFilter||'any',executionDelay:item.executionDelay||0,
                steps:item.steps.map(s=>({id:s.id,delay:s.delay||0})),enabled:true,confirm:Boolean(risky)
              });
            }),
            button('Delete',()=>{if(confirm('Delete wake automation "'+item.name+'"?'))return op('remove');}));
          const trig=state.events[item.event]||item.event;
          const extras=[];
          if(item.targetName)extras.push(item.targetName);
          if(item.modeFilter&&item.modeFilter!=='any')extras.push(item.modeFilter==='game'?'Game Mode':'Desktop Mode');
          if(item.executionDelay>0)extras.push(item.executionDelay+'s delay');
          const stepSummary=item.steps.map(s=>s.name).join(' → ');
          const block=box('automation-entry-copy',
            el('small',trig+(extras.length?' · '+extras.join(' · '):'')),
            stepSummary?el('small','Run: '+stepSummary):el('small','No action selected'));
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
      const name=input('text',item.name||'');
      name.maxLength=64;
      const wakeEntries=Object.entries(state.events).filter(([k])=>wakeOnly(k));
      const event=select(wakeEntries,item.event||'wake-any');
      const targetWrap=stack();
      let targetBoxes=[];
      const picker=actionPicker(()=>state.actions,item.steps?.[0]?.id||'',null,'Run (Action or Routine)','Select an action or routine');
      const modeFilter=select(MODE_FILTERS,item.modeFilter||'any');
      const execDelay=select(DELAY_CHOICES.map(([v,l])=>[String(v),l]),String(item.executionDelay||0));
      const adv=details('Advanced Options',field('Only run in',modeFilter),field('Execution delay',execDelay));
      const enabled=check('Enabled',item.enabled??true);
      const loadTargets=async()=>{
        const sel=event.value;
        const needs=sel==='wake-selected'||sel==='wake-none-selected';
        targetWrap.hidden=!needs;
        targetBoxes=[];
        if(!needs)return;
        targetWrap.replaceChildren(el('small','Loading controllers…'));
        try{
          const data=await request({op:'targets',event:sel});
          if(event.value!==sel)return;
          const saved=new Set(Array.isArray(item.targets)?item.targets:[]);
          const known={...data.targets};
          for(const tid of saved)if(!known[tid])known[tid]=(item.targetNames?.[tid]||tid)+' (disconnected)';
          const list=Object.entries(known);
          if(!list.length){
            targetWrap.replaceChildren(el('small','No controllers found. Connect a controller or check its classification in Devices & Wake.'));
          }else{
            targetWrap.replaceChildren(el('strong','Select Controllers'),...list.map(([k,v])=>{
              const row=check(v,saved.has(k));
              row.firstChild.value=k;
              targetBoxes.push(row.firstChild);
              return row;
            }));
          }
        }catch(error){out.textContent=error.message;}
      };
      event.onchange=loadTargets;
      loadTargets();
      body.replaceChildren(
        el('h4',(item.id?'Edit':'New')+' Wake Automation'),
        field('Name',name),
        field('When',event),
        targetWrap,
        picker.wrap,
        adv,
        enabled,
        line(button('Save',()=>{
          const chosenAction=picker.value();
          if(!name.value.trim()||!chosenAction)throw Error('Enter a name and select an action or routine.');
          const chosen=targetBoxes.filter(b=>b.checked).map(b=>b.value);
          if((event.value==='wake-selected'||event.value==='wake-none-selected')&&!chosen.length)
            throw Error('Select at least one controller for this trigger.');
          const act=state.actions.find(a=>a.id===chosenAction);
          if(act?.risk&&!confirm('Allow this disruptive or custom action to run automatically after wake?'))return;
          return send({
            op:'save',id:item.id,kind:'profile',name:name.value,event:event.value,
            targets:chosen,modeFilter:modeFilter.value,executionDelay:Number(execDelay.value)||0,
            steps:[{id:chosenAction,delay:0}],enabled:enabled.firstChild.checked,confirm:true
          });
        },true),button('Cancel',()=>load()))
      );
    }
    await load();
  }
  return {actions,wakeAutomations,desktop,metrics,monitor};
})();
