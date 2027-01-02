function keyOptions(selected){let keys='ABCDEFGHIJKLMNOPQRSTUVWXYZ'.split('');for(let i=1;i<=12;i++)keys.push('F'+i);const chosen=String(selected||'').toUpperCase();return keys.map(k=>`<option ${k===chosen?'selected':''}>${k}</option>`).join('')}
function shortcutModifiers(binding){return ['CTRL','ALT','SHIFT'].filter(m=>(binding.modifiers||[]).includes(m));}
function shortcutKeycapsHTML(binding){
 const mods=shortcutModifiers(binding).map(m=>m==='CTRL'?'Ctrl':m==='ALT'?'Alt':'Shift');
 const key=String(binding.key||'').toUpperCase();
 return [...mods,key].filter(Boolean).map(part=>`<kbd class="keycap">${esc(part)}</kbd>`).join('<span class="key-plus">+</span>');
}
function rowShortcutValues(row){
 const get=key=>row.querySelector(`[data-f="${key}"]`);
 return {hold_ms:Number(get('hold_ms').value),name:get('name')?.value.trim()||'',key:get('key')?.value||'',action:get('action')?.value||'',enabled:Boolean(get('enabled')?.checked),modifiers:[...row.querySelectorAll('[data-mod]')].filter(e=>e.checked).map(e=>e.dataset.mod)};
}
function shortcutRisk({key,modifiers}){
 if(!modifiers.includes('CTRL')||!modifiers.includes('ALT'))return '';
 if(/^F([1-9]|1[0-2])$/.test(key))return 'Linux reserves Ctrl + Alt + F1–F12 for TTY switching. You may lose access to the graphical session.';
 return {Escape:'KDE may let you force-close a window and lose unsaved work.',
  Backspace:'This can terminate the graphical session and discard unsaved work.',
  Delete:'This may open the system logout or shutdown dialog.'}[key]||'';
}
function showShortcutRisk(row,values){
 const warning=row.querySelector('[data-key-risk]');
 const risk=shortcutRisk(values);
 warning.textContent=risk?'Warning: '+risk:'';
 warning.hidden=!risk;
}
function updateShortcutRowSummary(row){
 const values=rowShortcutValues(row);
 showShortcutRisk(row,values);
 const name=row.querySelector('[data-shortcut-name]');if(name)name.textContent=values.name||actionLabel(values.action);
 const action=row.querySelector('[data-shortcut-action]');if(action)action.textContent=actionLabel(values.action);
 const keycaps=row.querySelector('[data-keycaps]');if(keycaps)keycaps.innerHTML=shortcutKeycapsHTML(values);
 const state=row.querySelector('[data-enabled-state]');if(state){state.textContent=values.enabled?'Enabled':'Disabled';state.className='shortcut-state '+(values.enabled?'is-enabled':'is-disabled');state.hidden=false;}
}
let shortcutRecorder=null;
function shortcutRecordingStatus(row,text){const status=row?.querySelector('[data-krecord-status]');if(status)status.textContent=text;}
function stopShortcutRecording(statusText=''){
 if(!shortcutRecorder)return;
 const {row,handler}=shortcutRecorder;
 document.removeEventListener('keydown',handler,true);
 shortcutRecorder=null;
 if(row?.isConnected){
  row.classList.remove('recording');row.removeAttribute('data-recording');
  const button=row.querySelector('[data-krecord]');
  if(button){button.textContent='Record Shortcut';button.setAttribute('aria-pressed','false');}
  shortcutRecordingStatus(row,statusText||'Press the button, then press a letter or F1–F12 with at least two modifiers. Escape cancels.');
 }
}
function shortcutComboKey(values){return String(values.key||'').toUpperCase()+'|'+shortcutModifiers(values).slice().sort().join('+');}
function startShortcutRecording(index){
 if(shortcutRecorder){if(shortcutRecorder.rowIndex===index){stopShortcutRecording('');return;}stopShortcutRecording('');}
 const row=document.querySelector('#keyboardRows [data-krow="'+index+'"]');if(!row||!keyboard)return;
 row.open=true;
 const button=row.querySelector('[data-krecord]');
 if(button){button.textContent='Press keys… (Esc to cancel)';button.setAttribute('aria-pressed','true');}
 row.classList.add('recording');row.dataset.recording='true';
 shortcutRecordingStatus(row,'Recording… Avoid Ctrl + Alt with F1–F12 (Linux TTY switch), Esc, Backspace or Del (system actions). Escape cancels.');
 const handler=event=>{
  if(!shortcutRecorder||shortcutRecorder.rowIndex!==index)return;
  event.preventDefault();event.stopPropagation();event.stopImmediatePropagation();
  if(event.ctrlKey&&event.altKey&&['Escape','Backspace','Delete'].includes(event.key)){
   stopShortcutRecording('System shortcut ignored. The binding is unchanged.');
   showShortcutRisk(row,{key:event.key,modifiers:['CTRL','ALT']});
   return;
  }
  if(event.key==='Escape'){stopShortcutRecording('');return;}
  if(['Control','Alt','Shift','Meta','OS','AltGraph','CapsLock','Tab'].includes(event.key))return;
  const code=String(event.code||'');
  const codeMatch=/^Key([A-Z])$/.exec(code);
  const codeKey=codeMatch?codeMatch[1]:(/^F([1-9]|1[0-2])$/.test(code)?code:'');
  const raw=String(event.key||'').toUpperCase();
  const key=codeKey||(/^[A-Z]$/.test(raw)?raw:(/^F([1-9]|1[0-2])$/.test(raw)?raw:''));
  if(!key){shortcutRecordingStatus(row,'Use a letter (A–Z) or F1–F12. Escape cancels.');return;}
  const modifiers=[];
  if(event.ctrlKey)modifiers.push('CTRL');
  if(event.altKey)modifiers.push('ALT');
  if(event.shiftKey)modifiers.push('SHIFT');
  if(modifiers.length<2){shortcutRecordingStatus(row,'Use at least two of Ctrl, Alt or Shift. Escape cancels.');return;}
  const combo=key+'|'+modifiers.slice().sort().join('+');
  showShortcutRisk(row,{key,modifiers});
  const conflict=[...document.querySelectorAll('#keyboardRows [data-krow]')]
   .filter(other=>Number(other.dataset.krow)!==index)
   .map(other=>({row:other,values:rowShortcutValues(other)}))
   .find(item=>shortcutComboKey(item.values)===combo);
  if(conflict){
   const conflictName=conflict.values.name||actionLabel(conflict.values.action)||'another shortcut';
   shortcutRecordingStatus(row,'That combination is already assigned to '+conflictName+'. Press another combination or Escape to cancel.');
   return;
  }
  const keyField=row.querySelector('[data-f="key"]');if(keyField)keyField.value=key;
  row.querySelectorAll('[data-mod]').forEach(box=>{box.checked=modifiers.includes(box.dataset.mod);});
  syncKeyboardDraftState();
  updateShortcutRowSummary(row);
  const label=modifiers.map(m=>m==='CTRL'?'Ctrl':m==='ALT'?'Alt':'Shift').concat(key).join(' + ');
  stopShortcutRecording('Recorded '+label+'. Select Save keyboard shortcuts to apply.');
 };
 shortcutRecorder={rowIndex:index,row,button,handler};
 document.addEventListener('keydown',handler,true);
 button?.focus({preventScroll:true});
}
function keyboardDefaultHold(action){
 return aliasTargets().find(t=>'target:'+t.target===action)?.defaultHoldMs??Math.max(1800,minHoldForAction(action));
}
function renderKeyboard(openRows){
 if(shortcutRecorder)stopShortcutRecording('');
 const open=openRows instanceof Set?openRows:new Set([...document.querySelectorAll('#keyboardRows [data-krow][open]')].map(row=>Number(row.dataset.krow)));
 const actionOptions=aliasOptions().map(x=>x.id);
 $('keyboardRows').innerHTML=keyboard.bindings.map((b,i)=>`<details class="shortcut-row controller-card" data-krow="${i}" data-details-key="keyboard-row:${esc(b.id||i)}" data-default-open="0" ${open.has(i)?'open':''}><summary><span class="shortcut-summary"><strong data-shortcut-name>${esc(b.name??b.id??'Shortcut')}</strong><small class="action-label" data-shortcut-action>${esc(actionLabel(b.action))}</small></span><span class="key-combo" data-keycaps>${shortcutKeycapsHTML(b)}</span><span class="shortcut-state ${b.enabled!==false?'is-enabled':'is-disabled'}" data-enabled-state>${b.enabled!==false?'Enabled':'Disabled'}</span></summary><div class="controller-card-body"><div class="grid2"><div class="field"><label for="keyboard-name-${i}">Shortcut name</label><input id="keyboard-name-${i}" class="keyboard-name" data-f="name" aria-label="Shortcut name" aria-description="Up to 70 characters" value="${esc(b.name??b.id??'Shortcut')}" placeholder="Shortcut name"></div><div class="field"><label for="keyboard-action-${i}">Action</label><select id="keyboard-action-${i}" data-f="action">${unavailableActionOption(b.action,actionOptions)}${actionOptions.map(a=>`<option value="${esc(a)}" ${a===b.action?'selected':''}>${esc(actionLabel(a))}</option>`).join('')}</select></div></div><div class="field shortcut-hold-field"><label for="keyboard-hold-${i}">Hold Time (ms)</label><input id="keyboard-hold-${i}" data-f="hold_ms" type="number" min="${minHoldForAction(b.action)}" max="15000" value="${esc(b.hold_ms??keyboardDefaultHold(b.action))}"></div><div class="shortcut-recorder"><button class="btn tiny" type="button" data-krecord="${i}" aria-pressed="false">Record Shortcut</button><span class="mini-note" data-krecord-status role="status">Press the button, then press a letter or F1–F12 with at least two modifiers. Escape cancels.</span></div><div class="grid2 shortcut-key-grid"><div class="field"><label for="keybind-${i}">Keybind</label><select id="keybind-${i}" data-f="key" aria-describedby="risk-${i}">${keyOptions(b.key)}</select><div class="chord-warning" role="alert" data-key-risk id="risk-${i}" hidden></div></div><div class="field"><span class="field-label">Modifiers</span><div class="check-row modifier-row">${['CTRL','ALT','SHIFT'].map(m=>`<label class="modifier-option"><input data-mod="${m}" type="checkbox" ${b.modifiers.includes(m)?'checked':''}><span>${m==='CTRL'?'Ctrl':m==='ALT'?'Alt':'Shift'}</span></label>`).join('')}</div></div></div><div class="controls shortcut-toggle-row"><input data-f="enabled" type="checkbox" role="switch" aria-label="Enable ${esc(b.name??b.id??'Shortcut')}" title="${b.enabled!==false?'Enabled':'Disabled'}" ${b.enabled!==false?'checked':''}><button class="btn tiny warning icon-only" type="button" data-kdel="${i}" title="Remove shortcut" aria-label="Remove shortcut"><svg class="bc-symbol" viewBox="0 0 24 24" width="16" height="16" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.65" stroke-linecap="round" stroke-linejoin="round"><path d="M3 6h18M8 6V4h8v2M19 6l-1 14H6L5 6M10 11v6M14 11v6"/></svg></button></div></div></details>`).join('');
 document.querySelectorAll('#keyboardRows [data-krow]').forEach((row,i)=>{
  wireShortcutName(row,keyboard.bindings[i]);
  const hold=row.querySelector('[data-f="hold_ms"]');
  row.querySelector('[data-f="action"]').addEventListener('change',event=>{
   hold.min=minHoldForAction(event.target.value);
   hold.value=keyboardDefaultHold(event.target.value);
  });
  showShortcutRisk(row,rowShortcutValues(row));
  row.querySelectorAll('input,select').forEach(field=>{field.addEventListener('input',()=>updateShortcutRowSummary(row));field.addEventListener('change',()=>updateShortcutRowSummary(row));});
  row.querySelector('[data-kdel]')?.addEventListener('click',()=>run(async()=>{
   stopShortcutRecording('');
   readKeyboard();
   const index=Number(row.dataset.krow);
   const b=keyboard.bindings[index];
   if(!b)return;
   const targetName=b.name||b.id||'this shortcut';
   if(!await bcmCompanion.confirmDelete({type:'Keyboard Shortcut',name:targetName,detail:'Save to persist the removal.',confirmLabel:'Delete'}))return;
   const currentOpen=new Set([...document.querySelectorAll('#keyboardRows [data-krow][open]')].map(item=>Number(item.dataset.krow)));
   keyboard.bindings.splice(index,1);
   const adjusted=new Set([...currentOpen].filter(value=>value!==index).map(value=>value>index?value-1:value));
   renderKeyboard(adjusted);
   syncKeyboardDraftState();
  }));
  row.querySelector('[data-krecord]')?.addEventListener('click',()=>startShortcutRecording(Number(row.dataset.krow)));
 });
 bcmCompanion.enhanceSelects($('keyboardRows'));
 applyDetailsState($('keyboardRows'));
 filterMappings('keyboard');
}
let keyboardBaseline=null;
function keyboardSnapshot(doc=keyboard){
 if(!doc||!Array.isArray(doc.bindings))return '';
 return bcmCompanion.canonicalSnapshot(doc.bindings.map(b=>({
  id:String(b.id??''),
  name:String(b.name??'').trim(),
  action:String(b.action??''),
  key:String(b.key??''),
  modifiers:[...(Array.isArray(b.modifiers)?b.modifiers:[])].sort(),
  hold_ms:Number(b.hold_ms??keyboardDefaultHold(b.action)),
  enabled:b.enabled!==false,
 })));
}
function syncKeyboardDraftState(){
 if(!keyboard||keyboardBaseline===null)return false;
 if(document.querySelectorAll('#keyboardRows [data-krow]').length===keyboard.bindings.length)readKeyboard();
 const dirty=keyboardSnapshot()!==keyboardBaseline;
 if(dirty)changedSections.add('keyboard');
 else changedSections.delete('keyboard');
 return dirty;
}
function readKeyboard(){if(!keyboard)return;keyboard.bindings=[...document.querySelectorAll('#keyboardRows [data-krow]')].map((row,i)=>Object.assign(keyboard.bindings[i],rowShortcutValues(row)))}
async function loadKeyboard(live=false){await loadAliasData();customRegistry=await api('/api/actions');const r=await api('/api/hotkeys');if(live&&(shortcutRecorder||!editorIdle('keyboard'))){deferredEditors.add('keyboard');return;}if(shortcutRecorder)stopShortcutRecording('');keyboard=r.hotkeys;renderKeyboard();keyboardBaseline=keyboardSnapshot();changedSections.delete('keyboard');renderConflicts(r.conflicts||[])}
function renderConflicts(xs){$('keyboardConflict').innerHTML=xs.length?`<div class="alertbox">Potential conflicts found in your KDE shortcut configuration:<ul>${xs.map(x=>`<li>${esc(x.combination)}: ${esc(x.line)}</li>`).join('')}</ul></div>`:'<p class="mini-note">No matching entries found in your local KDE shortcuts file. This does not rule out shortcuts from other software.</p>'}
$('keyboardAdd').onclick=()=>run(async()=>{
 const defaultAction=aliasOptions()[0];
 if(!defaultAction)throw Error('Create an action alias before adding a shortcut.');
 readKeyboard();
 const binding={id:'shortcut-'+Date.now().toString(36),name:suggestedShortcutName(defaultAction),
   key:'K',modifiers:['CTRL','SHIFT'],action:defaultAction.id,enabled:true};
 autoNamedShortcuts.add(binding);
 keyboard.bindings.push(binding);
 const open=new Set([...document.querySelectorAll('#keyboardRows [data-krow][open]')].map(item=>Number(item.dataset.krow)));
 open.add(keyboard.bindings.length-1);
 renderKeyboard(open);
 syncKeyboardDraftState();
 filterMappings('keyboard',true);
 revealContext($('keyboardRows').lastElementChild,{focus:true,initial:true});
});
$('keyboardSave').onclick=()=>run(async()=>{
 readKeyboard();
 const bindings=keyboard.bindings.slice();
 const r=await api('/api/hotkeys/save',{hotkeys:keyboard});
 keyboardBaseline=keyboardSnapshot();
 changedSections.delete('keyboard');
 bindings.forEach(binding=>autoNamedShortcuts.delete(binding));
 renderConflicts(r.conflicts||[]);
 completed(r.message,$('keyboardRows'));
});
$('keyboardRestoreDefaults').onclick=()=>run(async()=>{if(!await bcmCompanion.ask('Restore the default keyboard shortcuts? All currently saved keyboard mappings will be replaced. Controller mappings, aliases and custom actions will be kept.'))return;const r=await api('/api/hotkeys/defaults',{confirmed:true});await loadKeyboard();notify(r.message)});

const autoNamedShortcuts=new WeakSet();
function suggestedShortcutName(action){return Array.from(action.label||action.alias).slice(0,70).join('')}
function wireShortcutName(row,binding){
 const name=row.querySelector('[data-f="name"]');
 const action=row.querySelector('[data-f="action"]');
 if(!name||!action)return;
 bcmCompanion.shortcutMenu(action,aliasOptions());
 name.addEventListener('input',()=>{
  if(name.value.trim())autoNamedShortcuts.delete(binding);
  updateShortcutRowSummary(row);
 });
 action.addEventListener('change',()=>{
  const selected=aliasOptions().find(option=>option.id===action.value);
  if(selected&&autoNamedShortcuts.has(binding))name.value=suggestedShortcutName(selected);
  updateShortcutRowSummary(row);
 });
}
