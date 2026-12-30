// Run inside both WebKit applications. Exercise native disclosure timing and nested scroll ownership.
const catalog=document.createElement('div');
document.body.append(catalog);
try{
  const description=document.getElementById('screenDescription');
  if(description&&!Array.from(description.labels).some(label=>label.textContent==='Profile description'))
    throw Error('Display profile description needs a label');
  const {streaming,'start-streaming':start,'display-actions':displayPath}=bcmCompanion.paths;
  if(!streaming||start!==streaming+' M12 7l5 3-5 3Z'||displayPath===start||displayPath===streaming)
    throw Error('Streaming page, direct start and Display Actions must be distinct');
  if(bcmCompanion.timerMinutes.join(',')!=='15,30,60,90,120')throw Error('Shared Sleep Timer choices');
  const pad={classification:'Controller',connection:'Wireless',receiverId:'puck'};
  if(!bcmCompanion.physicalController(pad)||bcmCompanion.physicalController({...pad,steamReceiver:true})||
      bcmCompanion.physicalController({...pad,connection:'Wireless receiver'}))throw Error('Receiver selection');
  const low=bcmCompanion.isLowBattery;
  if(!low({capacity:15})||!low({capacity:0})||low({capacity:16})||low({capacity:null})||
     low({capacity:-1})||low({capacity:1,status:'Charging'}))throw Error('Battery warning threshold');
  const pair={buttons:['A','B']}, triple={buttons:['B','X','A']};
  if(bcmCompanion.chordOverlapWarnings([pair,triple]).length!==1||
     bcmCompanion.chordOverlapWarnings([pair,{...triple,enabled:false}]).length)throw Error('Controller overlaps');
  const quickSymbols=['actions','file-transfer','start-streaming'].map(name=>bcmCompanion.symbol(name).querySelector('path').getAttribute('d'));
  if(quickSymbols.some(path=>!path)||new Set(quickSymbols).size!==quickSymbols.length)throw Error('Shared Actions and File Transfer symbols');
  const types=['Controller','Mouse','Keyboard','Wireless Receiver','Audio Device','Uncategorized'];
  const icons=types.map(deviceTypeOverride=>bcmCompanion.deviceSymbol({classification:'Controller',deviceTypeOverride}).outerHTML);
  if(new Set(icons).size!==types.length||icons.at(-1)!==bcmCompanion.deviceSymbol({}).outerHTML)throw Error('Device icon classification');
  if(icons[2]===bcmCompanion.symbol('shortcuts').outerHTML||icons[2]!==bcmCompanion.symbol('hardware-keyboard').outerHTML)
    throw Error('Hardware keyboard symbol');
  const deviceCatalog={events:{'wake-any':'Device connects','wake-none':'No device connects',wake:'Every wake'},
    deviceTypes:{any:'Any device type',Mouse:'Mouse',Keyboard:'Keyboard'},actions:[],items:[]};
  await bcmCompanion.wakeAutomations(catalog,async data=>data.op==='targets'?
    {targets:data.deviceType==='Mouse'?{mouse:'Pointer'}:{keyboard:'Keys'}}:deviceCatalog);
  [...catalog.querySelectorAll('button')].find(b=>b.textContent==='Add automation').click();
  const [cycle,when,filterMode,deviceType]=catalog.querySelectorAll('select');
  if(cycle.value!=='wake'||cycle.querySelector('option:disabled')?.text!=='— Startup & Wake —')throw Error('Missing wake group');
  when.value='wake-any';await when.onchange();
  filterMode.value='selected';await filterMode.onchange();
  deviceType.value='Mouse';await deviceType.onchange();
  if(!catalog.querySelector('input[value=mouse]')||catalog.querySelector('input[value=keyboard]'))throw Error('Wake device filter');
  filterMode.value='type';when.value='wake-none';await when.onchange();
  if(deviceType.parentElement.hidden||catalog.querySelector('input[value=mouse]')?.closest('.tool-stack')?.hidden===false)throw Error('Unexpected wake source');
  when.value='wake';await when.onchange();
  if(!deviceType.parentElement.hidden)throw Error('Every wake filter');
  for(const width of [360,1040]){
    catalog.style.width=width+'px';
    for(const detection of ['wake','wake-any','wake-none']){
      when.value=detection;await when.onchange();
      if(when.getBoundingClientRect().width>width||cycle.getBoundingClientRect().width>width||
         filterMode.parentElement.hidden!==(detection==='wake'))throw Error('Wake editor sizing or visibility');
    }
  }
  catalog.style.removeProperty('width');
  const clickTool=label=>[...catalog.querySelectorAll('button')].find(b=>b.textContent===label).onclick();
  const saves=[];
  const requestTool=async data=>{
    if(data.op==='save'){saves.push(data);return {message:'Saved'};}
    if(data.op==='targets')return {targets:{a:'First pad',b:'Second pad'}};
    return {...deviceCatalog,zone:'UTC',deviceTypes:{any:'Any device',Controller:'Controller'},
      actions:[{id:'switch',name:'Switch to Game Mode',transition:'game',group:'Session'},
               {id:'volume',name:'Volume',group:'Audio'}]};
  };
  await bcmCompanion.wakeAutomations(catalog,requestTool);
  await clickTool('Game Mode Switch');
  const [,,filter,category]=catalog.querySelectorAll('select');
  if(category.value!=='Controller')throw Error('Missing preset filter');
  filter.value='selected';await filter.onchange();
  for(const key of ['a','b'])catalog.querySelector('input[value='+key+']').click();
  await clickTool('Add step');
  const chooseVolume=()=>{const menu=[...catalog.querySelectorAll('.tool-entry select')].at(-1);menu.value='volume';menu.onchange();};
  chooseVolume();
  await clickTool('↓');
  await clickTool('Save');
  if(saves[0]?.steps.map(s=>s.id).join()!=='volume,switch'||saves[0].targets.join()!=='a,b'||
      saves[0].event!=='wake-selected'||saves[0].modeFilter!=='desktop')throw Error('Preset sequence lost');
  await bcmCompanion.actions(catalog,requestTool,'schedule');
  for(const clock of ['12:30','930','9:30','09:30']){
    await clickTool('Add schedule');
    catalog.querySelector('input').value='Timer';
    const repeat=catalog.querySelector('select');repeat.value='daily';repeat.onchange();
    const time=catalog.querySelector('input[placeholder="HH:MM"]');
    if(!catalog.querySelector('input[type=date]').value)throw Error('Missing date');
    time.value=clock;
    chooseVolume();
    await clickTool('Save');
    if(saves.at(-1)?.time!==(clock==='12:30'?clock:'09:30'))throw Error('Schedule time lost');
  }
  const rule={id:'wake-1',kind:'profile',event:'game+',target:'2',enabled:true,local:true,name:'Play',
    history:[{at:'Today',result:'Completed'}],steps:[{id:'one',name:'Mute',delay:2}]};
  let revision=0;
  let checkedRule;
  const getRule=async data=>data.op==='validate'?(checkedRule=data,{message:'Checked'}):
    data.op==='save'?(Object.assign(rule,data),{message:'Saved'}):['targets','sources'].includes(data.op)?{targets:{1:'Game 10',2:'game 2'}}:
    {items:[rule],catalogVersion:String(revision),events:{'game+':'Steam game started','app+':'Application Started',desktop:'Desktop Mode Entered',
        wake:'Always','device+':'Device Connected','remote+':'Remote Device Connected','network+':'Network Connected'},
      conditions:{running:'Steam game is running',time:'Time is within range'},actions:[{id:'one',name:'Mute',group:'Audio'}]};
  await bcmCompanion.actions(catalog,getRule,'profile');
  const folded=catalog.querySelectorAll('details[data-key]');
  if(folded.length!==2||[...folded].some(d=>d.open))throw Error('Compact automation details');
  folded[0].open=true;
  revision++;
  await catalog.refreshCatalog();
  if(!catalog.querySelector('details[data-key]').open)throw Error('Lost open automation');
  await clickTool('Edit');
  const grouped=catalog.querySelector('select');
  if(grouped.querySelectorAll('option:disabled').length!==6||grouped.value!=='game+'||
     grouped.querySelector('option[value="idle+"]'))throw Error('When groups and supported events');
  const choices=[...grouped.options].filter(o=>!o.disabled);
  if(new Set(choices.map(o=>o.value)).size!==choices.length||
     choices.some(o=>!o.value)||grouped.querySelectorAll('option:disabled:checked').length)throw Error('Invalid event menu');
  await clickTool('Add condition');
  await clickTool('Add subgroup');
  const gameSource=[...catalog.querySelectorAll('select')].find(s=>s.options[0]?.text==='Any Game');
  if(gameSource?.value!=='2'||gameSource.options[1].text!=='game 2')throw Error('Natural title order or selection lost');
  const conditions=[...catalog.querySelectorAll('select')].filter(s=>s.options[0]?.text==='Choose condition');
  if(conditions.length!==2)throw Error('Condition group');
  conditions[0].value='time';conditions[0].onchange();
  if(catalog.querySelectorAll('input[type=time]').length!==2)throw Error('Time range fields');
  if(conditions[0].querySelectorAll('option:disabled').length!==2)throw Error('Condition categories');
  let validationError;
  catalog.addEventListener('bcm-result',event=>{validationError=event.detail.error&&event.detail.message;},{once:true});
  await clickTool('Check sequence');
  if(checkedRule||!validationError?.includes('Choose a condition'))throw Error('Incomplete subgroup accepted');
  const nested=catalog.querySelector('.rule-subgroup');
  const nestedAdd=[...nested.querySelectorAll('button')].find(b=>b.textContent==='Add condition');
  await nestedAdd.onclick();
  if(!nestedAdd.hidden||nested.querySelectorAll('.rule-row').length!==2)throw Error('Subgroup limit');
  for(const menu of nested.querySelectorAll('select[aria-label="Condition"]')){
    menu.value='time';menu.onchange();
  }
  await clickTool('Any (OR)');
  await clickTool('Check sequence');
  if(checkedRule?.conditions.match!=='any'||checkedRule.conditions.items[1].match!=='all'||
     checkedRule.conditions.items[1].items.length!==2)throw Error('Independent group logic');
  nested.querySelector('[aria-label="Remove condition"]').click();
  if(nestedAdd.hidden||nested.querySelectorAll('.rule-row').length!==1)throw Error('Wrong condition removed');
  await clickTool('Save');
  await clickTool('Edit');
  if(!catalog.querySelector('[aria-label="Main group logic"] [value="any"][aria-pressed=true]')||
     catalog.querySelectorAll('.rule-subgroup .rule-row').length!==1)throw Error('Saved subgroup lost');
  catalog.querySelector('.rule-subgroup [aria-label="Remove condition"]').click();
  if(catalog.querySelector('.rule-subgroup')||catalog.querySelectorAll('.rule-row').length!==1)throw Error('Empty subgroup retained');
  await clickTool('Cancel');
  const routine={id:'routine-a',name:'Morning',kind:'routine',enabled:true,local:true,registered:true,steps:[]};
  const transitions=[];
  await bcmCompanion.actions(catalog,async data=>{
    if(['enable','disable'].includes(data.op)){
      transitions.push(data.op);
      routine.enabled=data.op==='enable';
      return {message:'Saved'};
    }
    return {items:[routine],actions:[],events:{}};
  },'routine');
  for(const label of ['Disable','Enable']){
    const button=[...catalog.querySelectorAll('button')].find(b=>b.textContent===label);
    if(!button)throw Error('Missing '+label);
    button.click();
    await new Promise(resolve=>setTimeout(resolve,0));
  }
  if(transitions.join()!=='disable,enable'||!routine.enabled)throw Error('Activation cycle');
  const app={id:'a',kind:'Game',name:'Portal 2'};
  let items=[{...app,kind:'launch',id:'pin',app:'a',steps:[],enabled:true,trace:['launch'],history:[{result:'Completed',at:'Today'}]}];
  await bcmCompanion.actions(catalog,async()=>({apps:[app],items}),'launch',false,true);
  if(catalog.querySelector('details')||catalog.textContent.includes('launch'))throw Error('Quick launcher history or duplicate label');
  if(!catalog.querySelector('.app-symbol svg')||new Set(['launcher','timer','select-display','displays','display-actions'].map(k=>bcmCompanion.paths[k])).size!==5)throw Error('Shared tool symbols');
  const groups=bcmCompanion.actionGroups([{id:'audio',entries:[{id:'one'}]},{id:'displays',entries:[{id:'legacy',command:'/display-profiles audio-list'}]}]);
  if(groups.length!==1||groups[0].entries[1]?.id!=='legacy')throw Error('Lost audio command identity');
  app.icon='data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=';
  await bcmCompanion.actions(catalog,async()=>({apps:[app],items}),'launch',!!document.getElementById('miniPanel'),true);
  for(let i=0;i<50&&!catalog.querySelector('.app-symbol img');i++)await new Promise(resolve=>setTimeout(resolve,20));
  if(!catalog.querySelector('.app-symbol img')?.naturalWidth)throw Error('Local launcher image missing');
  const inventory={display:[{id:'one',label:'Monitor',available:true}]};
  const form=bcmCompanion.deviceForm(inventory,()=>{},async()=>inventory);
  const display=form.querySelector('select');
  display.value='one';display.onchange();
  await form.querySelector('button:last-child').onclick();
  if(display===form.querySelector('select')||form.querySelector('select').value!=='one')throw Error('Refresh lost selection');
  const type=catalog.querySelector('[aria-label=Type]'),search=catalog.querySelector('input');
  type.dispatchEvent(new PointerEvent('pointerdown',{bubbles:true}));
  type.focus({preventScroll:true});
  if(getComputedStyle(type).outlineStyle!=='none')throw Error('Pointer left a launcher focus outline');
  type.dispatchEvent(new KeyboardEvent('keydown',{key:'Tab',bubbles:true}));
  if(type.matches(':focus-visible')&&parseFloat(getComputedStyle(type).outlineOffset)>-2)
    throw Error('Launcher keyboard outline extends outside the filter');
  type.blur();
  for(const scope of ['saved','all']){
    const section=catalog.querySelector('[aria-label=Applications]');
    section.value=scope;section.onchange();
    for(const [kind,text,expected] of [['Game','portal',1],['App','portal',0],['','absent',0],['','2',1]]){
      type.value=kind;search.value=text;search.oninput();
      if(catalog.querySelectorAll('.automation-list:not([hidden]) .automation-entry:not([hidden])').length!==expected)
        throw Error('Application filtering failed');
    }
  }
  const section=catalog.querySelector('[aria-label=Applications]');
  section.value='saved';section.onchange();
  const original=items[0];
  for(const name of ['Portal 2 renamed',null,'Portal 2 restored']){
    items=name?[{...original,name}]:[];
    await catalog.refreshCatalog();
    const row=catalog.querySelector('.saved-app-results strong');
    if((row?.textContent??null)!==name||catalog.querySelector('input').value!=='2')
      throw Error('Live saved application refresh lost results or search');
  }
  items=Array.from({length:60},(_,index)=>({...original,id:'saved'+index,app:'game'+index,name:'A long saved game name 2 '+index}));
  catalog.style.width='min(310px,90vw)';
  await catalog.refreshCatalog();
  const results=catalog.querySelector('.saved-app-results');
  const controls=catalog.querySelector('.launcher-fields');
  if(document.getElementById('managerInstallCard')){
    const last=results.querySelector('.automation-entry:not([hidden]) .automation-controls');
    if(results.getBoundingClientRect().right-last.getBoundingClientRect().right<12)
      throw Error('Application controls occupy scrollbar space');
  }
  const top=controls.getBoundingClientRect().top;
  results.scrollTop=results.scrollHeight;
  if(!results.scrollTop||results.scrollWidth>results.clientWidth+1||
      controls.getBoundingClientRect().top!==top||results.getBoundingClientRect().top<controls.getBoundingClientRect().bottom-1)
    throw Error('Saved applications displaced controls or overflowed the list');
}finally{catalog.remove();}
const host=document.createElement('div'),pageY=scrollY;
host.style.cssText='position:fixed;top:80px;left:8px;z-index:20;height:280px;width:255px;overflow:auto;background:white';
host.innerHTML='<header style="position:sticky;top:0;height:32px">Header</header><div style="height:208px"></div>'+
  '<details><summary>Outer</summary><div style="height:72px"></div><details><summary>Nested</summary>'+
  '<input><div style="height:420px"></div></details></details><div style="height:250px"></div>';
