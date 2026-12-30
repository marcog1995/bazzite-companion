function streamVideoElement(stream) {
  try {
    return stream?.frame?.contentDocument?.querySelector('video') || null;
  } catch {
    return null;
  }
}

function pipMirrorElement() {
  return document.getElementById('streaming-pip-video');
}

// A replacement viewer has a new lifetime, even when it keeps the same lease
// and the top-level mirror. Keep credentials out of both documents.
const pipBindings = new WeakMap();
const primedVideos = new WeakSet();

function bindPipLifecycle(stream, video, signal) {
  if (!video || signal.aborted || pipBindings.get(video) === signal) return;
  pipBindings.set(video, signal);
  const onEnter = () => {
    if (stream !== activeStream || stream.pipVideo === video) return;
    clearTimeout(stream.pipCloseTimer);
    stream.backgrounded=false;
    stream.pipVideo = video;
    stream.pipActive = true;
    if (!stream.refreshing) {
      clearTimeout(stream.timer);
      void keepStreaming(stream);
    }
  };
  const onLeave = () => {
    if (stream !== activeStream || stream.pipVideo !== video) return;
    stream.pipVideo = null;
    stream.pipActive = false;
    if (document.visibilityState === 'visible') {
      updateStreaming();
      return;
    }
    // Wait briefly so "Return to tab" (which fires leavepictureinpicture just
    // before visibilitychange -> visible) is never mistaken for explicit close.
    clearTimeout(stream.pipCloseTimer);
    stream.pipCloseTimer = setTimeout(() => {
      if (stream === activeStream && !stream.pipActive &&
          document.visibilityState === 'hidden') {
        stopStreaming();
      }
    }, 450);
  };
  video.addEventListener('enterpictureinpicture', onEnter, {signal});
  video.addEventListener('leavepictureinpicture', onLeave, {signal});
  video.addEventListener('webkitpresentationmodechanged', () => {
    if (video.webkitPresentationMode === 'picture-in-picture') onEnter();
    else if (stream.pipActive) onLeave();
  }, {signal});
  if (video === pipMirrorElement()) {
    video.addEventListener('playing', () => {
      if (video.srcObject) video.dataset.ready = '1';
    }, {signal});
    signal.addEventListener('abort', () => {
      releaseMirror(video);
      pipBindings.delete(video);
    }, {once:true});
  }
}

function primeWebkitPipVideo(video) {
  // Workaround for WebKit Bug 262479 (Safari 17+/iOS PiP failing or opening blank
  // when video.srcObject is a live WebRTC MediaStream): toggling video.controls
  // forces WebKit to initialize its native AVKit presentation controller.
  try {
    if (video && typeof video.webkitSetPresentationMode === 'function' && !video.controls) {
      video.controls = true;
      video.controls = false;
    }
  } catch {}
}

function appleStandalone(){
  return navigator.standalone===true || (matchMedia('(display-mode: standalone)').matches &&
    (/iPad|iPhone|iPod/.test(navigator.userAgent)||(navigator.platform==='MacIntel'&&navigator.maxTouchPoints>1)));
}

function releaseMirror(video){
  if(video?.srcObject){
    video.pause();
    video.srcObject=null;
  }
  if(video)delete video.dataset.ready;
}

function syncPipMirror(stream) {
  if (!stream || stream !== activeStream) return;
  const iframeVideo = streamVideoElement(stream);
  const signal = stream.viewer?.signal;
  if (!iframeVideo || !signal || signal.aborted) return;
  // Apple Home Screen already uses the in-app player. Only attach its
  // second video sink while minimized. The iframe owns the live track.
  const standalonePlayer=appleStandalone();
  const mirror=pipMirrorElement();
  if(mirror&&mirror.hidden!==(standalonePlayer&&(!stream.minimized||stream.miniHidden)))
    mirror.hidden=standalonePlayer&&(!stream.minimized||stream.miniHidden);
  if(!primedVideos.has(iframeVideo)&&iframeVideo.srcObject){
    iframeVideo.playsInline=true;
    iframeVideo.setAttribute('webkit-playsinline','');
    primedVideos.add(iframeVideo);
    if(!standalonePlayer){
      iframeVideo.disablePictureInPicture=false;
      if('autoPictureInPicture' in iframeVideo)iframeVideo.autoPictureInPicture=true;
      primeWebkitPipVideo(iframeVideo);
      bindPipLifecycle(stream,iframeVideo,signal);
    }
  }
  if(standalonePlayer&&(!stream.minimized||stream.miniHidden))return;
  const srcStream = iframeVideo.srcObject;
  const tracks = srcStream?.getVideoTracks?.() || [];
  if (mirror && tracks.length && typeof MediaStream === 'function') {
    bindPipLifecycle(stream, mirror, signal);
    const currentTrack = mirror.srcObject?.getVideoTracks?.()?.[0];
    if (currentTrack !== tracks[0]) {
      delete mirror.dataset.ready;
      const hasWebkitPip = typeof mirror.webkitSetPresentationMode === 'function';
      if (hasWebkitPip) mirror.controls = true;
      try { mirror.srcObject = new MediaStream(tracks); }
      catch { mirror.srcObject = null; }
      finally { if (hasWebkitPip) mirror.controls = false; }
      mirror.muted = true;
      mirror.playsInline = true;
      mirror.setAttribute('webkit-playsinline', '');
      mirror.disablePictureInPicture = false;
      if ('autoPictureInPicture' in mirror) mirror.autoPictureInPicture = true;
    }
    if (mirror.srcObject && mirror.paused) void mirror.play().catch(() => {});
  }
  if(standalonePlayer)return;
  try {
    if (navigator.mediaSession && !stream.mediaSessionBound) {
      stream.mediaSessionBound = true;
      // Never set mediaSession.metadata or playbackState='playing': on iOS that
      // spawns an audio-only Dynamic Island capsule with -10s/+10s controls.
      for (const action of ['seekbackward', 'seekforward', 'seekto', 'previoustrack', 'nexttrack', 'pause', 'play', 'stop']) {
        try { navigator.mediaSession.setActionHandler(action, null); } catch {}
      }
      navigator.mediaSession.setActionHandler('enterpictureinpicture', () => {
        if (stream === activeStream && stream.ready) void enterNativePip(stream);
      });
    }
  } catch {}
}

