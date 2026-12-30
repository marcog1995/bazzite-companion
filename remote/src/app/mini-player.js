function applyMiniPlayerPosition(host, stream) {
  if (!host) return;
  if (!stream?.minimized) {
    for(const key of ['left','top','right','bottom','width','aspectRatio'])host.style[key]='';
    return;
  }
  const {visible,layout,insets}=readStreamingViewport(true);
  const safe=streamingDisplayArea(visible,layout,insets,{mode:'safe'}).controls;
  const video=streamVideoElement(stream);
  const ratio=video?.videoWidth&&video.videoHeight?video.videoWidth/video.videoHeight:16/9;
  const width=stream.miniHidden?44:Math.min(Math.max(210,safe.width*.44),320,safe.width-16,(safe.height-16)*ratio);
  host.style.width=width+'px';
  host.style.aspectRatio=stream.miniHidden?'1':String(ratio);
  const maxX=safe.right-width-8,maxY=safe.bottom-(stream.miniHidden?44:width/ratio)-8;
  const position=stream.miniHidden?stream.tuckedPos:stream.miniPos;
  const left=Math.max(safe.left+8,Math.min(maxX,position?.x??maxX));
  const top=Math.max(safe.top+8,Math.min(maxY,position?.y??maxY));
  host.style.left = left + 'px';
  host.style.top = top + 'px';
  host.style.right = 'auto';
  host.style.bottom = 'auto';
}

function attachMiniPlayerDrag(host) {
  if (!host || host.dataset.miniDragBound === '1') return;
  host.dataset.miniDragBound = '1';
  let drag = null;
  host.addEventListener('pointerdown', event => {
    if (!host.classList.contains('streaming-minimized')) return;
    if (event.button && event.button !== 0) return;
    const tucked=activeStream?.miniHidden && event.target.closest('#streaming-mini-hide');
    if (drag || (!tucked && event.target?.closest?.('#streaming-mini-controls, button'))) return;
    const rect = host.getBoundingClientRect();
    drag = {
      tucked,id: event.pointerId,
      startX: event.clientX,
      startY: event.clientY,
      origLeft: rect.left,
      origTop: rect.top,
      width: rect.width,
      height: rect.height,
      moved: false,
    };
    try { (tucked||host).setPointerCapture(event.pointerId); } catch {}
    event.preventDefault();
  });
  host.addEventListener('pointermove', event => {
    if (!drag || event.pointerId !== drag.id || !host.classList.contains('streaming-minimized')) return;
    const dx = event.clientX - drag.startX;
    const dy = event.clientY - drag.startY;
    if (!drag.moved && Math.hypot(dx, dy) < 4) return;
    drag.moved = true;
    host.classList.add('dragging');
    if(activeStream){
      activeStream[drag.tucked?'tuckedPos':'miniPos']={x:drag.origLeft+dx,y:drag.origTop+dy};
      applyMiniPlayerPosition(host,activeStream);
    }
    event.preventDefault();
  });
  const finish = event => {
    if (!drag || event.pointerId !== drag.id) return;
    if(drag.tucked && drag.moved)blockTap=true;
    host.classList.remove('dragging');
    try { if (host.hasPointerCapture?.(drag.id)) host.releasePointerCapture(drag.id); } catch {}
    drag = null;
  };
  let blockTap=false;
  host.addEventListener('pointerdown',()=>{blockTap=false;},true);
  host.addEventListener('click',e=>{
    if(blockTap && e.detail){e.preventDefault();e.stopImmediatePropagation();}
    blockTap=false;
  },true);
  host.addEventListener('lostpointercapture',finish);
  host.addEventListener('pointerup', finish);
  host.addEventListener('pointercancel', finish);
  const fit=()=>{if(activeStream?.minimized)applyMiniPlayerPosition(host,activeStream);};
  window.addEventListener('resize',fit);
  window.visualViewport?.addEventListener('resize',fit);
  window.visualViewport?.addEventListener('scroll',fit);
}

function ensureStreamingHost() {
  let host = document.getElementById('streaming-host');
  if (!host) {
    host = node('div', {id:'streaming-host', hidden:''});
    document.body.append(host);
  }
  attachMiniPlayerDrag(host);
  let stage = document.getElementById('streaming-stage');
  if (!stage) {
    stage = streamingStage({
      stop: async () => {
        const owner=activeStream;
        if(await bcmCompanion.ask('Stop streaming and restore the PC display?')&&activeStream===owner)stopStreaming();
      },
      expand: () => expandStreaming(),
      hide:()=>{
        const stream=activeStream;
        if(!stream?.minimized)return;
        stream.miniHidden=!stream.miniHidden;
        if(stream.miniHidden&&appleStandalone())releaseMirror(pipMirrorElement());
        syncPipMirror(stream);
        updateStreaming();
      },
      closeControls: event => activeStream?.controls.close(event.detail === 0),
    });
    const editable = target => target?.closest?.('input,textarea,select,option,[contenteditable=true]');
    for (const type of ['contextmenu','selectstart','dragstart']) {
      stage.addEventListener(type, event => {
        if (!editable(event.target) && !(type === 'dragstart' && event.target.closest('.floating-editor [draggable=true]')))
          event.preventDefault();
      }, true);
    }
    const preserveKeyboard = event => {
      if (editable(event.target)) return;
      if (activeStream?.keyboard?.active && !event.target.closest('dialog[open]') &&
          (event.type === 'mousedown' || !event.target.closest('#streaming-controls .streaming-control-panel') || event.target.closest('button')))
        event.preventDefault();
      const selection = document.getSelection();
      if (selection && !selection.isCollapsed && !editable(selection.anchorNode?.parentElement) && stage.contains(selection.anchorNode))
        selection.removeAllRanges();
    };
    stage.addEventListener('pointerdown', preserveKeyboard, true);
    stage.addEventListener('mousedown', preserveKeyboard, true);
    host.append(stage);
  }
  return {host, stage};
}
