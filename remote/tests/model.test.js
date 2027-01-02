import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync, writeFileSync} from 'node:fs';
import {physicalMode, KINDS, merge, mergeDisplayEdit, equal, backup, importBackup, validateConfig, request, cancelPCRequests, httpsAddress, connectionAddress, destinations, quickChoices, quickAccess, searchActions, backupPreferences, favoriteEntries, favoriteMap} from '../public/model.js';
import {standardPad,mergePads,streamingSink,stickDefaults,stickAxes,stickGeometry,stickOutput,padDefaults,orderedPadStates} from '../public/gamepad.js';
import {clampView, videoDiagnostics, presentationMeter, playbackState, connectionQuality, videoEnded, configuredArea, streamingDisplayArea, displayAreaPreference, customMargins, virtualDisplayDimensions, viewportRectangle, captureViewportRectangle} from '../public/streaming-viewer.js';
import {streamingPreferences,defaultQuick,defaultBar,barGroups,nearestBarEdge} from '../public/streaming-controls.js';
import {directPointerGesture,directPointerPosition} from '../public/streaming-input.js';
import {referencePDF} from '../public/pdf.js';
import '../public/display-layout.js';

test('display area respects already excluded viewport edges and asymmetric custom margins',()=>{
  const rect=(left,top,width,height)=>({left,top,width,height,right:left+width,bottom:top+height});
  const layout=rect(0,0,390,844),visible=rect(0,20,390,824);
  const insets={top:20,bottom:34,left:0,right:0};
  assert.equal(displayAreaPreference().mode,'safe');
  assert.deepEqual(streamingDisplayArea(visible,layout,insets).usable,rect(0,20,390,790));
  assert.deepEqual(streamingDisplayArea(visible,layout,insets,{mode:'full'}).usable,visible);
  const custom=displayAreaPreference({mode:'custom',portrait:{bottom:80},landscape:{left:42,right:18}});
  const area=streamingDisplayArea(visible,layout,insets,custom);
  const fixed=configuredArea(area,custom,'landscape');
  assert.equal(fixed.orientation,'landscape');
  assert.deepEqual(fixed.usable,rect(62,0,764,390));
  assert.deepEqual(configuredArea(fixed,custom,'portrait').usable,area.usable);
  assert.deepEqual(configuredArea(area,custom,'auto').usable,area.usable);
  assert.deepEqual(configuredArea(area,{mode:'safe'},'landscape').usable,rect(20,0,790,390));
  assert.deepEqual(area.usable,rect(0,20,390,744));
  assert.deepEqual(area.controls,rect(0,20,390,790));
  const landscape=rect(0,0,844,390),landscapeInsets={top:0,bottom:21,left:52,right:52};
  assert.deepEqual(streamingDisplayArea(landscape,landscape,landscapeInsets,custom).usable,rect(42,0,784,390));
  assert.deepEqual(streamingDisplayArea(visible,layout,insets,custom).usable,area.usable);
  assert.deepEqual(streamingDisplayArea(visible,layout,{top:0,bottom:0,left:0,right:0}).usable,visible);
  assert.deepEqual(customMargins(visible,{top:50,bottom:9999,left:-3,right:9999},'bottom'),
    {top:50,bottom:582,left:0,right:198});
  assert.equal(custom.portrait.bottom,80);
});

test('settled CSS viewport rejects stale visual geometry regardless of rotation history',()=>{
  const rect=(left,top,width,height)=>({left,top,width,height,right:left+width,bottom:top+height});
  const portrait=rect(0,0,390,844),landscape=rect(0,0,844,390);
  const visualPortrait={width:390,height:824,offsetTop:20,offsetLeft:0,scale:1};
  const visualLandscape={width:844,height:390,offsetTop:0,offsetLeft:0,scale:1};
  const settled=viewportRectangle(portrait,visualPortrait,{width:390,height:824});
  assert.deepEqual(settled,rect(0,20,390,824));
  // A stale landscape-sized or square intermediate report cannot change the
  // dimensions supplied by the independently settled CSS viewport.
  for(const previous of [visualLandscape,{...visualPortrait,height:390,offsetTop:120}]){
    assert.deepEqual(viewportRectangle(portrait,previous,{width:390,height:844}),portrait);
  }
  assert.deepEqual(viewportRectangle(landscape,visualPortrait,landscape),landscape);
  assert.deepEqual(viewportRectangle(portrait,visualPortrait,{width:390,height:824}),settled);
  const keyboard={...visualPortrait,height:360,offsetTop:80};
  assert.deepEqual(viewportRectangle(portrait,keyboard,portrait,true),rect(0,80,390,360));
  assert.deepEqual(viewportRectangle(portrait,{...keyboard,scale:2,width:195},portrait),rect(0,80,195,360));
});

test('stream capture never replaces a coherent smaller visual viewport with a stale larger CSS measurement',()=>{
  const rect=(left,top,width,height)=>({left,top,width,height,right:left+width,bottom:top+height});
  const portrait=rect(0,0,402,874),landscape=rect(0,0,874,402);
  const visible={width:402,height:812,offsetTop:62,offsetLeft:0,scale:1};
  const safe={top:62,bottom:34,left:0,right:0};
  const expected=rect(0,62,402,812);
  assert.deepEqual(captureViewportRectangle(portrait,visible,portrait),expected);
  assert.deepEqual(captureViewportRectangle(portrait,{...visible,height:874,offsetTop:62},{width:402,height:812}),rect(0,0,402,812));
  assert.deepEqual(captureViewportRectangle(portrait,{...visible,height:874,offsetTop:0},rect(0,62,402,812)),rect(0,0,402,812));
  assert.deepEqual(captureViewportRectangle(portrait,visible,rect(0,0,402,800)),expected);
  assert.deepEqual(captureViewportRectangle(portrait,null,rect(0,62,402,812)),rect(0,0,402,812));
  assert.deepEqual(streamingDisplayArea(expected,portrait,safe,{mode:'full'}).usable,expected);
  assert.deepEqual(streamingDisplayArea(expected,portrait,safe,{mode:'safe'}).usable,rect(0,62,402,778));
  const custom={mode:'custom',portrait:{bottom:25},landscape:{left:32}};
  assert.deepEqual(streamingDisplayArea(expected,portrait,safe,custom).usable,rect(0,62,402,787));
  // When the status bar has already been excluded from the layout viewport,
  // an offset that would extend beyond it must be discarded.
  assert.deepEqual(captureViewportRectangle(rect(0,0,402,812),visible,portrait),rect(0,0,402,812));
  // Inconsistent rotation reports fall back to one complete CSS rectangle.
  assert.deepEqual(captureViewportRectangle(portrait,{...visible,width:874,height:402},portrait),portrait);
  assert.deepEqual(captureViewportRectangle(landscape,visible,landscape),landscape);
  assert.deepEqual(captureViewportRectangle(portrait,visible,portrait),expected);
  assert.deepEqual(captureViewportRectangle(portrait,{...visible,width:300,height:350,offsetTop:100,scale:1.5},portrait),rect(0,100,300,350));
  assert.deepEqual(captureViewportRectangle(portrait,{...visible,height:320},portrait,true),rect(0,62,402,320));
});

test('physical iPhone portrait return keeps the full safe area when the CSS probe reports the root scroll offset',()=>{
  const rect=(left,top,width,height)=>({left,top,width,height,right:left+width,bottom:top+height});
  const landscape=rect(0,0,874,402),portrait=rect(0,0,402,812);
  const ready={width:402,height:812,offsetTop:0,offsetLeft:0,pageTop:0,scale:1};
  const shifted={...ready,offsetTop:62,pageTop:62};
  const displacedProbe=rect(0,-62,402,812);
  const safe={top:0,bottom:34,left:0,right:0};
  const landscapeSafe={top:0,bottom:20,left:62,right:62};
  for(const prefs of [{mode:'full'},{mode:'safe'},{mode:'custom',portrait:{top:8,bottom:25},landscape:{left:50,right:50}}]){
    const initial=streamingDisplayArea(captureViewportRectangle(portrait,ready,portrait),portrait,safe,prefs);
    const rotated=streamingDisplayArea(captureViewportRectangle(landscape,{width:874,height:402,scale:1},landscape),landscape,landscapeSafe,prefs);
    const returned=streamingDisplayArea(captureViewportRectangle(portrait,shifted,displacedProbe),portrait,safe,prefs);
    assert.deepEqual(returned,initial);
    assert.equal(rotated.orientation,'landscape');
    assert.deepEqual(virtualDisplayDimensions({...returned.usable,dpr:3},[1280,720],'auto',true),
      virtualDisplayDimensions({...initial.usable,dpr:3},[1280,720],'auto',true));
  }
  assert.deepEqual(streamingDisplayArea(captureViewportRectangle(portrait,shifted,displacedProbe),portrait,safe,{mode:'safe'}).usable,
    rect(0,0,402,778));
});

