
let actionTestGroups=[],actionFavorites={},actionFavoriteBusy=false,actionFavoriteRevision=0;
let visibleActionGroups=[];
function testCategory(){return visibleActionGroups.find(g=>g.id===$('actionTestCategory').value)}
function testEntry(){return testCategory()?.entries.find(e=>e.id===$('actionTestOperation').value)}
function renderActionFavorite(){
 const e=testEntry(),control=$('actionTestFavorite'),favorite=e&&Object.hasOwn(actionFavorites,e.id);
 control.disabled=!e||actionFavoriteBusy||(!favorite&&e.command?.endsWith('/display-profiles configure'));
 control.textContent=favorite?'Remove favorite':'Add favorite';
 control.setAttribute('aria-pressed',String(Boolean(favorite)));
}
async function refreshActionFavorites(){
 if(actionFavoriteBusy)return;
 const revision=++actionFavoriteRevision;
 const r=await api('/api/action-favorites');
 if(revision!==actionFavoriteRevision)return;
 actionFavorites=r.favorites||{};
 renderActionFavorite();
}
$('steamActions').onclick=event=>{
 const {body}=quickControlDialog(event.currentTarget);
 bcmCompanion.steamPage(body,data=>api('/api/pc-status',data),data=>api('/api/automation',data),quitActiveGame,true);
};
function renderTestAction(){const e=testEntry();
 $('steamActions').hidden=testCategory()?.id!=='steam'||!lastState?.components?.decky;renderActionFavorite();
 const run=$('actionTestExecute');
 const localOnly=e?.command?.endsWith('/display-profiles configure');
 run.disabled=$('actionTestPreview').disabled=!e;
 run.disabled||=Boolean(localOnly||currentSessionAction(e,lastState?.session));
 if(run){run.classList.toggle('warning',Boolean(e?.highRisk));run.classList.toggle('primary',!e?.highRisk);run.textContent=localOnly?'PC terminal only':currentSessionAction(e,lastState?.session)?'Already active':'Run Action';}
 if(!e){$('actionTestDescription').textContent='No actions are available for this category.';return;}
 $('actionTestDescription').innerHTML=`${bcmCompanion.symbol(bcmCompanion.actionIcon(e)).outerHTML}<strong>${esc(e.name)}</strong><p class="mini-note">${esc(e.description)}</p><code class="ssh-command">${esc(e.command)}</code><p class="mini-note">Required module: ${esc(e.component)}${e.risk?' · WARNING: '+esc(e.risk):''}</p>`;
}
function renderTestCategory(){const group=testCategory();$('actionTestOperation').innerHTML=(group?.entries||[]).map(e=>`<option value="${esc(e.id)}">${esc(e.appKind?bcmCompanion.appLabel(e.appKind,e.name):e.name)}</option>`).join('');renderTestAction()}
async function loadActionsTest(live=false){
 const revision=++actionFavoriteRevision;
 const r=await api('/api/actions-test');
 if(live&&!editorIdle('steam')){deferredEditors.add('steam');return;}
 actionTestGroups=bcmCompanion.actionGroups(r.groups||[]).filter(group=>group.id!=='aliases')
  .map(group=>({...group,entries:group.entries.filter(action=>action.component!=='clipboard')}))
  .filter(group=>group.entries.length);
 if(revision===actionFavoriteRevision&&!actionFavoriteBusy)actionFavorites=r.favorites||{};
 filterActions($('actionTestCategory').value,$('actionTestOperation').value);
}
$('actionSearch').oninput=()=>filterActions($('actionTestCategory').value,$('actionTestOperation').value);
function filterActions(previousGroup,previousAction){
 const q=$('actionSearch').value.trim().toLowerCase();
 visibleActionGroups=actionTestGroups.map(g=>({...g,entries:g.entries.filter(e=>
  [g.title,e.name,e.description,e.command,e.shortCommand,e.id].join(' ').toLowerCase().includes(q))})).filter(g=>g.entries.length);
 $('actionTestCategory').innerHTML=visibleActionGroups.map(g=>`<option value="${esc(g.id)}">${esc(g.title)}</option>`).join('');
 if(visibleActionGroups.some(g=>g.id===previousGroup))$('actionTestCategory').value=previousGroup;
 renderTestCategory();if(testCategory()?.entries.some(e=>e.id===previousAction)){$('actionTestOperation').value=previousAction;renderTestAction()}
}
$('actionTestCategory').onchange=renderTestCategory;$('actionTestOperation').onchange=renderTestAction;
$('actionTestFavorite').onclick=()=>run(async()=>{
 const e=testEntry();if(!e||actionFavoriteBusy)return;
 actionFavoriteRevision++;
 actionFavoriteBusy=true;
 renderActionFavorite();
 try{
  const r=await api('/api/action-favorites',{action:e.id,enabled:!Object.hasOwn(actionFavorites,e.id)});
  actionFavorites=r.favorites;
 }finally{actionFavoriteBusy=false;renderActionFavorite();}
});
$('actionTestRefresh').onclick=()=>run(async()=>{await loadActionsTest();notify('Actions refreshed.')});
$('actionTestPreview').onclick=()=>run(async()=>{const r=await api('/api/actions-test/preview',{action:$('actionTestOperation').value});output('actionTestLog',r.output)});
$('actionTestExecute').onclick=()=>run(async()=>{const e=testEntry();if(!e)throw Error('Choose an action first.');
 const preview=await api('/api/actions-test/preview',{action:e.id});output('actionTestLog',preview.output);
 if(!preview.installed)throw Error('Required module is not installed. Use Install first.');
 if(preview.highRisk && !await bcmCompanion.ask('Run '+e.name+'?\n\n'+
     (preview.risk||'This operation can end the current session.')))return;
 const r=await api('/api/actions-test/run',{action:e.id});
 if(r.output)output('actionTestLog',r.output);notify(r.message);
});
// The typed-command endpoint resolves an exact catalog action. It never invokes a shell.
$('actionTestCommandPreview').onclick=()=>run(async()=>{
 const r=await api('/api/actions-test/command/preview',{command:$('actionTestCommand').value});
 output('actionTestLog',r.output);
});
$('actionTestCommandExecute').onclick=()=>run(async()=>{
 const command=$('actionTestCommand').value;
 const r=await api('/api/actions-test/command/preview',{command});
 output('actionTestLog',r.output);
 if(!r.installed)throw Error('Required component is not installed.');
 if(r.highRisk && !await bcmCompanion.ask('Run '+r.name+'?\n'+
     (r.risk||'This operation can end the current session.')))return;
 const result=await api('/api/actions-test/command/run',{command});
 if(result.output)output('actionTestLog',result.output);notify(result.message);
});

