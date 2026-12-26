__DISPLAY_LAYOUT__
__INTEGRATIONS__
__COMPANION_TOOLS__
// Shared 32x32 controller glyphs: the same vectors are used in KDE, Remote,
// printable PDF; avoid font-dependent View/Menu symbols.
const BCM_GLYPHS = __CONTROLLER_GLYPHS__;
function bcmGlyphOps(which,key){return (BCM_GLYPHS[which]||{})[key]||[['r',5,9,22,14],['t',String(key)]]}
function bcmSvgGlyph(which,key,size=25){
 const escGlyph=s=>String(s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
 const ops=bcmGlyphOps(which,key).map(op=>{
  if(op[0]==='l')return `<line x1="${op[1]}" y1="${op[2]}" x2="${op[3]}" y2="${op[4]}"/>`;
  if(op[0]==='r')return `<rect x="${op[1]}" y="${op[2]}" width="${op[3]}" height="${op[4]}" rx="2"/>`;
  if(op[0]==='c')return `<circle cx="${op[1]}" cy="${op[2]}" r="${op[3]}"/>`;
  if(op[0]==='p')return `<polygon points="${Array.from({length:(op.length-1)/2},(_,i)=>op[1+i*2]+','+op[2+i*2]).join(' ')}"/>`;
  if(op[0]==='t')return `<text x="16" y="16" stroke="none" fill="currentColor" font-size="${op[1].length>2?10:13}" text-anchor="middle" dominant-baseline="central" font-family="system-ui,Arial" font-weight="700">${escGlyph(op[1])}</text>`;
  return '';
 }).join('');
 return `<svg width="${size}" height="${size}" viewBox="0 0 32 32" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" role="img" aria-label="${escGlyph(key)}">${ops}</svg>`;
}

'use strict';

// Category pickers are rendered inside the page so all options remain legible in KDE Chromium.
function initCategoryPickers(){
 const pickers=[...document.querySelectorAll('[data-category-picker]')];
 const closeAll=(except)=>pickers.forEach(p=>{if(p!==except){p.querySelector('.category-options').hidden=true;p.querySelector('.category-current').setAttribute('aria-expanded','false')}});
 for(const picker of pickers){
  const field=picker.querySelector('input'),trigger=picker.querySelector('.category-current'),menu=picker.querySelector('.category-options');
  trigger.addEventListener('click',()=>{const shouldOpen=menu.hidden;closeAll();menu.hidden=!shouldOpen;trigger.setAttribute('aria-expanded',String(shouldOpen));if(shouldOpen)([...menu.querySelectorAll('[data-category-value]')].find(b=>b.getAttribute('aria-selected')==='true'&&!b.hidden)||menu.querySelector('[data-category-value]:not([hidden])'))?.focus()});
  menu.querySelectorAll('[data-category-value]').forEach(choice=>choice.addEventListener('click',()=>{
   field.value=choice.dataset.categoryValue;
   menu.querySelectorAll('[data-category-value]').forEach(btn=>btn.setAttribute('aria-selected',String(btn===choice)));
   const caret=document.createElement('span');caret.setAttribute('aria-hidden','true');caret.textContent='▾';
   trigger.replaceChildren(document.createTextNode(choice.textContent+' '),caret);
   menu.hidden=true;trigger.setAttribute('aria-expanded','false');trigger.focus();
  }));
  picker.addEventListener('keydown',event=>{if(event.key==='Escape'){menu.hidden=true;trigger.setAttribute('aria-expanded','false');trigger.focus()} });
 }
 document.addEventListener('click',event=>{if(!event.target.closest('[data-category-picker]'))closeAll()});
}
initCategoryPickers();

const TOKEN='__SESSION_TOKEN__';
const $=id=>document.getElementById(id);
let preferredController='steam',controllerPreferenceInitialized=false,controllersInstalled=false;const CONTROLLER_ORDER=['steam','dualsense','dualshock4','xbox'];
let screens=null,screenBaseline=null,curScreen='',detectedDisplays=[],detectedAudio={available:false,outputs:[],current:null},audioOptionTargets=new Map();let controller=null,controllerKind='steam';let keyboard=null;let customRegistry={actions:{}},aliasRegistry=null,refDoc=null,refSelected=new Set();
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
// Expandable sections keep open state only while the user remains on the same page or tab.
const detailsState=new Map();
const detailsScopes=new Map();
let detailsResetting=false;
let aliasSearchActive=false;
function detailsKeyFor(el){
 if(!el||el.tagName!=='DETAILS')return '';
 if(el.dataset.detailsKey)return el.dataset.detailsKey;
 if(el.id)return 'id:'+el.id;
 if(el.dataset.aliasGroup)return 'alias-group:'+el.dataset.aliasGroup;
 if(el.dataset.sshGroup)return 'ssh-group:'+el.dataset.sshGroup;
 if(el.dataset.dependencyGroup)return 'dependency-group:'+el.dataset.dependencyGroup;
 if(el.dataset.diagnosticCategory)return 'diagnostic-category:'+el.dataset.diagnosticCategory;
 if(el.dataset.detailKey)return 'detail:'+el.dataset.detailKey;
 return '';
}
function detailsDefaultFor(el){
 if(el.dataset.detailsDefault!==undefined)return el.dataset.detailsDefault==='1';
 const open=el.dataset.defaultOpen!==undefined?el.dataset.defaultOpen==='1':el.open;
 el.dataset.detailsDefault=open?'1':'0';
 return open;
}
function detailsScopeFor(el){
 const panel=el?.closest?.('.tab-panel');
 if(panel?.id)return panel.id;
 const view=el?.closest?.('.view');
 return view?.id||'global';
}
function detailsInActiveScope(el){
 if(detailsResetting)return false;
 const scope=detailsScopeFor(el);
 if(scope==='global'||scope===currentTab)return true;
 const page=pageOfTab(currentTab);
 return Boolean(page&&scope===page&&!el.closest('.tab-panel'));
}
function applyDetailsState(root=document){
 if(!root)return;
 const list=root.tagName==='DETAILS'?[root]:[...(root.querySelectorAll?root.querySelectorAll('details'):[])];
 for(const el of list){
  const key=detailsKeyFor(el);if(!key)continue;
  el.dataset.detailsKey=key;
  detailsDefaultFor(el);
  if(el.dataset.detailsTracked!=='1'){
   el.dataset.detailsTracked='1';
   el.addEventListener('toggle',()=>{
    if(detailsResetting||!detailsInActiveScope(el))return;
    if(aliasSearchActive&&(key.startsWith('alias-group:')||key.startsWith('ssh-group:')))return;
    detailsState.set(key,el.open);
    detailsScopes.set(key,detailsScopeFor(el));
   });
  }
  if(detailsState.has(key)){const open=detailsState.get(key);if(el.open!==open)el.open=open;}
 }
}
function resetDetailsForRoute(oldPage,oldTab,pageChanged){
 detailsResetting=true;
 try{
  const root=pageChanged?$(oldPage):($(oldTab)||$(oldPage));
  if(root){
   for(const el of root.querySelectorAll('details')){
    if(!pageChanged){
     const panel=el.closest('.tab-panel');
     if(panel&&panel.id!==oldTab)continue;
    }
    if(!detailsKeyFor(el))continue;
    const open=detailsDefaultFor(el);
    if(el.open!==open)el.open=open;
   }
  }
  const leftScopes=pageChanged?new Set([oldPage,...(NAV_REGISTRY[oldPage]?.tabs?.map(item=>item.id)||[])]):new Set([oldTab]);
  for(const [key,scope] of [...detailsScopes]){
   if(leftScopes.has(scope)){detailsState.delete(key);detailsScopes.delete(key);}
  }
 }finally{detailsResetting=false;}
}
// kind: false for success, true for a failure, 'notice' for a blocked or incomplete request.
function notify(message,kind=false){
 const bad=kind===true;
 if(bad&&$('guidedDialog').open){$('guidedError').textContent=message;$('guidedError').hidden=false;}
 const toast=$('toast');
 toast.textContent=message;
 toast.className='toast'+(bad?' bad':kind==='notice'?' notice':'');
 toast.style.display='block';
 clearTimeout(notify.h);
 notify.h=setTimeout(()=>toast.style.display='none',5000);
}
async function api(path,data,keepalive=false,signal){const opts={keepalive,signal,headers:{'X-Bazzite-Token':TOKEN}};if(data!==undefined){opts.method='POST';opts.headers['Content-Type']='application/json';opts.body=JSON.stringify(data)}let res=await fetch(path,opts),r=await res.json();if(!res.ok)throw Error(r.error||'Request failed');return r}
function revealContext(target,{focus=false,initial=false}={}){
 if(!target)return;
 requestAnimationFrame(()=>requestAnimationFrame(()=>{
  if(!target.isConnected||!target.getClientRects().length)return;
  const control=focus?(target.matches('input:not([type=hidden]),textarea,select')?target:
    target.querySelector('input:not([type=hidden]):not([disabled]),textarea:not([disabled]),select:not([disabled])')):null;
  let scroll=target.parentElement;
  while(scroll&&scroll!==document.body&&!/(auto|scroll)/.test(getComputedStyle(scroll).overflowY))scroll=scroll.parentElement;
  const root=!scroll||scroll===document.body?document.scrollingElement:scroll;
  const bounds=root===document.scrollingElement?{top:0,bottom:innerHeight}:root.getBoundingClientRect();
  const rect=target.getBoundingClientRect();
  const visibleTop=bounds.top+8,visibleBottom=bounds.bottom-8;
  const bottom=control?Math.min(control.getBoundingClientRect().bottom,rect.top+visibleBottom-visibleTop):initial?Math.min(rect.bottom,rect.top+Math.min(190,visibleBottom-visibleTop)):Math.min(rect.bottom,rect.top+visibleBottom-visibleTop);
  const delta=rect.top<visibleTop?rect.top-visibleTop:bottom>visibleBottom?bottom-visibleBottom:0;
  if(delta)root.scrollBy({top:delta,behavior:matchMedia('(prefers-reduced-motion: reduce)').matches?'auto':'smooth'});
  if(control)control.focus({preventScroll:true});
 }));
}
document.addEventListener('click',event=>{
 const summary=event.target.closest('summary');
 if(summary?.parentElement.matches('details')&&!summary.parentElement.open)
  revealContext(summary.parentElement,{initial:true});
},true);
document.addEventListener('invalid',event=>revealContext(event.target,{focus:true}),true);
document.addEventListener('bcm-reveal',event=>revealContext(event.target,{focus:event.detail?.focus,initial:true}));
async function run(fn){try{await fn()}catch(e){notify(e.message,true)}}
function output(id,txt){const el=$(id),view=el.closest('.view');if(view&&!view.classList.contains('visible'))return;el.hidden=false;el.textContent=txt}
let currentTab='overview';
let desktopPreferences;
function monitorDashboard(){
 bcmCompanion.monitor($('pcPanels'),data=>api('/api/pc-status',data),()=>currentTab==='overview'?desktopPreferences:null,null,true);
}
api('/api/desktop',{op:'get'}).then(data=>{desktopPreferences=data;monitorDashboard();}).catch(()=>{});
const onRemotePage=()=>pageOfTab(currentTab)==='bcm-remote';
let installedModules={};
function updateCategoryChoices(){
 document.querySelectorAll('[data-category-picker]').forEach(picker=>{
  const field=picker.querySelector('input'),trigger=picker.querySelector('.category-current');
  picker.querySelectorAll('[data-category-value]').forEach(choice=>{
   choice.hidden=choice.dataset.categoryValue!=='custom'&&!installedModules[choice.dataset.categoryValue];
  });
  if(field.value!=='custom'&&!installedModules[field.value]){
   trigger.title='This category is unavailable until its feature is installed. Choose a different category.';
  }else trigger.removeAttribute('title');
 });
}
