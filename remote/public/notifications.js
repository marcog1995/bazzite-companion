import './integrations.js';

const labels={steam:'Steam Downloads',battery:'Low controller battery',files:'File transfers',timer:'Power Timer',
  startup:'PC startup',session:'Desktop and Game Mode changes',warnings:'Connection failures'};

function capabilities(pc,state) {
  const secure=location.protocol==='https:' && isSecureContext && pc.endpoint===location.origin;
  const online=state.connection==='Online';
  const push=!!(navigator.serviceWorker && window.PushManager && window.Notification &&
    Notification.requestPermission && window.ServiceWorkerRegistration?.prototype.showNotification);
  const admin=['control','configuration','integrations'].every(key=>pc.scopes.includes(key));
  const installed=matchMedia('(display-mode: standalone)').matches || navigator.standalone===true;
  const reason=!secure?'Open Remote from this PC’s trusted HTTPS address.':
    !online?'Connect to the PC to manage these settings.':
    !state.secureTools?'Update Remote and use the app hosted by this HTTPS connection.':'';
  return {reason,push,admin,installed};
}

export function secureSettings(container,pc,state,h,guide,kind) {
  const features=capabilities(pc,state);
  const key=JSON.stringify([pc.id,pc.device,pc.scopes,features]);
  if (container.dataset.key===key) return;
  container.dataset.key=key;
  const opened=new Set([...container.querySelectorAll('details[open]')].map(e=>e.dataset.tool));
  container.replaceChildren();
  function section(title,reason,start) {
    const group=document.createElement('details');
    group.dataset.tool=title;
    group.className='card settings-group';
    const heading=document.createElement('summary');
    const label=document.createElement('h2');
    label.textContent=title;
    heading.append(label);
    const content=document.createElement('div');
    content.className='stack';
    const help=document.createElement('button');
    help.type='button';
    help.className='btn';
    help.textContent='HTTPS and compatibility guide';
    help.onclick=guide;
    group.append(heading,content,help);
    group.ontoggle=()=>{
      content.replaceChildren();
      if (!group.open) return;
      if (reason) {content.textContent=reason;return;}
      const root=document.createElement('div');
      root.className='stack';
      content.append(root);
      start(root);
    };
    container.append(group);
    if (opened.has(title)) group.open=true;
  }
  if(kind!=='integrations')section('Notifications',features.reason || (!features.push?
    'Web Push is unavailable here. Use a compatible browser. On iPhone or iPad, add Remote to the Home Screen and open its icon.':''),
    root=>notifications(root,data=>h.tools(pc,'notifications',data),features.installed));
  if(kind!=='notifications')section('External Integrations',features.reason || (!features.admin?
    'In Manager, open Remote → Paired Devices. Allow Manage external integrations for this HTTPS device with Shared settings and PC actions.':''),
    root=>bcmIntegrations(root,data=>h.tools(pc,'integrations',data),async(endpoint,secret)=>{
      if (endpoint!==location.origin) throw Error('Open Remote on this PC’s HTTPS address.');
      const reply=await fetch('/bcm/v1/integrations/test',{method:'POST',credentials:'omit',cache:'no-store',
        redirect:'error',headers:{Authorization:'Bearer '+secret,'Content-Type':'application/json'},body:'{}'});
      if (!reply.ok) throw Error('Check the credential and integration status.');
    },guide));
}

