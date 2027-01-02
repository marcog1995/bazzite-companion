const panelNames={media:'Media Controls',favorites:'Favorites',quick:'Quick Access',status:'PC Status',game:'Steam Status'};

export function dashboardLayout(pc) {
  const saved=pc?.dashboardLayout || {};
  const keys=Object.keys(panelNames);
  const valid=key=>keys.includes(key);
  let order,hidden;
  if (Array.isArray(saved.order)) {
    order=[...new Set([...saved.order.filter(valid),...keys])];
    hidden=Array.isArray(saved.hidden)?saved.hidden.filter(valid):[];
  } else {
    order=saved.quickFirst?['quick','favorites']:['favorites','quick'];
    order.splice(saved.mediaPosition ?? 0,0,'media');
    hidden=saved.nowPlaying===false?['media']:[];
  }
  for (const id of ['status','game']){
    if(!saved.order?.includes(id)&&!hidden.includes(id))hidden.push(id);
    if(!order.includes(id))order.push(id);
  }
  const metrics=saved.metrics||['cpu','gpu','memory','storage','uptime'];
  return {order,hidden,metrics,split:['equal','wide','narrow'].includes(saved.split)?saved.split:'stack'};
}

function applyLayout(container,layout) {
  container.dataset.split=layout.split;
  const children=[...container.children];
  let index=0;
  for (const key of layout.order) {
    const element=children.find(el=>el.dataset.panel===key);
    if (!element) continue;
    if (element!==container.children[index]) container.insertBefore(element,container.children[index]);
    index++;
  }
}

function editDashboard(pc,h) {
  let draft=dashboardLayout(pc);
  const list=node('div',{class:'panel-order'});
  const preview=node('div',{class:'dash-panels layout-preview','aria-label':'Layout preview'});
  const split=select([['stack','Stacked'],['equal','Equal widths'],['wide','Wider first panel'],
    ['narrow','Wider second panel']],draft.split);
  const available=key=>!['media','status','game'].includes(key)||pc.scopes.includes('control')||key==='game'&&pc.scopes.includes('steam-view');
  const refresh=()=>{
    split.value=draft.split;
    const visible=draft.order.filter(key=>available(key)&&!draft.hidden.includes(key));
    preview.replaceChildren(...visible.map(key=>node('strong',{'data-panel':key},panelNames[key])));
    applyLayout(preview,draft);
  };
  const render=focus=>{
    const keys=draft.order.filter(available);
    list.replaceChildren(...keys.map((key,index)=>{
      const name=panelNames[key];
      const [label,toggle]=check(name,!draft.hidden.includes(key));
      toggle.onchange=()=>{
        draft.hidden=toggle.checked?draft.hidden.filter(item=>item!==key):[...draft.hidden,key];
        refresh();
      };
      const move=direction=>{
        const other=keys[index+direction];
        const control=button(direction<0?'↑':'↓',()=>{
          const a=draft.order.indexOf(key),b=draft.order.indexOf(other);
          [draft.order[a],draft.order[b]]=[other,key];
          render(key);
        },{disabled:!other});
        control.setAttribute('aria-label','Move '+name+(direction<0?' up':' down'));
        return control;
      };
      const entry=node('div',{'data-layout':key},label,move(-1),move(1));
      if(key==='status'){
        const config=bcmCompanion.metrics(draft.metrics,values=>draft.metrics=values);
        config.style.gridColumn='1/-1';
        config.hidden=!toggle.checked;
        toggle.addEventListener('change',()=>config.hidden=!toggle.checked);
        entry.append(config);
      }
      return entry;
    }));
    refresh();
    if (focus) list.querySelector('[data-layout="'+focus+'"] input').focus();
  };
  split.onchange=()=>{draft.split=split.value;refresh();};
  const editor=node('dialog',{class:'card preferences','aria-label':'Dashboard layout'},
    node('h2',{},'Dashboard layout'),list,field('Arrangement',split),preview,
    notice('Panels stack on narrow screens. Empty panels stay hidden.'),
    row(button('Save',async()=>{if(await h.appearance(pc.id,{dashboardLayout:draft}))editor.close();},{kind:'primary'}),
      button('Cancel',()=>editor.close()),button('Reset to default',()=>{draft=dashboardLayout();render();})));
  render();
  showDialog(editor);
}