test('Match Device sizes the usable rectangle with the existing encoder alignment and limits',()=>{
  const viewport={width:390,height:744,dpr:3};
  const [width,height]=virtualDisplayDimensions(viewport,[1280,720],'auto',true);
  assert.deepEqual([width,height],[1128,2160]);
  // Alignment can create a few pixels of letterboxing, but the excluded
  // bottom margin cannot become a matching centered top margin.
  const fittedHeight=viewport.width*height/width;
  assert.ok(Math.abs(viewport.height-fittedHeight)<8);
  assert.deepEqual(virtualDisplayDimensions(viewport,[1920,1080],'landscape'),[1920,1080]);
  assert.deepEqual(virtualDisplayDimensions(viewport,[1920,1080],'auto'),[1080,1920]);
  assert.deepEqual(virtualDisplayDimensions({width:784,height:390,dpr:2},[1280,720],'auto',true),[1568,776]);
});

test('uses fractional scaled portrait geometry, negative coordinates and directional edge snapping', () => {
  const {geometry,snap} = globalThis.CompanionDisplayLayout;
  const portrait = geometry('DP-1',{mode:'2560x1440@60',orientation:'left',scale:1.5,position:'-960,0'});
  const landscape = geometry('DP-2',{mode:'1920x1080@60',scale:1,position:'0,0',primary:true});
  const third = geometry('DP-3',{mode:'1920x1080@60',position:'1920,-100'});
  assert.equal(portrait.x,-960);
  assert.equal(portrait.w,960);
  assert.equal(portrait.h,1707);
  assert.equal(landscape.primary,true);
  assert.equal(snap(portrait,[portrait,landscape,third],-963,5,12).join(','),'-960,0');
  assert.equal(snap(landscape,[portrait,landscape,third],3,-102,12).join(','),'0,-100');
});

const id = 'a'.repeat(32);
const action = 'target:builtin:AudioCycle';
const binding = {name:'Audio', buttons:['VIEW','A'], action, hold_ms:1800, cooldown_ms:1000, enabled:true};
const config = {
  preferred:'steam',controllerSync:false,
  controllers:Object.fromEntries(KINDS.map(kind => [kind,kind === 'steam' ? {[id]:binding} : {}])),
  keyboard:{a:{id:'a',name:'Volume',key:'A',modifiers:['CTRL','ALT'],action,enabled:true}},
  displays:{desk:{outputs:{'DP-1':{enabled:true,mode:'1920x1080@60',primary:true}},audio:{mode:'auto'}}},
};
const snapshot = {
  controllers:Object.fromEntries(KINDS.map(kind => [kind,{buttons:['VIEW','A','B']}])) ,
  catalog:{selectable:[action],targets:[{target:'builtin:AudioCycle',minHoldMs:100}],groups:[]},
  glyphs:{steam:{A:[['c',16,16,11],['t','A']], VIEW:[['r',6,10,15,14]]}},
};
const copy = () => structuredClone(config);

test('controller names and layout descriptions count Unicode code points',()=>{
  const edited=copy();
  edited.keyboard.a.name='😀'.repeat(71);
  assert.throws(()=>validateConfig(edited,snapshot),/Keyboard shortcut name/);
  edited.keyboard.a.name='😀'.repeat(70);
  edited.displays.desk.description='😀'.repeat(300);
  for(const size of [70,71,100]) {
    edited.controllers.steam[id].name='😀'.repeat(size);
    validateConfig(edited,snapshot);
  }
  edited.controllers.steam[id].name+='!';
  assert.throws(()=>validateConfig(edited,snapshot),/Controller name/);
  edited.controllers.steam[id].name='Edited';
  edited.displays.desk.description+='!';
  assert.throws(()=>validateConfig(edited,snapshot),/description/);
});

test('keyboard timing survives export and enforces action limits',()=>{
  const edited=copy();
  edited.keyboard.a.hold_ms=500;
  assert.equal(validateConfig(edited,snapshot).keyboard.a.hold_ms,500);
  for(const ms of [99,15001,1.5,false]){
    edited.keyboard.a.hold_ms=ms;
    assert.throws(()=>validateConfig(edited,snapshot),/Hold Time/);
  }
});

test('device choices migrate independently and profiles merge by stable ID',()=>{
  assert.equal(physicalMode({isolate:true}),'off');
  assert.equal(physicalMode({isolate:false}),'keep');
  assert.equal(physicalMode({}),'keep');
  assert.equal(physicalMode({isolate:true,physicalMode:'custom'}),'custom');
  const id='a'.repeat(32);
  const p={name:'desk',outputs:{'DP-1':{enabled:true,mode:'1920x1080@60'}},identities:{'DP-1':'b'.repeat(64)},
    virtualPrimary:true,anchor:{reference:'DP-1',align:'end',side:'left',offset:0}};
  const draft={...copy(),streamingProfiles:{[id]:p}};
  validateConfig(draft,snapshot);
  const renamed=structuredClone(draft);
  renamed.streamingProfiles[id].name='Bedroom';
  const merged=merge(draft,renamed,draft);
  assert.equal(merged.config.streamingProfiles[id].name,'Bedroom');
  assert.equal(Object.getPrototypeOf(merged.config.displays),null);
  assert.deepEqual({...merged.config.displays},config.displays);
  assert.equal(merge(draft,renamed,{...copy(),streamingProfiles:{}}).conflicts.length,1);
  const live=[{name:'DP-1',currentMode:'1920x1080@60',monitorKey:p.identities['DP-1'],enabled:true,primary:true}];
  const size={pixels:[1112,2160],scale:1.5,hz:120};
  const {project}=globalThis.CompanionDisplayLayout;
  const portrait=project(p,live,size);
  assert.equal(portrait.issue,'');
  assert.deepEqual([portrait.v.x,portrait.v.y],[-741,-360]);
  assert.equal(project(p,live,{...size,pixels:[2160,1112]}).v.y,339);
  assert.equal(project(null,live,size).v.x,1920);
  assert.match(project(p,[],size).issue,/missing/);
  assert.equal(p.outputs['Virtual Display'],undefined);
  p.outputs['DP-1'].primary=true;
  assert.throws(()=>validateConfig(draft,snapshot));
});

