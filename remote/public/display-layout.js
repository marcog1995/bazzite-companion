/* Shared by KDE Manager and Remote. Positions use KScreen logical pixels. */
(() => {
  const svgNS = 'http://www.w3.org/2000/svg';
  const position = /^(-?\d+),(-?\d+)$/;
  const resolution = /^(\d{1,5})x(\d{1,5})(?:@|$)/;
  const limit = 99999;
  const clamp = value => Math.max(-limit, Math.min(limit, Math.round(value)));
  const scalePercent = new Intl.NumberFormat('en', {style:'percent', maximumFractionDigits:4});
  const formatScale = value => scalePercent.format(value);

  function debug(event, info) {
    try {
      if (typeof console !== 'undefined' && typeof console.debug === 'function') {
        console.debug('[display-layout]', event, info);
      }
    } catch (_) {}
  }

  function geometry(id, output, live = {}) {
    const out = output && typeof output === 'object' ? output : {};
    const info = live && typeof live === 'object' ? live : {};
    const mode = Array.isArray(info.modes) ? info.modes.find(item => item?.value === out.mode) : null;
    const dimensions = String(mode?.resolution || out.mode || info.currentMode || '').match(resolution);
    const rawScale = Number(out.scale || info.scale);
    const scale = Number.isFinite(rawScale) && rawScale > 0 ? rawScale : 1;
    const orientation = out.orientation || info.orientation;
    const rotated = orientation === 'left' || orientation === 'right';
    const rawW = Number(dimensions?.[1]), rawH = Number(dimensions?.[2]);
    const width = Number.isFinite(rawW) && rawW > 0 ? rawW : 1920;
    const height = Number.isFinite(rawH) && rawH > 0 ? rawH : 1080;
    const pos = String(out.position || info.position || '0,0').match(position);
    const rawX = Number(pos?.[1]), rawY = Number(pos?.[2]);
    const liveSize = (!out.mode || out.mode === info.currentMode) && scale === Number(info.scale || 1) &&
      orientation === info.orientation ? info.logicalSize : null;
    const liveW = Number(liveSize?.[0]), liveH = Number(liveSize?.[1]);
    const hasLiveSize = Number.isFinite(liveW) && liveW > 0 && Number.isFinite(liveH) && liveH > 0;
    const calcW = hasLiveSize ? liveW : (rotated ? height : width) / scale;
    const calcH = hasLiveSize ? liveH : (rotated ? width : height) / scale;
    return {id, x:Number.isFinite(rawX) ? rawX : 0, y:Number.isFinite(rawY) ? rawY : 0,
      w:Math.max(1, Math.ceil(Number.isFinite(calcW) && calcW > 0 ? calcW : 1920)),
      h:Math.max(1, Math.ceil(Number.isFinite(calcH) && calcH > 0 ? calcH : 1080)),
      primary:Boolean(out.primary), estimated:!dimensions, description:dimensions ?
        width + '×' + height + ' · ' + formatScale(scale) : 'Estimated size'};
  }

  function snap(dragged, others, x, y, distance) {
    distance = Math.min(distance, 96);
    let moveX = Infinity, moveY = Infinity;
    const closest = (candidate, existing) => Math.abs(candidate) <= distance &&
      Math.abs(candidate) < Math.abs(existing) ? candidate : existing;
    for (const other of others) {
      if (dragged.id === other.id) continue;
      if (y + dragged.h >= other.y - distance && y <= other.y + other.h + distance) {
        moveX = closest(Math.floor(other.x + (other.w - dragged.w)/2) - x, moveX);
        for (const edge of [other.x, other.x + other.w]) {
          moveX = closest(edge - x, moveX);
          moveX = closest(edge - (x + dragged.w), moveX);
        }
      }
      if (x + dragged.w >= other.x - distance && x <= other.x + other.w + distance) {
        moveY = closest(Math.floor(other.y + (other.h - dragged.h)/2) - y, moveY);
        for (const edge of [other.y, other.y + other.h]) {
          moveY = closest(edge - y, moveY);
          moveY = closest(edge - (y + dragged.h), moveY);
        }
      }
    }
    return [clamp(x + (Number.isFinite(moveX) ? moveX : 0)), clamp(y + (Number.isFinite(moveY) ? moveY : 0))];
  }

  function element(tag, attributes = {}, text = '') {
    const item = document.createElementNS(svgNS, tag);
    for (const [key,value] of Object.entries(attributes)) item.setAttribute(key,value);
    if (text) item.textContent = text;
    return item;
  }

  function resolveViewBox(svg) {
    const base = svg.viewBox?.baseVal;
    if (base && Number.isFinite(base.width) && base.width > 0 && Number.isFinite(base.height) && base.height > 0) {
      return {width: base.width, height: base.height};
    }
    const raw = typeof svg.getAttribute === 'function' ? String(svg.getAttribute('viewBox') || '') : '';
    const parts = raw.trim().split(/[\s,]+/).map(Number);
    if (parts.length === 4 && parts.every(Number.isFinite) && parts[2] > 0 && parts[3] > 0) {
      return {width: parts[2], height: parts[3]};
    }
    debug('viewbox-fallback', {raw, baseWidth: base?.width, baseHeight: base?.height});
    svg.setAttribute?.('viewBox', '0 0 740 320');
    return {width: 740, height: 320};
  }

  function render(svg, description, outputs, inventory, onMove, useSnap, onSelect, selectedId) {
    if (!svg || !description) {
      debug('missing-container', {hasSvg: Boolean(svg), hasDescription: Boolean(description)});
      return {ok: false, reason: 'missing-container'};
    }
    const list = Array.isArray(inventory) ? inventory : [];
    const map = outputs && typeof outputs === 'object' ? outputs : {};
    const active = [];
    const mirroredBySource = new Map();
    const hidden = [];
    for (const [id, output] of Object.entries(map)) {
      if (!output || typeof output !== 'object' || !output.enabled) {
        hidden.push(id);
        continue;
      }
      const targetId = output.mirror;
      const target = targetId && targetId !== id ? map[targetId] : null;
      const targetMirrors = target?.mirror && target.mirror !== targetId && map[target.mirror]?.enabled;
      if (target?.enabled && !targetMirrors) {
        const followers = mirroredBySource.get(targetId) || [];
        followers.push(id);
        mirroredBySource.set(targetId, followers);
      } else {
        active.push(geometry(id, output, list.find(item => item?.name === id)));
      }
    }
    svg.replaceChildren();
    const text = hidden.length ? 'Disabled: ' + hidden.join(', ') + '. ' : '';
    if (!active.length) {
      description.textContent = text + 'Enable a display to arrange it.';
      return {ok: false, reason: 'empty', active: 0, hidden: hidden.length};
    }
    const minX = Math.min(...active.map(d => d.x));
    const minY = Math.min(...active.map(d => d.y));
    const width = Math.max(...active.map(d => d.x+d.w)) - minX;
    const height = Math.max(...active.map(d => d.y+d.h)) - minY;
    const streaming=svg.classList?.contains('sp-map');
    if(streaming){
      // Keep geometry and drag coordinates in one aspect-preserving coordinate system.
      const ratio=Math.max(.35,Math.min(8,width/height));
      svg.setAttribute('viewBox','0 0 '+(320*ratio)+' 320');
      svg.style.aspectRatio=String(ratio);
    }
    const size = resolveViewBox(svg);
    const zoom = streaming ? .93*Math.min(size.width/width,size.height/height)
      : Math.min(size.width*.74/width, size.height*.72/height);
    const offsetX = (size.width-width*zoom)/2-minX*zoom;
    const offsetY = (size.height-height*zoom)/2-minY*zoom;
    if (![minX, minY, width, height, zoom, offsetX, offsetY].every(Number.isFinite) || width <= 0 || height <= 0 || zoom <= 0) {
      debug('invalid-scale', {minX, minY, width, height, zoom, vbWidth: size.width, vbHeight: size.height});
      description.textContent = 'Display layout preview could not calculate a valid scale. Refresh detected displays to retry.';
      return {ok: false, reason: 'invalid-scale'};
    }
    const overlaps = active.some((a,i) => active.slice(i+1).some(b =>
      a.x < b.x+b.w && b.x < a.x+a.w && a.y < b.y+b.h && b.y < a.y+a.h));
    const mirrorSummary = [...mirroredBySource.entries()].map(([src, list]) => `${list.join(', ')} replicating ${src}`).join('; ');
    description.textContent = text + (mirrorSummary ? 'Mirrored: ' + mirrorSummary + '. ' : '') +
      (active.some(d => d.estimated) ? 'Choose a resolution for outputs with estimated sizes. ' : '') +
      (overlaps ? 'Some displays overlap. ' : '') + (onMove?'Drag a display or use its arrow keys to move it.':'');

    for (const d of active) {
      const w = d.w*zoom, h = d.h*zoom;
      const replicas = mirroredBySource.get(d.id) || [];
      const title = d.id + (d.primary ? ' · Primary' : '') + (replicas.length ? ' ⇄ ' + replicas.join(', ') : '');
      const selected = selectedId && (d.id === selectedId || replicas.includes(selectedId));
      const group = element('g', {tabindex:0, class:'layout-output'+(selected?' selected':'')+(replicas.length?' mirrored':''), role:'group',
        'aria-label':title+' · '+d.description+' · position '+d.x+', '+d.y+
          (replicas.length ? ' · replicated by ' + replicas.join(', ') : '') +
          (selected?' · selected':'')});
      const move = (x,y) => group.setAttribute('transform','translate('+(x*zoom+offsetX)+' '+(y*zoom+offsetY)+')');
      move(d.x,d.y);
      group.append(element('title',{}, title+' · '+d.description),
        element('rect',{width:w,height:h,rx:Math.min(7,w/8,h/8),fill:d.primary?'#244f76':'#293b62',
          stroke:replicas.length?'#c9a6ff':d.primary?'#98e6dc':'#99b3e8','stroke-width':3}),
        ...(replicas.length && w > 24 && h > 24 ? [element('rect',{x:5,y:5,width:w-10,height:h-10,rx:Math.min(5,w/10,h/10),
          fill:'none',stroke:'#c9a6ff','stroke-width':1.5,'stroke-dasharray':'6 4'})] : []),
      );
      const lines=[d.id];
      if(d.primary)lines.push('Primary');
      if(replicas.length)lines.push('Mirrored · '+replicas.length);
      if(h>78&&w>100)lines.push(d.description);
      const font=Math.min(streaming?34:20,h/(lines.length*1.6));
      for(const [index,line] of lines.entries()){
        const y=h/2+(index-(lines.length-1)/2)*font*1.18;
        group.append(element('text',{x:w/2,y,'text-anchor':'middle','dominant-baseline':'central',
          fill:index?'#e1eaff':'white','font-weight':index?500:650,
          'font-size':Math.min(font*(index?.82:1),w/(line.length*.75+1))},line));
      }
      if(d.id===virtualId){
        const rect=group.querySelector('rect');
        rect.setAttribute('stroke-dasharray','9 5');
        rect.setAttribute('fill','#573695');
        rect.setAttribute('stroke','#e7c9ff');
      }
      if(!onMove){
        group.removeAttribute('tabindex');
        svg.append(group);
        continue;
      }
      let drag;
      group.onpointerdown = event => {
        if (drag || event.button !== 0) return;
        if (typeof onSelect === 'function' && !selected) onSelect(d.id);
        const matrix = svg.getScreenCTM();
        if (!matrix) return;
        const inverse = matrix.inverse();
        const point = new DOMPoint(event.clientX,event.clientY).matrixTransform(inverse);
        drag = {pointer:event.pointerId,inverse,point,preview:[d.x,d.y]};
        svg.append(group);
        group.setPointerCapture(event.pointerId);
        group.focus({preventScroll:true});
        event.preventDefault();
      };
      group.onpointermove = event => {
        if (drag?.pointer !== event.pointerId) return;
        const point = new DOMPoint(event.clientX,event.clientY).matrixTransform(drag.inverse);
        const x = d.x + (point.x-drag.point.x)/zoom, y = d.y + (point.y-drag.point.y)/zoom;
        if (Math.hypot(point.x-drag.point.x,point.y-drag.point.y) < 3 && !drag.moved) return;
        drag.moved = true;
        const distance = 14*Math.max(Math.abs(drag.inverse.a),Math.abs(drag.inverse.d))/zoom;
        drag.preview = (typeof useSnap === 'function' && useSnap()) && !event.altKey ? snap(d,active,x,y,distance) : [clamp(x),clamp(y)];
        move(...drag.preview);
      };
      group.onpointerup = event => {
        if (drag?.pointer !== event.pointerId) return;
        const {preview,moved} = drag;
        drag = undefined;
        if (moved && (preview[0] !== d.x || preview[1] !== d.y)) onMove(d.id,...preview);
      };
      group.onlostpointercapture = group.onpointercancel = () => {
        if (!drag) return;
        drag = undefined;
        move(d.x,d.y);
      };
      group.onclick = () => {
        if (typeof onSelect === 'function' && !selected) onSelect(d.id);
      };
      group.onfocus = () => {
        if (typeof onSelect === 'function' && !selected) onSelect(d.id);
      };
      group.onkeydown = event => {
        const direction = {ArrowLeft:[-1,0],ArrowRight:[1,0],ArrowUp:[0,-1],ArrowDown:[0,1]}[event.key];
        if (!direction) return;
        event.preventDefault();
        const step = event.shiftKey ? 100 : 10;
        onMove(d.id,clamp(d.x+direction[0]*step),clamp(d.y+direction[1]*step));
        [...svg.children].find(item => item.dataset.layoutOutput === d.id)?.focus();
      };
      group.dataset.layoutOutput = d.id;
      svg.append(group);
    }
    if (overlaps && onMove) {
      const label = document.createElement('label');
      label.textContent = ' Bring display to front ';
      const list = document.createElement('select');
      list.add(new Option('Choose a display',''));
      for (const display of active) list.add(new Option(display.id,display.id));
      list.onchange = () => {
        const target = [...svg.children].find(group => group.dataset.layoutOutput === list.value);
        if (target) { svg.append(target); target.focus({preventScroll:true}); }
      };
      label.append(list);
      description.append(label);
    }
    return {ok: true, active: active.length, hidden: hidden.length};
  }

  const virtualId = 'Virtual Display';
  const physical = list => list.filter(d=>d.connected!==false && !d.name.startsWith('Virtual-'));
  function capture(d) {
    return {enabled:!!d.enabled,primary:!!d.enabled&&!!d.primary,position:d.position??'0,0',scale:d.scale??1,
      orientation:d.orientation??'normal',mirror:d.mirror||'',...(d.currentMode?{mode:d.currentMode}:{}),
      ...(d.hdr!=null?{hdr:d.hdr}:{}),...(d.vrr?{vrr:d.vrr}:{})};
  }

  function anchorPosition(a,r,v) {
    const vertical=['top','bottom'].includes(a.side);
    const span=vertical?r.w:r.h, length=vertical?v.w:v.h;
    const free=span-length;
    const shift=Math.max(1-length,Math.min(span-1,({start:0,center:Math.floor(free/2),end:free})[a.align]+a.offset));
    return [r.x+(vertical?shift:a.side==='right'?r.w:-v.w),r.y+(!vertical?shift:a.side==='bottom'?r.h:-v.h)];
  }

  function nearestAnchor(boxes,v,x,y) {
    let best,score=Infinity;
    for(const r of boxes)for(const side of ['left','right','top','bottom']){
      const vertical=['top','bottom'].includes(side);
      for(const align of ['start','center','end']){
        const a={reference:r.id,side,align,offset:0};
        const [px,py]=anchorPosition(a,r,v);
        a.offset=clamp(vertical?x-px:y-py);
        const [u,w]=anchorPosition(a,r,v);
        const distance=Math.hypot(u-x,w-y)+Math.abs(a.offset)/1000000;
        if(distance<score){best=a;score=distance;}
      }
    }
    return best;
  }

  function layoutIssue(boxes) {
    const linked=new Set([boxes[0]]);
    for(let i=0;i<boxes.length;i++)for(const r of boxes)for(const s of boxes){
      if(r===s)continue;
      const x=Math.min(r.x+r.w,s.x+s.w)-Math.max(r.x,s.x);
      const y=Math.min(r.y+r.h,s.y+s.h)-Math.max(r.y,s.y);
      if(x>0&&y>0)return 'Displays overlap. Move a display or choose mirroring.';
      if(linked.has(r)&&Math.min(x,y)===0&&Math.max(x,y)>0)linked.add(s);
    }
    return linked.size===boxes.length?'':'Arrange active displays so their edges touch.';
  }

  // A null profile represents Keep Current Layout. The virtual row exists only for drawing.
  function project(profile,devices,size,live=true,activeVirtual=null) {
    const inventory=physical(devices).map(d=>({...d}));
    const outputs=Object.fromEntries(inventory.map(d=>[d.name,{...capture(d),primary:!profile&&d.primary}]));
    Object.assign(outputs,profile?.outputs);
    const boxes=[];
    let issue='';
    for(const [id,o] of Object.entries(outputs)){
      const d=inventory.find(item=>item.name===id);
      if(live&&profile?.outputs[id]&&(!d?.monitorKey||profile.identities[id]!==d.monitorKey))
        issue=id+' is missing or has changed. Check the display identity.';
      if(!o.enabled)continue;
      if(o.mirror){
        if(!outputs[o.mirror]?.enabled||outputs[o.mirror].mirror||o.primary)issue='Review the mirror source and primary display.';
        continue;
      }
      if(live&&d&&o.mode&&!d.modes?.some(m=>m.value===o.mode)&&d.currentMode!==o.mode)
        issue=id+' does not offer the saved mode.';
      const box=geometry(id,o,d);
      const factor=Number(o.scale||d?.scale||1),orient=o.orientation||d?.orientation;
      const dims=(o.mode||d?.currentMode||'').match(resolution);
      if(dims&&(!d?.logicalSize||o.mode&&o.mode!==d.currentMode||orient!==d.orientation||factor!==d.scale)){
        const [w,h]=dims.slice(1).map(n=>Number(n)/factor);
        const [width,height]=['left','right'].includes(orient)?[h,w]:[w,h];
        box.w=Math.round(width);box.h=Math.round(height);
      }
      if(box.estimated&&live)issue='Choose an available resolution for '+id+'.';
      const screen=d||{name:id};
      Object.assign(screen,{currentMode:o.mode||d?.currentMode,scale:factor,orientation:orient,logicalSize:[box.w,box.h]});
      if(!d)inventory.push(screen);
      boxes.push(box);
    }
    const a=profile?.anchor;
    const ref=boxes.find(b=>b.id===a?.reference);
    const [w,h]=size?size.pixels.map(n=>Math.round(n/size.scale)):[ref?.w||boxes[0]?.w||1,ref?.h||boxes[0]?.h||1];
    const v={w,h,id:virtualId};
    let point=[0,0];
    if(activeVirtual)point=activeVirtual.position;
    else if(ref)point=anchorPosition(a,ref,v);
    else if(!profile&&boxes.length){
      const right=Math.max(...boxes.map(b=>b.x+b.w));
      point=[right,Math.min(...boxes.filter(b=>b.x+b.w===right).map(b=>b.y))];
    }
    else if(boxes.length||a?.reference||!profile)issue='Choose an enabled reference display.';
    [v.x,v.y]=point;
    outputs[virtualId]={enabled:true,primary:!!(profile?.virtualPrimary??activeVirtual?.primary),position:point.join(','),scale:size?.scale||1,
      mode:size?size.pixels.join('x')+'@'+size.hz:undefined};
    inventory.push({name:virtualId,scale:size?.scale||1,currentMode:outputs[virtualId].mode,logicalSize:[w,h]});
    const note=size?'Estimated · '+w+' × '+h+' logical px · '+size.hz+' Hz · '+formatScale(size.scale):
      'Illustrative size only. Remote Streaming supplies the actual Virtual Display dimensions.';
    return {outputs,inventory,boxes,v,note,issue:issue||(profile?layoutIssue([...boxes,v]):'')};
  }

  function part(tag,text='',className=''){
    const el=document.createElement(tag);
    el.className=className;el.textContent=text;
    return el;
  }
  function action(label,fn){
    const button=part('button',label,'btn');
    button.type='button';button.onclick=fn;
    return button;
  }
  function choices(label,items,value,change){
    const select=part('select');
    select.setAttribute('aria-label',label);
    for(const [id,text] of items)select.add(new Option(text,id,false,id===value));
    select.onchange=()=>change(select.value);
    return select;
  }
  function reconcileStreamingPrimary(profile) {
    const outputs = profile.outputs || {};
    const activeRefs = Object.keys(outputs).filter(k => outputs[k].enabled && !outputs[k].mirror);
    for (const row of Object.values(outputs)) {
      if (!row.enabled || row.mirror) row.primary = false;
    }
    if (profile.virtualPrimary) {
      for (const row of Object.values(outputs)) row.primary = false;
      profile.virtualPrimary = true;
    } else {
      const current = activeRefs.find(k => outputs[k].primary);
      if (current) {
        for (const k of activeRefs) outputs[k].primary = k === current;
      } else if (activeRefs.length) {
        outputs[activeRefs[0]].primary = true;
        for (let i = 1; i < activeRefs.length; i++) outputs[activeRefs[i]].primary = false;
      } else {
        profile.virtualPrimary = true;
      }
    }
    if (!activeRefs.length) profile.anchor.reference = '';
    else if (!profile.anchor.reference && activeRefs.length === 1) profile.anchor.reference = activeRefs[0];
    return activeRefs;
  }

  function prepareStreamingDraft(ctx, id = '', duplicate = false, source = '') {
    const devices = physical(ctx.inventory || []);
    const previous = ctx.initialProfile || ctx.profiles?.[id];
    const fresh = !id || duplicate || !!ctx.initialProfile;
    const key = (id && !duplicate && ctx.profiles?.[id] && !ctx.initialProfile)
      ? id
      : Array.from(crypto.getRandomValues(new Uint8Array(16)), b => b.toString(16).padStart(2, '0')).join('');
    let profile;
    if (previous) {
      profile = structuredClone(previous);
      if (duplicate) profile.name = profile.name.slice(0, 36) + ' copy';
    } else {
      const baseOutputs = source && ctx.standard?.[source]?.outputs
        ? structuredClone(ctx.standard[source].outputs)
        : Object.fromEntries(devices.map(d => [d.name, capture(d)]));
      const identities = {};
      for (const outputName of Object.keys(baseOutputs)) {
        identities[outputName] = devices.find(d => d.name === outputName)?.monitorKey || '';
      }
      profile = {
        name: '',
        outputs: baseOutputs,
        identities,
        virtualPrimary: false,
        anchor: {reference: '', side: 'right', align: 'start', offset: 0},
      };
      const activeRefs = reconcileStreamingPrimary(profile);
      // Extend the outer edge even when the inherited primary sits in the middle.
      const bounds = activeRefs.map(k => geometry(k, profile.outputs[k], devices.find(d => d.name === k)));
      profile.anchor.reference = bounds.sort((a, b) => b.x + b.w - a.x - a.w)[0]?.id || '';
    }
    return {key, fresh, previous, profile};
  }

  function streamingMeta(profile) {
    const outputs = profile.outputs || {};
    const names = Object.keys(outputs);
    const active = names.filter(k => outputs[k].enabled && !outputs[k].mirror);
    const primary = profile.virtualPrimary
      ? virtualId
      : active.find(k => outputs[k].primary) || virtualId;
    const chips = ['Primary: ' + primary];
    const physCount = active.length;
    chips.push(physCount ? physCount + ' physical active' : 'Virtual only');
    const a = profile.anchor;
    if (a?.reference) chips.push('Anchor: ' + a.side + ' of ' + a.reference);
    return chips;
  }

  function streamingList(host, ctx) {
    const expanded=new Set([...host.querySelectorAll('details[open][data-stream-preview]')].map(d=>d.dataset.streamPreview));
    const base=host.querySelector('.sp-base-field select')?.value;
    const header = part('div', '', 'sp-header');
    header.append(
      part('h3', 'Streaming Profiles'),
      part('p', ctx.live
        ? 'Temporary layouts for Virtual Display streaming. Editing leaves the desktop unchanged.'
        : 'Saved inventory only. Detect displays to check hardware availability.', 'mini-note'),
    );

    const createBox = part('div', '', 'sp-create');
    const baseField = part('label', '', 'field sp-base-field');
    const baseOptions = [
      ['', 'Current physical layout'],
      ...Object.keys(ctx.standard || {}).map(n => [n, 'Standard · ' + n]),
    ];
    const source = choices('Base layout', baseOptions, base || '', () => {});
    const hint = part('small', 'New profiles copy this layout and its primary display.', 'sp-hint');
    baseField.append(part('span', 'Base layout', 'sp-label'), source);
    const newBtn = action('New Profile', () => editStreaming(ctx, '', false, source.value));
    newBtn.classList.add('primary');
    createBox.append(baseField, newBtn, hint);

    const entries = Object.entries(ctx.profiles || {});
    const savedSection = part('div', '', 'sp-saved');
    const sectionHead = part('div', '', 'sp-section-head');
    sectionHead.append(part('h4', 'Saved profiles'), part('span', String(entries.length), 'sp-count'));
    savedSection.append(sectionHead);

    if (!entries.length) {
      savedSection.append(part('p', 'No streaming profiles saved yet. Choose a base layout above and select New Profile.', 'sp-empty'));
    } else {
      const devices = physical(ctx.inventory || []);
      for (const [id, p] of entries) {
        const card = part('article', '', 'sp-card');
        const row = part('div', '', 'sp-row sp-card-head');
        const titleWrap = part('div', '', 'sp-card-title');
        const meta = part('div', '', 'sp-meta');
        for (const text of streamingMeta(p)) meta.append(part('span', text, 'sp-chip'));
        titleWrap.append(part('strong', p.name), meta);

        const actions = part('div', '', 'sp-card-actions');
        const deleteBtn = action('Delete', async () => {
          if (!await bcmCompanion.ask('Delete streaming profile “' + p.name + '”?')) return;
          deleteBtn.disabled=true;
          try { await ctx.save(id, null, p); }
          catch (e) { bcmCompanion.result(card,e.message,true); }
          finally { deleteBtn.disabled=false; }
        });
        deleteBtn.classList.add('warning');
        actions.append(
          action('Edit', () => editStreaming(ctx, id)),
          action('Duplicate', () => editStreaming(ctx, id, true)),
          deleteBtn,
        );
        row.append(titleWrap, actions);

        const preview = part('details', '', 'sp-preview-details');
        preview.dataset.streamPreview=id;
        preview.dataset.detailsKey='stream-preview:'+id;
        preview.open=expanded.has(id);
        preview.append(part('summary', 'Layout preview'));
        const body = part('div', '', 'sp-preview-body');
        preview.append(body);
        let rendered = false;
        preview.ontoggle = () => {
          if (!preview.open || rendered) return;
          rendered = true;
          const view = project(p, devices, ctx.size?.(), ctx.live);
          const svg = element('svg', {
            viewBox: '0 0 740 320',
            class: 'sp-map sp-map-compact',
            'aria-label': 'Preview for ' + p.name,
          });
          const info = part('p', '', 'sp-preview-info');
          const note = part('p', view.note, 'sp-hint');
          body.append(svg, info, note);
          if (view.issue) {
            const issue = part('p', view.issue, 'sp-preview-issue');
            issue.setAttribute('role', 'status');
            body.append(issue);
          }
          render(svg, info, view.outputs, view.inventory, null);
        };
        card.append(row, preview);
        savedSection.append(card);
      }
    }
    host.replaceChildren(header, createBox, savedSection);
  }

  function editStreaming(ctx,id='',duplicate=false,source=''){
    const devices=physical(ctx.inventory);
    if(id&&!ctx.initialProfile&&!ctx.profiles[id])return;
    const {key,fresh,previous,profile:p}=prepareStreamingDraft(ctx,id,duplicate,source);
    const refs=()=>Object.keys(p.outputs).filter(k=>p.outputs[k].enabled&&!p.outputs[k].mirror);
    const dialog=part('dialog','','sp-dialog');
    dialog.setAttribute('aria-label','Streaming Profile');
    const name=part('input'),fields=part('div','','sp-fields'),controls=part('div','','sp-fields');
    name.maxLength=41;name.value=p.name;name.placeholder='Profile name';name.setAttribute('aria-label','Profile name');
    const svg=element('svg',{viewBox:'0 0 740 320',class:'sp-map','aria-label':'Streaming layout'});
    const info=part('p'),note=part('p'),error=part('p');
    error.setAttribute('role','alert');
    error.dataset.operationError='';
    let chosen=virtualId,view;
    function draw(){
      view=project(p,devices,ctx.size?.(),ctx.live);
      note.textContent=view.note;
      error.textContent=view.issue;
      render(svg,info,view.outputs,view.inventory,(k,x,y)=>{
        if(k===virtualId)p.anchor=nearestAnchor(view.boxes.filter(b=>refs().includes(b.id)),view.v,x,y)||p.anchor;
        else if(p.outputs[k])p.outputs[k].position=x+','+y;
        chosen=k;refresh();
      },()=>true,k=>{if(chosen!==k){chosen=k;settings();}},chosen);
    }
    function settings(){
      fields.replaceChildren();controls.replaceChildren();
      const names=[...new Set([...devices.map(d=>d.name),...Object.keys(p.outputs)])];
      const label=(title,field,host=fields)=>{
        const el=part('label',title,'field');el.append(field);host.append(el);
      };
      const select=(title,items,value,fn,host)=>label(title,choices(title,items.map(k=>[k,k||'None']),value,
        val=>{fn(val);refresh();}),host);
      const number=(title,obj,k,step=1,fallback=0)=>{
        const input=part('input');input.type='number';input.step=step;input.value=obj[k]??fallback;
        input.min=k==='scale'?.5:-99999;
        input.max=k==='scale'?4:99999;
        input.onchange=()=>{
          if(!Number.isFinite(input.valueAsNumber)||!input.validity.valid){input.value=obj[k]??fallback;return;}
          obj[k]=input.valueAsNumber;
          draw();
        };
        label(title,input);
      };
      const check=(title,value,fn)=>{
        const input=part('input');input.type='checkbox';input.checked=value;
        input.onchange=()=>{fn(input.checked);refresh();};
        label(title,input);
      };
      select('Display',[virtualId,...names],chosen,k=>chosen=k,controls);
      select('Primary',[virtualId,...refs()],p.virtualPrimary?virtualId:refs().find(k=>p.outputs[k].primary),k=>{
        p.virtualPrimary=k===virtualId;
        for(const [id,row] of Object.entries(p.outputs))row.primary=id===k;
      },controls);
      if(chosen===virtualId){
        const a=p.anchor;
        if(refs().length||a.reference){
          select('Anchor display',['',...refs()],a.reference,k=>a.reference=k);
          select('Side',['right','left','top','bottom'],a.side,k=>a.side=k);
          select('Alignment',['start','center','end'],a.align,k=>a.align=k);
          number('Offset (logical px)',a,'offset');
        }
        return;
      }
      const d=devices.find(item=>item.name===chosen),o=p.outputs[chosen];
      check('Include in profile',!!o,on=>{
        if(on&&d){p.outputs[chosen]={...capture(d),primary:false};p.identities[chosen]=d.monitorKey||'';}
        else{delete p.outputs[chosen];delete p.identities[chosen];}
      });
      if(!o){fields.append(part('p','Excluded displays keep their current settings.'));return;}
      if(d?.monitorKey&&d.monitorKey!==p.identities[chosen])fields.append(action('Use connected '+chosen,()=>{
        p.identities[chosen]=d.monitorKey;refresh();
      }));
      check('Active',o.enabled,on=>o.enabled=on);
      if(!o.enabled)return;
      select('Resolution and Hz',[...new Set(['',...(d?.modes||[]).map(m=>m.value),o.mode||''])],o.mode||'',k=>{
        if(k)o.mode=k;else delete o.mode;
      });
      number('Scale',o,'scale',0.05,d?.scale||1);
      select('Orientation',['normal','left','right','inverted'],o.orientation||'normal',k=>o.orientation=k);
      const [x,y]=(o.position||d?.position||'0,0').split(',').map(Number);
      const pos={x,y};
      for(const k of ['x','y']){
        const input=part('input');input.type='number';input.value=pos[k];
        input.onchange=()=>{if(!Number.isFinite(input.valueAsNumber)){input.value=pos[k];return;}pos[k]=clamp(input.valueAsNumber);o.position=pos.x+','+pos.y;draw();};
        label(k.toUpperCase(),input);
      }
      select('Mirror',['',...refs().filter(k=>k!==chosen)],o.mirror||'',k=>o.mirror=k);
      if(d?.vrrSupported||o.vrr)select('VRR',['','never','automatic','always'],o.vrr||'',k=>o.vrr=k);
      select('HDR',['Unchanged','On','Off'],o.hdr==null?'Unchanged':o.hdr?'On':'Off',value=>{
        if(value==='Unchanged')delete o.hdr;else o.hdr=value==='On';
      });
    }
    function refresh(){
      reconcileStreamingPrimary(p);
      settings();draw();
    }
    function validateLayout(options){
      const valid=checkLayout(options);
      if(!valid)bcmCompanion.reveal(error);
      return valid;
    }
    function checkLayout({requireName}) {
      p.name = name.value.trim();
      draw();
      if (view.issue) return false;
      if (!Object.keys(p.outputs).length) {
        error.textContent = 'Include a physical display. To use only the Virtual Display, select Turn Off.';
        return false;
      }
      if (requireName) {
        if (!/^[A-Za-z](?:[A-Za-z0-9 _-]{0,39}[A-Za-z0-9_-])?$/.test(p.name) ||
            Object.entries(ctx.profiles).some(([k, r]) => k !== key && r.name.toLowerCase() === p.name.toLowerCase())) {
          error.textContent = 'Choose a unique name starting with a letter. Use letters, digits, spaces, - or _.';
          return false;
        }
      } else if (!p.name) {
        p.name = 'Temporary';
      }
      if (Object.values(p.identities).some(v => !v)) {
        error.textContent = 'Detect and confirm the physical displays first.';
        return false;
      }
      return true;
    }
    const header = part('div', '', 'sp-header');
    header.tabIndex = -1;
    header.append(part('strong', 'Streaming Profile'));
    const footer = part('div', '', 'sp-footer');
    if (ctx.liveApply) {
      const canSave = ctx.canSave !== false;
      const cancel = action('Cancel', () => dialog.close());
      const applyTemp = action('Apply temporarily', async () => {
        if (!validateLayout({requireName: false})) return;
        applyTemp.disabled = true;
        saveApply.disabled = true;
        cancel.disabled = true;
        applyTemp.textContent = 'Applying…';
        try {
          await ctx.liveApply(structuredClone(p), {save: false, id: key});
          dialog.close();
        } catch (e) {
          bcmCompanion.showError(error,e.message);
          applyTemp.textContent = 'Apply temporarily';
          applyTemp.disabled = false;
          saveApply.disabled = !canSave;
          cancel.disabled = false;
        }
      });
      const saveApply = action('Save & Apply', async () => {
        if (!canSave || !validateLayout({requireName: true})) return;
        applyTemp.disabled = true;
        saveApply.disabled = true;
        cancel.disabled = true;
        saveApply.textContent = 'Saving…';
        try {
          await ctx.liveApply(structuredClone(p), {save: true, id: key, previous: fresh ? undefined : previous});
          dialog.close();
        } catch (e) {
          bcmCompanion.showError(error,e.message);
          saveApply.textContent = 'Save & Apply';
          applyTemp.disabled = false;
          saveApply.disabled = !canSave;
          cancel.disabled = false;
        }
      });
      saveApply.classList.add('primary');
      saveApply.disabled = !canSave;
      if (!canSave) saveApply.title = 'Shared settings permission is required to save profiles permanently.';
      footer.append(cancel, applyTemp, saveApply);
    } else {
      const cancel = action('Cancel', () => dialog.close());
      const save = action('Save', async () => {
        if (!validateLayout({requireName: true})) return;
        save.disabled = true;
        cancel.disabled = true;
        save.textContent = 'Saving…';
        try {
          await ctx.save(key, structuredClone(p), fresh ? undefined : previous);
          dialog.close();
        } catch (e) {
          bcmCompanion.showError(error,e.message);
          save.textContent = 'Save';
          save.disabled = false;
          cancel.disabled = false;
        }
      });
      save.classList.add('primary');
      footer.append(cancel, save);
    }
    const grid=part('div','','sp-grid');
    grid.append(controls,fields);
    dialog.append(header,name,svg,info,note,grid,error,footer);
    document.body.append(dialog);
    dialog.oncancel=event=>{if(footer.querySelector('button').disabled)event.preventDefault();};
    function resize(){
      const message=error.textContent;
      const validation=view.issue;
      draw();
      if(message&&message!==validation)error.textContent=message;
    }
    dialog.onclose=()=>{window.removeEventListener('resize',resize);dialog.remove();};
    bcmCompanion.showDialog(dialog);
    refresh();
    window.addEventListener('resize',resize);
  }

  globalThis.CompanionDisplayLayout = {geometry,snap,render,formatScale,capture,project,prepareStreamingDraft,reconcileStreamingPrimary,streamingList,editStreaming};
})();
