const LEGACY_ACTION_LABELS={
 'session-plasma':'Switch to Desktop Mode',
 'desktop-mode':'Switch to Desktop Mode',
 'session-game':'Switch to Game Mode',
 'suspend':'Suspend PC',
 'power-off':'Power off PC',
 'reboot':'Reboot PC',
 'target:builtin:PlasmaDesktop':'Switch to Desktop Mode',
};
function actionLabel(id){
 if(!id)return 'Select an action';
 if(Object.hasOwn(LEGACY_ACTION_LABELS,id))return LEGACY_ACTION_LABELS[id];
 if(id.startsWith('target:')){
  const t=aliasOptions().find(x=>x.id===id)||aliasTargets().find(x=>'target:'+x.target===id);
  if(t?.label)return t.appKind?bcmCompanion.appLabel(t.appKind,t.label):t.label;
  return 'Unavailable action';
 }
 const byAlias=aliasTargets().find(x=>Array.isArray(x.aliases)&&x.aliases.some(a=>a===id||a.toLowerCase()===id.toLowerCase()));
 if(byAlias?.label)return byAlias.appKind?bcmCompanion.appLabel(byAlias.appKind,byAlias.label):byAlias.label;
 if(id.startsWith('user-bcm-'))return customRegistry?.names?.[id]||'Saved automation';
 return id.replace(/^audio:/,'Audio · ').replace(/^steam:/,'Steam · ').replace(/^screen:/,'Display profile · ').replace(/^user-/,'Custom · ').replace(/-/g,' ').replace(/\b\w/g,m=>m.toUpperCase());
}
function customEntry(entry){return typeof entry==='string'?{script:entry,args:[]}:{script:entry.script,args:entry.args||[]}}
function displayArg(arg){return /^[a-zA-Z0-9_./:@+-]+$/.test(arg)?arg:"'"+arg.replace(/'/g,"'\\''")+"'"}
function customArgPreview(args){return args.map(displayArg).join(' ')}
let customActionMethod='import';
const CUSTOM_METHOD_LABELS={import:'Import Script and Register',variant:'Add Variant',register:'Register Existing Script'};
function selectCustomMethod(method){
 customActionMethod=['import','variant','register'].includes(method)?method:'import';
 document.querySelectorAll('#customMethodSelector [data-custom-method]').forEach(button=>button.setAttribute('aria-pressed',String(button.dataset.customMethod===customActionMethod)));
 bcmCompanion.sectionChanged($('customMethodSelector'));
 document.querySelectorAll('#customAddPanel [data-custom-method-fields]').forEach(section=>{section.hidden=section.dataset.customMethodFields!==customActionMethod;});
 const submit=$('customActionSubmit');if(submit)submit.textContent=CUSTOM_METHOD_LABELS[customActionMethod];
 const name=$('customActionName');if(name)name.placeholder=customActionMethod==='variant'?'e.g. system-task-on':customActionMethod==='register'?'e.g. launch-browser':'e.g. system-task';
}
document.querySelectorAll('#customMethodSelector [data-custom-method]').forEach(button=>button.onclick=()=>{selectCustomMethod(button.dataset.customMethod);revealContext($('customAddPanel'),{initial:true});});
async function loadCustomActions(){
 await loadAliasData();
 customRegistry=await api('/api/actions');
 const entries=Object.entries(customRegistry.actions||{});
 const byScript=new Map();
 for(const [id,value] of entries){const entry=customEntry(value);if(!byScript.has(entry.script))byScript.set(entry.script,[]);byScript.get(entry.script).push(id);}
 $('customActionResultCount').textContent=entries.length?entries.length+(entries.length===1?' action':' actions'):'0 actions';
 $('customActionResultCount').className='badge '+(entries.length?'primary':'neutral');
 $('customActionsList').innerHTML=entries.length?entries.map(([id,value])=>{
  const entry=customEntry(value);const category=value.category||'custom';
  const label=customRegistry.names?.[id]||aliasTargets().find(t=>t.target==='custom:'+id)?.label||id.replace(/^user-/,'').replace(/-/g,' ');
  const alias=aliasTargets().find(t=>t.target==='custom:'+id)?.aliases?.join(', ')||'';
  const siblings=(byScript.get(entry.script)||[]).filter(other=>other!==id);
  const shared=siblings.length;
  return `<div class="custom-action-row" data-custom-action="${esc(id)}" data-custom-script="${esc(entry.script)}">
   <div class="custom-action-head"><div><strong>${esc(label)}</strong> <span class="mini-note">${esc(category[0].toUpperCase()+category.slice(1))}</span></div><button class="btn tiny warning" type="button" data-remove-custom="${esc(id)}">Unregister</button></div>
   <div class="custom-action-meta">
    <span class="badge ${alias?'success':'neutral'}">${alias?'Alias: '+esc(alias):'No alias assigned'}</span>
    ${shared?`<span class="badge primary">Variant</span><span class="mini-note">Shared script with ${shared+1} actions</span>`:`<span class="mini-note">Own script</span>`}
    <span class="filename">~/.local/share/bazzite-companion-manager/actions/${esc(entry.script)}</span>
    ${entry.args.length?`<code>${esc(customArgPreview(entry.args))}</code>`:''}
   </div>
  </div>`;
 }).join(''):'<div class="empty">No custom actions registered.</div>';
 const scripts=[...new Set(entries.map(([_,value])=>customEntry(value).script))].sort();
 const select=$('variantScript'),preferred=select.value;
 select.innerHTML=scripts.length?scripts.map(f=>`<option value="${esc(f)}">${esc(f)}</option>`).join(''):'<option value="">Import or register a script first</option>';
 if(scripts.includes(preferred))select.value=preferred;
 document.querySelectorAll('[data-remove-custom]').forEach(el=>el.onclick=()=>run(async()=>{const name=customRegistry.names?.[el.dataset.removeCustom]||'this action';if(!await bcmCompanion.confirmDelete({type:'Custom Action',name,detail:'Its managed script will also be deleted if no other action uses it.'}))return;const result=await api('/api/actions/delete',{action:el.dataset.removeCustom});await loadCustomActions();completed(result.message) }));
}
$('browseCustomScript').onclick=()=>$('customImportFile').click();
// Only replace a filename-generated suggestion. User-entered action names win.
let customSuggestedName='';
$('customImportFile').addEventListener('change',()=>{
 const file=$('customImportFile').files[0];
 $('customImportFileLabel').textContent=file?file.name+' ('+Math.round(file.size/1024)+' KiB)':'No file selected';
 if(!file)return;
 const field=$('customActionName');
 const suggested=file.name.replace(/\.[^.]+$/,'').toLowerCase().replace(/[^a-z0-9-]/g,'-').replace(/^-+|-+$/g,'').slice(0,41);
 if(!field.value.trim() || field.value.trim()===customSuggestedName){
   field.value=suggested;
   customSuggestedName=suggested;
 }
});
function syncCustomDraftState(){
 const hasInput=Boolean($('customActionName')?.value.trim()||$('customActionArgs')?.value||$('customActionScript')?.value.trim()||$('customImportFile')?.files?.length);
 if(hasInput)changedSections.add('custom');
 else changedSections.delete('custom');
 return hasInput;
}
function readFileBase64(file){return new Promise((resolve,reject)=>{const reader=new FileReader();reader.onload=()=>resolve(String(reader.result).split(',')[1]);reader.onerror=()=>reject(Error('Could not read the selected file'));reader.readAsDataURL(file)})}
$('customActionSubmit').onclick=()=>run(async()=>{
 const method=customActionMethod;
 const slug=$('customActionName').value.trim();
 const args=$('customActionArgs').value;
 const category=$('customActionCategory').value;
 if(!slug)throw Error('Enter an action name.');
 if(method==='import'){
  const file=$('customImportFile').files[0];
  if(!file)throw Error('Choose a script file using the file picker first.');
  if(file.size>384*1024)throw Error('Script exceeds the 384 KiB import limit.');
  if(!await bcmCompanion.ask(`Install a copy of ${file.name} into the dedicated actions directory and register user-${slug}?\n\nOnly import code you trust. The script will be executable by your Linux user account.`))return;
  const r=await api('/api/actions/import',{slug,filename:file.name,content_b64:await readFileBase64(file),args,category});
  $('customImportFile').value='';$('customImportFileLabel').textContent='No file selected';$('customActionName').value='';$('customActionArgs').value='';customSuggestedName='';
  await loadCustomActions();
  if(r.script){const options=[...$('variantScript').options];if(options.some(option=>option.value===r.script))$('variantScript').value=r.script;}
  changedSections.delete('custom');completed(r.message,$('customAddPanel'));
 }else if(method==='variant'){
  const script=$('variantScript').value;if(!script)throw Error('Choose an installed script first.');
  const r=await api('/api/actions/register',{slug,script,args,category});
  $('customActionName').value='';$('customActionArgs').value='';
  await loadCustomActions();changedSections.delete('custom');completed(r.message,$('customAddPanel'));
 }else{
  const script=$('customActionScript').value.trim();if(!script)throw Error('Enter an executable filename in the actions directory.');
  const r=await api('/api/actions/register',{slug,script,args,category});
  $('customActionName').value='';$('customActionScript').value='';$('customActionArgs').value='';
  await loadCustomActions();changedSections.delete('custom');completed(r.message,$('customAddPanel'));
 }
});
selectCustomMethod('import');
const copyTextToClipboard=bcmCompanion.copyText;
document.addEventListener('click',event=>{
 const button=event.target.closest?.('[data-copy-ssh],[data-copy-alias]');
 if(!button)return;
 const alias=button.dataset.copyAlias;
 const text=alias!==undefined?alias:button.dataset.copySsh;
 if(!text)return;
 run(async()=>{await copyTextToClipboard(text);notify(alias!==undefined?'Alias copied.':'SSH command copied.');});
});