for(const el of host.querySelectorAll('[style]'))el.style.cssText=el.getAttribute('style');
document.body.append(host);
const [outer,inner]=host.querySelectorAll('details');
const settle=()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(()=>setTimeout(resolve,550))));
try{
  outer.querySelector('summary').click();
  await settle();
  if(host.scrollTop<1||outer.getBoundingClientRect().bottom>host.getBoundingClientRect().bottom+1)
    throw Error('Partial disclosure stayed clipped '+[host.scrollTop,host.clientHeight,outer.offsetHeight,outer.offsetTop]);
  inner.querySelector('summary').click();
  await settle();
  const gap=inner.getBoundingClientRect().top-host.querySelector('header').getBoundingClientRect().bottom;
  if(gap<0||gap>16||scrollY!==pageY||document.activeElement===inner.querySelector('input'))
    throw Error('Nested disclosure missed its scroll owner or header: '+gap);
  const position=host.scrollTop;
  inner.open=false;inner.open=true;
  await settle();
  const modal=document.createElement('dialog');
  modal.innerHTML='<h2>Choose</h2><input type="search">';
  host.append(modal);
  bcmCompanion.showDialog(modal);
  if(document.activeElement!==modal.firstElementChild)throw Error('Dialog focused text on entry');
  if(getComputedStyle(document.activeElement).outlineStyle!=='none')throw Error('Dialog heading has an outline');
  modal.close();
  await new Promise(resolve=>requestAnimationFrame(resolve));
  return Math.abs(host.scrollTop-position)<2 && scrollY===pageY;
}finally{host.remove();}
