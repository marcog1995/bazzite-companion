async function loadAliasData(){aliasRegistry=await api('/api/aliases')}
function aliasTargets(){return aliasRegistry?.targets||[]}
function assignedAliases(){return aliasTargets().filter(t=>t.aliases?.length)}
function aliasOptions(){return assignedAliases().map(t=>({id:'target:'+t.target,alias:t.aliases[0],aliases:t.aliases||[],category:t.category,label:t.appKind?bcmCompanion.appLabel(t.appKind,t.label):t.label,risk:t.risk}))}
function captureAliasEdits(){if(!aliasRegistry)return;for(const input of document.querySelectorAll('[data-alias-primary]')){
 const target=input.dataset.aliasPrimary,name=input.value.trim();
 if(target.startsWith('hdr:')){for(const [key,value] of Object.entries(aliasRegistry.preferences.extra))if(value===target)delete aliasRegistry.preferences.extra[key];if(name)aliasRegistry.preferences.extra[name]=target;}
 else aliasRegistry.preferences.overrides[target]=name;
}}
function aliasPendingMessage(saved,value){
 const pending=value!==saved;
 if(!pending)return '';
 if(!saved)return 'Unsaved new alias: '+value;
 if(!value)return 'Saved alias "'+saved+'" will be removed when saved.';
 return 'Saved: '+saved+' · Pending edit: '+value;
}
function updateAliasPending(input){
 const row=input.closest('[data-alias-row]');if(!row)return;
 const saved=row.dataset.savedAlias||'';
 const message=aliasPendingMessage(saved,input.value.trim());
 row.classList.toggle('has-pending',Boolean(message));
 const meta=row.querySelector('[data-alias-pending]');
 if(meta){meta.hidden=!message;meta.textContent=message;}
}
function renderAliases(){
 const order=['audio','clipboard','displays','power','session','steam','system','custom'];
 const targets=[...aliasTargets()].sort((a,b)=>{const i=order.indexOf(a.category),j=order.indexOf(b.category);return (i<0?100:i)-(j<0?100:j)||a.label.localeCompare(b.label)});
 const prefs=aliasRegistry.preferences||{overrides:{},extra:{}};
 const groups=new Map();for(const t of targets){const group=t.category||'other';if(!groups.has(group))groups.set(group,[]);groups.get(group).push(t)}
 $('aliasActionRows').innerHTML=[...groups].map(([category,rows])=>{
  const groupOpen=detailsState.get('alias-group:'+category)===true;
  return `<details class="command-section" data-alias-group="${esc(category)}" data-details-key="alias-group:${esc(category)}" data-default-open="0"${groupOpen?' open':''}><summary>${esc(category[0].toUpperCase()+category.slice(1))} <span class="mini-note" data-alias-count>(${rows.length})</span></summary><div class="command-body">${rows.map(t=>{
 const defaultName=t.defaultAlias||'';
 const value=t.target.startsWith('hdr:')?(Object.entries(prefs.extra).find(([n,v])=>v===t.target)?.[0]||''):(Object.prototype.hasOwnProperty.call(prefs.overrides,t.target)?prefs.overrides[t.target]:defaultName);
 const saved=t.aliases?.[0]||'';
 const command=t.command||'';
 const search=[t.label,t.category||'',t.target,value,saved,defaultName].join(' ');
 const pending=value!==saved;
 const pendingMessage=aliasPendingMessage(saved,value);
 const statusBadge=saved?'<span class="badge success" data-alias-state="configured">Configured</span>':'<span class="badge neutral" data-alias-state="unconfigured">Not configured</span>';
 const copyButtons=[
  saved?`<button class="btn tiny primary" type="button" data-copy-alias="${esc(saved)}">Copy Alias</button>`:'',
  command?`<button class="btn tiny" type="button" data-copy-ssh="${esc(command)}">Copy Command</button>`:''
 ].filter(Boolean).join('');
 const technical=`<details class="alias-technical alias-full-command" data-details-key="alias-full:${esc(t.target)}" data-default-open="0"><summary>Technical details</summary><div class="alias-technical-body"><dl class="device-info-list"><div><dt>Action ID</dt><dd>${esc(t.target)}</dd></div><div><dt>Full command</dt><dd>${command?`<code class="ssh-command">${esc(command)}</code>`:'No registered command is available for this action.'}</dd></div></dl></div></details>`;
 return `<div class="alias-row ${saved?'has-alias':''}${pending?' has-pending':''}" data-alias-row data-alias-search="${esc(search)}" data-saved-alias="${esc(saved)}">
  <div class="alias-main">
   <div class="alias-identity"><strong>${esc(t.label)}</strong>${statusBadge}</div>
   <label class="field alias-field"><span class="field-label">Alias</span>${saved.length>18?`<code class="alias-full">${esc(saved)}</code>`:''}<input data-alias-primary="${esc(t.target)}" aria-label="Alias for ${esc(t.label)}" placeholder="No alias" maxlength="71" value="${esc(value)}"><span class="alias-field-meta" data-alias-pending${pendingMessage?'':' hidden'}>${esc(pendingMessage)}</span></label>
   <div class="alias-copy-controls">${copyButtons}</div>
  </div>
  ${technical}
 </div>`;
 }).join('')}</div></details>`;}).join('');
 applyDetailsState($('aliasActionRows'));
 const covered=new Set(targets.map(target=>target.command));
 const additionalGroups=bcmCompanion.actionGroups(aliasRegistry.commands||[]).filter(group=>group.id!=='aliases')
  .map(group=>({...group,entries:group.entries.filter(entry=>!covered.has(entry.command)||entry.input)}))
  .filter(group=>group.entries.length);
 $('sshAdditional').hidden=!additionalGroups.length;
 $('sshCatalog').innerHTML=additionalGroups.map(group=>`<details class="command-section" data-ssh-group="${esc(group.id)}" data-default-open="0"><summary>${esc(group.title)} <span class="mini-note">(${group.entries.length})</span></summary><div class="command-body">${group.entries.map(entry=>`<div class="ssh-entry"><div><strong>${esc(entry.name)}</strong>
  <p class="mini-note">${esc(entry.description)}</p>${entry.input?`<p class="mini-note">${esc(entry.input)}</p>`:''}
  ${entry.risk?`<p class="mini-note">${esc(entry.risk)}</p>`:''}${sshCommandHTML(entry.command)}</div></div>`).join('')}</div></details>`).join('');
 applyDetailsState($('sshCatalog'));
 filterAliasRows();
}
function filterAliasRows(){
 const query=($('aliasSearch')?.value||'').trim().toLowerCase();
 const searching=Boolean(query);
 const wasSearching=aliasSearchActive;
 aliasSearchActive=searching;
 let matches=0,total=0;
 document.querySelectorAll('#aliasActionRows details[data-alias-group]').forEach(group=>{
  let visible=0;
  group.querySelectorAll('[data-alias-row]').forEach(row=>{
   total++;
   const input=row.querySelector('[data-alias-primary]');
   const hay=(row.dataset.aliasSearch+' '+(input?.value||'')).toLowerCase();
   const show=!query||hay.includes(query);
   row.hidden=!show;
   if(show){visible++;matches++;}
  });
  group.hidden=!visible;
  const count=group.querySelector('[data-alias-count]');
  if(count)count.textContent='('+visible+')';
  if(searching){
   const reveal=visible>0;
   if(group.open!==reveal)group.open=reveal;
  }else{
   const saved=detailsState.get('alias-group:'+group.dataset.aliasGroup)===true;
   if(group.open!==saved)group.open=saved;
  }
 });
 if(wasSearching&&!searching){
  document.querySelectorAll('#aliasActionRows details[data-alias-group]').forEach(group=>{
   const saved=detailsState.get('alias-group:'+group.dataset.aliasGroup)===true;
   if(group.open!==saved)group.open=saved;
  });
 }
 const status=$('aliasSearchStatus');
 let sshMatches=0,sshGroupsTotal=0;
 document.querySelectorAll('#sshCatalog details[data-ssh-group]').forEach(group=>{
  sshGroupsTotal++;
  let visible=0;
  group.querySelectorAll('.ssh-entry').forEach(entry=>{
   const show=!query||entry.textContent.toLowerCase().includes(query);
   entry.hidden=!show;
   if(show){visible++;sshMatches++;}
  });
  group.hidden=!visible;
  if(searching){
   const reveal=visible>0;
   if(group.open!==reveal)group.open=reveal;
  }else{
   const saved=detailsState.get('ssh-group:'+group.dataset.sshGroup)===true;
   if(group.open!==saved)group.open=saved;
  }
 });
 const sshAdditional=$('sshAdditional');
 if(sshAdditional){
  sshAdditional.hidden=!sshGroupsTotal||(searching&&!sshMatches);
 }
 if(status)status.textContent=query?(matches?matches+' matching '+(matches===1?'action':'actions'):'No actions match this search.'):'';
}
function sshCommandHTML(command){
 return `<code class="ssh-command">${esc(command)}</code><button class="btn tiny" type="button" data-copy-ssh="${esc(command)}">Copy Command</button>`;
}
let aliasesBaseline=null;
function aliasesSnapshot(){
 const prefs=aliasRegistry?.preferences;
 if(!prefs)return '';
 return bcmCompanion.canonicalSnapshot({overrides:prefs.overrides||{},extra:prefs.extra||{}});
}
function syncAliasesDraftState(){
 if(!aliasRegistry?.preferences||aliasesBaseline===null)return false;
 if($('aliasActionRows')?.querySelector('input'))captureAliasEdits();
 const dirty=aliasesSnapshot()!==aliasesBaseline;
 if(dirty)changedSections.add('aliases');
 else changedSections.delete('aliases');
 return dirty;
}
async function loadAliases(live=false){const result=await api('/api/aliases?commands=1');if(live&&!editorIdle('aliases')){deferredEditors.add('aliases');return;}aliasRegistry=result;renderAliases();aliasesBaseline=aliasesSnapshot();changedSections.delete('aliases');}
$('aliasSearch').oninput=filterAliasRows;
document.addEventListener('input',event=>{if(event.target.matches?.('[data-alias-primary]'))updateAliasPending(event.target)});
$('aliasRefresh').onclick=()=>run(async()=>{if(changedSections.has('aliases')&&!await bcmCompanion.ask('Discard unsaved aliases?'))return;await loadAliases();changedSections.delete('aliases');notify('Available actions refreshed')});
$('aliasAddDefaults').onclick=()=>run(async()=>{
 captureAliasEdits();
 const prefs=aliasRegistry.preferences;
 const used=new Set([...Object.values(prefs.overrides),...Object.keys(prefs.extra)].filter(Boolean).map(a=>a.toLowerCase()));
 let added=0,conflicts=0;
 for(const target of aliasTargets()){
   const recommended=target.defaultAlias;
   if(!recommended||!target.target.startsWith('builtin:')||(prefs.overrides[target.target]||'').trim())continue;
   if(used.has(recommended.toLowerCase())){conflicts++;continue;}
   prefs.overrides[target.target]=recommended;used.add(recommended.toLowerCase());added++;
 }
 renderAliases();
 if(added)syncAliasesDraftState();
 notify(`${added} suggested aliases added${conflicts?`, ${conflicts} name conflicts skipped`:''}. Click Save aliases to apply.`);
});