test('streaming profile drafts inherit primary and keep explicit choices', () => {
  const {prepareStreamingDraft,reconcileStreamingPrimary}=globalThis.CompanionDisplayLayout;
  const keyA='1'.repeat(64),keyB='2'.repeat(64);
  const inventory=[
    {name:'DP-1',connected:true,enabled:true,primary:false,position:'0,0',scale:1,orientation:'normal',currentMode:'1920x1080@60',monitorKey:keyA},
    {name:'HDMI-A-1',connected:true,enabled:true,primary:true,position:'1920,0',scale:1,orientation:'normal',currentMode:'2560x1440@60',monitorKey:keyB},
  ];
  const standard={
    LivingRoom:{outputs:{
      'DP-1':{enabled:true,primary:true,position:'0,0',scale:1,orientation:'normal',mode:'1920x1080@60'},
      'HDMI-A-1':{enabled:true,primary:false,position:'1920,0',scale:1,orientation:'normal',mode:'2560x1440@60'},
    }},
    NoPrimary:{outputs:{
      'DP-1':{enabled:false,primary:true,position:'0,0',scale:1,orientation:'normal',mode:'1920x1080@60'},
      'HDMI-A-1':{enabled:true,primary:false,position:'0,0',scale:1,orientation:'normal',mode:'2560x1440@60'},
    }},
  };
  const savedId='c'.repeat(32);
  const saved={
    name:'VirtualFirst',
    outputs:{'DP-1':{enabled:true,primary:false,position:'0,0',scale:1,orientation:'normal',mode:'1920x1080@60'}},
    identities:{'DP-1':keyA},
    virtualPrimary:true,
    anchor:{reference:'DP-1',side:'right',align:'start',offset:0},
  };
  const ctx={inventory,standard,profiles:{[savedId]:saved}};

  // From Current physical layout -> inherits HDMI-A-1 as primary, not Virtual Display.
  const fromCurrent=prepareStreamingDraft(ctx,'',false,'').profile;
  assert.equal(fromCurrent.virtualPrimary,false);
  assert.equal(fromCurrent.outputs['HDMI-A-1'].primary,true);
  assert.equal(fromCurrent.outputs['DP-1'].primary,false);

  // From Standard profile -> inherits LivingRoom's DP-1 primary.
  const fromStd=prepareStreamingDraft(ctx,'',false,'LivingRoom').profile;
  assert.equal(fromStd.virtualPrimary,false);
  assert.equal(fromStd.outputs['DP-1'].primary,true);
  assert.equal(fromStd.outputs['HDMI-A-1'].primary,false);

  // Disabled original primary falls back to first active physical display.
  const fallback=prepareStreamingDraft(ctx,'',false,'NoPrimary').profile;
  assert.equal(fallback.virtualPrimary,false);
  assert.equal(fallback.outputs['DP-1'].primary,false);
  assert.equal(fallback.outputs['HDMI-A-1'].primary,true);

  // Disabling the active primary during edit falls back to remaining physical display.
  fromCurrent.outputs['HDMI-A-1'].enabled=false;
  reconcileStreamingPrimary(fromCurrent);
  assert.equal(fromCurrent.virtualPrimary,false);
  assert.equal(fromCurrent.outputs['DP-1'].primary,true);

  // Disabling all physical displays falls back to Virtual Display.
  fromCurrent.outputs['DP-1'].enabled=false;
  reconcileStreamingPrimary(fromCurrent);
  assert.equal(fromCurrent.virtualPrimary,true);

  // Empty inventory falls back to Virtual Display.
  const empty=prepareStreamingDraft({inventory:[],standard:{},profiles:{}},'',false,'').profile;
  assert.equal(empty.virtualPrimary,true);

  // Edit and duplicate preserve explicit virtualPrimary choice without mutating saved record.
  const edited=prepareStreamingDraft(ctx,savedId,false,'').profile;
  assert.equal(edited.virtualPrimary,true);
  const dup=prepareStreamingDraft(ctx,savedId,true,'').profile;
  assert.equal(dup.virtualPrimary,true);
  assert.equal(dup.name,'VirtualFirst copy');
  assert.equal(saved.name,'VirtualFirst');
  assert.equal(saved.virtualPrimary,true);
});

test('merges action favorites independently and preserves legacy backups', () => {
  const first = 'audio-0123456789ab', second = 'steam-0123456789ab';
  const old = [{id:first,label:'Audio'}];
  const local = {...copy(),favorites:favoriteMap(old)};
  const shared = {...copy(),favorites:{[second]:''}};
  const result = merge(config,local,shared);
  assert.equal(result.conflicts.length,0);
  assert.equal(result.config.favorites[first],'Audio');
  assert.equal(Object.hasOwn(result.config.favorites,second),true);
  assert.equal(favoriteEntries({draft:shared,favorites:old})[0].id,second);
  assert.equal(importBackup(backup(config,{favorites:old}),shared,snapshot).favorites[first],'Audio');
  assert.equal(Object.hasOwn(merge(config,local,config).config,'favorites'),false);
});

test('merges independent configuration changes', () => {
  const phone = copy(), pc = copy();
  phone.controllers.steam[id].hold_ms = 2700;
  pc.keyboard.a.key = 'B';
  const result = merge(config,phone,pc);
  assert.equal(result.conflicts.length,0);
  assert.equal(result.config.controllers.steam[id].hold_ms,2700);
  assert.equal(result.config.keyboard.a.key,'B');
});

test('exposes an edit/delete conflict and applies the chosen version', () => {
  const phone = copy(), pc = copy();
  delete phone.controllers.steam[id];
  pc.controllers.steam[id].hold_ms = 3800;
  const result = merge(config,phone,pc);
  assert.equal(result.conflicts.length,1);
  const key = 'controllers/steam/' + id;
  assert.equal(result.conflicts[0].local,undefined);
  assert.ok(equal(merge(config,phone,pc,{[key]:'pc'}).config,pc));
  assert.ok(equal(merge(config,phone,pc,{[key]:'phone'}).config,phone));
});

test('recognizes the same applied changes after reconnecting', () => {
  const changed = copy();
  changed.preferred = 'xbox';
  assert.ok(equal(merge(config,changed,changed).config,changed));
});

test('keeps logical portrait centering across repeated moves and config reload', () => {
  const {geometry,snap} = globalThis.CompanionDisplayLayout;
  const display = {enabled:true,mode:'2560x1440@60',orientation:'right',scale:1.5,position:'-960,-314'};
  const wide = geometry('DP-2',{mode:'1920x1080@60',position:'0,0',primary:true});
  const third = geometry('DP-3',{mode:'3840x2160@60',scale:2,position:'1920,200'});
  for (let i=0; i<10; i++) {
    const portrait = geometry('DP-1',JSON.parse(JSON.stringify(display)));
    assert.deepEqual(snap(portrait,[portrait,wide,third],portrait.x-2,portrait.y+3,12),[-960,-314]);
    assert.equal(portrait.x+portrait.w,wide.x);
    assert.ok(Math.abs((portrait.y+portrait.h/2)-(wide.y+wide.h/2)) <= 0.5);
    assert.deepEqual([portrait.w,portrait.h],[960,1707]);
  }
});

test('preserves audio and differing display edits when background sync updates an open profile', () => {
  const base = copy().displays.desk;
  const local = structuredClone(base);
  local.outputs['DP-1'].position = '-960,-314';
  const latest = structuredClone(base);
  latest.audio = {mode:'device',move_streams:true,target:{sink_name:'fixture'}};
  latest.outputs['DP-2'] = {enabled:true,position:'0,0'};
  const merged = mergeDisplayEdit(base,local,latest);
  assert.deepEqual(merged.audio,latest.audio);
  assert.equal(merged.outputs['DP-1'].position,'-960,-314');
  assert.equal(merged.outputs['DP-2'].position,'0,0');
  latest.outputs['DP-1'].position = '-960,-500';
  assert.throws(() => mergeDisplayEdit(base,local,latest),/edits are still open/);
  const next = copy();
  next.displays['Living Room'] = merged;
  assert.ok(validateConfig(next,snapshot,config));
  next.displays['living room'] = merged;
  assert.throws(() => validateConfig(next,snapshot,config),/already uses this name/);
});

test('blocks local duplicate shortcuts and validates backups without credentials', () => {
  const duplicate = copy();
  duplicate.keyboard.b = {...duplicate.keyboard.a,id:'b'};
  assert.throws(() => validateConfig(duplicate,snapshot,config),/Duplicate key/);
  const archive = backup(config);
  assert.equal(archive.configuration.displays.desk.audio,undefined);
  assert.ok(equal(importBackup(archive,config,snapshot),config));
  assert.throws(() => importBackup({...archive,token:'secret'},config,snapshot),/Invalid configuration format/);
  assert.throws(() => importBackup({...archive,schema:2},config,snapshot),/Unsupported/);
  const manager = {format:'bazzite-companion-manager-profile',schema:1,section:'keyboard',
    data:{version:2,bindings:[{...config.keyboard.a,key:'B'}]}};
  assert.equal(importBackup(manager,config,snapshot).keyboard.a.key,'B');
});

test('busy commands surface one error without replaying toggles or power requests',async()=>{
  for(const action of ['toggle','poweroff']){
    let calls=0;
    await assert.rejects(()=>request({endpoint:'https://pc.example.org'},'action',{action},async()=>{
      calls++;
      return {ok:false,status:409,json:async()=>({error:'Another action is running.',code:'action_busy'})};
    }),{status:409,code:'action_busy'});
    assert.equal(calls,1);
  }
});

test('removing a PC aborts only its pending requests and preserves stream teardown',async()=>{
  const pc={id:'one',endpoint:'https://pc.example.org'};
  const signals=[];
  const fetcher=async(url,{signal})=>{
    signals.push(signal);
    return {ok:true,status:200,json:async()=>({protocol:1})};
  };
  const jobs=[request(pc,'status',undefined,fetcher),request({...pc,id:'two'},'status',undefined,fetcher),
    request(pc,'streaming-stop',{},fetcher)];
  cancelPCRequests(pc.id);
  assert.ok(signals[0].aborted&&!signals[1].aborted&&!signals[2].aborted);
  await Promise.all(jobs);
});

