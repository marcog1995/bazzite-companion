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
  if(bcmCompanion.timerMinutes.join(',')!=='15,30,60,90,120')throw Error('Shared Power Timer choices');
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
  const deviceCatalog={conditions:{desktop:'Desktop Mode is active'},events:{'wake-any':'Device connects','wake-none':'No device connects',wake:'Every wake'},
    deviceTypes:{any:'Any device type',Mouse:'Mouse',Keyboard:'Keyboard'},actions:[],items:[]};
  await bcmCompanion.wakeAutomations(catalog,async data=>data.op==='targets'?
    {targets:data.deviceType==='Mouse'?{mouse:'Pointer'}:{keyboard:'Keys'}}:deviceCatalog);
  [...catalog.querySelectorAll('button')].find(b=>b.textContent==='Add automation').click();
  const [cycle,when,filterMode,deviceType]=catalog.querySelectorAll('select');
  if(cycle.value!=='wake'||!cycle.querySelector('optgroup[label="Startup & Wake"]'))throw Error('Missing wake group');
  when.value='wake-any';await when.onchange();
  filterMode.value='selected';await filterMode.onchange();
  deviceType.value='Mouse';await deviceType.onchange();
  if(!catalog.querySelector('input[value=mouse]')||catalog.querySelector('input[value=keyboard]'))throw Error('Wake device filter');
  filterMode.value='type';when.value='wake-none';await when.onchange();
  if(deviceType.closest('.tool-field').hidden||catalog.querySelector('input[value=mouse]')?.closest('.tool-stack')?.hidden===false)throw Error('Unexpected wake source');
  when.value='wake';await when.onchange();
  if(!deviceType.closest('.tool-field').hidden)throw Error('Every wake filter');
  for(const width of [360,1040]){
    catalog.style.width=width+'px';
    for(const detection of ['wake','wake-any','wake-none']){
      when.value=detection;await when.onchange();
      if(when.getBoundingClientRect().width>width||cycle.getBoundingClientRect().width>width||
         filterMode.closest('.tool-field').hidden!==(detection==='wake'))throw Error('Wake editor sizing or visibility');
    }
  }
  catalog.style.removeProperty('width');
  const clickTool=label=>[...catalog.querySelectorAll('button')].find(b=>b.textContent===label||b.title===label||b.title.startsWith(label+' ')).onclick();
  const custom=bcmCompanion.customTimer(()=>{}).querySelector('input');
  for(const n of [0,1,1.5,120,1440,1441]){
    custom.value=String(n);
    if(custom.checkValidity()!==[1,120,1440].includes(n))throw Error('Custom timer bounds');
  }
  const title={name:'Sample title',id:42,installed:true};
  const calls=[];
  bcmCompanion.steamPage(catalog,async data=>{
    if(data.op==='steamCommand'){calls.push(data.command);return {message:'Confirmed'};}
    if(data.op==='steamArt')return {};
    return {items:[title,{id:43,name:'Other',shared:true}],downloads:[{...title,index:1,phase:'Paused',paused:true,pct:84,done:8,total:8}],
      caps:['install','resume','resumeAll'],folders:[{index:0,name:'SSD',mounted:true,free:2000000000}],
      status:'Connected',game:{...title,id:'42'}};
  },null,false);
  await new Promise(resolve=>setTimeout(resolve,10));
  if(!catalog.textContent.includes(title.name))throw Error('Steam library');
  if(catalog.querySelectorAll('.steam-tools .bcm-combo-trigger').length!==3)
    throw Error('Steam filters and sorting must use shared selectors');
  const steamSearch=catalog.querySelector('input[type=search]');
  steamSearch.value='other';steamSearch.oninput();
  if(!catalog.textContent.includes('Other')||catalog.textContent.includes(title.name)||
     catalog.querySelector('select[aria-label="Steam destination"]'))throw Error('Steam filters or unexpected drive');
  for(const confirm of [false,true]){
    await clickTool('Install');
    const dialog=document.querySelector('dialog.steam-install[open]');
    const drive=dialog?.querySelector('select');
    if(!drive||drive.value||!dialog.querySelector('.bcm-combo-trigger')||!dialog.textContent.includes('Other'))
      throw Error('Expected fresh Steam library selection');
    drive.value='0';
    await [...dialog.querySelectorAll('button')].find(b=>b.textContent===(confirm?'Install':'Cancel')).onclick();
    if(calls.length!==Number(confirm)||steamSearch.value!=='other')throw Error('Steam confirmation or filter lost');
  }
  if(JSON.stringify(calls.pop())!=='{"action":"install","id":43,"folder":0}')throw Error('Wrong install target');
  await clickTool('Downloads');
  const resume=catalog.querySelector('[aria-label="Resume Sample title"]');
  if(!resume?.querySelector('svg')||resume.textContent||resume.offsetWidth>46)throw Error('Individual Resume geometry');
  await resume.onclick();
  if(calls.length!==1||calls[0].action!=='resume'||calls[0].id!==42)throw Error('Resume target');
  if(!catalog.querySelector('progress')||!catalog.textContent.includes('Paused'))throw Error('Steam transfer');
  await clickTool('Running');
  if(!catalog.textContent.includes(title.name)||catalog.querySelector('progress')?.getClientRects().length)throw Error('Running game');
  const previousAsk=bcmCompanion.ask;
  const hostStyle=catalog.style.cssText;
  const isManager=!document.querySelector('meta[name=bcm-remote-build]');
  try{
    catalog.classList.add('tool-host');
    catalog.style.cssText='position:fixed;inset:0 auto auto 0;width:990px;max-width:none;z-index:10';
    const game={id:'42',name:'Vampire Crawlers',instance:'example',minutes:1};
    const transfers=[{id:43,name:'New game',phase:'Paused',index:0,paused:true,cancelable:true},
      {id:44,name:'Existing game',phase:'Queued',index:1,cancelable:false}];
    bcmCompanion.ask=async()=>true;
    bcmCompanion.steamPage(catalog,async data=>{
      if(data.op==='steamArt')return {};
      if(data.op==='quitGame')throw Error('Wrong endpoint');
      return {game,status:'Connected',items:[{...game,id:42},...transfers,{id:45,name:'Long title '.repeat(9),installed:true,ready:true}],
        caps:['uninstall','cancel','install'],downloads:transfers};
    },async()=>({}),async data=>{
      if(data.action!=='steam-798ca80fb189'||data.confirmation!=='EXECUTE')throw Error('Wrong action');
      throw Error('Cannot verify grant');
    },isManager);
    await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
    const grid=catalog.querySelector('.steam-library-grid');
    if(grid.children[0].offsetTop!==grid.children[1].offsetTop||!grid.querySelector('[aria-label^="Launch "] svg')||
      [...grid.querySelectorAll('button')].filter(b=>b.textContent==='Cancel Installation').length!==1)
      throw Error('Steam grid, play or cancellation');
    if([...catalog.querySelectorAll('[role=tab]')].some(b=>b.offsetWidth>180||parseFloat(getComputedStyle(b).borderRadius)<20))throw Error('Steam tab size or shape');
    catalog.style.width='310px';
    if(grid.children[0].offsetTop===grid.children[1].offsetTop)throw Error('Narrow Steam grid');
    await clickTool('Running');
    await clickTool('Quit Game');
    const entry=catalog.querySelector('.steam-game');
    const copy=entry.querySelector('.automation-entry-copy').getBoundingClientRect();
    const error=entry.querySelector(':scope > small');
    if(copy.width<140||!error.textContent.includes('verify')||error.getBoundingClientRect().top<copy.bottom-1)
      throw Error('Steam quit error compressed the running game');
  }finally{
    catalog.style.cssText=hostStyle;
    bcmCompanion.ask=previousAsk;
  }
  const settings={...deviceCatalog,conditions:{desktop:'Desktop',locked:'Locked',unlocked:'Unlocked'},
    events:{...deviceCatalog.events,'allFinished+':'All Steam Downloads completed','device+':'Connected','device-':'Disconnected','game+':'Game started','locked+':'Locked',desktop:'Desktop'},
    deviceTypes:{Controller:'Controller','Audio Device':'Audio Device'},actions:[
      {id:'switch',transition:'game',name:'Switch to Game Mode'},{id:'sink',selector:'audio',name:'Select Audio Output'},
      {id:'display',selector:'gameDisplay',name:'Select Game Mode Display'},{id:'system-lock',name:'Screen Lock'},
      {id:'power-timer',parameter:'timer',name:'Start Power Timer',risk:true},{id:'steam-pause',name:'Pause All Steam Downloads'},{id:'mute',safeAudio:true,name:'Mute Microphone'},
      {id:'profile',profileApply:true,name:'Apply Display Profile'},{id:'app',appKind:'App',name:'App'}]};
  const draftSaves=[];
  await bcmCompanion.actions(catalog,async data=>{
    if(data.op==='save')draftSaves.push(data);
    if(data.op==='targets')return {targets:{a:'Controller'}};
    if(data.op==='devices')return {output:[],display:[]};
    return settings;
  },'profile');
  await clickTool('Presets');
  const presets=document.querySelector('dialog.preset-dialog[open]');
  const presetChoices=[...presets.querySelectorAll('.preset-list button')];
  if(presetChoices.length!==11||presetChoices.some(b=>b.disabled)||!presetChoices[7].textContent.includes('Steam disconnects')||
    presets.querySelectorAll('h4').length!==4||presets.scrollWidth>presets.clientWidth+1||
    presetChoices.some(b=>!b.querySelector('svg')||!b.querySelector('small')||b.scrollWidth>b.clientWidth+1))
    throw Error('Preset presetChoices or geometry');
  presetChoices[2].click();
  await new Promise(resolve=>setTimeout(resolve,100));
  if(presets.isConnected||draftSaves.length||catalog.querySelectorAll('.tool-entry').length!==3||
    !catalog.querySelector('input[value=a]'))throw Error('Preset draft');
  await bcmCompanion.actions(catalog,async()=>settings,'profile');
  await clickTool('Presets');
  document.querySelectorAll('dialog.preset-dialog[open] .preset-list button')[7].click();
  await new Promise(resolve=>setTimeout(resolve,100));
  if(!catalog.textContent.includes('Steam disconnects')||
     ![...catalog.querySelectorAll('select')].some(s=>s.value==='shutdown')||
     ![...catalog.querySelectorAll('input[type=number]')].some(i=>i.value==='5'))
    throw Error('Power preset must show the countdown, shutdown action and offline warning');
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
  await clickTool('Add step');
  if(!catalog.dataset.dirty)throw Error('Missing added step change');
  await [...catalog.querySelectorAll('button')].filter(b=>b.getAttribute('aria-label')==='Remove step').at(-1).onclick();
  if(catalog.dataset.dirty)throw Error('Removing added step left an unsaved change');
  const [,,filter,category]=catalog.querySelectorAll('select');
  if(category.value!=='Controller')throw Error('Missing preset filter');
  filter.value='selected';await filter.onchange();
  for(const key of ['a','b'])catalog.querySelector('input[value='+key+']').click();
  await clickTool('Add step');
  const chooseVolume=()=>{const menu=[...catalog.querySelectorAll('.tool-entry select')].filter(s=>s.querySelector('option[value=volume]')).at(-1);menu.value='volume';menu.onchange();};
  chooseVolume();
  const policy=[...catalog.querySelectorAll('.tool-entry select')].filter(s=>s.querySelector('option[value=continue]')).at(-1);
  if(policy.value!=='required')throw Error('Missing default policy');
  policy.value='continue';policy.onchange();
  await clickTool('↓');
  await clickTool('Save');
  if(saves[0]?.steps.map(s=>s.id).join()!=='volume,switch'||saves[0].targets.join()!=='a,b'||
      saves[0].steps[0].onFailure!=='continue'||saves[0].steps[1].onFailure||saves[0].event!=='wake-selected'||saves[0].modeFilter!=='any'||saves[0].conditions.items[0].kind!=='desktop'||saves[0].cycle!=='both')throw Error('Preset sequence lost');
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
  const getRule=async data=>data.op==='devices'?{output:[{id:'audio',label:'Living room TV',available:true}]}:data.op==='validate'?(checkedRule=data,{message:'Checked'}):
    data.op==='save'?(Object.assign(rule,data),{message:'Saved'}):['targets','sources'].includes(data.op)?{targets:{1:'Game 10',2:'game 2'}}:
    {items:[rule],catalogVersion:String(revision),events:{'game+':'Steam game started','app+':'Application Started',desktop:'Desktop Mode Entered',
        wake:'Always','device+':'Device Connected','remote+':'Remote Device Connected','network+':'Network Connected'},
      conditions:{running:'Steam game is running',time:'Time is within range'},actions:[{id:'one',name:'Mute',group:'Audio'},{id:'sink',name:'Select Audio Output',group:'Audio',selector:'audio',retryable:true}]};
  await bcmCompanion.actions(catalog,getRule,'profile');
  async function preview(...texts){
    const before=JSON.stringify(rule);
    const eye=catalog.querySelector('button[aria-label="Preview"]');
    await eye.onclick();
    const modal=document.querySelector('dialog.sequence-preview[open]');
    if(!modal||texts.some(t=>!modal.textContent.includes(t))||modal.querySelector('input,select,textarea'))
      throw Error('Preview content '+modal?.textContent);
    for(const disclosure of modal.querySelectorAll('details'))disclosure.open=true;
    for(const theme of ['light','dark']){
      const original=document.documentElement.dataset.theme;
      document.documentElement.dataset.theme=theme;
      for(const [w,h] of [[320,640],[640,320],[768,1024],[1024,768],[1200,820]]){
        Object.assign(modal.style,{width:w+'px',height:h+'px'});
        const body=modal.querySelector('.flow-scroll');
        if(!body.clientWidth||body.scrollWidth>body.clientWidth+1||modal.scrollWidth>modal.clientWidth+1||
           modal.querySelector('button').getBoundingClientRect().bottom>modal.getBoundingClientRect().bottom)
          throw Error('Preview overflow '+w+' '+h+' '+body.scrollWidth+'/'+body.clientWidth);
      }
      if(original===undefined)delete document.documentElement.dataset.theme;else document.documentElement.dataset.theme=original;
    }
    await modal.querySelector('button').onclick();
    if(modal.open||JSON.stringify(rule)!==before)throw Error('Preview changed rule');
  }
  await preview('WHEN','Steam game started','Pre-run delay 2s','Required','END');
  const folded=catalog.querySelectorAll('details[data-key]');
  if(folded.length!==2||[...folded].some(d=>d.open))throw Error('Compact automation details');
  folded[0].open=true;
  revision++;
  await catalog.refreshCatalog();
  if(!catalog.querySelector('details[data-key]').open)throw Error('Lost open automation');
  await clickTool('Edit');
  const ruleName=catalog.querySelector('input[type=text]');
  const originalName=ruleName.value;
  ruleName.value+=' changed';ruleName.dispatchEvent(new Event('input',{bubbles:true}));
  if(!catalog.dataset.dirty)throw Error('Missing rule change');
  ruleName.value=originalName;ruleName.dispatchEvent(new Event('input',{bubbles:true}));
  if(catalog.dataset.dirty)throw Error('Loading a saved Steam target changed the baseline');
  const grouped=catalog.querySelector('select');
  if(grouped.querySelectorAll('optgroup').length!==6||grouped.value!=='game+'||
     grouped.querySelector('option[value="idle+"]'))throw Error('When groups and supported events');
  const eventCombo=grouped.closest('.bcm-combo');
  if(!eventCombo||eventCombo.querySelector('input[type=search]'))throw Error('Search input must not be visible when combobox is closed');
  const eventTrigger=eventCombo.querySelector('.bcm-combo-trigger');
  if(!eventTrigger)throw Error('Missing combobox trigger');
  eventTrigger.click();
  const eventSearch=document.querySelector('.bcm-combo-panel .bcm-combo-search');
  if(!eventSearch)throw Error('Missing search input inside open combobox');
  eventSearch.value='zzz-no-match';eventSearch.dispatchEvent(new Event('input'));
  if(grouped.value!=='game+')throw Error('Event search mutated selection');
  if(!document.querySelector('.bcm-combo-panel .bcm-combo-empty'))throw Error('Missing empty state in combobox');
  eventSearch.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape',bubbles:true,cancelable:true}));
  if(document.querySelector('.bcm-combo-panel'))throw Error('Escape did not close combobox');
  if(grouped.value!=='game+'||grouped.querySelectorAll('optgroup').length!==6)throw Error('Event search reset failed');
  const choices=[...grouped.options].filter(o=>!o.disabled);
  if(new Set(choices.map(o=>o.value)).size!==choices.length||
     choices.some(o=>!o.value)||grouped.querySelectorAll('option:disabled:checked').length)throw Error('Invalid event menu');
  if([...catalog.querySelectorAll('button')].some(b=>b.textContent==='Add Else'&&!b.hidden)||catalog.querySelector('.retry-options select'))
    throw Error('Unexpected Else or retry on a toggle');
  await clickTool('Add condition');
  await clickTool('Add subgroup');
  const gameSource=[...catalog.querySelectorAll('select')].find(s=>s.options[0]?.text==='Any Game');
  if(gameSource?.value!=='2'||gameSource.options[1].text!=='game 2')throw Error('Natural title order or selection lost');
  const conditions=[...catalog.querySelectorAll('select')].filter(s=>s.options[0]?.text==='Choose condition');
  if(conditions.length!==2)throw Error('Condition group');
  conditions[0].value='time';conditions[0].onchange();
  if(catalog.querySelectorAll('input[type=time]').length!==2)throw Error('Time range fields');
  if(conditions[0].querySelectorAll('optgroup').length!==2)throw Error('Condition categories');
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
  await clickTool('Add Else');
  const alternate=[...catalog.querySelectorAll('.rule-section')].find(x=>x.querySelector('strong').textContent==='Else');
  const operation=alternate.querySelector('.tool-entry select');
  operation.value='sink';operation.onchange();
  await new Promise(resolve=>setTimeout(resolve,0));
  const route=alternate.querySelector('select[data-parameter=output]');
  route.value='audio';route.onchange();
  const retry=alternate.querySelector('.retry-options select');
  if(retry.value!=='automatic'||!alternate.querySelector('.retry-custom').hidden)throw Error('Retry default');
  retry.value='custom';retry.onchange();
  const interval=alternate.querySelector('.retry-custom input:last-of-type');
  interval.value='4';interval.oninput();
  const elsePolicy=alternate.querySelector('.step-options select');
  elsePolicy.value='continue';elsePolicy.onchange();
  const priorCheck=checkedRule;
  await preview('ELSE',' OR ',' AND ','Living room TV','Continue on failure','Custom','4 retries');
  if(checkedRule!==priorCheck||rule.elseSteps)throw Error('Preview submitted changes');
  const opts=alternate.querySelector('.step-options');
  const oldTheme=document.documentElement.dataset.theme;
  for(const [w,theme] of [[320,'dark'],[390,'light'],[740,'dark'],[1024,'light']]){
    document.documentElement.dataset.theme=theme;
    catalog.style.width=w+'px';
    const bounds=opts.getBoundingClientRect();
    const rects=[...opts.querySelectorAll('select:not(.bcm-combo-native),input,button')].map(e=>e.getBoundingClientRect());
    if(!bounds.width||opts.scrollWidth>opts.clientWidth+1||rects.some((r,i)=>r.width<35||r.height<32||r.left<bounds.left-1||r.right>bounds.right+1||
        rects.slice(i+1).some(t=>Math.min(t.right,r.right)>Math.max(t.left,r.left)+1&&Math.min(t.bottom,r.bottom)>Math.max(t.top,r.top)+1)))
      throw Error('Retry control geometry '+w+' '+JSON.stringify(rects));
  }
  if(oldTheme===undefined)delete document.documentElement.dataset.theme;else document.documentElement.dataset.theme=oldTheme;
  catalog.style.removeProperty('width');
  await clickTool('Check sequence');
  if(checkedRule.elseSteps?.[0]?.retry.count!==4||checkedRule.elseSteps[0].params.output!=='audio')throw Error('Else retry lost');
  nested.querySelector('[aria-label="Remove condition"]').click();
  if(nestedAdd.hidden||nested.querySelectorAll('.rule-row').length!==1)throw Error('Wrong condition removed');
  await clickTool('Save');
  await clickTool('Edit');
  if(!catalog.querySelector('.retry-options select')||catalog.querySelector('.retry-options select').value!=='custom')throw Error('Retry not restored');
  if(!catalog.querySelector('[aria-label="Main group logic"] [value="any"][aria-pressed=true]')||
     catalog.querySelectorAll('.rule-subgroup .rule-row').length!==1)throw Error('Saved subgroup lost');
  catalog.querySelector('.rule-subgroup [aria-label="Remove condition"]').click();
  if(catalog.querySelector('.rule-subgroup')||catalog.querySelectorAll('.rule-row').length!==1)throw Error('Empty subgroup retained');
  const cancelPromise=clickTool('Cancel');
  await new Promise(resolve=>setTimeout(resolve,10));
  const confirmDiscard=document.querySelector('dialog.bcm-question[open]');
  if(confirmDiscard){[...confirmDiscard.querySelectorAll('button')].find(b=>/confirm|ok|yes|discard|continue/i.test(b.textContent))?.click();}
  await cancelPromise;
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
    const button=catalog.querySelector('input[role=switch][aria-label="'+label+' Morning"]');
    if(!button)throw Error('Missing '+label);
    button.click();
    await new Promise(resolve=>setTimeout(resolve,0));
  }
  if(transitions.join()!=='disable,enable'||!routine.enabled)throw Error('Activation cycle');
  const child={...routine,steps:[{id:routine.id,name:'Recursive',delay:0}]};
  const scheduled={id:'weekly',kind:'schedule',name:'Evening',enabled:false,local:true,repeat:'weekly',days:[1,5],time:'20:15',
    steps:[{id:child.id,delay:1},{id:'routine-missing',delay:0},
      {id:'sink',delay:3,params:{output:'tv'},labels:{output:'Offline TV'},onFailure:'continue'},
      {id:'switch',delay:0},...Array.from({length:12},()=>({id:'sink',delay:2,retry:{mode:'off'}}))]};
  const reads=[];
  await bcmCompanion.actions(catalog,async data=>{
    reads.push(data.op);
    return {items:[scheduled,child],actions:[{id:child.id,name:child.name,group:'Routines'},
      {id:'sink',name:'Audio '+('A'.repeat(120)),selector:'audio',retryable:true,writes:['output'],needs:['playback']},
      {id:'switch',name:'Game Mode',transition:'game',writes:['session'],provides:['playback']}],events:{}};
  },'schedule');
  const beforePreview=reads.length;
  await preview('Disabled','Tue, Sat','20:15','Routine · Morning','Circular','unavailable','Offline TV','deferred','Automatic','Off');
  if(reads.length!==beforePreview)throw Error('Preview made a request');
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
  const audioForm=bcmCompanion.deviceForm({output:[
    {id:'monitor',label:'Monitor · GPU Digital Stereo',available:true,current:true},
    {id:'gpu',label:'System output · GPU Digital Stereo',available:true,current:true,systemAlias:true},
    {id:'tv',label:'TV',available:false},
    {id:'usb',label:'System output · USB',available:true}
  ]},()=>{},async()=>({}));
  const audioMenu=audioForm.querySelector('select[data-parameter=output]');
  if([...audioMenu.options].map(o=>o.value).join()!==',monitor,usb'||!audioMenu.options[1].text.includes('GPU Digital Stereo'))
    throw Error('Missing or duplicated system audio output');
  const inventory={display:[{id:'one',label:'Monitor',available:true}]};
  const form=bcmCompanion.deviceForm(inventory,()=>{},async()=>inventory);
  const display=form.querySelector('select');
  display.value='one';display.onchange();
  await [...form.querySelectorAll('button:not(.bcm-combo-trigger)')].at(-1).onclick();
  if(display===form.querySelector('select')||form.querySelector('select').value!=='one')throw Error('Refresh lost selection');
  const type=catalog.querySelector('select[aria-label=Type]'),search=catalog.querySelector('input');
  type.dispatchEvent(new PointerEvent('pointerdown',{bubbles:true}));
  type.focus({preventScroll:true});
  if(getComputedStyle(type).outlineStyle!=='none')throw Error('Pointer left a launcher focus outline');
  type.dispatchEvent(new KeyboardEvent('keydown',{key:'Tab',bubbles:true}));
  if(type.matches(':focus-visible')&&parseFloat(getComputedStyle(type).outlineOffset)>-2)
    throw Error('Launcher keyboard outline extends outside the filter');
  type.blur();
  for(const scope of ['saved','all']){
    const section=catalog.querySelector('select[aria-label=Applications]');
    section.value=scope;section.onchange();
    for(const [kind,text,expected] of [['Game','portal',1],['App','portal',0],['','absent',0],['','2',1]]){
      type.value=kind;search.value=text;search.oninput();
      if(catalog.querySelectorAll('.automation-list:not([hidden]) .automation-entry:not([hidden])').length!==expected)
        throw Error('Application filtering failed');
    }
  }
  const section=catalog.querySelector('select[aria-label=Applications]');
  section.value='saved';section.onchange();
  // Verify shared canonical snapshot and dirty-flag sync (add+remove & edit+revert stay clean).
  if(bcmCompanion.canonicalSnapshot({b:1,a:2})!==bcmCompanion.canonicalSnapshot({a:2,b:1}))
    throw Error('canonicalSnapshot key ordering');
  if(bcmCompanion.canonicalSnapshot([1,2])===bcmCompanion.canonicalSnapshot([2,1]))
    throw Error('canonicalSnapshot lost array order');
  const dirtyProbe=document.createElement('div');
  const baseBindings=[{name:'One',key:'K',modifiers:['CTRL','SHIFT']}];
  if(bcmCompanion.syncDirtyFlag(dirtyProbe,baseBindings,[...baseBindings,{name:'Temp',key:'L',modifiers:['CTRL','ALT']}])!==true||
     !dirtyProbe.dataset.dirty)throw Error('syncDirtyFlag missed added item');
  if(bcmCompanion.syncDirtyFlag(dirtyProbe,baseBindings,[...baseBindings])!==false||
     dirtyProbe.dataset.dirty)throw Error('syncDirtyFlag stayed dirty after removing added item');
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
  items=[{...original,history:[{result:'Completed',at:'Today',trace:['Long output '.repeat(30)]}]},
    {...original,id:'plain',name:'Another 2'}];
  await bcmCompanion.actions(catalog,async()=>({apps:[app],items}),'launch',isManager);
  const savedRows=[...catalog.querySelectorAll('.saved-app-results .automation-entry')];
  if(savedRows.length!==2||catalog.querySelector('.runs'))throw Error('App Launcher must omit history');
  const refresh=catalog.querySelector('.launcher-fields [aria-label=Refresh]');
  if(!refresh||refresh.offsetWidth>46)throw Error('Launcher Refresh size');
  const historical={...items[0],kind:'routine',steps:[],enabled:true,local:true};
  await bcmCompanion.actions(catalog,async()=>({items:[historical],actions:[]}), 'routine',isManager);
  const fold=catalog.querySelector('.sequence-row-body .runs');
  if(!fold||fold.open||fold.querySelector('small').getClientRects().length||
     getComputedStyle(fold.firstChild,'::before').content==='none')throw Error('Collapsed routine history');
  fold.firstChild.click();
  await catalog.refreshCatalog();
  if(!catalog.querySelector('.runs[open] [data-tone=success]'))throw Error('History lost during refresh');
}finally{catalog.remove();}
await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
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
