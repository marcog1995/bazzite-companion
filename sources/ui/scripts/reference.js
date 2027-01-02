let refPreviewId='';
function selectedReferenceSections(){return (refDoc?.sections||[]).filter(s=>refSelected.has(s.id))}
function referenceSectionHTML(section){
 if(section.id==='ssh'){
  const entries=section.entries||[];
  const groups=new Map();
  for(const entry of entries){const key=entry.group||'SSH Commands';if(!groups.has(key))groups.set(key,[]);groups.get(key).push(entry);}
  const body=entries.length?[...groups].map(([title,rows])=>`<section class="ref-ssh-group" data-ssh-preview-group="${esc(title)}"><h5>${esc(title)}</h5>${rows.map(entry=>{
   const prefix=title+' · ';const name=entry.action.startsWith(prefix)?entry.action.slice(prefix.length):entry.action;
   const full=entry.fallback||'';
   const buttons=full?`<button class="btn tiny primary" type="button" data-copy-alias="${esc(entry.buttons)}">Copy Alias</button><button class="btn tiny" type="button" data-copy-ssh="${esc(full)}">Copy Command</button>`:`<button class="btn tiny" type="button" data-copy-ssh="${esc(entry.buttons)}">Copy Command</button>`;
   return `<div class="ref-ssh-row" data-ssh-preview-row="${esc(entry.id||name)}"><div class="ref-ssh-heading"><strong>${esc(name)}</strong><div class="controls">${buttons}</div></div><code>${esc(entry.buttons)}</code>${full?`<small>Full command: <code>${esc(full)}</code></small>`:''}${entry.input?`<small>${esc(entry.input)}</small>`:''}${entry.description?`<small>${esc(entry.description)}</small>`:''}</div>`;
  }).join('')}</section>`).join(''):'<span class="mini-note">No assigned shortcuts</span>';
  return `<div class="ref-group" data-reference-section="ssh"><h4>${esc(section.title)}</h4>${body}</div>`;
 }
 return `<div class="ref-group" data-reference-section="${esc(section.id)}"><h4>${esc(section.title)}</h4>${section.entries.length?section.entries.map(e=>`<div class="ref-row"><span class="ref-key">${referenceChordHTML(e,section.id)}</span><span>${esc(e.action)}</span><span>${esc(e.hold)}</span></div>`).join(''):'<span class="mini-note">No assigned shortcuts</span>'}</div>`;
}
function updateReferenceControls(){
 const sections=selectedReferenceSections();
 $('downloadReferencePdf').disabled=!sections.length;
}
function renderReferencePreviewSelector(){
 const sections=refDoc?.sections||[];
 $('referencePreviewSelector').innerHTML=sections.map(s=>`<button class="reference-preview-tab" type="button" role="tab" data-ref-preview="${esc(s.id)}" aria-selected="${s.id===refPreviewId}" tabindex="${s.id===refPreviewId?'0':'-1'}">${esc(s.title)} <span class="mini-note">(${s.entries.length})</span></button>`).join('');
 document.querySelectorAll('[data-ref-preview]').forEach(button=>button.onclick=()=>{refPreviewId=button.dataset.refPreview;renderReferencePreview();});
}
function renderReferencePreview(){
 const sections=refDoc?.sections||[];
 let section=sections.find(item=>item.id===refPreviewId);
 if(!section){section=sections[0]||null;refPreviewId=section?.id||'';}
 document.querySelectorAll('[data-ref-preview]').forEach(button=>{const active=button.dataset.refPreview===refPreviewId;button.setAttribute('aria-selected',String(active));button.tabIndex=active?0:-1;});
 bcmCompanion.sectionChanged($('referencePreviewSelector'));
 $('referencePreview').innerHTML=section?referenceSectionHTML(section):'<p class="mini-note">No saved reference sections are available.</p>';
}
function referenceChordHTML(e,which){
 if(which==='ssh')return `<code>${esc(e.buttons)}</code>`;
 if(which==='keyboard'||!e.tokens?.length)return String(e.buttons??'').split(' + ').map(part=>`<kbd class="keycap">${esc(part)}</kbd>`).join('<span class="keycap-plus">+</span>');
 return e.tokens.map(k=>{let [sym,label]=buttonVisual(k,which);return `<span class="reference-button" title="${esc(label)}" aria-label="${esc(label)}"><span class="key-symbol">${buttonGlyph(k,which,sym)}</span></span>`}).join('<span class="reference-plus">+</span>');
}
async function loadReference(){
 refDoc=await api('/api/reference');
 const sections=refDoc?.sections||[];
 const ids=sections.map(s=>s.id);
 refSelected=new Set([...refSelected].filter(id=>ids.includes(id)));
 if(!ids.includes(refPreviewId))refPreviewId=ids[0]||'';
 $('referenceSelection').innerHTML=sections.map(s=>`<label class="ref-choice"><input type="checkbox" data-refsection="${esc(s.id)}" ${refSelected.has(s.id)?'checked':''}> ${esc(s.title)} <span class="mini-note">(${s.entries.length})</span></label>`).join('');
 document.querySelectorAll('[data-refsection]').forEach(el=>el.onchange=()=>{if(el.checked)refSelected.add(el.dataset.refsection);else refSelected.delete(el.dataset.refsection);updateReferenceControls();});
 renderReferencePreviewSelector();renderReferencePreview();updateReferenceControls();
}
// Configuration archives are JSON, separate from printable Shortcut Reference.
// Only SAVED settings are exported. Unsaved form changes are intentionally not included.
const PROFILE_FILENAMES={
 displays:'Bazzite-Companion-Display-Profiles.json',
 controllers:'Bazzite-Companion-Controllers.json',
 keyboard:'Bazzite-Companion-Keyboard.json'
};
async function exportConfiguration(section){
 const filename=PROFILE_FILENAMES[section];
 // Open the native Save As dialog before any network await, so Chromium
 // retains the user gesture required for showSaveFilePicker().
 let handle=null;
 if(typeof window.showSaveFilePicker==='function'){
   try{handle=await window.showSaveFilePicker({suggestedName:filename,types:[{description:'Bazzite Companion configuration (JSON)',accept:{'application/json':['.json']}}]})}
   catch(e){if(e.name==='AbortError')return;if(e.name!=='SecurityError'&&e.name!=='NotSupportedError')throw e;}
 }
 const doc=await api('/api/profile/export?section='+encodeURIComponent(section));
 const data=JSON.stringify(doc,null,2)+'\n';
 if(handle){
   const writer=await handle.createWritable();
   await writer.write(data);
   await writer.close();
   notify('Configuration exported.');
 }else{
   saveBlob(new Blob([data],{type:'application/json'}),filename);
 }
}
async function importConfiguration(section){
 const picker=$('configurationFileInput');picker.value='';
 const file=await new Promise(resolve=>{
   picker.onchange=()=>resolve(picker.files?.[0]||null);
   picker.oncancel=()=>resolve(null);
   picker.click();
 });
 if(!file)return;
 if(file.size>500000)throw Error('Configuration file is too large. Maximum 500 KB.');
 let doc;
 try{doc=JSON.parse(await file.text())}catch(e){throw Error('Not a valid JSON configuration file.')}
 if(doc.format!=='bazzite-companion-manager-profile'||doc.schema!==1||doc.section!==section)throw Error('This file is not a '+section+' configuration archive.');
 const description=section==='controllers'?'ALL FOUR controllers':section==='displays'?'ALL Standard and Streaming display profiles':'ALL keyboard shortcuts';
 if(!await bcmCompanion.ask('Import '+file.name+'?\n\nThis REPLACES '+description+' on this computer. Existing settings in this section will be overwritten.\n\nExport your current settings first if you want a copy.'))return;
 const response=await api('/api/profile/import',{section,document:doc});
 const editor={displays:'screens-profiles',controllers:'controller-mappings',keyboard:'keyboard'}[section];
 changedSections.delete(editor);
 if(section==='displays')changedSections.delete('screens');
 completed(response.message);
 if(section==='displays'){await loadScreens();await loadAliases()}
 if(section==='controllers'){await loadController()}
 if(section==='keyboard'){await loadKeyboard()}
}
for(const [section,exp,imp] of [
 ['displays','screenExport','screenImport'],
 ['controllers','controllerExport','controllerImport'],
 ['keyboard','keyboardExport','keyboardImport']
]){
 $(exp).onclick=()=>run(async()=>exportConfiguration(section));
 $(imp).onclick=()=>run(async()=>importConfiguration(section));
}