test('enforces HTTPS origins and handles authentication or version rejection', async () => {
  assert.throws(() => httpsAddress('http://pc.example.org'));
  assert.throws(() => httpsAddress('https://user:pw@pc.example.org'));
  assert.throws(() => httpsAddress('https://192.168.0.10'));
  const pc = {endpoint:'https://pc.example.org:8766',device:id,token:'dedicated-token'};
  const ok = await request(pc,'status',undefined,async (url, options) => {
    assert.equal(url,'https://pc.example.org:8766/bcm/v1/status');
    assert.equal(options.headers.Authorization,'Bearer ' + id + '.dedicated-token');
    assert.equal(options.credentials,'omit');
    assert.equal(options.redirect,'error');
    return {ok:true,status:200,json:async () => ({protocol:1})};
  });
  assert.equal(ok.protocol,1);
  await assert.rejects(() => request(pc,'status',undefined,async () =>
    ({ok:false,status:401,json:async () => ({error:'revoked'})})),{status:401});
  await assert.rejects(() => request(pc,'status',undefined,async () =>
    ({ok:true,status:200,json:async () => ({protocol:9})})),{status:426});
});

test('limits Local HTTP to the current app origin and rejects paths and credentials', () => {
  const local = 'http://192.168.10.2:8765';
  assert.equal(connectionAddress(local,local),local);
  assert.equal(connectionAddress('https://pc.example.org:8766',local),'https://pc.example.org:8766');
  for (const [url, origin] of [
    [local, 'https://pc.example.org:8766'],
    [local, 'http://192.168.10.3:8765'],
    [local+'/other', local],
    [local+'?other', local],
    ['http://name@192.168.10.2:8765',local],
  ]) assert.throws(() => connectionAddress(url,origin));
});

test('builds a searchable PDF with controller vectors and correct cross-reference positions', () => {
  const pdf = referencePDF({name:'Test PC',snapshot,draft:config}, ['steam','keyboard']);
  assert.ok(pdf.startsWith('%PDF-1.4'));
  assert.match(pdf,/BAZZITE COMPANION/);
  assert.match(pdf,/Steam Controller/);
  assert.match(pdf,/\(Audio\)/);
  assert.match(pdf,/ re S/);
  const xref = Number(pdf.match(/startxref\n(\d+)/)[1]);
  assert.equal(pdf.slice(xref,xref+4),'xref');
  if (process.env.BCM_PDF_TEST_OUTPUT) writeFileSync(process.env.BCM_PDF_TEST_OUTPUT,pdf);
});

test('validates each shell before activation and only promotes when all app clients are ready', async () => {
  const events = {};
  const removed = [];
  const scope = 'https://app.example.org/remote/';
  const name = 'bcm-remote:/remote/:1.0.10-experimental.2-__BUILD_ID__';
  let installed, update, claimed, fail;
  const floor = new Map();
  let safe = false;
  const client = (id, url, accepting) => ({id, url, postMessage: (message, [port]) => {
    assert.equal(message,'bcm-update-ready');
    port.postMessage(accepting());
  }});
  const first = client('first',scope,() => true);
  const second = client('second',scope+'index.html?launch=1#settings',() => safe);
  const viewer = client('viewer',scope+'bcm-streaming/stream.html',() => false);
  const self = {registration:{scope}, clients:{claim:async () => {claimed = true;},
    matchAll:async () => [first,second,viewer]},
    addEventListener:(event,handler) => {events[event] = handler;}, skipWaiting:async () => {update = true;}};
  const previous = 'bcm-remote:/remote/:1.0.10-experimental.1-1234567890abcdef';
  const superseded = 'bcm-remote:/remote/:1.0.8-abcdef1234567890';
  const entries = new Map([
    [previous,new Set(['index.html','scanner.js?b=1234567890abcdef','guide.txt',
      'vendor/jsQR-1.4.0.js?b=1234567890abcdef'].map(file => scope+file))],
  ]);
  const caches = {open:async key => ({
    addAll:async requests => {
      installed = requests;
      if (fail) throw Error('Asset integrity mismatch');
      entries.set(key,new Set(requests.map(request => request.url)));
    },
    keys:async () => [...(entries.get(key) || [])].map(url => ({url})),
    match:async url => key.startsWith('bcm-shell-version:') ? floor.get(url) :
      entries.get(key)?.has(url) ? {ok:true,url,cache:key} : undefined,
    put:async (url,result) => {if (key.startsWith('bcm-shell-version:')) floor.set(url,result);},
  }), keys:async () => ['other-site','bcm-remote:/remote/:old',superseded,...entries.keys()],
  delete:async key => {entries.delete(key); removed.push(key);}};
  const LocalRequest = class { constructor(url, options) {this.url = String(url); this.options = options;} };
  const Channel = class {
    constructor() {
      this.port1 = {close() {}};
      this.port2 = {postMessage: data => this.port1.onmessage({data})};
    }
  };
  const source = readFileSync(new URL('../public/sw.js',import.meta.url),'utf8').replace(
    '/* build integrity */ {}', JSON.stringify({'index.html':'sha256-index','scanner.js':'sha256-scanner',
      'guide.txt':'sha256-guide','vendor/jsQR-1.4.0.js':'sha256-qr'})).replaceAll('__REMOTE_VERSION__','1.0.10-experimental.2');
  const ResponseFixture = class {
    constructor(body) { this.body=body; }
    async text() { return this.body; }
  };
  const receipt = new Map();
  Function('self','caches','Request','URL','MessageChannel','Response','fetch',source)(
    self,caches,LocalRequest,URL,Channel,ResponseFixture,async()=>({ok:true,headers:receipt}));
  function wait(event, properties = {}) {
    let promise;
    events[event]({...properties,waitUntil:value => {promise = value;}});
    return promise;
  }
  let shown, opened;
  self.registration.showNotification = async (_,notice) => {shown=notice;};
  self.clients.openWindow = async url => {opened=url;};
  await wait('push',{data:{json:()=>({page:'file-transfer',body:'File ready',tag:'file'})}});
  assert.equal(shown.data,'file-transfer');
  await wait('notificationclick',{notification:{...shown,close(){}}});
  assert.equal(opened,scope+'#launch/file-transfer');
  await wait('notificationclick',{notification:{data:'https://other.example/',close(){}}});
  assert.equal(opened,scope+'#launch/file-transfer');
  const post=first.postMessage;
  let focused=false, route;
  first.focus=async()=>{focused=true;};
  first.postMessage=data=>{route=data.hash;};
  opened=null;
  await wait('notificationclick',{notification:{...shown,close(){}}});
  assert.equal(focused,true);
  assert.equal(route,'#launch/file-transfer');
  assert.equal(opened,null);
  first.postMessage=post;
  delete first.focus;
  fail = true;
  await assert.rejects(() => wait('install'), {message:'Asset integrity mismatch'});
  assert.equal(removed.pop(),name);
  fail = false;
  await wait('install');
  assert.ok(installed.some(asset => asset.url.endsWith('/index.html')));
  assert.ok(installed.some(asset => asset.url.endsWith('/scanner.js?b=__BUILD_ID__')));
  assert.ok(installed.some(asset => asset.url.endsWith('/guide.txt')));
  assert.ok(installed.some(asset => asset.url.endsWith('/vendor/jsQR-1.4.0.js?b=__BUILD_ID__')));
  assert.ok(installed.every(asset => asset.options.cache === 'reload' &&
    asset.options.credentials === 'omit' && asset.options.integrity));
  await wait('message',{source:first,data:'bcm-update-activate'});
  assert.equal(update,undefined);
  safe = true;
  await wait('message',{source:first,data:'bcm-update-activate'});
  assert.ok(update);
  await wait('activate');
  assert.ok(claimed);
  assert.equal(removed.join(','),superseded);
  assert.equal(await floor.get(scope+'.bcm-activated-shell').text(),'1.0.10');
  assert.equal(await floor.get(scope+'.bcm-activated-release').text(),'1.0.10-experimental.2');
  function response(mode, method, url) {
    let reply;
    events.fetch({request:{mode,method,url},respondWith:value => {reply = value;}});
    return reply;
  }
  assert.equal((await response('navigate','GET',scope+'?launch=1#settings')).cache,name);
  fail = true;
  entries.get(name).delete(scope+'scanner.js?b=__BUILD_ID__');
  assert.ok((await response('navigate','GET',scope)).body.includes('installed app files are unavailable'));
  floor.set(scope+'.bcm-activated-release',new ResponseFixture('1.0.10-experimental.10'));
  await assert.rejects(() => wait('install'), {message:'An older Remote release cannot replace the installed version.'});
  floor.set(scope+'.bcm-activated-shell',new ResponseFixture('100.0.0'));
  await assert.rejects(() => wait('install'), {message:'An older Remote release cannot replace the installed version.'});
  receipt.set('X-BCM-Switch-From','100.0.0');
  receipt.set('X-BCM-Switch-To','1.0.10-experimental.2');
  fail = false;
  await wait('install');
  floor.set(scope+'.bcm-activated-shell',new ResponseFixture('1.0.10'));
  await assert.rejects(() => wait('install'), {message:'An older Remote release cannot replace the installed version.'});
  assert.equal((await response('cors','GET',scope+'scanner.js?b=1234567890abcdef')).cache,previous);
  assert.equal(response('cors','GET',scope+'scanner.js?b=old'),undefined);
  assert.equal(response('cors','GET',scope+'bcm/v1/status'),undefined);
  assert.equal(response('cors','POST',scope+'bcm/v1/clipboard'),undefined);
});


