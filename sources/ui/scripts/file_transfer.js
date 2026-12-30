let transferSelection=[];
let transferBusy=false;
let transferView;
let transferRead;
const transferEndpoint='/api/file-transfer';
const transferBytes=bytes=>{
 if(bytes<1024)return bytes+' B';
 const units=['KiB','MiB','GiB','TiB'];
 let value=bytes/1024,level=0;
 while(value>=1024&&level<units.length-1){value/=1024;level++;}
 return new Intl.NumberFormat(undefined,{maximumFractionDigits:1}).format(value)+' '+units[level];
};
const transferStates={transferring:'Transferring',ready:'Ready to Download',completed:'Saved on this PC',
 publishing:'Finishing',downloading:'Downloading',cancelled:'Cancelled',declined:'Declined',failed:'Failed',expired:'Expired'};
function transferRow(title,detail,action,callback){
 const row=document.createElement('div');
 row.className='transfer-row';
 const label=document.createElement('span');
 const name=document.createElement('strong');
 const description=document.createElement('small');
 name.textContent=title;
 description.textContent=detail;
 label.append(name,description);
 row.append(label);
 if(action){
  const button=document.createElement('button');
  button.className='btn tiny';
  button.textContent=action;
  button.onclick=callback;
  row.append(button);
 }
 return row;
}
function renderTransferSelection(){
 const list=$('transferSelection');
 const key=JSON.stringify([transferSelection,transferBusy]);
 if(list.dataset.key!==key){
  list.dataset.key=key;
  list.replaceChildren(...transferSelection.map(file=>transferRow(
   file.name,transferBytes(file.size),transferBusy?'':'Remove',()=>run(async()=>{
    await api(transferEndpoint,{operation:'discard',id:file.id});
    transferSelection=transferSelection.filter(item=>item!==file);
    renderTransferSelection();
   }))));
 }
 $('transferChoose').disabled=transferBusy||!transferView?.available;
 $('transferRecipient').disabled=transferBusy||!transferView?.recipients?.length;
 $('transferSend').disabled=transferBusy||!transferSelection.length||!$('transferRecipient').value||!transferView?.available;
}
function renderTransfers(id,files,names,action=false){
 const list=$(id);
 const previous=new Map([...list.children].filter(row=>row.dataset.id).map(row=>[row.dataset.id,row]));
 if(!files.length){
  if(list.children.length||!list.textContent)list.textContent=id==='transferPending'?'No active or pending files.':'No recent transfers.';
  return;
 }
 if(!previous.size)list.textContent='';
 let position=list.firstElementChild;
 for(const file of files){
  const title=file.published||file.name;
  const detail=[file.direction==='sent'?'PC → device':'Device → PC',
   file.state==='downloading'?transferBytes(file.downloadBytes)+' / '+transferBytes(file.size):
    file.state==='transferring'?transferBytes(file.bytes)+' / '+transferBytes(file.size):transferBytes(file.size),
   file.state==='ready'&&file.delivered?'Download sent':transferStates[file.state],
   names[file.device],
   new Date((file.updated||file.created)*1000).toLocaleString()].filter(Boolean).join(' · ');
  let row=previous.get(file.id);
  if(!row){
   row=transferRow(title,detail,action&&file.state!=='publishing'?'Cancel':'',()=>run(async()=>{
    await api(transferEndpoint,{operation:'cancel',id:file.id});
    await refreshTransfers(true);
   }));
   row.dataset.id=file.id;
  }else{
   if(row.querySelector('strong').textContent!==title)row.querySelector('strong').textContent=title;
   if(row.querySelector('small').textContent!==detail)row.querySelector('small').textContent=detail;
   const button=row.querySelector('button');
   if(button)button.hidden=file.state==='publishing';
   previous.delete(file.id);
  }
  const bytes=file.state==='downloading'?file.downloadBytes:file.state==='transferring'?file.bytes:null;
  let progress=row.querySelector('progress');
  if(bytes!=null&&file.size>0){
   if(!progress){
    progress=document.createElement('progress');progress.setAttribute('aria-label','Transfer progress');
    row.querySelector('small').after(progress);
   }
   progress.max=file.size;progress.value=bytes;
  }else progress?.remove();
  if(row!==position){
   const focused=row.contains(document.activeElement)?document.activeElement:null;
   list.insertBefore(row,position);
   focused?.focus({preventScroll:true});
  }
  position=row.nextElementSibling;
 }
 for(const row of previous.values())row.remove();
}
async function refreshTransfers(force=false){
 if(transferRead){
  if(force)await transferRead.catch(()=>{});
  return force?refreshTransfers():transferRead;
 }
 const task=(async()=>{
  const result=await api(transferEndpoint);
  if(!Array.isArray(result.recipients))return;
  transferView=result;
  const recent=result.recent||result.files||[],pending=result.pending||[];
  renderTransfers('dashboardTransfers',recent,result.names||{});
  renderTransfers('transferActivity',recent,result.names||{});
  renderTransfers('transferPending',pending,result.names||{},true);
  $('transferDiskUsage').textContent=transferBytes(result.stagedBytes||0)+' in temporary outgoing copies';
  $('clearStaged').disabled=!pending.some(file=>file.direction==='sent'&&file.state==='ready');
  if(document.activeElement!==$('transferRetention'))$('transferRetention').value=String(result.retention||604800);
  $('transferAvailability').textContent=result.available?'Your paired devices can exchange files with this PC.':
   'Install or update Remote under System Management → Install & Updates to exchange files.';
  const transferBadge=$('dashboardTransfersBadge'),transferSummary=$('dashboardTransferSummary'),transferMeta=$('dashboardTransferMeta');
  if(transferBadge&&transferSummary){
   setBadge(transferBadge,pending.length?'Pending':recent.length?'Recent':'None',pending.length?'warning':recent.length?'primary':'neutral');
   transferSummary.textContent=recent.length?(recent.length===1?'1 recent transfer':recent.length+' recent transfers'):'No recent transfers';
   transferMeta.textContent=pending.length?`${pending.length} active or pending · ${transferBytes(result.stagedBytes||0)} staged`:'No active or pending files.';
   if($('dashboardTransfers'))$('dashboardTransfers').hidden=!recent.length;
   const transfersDetails=$('dashboardTransfersDetails');
   if(transfersDetails){
    transfersDetails.hidden=!recent.length;
    transfersDetails.open=recent.length>0;
   }
   const transfersCard=transferSummary.closest('.summary-card');
   if(transfersCard){
    transfersCard.classList.toggle('is-empty',!recent.length&&!pending.length);
    const clearBtn=transfersCard.querySelector('[data-clear-activity]');
    if(clearBtn)clearBtn.hidden=!recent.length;
   }
  }
  renderDashboardAlerts();
  $('transferFolder').textContent=result.folder;
  $('transferFolderWarning').hidden=!result.warning;
  $('transferFolderWarning').textContent=result.warning||'';
  $('transferDirectory').disabled=!result.available;
  $('transferOpen').disabled=!result.available||!!result.warning;
  const recipient=$('transferRecipient'),key=JSON.stringify(result.recipients);
  if(!transferBusy&&document.activeElement!==recipient&&recipient.dataset.key!==key){
   recipient.dataset.key=key;
   const previous=recipient.value;
   recipient.replaceChildren(new Option(result.recipients.length?'Choose a device':'No devices with File Transfer permission',''),
    ...result.recipients.map(device=>new Option(device.name+(device.realm==='http'?' · Local HTTP':' · HTTPS'),device.id)));
   if(result.recipients.some(device=>device.id===previous))recipient.value=previous;
   else if(result.recipients.length===1)recipient.value=result.recipients[0].id;
  }
  renderTransferSelection();
 })();
 transferRead=task;
 try{await task;}finally{if(transferRead===task)transferRead=null;}
}
$('transferRecipient').onchange=renderTransferSelection;
$('transferDirectory').onclick=()=>run(async()=>{
 await api(transferEndpoint,{operation:'directory'});
 await refreshTransfers(true);
});
$('transferOpen').onclick=()=>run(()=>api(transferEndpoint,{operation:'open'}));
$('transferChoose').onclick=()=>run(async()=>{
 const result=await api(transferEndpoint,{operation:'choose'});
 if(result.files.length)transferSelection=result.files;
 renderTransferSelection();
});
async function uploadDroppedFiles(fileList){
 const files=[...fileList];
 if(!files.length||transferBusy)return;
 transferBusy=true;
 renderTransferSelection();
 try{
  for(const file of files){
   if(!file.name)continue;
   if(file.size>8*1024**3)throw Error(file.name+' exceeds the 8 GiB transfer limit.');
   $('transferStatus').textContent='Uploading '+file.name+'…';
   const response=await fetch(transferEndpoint+'/upload?name='+encodeURIComponent(file.name),{
    method:'POST',headers:{'X-Bazzite-Token':TOKEN,'Content-Type':'application/octet-stream'},body:file
   });
   let result={};
   try{result=await response.json();}catch(_){}
   if(!response.ok)throw Error(result.error||'Could not add '+file.name+'.');
   const added=(result.files||[]).filter(item=>item&&item.id&&item.name);
   transferSelection=[...transferSelection,...added];
   renderTransferSelection();
  }
  $('transferStatus').textContent=transferSelection.length===1?'1 file is ready to send.':
   transferSelection.length+' files are ready to send.';
 }catch(error){
  $('transferStatus').textContent=error.message;
  notify(error.message,true);
 }finally{
  transferBusy=false;
  renderTransferSelection();
 }
}
const transferDropzone=$('transferDropzone');
if(transferDropzone){
 const hasFiles=event=>Boolean(event.dataTransfer&&(Array.from(event.dataTransfer.types||[]).includes('Files')||event.dataTransfer.files?.length));
 for(const type of ['dragenter','dragover'])transferDropzone.addEventListener(type,event=>{
  if(!hasFiles(event))return;
  event.preventDefault();
  if(event.dataTransfer)event.dataTransfer.dropEffect='copy';
  transferDropzone.classList.add('dragover');
 });
 transferDropzone.addEventListener('dragleave',event=>{
  if(!transferDropzone.contains(event.relatedTarget))transferDropzone.classList.remove('dragover');
 });
 transferDropzone.addEventListener('drop',event=>{
  if(!hasFiles(event))return;
  event.preventDefault();
  event.stopPropagation();
  transferDropzone.classList.remove('dragover');
  const files=event.dataTransfer?.files;
  if(files?.length)run(()=>uploadDroppedFiles(files));
 });
 $('managerFiles').addEventListener('dragover',event=>{if(hasFiles(event))event.preventDefault();});
 $('managerFiles').addEventListener('drop',event=>{if(hasFiles(event))event.preventDefault();});
}
$('transferSend').onclick=()=>run(async()=>{
 if(transferBusy)return;
 transferBusy=true;
 const device=$('transferRecipient').value;
 renderTransferSelection();
 try{
  for(const file of [...transferSelection]){
   $('transferStatus').textContent='Preparing '+file.name+'…';
   await api(transferEndpoint,{operation:'send',device,id:file.id});
   transferSelection=transferSelection.filter(item=>item!==file);
  }
  $('transferStatus').textContent='Files are ready for the selected device.';
 }catch(error){
  $('transferStatus').textContent=error.message;
 }finally{
  transferBusy=false;
  renderTransferSelection();
  await refreshTransfers(true);
 }
});
document.querySelectorAll('[data-clear-activity]').forEach(button=>button.onclick=()=>run(async()=>{
 await api(transferEndpoint,{operation:'clear-activity'});
 await refreshTransfers(true);
}));
$('transferRetention').onchange=()=>run(async()=>{
 await api(transferEndpoint,{operation:'retention',seconds:Number($('transferRetention').value)});
 await refreshTransfers(true);
});
$('clearStaged').onclick=()=>run(async()=>{
 if(!await bcmCompanion.ask('Cancel waiting file offers and remove their temporary copies? Files already saved and original files stay in place.'))return;
 await api(transferEndpoint,{operation:'clear-staged',confirmed:true});
 await refreshTransfers(true);
});

