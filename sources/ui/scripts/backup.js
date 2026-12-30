let pendingConfigBackup=null;
$('exportConfigBackup').onclick=()=>run(async()=>{
 const doc=await api('/api/backup/export');
 const stamp=new Date().toISOString().slice(0,10);
 saveBlob(new Blob([JSON.stringify(doc,null,2)+'\n'],{type:'application/json;charset=utf-8'}),'bazzite-companion-backup-'+stamp+'.json');
 notify('Configuration backup exported.');
});
$('chooseConfigBackup').onclick=()=>$('configBackupFile').click();
$('configBackupFile').addEventListener('change',()=>run(async()=>{
 const file=$('configBackupFile').files[0];
 pendingConfigBackup=null;
 $('restoreConfigBackup').disabled=true;
 if(!file){$('configBackupPreview').hidden=true;return;}
 if(file.size>1048576)throw Error('Choose a backup JSON file under 1 MiB.');
 let doc;
 try{doc=JSON.parse(await file.text());}catch{throw Error('Selected file is not valid JSON.');}
 const preview=await api('/api/backup/preview',{document:doc});
 pendingConfigBackup={doc,preview};
 const labels={knownControllers:'Known controllers',displays:'Standard and Streaming display profiles',automations:'Apps, routines, schedules and automations',controllers:'Controller mappings',keyboard:'Keyboard shortcuts',
  quickPanel:'Quick Panel shortcuts',gameModeDisplay:'Game Mode output',aliases:'Aliases & SSH',favorites:'Action favorites',customActions:'Custom Actions',componentState:'Disabled features'};
 const lines=[
  'Backup file: '+file.name,
  preview.appVersion?'Created by version: '+preview.appVersion:'',
  preview.exportedAt?'Exported at: '+preview.exportedAt:'',
  'Install or repair: System Features, Manager and KDE integration'+(preview.requirements.components.length?', '+preview.requirements.components.join(', '):''),
  preview.requirements.connections.length?'Saved connections: '+preview.requirements.connections.join(', '):'',
  'Sections to restore:',
  ...preview.sections.map(s=>'  - '+(labels[s]||s)+': '+preview.counts[s]),
 ].filter(Boolean);
 if(preview.warnings?.length){
  lines.push('','Warnings:',...preview.warnings.map(w=>'  ! '+w));
 }
 output('configBackupPreview',lines.join('\n'));
 $('restoreConfigBackup').disabled=false;
}));
async function resumeBackupServices(result,requirements){
 const messages=[result.message,...result.warnings];
 async function attempt(label,path,body){
  try{
   output('configBackupPreview',[...messages,label+'…'].join('\n'));
   const job=await api(path,body);
   if(job.jobToken&&!(await watchComponentOperation(job,label,{refresh:false}))?.success)throw Error('Check the operation log and retry.');
   messages.push(label+' completed.');
   return true;
  }catch(error){messages.push(label+' needs attention. '+error.message);return false;}
 }
 let ready=true;
 for(const [feature,enabled] of Object.entries(result.activate)){
  const ok=await attempt((enabled?'Enable ':'Pause ')+feature,'/api/components/activation',{feature,enabled,confirmed:true});
  if(feature==='bcm-remote')ready=ok;
 }
 if(result.configureStreaming&&requirements.services['bcm-remote']&&ready)
  await attempt('Set up managed Sunshine','/api/lan/remote',{operation:'streaming-configure'});
 if(ready&&result.connections.length){
  const current=await api('/api/lan/remote/status').catch(()=>({}));
  for(const kind of result.connections){
   if(current.status?.[kind]?.state==='Active')continue;
   if(kind==='http'&&!requirements.interface&&!current.status?.http?.interface){
    messages.push('Choose a trusted LAN in Remote → Connections to enable HTTP.');continue;
   }
   await attempt('Connect '+kind.toUpperCase(),'/api/lan/remote',{operation:'connection-'+kind,interface:kind==='http'?requirements.interface:''});
  }
 }
 return messages;
}
$('restoreConfigBackup').onclick=()=>run(async()=>{
 if(!pendingConfigBackup)return;
 const {doc,preview}=pendingConfigBackup;
 const button=$('restoreConfigBackup');
 button.disabled=true;
 $('configBackupFile').disabled=true;
 try{
  const requirements=preview.requirements;
  if(Object.keys(preview.skippedCustomActions).length)throw Error('Import the missing custom scripts listed above before restoring.');
  const request={components:requirements.components,choice:'none'};
  const plan=await api('/api/install/preview',request);
  const fresh=!lastState?.application?.installed;
  if(!await bcmCompanion.ask(['Install missing components and dependencies, then replace saved configuration?',plan.output,
    ...Object.entries(requirements.services).map(([name,on])=>(on?'Enable ':'Pause ')+name),
    requirements.connections.length?'Restore connections: '+requirements.connections.join(', '):'',
    requirements.streaming?'Set up managed Sunshine if needed.':'',
    preview.counts.automations?'Enabled entries can run automatically on future events. Only continue if you trust this backup.':'',
    'Konsole may request administrator access or sign-in. Credentials and paired devices stay local.'].filter(Boolean).join('\n\n')))return;
  await prepareApplication(request,plan,fresh);
  const result=await api('/api/backup/restore',{document:doc,confirmed:true});
  changedSections.clear();
  ++screensLoadEpoch;
  screens=screenBaseline=aliasRegistry=keyboard=controller=refDoc=null;
  curScreen='';
  const messages=await resumeBackupServices(result,requirements);
  output('configBackupPreview',messages.join('\n'));
  await Promise.all([loadManagerPreferences(),loadState()]);
  await bcmCompanion.desktop($('desktopTools'),data=>api('/api/desktop',data),data=>{desktopPreferences=data;});
  completed('Configuration restored. Review the restore summary.');
  pendingConfigBackup=null;
  $('configBackupFile').value='';
 }catch(error){
  output('configBackupPreview',$('configBackupPreview').textContent+'\n'+error.message);
  throw error;
 }finally{
  $('configBackupFile').disabled=false;
  button.disabled=!pendingConfigBackup;
 }
});
