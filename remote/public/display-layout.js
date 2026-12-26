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
    const size = resolveViewBox(svg);
    const zoom = Math.min(size.width*.74/width, size.height*.72/height);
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
      (overlaps ? 'Some displays overlap. ' : '') + 'Drag a display or use its arrow keys to move it.';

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
        element('text',{x:w/2,y:h/2,'text-anchor':'middle',fill:'white',
          'font-size':Math.max(7,Math.min(20,w/(title.length*.65),h/4))},title));
      if (h > 78 && w > 100) group.append(element('text',{x:w/2,y:h/2+21,'text-anchor':'middle',
        fill:'#c4d2ec','font-size':13},replicas.length ? d.description + ' · Replica' : d.description));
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
    if (overlaps) {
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

  globalThis.CompanionDisplayLayout = {geometry,snap,render,formatScale};
})();
