function saveStreamUI(value){
  const pc=current();if(!pc)return;
  state().streamUI=streamingPreferences(value);
  void putSetting('streaming-ui:'+pc.id,state().streamUI).catch(()=>streamNotice('Unable to save streaming controls on this device.'));
  activeStream?.controls?.update(state().streamUI);
  if(!qualityField('cursor'))return;
  qualityField('cursor').value=state().streamUI.cursor;
  qualityField('long-press').value=state().streamUI.hold;
  qualityField('default-interface').value=state().streamUI.defaultInterface;
  qualityField('mouse-mode').value=['follow','relative','localCursor'].includes(state().streamUI.mouseMode)?state().streamUI.mouseMode:'follow';
  qualityField('touch-mode').value=['mouseRelative','directPointer','pointAndDrag','localCursor'].includes(state().streamUI.touchMode)?state().streamUI.touchMode:'mouseRelative';
  qualityField('pointer-offset').value=state().streamUI.pointerOffset;
  streamingInputNotes(qualityField('settings-content'));
  applyViewerModes(activeStream);
  document.getElementById('streaming-stage')?.dispatchEvent(new Event('cursor-preference'));
}
function applyViewerModes(stream){
  const app=stream?.frame?.contentWindow?.app;
  const prefs=stream&&streamingPreferences(state(stream.pc.id).streamUI);
  if(!prefs||!app?.setInputConfig||!app.getInputConfig)return;
  const current=app.getInputConfig();
  if(current.mouseMode!==prefs.mouseMode||current.touchMode!==prefs.touchMode){
    stream.keyboard?.viewerInput?.release();
    app.setInputConfig({mouseMode:prefs.mouseMode,touchMode:prefs.touchMode});
  }
}
function editStreamFloating(kind){
  editFloatingPreferences(activeStream?qualityField('stage'):document.body,kind,state().streamUI,saveStreamUI,icon);
}
function showStreamSection(section){
  selectStreamSection(qualityField('settings-content'),section);
}
function streamNotice(text,error=false){
  const stream=activeStream;
  if(!stream||stream.minimized||document.querySelector('dialog[open]')){show(text,error);return;}
  clearTimeout(stream.noticeTimer);
  stream.noticeError=error;stream.inputNotice=text;updateStreaming();
  stream.noticeTimer=setTimeout(()=>{
    if(activeStream===stream&&stream.inputNotice===text){stream.inputNotice='';updateStreaming();}
  },error?8000:5000);
}
function streamCommandAvailable(id){
  const stream=activeStream;
  if(['settings','menu','minimize','disconnect'].includes(id))return !!stream;
  if(!stream?.ready||stream.switching||stream.transportInterrupted)return false;
  if(commands[id]?.group)return commands[id].items.some(item=>streamCommandAvailable(item));
  if(['paste-device','copy-device'].includes(id))return clipboardAvailable(stream.pc,state(stream.pc.id));
  if(id==='keyboard')return stream.textAvailable===true;
  if(id==='file-transfer')return permittedSection(id,stream.pc,state(stream.pc.id),false);
  if(id==='steam-control')return stream.pc.scopes.includes('steam-view');
  if(id==='app-launcher')return stream.pc.scopes.includes('automation');
  if(id==='favorite-actions')return stream.pc.scopes.includes('control');
  if(id==='audio-output')return audioControlsAvailable(stream.pc,state(stream.pc.id));
  if(id==='mic')return remoteMicAvailable(stream.pc,state(stream.pc.id));
  if(id==='gamepad')return !!stream.padSend;
  if(commands[id]?.key||commands[id]?.modifier)return !!stream.keyboard?.viewerInput?.ready();
  return true;
}
function streamCommandActive(id){
  const stream=activeStream;
  if(commands[id]?.group)return commands[id].items.some(item=>Boolean(streamCommandActive(item)));
  if(commands[id]?.modifier)return stream?.keyboard?.viewerInput?.states.get(commands[id].modifier);
  if(id==='gamepad')return !!stream?.padEnabled;
  if(id==='keyboard')return !!stream?.keyboard?.active;
  if(id==='move')return !!stream?.pan?.active;
  if(id==='audio')return stream?.audio?.enabled===false;
  if(id==='mic')return remoteMic.isActive()&&(remoteMic.muted?'muted':remoteMic.state);
  if(id==='stats')return !!stream?.statsVisible;
  if(id==='reset-view')return !!(stream?.pan?.active||stream?.pan?.modified);
  return false;
}
function manualClipboard(stream,text,send,typing=false,inputPage){
  stream.keyboard?.viewerInput?.release();stream.pad?.reset();
  const heading=typing?'Type on PC':send?'Paste from Device':'Copy to Device';
  const box=node('textarea',{rows:5,'aria-label':typing?'Text to enter':send?'Paste device text':'PC clipboard text',value:text||'',readonly:!send});
  const result=node('p',{class:'small',role:'status'});
  const stage=inputPage||qualityField('stage');
  const modal=node('dialog',{class:'card preferences streaming-clipboard-dialog','aria-label':heading},node('h2',{},heading),box,result);
  if(send)modal.append(node('button',{class:'btn primary',onclick:async event=>{
    const button=event.currentTarget;button.disabled=true;
    try{
      if(!box.value)throw Error('Enter text to send.');
      if(inputPage&&(stream!==remoteInputSession||stream.state!=='Connected'||!inputPage.isConnected))throw Error('Reconnect Remote Input to paste text.');
      if(typing)await request(stream.pc,'streaming-text',{lease:stream.lease,inputId:stream.inputId,edits:[{text:box.value}]});
      else await handlers.clipboard(stream.pc,'insert-plain',box.value);
      (inputPage?show:streamNotice)('Text sent to the focused PC field.');modal.close();
    }catch(error){result.textContent=error.message;button.disabled=false;}
  }},typing?'Send text':'Paste on PC'));
  modal.append(node('button',{class:'btn',onclick:()=>modal.close()},'Close'));
  const cleanup=()=>{
    box.value='';modal.remove();
    if(!inputPage){delete stage.dataset.manualKeyboard;stage.dispatchEvent(new Event('keyboard-visibility'));}
    stream.viewport?.signal.removeEventListener('abort',cleanup);
  };
  modal.addEventListener('close',cleanup,{once:true});
  stream.viewport?.signal.addEventListener('abort',cleanup,{once:true});
  stage.append(modal);
  if(send&&!inputPage){stage.dataset.manualKeyboard='';stage.dispatchEvent(new Event('keyboard-visibility'));}
  bcmCompanion.showDialog(modal);
}

