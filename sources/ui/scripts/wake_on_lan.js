let lanWakeBusy=false;
async function refreshLanWake(){
 const payload=await api('/api/lan/wake');
 if(!onRemotePage())return;
 $('lanWakeDiagnostics').innerHTML=(payload.diagnostics||[]).map(message=>'<p class="mini-note">'+esc(message)+'</p>').join('');
 $('lanWakeAdapters').innerHTML=(payload.adapters||[]).map(adapter=>{
  const copy='<button class="btn tiny" type="button" data-copy-mac="'+esc(adapter.mac)+'">Copy MAC</button>';
  const enable=adapter.canEnable?'<button class="btn tiny primary" type="button" data-lan-wake-action="enable" data-profile="'+
   esc(adapter.id)+'">Enable Wake-on-LAN</button>':'';
  const restore=adapter.canRestore?'<button class="btn tiny" type="button" data-lan-wake-action="restore" data-profile="'+
   esc(adapter.id)+'">Restore Previous Setting</button>':'';
  const available=adapter.canEnable?'Available for configuration':adapter.canRestore?'Profile inactive · saved setting available':'Unavailable';
  return '<article class="wake-device" data-lan-wake-adapter="'+esc(adapter.id)+'"><div class="wake-device-info"><div class="topline"><strong>'+
   esc(adapter.interface)+'</strong><span class="chip">'+esc(adapter.state)+'</span></div><p class="mini-note">Availability: '+
   esc(available)+'</p><p class="mini-note">MAC address <code>'+esc(adapter.mac)+'</code></p></div><div class="controls">'+
   copy+enable+restore+'</div></article>';
 }).join('')||'<p class="mini-note">Connect Ethernet to a NetworkManager wired profile, then refresh.</p>';
}
$('lanWakeRefresh').onclick=()=>run(refreshLanWake);
$('lanWakeAdapters').onclick=event=>{
 const button=event.target.closest('button');
 if(!button)return;
 const {copyMac,lanWakeAction,profile}=button.dataset;
 if(copyMac){
  run(async()=>{
   if(navigator.clipboard&&navigator.clipboard.writeText){
    await navigator.clipboard.writeText(copyMac);
   }else{
    const area=document.createElement('textarea');
    area.value=copyMac;area.style.position='fixed';area.style.opacity='0';
    document.body.appendChild(area);area.select();
    const copied=document.execCommand('copy');
    area.remove();
    if(!copied)throw Error('Clipboard is unavailable: select and copy the MAC address manually.');
   }
   notify('MAC address copied.');
  });
  return;
 }
 if(!lanWakeAction||lanWakeBusy)return;
 run(async()=>{
  lanWakeBusy=true;
  const buttons=$('lanWakePanel').querySelectorAll('button');
  buttons.forEach(item=>item.disabled=true);
  try{
   await reportWakeJob('/api/lan/wake',{id:profile,action:lanWakeAction},'lanWakeMessage');
  }
  finally{
   lanWakeBusy=false;
   buttons.forEach(item=>item.disabled=false);
   await refreshLanWake();
  }
 });
};