$('aliasSave').onclick=()=>run(async()=>{
 captureAliasEdits();
 const prefs={version:1,overrides:{...aliasRegistry.preferences.overrides},extra:{...aliasRegistry.preferences.extra}};
 const taken=new Set(),byTarget=new Set();
 for(const [target,name] of Object.entries(prefs.overrides))if(name){
  if(!/^[A-Za-z][A-Za-z0-9-]{0,70}$/.test(name))throw Error('Invalid alias: '+name);
  if(taken.has(name.toLowerCase()))throw Error('Alias name already assigned: '+name);
  taken.add(name.toLowerCase());byTarget.add(target);
 }
 for(const [name,target] of Object.entries(prefs.extra)){
  if(!/^hdr:(enable|disable):[A-Za-z0-9_-]+$/.test(target))throw Error('Additional aliases are not supported; edit the action name instead.');
  if(!/^[A-Za-z][A-Za-z0-9-]{0,70}$/.test(name))throw Error('Invalid alias: '+name);
  if(taken.has(name.toLowerCase())||byTarget.has(target))throw Error('Each action can have only one unique alias.');
  taken.add(name.toLowerCase());byTarget.add(target);
 }
 const fields=[...$('aliasActionRows').querySelectorAll('input')];
 const submitted=fields.map(field=>field.value);
 $('aliasSave').disabled=true;
 try{
  const r=await api('/api/aliases/save',{doc:prefs});
  const result=await api('/api/aliases?commands=1');
  if(currentTab==='aliases'&&fields.some((field,index)=>field.isConnected&&field.value!==submitted[index])){
   aliasRegistry=result;
   notify('Aliases saved. New edits are still open.');
   return;
  }
  changedSections.delete('aliases');
  if(currentTab==='aliases'){aliasRegistry=result;renderAliases();aliasesBaseline=aliasesSnapshot();}
  completed(r.message,$('aliasActionRows'));
 }finally{$('aliasSave').disabled=false;}
});
$('aliasRestoreDefaults').onclick=()=>run(async()=>{if(!await bcmCompanion.ask('Restore default action aliases? Customized alias names and unassigned optional aliases will be removed. If a mapping needs a custom alias, you will be asked to reassign it first. Controller and keyboard mappings will not be changed.'))return;const r=await api('/api/aliases/defaults',{confirmed:true});await loadAliases();changedSections.delete('aliases');notify(r.message)});