async function crossClipboard(id,inputPage){
  const stream=inputPage?remoteInputSession:activeStream;
  const notice=inputPage?show:streamNotice;
  const available=inputPage?stream?.state==='Connected'&&clipboardAvailable(stream.pc,state(stream.pc.id)):streamCommandAvailable(id);
  if(!available){notice('Clipboard permission and the PC Clipboard feature are required.');return false;}
  if(stream.clipboardBusy)return false;
  const inputId=stream.inputId, socket=stream.socket;
  const currentViewer=()=>inputPage?inputPage.isConnected&&stream===remoteInputSession&&stream.socket===socket&&stream.state==='Connected':
    stream===activeStream&&stream.inputId===inputId&&stream.ready&&!stream.switching;
  const manual=(text,send)=>manualClipboard(stream,text,send,false,inputPage);
  stream.clipboardBusy=true;
  try{
    if(id==='paste-device'){
      let text;
      try{text=await readPhoneClipboard();}
      catch{if(currentViewer())manual('',true);return false;}
      if(!currentViewer())return false;
      if(!text){notice('The device clipboard has no supported text.');return false;}
      await stream.keyboard?.flush();
      if(!currentViewer())return false;
      await handlers.clipboard(stream.pc,'insert-plain',text);
      if(!currentViewer())return false;
      notice('Text sent to the focused PC field.');
      return true;
    }
    const pending=Promise.resolve(stream.keyboard?.flush()).then(()=>{
      if(!currentViewer())throw Error(inputPage?'The input session changed. Try again.':'The streaming session changed. Try again.');
      return handlers.clipboard(stream.pc,'copy-selection-read');
    }).then(result=>{
      if(!currentViewer()||typeof result.text!=='string')throw Error('PC clipboard is unavailable.');
      if(!result.text)throw Error('No supported text was copied.');
      return result.text;
    });
    // Safari requires clipboard.write to begin inside the user's gesture,
    // before waiting for the host's confirmed new clipboard offer.
    try{
      if(navigator.clipboard?.write&&typeof ClipboardItem==='function'){
        await navigator.clipboard.write([new ClipboardItem({'text/plain':pending.then(text=>new Blob([text],{type:'text/plain'}))})]);
      }else if(navigator.clipboard?.writeText)await navigator.clipboard.writeText(await pending);
      else throw Error('Clipboard access unavailable.');
      if(!currentViewer())return false;
      notice('PC selection copied to this device.');
      return true;
    }catch{
      const text=await pending;
      if(currentViewer())manual(text,false);
      return false;
    }
  }catch(error){if(currentViewer())notice(error.message);return false;}
  finally{stream.clipboardBusy=false;}
}

function streamCommand(id,hold=false){
  const stream=activeStream,command=commands[id];
  if(!stream||!streamCommandAvailable(id))return;
  if(command?.modifier){stream.keyboard.viewerInput.toggle(command.modifier,hold);return;}
  if(command?.key){
    const clipboard=['copy','cut','paste','paste-pc'].includes(id)||!!command.mods?.length;
    const keyboard=stream.keyboard;
    const send=()=>stream===activeStream&&stream.ready&&!stream.switching&&stream.keyboard===keyboard&&keyboard.viewerInput.combination(
      command.key,command.key==='Space'?' ':command.key,command.mods||[],clipboard);
    if(keyboard.active){
      keyboard.boundary();
      return Promise.resolve(keyboard.flush()).then(send);
    }
    return send();
  }
  switch(id){
    case 'keyboard':streamingKeyboard();break;
    case 'favorite-actions':actionSearch(current,state,handlers,true);break;
    case 'file-transfer':case 'steam-control':case 'app-launcher':case 'audio-output':void quickPicker(stream.pc,state(stream.pc.id),handlers,id,command.label);break;
    case 'gamepad':toggleStreamPad();break;
    case 'move':stream.pan.toggle();break;
    case 'zoom-in':stream.pan.zoomIn();break;
    case 'zoom-out':stream.pan.zoomOut();break;
    case 'reset-view':stream.pan.center();break;
    case 'fullscreen':streamingFullscreen();break;
    case 'audio':updateStreamingAudio();break;
    case 'mic':
      if(remoteMic.isActive())remoteMic.stop();
      else void remoteMic.start(stream.pc,'streaming',{streamingActive:()=>!!activeStream});
      break;
    case 'stats':stream.statsVisible=!stream.statsVisible;qualityField('statistics').hidden=!stream.statsVisible;qualityField('show-stats').setAttribute('aria-pressed',String(stream.statsVisible));void measureStream(stream);break;
    case 'paste-device':case 'copy-device':return crossClipboard(id);
    case 'minimize':minimizeStreaming({preferNativePip: true});break;
    case 'disconnect':stopStreaming();break;
  }
}
