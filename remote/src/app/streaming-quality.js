const qualityField = key => document.getElementById('streaming-'+key);
function qualityPreference() {
  const values = {};
  for (const id of ['size','fps','bitrate','width','height','rate','mbps']) {
    const field = qualityField(id);
    if (!field.closest('[hidden]') && !field.validity.valid) {
      field.reportValidity();
      return null;
    }
    values[id] = field.value;
  }
  return values;
}

const presetPixels = {'720p':[1280,720],'1080p':[1920,1080],'1440p':[2560,1440],'4k':[3840,2160]};

const displayAreaPrefs=()=>displayAreaPreference(activeStream?.pendingArea??activeStream?.area??state().layoutPreference?.area);
function saveDisplayArea(pc,area){
  const runtime=state(pc.id);
  runtime.layoutPreference={...runtime.layoutPreference,area};
  void putSetting('streaming-layout:'+pc.id,runtime.layoutPreference).catch(()=>streamNotice('Unable to save the display area on this device.'));
}
function applyStreamArea(stream,area){
  if(equal(stream.area,area))return;
  stream.area=area;
  qualityField('stage').dispatchEvent(new Event('streaming-area-change'));
}
function displayAreaGeometry(preference=displayAreaPrefs(),orientation=qualityField('orientation')?.value){
  const project=source=>configuredArea(source,preference,qualityField('virtual')?.value==='virtual'?orientation:'auto');
  const stage=qualityField('stage');
  // The live tracker retains the unoccluded geometry during keyboard entry.
  const saved=activeStream&&stage?.streamingArea;
  if(saved){
    const fixed=activeStream.fixedArea;
    return project(fixed&&orientation===fixed.orientation?fixed:saved);
  }
  const editing=document.activeElement?.matches('#streaming-area-custom input[type=number]');
  const {layout,visible,insets}=readStreamingViewport(editing,true);
  if(editing&&stage?.setupSource?.layout.width===layout.width)return project(stage.setupSource);
  const source={bounds:visible,layout,insets};
  if(stage&&!activeStream)stage.setupSource=source;
  return project(source);
}
function areaViewport(area,automatic=true){
  // Fixed output modes use the physical viewport only for the existing
  // Automatic orientation choice. A margin cannot flip a fixed mode.
  const {width,height}=automatic?area.usable:area.layout;
  return {width,height,screenWidth:width,screenHeight:height,dpr:devicePixelRatio||1,
    coarse:matchMedia('(pointer:coarse)').matches,touch:navigator.maxTouchPoints>0};
}
function renderDisplayArea(preference=displayAreaPrefs(),geometry=displayAreaGeometry(preference)){
  if(!qualityField('area-mode'))return;
  if(!activeStream)qualityField('stage').setupArea=geometry;
  const {bounds,usable,orientation,custom}=geometry;
  qualityField('area-mode').value=preference.mode;
  qualityField('area-custom').hidden=preference.mode!=='custom';
  qualityField('area-note').textContent={
    full:'Use the entire available viewport, including unsafe edges where the browser allows.',
    safe:'Fit the video inside the safe edges reported by your browser.',
    custom:'Exclude any edge in CSS pixels. Margins are saved separately for each orientation.'
  }[preference.mode];
  qualityField('area-orientation').dataset.orientation=orientation;
  qualityField('area-orientation').textContent=(orientation==='portrait'?'Portrait':'Landscape')+' margins (CSS px)';
  for(const [side,opposite] of [['top','bottom'],['bottom','top'],['left','right'],['right','left']]){
    const length=['top','bottom'].includes(side)?bounds.height:bounds.width;
    for(const suffix of ['', '-number']){
      const field=qualityField('area-'+side+suffix);
      field.max=String(Math.max(0,Math.floor(length)-minimumAreaEdge-custom[opposite]));
      if(field!==document.activeElement||field.type==='range')field.value=String(custom[side]);
    }
  }
  const preview=qualityField('area-preview');
  if(qualityField('area-details').open&&bounds.width&&bounds.height){
    const height=parseFloat(getComputedStyle(preview).getPropertyValue('--area-preview-height'))||112;
    preview.style.width=Math.min(288,height*bounds.width/bounds.height)+'px';
    preview.style.aspectRatio=bounds.width+' / '+bounds.height;
    const picture=preview.firstElementChild;
    picture.style.inset=[(usable.top-bounds.top)/bounds.height,(bounds.right-usable.right)/bounds.width,
      (bounds.bottom-usable.bottom)/bounds.height,(usable.left-bounds.left)/bounds.width].map(value=>100*value+'%').join(' ');
  }
  qualityField('area-size').textContent=Math.round(usable.width)+' × '+Math.round(usable.height)+' CSS px';
  const applied=activeStream?.display?.virtual?activeStream.display.mode:'';
  const dimensions=virtualPreview(geometry);
  const scale=Number(qualityField('virtual-scale').value);
  const hz=Number(qualityField('virtual-refresh').value);
  const area=qualityField('area-mode').selectedOptions[0].textContent.replace(' (Recommended)','');
  qualityField('settings-summary').textContent=qualityField('virtual').value==='virtual'?
    dimensions.join(' × ')+' · '+hz+' Hz · '+scale+'%\n'+area+' · '+qualityField('orientation').selectedOptions[0].textContent:area;
  previewLayout({pixels:dimensions,scale:scale/100,hz});
  const logical=(pixels,factor)=>pixels.map(side=>Math.round(side/factor)).join(' × ');
  qualityField('virtual-scale-value').textContent=scale+'%';
  qualityField('virtual-resolution').textContent=(qualityField('virtual-size').value==='auto'?'Estimated display resolution · ':'Requested display · ')+
    dimensions.join(' × ')+' · '+hz+' Hz'+(applied?' · Active '+applied.replace('x',' × ').replace('@',' at ')+' Hz':'');
  const actual=activeStream?.options?.virtualDisplay&&activeStream.virtualSize;
  const activeScale=activeStream?.display?.scale||virtualScale(activeStream?.options?.virtualScale)/100;
  qualityField('logical-resolution').textContent='Estimated logical desktop · '+logical(dimensions,scale/100)+
    (actual?' · Active '+logical(actual,activeScale)+' at '+Math.round(activeScale*100)+'%':'');
}
function selectDisplayArea(side,value,commit=true){
  const pc=current();
  if(!pc)return;
  const preference=displayAreaPrefs();
  const geometry=displayAreaGeometry(preference);
  preference.mode=qualityField('area-mode').value;
  if(side==='reset')preference[geometry.orientation]=displayAreaPreference()[geometry.orientation];
  else if(side)preference[geometry.orientation]=customMargins(geometry.bounds,{...geometry.custom,[side]:value},side);
  if(commit){
    if(activeStream)activeStream.pendingArea=preference;
    else saveDisplayArea(pc,preference);
  }
  renderDisplayArea(preference);
}

