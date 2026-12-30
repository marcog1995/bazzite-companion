let currentNotice;
function dismissNotice(){
  clearTimeout(noticeTimer);
  currentNotice?.remove();
  currentNotice=null;
}
document.addEventListener('bcm-dialog-opening',event=>{
  dismissNotice();
  activeStream?.keyboard?.viewerInput?.release();
  activeStream?.pad?.reset();
  const stream=activeStream;
  if(stream&&!stream.minimized){
    stream.padSend?.editing(true);
    event.target.addEventListener('close',()=>{
      if(stream===activeStream&&!stream.minimized&&!stream.controls.blocking&&!document.querySelector('dialog[open]'))
        stream.padSend?.editing(false);
    },{once:true});
  }
});
function show(message, error = false) {
  dismissNotice();
  if(!message)return;
  const dialog=[...document.querySelectorAll('dialog[open]')].at(-1);
  if(!dialog&&activeStream&&!activeStream.minimized){streamNotice(message,error);return;}
  const close=node('button',{class:'btn icon-only','aria-label':'Dismiss notification',type:'button',onclick:dismissNotice},icon('clear'));
  const note=node('div',{class:'notice'+(error?' error':''),role:error?'alert':'status'},node('span',{},message),close);
  currentNotice=note;
  if(dialog){
    if(error)note.dataset.operationError='';
    note.setAttribute('popover','manual');
    dialog.append(note);
    note.showPopover?.();
    dialog.addEventListener('close',()=>{if(currentNotice===note)dismissNotice();},{once:true});
  }else banner.replaceChildren(note);
  noticeTimer=setTimeout(dismissNotice,error?8000:4000);
}

function applyTheme(){
  const root=document.documentElement;
  const runtime=state(),waiting=runtime.waitingStream;
  // Online, the host confirms teardown after the countdown. Offline, the lease bounds the override.
  const ownedWait=waiting?.owner&&(runtime.restoringStream||waiting.deadline>performance.now()||
    ['Online','Synchronizing','Connecting'].includes(runtime.connection));
  const streaming=!!(pendingStart||activeStream||streamingClosing||ownedWait);
  const effective=streaming?'dark':theme;
  if(root.dataset.theme===effective&&root.classList.contains('streaming-session')===streaming)return;
  root.classList.toggle('streaming-session',streaming);
  root.dataset.theme=effective;
  const bg=getComputedStyle(document.documentElement).getPropertyValue('--bg').trim();
  for(const meta of document.querySelectorAll('meta[name="theme-color"]')){
    if(streaming){
      meta.content='#090a0f';
      continue;
    }
    if(theme==='auto'){
      const dark=meta.getAttribute('media')?.includes('dark');
      meta.content=dark?'#10121b':'#f3f4fa';
    }else if(bg){
      meta.content=bg;
    }
  }
}

// Keep the initiating disclosure, never every open editor on the page.
let operationOrigin;
for(const type of ['click','change'])document.addEventListener(type,event=>{
  const origin=event.target.closest('button,[role=button],input,select');
  operationOrigin=origin;
  setTimeout(()=>{if(operationOrigin===origin)operationOrigin=null;},0);
},true);
function completionNotice({returnToTop=true}={}){
  const page=pageRevision;
  const section=operationOrigin?.closest('details');
  return message=>{
    if(page!==pageRevision||!message)return;
    if(document.querySelector('dialog[open]')){
      // A successful save can close its editor in the next promise continuation.
      requestAnimationFrame(()=>{
        if(page!==pageRevision)return;
        show(message);
        if(returnToTop&&!document.querySelector('dialog[open]')&&!activeStream)window.scrollTo(0,0);
      });
      return;
    }
    if(activeStream&&!activeStream.minimized){streamNotice(message);return;}
    if(returnToTop){
      closeMobileMenu();
      const group=section?.dataset.group;
      const owner=section?.isConnected?section:group&&view.querySelector('details[data-group="'+CSS.escape(group)+'"]');
      if(owner&&!owner.querySelector('[data-dirty],[data-editing="true"]')){
        for(const child of owner.querySelectorAll('details[open]'))child.open=false;
        owner.open=false;
      }
    }
    if(returnToTop&&!activeStream)window.scrollTo({top:0,left:0,behavior:'instant'});
    show(message);
    if(returnToTop)requestAnimationFrame(()=>{
      if(page===pageRevision&&banner.textContent===message&&!document.querySelector('dialog[open]'))window.scrollTo(0,0);
    });
  };
}
document.addEventListener('bcm-result',event=>{
  const {message,error}=event.detail;
  if(error)show(message,true);
  else completionNotice()(message);
});
