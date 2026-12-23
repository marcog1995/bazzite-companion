
let actionTestGroups=[],actionFavorites={},actionFavoriteBusy=false,actionFavoriteRevision=0;
let visibleActionGroups=[];
function testCategory(){return visibleActionGroups.find(g=>g.id===$('actionTestCategory').value)}
function testEntry(){return testCategory()?.entries.find(e=>e.id===$('actionTestOperation').value)}
function renderActionFavorite(){
 const e=testEntry(),control=$('actionTestFavorite'),favorite=e&&Object.hasOwn(actionFavorites,e.id);
 control.disabled=!e||actionFavoriteBusy;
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
function renderTestAction(){const e=testEntry();renderActionFavorite();
 const run=$('actionTestExecute');
 run.disabled=$('actionTestPreview').disabled=!e;
 if(run){run.classList.toggle('warning',Boolean(e?.highRisk));run.classList.toggle('primary',!e?.highRisk);run.textContent='Run Action';}
 if(!e){$('actionTestDescription').textContent='No actions are available for this category.';return;}
 $('actionTestDescription').innerHTML=`<strong>${esc(e.name)}</strong><p class="mini-note">${esc(e.description)}</p><code class="ssh-command">${esc(e.command)}</code><p class="mini-note">Required module: ${esc(e.component)}${e.risk?' · WARNING: '+esc(e.risk):''}</p>`;
}
function renderTestCategory(){const group=testCategory();$('actionTestOperation').innerHTML=(group?.entries||[]).map(e=>`<option value="${esc(e.id)}">${esc(e.name)}</option>`).join('');renderTestAction()}
async function loadActionsTest(live=false){
 const revision=++actionFavoriteRevision;
 const r=await api('/api/actions-test');
 if(live&&!editorIdle('steam')){deferredEditors.add('steam');return;}
 actionTestGroups=(r.groups||[]).map(group=>({...group,entries:group.entries.filter(action=>action.component!=='clipboard')}))
  .filter(group=>group.entries.length);
 if(revision===actionFavoriteRevision&&!actionFavoriteBusy)actionFavorites=r.favorites||{};
 filterActions($('actionTestCategory').value,$('actionTestOperation').value);
}
$('actionSearch').oninput=()=>filterActions($('actionTestCategory').value,$('actionTestOperation').value);
function filterActions(previousGroup,previousAction){
 const q=$('actionSearch').value.trim().toLowerCase();
 visibleActionGroups=actionTestGroups.map(g=>({...g,entries:g.entries.filter(e=>
  [g.title,e.name,e.description,e.command,e.id].join(' ').toLowerCase().includes(q))})).filter(g=>g.entries.length);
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
 if(preview.highRisk && !confirm('Run '+e.name+'?\n\n'+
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
 if(r.highRisk && !confirm('Run '+r.name+'?\n'+
     (r.risk||'This operation can end the current session.')))return;
 const result=await api('/api/actions-test/command/run',{command});
 if(result.output)output('actionTestLog',result.output);notify(result.message);
});