function virtualPreview(geometry=displayAreaGeometry()){
  const size=qualityField('virtual-size').value;
  const dimensions=size==='custom'?[Number(qualityField('virtual-width').value),Number(qualityField('virtual-height').value)]:presetPixels[size]||[1920,1080];
  return virtualDisplayDimensions(areaViewport(geometry,size==='auto'),dimensions,qualityField('orientation').value,size==='auto');
}
function selectedDisplaySize(){
  if(qualityField('virtual').value==='virtual')return virtualPreview();
  const id=qualityField('display').value;
  const list=state().captureDisplays||[];
  const output=list.find(display=>display.id===id)||list.find(display=>display.primary)||list[0];
  const match=output?.mode?.match(/^(\d+)x(\d+)/);
  if(!match)return null;
  const dimensions=match.slice(1).map(Number);
  return ['left','right'].includes(output.orientation)?dimensions.reverse():dimensions;
}
function streamingQuality(values = qualityPreference()) {
  if (!values) return null;
  let resolution = values.size;
  if (resolution === 'custom') resolution = values.width+'x'+values.height;
  if (resolution === 'auto') {
    // Limit automatic sizing to a useful preset. Never change host rendering.
    const {width,height,dpr} = streamingViewport(qualityField('virtual').value==='virtual');
    const edge = Math.max(width,height)*Math.min(dpr,window.devicePixelRatio || 1,2);
    resolution = edge <= 1280 ? '720p' : edge <= 1920 ? '1080p' : edge <= 2560 ? '1440p' : '4k';
  }
  const fps = Number(values.fps==='custom'?values.rate:values.fps);
  let [width,height] = resolution==='display'?(selectedDisplaySize()||[1920,1080]):presetPixels[resolution] || [Number(values.width),Number(values.height)];
  if(resolution==='display'&&height>2160){width=2*Math.floor(width*2160/height/2);height=2160;}
  const automatic = Math.round(width*height*fps*.09/1000);
  const bitrate = values.bitrate==='auto' ? Math.min(automatic,800000) :
    values.bitrate==='custom' ? Math.round(Number(values.mbps)*1000) : Number(values.bitrate);
  const cols=Math.ceil(width/16), rows=Math.ceil(height/16);
  const error = qualityField('quality-error');
  error.textContent = resolution==='display'&&!selectedDisplaySize()?'The capture display did not report a mode. Choose a stream resolution.':Math.min(width,height)<128?'Choose a stream resolution with both sides at least 128 pixels.':cols*rows>139264 || Math.max(cols,rows)**2>8*139264 ||
    cols*rows*fps>16711680 || fps>90000 ? 'Reduce the resolution or frame rate.' :
    height>2160 ? 'The current viewer supports stream heights up to 2160 pixels.' :
    bitrate>800000 ? 'The video format allows up to 800 Mbps.' : '';
  error.hidden = !error.textContent;
  return error.hidden ? {resolution,fps,bitrate} : null;
}

