function syncPresentationMeter(stream){
  const output=qualityField('diagnostic-values');
  const visible=stream.statsVisible||(output&&!output.closest('[hidden]'));
  const video=visible&&!stream.minimized&&!document.hidden&&streamVideoElement(stream);
  if((stream.meter?.video||null)===(video||null))return;
  stream.meter?.stop();
  stream.meter=video?presentationMeter(video):null;
}

function videoReport(stream,row,previous,codec,rtt){
  const metrics=videoDiagnostics(previous,row);
  const cadence=stream.meter?.sample(performance.now());
  const shown=Number.isFinite(cadence?.presented)?cadence.presented:metrics.rendered;
  const n=(value,digits=1)=>Number.isFinite(value)?value.toFixed(digits):'—';
  const format=({resolution,width,height,fps,bitrate})=>
    (resolution|| (width&&height?width+'×'+height:'—'))+' · '+n(fps,0)+' FPS · '+n(bitrate/1000)+' Mbps';
  return [
    [stream.display?.label,stream.display?.mode,codec,row.decoderImplementation].filter(Boolean).join(' · '),
    'Requested '+format(stream.options),
    'Negotiated '+(stream.negotiated?format(stream.negotiated):'—'),
    (row.frameWidth&&row.frameHeight?row.frameWidth+'×'+row.frameHeight+' · ':'')+n(metrics.bitrate)+' Mbps received',
    'FPS received '+n(metrics.received)+' · decoded '+n(metrics.decoded)+' · presented '+n(shown),
    'Frame ms avg '+n(cadence?.mean)+' · P95 '+n(cadence?.p95)+' · media P95 '+n(cadence?.mediaP95),
    cadence?.missed?'Missed callbacks '+cadence.missed:'',
    'Buffer '+n(metrics.buffer)+' ms · decode '+n(metrics.decode,2)+' ms',
    'Freezes '+n(row.freezeCount,0)+' · dropped frames '+n(row.framesDropped,0),
    n(Number.isFinite(rtt)?rtt*1000:NaN,0)+' ms RTT · '+n(metrics.loss)+'% packet loss'
  ].filter(Boolean).join('\n');
}

async function measureStream(stream) {
  const frame = stream.frame;
  syncPresentationMeter(stream);
  const peer = frame?.contentWindow?.bcmStreamingPeer;
  if (!stream.options || stream.measuring || stream.switching) return;
  const display=(row={},previous,codec,rtt)=>{
    const output=qualityField('diagnostic-values');
    if(!stream.meter||!output?.isConnected||stream!==activeStream||stream.frame!==frame||stream.switching)return;
    const report=videoReport(stream,row,previous,codec,rtt);
    if(output.textContent!==report)output.textContent=report;
    const statsView=qualityField('statistics');
    if(!statsView.hidden&&statsView.textContent!==report)statsView.textContent=report;
  };
  if(!peer?.getStats)return display();
  stream.measuring=true;
  try {
    const stats = await peer.getStats();
    if (stream !== activeStream || stream.switching || frame !== stream.frame) return;
    if (frame.contentWindow?.bcmStreamingPeer!==peer) return;
    let rtt,inbound;
    stats.forEach(row=>{
      if (row.type==='candidate-pair' && row.state==='succeeded' && row.nominated) rtt=row.currentRoundTripTime;
      if(row.type==='inbound-rtp'&&(row.kind||row.mediaType)==='video'&&
         (!inbound||(row.bytesReceived||0)>(inbound.bytesReceived||0)))inbound=row;
    });
    if(!inbound)return display({},null,null,rtt);
    const row=inbound;
    const previous=stream.received&&stream.received.id===row.id&&stream.received.ssrc===row.ssrc?stream.received:null;
    stream.received = row;
    const warning=qualityField('poor');
    const poor=connectionQuality(stream.network,previous,row,rtt);
    const waiting=previous&&row.bytesReceived>previous.bytesReceived&&Number.isFinite(row.framesDecoded)&&
      row.framesDecoded===previous.framesDecoded;
    stream.decoderStall=waiting?(stream.decoderStall||Date.now()):0;
    const stalled=stream.decoderStall&&Date.now()-stream.decoderStall>10000;
    if(warning){warning.hidden=!poor&&!stalled&&!stream.transportInterrupted;
      warning.dataset.severity=stalled||stream.network.severe||stream.transportInterrupted?'red':'amber';
      warning.textContent=stalled||stream.transportInterrupted?'Video interrupted':'Poor connection';
    }
    if(stalled&&Date.now()-stream.decoderStall>20000)recoverStreaming(stream,'The decoder stopped receiving playable frames.');
    display(row,previous,stats.get?.(row.codecId)?.mimeType,rtt);
  } catch { display(); }
  finally {stream.measuring=false;}
}

function virtualVideoProof(stream,video){
  if(!stream.options.virtualDisplay||!waitForLayout(stream.options)||stream.exclusive||!video||video.readyState<2||video.paused)return null;
  if(video.videoWidth!==stream.negotiated?.width||video.videoHeight!==stream.negotiated?.height)return null;
  const frames=video.getVideoPlaybackQuality?.().totalVideoFrames||video.webkitDecodedFrameCount||(video.currentTime>0?2:0);
  return frames>1?[stream.inputId,video.videoWidth,video.videoHeight]:null;
}

