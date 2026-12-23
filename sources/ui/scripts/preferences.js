const systemAppearance=matchMedia('(prefers-color-scheme: dark)');
function applyManagerTheme(){
 const selected=$('managerTheme').value;
 document.documentElement.dataset.theme=selected==='system'?(systemAppearance.matches?'dark':'light'):selected;
}
systemAppearance.addEventListener('change',applyManagerTheme);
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
 assignSetting('managerTheme',preferences.theme);
 assignSetting('startMaximized',preferences.startMaximized);
 assignSetting('updateCheck',preferences.updateCheck!==false);
 applyManagerTheme();
}
async function saveManagerPreferences(){
 settingsWrite=true;
 applyManagerTheme();
 try{
  await api('/api/manager/settings',{theme:$('managerTheme').value,startMaximized:$('startMaximized').checked,
   updateCheck:$('updateCheck').checked});
 }finally{settingsWrite=false;}
}
$('managerTheme').onchange=()=>run(saveManagerPreferences);
$('startMaximized').onchange=()=>run(saveManagerPreferences);
$('updateCheck').onchange=()=>run(async()=>{await saveManagerPreferences();await loadReleaseCheck();});
$('resetAppearance').onclick=()=>run(async()=>{
 $('managerTheme').value='system';
 $('startMaximized').checked=true;
 await saveManagerPreferences();
});