function requestWebkitPip(video, signal) {
  if (video.webkitPresentationMode === 'picture-in-picture') return true;
  return new Promise(resolve => {
    const finish = ok => {
      clearTimeout(timer);
      video.removeEventListener('webkitpresentationmodechanged', onChange);
      signal.removeEventListener('abort', cancel);
      resolve(ok);
    };
    const cancel = () => finish(false);
    const onChange = () => finish(video.webkitPresentationMode === 'picture-in-picture');
    const timer = setTimeout(onChange, 350);
    signal.addEventListener('abort', cancel, {once:true});
    video.addEventListener('webkitpresentationmodechanged', onChange);
    try {
      primeWebkitPipVideo(video);
      video.webkitSetPresentationMode('picture-in-picture');
      if (video.webkitPresentationMode === 'picture-in-picture') finish(true);
    } catch { finish(false); }
  });
}

async function requestNativePip(stream, signal) {
  const iframe = streamVideoElement(stream), mirror = pipMirrorElement();
  for (const video of stream.minimized ? [mirror,iframe] : [iframe,mirror]) {
    if (signal.aborted || stream !== activeStream || stream.switching) return false;
    if (stream.pipActive) return true;
    if (!video || video.readyState < 2 || !video.videoWidth) continue;
    const doc = video.ownerDocument;
    try {
      let entered = false;
      if (video.webkitSupportsPresentationMode?.('picture-in-picture'))
        entered = await requestWebkitPip(video,signal);
      if (!entered && !signal.aborted && !stream.pipActive &&
          video.requestPictureInPicture && doc.pictureInPictureEnabled !== false) {
        if (doc.pictureInPictureElement !== video) await video.requestPictureInPicture();
        entered = true;
      }
      if (signal.aborted || stream !== activeStream || stream.switching) return false;
      if (entered) {
        stream.backgrounded=false;
        stream.pipVideo = video;
        stream.pipActive = true;
        return true;
      }
    } catch { /* Try the other video before using the in-app player. */ }
  }
  return stream.pipActive;
}

function enterNativePip(stream) {
  if (stream !== activeStream || !stream.ready || stream.switching ||
      appleStandalone()) return Promise.resolve(false);
  if (stream.pipActive) return Promise.resolve(true);
  if (stream.pipRequest) return stream.pipRequest;
  syncPipMirror(stream);
  // Start synchronously inside a tap. Media Session and visibility events can
  // arrive during that same transition and must share its result.
  const request = requestNativePip(stream,stream.viewer.signal).finally(() => {
    if (stream.pipRequest === request) stream.pipRequest = null;
  });
  stream.pipRequest = request;
  return request;
}

function minimizeStreaming({preferNativePip = false} = {}) {
  const stream = activeStream;
  if (!stream) return;
  stream.keyboard?.viewerInput?.release();
  closeStreamingKeyboard();
  stream.pad?.reset();
  stream.controls?.close?.();
  const stage = document.getElementById('streaming-stage');
  stream.wasImmersive = Boolean(stage?.classList.contains('streaming-immersive') || document.fullscreenElement);
  if (preferNativePip && stream.ready) {
    const signal = stream.viewer.signal;
    void enterNativePip(stream).then(entered => {
      if (!entered && !signal.aborted && stream === activeStream && !stream.minimized)
        minimizeStreaming();
    });
    return;
  }
  stream.minimized = true;
  syncPresentationMeter(stream);
  syncPipMirror(stream);
  stream.padSend?.editing(true);
  if (stream.frame) {
    stream.frame.inert = true;
    const doc = stream.frame.contentDocument;
    if (doc?.pointerLockElement) doc.exitPointerLock();
  }
  exitStreamingFullscreen(stage);
  if (!stream.returnRoute || stream.returnRoute === 'streaming') stream.returnRoute = 'dashboard';
  updateStreaming();
  stage?.dispatchEvent(new Event('streaming-viewport'));
  if (route === 'streaming') {
    const target = stream.returnRoute || 'dashboard';
    history.replaceState(null, '', '#' + target);
    route = target;
    viewChanged = true;
    draw();
  }
}

async function expandStreaming() {
  if (!activeStream?.minimized) return;
  history.replaceState(null, '', '#streaming');
  // Use the ordinary route transition for unsaved edits and input teardown.
  if(await readRoute()===false)return;
  draw();
}

function exitNativePip(stream) {
  const video = stream.pipVideo;
  stream.pipVideo = null;
  stream.pipActive = false;
  if (!video) return;
  // Never dismiss another video that has since taken the system window.
  try {
    const doc = video.ownerDocument;
    if (doc.pictureInPictureElement === video)
      void doc.exitPictureInPicture().catch(() => {});
    else if (video.webkitPresentationMode === 'picture-in-picture')
      video.webkitSetPresentationMode('inline');
  } catch { /* Best-effort restore. */ }
}