test('creates fresh Remote storage for paired PCs and settings', async () => {
  const stores = [];
  const db = {createObjectStore(name, options) { stores.push([name, options]); }, close() {}};
  const openRequest = {result:db};
  const indexedDB = {open(name,version) {
    assert.equal(name,'bcm-remote');
    assert.equal(version,1);
    Promise.resolve().then(() => {
      openRequest.onupgradeneeded({oldVersion:0});
      openRequest.onsuccess();
    });
    return openRequest;
  }};
  const source = readFileSync(new URL('../public/storage.js',import.meta.url),'utf8').replace(/^export /gm,'');
  const connect = Function('indexedDB',source + '\nreturn connect;')(indexedDB);
  assert.equal(await connect(),db);
  assert.deepEqual(stores,[['pcs',{keyPath:'id'}],['settings',undefined]]);
});

test('keeps Quick Access ordering and hidden links independently from Favorites', () => {
  const favorites = [{id:'volume',label:''}];
  assert.deepEqual(quickAccess(['actions/launcher','category:launcher','launcher','app-launcher']),['launcher','app-launcher']);
  assert.deepEqual(quickAccess(['audio','obsolete','system','controllers']),['actions','shortcuts']);
  assert.deepEqual(quickAccess(['app-launcher','sleep-timer','devices-wake']),['app-launcher','sleep-timer','devices-wake']);
  assert.deepEqual(quickAccess(['steam-library','steam-control','steam-control']),['steam-library','steam-control']);
  assert.deepEqual(quickAccess([]),[]);
  const pins=['streaming','file-transfer-menu','file-transfer','start-streaming'];
  assert.deepEqual(quickAccess([...pins,...pins]),pins);
  assert.ok(!quickAccess().includes('start-streaming'));
  assert.deepEqual(backupPreferences({quickAccess:[],favorites}),{quickAccess:[],favorites});
});

test('preserves only valid dashboard metrics and reusable Quick Access actions', () => {
  const dashboardLayout={order:['status','game','media','favorites','quick'],hidden:['game'],metrics:['cpu','gpu'],split:'wide'};
  assert.deepEqual(backupPreferences({virtualDisplay:true}),{virtualDisplay:true});
  assert.deepEqual(backupPreferences({virtualDisplay:'true'}),{});
  assert.throws(()=>backupPreferences({virtualSocket:'private'}));
  assert.deepEqual(backupPreferences({dashboardLayout}),{dashboardLayout});
  assert.throws(()=>backupPreferences({dashboardLayout:{...dashboardLayout,metrics:['path']}}));
  const keys=['launcher','category:custom','audio-output','microphone','display-profile'];
  assert.ok(keys.every(key=>!quickAccess().includes(key)));
  assert.deepEqual(quickAccess([...keys,...keys,'run:/bin/false','run:custom-0123456789ab']),keys.filter(key=>key!=='microphone'));
  assert.deepEqual(quickAccess(['settings','microphone','actions']),['settings','audio-output','actions']);
});

test('searches actions by alias, category, description and permission', () => {
  const groups = [{id:'audio',title:'Playback',entries:[
    {id:'play',name:'Resume music',description:'Toggle media',shortCommand:'bcm playnow',runnable:true},
    {id:'custom',name:'Resume custom music',custom:true,shortCommand:'ResumeCustom',runnable:true},
    {id:'disabled',name:'Resume unused',installed:false,shortCommand:'Unused',runnable:true},
  ]}];
  assert.deepEqual(searchActions(groups,'',['control'],new Set(['play','custom'])).map(entry=>entry.action.id),['play']);
  assert.deepEqual(searchActions(groups,'playback playnow',['control']).map(entry=>entry.action.id),['play']);
  assert.deepEqual(searchActions(groups,'toggle',['control']).map(entry=>entry.action.id),['play']);
  assert.deepEqual(searchActions(groups,'resume',['control','custom']).map(entry=>entry.action.id),['play','custom']);
  assert.deepEqual(searchActions(groups,'playback',['configuration']),[]);
  groups[0].entries[1].shortCommand='';
  assert.deepEqual(searchActions(groups,'custom music',['control','custom']).map(entry=>entry.action.id),['custom']);
});

test('searches Clipboard aliases with Clipboard permission and omits actions without an alias', () => {
  const groups = [{id:'clipboard',title:'Clipboard',entries:[
    {id:'read',name:'Read PC Clipboard',shortCommand:'ClipRead',clipboard:'read',runnable:false},
    {id:'no-alias',name:'Send text',clipboard:'insert'},
  ]}];
  assert.deepEqual(searchActions(groups,'clipread',['clipboard']).map(item=>item.action.id),['read']);
  assert.deepEqual(searchActions(groups,'clipboard',['control']),[]);
  assert.deepEqual(searchActions(groups,'send',['clipboard']),[]);
});

test('Move View allows overscroll at Fit and zoom while keeping a reachable corner',()=>{
  const visible={left:20,top:60,width:360,height:300};
  for(const zoom of [1,2,4]){
    const move=(x,y)=>clampView({x,y},400,800,400,800,visible,zoom);
    const y=340-400-400*zoom;
    assert.deepEqual(move(75,y),{x:75,y});
    assert.deepEqual(move(-10000,-10000),{x:68-200-200*zoom,y:108-400-400*zoom});
    assert.deepEqual(move(10000,10000),{x:332-200+200*zoom,y:312-400+400*zoom});
  }
  // Letterboxing and very small visible strips use the actual picture.
  assert.deepEqual(clampView({x:0,y:-9999},400,800,1600,900,{...visible,height:30}),{x:0,y:-424.5});
  assert.deepEqual(clampView({x:9999,y:0},800,400,900,1600),{x:464.5,y:0});
});

test('checks decoded playback progress without sampling scene content',()=>{
  const video={readyState:2,videoWidth:1280,currentTime:0,ownerDocument:{createElement(){throw Error('Pixel sampling');}}};
  const probe={};
  assert.equal(playbackState(video,probe),'waiting');
  video.currentTime++;
  assert.equal(playbackState(video,probe),'playing');
  assert.equal(playbackState(video,probe),'waiting');
  video.currentTime++;
  assert.equal(playbackState(video,probe),'playing');
  video.paused=true;
  assert.equal(playbackState(video,probe),'waiting');
});

test('navigation additions become choices without rewriting pins or bypassing eligibility', () => {
  const saved = ['desktop','controllers','streaming','clipboard','steam','audio'];
  const selected = quickAccess(saved);
  assert.deepEqual(selected,['streaming','shortcuts','clipboard','actions']);
  assert.deepEqual(quickAccess(['system-volume','clipboard','system-volume']),['system-volume','clipboard']);
  assert.deepEqual(backupPreferences({quickAccess:['system-volume']}),{quickAccess:['system-volume']});
  const initial = quickAccess();
  assert.equal(initial.includes('system-volume'),false);
  destinations.example = {name:'Example'};
  try {
    assert.ok(quickChoices(id=>id!=='streaming').includes('example'));
    assert.ok(!quickChoices(id=>id!=='streaming').includes('streaming'));
    assert.ok(quickChoices(()=>true).includes('remote-input'));
    assert.ok(quickChoices(()=>true).includes('guide'));
    assert.deepEqual(quickAccess(),initial);
    assert.deepEqual(quickAccess(saved),selected);
    assert.deepEqual(quickAccess(['steam-library','steam-control','steam-control']),['steam-library','steam-control']);
  assert.deepEqual(quickAccess([]),[]);
  const pins=['streaming','file-transfer-menu','file-transfer','start-streaming'];
  assert.deepEqual(quickAccess([...pins,...pins]),pins);
  assert.ok(!quickAccess().includes('start-streaming'));
  } finally { delete destinations.example; }
  assert.deepEqual(quickAccess(['example','controllers']),['shortcuts']);
});