function saveBlob(blob,filename){let u=URL.createObjectURL(blob);let a=document.createElement('a');a.href=u;a.download=filename;document.body.appendChild(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(u),3000)}
$('refreshReference').onclick=()=>run(loadReference);
$('selectAllReference').onclick=()=>run(async()=>{if(!refDoc)await loadReference();refSelected=new Set(refDoc.sections.map(s=>s.id));await loadReference()});
$('clearReference').onclick=()=>run(async()=>{refSelected.clear();if(refDoc)await loadReference()});
async function downloadShortcutPdf(ids){
 if(!Array.isArray(ids)||!ids.length)throw Error('Select at least one shortcut section.');
 const r=await api('/api/reference/pdf',{sections:ids});
 const b=atob(r.base64),bytes=new Uint8Array(b.length);
 for(let i=0;i<b.length;i++)bytes[i]=b.charCodeAt(i);
 saveBlob(new Blob([bytes],{type:'application/pdf'}),r.filename);
}
$('downloadReferencePdf').onclick=()=>run(()=>downloadShortcutPdf([...refSelected]));
$('controllerPdfPreview').onclick=()=>run(()=>downloadShortcutPdf([$('controllerSelect').value]));
$('keyboardPdf').onclick=()=>run(()=>downloadShortcutPdf(['keyboard']));
$('sshPdf').onclick=()=>run(()=>downloadShortcutPdf(['ssh']));
