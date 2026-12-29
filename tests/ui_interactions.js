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
  const quickSymbols=['actions','file-transfer','start-streaming'].map(name=>bcmCompanion.symbol(name).querySelector('path').getAttribute('d'));
  if(quickSymbols.some(path=>!path)||new Set(quickSymbols).size!==quickSymbols.length)throw Error('Shared Actions and File Transfer symbols');
  const types=['Controller','Mouse','Keyboard','Wireless Receiver','Audio Device','Uncategorized'];
  const icons=types.map(deviceTypeOverride=>bcmCompanion.deviceSymbol({classification:'Controller',deviceTypeOverride}).outerHTML);
  if(new Set(icons).size!==types.length||icons.at(-1)!==bcmCompanion.deviceSymbol({}).outerHTML)throw Error('Device icon classification');
  if(icons[2]===bcmCompanion.symbol('shortcuts').outerHTML||icons[2]!==bcmCompanion.symbol('hardware-keyboard').outerHTML)
    throw Error('Hardware keyboard symbol');
  const deviceCatalog={events:{'wake-selected':'Selected device reconnects','wake-none':'No device reconnects',wake:'Every wake'},
    deviceTypes:{any:'Any device type',Mouse:'Mouse',Keyboard:'Keyboard'},actions:[],items:[]};
  await bcmCompanion.wakeAutomations(catalog,async data=>data.op==='targets'?
    {targets:data.deviceType==='Mouse'?{mouse:'Pointer'}:{keyboard:'Keys'}}:deviceCatalog);
  catalog.querySelector('button').click();
  const [when,deviceType]=catalog.querySelectorAll('select');
  when.value='wake-selected';await when.onchange();
  deviceType.value='Mouse';await deviceType.onchange();
  if(!catalog.querySelector('input[value=mouse]')||catalog.querySelector('input[value=keyboard]'))throw Error('Wake device filter');
  when.value='wake-none';await when.onchange();
  if(deviceType.parentElement.hidden||catalog.querySelector('input[value=mouse]')?.closest('.tool-stack')?.hidden===false)throw Error('Unexpected wake source');
  when.value='wake';await when.onchange();
  if(!deviceType.parentElement.hidden)throw Error('Every wake filter');
  const app={id:'a',kind:'Game',name:'Portal 2'};
  let items=[{...app,kind:'launch',id:'pin',app:'a',steps:[],enabled:true}];
  await bcmCompanion.actions(catalog,async()=>({apps:[app],items}),'launch',false,true);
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
