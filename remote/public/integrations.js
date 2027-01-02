// Same wizard in Manager's authenticated loopback page and Remote Settings.
globalThis.bcmIntegrations = function integrations(root, request, test, setup) {
  function element(tag,text='',className='') {
    const el=document.createElement(tag);
    el.textContent=text;
    el.className=className;
    return el;
  }
  function line(...items) {
    const el=element('div','','integration-row');
    el.append(...items);
    return el;
  }
  function button(label,fn,primary=false) {
    const el=element('button',label,'btn'+(primary?' primary':''));
    el.type='button';
    el.onclick=async()=>{
      el.disabled=true;
      status.textContent='';
      try {await fn();}
      catch (error) {bcmCompanion.showError(status,error.message || 'Check HTTPS and permissions.');}
      finally {el.disabled=false;}
    };
    return el;
  }
  function iconButton(label,icon,fn) {
    const control=button('',fn);
    control.title=label;
    control.setAttribute('aria-label',label);
    control.classList.add('compact-icon');
    control.replaceChildren(bcmCompanion.symbol(icon));
    return control;
  }
  function select(options,value) {
    const el=element('select');
    for (const [id,label] of options) el.add(new Option(label,id,false,id===value));
    return el;
  }
  function field(text,input) {
    const label=element('label',text+' ');
    label.append(input);
    return label;
  }
  const status=element('p','Loading…');
  status.setAttribute('role','status');
  const body=element('div','','integration-stack');
  root.replaceChildren(body,status);
  const platforms={
    'Apple Shortcuts':'Apple Shortcuts', Tasker:'Android automation (Tasker)', 'Generic HTTP':'Other HTTP client'
  };
  let current;
  async function load(data={op:'list'}) {
    const result=await request(data);
    if (!root.isConnected) return;
    current=result;
    status.textContent='';
    if (result.secret) return instructions(result.items.find(item=>item.id===result.key));
    overview();
    if(data.op!=='list')bcmCompanion.result(root,'Integration settings updated.');
  }
  function overview() {
    const {enabled,items,endpoints}=current;
    body.replaceChildren(element('p','Allow selected actions without opening Remote. Use a separate credential for each automation.'),
      element('p',endpoints.length?'HTTPS configured · '+endpoints.join(' · '):'Enable Local HTTPS or Tailscale HTTPS first.'));
    if (!endpoints.length) body.append(button('HTTPS setup',setup));
    const toggle=button(enabled?'Disable all integrations':'Enable External Integrations',async()=>{
      if (enabled && !await bcmCompanion.ask('Disable all integrations? External requests will stop working until you enable them again.')) return;
      if (!enabled && items.length && !await bcmCompanion.ask('Reactivate previously enabled integrations?')) return;
      return load({op:'global',enabled:!enabled});
    });
    toggle.hidden=current.localManager===false;
    toggle.disabled=!enabled && !endpoints.length;
    const tools=line();
    const ready=enabled && endpoints.length;
    if (ready) tools.append(button('Add integration',()=>edit(),true));
    tools.append(iconButton('Refresh','sync',()=>load()));
    body.append(line(tools,toggle));
    body.append(element('h3','Authorized integrations'));
    if (!items.length) body.append(element('p','No integrations here yet.'));
    for (const item of items) {
      const {id,enabled:active}=item;
      const date=t=>new Date(t*1000).toLocaleDateString();
      const controls=line(iconButton('Edit '+item.name,'edit',()=>edit(item)));
      if (ready && active) controls.append(iconButton('Rotate credential for '+item.name,'key',async()=>
        await bcmCompanion.ask('Replace this credential immediately? Update every task that uses it.') && load({op:'rotate',id})));
      controls.append(iconButton('Revoke '+item.name,'trash',async()=>
        await bcmCompanion.ask('Permanently revoke '+item.name+'? Its credential will stop working.') && load({op:'revoke',id})));
      const sw=element('input');
      sw.type='checkbox';
      sw.setAttribute('role','switch');
      sw.setAttribute('aria-label','Enable '+item.name);
      sw.checked=active;
      sw.disabled=!ready;
      sw.onchange=async()=>{
        sw.disabled=true;
        try {await load({op:'toggle',id,enabled:!active});}
        catch(error){sw.checked=active;bcmCompanion.showError(status,error.message);}
        finally {sw.disabled=!ready;}
      };
      const entry=element('article','','integration-entry');
      const title=element('div');
      title.append(element('strong',item.name),element('small',item.platform));
      entry.append(sw,title,controls,element('small','Created '+date(item.created)+' · Last used '+(item.used?date(item.used):'Never')));
      body.append(entry);
    }
  }
  function edit(item) {
    bcmCompanion.reveal(body);
    const platform=select(Object.entries(platforms),item?.platform);
    const name=element('input');
    name.maxLength=64;
    name.value=item?.name || '';
    const checks=new Map();
    const groups=new Map();
    name.placeholder='Living room controls';
    const fields=line(field('Application',platform),field('Integration name',name));
    fields.classList.add('integration-fields');
    body.replaceChildren(fields,element('strong','Choose permitted actions'),
      element('p','Only checked actions may run. Disruptive actions can interrupt your session without another prompt.'));
    for (const action of current.choices) {
      if (!groups.has(action.group)) {
        const group=element('details');
        group.append(element('summary',action.group));
        groups.set(action.group,group);
        body.append(group);
      }
      const check=element('input');
      check.type='checkbox';
      check.checked=item?.actions.includes(action.id) || false;
      checks.set(action.id,check);
      const label=element('label','','integration-row');
      label.append(check,action.name+(action.risk?' · Requires confirmation':''));
      groups.get(action.group).append(label);
    }
    if (item?.actions.some(id=>!checks.has(id))) body.append(element('p','Saving removes unavailable actions.'));
    body.append(line(button(item?'Save permissions':'Generate credential',async()=>{
      const actions=[...checks.keys()].filter(id=>checks.get(id).checked);
      if (!name.value.trim() || !actions.length) throw Error('Enter a name and choose at least one action.');
      const risks=current.choices.filter(a=>actions.includes(a.id) && a.risk);
      if (risks.length && !await bcmCompanion.ask('Allow execution without another prompt? '+risks.map(a=>a.name).join(', '))) return;
      return load({op:item?'edit':'create',id:item?.id,actions,platform:platform.value,name:name.value.trim(),confirm:!!risks.length});
    },true),button('Cancel',overview)));
  }
  function instructions(item) {
    bcmCompanion.reveal(body);
    const host=select(current.endpoints.map(e=>[e,e]));
    const actions=select(current.choices.filter(a=>item.actions.includes(a.id)).map(a=>[a.id,a.name]));
    const values=element('div','','integration-stack');
    function copy(label,text) {
      return button('Copy '+label,async()=>{
        await bcmCompanion.copyText(text);
        status.textContent='Copied '+label+'.';
      });
    }
    const render=()=>{
      values.replaceChildren();
      if(actions.options.length>1&&actions.selectedOptions[0]?.text.length>30)values.append(element('strong',actions.selectedOptions[0].text));
      const base=host.value+'/bcm/v1/integrations/';
      const url=base+'execute/'+actions.value;
      const auth='Bearer '+current.secret;
      const step=(text,...buttons)=>{
        const block=element('div','','setup-step');
        block.append(element('p',text),...buttons);
        values.append(block);
      };
      if (item.platform==='Apple Shortcuts') {
        step('1. In Shortcuts, create a shortcut. Add Get Contents of URL and paste the action URL into URL.',copy('action URL',url));
        step('2. Expand the action. Set Method to POST. Under Request Body, choose JSON and leave it empty.');
        step('3. Under Headers, add a new header. Type Authorization manually in the Key field. Copy the authorization value below and paste it into the Value field, including Bearer. Save the shortcut.',copy('authorization value',auth));
      } else if (item.platform==='Tasker') {
        step('1. In Tasker, create a task. Add Net → HTTP Request and select POST.');
        step('2. Paste this address into URL.',copy('action URL',url));
        step('3. Paste this line into Headers. Leave Body empty and save.',copy('header','Authorization: '+auth));
      }
      const advanced=element('details');
      const body=JSON.stringify({action:actions.value});
      advanced.append(element('summary','API details'),element('p','POST · '+base+'execute'),
        element('code',body),line(copy('endpoint',base+'execute'),copy('JSON body',body),
          copy('headers','Authorization: '+auth+'\nContent-Type: application/json'),copy('test URL',base+'test')),
        element('p','Send {} to the test URL. Keep certificate verification enabled.'));
      values.append(advanced);
    };
    actions.onchange=host.onchange=render;
    body.replaceChildren(element('strong',item.platform+' · '+item.name),element('p','3. Set up '+platforms[item.platform]),
      element('p','Save the credential securely now. It cannot be displayed again. Clear clipboard history after setup.'),
      ...(current.endpoints.length>1?[field('PC address',host)]:[]),...(actions.options.length===1?[element('strong',actions.selectedOptions[0].text)]:[field('Action',actions)]),values,
      line(button('Test connection',async()=>{
        await test(host.value,current.secret);
        status.textContent='Authentication succeeded. Test from the automation app too.';
      }),button('Done',()=>{current.secret=null;overview();},true)));
    render();
  }
  load().catch(error=>{status.textContent=error.message;});
};