function quickControlDialog(button){
 const dialog=document.createElement('dialog');
 dialog.className='panel quick-control-dialog';
 const header=document.createElement('div');
 header.className='topline';
 const title=document.createElement('h3');
 title.textContent=button.getAttribute('aria-label')||button.textContent;
 dialog.setAttribute('aria-label',title.textContent);
 const close=document.createElement('button');
 close.className='btn tiny';
 close.textContent='Close';
 close.onclick=()=>dialog.close();
 header.append(title,close);
 const body=document.createElement('div');
 body.className='quick-control-body';
 body.textContent='Loading…';
 dialog.append(header,body);
 dialog.onclose=()=>dialog.remove();
 document.body.append(dialog);
 bcmCompanion.showDialog(dialog);
 return {dialog,body,close};
}

const quickSymbols={'steam-control':'steam-library',devices:'controllers','app-launcher':'launcher','sleep-timer':'timer','select-audio':'audio'};
for(const button of document.querySelectorAll('[data-mini-quick],[data-device-select]')){
 const key=button.dataset.miniQuick||('select-'+button.dataset.deviceSelect);
 button.prepend(bcmCompanion.symbol(quickSymbols[key]||key));
}
$('sleepTimerPanel').querySelector('h3').prepend(bcmCompanion.symbol('timer'));

function bindDeviceSelectors(root,complete){
 for(const button of root.querySelectorAll('[data-device-select]'))button.onclick=async()=>{
  const selector=button.dataset.deviceSelect;
  const {dialog,body,close}=quickControlDialog(button);
  dialog.classList.add('device-selector');
  const request=params=>api('/api/device-selection',{selector,params});
  try{
   const data=await request();
   body.replaceChildren(bcmCompanion.deviceForm(data,async params=>{
    close.disabled=true;
    try{
     const result=await request(params);
     dialog.close();
     complete(result.message);
    }finally{close.disabled=false;}
   },request));
  }catch(error){body.textContent=error.message;}
 };
}
bindDeviceSelectors($('deviceSelectionPanel'),notify);