test('standard gamepad positions, analog ownership, Moonlight flags and teardown', () => {
  const buttons = Array.from({length:17},()=>({pressed:false,value:0}));
  const physical = {mapping:'standard',connected:true,buttons,axes:[1,-1,.5,-.5]};
  assert.equal(standardPad({...physical,mapping:''}),null);
  assert.equal(standardPad({...physical,connected:false}),null);
  const events=[];
  const input={connected:true,controlStream:{},sendControllerAdd:i=>events.push(['add',i]),
    sendController:(i,state)=>events.push(state),sendControllerRemove:i=>events.push(['remove',i])};
  const send=streamingSink({contentWindow:{app:{stream:{getInput:()=>input}}}});
  for (const [index,key] of ['a','b','x','y','lb','rb',null,null,'back','play','lsClk','rsClk','up','down','left','right','special'].entries()) {
    if (!key) continue;
    buttons[index].pressed=true;
    send(standardPad(physical),0);
    const flags=events.at(-1).buttonFlags;
    assert.deepEqual(Object.keys(flags).filter(k=>flags[k]),[key]);
    buttons[index].pressed=false;
  }
  buttons[0].pressed=true; buttons[6].value=.5; buttons[7].value=1;
  const pad=standardPad(physical);
  const touch={buttons:3,axes:[0,0,0,0],sticks:new Set([1]),triggers:[10,255]};
  const mixed=mergePads(pad,touch);
  assert.equal(mixed.buttons,3);
  assert.deepEqual(mixed.axes,[32767,-32767,0,0]);
  assert.deepEqual(mixed.triggers,[128,255]);
  touch.buttons=0;
  assert.equal(mergePads(pad,touch).buttons,1);
  send(mixed,0);
  assert.equal(events.at(-1).leftStickY,-1);
  assert.equal(events.at(-1).rightTrigger,1);
  send(null,0);
  assert.deepEqual(events[0],['add',0]);
  assert.equal(events.filter(x=>x[0]==='add').length,1);
  assert.equal(events.at(-2).buttonFlags.a,false);
  assert.deepEqual(events.at(-1),['remove',0]);
});

test('touch sticks start at neutral and preserve signed circular travel after resizing',()=>{
  assert.equal(stickDefaults.dead,4);
  for (const radius of [34,68,125]) {
    assert.deepEqual(stickAxes(0,0,radius),[0,0]);
    assert.deepEqual(stickAxes(radius*0.04,0,radius),[0,0]);
    const samples=[.05,.15,.3,.5,.75,1].map(f=>stickAxes(radius*f,0,radius)[0]);
    assert.ok(samples[0]>0 && samples[0]<.02);
    assert.ok(samples.every((v,i)=>!i || v>samples[i-1]));
    assert.ok(Math.abs(samples[5]-1)<1e-8);
    const [cx,cy]=stickAxes(radius*3,-radius*4,radius);
    assert.ok(Math.abs(Math.hypot(cx,cy)-1)<1e-8);
    const [x,y]=stickAxes(-radius,radius,radius);
    assert.ok(x<0 && y===-x && Math.abs(Math.hypot(x,y)-1)<1e-8);
    assert.ok(stickAxes(0,-radius,radius)[1]<-.999);
  }
});

test('landscape pad keeps both sticks outside the directional and face controls',()=>{
  for (const [w,h] of [[568,267],[834,335],[1180,765],[1366,960]]) {
    const b=padDefaults(w,h,true);
    assert.ok(b[17].x+b[17].w/2 < b[12].x-b[12].w/2);
    assert.ok(b[18].x-b[18].w/2 > b[1].x+b[1].w/2);
    assert.ok(b[8].x<b[16].x && b[16].x<b[9].x);
  }
});

test('quality uses packet deltas and sustained conditions rather than frame rate', () => {
  const state={};
  let row={id:'video',timestamp:0,packetsReceived:0,packetsLost:0};
  const next=(lost,rtt=.03)=>{
    const prior=row;
    row={...prior,timestamp:prior.timestamp+2500,packetsReceived:prior.packetsReceived+100,
      packetsLost:prior.packetsLost+lost,framesPerSecond:0};
    return connectionQuality(state,prior,row,rtt);
  };
  assert.deepEqual([next(10),next(0),next(10),next(8),next(0),next(0),next(0)],
    [false,false,false,true,true,true,false]);
  assert.equal(next(0,.41),false);
  assert.equal(next(0,.41),true);
});

test('video loss tolerates recovery and a static connected picture', () => {
  const state={}, video={ended:false}, peer={connectionState:'disconnected'};
  const ended=now=>videoEnded(state,peer,video,now);
  assert.equal(ended(0),false);
  assert.equal(ended(19000),false);
  peer.connectionState='connected';
  assert.equal(ended(60000),false);
  peer.connectionState='failed';
  assert.equal(ended(61000),false);
  assert.equal(ended(82000),true);
  peer.connectionState='connected';
  assert.equal(ended(83000),false);
  video.srcObject={getVideoTracks:()=>[{readyState:'ended'}]};
  assert.equal(ended(84000),false);
  assert.equal(ended(89000),true);
});

test('calibration uses rendered geometry, radial response and early saturation', () => {
  const direct={curve:'linear',dead:10,sensitivity:100};
  assert.deepEqual(stickAxes(10,0,100,direct),[0,0]);
  assert.ok(Math.abs(stickAxes(55,0,100,direct)[0]-.5)<1e-8);
  for (const curve of ['linear','progressive']) {
    for (const sensitivity of [50,100,175]) {
      const settings={...direct,sensitivity,curve};
      const values=Array.from({length:101},(_,x)=>stickAxes(x,0,100,settings)[0]);
      assert.ok(values.every((v,i)=>!i || v>=values[i-1]-1e-10));
      assert.equal(values[100],1);
      if(sensitivity===175)assert.ok(Math.abs(values[70]-1)<1e-10);
      else assert.ok(values[70]<1);
      for(const [width,height] of [[48,48],[80,80],[152,152],[120,90]]){
        const box=stickGeometry({left:35,top:21,width,height});
        assert.deepEqual(stickOutput(box.x,box.y,box,settings),[0,0]);
        assert.deepEqual(stickOutput(box.x+box.rx,box.y,box,settings),[32767,0]);
        assert.deepEqual(stickOutput(box.x,box.y-box.ry,box,settings),[0,-32767]);
        const [x,y]=stickOutput(box.x+box.rx/Math.sqrt(2),box.y-box.ry/Math.sqrt(2),box,settings);
        assert.equal(x,-y);assert.ok(Math.abs(Math.hypot(x,y)-32767)<2);
      }
    }
  }
  assert.ok(stickAxes(55,0,100,{...direct,curve:'progressive'})[0]<stickAxes(55,0,100,direct)[0]);
  assert.deepEqual(quickAccess(['category:audio','virtual-pad','category:audio']),['category:audio','virtual-pad']);
  assert.ok(!quickAccess().includes('virtual-pad'));
});

