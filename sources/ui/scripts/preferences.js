const systemAppearance=matchMedia('(prefers-color-scheme: dark)');
let hostSystemTheme=null;
function effectiveSystemTheme(){
 return hostSystemTheme||(systemAppearance.matches?'dark':'light');
}
function applyManagerTheme(){
 const el=$('managerTheme');
 const selected=el?el.value:'system';
 document.documentElement.dataset.theme=selected==='system'?effectiveSystemTheme():selected;
}
window.setSystemColorScheme=function(scheme){
 if(scheme==='dark'||scheme==='light'){
  hostSystemTheme=scheme;
  applyManagerTheme();
 }
};
systemAppearance.addEventListener('change',()=>{
 if(!hostSystemTheme)applyManagerTheme();
});
const assignSetting=(id,value)=>{
 if(document.activeElement!==$(id)){
  if(typeof value==='boolean')$(id).checked=value;
  else if($(id).value!==value)$(id).value=value;
 }
};
let settingsWrite=false;
async function loadManagerPreferences(){
 if(settingsWrite)return;
 const preferences=await api('/api/manager/settings');
 if(!preferences.theme||settingsWrite)return;
 if(preferences.systemTheme==='dark'||preferences.systemTheme==='light'){
  hostSystemTheme=preferences.systemTheme;
 }
 assignSetting('managerTheme',preferences.theme);
 assignSetting('startMaximized',preferences.startMaximized);
 assignSetting('updateCheck',preferences.updateCheck!==false);
 assignSetting('startupCheck',preferences.startupCheck!==false);
 $('startupCheck').disabled=!$('updateCheck').checked;
 applyManagerTheme();
}
async function saveManagerPreferences(){
 settingsWrite=true;
 applyManagerTheme();
 try{
  await api('/api/manager/settings',{theme:$('managerTheme').value,startMaximized:$('startMaximized').checked,
   startupCheck:$('startupCheck').checked,updateCheck:$('updateCheck').checked});
 }finally{settingsWrite=false;}
}
$('managerTheme').onchange=()=>run(saveManagerPreferences);
$('startMaximized').onchange=()=>run(saveManagerPreferences);
$('startupCheck').onchange=()=>run(saveManagerPreferences);
$('updateCheck').onchange=()=>run(async()=>{
 $('startupCheck').disabled=!$('updateCheck').checked;
 await saveManagerPreferences();
 await loadReleaseCheck(true);
});
window.addEventListener('focus',()=>{if($('managerTheme')?.value==='system')loadManagerPreferences().catch(()=>{});});
document.addEventListener('visibilitychange',()=>{if(!document.hidden&&$('managerTheme')?.value==='system')loadManagerPreferences().catch(()=>{});});