async function notifications(root,request,installed) {
  const status=document.createElement('p');
  status.role='status';
  status.textContent='Checking notification permission and subscription…';
  root.replaceChildren(status);
  try {
    let settings=await request({op:'status'});
    if (settings.required) {
      status.textContent=settings.requested?
        'In Manager, repair Remote under Install & Updates. Restart if prompted, then reopen Notifications.':
        'Notification encryption needs a system package on the PC. Request it here, then repair Remote in Manager.';
      const prepare=document.createElement('button');
      prepare.className='btn';
      prepare.textContent=settings.requested?'Cancel request and unsubscribe':'Request notification support';
      prepare.onclick=async()=>{
        try {
          await request({op:settings.requested?'remove':'prepare'});
          await notifications(root,request,installed);
        } catch(error) {status.textContent=error.message;}
      };
      root.append(prepare);
      return;
    }
    const registration=await navigator.serviceWorker.getRegistration();
    if (!registration?.active || !registration.pushManager)
      throw Error('Open the updated Remote app over HTTPS and try again.');
    const manager=registration.pushManager;
    let subscription=await manager.getSubscription();
    if (subscription && settings.endpointHash) {
      const digest=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(subscription.endpoint));
      const hash=Array.from(new Uint8Array(digest),byte=>byte.toString(16).padStart(2,'0')).join('');
      if (hash!==settings.endpointHash) settings.subscribed=false;
    }
    if (!root.isConnected) return;
    const note=document.createElement('p');
    note.textContent=(!installed?'On iPhone or iPad, add Remote to the Home Screen and open the installed icon. ':'')+
      'These preferences apply to this PC on this device. Both need internet for push delivery. System notification permissions, Focus and battery restrictions can delay or suppress alerts.';
    root.append(note);
    const last=document.createElement('p');
    last.className='small muted';
    root.append(last);
    const inputs=new Map();
    for (const id of settings.allowed) {
      const field=document.createElement('label');
      field.className='integration-row';
      const box=document.createElement('input');
      box.type='checkbox';
      box.checked=settings.categories.includes(id);
      inputs.set(id,box);
      field.append(box,labels[id]);
      root.append(field);
    }
    const threshold=document.createElement('input');
    if (inputs.has('battery')) {
      threshold.type='number';
      threshold.min=1;
      threshold.max=50;
      threshold.value=settings.threshold;
      const label=document.createElement('label');
      label.append('Battery threshold (1–50%)',threshold);
      root.append(label);
    }
    const controls=document.createElement('div');
    controls.className='integration-row';
    root.append(controls);
    function button(text,run,disabled=false) {
      const control=document.createElement('button');
      control.type='button';
      control.className='btn';
      control.textContent=text;
      control.disabled=disabled;
      control.onclick=async()=>{
        for (const el of controls.children) el.disabled=true;
        try {render(await run());}
        catch(error) {render(error.message || 'Check notification permission and try again.');}
      };
      controls.append(control);
    }
    function render(message='') {
      const delivery=settings.lastDelivery;
      last.hidden=!delivery;
      if(delivery){
        const {time,code}=delivery;
        const outcome=code>=200&&code<300?'Accepted by push service':code===0?'Network delivery uncertain':
          code===429?'Push service rate limited':'Push service rejected delivery ('+code+')';
        last.textContent='Last delivery attempt · '+new Date(time*1000).toLocaleString()+' · '+outcome;
      }
      const denied=Notification.permission==='denied';
      const active=subscription && settings.subscribed && Notification.permission==='granted';
      status.textContent='Permission · '+Notification.permission+' · '+(active?'Subscribed':
        settings.subscribed || subscription?'Subscription needs attention':'Not subscribed')+
        (denied?'. Allow notifications in browser and system settings, then reopen Remote.':'')+' '+message;
      controls.replaceChildren();
      button(active?'Save preferences':'Enable notifications',async()=>{
        if (inputs.has('battery') && !threshold.reportValidity()) return '';
        if (Notification.permission!=='granted' && await Notification.requestPermission()!=='granted') return 'Permission required.';
        const key=Uint8Array.from(atob(settings.publicKey.replace(/-/g,'+').replace(/_/g,'/')+'='),c=>c.charCodeAt(0));
        const old=subscription?.options?.applicationServerKey;
        if (old && new Uint8Array(old).some((b,i)=>key[i]!==b)) {
          await subscription.unsubscribe();
          subscription=null;
        }
        subscription ||= await manager.subscribe({userVisibleOnly:true,applicationServerKey:key});
        settings=await request({op:'save',categories:[...inputs.keys()].filter(k=>inputs.get(k).checked),
          threshold:Number(threshold.value || 15),subscription:subscription.toJSON()});
        return 'Saved.';
      },denied);
      if (active) button('Send test',async()=>{
        try{await request({op:'test'});}
        finally{settings=await request({op:'status'});}
        return 'Accepted by the push service. Check this device.';
      });
      if (subscription || settings.subscribed) button('Disable and unsubscribe',async()=>{
        await request({op:'remove'});
        if (subscription) await subscription.unsubscribe();
        await notifications(root,request,installed);
      });
    }
    render();
  } catch(error) {status.textContent=error.message || 'Check HTTPS and notification support.';}
}