test('validates floating control preferences and preserves independent orientations',()=>{
  const normalized=streamingPreferences({quick:['move','move','bad'],bar:['ctrl','ctrl','disconnect'],size:12,opacity:110,
    positions:{portrait:{collapsed:{x:.8,y:.7}},landscape:{bar:{x:1.3,y:-1}}}});
  assert.deepEqual(normalized.quick,['move','bar','settings','disconnect']);
  assert.deepEqual(normalized.bar,['ctrl','disconnect']);
  assert.equal(normalized.size,44);
  assert.equal(normalized.opacity,100);
  assert.deepEqual(normalized.positions.portrait.collapsed,{x:.8,y:.7});
  assert.deepEqual(normalized.positions.landscape.bar,{x:1,y:0});
  for(const id of ['gamepad','app-launcher','steam-control','favorite-actions','audio-output']){
    const saved=streamingPreferences({hold:id,quick:[id],bar:['ctrl',id]});
    assert.equal(saved.hold,id);
    assert.deepEqual(saved.bar,['ctrl',id]);
    assert.equal(saved.quick[0],id);
    assert.deepEqual(streamingPreferences(saved),saved);
  }
  assert.deepEqual(streamingPreferences().quick,defaultQuick);
  assert.deepEqual(streamingPreferences().bar,defaultBar);
  assert.equal(streamingPreferences().orientation,'auto');
  assert.equal(streamingPreferences({orientation:'vertical'}).orientation,'vertical');
  assert.equal(nearestBarEdge({x:.5,y:0},390,844),'top');
  assert.equal(nearestBarEdge({x:1,y:.5},844,390),'right');
  assert.deepEqual(streamingPreferences({quick:['ctrl','copy-device','paste-device','reset-view'],bar:['copy','copy-device','paste-pc','paste-device']}).bar,['copy','paste']);
  assert.deepEqual(streamingPreferences({quick:['ctrl','copy-device','paste-device','reset-view']}).quick,['copy','paste','bar','settings','disconnect']);
  assert.equal(streamingPreferences({defaultInterface:'bar'}).defaultInterface,'bar');
  assert.deepEqual(streamingPreferences({bar:['esc','group:functions','group:navigation','group:clipboard','group:shortcuts','group:invalid','group:functions']}).bar,
    ['esc','group:functions','group:navigation','group:clipboard','group:shortcuts']);
  assert.ok(!streamingPreferences({quick:['group:functions','move']}).quick.includes('group:functions'));
  assert.equal(barGroups['group:functions'].items.length,12);
  assert.ok(['up','down','left','right','home','end','pageup','pagedown'].every(k=>barGroups['group:navigation'].items.includes(k)));
  assert.ok(['copy','copy-device','paste-pc','paste-device'].every(k=>barGroups['group:clipboard'].items.includes(k)));
  assert.ok(['cut','undo','alt-tab'].every(k=>barGroups['group:shortcuts'].items.includes(k)));
  assert.equal(barGroups['group:keyboard'].short,'Keys');
  assert.equal(barGroups['group:shortcuts'].icon,'command');
  assert.equal(barGroups['group:view'].icon,'view-controls');
  assert.equal(barGroups['group:input'].icon,'pointer');

});


test('Direct Pointer defaults, saved modes and CSS pixel offset',()=>{
  assert.equal(streamingPreferences().touchMode,'mouseRelative');
  assert.equal(streamingPreferences({}).touchMode,'mouseRelative');
  for(const touchMode of ['touch','mouseRelative','localCursor','pointAndDrag','directPointer'])
    assert.equal(streamingPreferences({touchMode}).touchMode,touchMode);
  assert.equal(streamingPreferences().pointerOffset,24);
  assert.equal(streamingPreferences({pointerOffset:0}).pointerOffset,0);
  assert.equal(streamingPreferences({pointerOffset:61}).pointerOffset,60);
  for(const rect of [{left:0,top:25,right:380,bottom:750,width:380,height:725},
    {left:-200,top:-200,right:540,bottom:900,width:740,height:1100}]){
    const viewportHeight=780,top=Math.max(0,rect.top),bottom=Math.min(viewportHeight,rect.bottom);
    const point=y=>({clientX:180,clientY:y});
    assert.deepEqual(directPointerPosition(point(350),rect,24,viewportHeight),[180,326]);
    assert.deepEqual(directPointerPosition(point(350),rect,0,viewportHeight),[180,350]);
    assert.deepEqual(directPointerPosition(point(top),rect,24,viewportHeight),[180,top]);
    assert.deepEqual(directPointerPosition(point(bottom),rect,24,viewportHeight),[180,bottom]);
    let previous=top;
    for(let y=top;y<=bottom;y++){
      const mapped=directPointerPosition(point(y),rect,60,viewportHeight)[1];
      assert.ok(mapped>=previous&&mapped<=y);
      previous=mapped;
    }
  }
});

test('Direct Pointer gestures click, drag, scroll and cancel without stuck buttons',()=>{
  const events=[];
  const gesture=directPointerGesture({
    move:p=>{events.push(['move',p.clientX,p.clientY]);return true;},
    button:(down,code)=>events.push([down?'down':'up',code]),
    scroll:(x,y)=>events.push(['scroll',x,y]),resetScroll:()=>{}
  });
  const point=(identifier,clientX,clientY=100)=>({identifier,clientX,clientY});
  const a=point(1,100),b=point(2,120);
  const event=(type,time,changedTouches,touches=changedTouches)=>gesture.handle(type,{touches,changedTouches},time);
  const buttons=()=>events.filter(e=>['down','up'].includes(e[0]));
  const tap=(time)=>{event('touchstart',time,[a]);event('touchend',time+60,[a],[]);};
  event('touchstart',0,[a]);
  assert.deepEqual(events,[['move',100,100]]);
  event('touchmove',50,[point(1,150)]);
  event('touchend',100,[point(1,150)],[]);
  assert.deepEqual(buttons(),[]);
  events.length=0;
  tap(200);tap(350);
  assert.deepEqual(buttons(),[['down',0],['up',0],['down',0],['up',0]]);
  events.length=0;
  event('touchstart',500,[a]);event('touchmove',900,[point(1,150)]);
  assert.deepEqual(events,[['move',100,100],['down',0],['move',150,100]]);
  event('touchend',950,[point(1,150)],[]);
  assert.deepEqual(buttons(),[['down',0],['up',0]]);
  events.length=0;
  event('touchstart',1000,[a,b]);event('touchend',1060,[a],[b]);event('touchend',1100,[b],[]);
  assert.deepEqual(buttons(),[['down',2],['up',2]]);
  events.length=0;
  event('touchstart',1200,[a]);event('touchstart',1250,[b],[a,b]);
  const next=[point(1,100,130),point(2,120,130)];
  event('touchmove',1300,next);event('touchend',1350,next,[]);
  assert.ok(events.some(e=>e[0]==='scroll'&&e[2]===30));
  assert.deepEqual(buttons(),[]);
  events.length=0;
  event('touchstart',1400,[a]);event('touchmove',1800,[point(1,155)]);
  gesture.cancel();
  event('touchend',1850,[point(1,155)],[]);
  assert.deepEqual(buttons(),[['down',0],['up',0]]);
  events.length=0;
  event('touchstart',1900,[a]);event('touchmove',1950,[point(1,110)]);
  event('touchmove',2400,[point(1,150)]);event('touchend',2450,[point(1,150)],[]);
  assert.deepEqual(buttons(),[['down',0],['up',0]]);
  events.length=0;
  event('touchstart',2500,[a]);event('touchend',2900,[a],[]);
  assert.deepEqual(buttons(),[]);
});

test('Intentional physical Guide+A emits ordered button edges exactly once',()=>{
  const neutral={buttons:0,axes:[0,0,0,0],triggers:[0,0]};
  const chord={...neutral,buttons:65537};
  assert.deepEqual(orderedPadStates(neutral,chord).map(report=>report.buttons),[65536,65537]);
  assert.deepEqual(orderedPadStates(chord,neutral).map(report=>report.buttons),[65536,0]);
  assert.deepEqual(orderedPadStates(neutral,{...neutral,buttons:65536}).map(report=>report.buttons),[65536]);
});

test('Analog stick non-linear response, desktop precision and strict radius clamping',()=>{
  const zeroDead5=stickAxes(5,0,100,{...stickDefaults,dead:0,mode:'game'})[0];
  const zeroDead10=stickAxes(10,0,100,{...stickDefaults,dead:0,mode:'game'})[0];
  assert.ok(zeroDead5>0 && zeroDead10>zeroDead5 && zeroDead10<0.12);
  const gameMid=stickAxes(50,0,100,{...stickDefaults,mode:'game'})[0];
  const desktopMid=stickAxes(50,0,100,{...stickDefaults,mode:'desktop'})[0];
  const linearMid=stickAxes(50,0,100,{...stickDefaults,curve:'linear',mode:'game'})[0];
  assert.ok(desktopMid>0 && desktopMid<gameMid && gameMid<linearMid);
  assert.ok(gameMid>0.35);
  const justPast=stickAxes(4.1,0,100,{...stickDefaults,mode:'game'})[0];
  assert.ok(justPast>0 && justPast<0.01);
  assert.ok(Math.abs(stickAxes(100,0,100,{...stickDefaults,mode:'desktop'})[0]-1)<1e-8);
  assert.ok(Math.abs(stickAxes(100,0,100,{...stickDefaults,mode:'game'})[0]-1)<1e-8);
  const geom=stickGeometry({left:10,top:20,width:100,height:100});
  assert.deepEqual(stickOutput(geom.x+geom.rx*2.5,geom.y,geom,{...stickDefaults,mode:'game'}),[32767,0]);
  assert.deepEqual(stickOutput(geom.x+geom.rx*2.5,geom.y,geom,{...stickDefaults,mode:'desktop'}),[32767,0]);
  const [dx,dy]=stickOutput(geom.x+geom.rx*3,geom.y-geom.ry*3,geom,stickDefaults);
  assert.ok(Math.hypot(dx,dy)<=32767+1);
});