function showStreamingQuality(quality) {
  if (!quality) return;
  for (const id of ['size','fps','bitrate','width','height','rate','mbps']) {
    const field=qualityField(id), value=quality[id] ?? (id==='size' ? quality.resolution : undefined);
    if (value==null) continue;
    if (!field.options || [...field.options].some(option=>option.value===String(value))) field.value = String(value);
    if (field.options) {
      field.closest('label').nextElementSibling.hidden = field.value!=='custom';
      field._syncCombobox?.();
    }
  }
}

// Decoder hints are advisory. The negotiated codec and live statistics are authoritative.
async function checkDecoder({resolution,fps,bitrate}) {
  const note = qualityField('decoder-note');
  note.hidden = true;
  const check = note.check = Symbol();
  if (!navigator.mediaCapabilities?.decodingInfo) return;
  if(resolution==='display')return;
  const [width,height] = presetPixels[resolution] || resolution.split('x').map(Number);
  try {
    const codecs = new Set(globalThis.RTCRtpReceiver?.getCapabilities?.('video')?.codecs
      ?.map(codec=>codec.mimeType).filter(name=>/^video\/(?:H264|H265|VP9|AV1)$/i.test(name)));
    if (!codecs.size) return;
    for (const contentType of codecs) {
      const result = await navigator.mediaCapabilities.decodingInfo({type:'webrtc',
        video:{contentType,width,height,framerate:fps,bitrate:bitrate*1000}});
      if (check !== note.check || !note.isConnected || (result.supported && result.smooth)) return;
    }
    note.textContent = 'This device may struggle to play these settings. Try a lower resolution or frame rate.';
    note.hidden = false;
  } catch { /* Some browsers expose only file decoding estimates. */ }
}

function rememberStreamingQuality() {
  const pc = current(), quality = qualityPreference();
  const request = streamingQuality(quality);
  if (!pc || !request) return;
  void checkDecoder(request);
  const game=state(pc.id).session==='game';
  state(pc.id)[game?'gameQuality':'qualityPreference']=quality;
  void putSetting((game?'streaming-game-quality:':'streaming-quality:')+pc.id,quality).catch(() => {});
}