function navigationSettings(pc,state,h,current) {
  const pages=navigationChoices(pc,state,state.streaming);
  const hidden=new Set(pc.hiddenSections || []);
  const eligible=menuPages(pages).filter(id=>!pages[id].essential);
  const key=JSON.stringify(eligible);
  if (current?.dataset.pages===key) return current;
  const choices=eligible.map(id=>{
    const [label,toggle]=check(pages[id].name,!hidden.has(id));
    settingsDraft(toggle);
    toggle.dataset.section=id;
    return label;
  });

  const editor=node('details',{class:'card settings-group',id:'navigation-settings','data-pages':key,hidden:choices.length?null:''},
    node('summary',{},node('h2',{},'Navigation Menu')),notice('Choose which pages appear in the menu. Quick Access stays available.'),
    node('div',{class:'navigation-options'},choices),
    button('Save menu',async()=>{
      const next=new Set(hidden);
      for (const input of editor.querySelectorAll('input[data-section]')) {
        if (input.checked) next.delete(input.dataset.section);
        else next.add(input.dataset.section);
      }
      if(await h.appearance(pc.id,{hiddenSections:[...next]})) {
        for (const input of editor.querySelectorAll('input[data-section]'))
          input.defaultChecked=!next.has(input.dataset.section);
        editor.open=settingsHaveDrafts(editor);
      }
    },{kind:'primary'}));
  return editor;
}

function editQuickAccess(pcId, selected, pages, h) {
  let available=Object.keys(pages);
  const order = [...new Set(selected)];
  let saving=false;
  const list = node('div',{class:'quick-grid'});
  const preview=node('div',{class:'quick','aria-label':'Quick Access preview'});
  const ordered=node('div',{class:'quick-order','aria-label':'Dashboard order'});
  const render = focusKey => {
    const enabled = order.filter(key => available.includes(key));
    preview.replaceChildren(...enabled.map(key=>{
      const entry=pages[key];
      return node('div',{class:'quick-link','data-span':entry.span},icon(entry.icon || key),node('span',{},entry.name),
        entry.inline && node('input',{type:'range',disabled:true,'aria-label':entry.name}));
    }));
    ordered.replaceChildren(...enabled.map((key,index)=>{
      const move=direction=>{
        const first=order.indexOf(key),second=order.indexOf(enabled[index+direction]);
        [order[first],order[second]]=[order[second],order[first]];
        render(key);
        ordered.querySelector('[data-quick-order="'+CSS.escape(key)+'"] button:not([disabled])')?.focus({preventScroll:true});
      };
      return node('div',{class:'item quick-order-row','data-quick-order':key},icon(pages[key].icon||key),node('span',{},pages[key].name),
        button('',()=>move(-1),{symbol:'up',disabled:index===0,'aria-label':'Move '+pages[key].name+' up'}),
        button('',()=>move(1),{symbol:'down',disabled:index===enabled.length-1,'aria-label':'Move '+pages[key].name+' down'}));
    }));
    list.replaceChildren(...['Application Menus','Action Categories','Quick Controls'].map(group=>{
      const choices=available.filter(key=>pages[key].group===group);
      if(!choices.length)return null;
      return node('section',{class:'stack quick-catalog-group'},node('h3',{},group),choices.map(key=>{
        const [label,toggle]=check(pages[key].name,order.includes(key));
        toggle.onchange=()=>{
          if(toggle.checked)order.push(key);
          else order.splice(order.indexOf(key),1);
          render(key);
        };
        return node('div',{class:'item quick-choice-row','data-quick-choice':key},icon(pages[key].icon||key),label);
      }));
    }).filter(Boolean));
    if(focusKey)list.querySelector('[data-quick-choice="'+CSS.escape(focusKey)+'"] input')?.focus({preventScroll:true});
  };
  const editor = node('dialog',{id:'quick-editor','data-pc':pcId,class:'card','aria-label':'Edit Quick Access'},
    node('h2',{},'Edit Quick Access'),node('div',{class:'quick-scroll'},
      node('details',{},node('summary',{},'Preview'),preview),node('h3',{},'Dashboard order'),ordered,node('h3',{},'Choose shortcuts'),list),row(button('Save',async event => {
      if(saving)return;
      saving=true;
      const submit=event.currentTarget;
      submit.disabled=true;
      try {if(await h.quick(pcId,[...order]))editor.close();}
      finally {saving=false;submit.disabled=false;}
    },{kind:'primary'}),button('Cancel',() => editor.close())));
  editor.refreshChoices = next => {
    if (equal(pages,next)) return;
    pages=next;
    available=Object.keys(next);
    render(document.activeElement?.closest('[data-quick-choice]')?.dataset.quickChoice);
  };
  render();
  showDialog(editor);
}