test('CompanionDisplayLayout guards invalid geometry, missing viewBox, circular mirrors and empty outputs', () => {
  const {geometry, render} = globalThis.CompanionDisplayLayout;
  const badScale = geometry('DP-1', {mode:'2560x1440@144', scale:0, position:'-100,20'}, {scale:-2, logicalSize:[0, -5]});
  assert.equal(badScale.x, -100);
  assert.equal(badScale.y, 20);
  assert.equal(badScale.w, 2560);
  assert.equal(badScale.h, 1440);
  const fallbackDims = geometry('HDMI-A-1', {mode:'invalid', scale:NaN, orientation:'left', position:'oops'}, {});
  assert.equal(fallbackDims.x, 0);
  assert.equal(fallbackDims.y, 0);
  assert.equal(fallbackDims.w, 1080);
  assert.equal(fallbackDims.h, 1920);
  const fourK = geometry('HDMI-A-2', {mode:'3840x2160@60', scale:2, position:'2560,0'}, {});
  assert.equal(fourK.w, 1920);
  assert.equal(fourK.h, 1080);

  const prevDoc = globalThis.document;
  const makeNode = (tag) => {
    const attrs = new Map();
    const children = [];
    return {
      tagName: tag,
      children,
      dataset: {},
      textContent: '',
      viewBox: {baseVal: {width: 0, height: 0}},
      setAttribute(k, v) { attrs.set(k, String(v)); },
      getAttribute(k) { return attrs.get(k) ?? null; },
      replaceChildren(...items) { children.length = 0; children.push(...items); },
      append(...items) { children.push(...items); },
    };
  };
  globalThis.document = {
    createElementNS: (_, tag) => makeNode(tag),
    createElement: (tag) => makeNode(tag),
  };
  try {
    const svg = makeNode('svg');
    const desc = makeNode('div');
    const emptyRes = render(svg, desc, {}, null, () => {}, () => false);
    assert.equal(emptyRes.ok, false);
    assert.equal(emptyRes.reason, 'empty');
    assert.match(desc.textContent, /Enable a display/);

    const cycleRes = render(svg, desc, {
      'DP-1': {enabled:true, mode:'2560x1440@144', mirror:'HDMI-A-1', position:'0,0'},
      'HDMI-A-1': {enabled:true, mode:'3840x2160@60', mirror:'DP-1', position:'2560,0'},
    }, [], () => {}, () => false);
    assert.equal(cycleRes.ok, true);
    assert.equal(cycleRes.active, 2);
    assert.equal(svg.getAttribute('viewBox'), '0 0 740 320');
    assert.equal(svg.children.length, 2);
  } finally {
    if (prevDoc === undefined) delete globalThis.document;
    else globalThis.document = prevDoc;
  }
});

test('request posts streaming-layout to Remote API v1 route with JSON body', async () => {
  const calls = [];
  const fetcher = async (url, opts) => {
    calls.push({url, opts});
    return {
      ok: true,
      status: 200,
      async json() { return {ok: true, realign: false, streamingProfile: ''}; },
    };
  };
  const pc = {endpoint: 'https://pc.example.test:8765', device: 'dev1', token: 'tok1'};
  const payload = {lease: 'lease1', inputId: 'inp1', physicalMode: 'custom', temporary: true};
  const res = await request(pc, 'streaming-layout', payload, fetcher);
  assert.equal(res.ok, true);
  assert.equal(res.realign, false);
  assert.equal(calls.length, 1);
  assert.equal(calls[0].url, 'https://pc.example.test:8765/bcm/v1/streaming-layout');
  assert.equal(calls[0].opts.method, 'POST');
  assert.equal(calls[0].opts.headers['X-BCM-Remote'], '1');
  assert.equal(calls[0].opts.headers['Content-Type'], 'application/json');
  assert.deepEqual(JSON.parse(calls[0].opts.body), payload);
});

test('video deltas separate receive, decode, buffer and unavailable counters',()=>{
  const base={id:'v',ssrc:2,timestamp:1000,bytesReceived:100,framesDecoded:1,framesReceived:4,
    totalDecodeTime:1,jitterBufferDelay:5,jitterBufferEmittedCount:2,packetsReceived:40,packetsLost:0};
  const row={...base,timestamp:3000,bytesReceived:3000100,framesDecoded:121,framesReceived:126,
    totalDecodeTime:1.24,jitterBufferDelay:6,jitterBufferEmittedCount:102,packetsReceived:240};
  const d=videoDiagnostics(base,row);
  assert.deepEqual([d.received,d.decoded,d.buffer,Math.round(d.decode),d.bitrate,d.loss],[61,60,10,2,12,0]);
  for(const previous of [undefined, {...base,ssrc:3},row,{...row,timestamp:4000}]){
    const unknown=videoDiagnostics(previous,row);
    assert.ok(!Number.isFinite(unknown.bitrate)&&!Number.isFinite(unknown.buffer)&&!Number.isFinite(unknown.rendered));
  }
  const still=videoDiagnostics(base,{...base,timestamp:2000});
  assert.equal(still.received,0);
  assert.ok(!Number.isFinite(still.decode)&&!Number.isFinite(still.buffer)&&!Number.isFinite(still.loss));
});

test('same FPS can hide irregular presentation despite steady media timestamps',()=>{
  let next,handle=0,cancelled;
  const video={requestVideoFrameCallback:fn=>{next=fn;return ++handle;},cancelVideoFrameCallback:id=>{cancelled=id;}};
  const meter=presentationMeter(video);
  function frame(n,late=0){
    next(0,{expectedDisplayTime:n*1000/60+late,mediaTime:n/60,presentedFrames:n});
  }
  frame(0);meter.sample(0);
  for(let n=1;n<=60;n++)frame(n);
  const smooth=meter.sample(1000);
  for(let n=61;n<=120;n++)frame(n,n%2?10:0);
  const uneven=meter.sample(2000);
  assert.equal(smooth.presented,60);
  assert.equal(uneven.presented,60);
  assert.ok(smooth.p95<17&&uneven.p95>26&&uneven.mediaP95<17&&Math.abs(uneven.mean-smooth.mean)<.001);
  frame(123);
  const gap=meter.sample(2050);
  assert.equal(gap.missed,2);
  assert.ok(!Number.isFinite(gap.p95));
  meter.stop();
  frame(124);
  assert.equal(handle,cancelled);
  const unsupported=presentationMeter({}).sample(0);
  assert.ok(!Number.isFinite(unsupported.presented)&&!Number.isFinite(unsupported.mean));
});

test('120 FPS presentation has no software cap and missing timestamps stay unknown',()=>{
  let next;
  const meter=presentationMeter({requestVideoFrameCallback:fn=>{next=fn;return 1;}});
  for(let i=0;i<=300;i++){
    next(i,{presentedFrames:i,expectedDisplayTime:i*1000/120,mediaTime:i/120});
    if(!i)meter.sample(0);
  }
  const result=meter.sample(2500);
  assert.equal(result.presented,120);
  assert.ok(result.p95>8.3&&result.p95<8.4);
  for(let i=301;i<=303;i++)next(i,{presentedFrames:i,expectedDisplayTime:null,mediaTime:null});
  const unknown=meter.sample(2525);
  assert.ok(!Number.isFinite(unknown.p95)&&!Number.isFinite(unknown.mediaP95));
  meter.stop();
});

test('paired requests share actionable errors and hide private diagnostics',async()=>{
  for(const route of ['automation','pc-status','action','select-microphone']){
    for(const [payload,message] of [
      [{error:'Stop Remote Streaming first.'},'Stop Remote Streaming first.'],
      [{message:'Choose an available action.'},'Choose an available action.'],
      [{error:'Bearer abc /home/private'},'Check the action, session and configuration in Manager.']]){
      await assert.rejects(()=>request({endpoint:'https://pc.example.org'},route,{},async()=>({
        ok:false,status:422,json:async()=>payload
      })),{status:422,message});
    }
  }
});
