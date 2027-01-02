let lanWakeBusy=false;
async function refreshLanWake(){
 const payload=await api('/api/lan/wake');
 if(!onRemotePage()&&!(currentTab==='manager-settings'&&!installedModules['bcm-remote']))return;
 $('lanWakeDiagnostics').innerHTML=(payload.diagnostics||[]).map(message=>'<p class="mini-note">'+esc(message)+'</p>').join('');
 $('lanWakeAdapters').innerHTML=(payload.adapters||[]).map(adapter=>{
  const driver=adapter.supported==null?'Unknown · authorization required':!adapter.supported?'Unsupported':adapter.enabled?'Enabled':'Disabled';
  const checked=adapter.source==='saved'?'Last verified '+new Date(adapter.checked*1000).toLocaleString():'Driver';
  const verify=adapter.canVerify?'<button class="btn tiny" type="button" data-lan-wake-action="verify" data-profile="'+esc(adapter.id)+'">Check driver</button>':'';
  const disable=adapter.canDisable?'<button class="btn tiny" type="button" data-lan-wake-action="disable" data-profile="'+esc(adapter.id)+'">Disable Magic Packet</button>':'';
  const enable=adapter.canEnable?'<button class="btn tiny primary" type="button" data-lan-wake-action="enable" data-profile="'+
   esc(adapter.id)+'">Enable Wake-on-LAN</button>':'';
  const restore=adapter.canRestore?'<button class="btn tiny" type="button" data-lan-wake-action="restore" data-profile="'+
   esc(adapter.id)+'">Restore Previous Setting</button>':'';
  const managed=adapter.managed?' · BC preference '+(adapter.managed==='magic'?'Enabled':'Disabled'):'';
  return '<article class="wake-device" data-lan-wake-adapter="'+esc(adapter.id)+'"><div class="wake-device-info"><strong>'+
   esc(adapter.interface)+'</strong><p class="mini-note">Profile · '+esc(adapter.state+managed)+'</p><p class="mini-note">'+
   esc(checked+' · '+driver)+'</p><details><summary>External sender details</summary></details></div><div class="controls">'+
   verify+enable+disable+restore+'</div></article>';
 }).join('')||'<p class="mini-note">Connect Ethernet to a NetworkManager wired profile, then refresh.</p>';
 $('lanWakeAdapters').querySelectorAll('details').forEach((details,index)=>{
  details.append(bcmCompanion.wakeDetails(payload.adapters[index],text=>run(async()=>{
   await bcmCompanion.copyText(text);
   notify('Copied.');
  })));
 });
}
$('lanWakeRefresh').onclick=()=>run(refreshLanWake);
$('lanWakeAdapters').onclick=event=>{
 const button=event.target.closest('button');
 if(!button)return;
 const {lanWakeAction,profile}=button.dataset;
 if(!lanWakeAction||lanWakeBusy)return;
 run(async()=>{
  if(lanWakeAction!=='verify'&&!await bcmCompanion.ask('Change the Ethernet wake policy for this profile? This can affect external wake senders.'))return;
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