async function keepStreaming(stream) {
  if (stream !== activeStream || stream.switching || !stream.frame || !stream.lease) return;
  const generation=stream.viewer?.signal||stream.frame;
  if(stream.refreshing===generation)return;
  if (document.visibilityState === 'hidden' && !stream.pipActive && !stream.minimized) return;
  const inputId=stream.inputId;
  stream.refreshing = generation;
  const lease = stream.lease;
  try {
    const source = stream.frame.contentDocument?.querySelector('video');
    const videoProof=virtualVideoProof(stream,source);
    const result = await request(stream.pc,'streaming-refresh',{lease,inputId,...(videoProof ? {video:videoProof} : {})},fetch,stream.viewer?.signal);
    if (stream !== activeStream || lease !== stream.lease || inputId!==stream.inputId || generation!==(stream.viewer?.signal||stream.frame) || stream.switching) return;
    stream.lastHeartbeat = Date.now();
    stream.heartbeatFailures=0;
    if (result.active===false && stream.ready) {
      recoverStreaming(stream,'The video session ended.');
      return;
    }
    if (result.exclusive) stream.exclusive = true;
    if(qualityField('poor'))delete qualityField('poor').dataset.severity;
    if (result.realign) {
      stream.ready = true;
      return void changeStreaming('align');
    }
    if (result.cursor && result.cursor !== stream.displayCursor) void loadCaptureDisplays(stream.pc);
    const video = stream.frame.contentDocument?.querySelector('video');
    const correctGeometry=!stream.options.virtualDisplay||!stream.negotiated||
      video?.videoWidth===stream.negotiated.width&&video?.videoHeight===stream.negotiated.height;
    const playback = result.active&&correctGeometry ? playbackState(video,stream.probe,stream.game) : 'waiting';
    if (stream.options.virtualDisplay && waitForLayout(stream.options) && !stream.exclusive) {
      if (Date.now() > stream.playbackDeadline) return stopStreaming('The viewer could not confirm the virtual screen.');
      streamingStatus = 'Checking virtual display video…';
    } else if (playback === 'playing') {
      if(stream.options.virtualDisplay&&stream.exclusive&&stream.frame.inert&&!stream.minimized&&!standalone)stream.frame.inert=false;
      if(!stream.started){
        stream.started=true;
        if(stream.controls.mode==='collapsed')stream.controls.reveal();
      }
      clearTimeout(stream.handoff?.timer);
      stream.handoff=null;
      stream.ready = true;
      stream.pendingGeometryRollback=null;
      if(stream.options.virtualDisplay)saveVirtualScale(stream.pc,virtualScale(stream.options.virtualScale));
      if(stream.rollbackNotice){streamNotice(stream.rollbackNotice);stream.rollbackNotice='';}
      applyViewerModes(stream);
      stream.playbackDeadline = Date.now()+30_000;
      streamingStatus = result.missingFramebuffer?'Game Mode capture reported missing framebuffer. Open the Steam menu or retry.':'Streaming';
      if(Date.now()-(stream.recoveredAt||0)>30000)stream.recoveryAttempts=0;
    } else if (result.missingFramebuffer) {
      streamingStatus = 'Game Mode capture lost the display image. Open the Steam menu or restart the stream.';
      if (Date.now() > stream.playbackDeadline) {
        stopStreaming(streamingStatus);
        return;
      }
    } else if (correctGeometry && stream.ready && video?.readyState>=2 && !video.paused && !video.ended &&
               !video.srcObject?.getVideoTracks?.().some(track=>track.muted || track.readyState==='ended')) {
      // A static image is not evidence that a connected peer stopped sending.
      stream.playbackDeadline = Date.now()+30_000;
      streamingStatus = 'Streaming';
    } else if (Date.now() > stream.playbackDeadline) {
      recoverStreaming(stream,correctGeometry?'Video playback did not resume.':'The captured video did not match the requested display geometry.');
      return;
    } else streamingStatus = !result.active?'Waiting for the PC to start capture…':
      !correctGeometry?'Waiting for the requested display size…':'Waiting for video…';
    updateStreaming();
    if (stream.ready) stream.resizeVirtual?.();
    if(stream.switching)return;
    stream.timer = setTimeout(() => keepStreaming(stream),
      stream.ready && (!stream.options.virtualDisplay || stream.exclusive || !waitForLayout(stream.options)) ? 8500 : 1500);
  } catch (error) {
    if (stream !== activeStream || lease !== stream.lease || inputId!==stream.inputId || generation!==(stream.viewer?.signal||stream.frame) || stream.switching) return;
    if(document.hidden&&stream.backgrounded&&!stream.pipActive)return;
    if ((error.status && error.status < 500) || Date.now()-stream.lastHeartbeat >= 45_000) {
      void streamFailure(stream,'The stream ended or the PC became unreachable. Start Streaming to reconnect.');
    } else {
      streamingStatus = 'Reconnecting to the PC…';
      const poor=qualityField('poor');
      if(poor){poor.hidden=false;poor.dataset.severity='red';}
      stream.timer = setTimeout(() => keepStreaming(stream),Math.min(8000,2500*2**Math.min(2,stream.heartbeatFailures||0)));
      stream.heartbeatFailures=(stream.heartbeatFailures||0)+1;
      updateStreaming();
    }
  } finally {
    if(stream.refreshing===generation)stream.refreshing = null;
  }
}
