"""Render the shared Manager page in WebKit with isolated API responses."""
from io import BytesIO
import json
import runpy
import os
from pathlib import Path
import re
import secrets
import selectors
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Thread
from unittest.mock import patch
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT),str(ROOT/'remote/tests')]
import ui_build
from webkit_smoke import wait_for, GLib, Gtk, WebKit


PACKAGE_REGISTRY = runpy.run_path(str(Path(__file__).resolve().parents[1]/'sources/components.py'))['PACKAGE_REGISTRY']
PACKAGE_FIXTURE = {key:dict(**{name: info[name] for name in ('label','group','description')},
                            required=key=='system-features',installed=key!='decky',
                            health='healthy' if key!='decky' else 'not-installed')
                   for key,info in PACKAGE_REGISTRY.items()}

FIXTURE = """
<script>
window.__pageErrors = [];
window.addEventListener('error', event => { window.__pageErrors.push(String(event.message || event.error || 'error')); });
window.addEventListener('unhandledrejection', event => { window.__pageErrors.push(String(event.reason?.message || event.reason || 'rejection')); });
const requests = [];
let fixtureCursor = 1, fixtureKeys = ['*'], fixtureResolve;
let pairedExtra = [];
let preferences = {theme:'system',startMaximized:true};
let serviceActive = true;
let clipboardActive = true;
let fixtureModules = {'bcm-remote':true,audio:true,clipboard:true,displays:true,keyboard:true,ssh:true};
let fixtureControllers = true;
let fixtureTransfer = true;
let fixtureApplication = true;
let fixturePackages = __PACKAGE_FIXTURE__;
let fixtureDeckyLoader = true;
let fixtureDownAlias = '';
let retainSeconds = 604800;
let activity = [];
const droppedUploads = [];
const screenDisplays = [
 {name:'DP-1',monitorKey:'1111111111111111111111111111111111111111111111111111111111111111',currentMode:'1920x1080@60',enabled:true,scale:1,orientation:'normal',position:'0,0',hdr:false,primary:true,
  modes:[{value:'1920x1080@60',label:'1920×1080 @ 60 Hz',resolution:'1920x1080',refresh:60,preferred:true,current:true},
         {value:'2560x1440@75',label:'2560×1440 @ 75 Hz',resolution:'2560x1440',refresh:75,preferred:false,current:false}]},
 {name:'HDMI-A-1',monitorKey:'2222222222222222222222222222222222222222222222222222222222222222',currentMode:'1920x1080@60',enabled:true,scale:1,orientation:'normal',position:'1920,0',hdr:false,primary:false,
  modes:[{value:'1920x1080@60',label:'1920×1080 @ 60 Hz',resolution:'1920x1080',refresh:60,preferred:true,current:true}]},
 {name:'DP-3',monitorKey:'3333333333333333333333333333333333333333333333333333333333333333',currentMode:'1280x720@60',enabled:false,scale:1,orientation:'normal',position:'0,0',hdr:false,primary:false,
  modes:[{value:'1280x720@60',label:'1280×720 @ 60 Hz',resolution:'1280x720',refresh:60,preferred:true,current:true}]},
];
const initialScreenDoc = {profiles:{
 desktop:{description:'Fixture desktop',outputs:{
  'DP-1':{enabled:true,mode:'1920x1080@60',scale:1,orientation:'normal',position:'0,0',hdr:false,primary:true},
  'HDMI-A-1':{enabled:true,mode:'1920x1080@60',scale:1.5,orientation:'left',position:'1920,0',hdr:false,primary:false},
  'DP-2':{enabled:false},
 },audio:{mode:'auto',move_streams:true,target:{sink_name:'alsa_output.fixture',label:'Fixture display audio'}}},
}};
let liveScreenDoc = JSON.parse(JSON.stringify(initialScreenDoc));
const waitingFiles = Array.from({length:5},(_,i)=>({id:String(i),name:'Waiting '+i,size:0,
 bytes:0,direction:'sent',state:'ready',device:'recipient',created:1700000000}));
window.pushLocalChange = keys => {
  fixtureCursor++;
  fixtureKeys = keys;
  if(fixtureResolve)fixtureResolve(Response.json({cursor:String(fixtureCursor),keys:fixtureKeys}));
  fixtureResolve = null;
};
function pairedDevices(){
 return [{id:'http-phone',name:'Paired phone',realm:'http',
   scopes:['configuration',...(streamingAccess?['streaming']:[]),...(fileAccess?['file-transfer']:[])]},...pairedExtra];
}
const wakeRequests = [];
let cleanupRequest;
let wakeGameMode = true;
let scanMs = null;
let wakeEnabled = true;
let wakeGameModeResult = 'confirmed';
let wakeRemoved = false;
let wakeAlias = '';
let wakeTest = null;
let usbAudio = false;
let btAudio = false;
let extraWakeDevices = [];
const audioRequests = [];
let controllerOverrides = {};
const controllerDefaults = {'usb-fixture':'Controller','bt-fixture':'Controller',
  'generic-fixture':'Generic Device','unknown-fixture':'Unclassified'};
const controllerClass = id => controllerOverrides[id] || controllerDefaults[id];
let fixtureSleepTimer = {active:false,deadline:null,minutes:null};
let certificateSupportState='ready',fixtureHttpsDraft={};
const fixtureSleepRequests = [];
let fixtureHotkeys = {version:2,bindings:[
  {id:'shortcut-volume',name:'Volume up',key:'F10',modifiers:['CTRL','ALT'],action:'target:builtin:VolumeUp',enabled:true},
  {id:'shortcut-mute',name:'Mute speakers',key:'F9',modifiers:['CTRL','SHIFT'],action:'target:builtin:VolumeUp',enabled:false},
]};
const fixtureHotkeySaves = [];
const fixtureControllerBindings = {
  steam:[{sync_id:'steam-volume',name:'Volume up',buttons:['QAM','A'],action:'target:builtin:VolumeUp',hold_ms:1800,cooldown_ms:1500,enabled:true}],
  dualsense:[{sync_id:'dual-volume',name:'Volume up',buttons:['MOD','A'],action:'target:builtin:VolumeUp',hold_ms:1800,cooldown_ms:1500,enabled:true}],
  dualshock4:[{sync_id:'ds4-volume',name:'Volume up',buttons:['MOD','A'],action:'target:builtin:VolumeUp',hold_ms:1800,cooldown_ms:1500,enabled:true}],
  xbox:[{sync_id:'xbox-volume',name:'Volume up',buttons:['MOD','A'],action:'target:builtin:VolumeUp',hold_ms:1800,cooldown_ms:1500,enabled:true}],
};
const fixtureControllerSaves = [];
const fixturePreferenceRequests = [];
let fixtureCustomActions = {
  'user-volume-toggle':{script:'volume-control.sh',args:['toggle'],category:'audio'},
  'user-volume-on':{script:'volume-control.sh',args:['on'],category:'audio'},
};
const fixtureCustomRequests = [];
let fixtureActionFavorites = {};
const fixtureActionRequests = [];
const fixturePdfRequests = [];
let fixtureBugReportPayload = null;
let fixtureReferenceRequests = 0;
const fixtureAliasCommands = [
  {id:'audio',title:'Audio actions',entries:[
    {id:'audio-volume-up',name:'Volume up command',command:'~/.local/share/bazzite-companion-manager/bin/audio-control volume-up',
     description:'Raise default output volume by 5%.',component:'audio',input:'',risk:''}]},
  {id:'displays',title:'Display profiles and HDR',entries:[
    {id:'displays-list',name:'List saved layouts',command:'~/.local/share/bazzite-companion-manager/bin/display-profiles list',
     description:'Show all saved layout names.',component:'displays',input:'',risk:''}]},
  {id:'system',title:'System actions',entries:[
    {id:'system-bluetooth-on',name:'Bluetooth on',command:'~/.local/share/bazzite-companion-manager/bin/system-control bluetooth on',
     description:'Enable Bluetooth.',component:'system',input:'',risk:''}]},
];
const fixtureActionCatalog = {
  groups:[
    {id:'audio',title:'Audio actions',entries:[
      {id:'audio-111111111111',name:'Volume up',command:'~/.local/share/bazzite-companion-manager/bin/audio-control volume-up',
       description:'Raise default output volume by 5%.',component:'audio',input:'',risk:'',
       requiresText:false,highRisk:false,confirmPhrase:''}]},
    {id:'power',title:'Power management',entries:[
      {id:'power-222222222222',name:'Reboot PC',command:'~/.local/share/bazzite-companion-manager/bin/power-ssh reboot',
       description:'Restart the computer.',component:'power',input:'',risk:'Reboots immediately',
       requiresText:false,highRisk:true,confirmPhrase:'EXECUTE'}]},
  ],
};
const fixtureReference = {
  title:'Bazzite Companion — Current Configuration',generated:'2026-01-01 12:00',
  sections:[
    {id:'keyboard',title:'Keyboard',entries:[
      {buttons:'Ctrl + Alt + F10',tokens:[],action:'Volume up',hold:'—'},
      {buttons:'Ctrl + Shift + F9',tokens:[],action:'Volume up',hold:'—'}]},
    {id:'steam',title:'Steam Controller',entries:[
      {buttons:'QAM + A',tokens:['QAM','A'],action:'Volume up',hold:'1.80s'}]},
    {id:'dualsense',title:'DualSense',entries:[
      {buttons:'MOD + A',tokens:['MOD','A'],action:'Volume up',hold:'1.80s'}]},
    {id:'dualshock4',title:'DualShock 4',entries:[
      {buttons:'MOD + A',tokens:['MOD','A'],action:'Volume up',hold:'1.80s'}]},
    {id:'xbox',title:'Xbox',entries:[
      {buttons:'MOD + A',tokens:['MOD','A'],action:'Volume up',hold:'1.80s'}]},
    {id:'ssh',title:'SSH Commands',entries:[
      {buttons:'VolumeUp',tokens:[],action:'Audio actions · Volume up',hold:'',group:'Audio actions',
       description:'Raise default output volume by 5%.',input:'',risk:'',
       fallback:'~/.local/share/bazzite-companion-manager/bin/audio-control volume-up'},
      {buttons:'DisplayStatus',tokens:[],action:'Display profiles and HDR · Display status',hold:'',group:'Display profiles and HDR',
       description:'Read the current KDE output status.',input:'',risk:'',
       fallback:'~/.local/share/bazzite-companion-manager/bin/display-profiles status'}]},
  ],
};
const fixtureBatteries = {
  'usb-fixture':{name:'Fixture wireless controller',capacity:72,status:'Discharging',model:''},
  'generic-fixture':{name:'Fixture keyboard',capacity:80,status:'Discharging',model:''},
};
let delayInvitation = false;
let failHostnamePreview = false;
let certificateRunning = false;
let certificateRequested = false;
const remoteStates = {
  http:{enabled:true,configured:true,state:'Active',interface:'fixture',address:'http://192.168.10.2:8765/'},
  https:{enabled:true,configured:true,state:'Active',address:'https://fixture.duckdns.org:8766/'},
  tailscale:{enabled:false,configured:false,state:'Not Configured'},
};
let streamingConfigured = false;
let streamingManaged = true;
let streamingSettings = {encoder:'auto',adapter_name:'auto',capture:'auto',hevc_mode:0,av1_mode:0,
 qp:28,min_threads:2,fec_percentage:20,lan_encryption_mode:0,sw_preset:'superfast',sw_tune:'zerolatency',
 nvenc_preset:1,nvenc_twopass:'quarter_res',nvenc_spatial_aq:false,nvenc_vbv_increase:0,nvenc_h264_cavlc:false,
 vaapi_quality:'auto',vaapi_rc:'auto',vaapi_blbrc:false,vaapi_strict_rc_buffer:false,vk_tune:'ll',vk_rc_mode:'cbr'};
const fixtureStreamingDefaults = JSON.parse(JSON.stringify(streamingSettings));
let streamingSavedWarnings = [];
const streamingHardware = {
 gpus:[{path:'/dev/dri/renderD128',vendor:'AMD',name:'AMD Radeon RX 580 Series',driver:'amdgpu',
  bootVga:true,active:true,encoders:['vaapi'],probed:true,
  codecs:{h264:true,hevc:true,hevc10:false,av1:false,av1_10:false}}],
 encoders:{auto:true,software:true,nvenc:false,vaapi:true,vulkan:false},
 codecs:{h264:true,hevc:true,hevc10:false,av1:false,av1_10:false},
 recommendedEncoder:'vaapi',hdr:{available:false,note:'HDR depends on the client, codec and session.'},
 captureMethods:[{id:'auto',label:'Automatic',available:true,note:''},
  {id:'kms',label:'KMS (DRM)',available:true,note:''},
  {id:'kwin',label:'KWin ScreenCast',available:true,note:''},
  {id:'x11',label:'X11',available:false,note:'X11 capture requires an X11 desktop session.'},
  {id:'wlr',label:'wlroots',available:false,note:'wlroots capture requires a wlroots Wayland compositor.'},
  {id:'portal',label:'XDG Portal',available:true,note:''},
  {id:'nvfbc',label:'NvFBC',available:false,note:'NvFBC capture requires an NVIDIA GPU with NvFBC support.'}],
 session:'wayland'};
function fixtureStreamingWarnings(){
 const warnings=[];
 if(streamingSettings.encoder==='nvenc' && !streamingHardware.encoders.nvenc)
  warnings.push('NVIDIA NVENC was selected, but no usable NVIDIA NVENC encoder was detected on this PC. Choose Automatic or Software (CPU).');
 if(streamingSettings.av1_mode>=2 && !streamingHardware.codecs.av1)
  warnings.push('AV1 was selected, but no AV1 encoder was detected for the chosen encoder. Sunshine will fall back to H.264 or HEVC.');
 if(streamingSettings.capture==='x11' && !streamingHardware.captureMethods.find(method=>method.id==='x11').available)
  warnings.push('X11 capture requires an X11 desktop session.');
 if(streamingSettings.nvenc_preset!==1 && streamingSettings.encoder!=='nvenc')
  warnings.push('NVENC tuning applies only when NVIDIA NVENC is used on this PC.');
 return warnings;
}
function fixtureStreaming(){
 const recommended=streamingHardware.recommendedEncoder;
 const effective=streamingSettings.encoder==='auto'?recommended:streamingSettings.encoder;
 const warnings=streamingSavedWarnings.length?streamingSavedWarnings:fixtureStreamingWarnings();
 return {installed:true,managed:streamingManaged,configured:streamingConfigured,
  available:streamingConfigured,session:'wayland',sunshinePort:47989,encoder:streamingSettings.encoder,
  effectiveEncoder:effective,recommendedEncoder:recommended,encoderHint:'',
  settings:{...streamingSettings},hardware:streamingHardware,warnings,
  canStop:managedSunshineRunning,bridgeActive:false,managedSunshineActive:managedSunshineRunning};
}
let managedSunshineRunning = true;
let streamingFailure = false;
let streamingAccess = false;
let fileAccess = false;
let invitePermission;
let finishStreamingCheck;
let fixtureReleaseAvailable = false;
const managerFetch = window.fetch.bind(window);
window.fetch = async (path, opts = {}) => {
  let operation = '';
  try { operation = JSON.parse(opts.body || '{}').operation || ''; } catch (_) { operation = ''; }
  requests.push(operation || path);
  if (path === '/api/desktop') return Response.json({categories:[],metrics:[],autostart:true});
  if (path === '/api/update/check' && JSON.parse(opts.body||'{}').channel==='stable')
    return Response.json({channel:'stable',switching:true,available:true,canDownload:true,latest:'1.5.2',checked:1});
  if (path === '/api/update/check') return Response.json(fixtureReleaseAvailable ? {
    channel:'experimental',available:true,canDownload:true,latest:'9.0.0-experimental.2',notes:'Fixture release notes',
  } : {channel:'experimental',available:false,canDownload:false,checked:1});
  if (path === '/api/update/download') {
    const {version} = JSON.parse(opts.body);
    if(version==='1.5.2'&&JSON.parse(opts.body).switchTo==='stable')
      return Response.json({name:'fixture.pyz',version,currentVersion:'9.0.0-experimental.1',channel:'stable',
        switchFrom:'9.0.0-experimental.1',componentLabels:['System Features'],origin:{state:'published',message:'GitHub'},token:'cross'});
    if (version !== '9.0.0-experimental.2') return Response.json({error:'Wrong release'},{status:400});
    return Response.json({name:'fixture.pyz',version,currentVersion:'9.0.0-experimental.1',channel:'experimental',
      description:'Install the verified package.',componentLabels:['System Features'],
      origin:{state:'published',message:'Matches the package published on GitHub.'},
      sha256:'a'.repeat(64),token:'fixture-release'});
  }
  if (path.startsWith('/api/manager/changes')) {
    if (!path.includes('since=') || !path.endsWith('='+fixtureCursor)) {
      return Response.json({cursor:String(fixtureCursor),keys:fixtureKeys});
    }
    return new Promise(resolve=>{fixtureResolve=resolve;});
  }
  if (path === '/api/manager/devices') return Response.json({fileTransfer:true,devices:pairedDevices()});
  if (path === '/api/manager/guides') return managerFetch(path,opts);
  if (path === '/api/aliases/save') {
    fixtureDownAlias=JSON.parse(opts.body).doc.overrides['builtin:VolumeDown'];
    return Response.json({message:'Aliases saved.'});
  }
  if (path === '/api/aliases?commands=1' || path === '/api/aliases') return Response.json({
    preferences:{version:1,overrides:{'builtin:VolumeDown':fixtureDownAlias,'builtin:VolumeUp':'VolumeUp'},extra:{}},
    targets:[
      {target:'builtin:VolumeUp',label:'Volume up',category:'audio',aliases:['VolumeUp'],defaultAlias:'VolumeUp',
       command:'~/.local/share/bazzite-companion-manager/bin/audio-control volume-up'},
      {target:'builtin:VolumeDown',label:'Volume down',category:'audio',aliases:fixtureDownAlias?[fixtureDownAlias]:[],defaultAlias:'VolumeDown',
       command:'~/.local/share/bazzite-companion-manager/bin/audio-control volume-down'},
      {target:'builtin:DisplayStatus',label:'Show display status',category:'displays',aliases:[],
       command:'~/.local/share/bazzite-companion-manager/bin/display-profiles status'},
    ],
    commands:fixtureAliasCommands,
  });
  if (path === '/api/automation') {
    const body=JSON.parse(opts.body);
    if(body.op==='devices')return Response.json({display:[{id:'monitor',label:'Monitor',available:true}]});
    if(body.op==='save'){window.savedSelector=body;return Response.json({message:'Saved'});}
    return Response.json({apps:Array.from({length:10},(_,i)=>({id:String(i),name:'Example application '+i,kind:'App'})),events:{},items:[],actions:[
      {id:'selector',name:'Select Display',group:'Devices',selector:'display',risk:false}]});
  }
  if (path === '/api/device-selection') {
    const body=JSON.parse(opts.body);
    if(body.selector==='display')return Response.json({display:[{id:'monitor',label:'Monitor',available:true}]});
    if(body.params){window.fixtureSelection=body;return Response.json({message:'Applied'});}
    return Response.json({output:[{id:'speaker',label:'Speakers',available:true,current:true}],
                          input:[{id:'mic',label:'Microphone',available:true}]});
  }
  if (path === '/api/sleep-timer') {
    if (opts.body) {
      const body = JSON.parse(opts.body);
      fixtureSleepRequests.push(body);
      if (body.cancel) fixtureSleepTimer = {active:false,deadline:null,minutes:null};
      else fixtureSleepTimer = {active:true,action:body.action,deadline:Math.floor(Date.now()/1000)+body.minutes*60,minutes:body.minutes};
    }
    return Response.json(fixtureSleepTimer);
  }
  if (path === '/api/hotkeys') return Response.json({hotkeys:JSON.parse(JSON.stringify(fixtureHotkeys)),conflicts:[]});
  if (path === '/api/hotkeys/save') {
    const body = JSON.parse(opts.body);
    fixtureHotkeySaves.push(body);
    fixtureHotkeys = body.hotkeys;
    return Response.json({message:'Shortcuts saved; the running listener reloads the configuration automatically.',conflicts:[]});
  }
  if (path === '/api/hotkeys/defaults') {
    fixtureHotkeys = JSON.parse(JSON.stringify({version:2,bindings:[
      {id:'shortcut-volume',name:'Volume up',key:'F10',modifiers:['CTRL','ALT'],action:'target:builtin:VolumeUp',enabled:true},
    ]}));
    return Response.json({message:'Default keyboard shortcuts restored.'});
  }
  if (path === '/api/actions') return Response.json({actions:fixtureCustomActions,names:Object.fromEntries(Object.keys(fixtureCustomActions).map(id=>[id,id.replace(/^user-/,'').replace(/-/g,' ')]))});
  if (path === '/api/actions/register') {
    const body = JSON.parse(opts.body);
    fixtureCustomRequests.push({path,...body});
    fixtureCustomActions['user-'+body.slug] = {script:body.script,args:String(body.args||'').trim()?String(body.args).trim().split(/\\s+/):[],category:body.category||'custom'};
    return Response.json({message:'Custom action registered.',actions:fixtureCustomActions});
  }
  if (path === '/api/actions/import') {
    const body = JSON.parse(opts.body);
    fixtureCustomRequests.push({path,...body});
    fixtureCustomActions['user-'+body.slug] = {script:body.filename,args:String(body.args||'').trim()?String(body.args).trim().split(/\\s+/):[],category:body.category||'custom'};
    return Response.json({message:'Script imported into the dedicated actions directory and action registered.',script:body.filename,actions:fixtureCustomActions});
  }
  if (path === '/api/actions/delete') {
    const body = JSON.parse(opts.body);
    delete fixtureCustomActions[body.action];
    return Response.json({message:'Action unregistered and unused managed script removed.'});
  }
  if (path === '/api/actions-test') return Response.json({...fixtureActionCatalog,favorites:fixtureActionFavorites});
  if (path === '/api/action-favorites') {
    if (opts.body) {
      const body = JSON.parse(opts.body);
      if (body.enabled) fixtureActionFavorites[body.action] = '';
      else delete fixtureActionFavorites[body.action];
    }
    return Response.json({favorites:fixtureActionFavorites});
  }
  if (path === '/api/actions-test/preview') {
    const body = JSON.parse(opts.body);
    fixtureActionRequests.push({path,...body});
    const entry = fixtureActionCatalog.groups.flatMap(group=>group.entries).find(item=>item.id===body.action) || fixtureActionCatalog.groups[0].entries[0];
    return Response.json({...entry,installed:true,
      output:'PREVIEW ONLY — no command executed.\\nCommand: '+entry.command});
  }
  if (path === '/api/actions-test/run') {
    const body = JSON.parse(opts.body);
    fixtureActionRequests.push({path,...body});
    return Response.json({message:'Action started.',output:'Fixture action launched.'});
  }
  if (path === '/api/actions-test/command/preview') {
    const body = JSON.parse(opts.body);
    fixtureActionRequests.push({path,...body});
    if (!String(body.command||'').includes('bazzite-companion-manager/bin/') && !/^[A-Za-z][A-Za-z0-9]{0,70}$/.test(String(body.command||'').trim()))
      return Response.json({error:'Command is not registered. Use the catalog or create a Custom Action variant.'},{status:400});
    return Response.json({name:'Volume up',command:body.command,description:'Fixture registered command',component:'audio',installed:true,risk:'',highRisk:false,requiresText:false,confirmPhrase:'',
      output:'PREVIEW ONLY — no command executed.\\nCommand: '+body.command});
  }
  if (path === '/api/actions-test/command/run') {
    const body = JSON.parse(opts.body);
    fixtureActionRequests.push({path,...body});
    return Response.json({message:'Action completed.',output:'Fixture registered command completed.'});
  }
  if (path === '/api/controllers' || path.startsWith('/api/controllers?')) {
    const which = new URL(path,'http://fixture').searchParams.get('which') || 'steam';
    return Response.json({installed:true,bindings:JSON.parse(JSON.stringify(fixtureControllerBindings[which]||[])),syncControllers:true});
  }
  if (path === '/api/controller/save') {
    const body = JSON.parse(opts.body);
    fixtureControllerSaves.push(body);
    fixtureControllerBindings[body.which] = JSON.parse(JSON.stringify(body.bindings||[]));
    return Response.json({message:'Controller mappings saved.'});
  }
  if (path === '/api/controller/preference') {
    const body = JSON.parse(opts.body);
    fixturePreferenceRequests.push(body);
    const order = [body.which,...['steam','dualsense','dualshock4','xbox'].filter(item=>item!==body.which)];
    return Response.json({which:body.which,controllerOrder:order});
  }
  if (path === '/api/controller/defaults') return Response.json({message:'Default controller mappings restored.'});
  if (path === '/api/reference') {
    fixtureReferenceRequests++;
    return Response.json(JSON.parse(JSON.stringify(fixtureReference)));
  }
  if (path === '/api/reference/pdf') {
    const body = JSON.parse(opts.body);
    fixturePdfRequests.push(body);
    return Response.json({base64:'JVBERi0xLjQK',filename:'fixture-reference.pdf'});
  }
  if (path === '/api/manager/settings') {
    if(opts.body)preferences=JSON.parse(opts.body);
    return Response.json(preferences);
  }
  if (path === '/api/components/activation') {
    const body=JSON.parse(opts.body);
    if(body.feature==='bcm-remote')serviceActive=body.enabled;
    if(body.feature==='clipboard')clipboardActive=body.enabled;
    return Response.json({feature:body.feature,enabled:body.enabled});
  }
  if (path === '/api/reset/preview') return Response.json({output:'Fixture uninstall preview',resetToken:'fixture-preview'});
  if (path === '/api/reset/start') {
    cleanupRequest = JSON.parse(opts.body);
    return Response.json({message:'Cleanup started.',jobToken:'fixture-job'});
  }
  if(operation==='certificate-support'){
    fixtureHttpsDraft.requested=true;
    if(certificateSupportState==='missing')return Response.json({jobToken:'certificate-job'});
    return Response.json({support:{state:certificateSupportState,available:certificateSupportState==='ready'},draft:fixtureHttpsDraft});
  }
  if(operation==='certificate-draft'){
    const body=JSON.parse(opts.body);
    if(body.requested===false)fixtureHttpsDraft={};
    else if(fixtureHttpsDraft.requested){
      for(const key of ['provider','hostname','suffix','interface','manageDns'])fixtureHttpsDraft[key]=body[key];
    }
    return Response.json({draft:fixtureHttpsDraft});
  }
  if(path==='/api/install/job?token=certificate-job'){
    certificateSupportState='restart';
    return Response.json({finished:true,success:true,output:'Certificate support staged.'});
  }
  if (operation === 'connection-tailscale' || operation === 'reconfigure-tailscale')
    return Response.json({jobToken:'tailnet-job'});
  if (path === '/api/install/job?token=tailnet-job')
    return Response.json({finished:true,success:false,exitCode:1,
      output:'Tailscale HTTPS approval was not detected.'});
  if (path === '/api/install/job?token=fixture-job')
    return Response.json({finished:true,success:true,output:'COMPLETE CLEANUP FINISHED'});
  if (path === '/api/lan/wake') {
    if (opts.body) return Response.json({message:'Ethernet wake setting saved.'});
    return Response.json({adapters:[{id:'profile-fixture',interface:'Ethernet fixture',
      mac:'02:00:00:00:00:01',state:'System default',canEnable:true}],diagnostics:[]});
  }
  if (path === '/api/controller/wake' || path === '/api/controller/wake?rescan=1') {
    if (opts.body) {
      const body = JSON.parse(opts.body);
      wakeRequests.push(body);
      if(['setup','interval','default'].includes(body.action))scanMs=body.action==='interval'?body.interval:160;
      else wakeEnabled = body.action === 'enable';
      return Response.json({message:'Wake setting saved.'});
    }
    return Response.json({
    sessionSwitch:{enabled:true,available:true,canTest:true},
    sleep:{states:['mem'],modes:['deep'],active:'deep'},diagnostics:[],packages:[],
    adapters:wakeRemoved?[{id:'adapter-fixture',name:'Radio',interval:scanMs,setupControllers:scanMs?[]:['bt-fixture'],state:'Enabled'}]:[],
    devices:[{id:'usb-fixture',name:'Fixture wireless controller',state:wakeEnabled?'Via USB hub':'Disabled for this controller',connection:'USB',location:'1-2.4.3',
      present:true,classification:controllerClass('usb-fixture'),manualClassification:Boolean(controllerOverrides['usb-fixture']),
      automaticClassification:'Controller',names:[],enabled:wakeEnabled,canToggle:true,canRetry:true,canClassify:true,
      usbModel:['054c','0ce6'],usbReceiver:'receiver-fixture',canRestore:true,
      audio:{supported:true,available:true,enabled:usbAudio,transport:'usb',note:''},
      diagnostic:wakeEnabled?'Wake uses the shared USB hub.':'The hub may still wake the PC, but the Manager ignores this receiver.',
      hubWake:{id:'hub-fixture',name:'USB hub fixture',location:'1-2.4',enabled:true,shared:true,canChange:true},
      canTest:wakeEnabled,wakeVerified:wakeTest==='verified',lastWake:{observed:1796580000,gameMode:wakeGameModeResult},
      gameModeEnabled:wakeGameMode,testStatus:wakeTest},
      {id:'bt-fixture',name:wakeAlias||'Wireless Controller',originalName:'Wireless Controller',alias:wakeAlias,
        state:'Disabled',connection:'Bluetooth',location:'Adapter hci0',present:true,names:[],enabled:false,canToggle:true,canRetry:true,
        canTest:true,gameModeEnabled:true,canClassify:true,diagnostic:'Bluetooth wake is disabled for this device.',
        adapterSetup:scanMs==null,
        classification:controllerClass('bt-fixture'),manualClassification:Boolean(controllerOverrides['bt-fixture']),
        automaticClassification:'Controller',
        audio:{supported:true,available:false,enabled:false,transport:'bluetooth',
          note:'DualShock 4 audio output is available over USB only (not supported over Bluetooth on Linux).'}},
      {id:'generic-fixture',name:'Fixture keyboard',state:'Disabled',connection:'USB',present:true,names:[],
        classification:controllerClass('generic-fixture'),manualClassification:Boolean(controllerOverrides['generic-fixture']),
        automaticClassification:'Generic Device',canClassify:true,
        audio:{supported:false,available:false,enabled:false,note:''}},
      {id:'unknown-fixture',name:'Fixture receiver',state:'Disabled',connection:'USB',present:true,names:[],
        classification:controllerClass('unknown-fixture'),manualClassification:Boolean(controllerOverrides['unknown-fixture']),
        automaticClassification:'Unclassified',canClassify:true,
        audio:{supported:false,available:false,enabled:false,note:''}},...extraWakeDevices].filter(device=>!wakeRemoved||device.id!=='usb-fixture')
  });
  }
  if (path === '/api/controller/audio') {
    const body = JSON.parse(opts.body);
    audioRequests.push(body);
    if (body.id === 'usb-fixture') usbAudio = body.enabled;
    if (body.id === 'bt-audio-fixture') {
      const item=extraWakeDevices.find(device=>device.id==='bt-audio-fixture');
      if(item){
        const next={...item.audio};
        if(typeof body.enabled==='boolean'){btAudio=body.enabled;next.enabled=body.enabled;}
        if(typeof body.outputTarget==='string')next.outputTarget=body.outputTarget;
        if(typeof body.micEnabled==='boolean')next.micEnabled=body.micEnabled;
        if(typeof body.micSource==='string')next.micSource=body.micSource;
        if(typeof body.muteSync==='boolean')next.muteSync=body.muteSync;
        if(typeof body.micMuted==='boolean')next.micMuted=body.micMuted;
        item.audio=next;
      }
    }
    return Response.json({message:body.enabled?'Controller audio output enabled.':'Controller audio output disabled.'});
  }
  if (path === '/api/controller/wake/device') {
    const body = JSON.parse(opts.body);
    wakeRequests.push(body);
    if (body.action === 'session') wakeGameMode = body.enabled;
    if (body.action === 'test') wakeTest = 'pending';
    if (body.action === 'rename') wakeAlias = body.name;
    if (body.action === 'remove') wakeRemoved = body.confirmed;
    if (body.action === 'classify') {
      if (body.name === 'Automatic') delete controllerOverrides[body.id];
      else controllerOverrides[body.id] = body.name;
    }
    return Response.json({message:'Wake setting saved.'});
  }
  if (path === '/api/state') return Response.json({
    installed:{core:true,controllers:fixtureControllers}, components:fixtureModules, fileTransfer:fixtureTransfer,
    application:{installed:fixtureApplication}, deckyLoader:fixtureDeckyLoader, interfaces:{'bcm-remote':serviceActive?'Running':'Disabled'},
    componentState:{
      'bcm-remote':{installed:true,enabled:serviceActive,desired:serviceActive,health:'healthy'},
      clipboard:{installed:true,enabled:clipboardActive,desired:clipboardActive,health:'healthy'},
      'remote-input':{installed:true,enabled:serviceActive,desired:true,health:'healthy'},
      'system-power':{installed:true,enabled:true,desired:true,health:'healthy'},
    },
    packages:fixturePackages,
    services:{managed:[],dependencies:[]}, dependencies:{},
    systemDependencies:{
      summary:{installedRequired:1,missingRequired:1,optional:1,optionalMissing:0,optionalAvailable:0,notRequired:1,pendingInstall:0,pendingRemoval:0},
      entries:[
        {id:'python3',name:'python3',package:'python3',group:'core',groupLabel:'Core host tools',
         kind:'command',status:'installed',requirement:'required',required:true,active:true,available:true,
         features:[],components:['manager'],note:'Runs the Manager and installed helper scripts.',detail:''},
        {id:'sunshine',name:'Sunshine',package:'Sunshine',group:'streaming',groupLabel:'Remote Streaming',
         kind:'asset',status:'missing',requirement:'required',required:true,active:true,available:false,
         features:['remote-streaming'],components:['remote-streaming'],
         note:'Managed, native, Flatpak or external Sunshine provider for Remote Streaming.',
         detail:'No Sunshine installation detected.'},
        {id:'ethtool',name:'ethtool',package:'ethtool',group:'remote',groupLabel:'Remote, HTTPS and networking',
         kind:'command',status:'not-required',requirement:'optional',required:false,active:false,available:false,
         features:['bcm-remote'],components:['bcm-remote'],
         note:'Checks and applies Ethernet Wake-on-LAN without sending Magic Packets from Remote.',detail:''}
      ]},
    controllerBatteries:Object.entries(fixtureBatteries)
      .filter(([id,row])=>row.unassociated||(controllerClass(id)==='Controller'&&!(wakeRemoved&&id==='usb-fixture')))
      .map(([id,row])=>row.unassociated?{...row,deviceId:null,deviceName:row.name,originalName:row.name}
        :{...row,deviceId:id,deviceName:(id==='bt-fixture'&&wakeAlias)?wakeAlias:row.name,originalName:row.name})});
  if (path === '/api/lan/remote/hostname') {
    if (failHostnamePreview) return Response.json({}, {status:500});
    return managerFetch(path, opts);
  }
  if (operation === 'provision') {
    certificateRequested = certificateRunning = true;
    return Response.json({operation:'fixture-certificate',running:true,timeout:540,message:'Contacting Let’s Encrypt…',
      output:'Contacting Let’s Encrypt…'});
  }
  if (path === '/api/lan/remote/setup') {
    if (!certificateRequested) return Response.json({});
    return Response.json({operation:'fixture-certificate',running:certificateRunning,success:false,timeout:540,
      message:certificateRunning?'Waiting for DNS propagation…':'The certificate request timed out.',
      output:certificateRunning?'Waiting for DNS propagation…':'Waiting for DNS propagation…\\nThe certificate request timed out.'});
  }
  if (operation === 'invite') {
    invitePermission = JSON.parse(opts.body);
    if (delayInvitation) await new Promise(resolve => setTimeout(resolve,300));
    return Response.json({code:'a'.repeat(43), link:'https://fixture.example.test/#pair=fixture', qr:[[1]]});
  }
  const streaming = fixtureStreaming();
  if (operation === 'streaming-encoder') {
    streamingSettings.encoder = JSON.parse(opts.body).encoder;
    streamingSavedWarnings = [];
    return Response.json(fixtureStreaming());
  }
  if (operation === 'streaming-settings') {
    streamingSettings = {...streamingSettings, ...JSON.parse(opts.body).settings};
    streamingSavedWarnings = [];
    return Response.json(fixtureStreaming());
  }
  if (operation === 'streaming-defaults') {
    streamingSettings = JSON.parse(JSON.stringify(fixtureStreamingDefaults));
    streamingSavedWarnings = [];
    return Response.json(fixtureStreaming());
  }
  if (operation === 'streaming-stop') {
    managedSunshineRunning = false;
    return Response.json({bridgeActive:false,managedSunshineActive:false,canStop:false});
  }
  if (operation === 'streaming-configure') {
    await new Promise(resolve => {finishStreamingCheck = resolve;});
    if (streamingFailure) return Response.json({error:'Sunshine screen capture was denied.'}, {status:400});
    streamingConfigured = true;
    return Response.json({...streaming,configured:true,available:true});
  }
  if (path.startsWith('/api/file-transfer/upload')) {
    if (opts.headers?.['X-Bazzite-Token'] !== 'fixture' || opts.headers?.['Content-Type'] !== 'application/octet-stream')
      return Response.json({error:'Unauthorized upload'},{status:403});
    const name = decodeURIComponent(new URL(path,'http://fixture').searchParams.get('name') || '');
    if (!name || name.includes('/') || name.includes('\\\\')) return Response.json({error:'Choose a file with a valid name.'},{status:400});
    const size = Number(opts.body?.size || 0);
    droppedUploads.push({name,size});
    return Response.json({files:[{id:'drop1',name,size}]});
  }
  if (path === '/api/file-transfer') {
    if (operation === 'choose') return Response.json({files:[{id:'one', name:'Résumé.pdf',size:1024}]});
    if (operation === 'clear-activity') activity=[];
    if (operation === 'retention') retainSeconds=JSON.parse(opts.body).seconds;
    if (operation) return Response.json({});
    return Response.json({available:true,folder:'/fixture/Downloads/Bazzite Companion',warning:'',
      recipients:[{id:'recipient',name:'Fixture phone',realm:'https'}],recent:activity.slice(0,3),
      pending:waitingFiles,names:{recipient:'Fixture phone'},retention:retainSeconds,stagedBytes:0});
  }
  if (operation === 'file-transfer-permission') {
    const grant=JSON.parse(opts.body);
    if(grant.enabled!==grant.unencryptedConfirmed)throw Error('Missing or spurious HTTP confirmation');
    fileAccess = grant.enabled;
    return Response.json({});
  }
  if (operation === 'streaming-permission') {
    streamingAccess = JSON.parse(opts.body).enabled;
    return Response.json({});
  }
  if (path.startsWith('/api/lan/remote/status')) {
    const status={installed:true,status:remoteStates,backend:'active'};
    if(path.includes('streaming=1')){
      status.streamingServices={bridgeActive:false,managedSunshineActive:managedSunshineRunning,canStop:managedSunshineRunning,recoveryPending:false};
      status.streaming=fixtureStreaming();
    }
    return Response.json(status);
  }
  if (path === '/api/diagnose') return Response.json({output:'=== Fixture checks ===\\nFixture diagnostics output',checks:[
    {id:'ydotool-socket',category:'controllers-input',label:'ydotool socket',status:'passed',detail:'ydotool socket is available.'},
    {id:'keyboard-shortcuts-service',category:'controllers-input',label:'Keyboard shortcuts service',status:'unavailable',detail:'inactive'},
    {id:'desktop-session',category:'displays-session',label:'Desktop session',status:'passed',detail:'Desktop Mode'},
    {id:'power-authorization',category:'dependencies',label:'Power commands authorization',status:'passed',detail:'Authorized'},
    {id:'controller-configuration',category:'controllers-input',label:'Controller configuration validation',status:'passed',detail:'Valid'},
  ]});
  if (path === '/api/diagnostics/bundle') return Response.json({filename:'fixture-diagnostics.txt',content:'Sanitized fixture diagnostics'});
  if (path === '/api/diagnostics/bug-report') return Response.json({version:'fixture',host:'Bazzite fixture x86_64',
    session:'wayland / KDE',installed:['audio','displays'],disabled:[],
    issueUrl:'https://github.com/marcog1995/bazzite-companion/issues/new',
    summaryMarkdown:'### System summary\\n- Bazzite Companion: fixture\\n- Installed modules: audio, displays'});
  if (path === '/api/diagnostics/bug-report/open') {
    fixtureBugReportPayload = JSON.parse(opts.body || '{}');
    return Response.json({opened:true,url:'https://github.com/marcog1995/bazzite-companion/issues/new?title=fixture',
      truncated:false,message:'Opened the GitHub issue form in your browser.'});
  }
  if (path === '/api/screens') return Response.json({doc:JSON.parse(JSON.stringify(liveScreenDoc))});
  if (path === '/api/screens/detect') return Response.json({displays:JSON.parse(JSON.stringify(screenDisplays)),
    available:true,message:'Detected 3 displays in KDE Plasma.'});
  if (path === '/api/screens/audio') return Response.json({available:true,message:'Audio outputs refreshed.',
    outputs:[{id:'sink-fixture',label:'Fixture display audio',active:true,available:true,
      target:{sink_name:'alsa_output.fixture',label:'Fixture display audio'}}],
    current:{label:'Fixture display audio',target:{sink_name:'alsa_output.fixture',label:'Fixture display audio'}}});
  if (path === '/api/screens/save') {
    if(window.rejectDisplaySave)return Response.json({error:'Review this layout.'},{status:409});
    const body = JSON.parse(opts.body || '{}');
    if (body.doc) liveScreenDoc = JSON.parse(JSON.stringify(body.doc));
    return Response.json({message:'Display profiles saved.',doc:JSON.parse(JSON.stringify(liveScreenDoc))});
  }
  if (path === '/api/screens/preview') return Response.json({command:'kscreen-doctor fixture preview'});
  if (path === '/api/screens/gamemode') return Response.json({supported:true,selected:'',sessionMode:'desktop',liveSwitchSupported:false,liveSwitchNote:'Applies on next Game Mode start.',outputs:['DP-1','HDMI-A-1']});
  if (path === '/api/screens/cec?rescan=1') return Response.json({status:'enabled',actionsAvailable:true,supportedOperations:['active-source']});
  if (path === '/api/screens/cec') return Response.json({status:'hardware_unavailable',message:'No HDMI-CEC adapter attached.',cecMode:'native',devices:[],usbAdapters:[],detectedDevices:[],settings:{},supportedOperations:[],actionsAvailable:false,service:'cecd.service',serviceEnabled:'disabled',serviceActive:'inactive'});
  if (path === '/api/pc-status') return Response.json({rows:[
    {group:'cpu',name:'CPU',percent:0},{group:'gpu',name:'GPU 0',percent:45},
    {group:'memory',name:'RAM',percent:51},{group:'storage',name:'Home',percent:84}]});
  if (path === '/api/manager/quick-panel') return Response.json({quickAccess:[...document.querySelectorAll('[data-mini-quick]')].map(b=>b.dataset.miniQuick),order:['status','quick','favorites','displays','controllers','remote'],hidden:[]});
  if (path === '/api/lan/remote' && operation==='integrations') return Response.json({
    enabled:true,endpoints:['https://pc.example.test'],items:[],
    choices:[{id:'audio-fixture',name:'Volume up',risk:false,group:'Audio'}]});
  if (path === '/api/lan/remote') return Response.json({
    connections:{http:{interface:'fixture'}},status:remoteStates,backend:'active',fileTransfer:true,
    httpsConfig:{endpoint:'https://fixture.duckdns.org:8766',app:'https://fixture.duckdns.org:8766/'},
    networks:[{interface:'fixture',address:'192.168.10.2'}],service:'Running',
    installed:true,qrAvailable:true,streaming,
    tailscale:{running:true,magicDNS:true,certificates:false,message:'Approve HTTPS for the tailnet.'},
    devices:pairedDevices(),
    automaticSetup:{providers:{duckdns:'DuckDNS',desec:'deSEC',cloudflare:'Cloudflare',digitalocean:'DigitalOcean',
        hetzner:'Hetzner',gandiv5:'Gandi LiveDNS'},
      domains:{duckdns:{suffixes:['duckdns.org'],custom:false},desec:{suffixes:['dedyn.io'],custom:true},
        cloudflare:{suffixes:[],custom:true},digitalocean:{suffixes:[],custom:true},
        hetzner:{suffixes:[],custom:true},gandiv5:{suffixes:[],custom:true}},available:certificateSupportState==='ready',state:certificateSupportState,
        draft:fixtureHttpsDraft,message:certificateSupportState==='restart'?'Restart Bazzite to activate certificate support.':'Certificate support status'}});
  return Response.json({});
};
</script>
""".replace("__PACKAGE_FIXTURE__",json.dumps(PACKAGE_FIXTURE))


def manager_page():
    """Assemble the Manager page with the shared Remote modules, as the server does."""
    shared = ROOT/'remote/public'
    html = ui_build.assemble()
    for placeholder, name in (('__DISPLAY_LAYOUT__','display-layout.js'),
                              ('__COMPANION_TOOLS__','companion.js'),('__INTEGRATIONS__','integrations.js')):
        html = html.replace(placeholder,(shared/name).read_text(encoding='utf-8'))
    styles = (shared/'styles.css').read_text(encoding='utf-8')
    return html.replace('/* SHARED_UI */',styles.split('/* Shared guide and setup components */')[1])


def browser_script(view):
    def run(script):
        result = []
        def complete(widget, reply):
            try:
                result.append(widget.call_async_javascript_function_finish(reply).to_string())
            except GLib.Error as error:
                result.append(error)
        view.call_async_javascript_function(script,-1,None,None,None,None,complete)
        wait_for(lambda: result)
        if isinstance(result[0],Exception):
            raise result[0]
        return result[0]
    return run



def verify_visual_layout(run, view, window):
    """Visit every page and internal tab across themes, sizes and zoom."""
    run(r"""
        window.__pageErrors.length=0;
        bcmCompanion.ask=async()=>true;
        fixtureModules={'bcm-remote':true,audio:true,displays:true,clipboard:true,keyboard:true,ssh:true,power:true,session:true,steam:true,system:true};
        fixtureControllers=true;fixtureTransfer=true;
        wakeRemoved=false;wakeAlias='';wakeTest=null;wakeGameMode=true;wakeEnabled=true;usbAudio=false;
        streamingAccess=true;fileAccess=true;streamingConfigured=true;managedSunshineRunning=true;
        pairedExtra=[
          {id:'paired-extra',name:'A very long paired device name that should wrap cleanly inside the paired device list without overflowing',realm:'https',scopes:['configuration','control','clipboard','custom','streaming','file-transfer','remote-input']},
          {id:'paired-phone',name:'Fixture phone',realm:'http',scopes:['configuration','streaming']},
        ];
        extraWakeDevices=[
          {id:'usb-fixture-copy',name:'Fixture wireless controller',state:'Disabled for this controller',connection:'Wireless receiver',location:'1-2.4.4',present:true,
           classification:'Controller',manualClassification:false,automaticClassification:'Controller',names:['Gip0'],enabled:false,canToggle:true,canRetry:true,canClassify:true,
           audio:{supported:true,available:true,enabled:false,transport:'usb',note:''},diagnostic:'Second receiver with the same name.',canTest:false,gameModeEnabled:false},
          {id:'long-controller-fixture',name:'Super Long Wireless Controller Name With Many Words That Must Wrap Across Lines Without Overflowing Its Panel',state:'Disabled',
           connection:'Bluetooth',location:'Adapter hci0 with a very long diagnostic location description',present:true,
           classification:'Controller',manualClassification:true,automaticClassification:'Controller',
           names:['Sony Interactive Entertainment DualSense Wireless Controller Touchpad'],enabled:false,canToggle:true,canRetry:true,canClassify:true,
           audio:{supported:true,available:false,enabled:false,transport:'bluetooth',note:'DualShock 4 audio output is available over USB only (not supported over Bluetooth on Linux).'},
           diagnostic:'Bluetooth wake is disabled for this device with a deliberately long diagnostic sentence to verify wrapping.',canTest:true,gameModeEnabled:true},
        ];
        window.__auditFixture={waiting:waitingFiles.slice(),activity:activity.slice()};
        activity=waitingFiles.map(row=>({...row,name:'Recent '+row.id}));
        changedSections.clear();
        await loadState();
        await refreshRemote();
        try{await refreshConnectionStatus();}catch(_){}
        await refreshLanWake();
        await loadScreens();
        await loadDetected();
        await loadDetectedAudio();
        displayScreen();
        await loadAliasData();
        await loadWakeDevices();
        await loadController();
        await refreshTransfers(true);
        await loadActionsTest();
        await loadCustomActions();
        await loadAliases();
        await refreshSleepTimer();
        await loadKeyboard();
        await loadReference();
        await loadGuides('docs-remote');
        showGuide('docs-remote');
        aliasRegistry.targets.push({
          target:'builtin:VeryLongActionTargetNameForLayoutAudit',
          label:'An exceptionally long action name that should wrap cleanly across several lines in the Aliases and SSH panel without overflowing',
          category:'audio',aliases:['VeryLongAliasNameForLayoutAudit'],defaultAlias:'VeryLongAliasNameForLayoutAudit',
          command:'~/.local/share/bazzite-companion-manager/bin/audio-control volume-up --long-argument-name-for-layout-audit --another-long-option'
        });
        aliasRegistry.targets.push({
          target:'builtin:UnconfiguredLongAction',label:'Another very long action name that is not configured with an alias yet',
          category:'system',aliases:[],defaultAlias:'LongDefaultAliasName',
          command:'~/.local/share/bazzite-companion-manager/bin/system-control bluetooth on --long-option'
        });
        aliasRegistry.commands.push({id:'long-group',title:'Long additional SSH command category for layout verification',entries:[{
          id:'long-ssh',name:'A very long SSH command entry name that should wrap without clipping',
          command:'~/.local/share/bazzite-companion-manager/bin/system-control bluetooth on --long-flag',
          description:'A deliberately long description for the SSH command entry so wrapping can be checked inside the aliases panel.',
          component:'system',input:'',risk:''}]});
        renderAliases();
        return true;
    """)
    run(r"""
      window.__auditColor=function(value){
        const m=String(value).match(/rgba?\(([^)]+)\)/);
        if(!m)return null;
        const p=m[1].split(/[,\s\/]+/).filter(Boolean).map(Number);
        return {r:p[0],g:p[1],b:p[2],a:p.length>3?p[3]:1};
      };
      window.__auditLum=function(c){
        const f=v=>{v/=255;return v<=0.03928?v/12.92:Math.pow((v+0.055)/1.055,2.4);};
        return 0.2126*f(c.r)+0.7152*f(c.g)+0.0722*f(c.b);
      };
      window.__auditContrast=function(a,b){
        if(!a||!b)return 21;
        const x=__auditLum(a),y=__auditLum(b);
        return (Math.max(x,y)+0.05)/(Math.min(x,y)+0.05);
      };
      window.__auditVisible=function(el){
        if(!el||!el.isConnected)return false;
        const st=getComputedStyle(el);
        if(st.display==='none'||st.visibility==='hidden'||parseFloat(st.opacity)===0)return false;
        const r=el.getBoundingClientRect();
        return r.width>0.5&&r.height>0.5;
      };
      window.__auditOverlap=function(a,b){
        return a.left<b.right-1&&b.left<a.right-1&&a.top<b.bottom-1&&b.top<a.bottom-1;
      };
      window.__auditLabel=function(el){
        const id=el.id?'#'+el.id:'';
        const cls=typeof el.className==='string'&&el.className.trim()?'.'+el.className.trim().split(/\s+/).join('.'):'';
        const text=(el.textContent||'').replace(/\s+/g,' ').trim().slice(0,48);
        return el.tagName.toLowerCase()+id+cls+(text?' "'+text+'"':'');
      };
      window.__auditPage=function(label){
        const issues=[];
        const add=(kind,detail)=>{if(issues.length<24)issues.push(kind+': '+detail);};
        const root=document.querySelector('.view.visible');
        if(!root){add('view','no visible page');return issues.join(' | ');}
        const vw=window.innerWidth;
        if(document.documentElement.scrollWidth>vw+1)add('document-overflow',label+' scrollWidth='+document.documentElement.scrollWidth+' > '+vw);
        if(document.body.scrollWidth>vw+1)add('body-overflow',label+' body.scrollWidth='+document.body.scrollWidth+' > '+vw);
        const boxes=[...root.querySelectorAll('.panel,.details-card,.subtabs,.page-heading,.guide-layout,.diagnostic-categories,.summary-grid,.transfer-send-receive,.display-editor,.remote-connections,.permission-grid,.controller-mapping-tools')].filter(__auditVisible);
        for(const box of boxes){
          const r=box.getBoundingClientRect();
          if(r.left<-1||r.right>vw+1)add('box-bounds',__auditLabel(box)+' '+Math.round(r.left)+'..'+Math.round(r.right)+' vw='+vw);
          if(box.scrollWidth>box.clientWidth+2&&!(box.matches('.subtabs')&&getComputedStyle(box).overflowX==='auto'))add('box-overflow',__auditLabel(box)+' scrollWidth='+box.scrollWidth+' clientWidth='+box.clientWidth);
        }
        const controls=[...root.querySelectorAll('button,input:not([type=hidden]),select,textarea,summary,[role=tab],a.btn')].filter(__auditVisible);
        for(const el of controls){
          const r=el.getBoundingClientRect();
          const strip=el.closest('.subtabs,.reference-preview-tabs,.monitor-selector,.method-selector');
          if(strip&&strip.scrollWidth>strip.clientWidth&&getComputedStyle(strip).overflowX==='auto'&&el.ariaSelected!=='true'&&el.ariaPressed!=='true'){
            if(el.scrollWidth>el.clientWidth+2||el.offsetTop!==strip.firstElementChild.offsetTop)add('tab-clip',__auditLabel(el));
            continue;
          }
          if(r.left<-1||r.right>vw+1)add('control-viewport',__auditLabel(el)+' '+Math.round(r.left)+'..'+Math.round(r.right)+' vw='+vw);
          const panel=el.closest('.panel');
          if(panel&&__auditVisible(panel)){
            const pr=panel.getBoundingClientRect();
            if(r.left<pr.left-2||r.right>pr.right+2)add('control-panel',__auditLabel(el)+' outside '+__auditLabel(panel));
          }
          const bar=el.closest('.subtabs');
          if(bar&&__auditVisible(bar)){
            const br=bar.getBoundingClientRect();
            if(r.left<br.left-1||r.right>br.right+1)add('tab-bounds',__auditLabel(el)+' outside subtabs');
          }
          if(el.matches('button,[role=tab],summary,a.btn')){
            if(el.scrollWidth>el.clientWidth+2)add('control-clip',__auditLabel(el)+' '+el.scrollWidth+' > '+el.clientWidth);
            if(el.matches('button,[role=tab],a.btn')&&r.height<22)add('control-height',__auditLabel(el)+' height='+Math.round(r.height));
          }
        }
        const groups=[...root.querySelectorAll('.page-heading,.page-actions,.subtabs,.controls,.toolbar,.method-selector,.reference-preview-tabs,.monitor-selector,.wake-tab-toolbar,.alias-copy-controls,.streaming-section-head,.device-meta,.device-row-head,.badge-row,.summary-actions,.check-row,.category-picker')].filter(__auditVisible);
        for(const group of groups){
          const items=[...group.children].filter(__auditVisible);
          for(let i=0;i<items.length;i++)for(let j=i+1;j<items.length;j++){
            const a=items[i].getBoundingClientRect(),b=items[j].getBoundingClientRect();
            if(__auditOverlap(a,b))add('overlap',__auditLabel(items[i])+' & '+__auditLabel(items[j])+' in '+__auditLabel(group));
          }
        }
        const heading=root.querySelector(':scope > .page-heading');
        const subtabs=root.querySelector(':scope > .subtabs');
        const activePanel=root.querySelector('.tab-panel.visible');
        if(heading&&subtabs&&__auditVisible(heading)&&__auditVisible(subtabs)&&heading.getBoundingClientRect().bottom>subtabs.getBoundingClientRect().top+1)
          add('stack','page heading overlaps subtabs');
        if(subtabs&&activePanel&&__auditVisible(subtabs)&&__auditVisible(activePanel)&&subtabs.getBoundingClientRect().bottom>activePanel.getBoundingClientRect().top+1)
          add('stack','subtabs overlap active tab panel');
        const nav=document.querySelector('#mainNav'),main=document.querySelector('#mainContent');
        if(nav&&main&&__auditVisible(nav)&&__auditVisible(main)&&__auditOverlap(nav.getBoundingClientRect(),main.getBoundingClientRect()))
          add('overlap','navigation overlaps main content');
        const bodyStyle=getComputedStyle(document.body);
        const bodyBg=__auditColor(bodyStyle.backgroundColor);
        if(!bodyBg||bodyBg.a<0.99)add('background','body background is transparent');
        else if(__auditContrast(__auditColor(bodyStyle.color),bodyBg)<4.5)add('contrast','body text contrast');
        const sample=[...root.querySelectorAll('.panel,.btn:not(.ghost),.badge,.chip,.subtabs [role=tab][aria-selected=true],.guide-topic-button[aria-current=page],input:not([type=checkbox]):not([type=radio]):not([type=hidden]),select,textarea')].filter(__auditVisible);
        for(const el of sample){
          const bg=__auditColor(getComputedStyle(el).backgroundColor);
          if(!bg||bg.a<0.99){add('background',__auditLabel(el)+' transparent background');continue;}
          const fg=__auditColor(getComputedStyle(el).color);
          const ratio=__auditContrast(fg,bg);
          if(ratio<4.5)add('contrast',__auditLabel(el)+' ratio='+ratio.toFixed(2));
        }
        const focusTarget=root.querySelector('button:not(:disabled),[role=tab],select:not(:disabled)');
        if(focusTarget&&__auditVisible(focusTarget)){
          const previous=document.activeElement;
          document.documentElement.removeAttribute('data-pointer-input');
          document.body.dispatchEvent(new KeyboardEvent('keydown',{bubbles:true,key:'Tab'}));
          focusTarget.focus({preventScroll:true});
          const style=getComputedStyle(focusTarget);
          if(style.outlineStyle==='none'||parseFloat(style.outlineWidth)<2)add('focus',__auditLabel(focusTarget)+' outline='+style.outlineStyle+'/'+style.outlineWidth);
          if(previous&&previous!==focusTarget&&previous.focus)previous.focus({preventScroll:true});else focusTarget.blur();
        }
        return issues.join(' | ');
      };
      window.__visualStates=[
        {label:'dashboard',page:'overview',tab:'overview'},
        {label:'remote-connections',page:'bcm-remote',tab:'remote-connections'},
        {label:'remote-paired',page:'bcm-remote',tab:'remote-paired'},
        {label:'remote-integrations',page:'bcm-remote',tab:'remote-integrations'},
        {label:'remote-wake',page:'bcm-remote',tab:'remote-wake'},
        {label:'remote-streaming',page:'bcm-remote',tab:'remote-streaming'},
        {label:'displays',page:'screens',tab:'screens-profiles',kind:'screens'},
        {label:'displays-rotated',page:'screens',tab:'screens-profiles',kind:'screens',monitor:'HDMI-A-1'},
        {label:'displays-disabled',page:'screens',tab:'screens-profiles',kind:'screens',monitor:'DP-2'},
        {label:'displays-gamemode',page:'screens',tab:'screens-gamemode'},
        {label:'displays-cec',page:'screens',tab:'screens-cec'},
        {label:'controller-devices',page:'controllers',tab:'controller-devices'},
        {label:'controller-wake',page:'controllers',tab:'controller-wake'},
        {label:'controller-mappings',page:'shortcuts',tab:'controller-mappings'},
        {label:'file-transfer',page:'clipboard',tab:'clipboard',kind:'clipboard'},
        {label:'file-transfer-empty',page:'clipboard',tab:'clipboard',kind:'clipboard',empty:true},
        {label:'run-actions',page:'actions',tab:'steam',kind:'steam'},
        {label:'custom-actions-import',page:'actions',tab:'custom',kind:'custom-method',method:'import'},
        {label:'custom-actions-variant',page:'actions',tab:'custom',kind:'custom-method',method:'variant'},
        {label:'custom-actions-register',page:'actions',tab:'custom',kind:'custom-method',method:'register'},
        {label:'aliases-ssh',page:'actions',tab:'aliases',kind:'aliases'},
        {label:'aliases-ssh-search',page:'actions',tab:'aliases',kind:'aliases-search'},
        {label:'shortcuts-keyboard',page:'shortcuts',tab:'keyboard'},
        {label:'shortcuts-keyboard-recorder',page:'shortcuts',tab:'keyboard',kind:'keyboard-recording'},
        {label:'shortcuts-reference',page:'shortcuts',tab:'reference',kind:'reference'},
        {label:'system-install',page:'system',tab:'install'},
        {label:'system-settings',page:'system',tab:'manager-settings'},
        {label:'system-diagnostics',page:'system',tab:'diagnostics'},
        {label:'guides',page:'guides',tab:'guides',kind:'guides'},
        {label:'guides-search',page:'guides',tab:'guides',kind:'guides-search'},
      ];
      window.__runVisualAudit=function(){
        const failures=[];
        const savedDetails=new Map(detailsState);
        const savedWaiting=window.__auditFixture.waiting,savedActivity=window.__auditFixture.activity;
        for(const state of window.__visualStates){
          try{
            const nav=document.querySelector('#mainNav button[data-tab="'+state.page+'"]');
            if(!nav||nav.hidden)throw Error('navigation page unavailable');
            nav.click();
            if(state.page!==state.tab){
              const tabButton=document.querySelector('.subtabs [data-tab="'+state.tab+'"]');
              if(!tabButton||tabButton.hidden)throw Error('internal tab unavailable');
              tabButton.click();
            }
            const kind=state.kind||'';
            if(kind==='steam'){
              const cat=document.querySelector('#actionTestCategory');
              if(cat&&!cat.value&&typeof actionTestGroups!=='undefined'&&actionTestGroups.length){cat.value=actionTestGroups[0].id;renderTestCategory();}
            }
            if(kind==='screens'){
              displayScreen();
              if(state.monitor){const pill=document.querySelector('#displayMonitorBar [data-monitor-select="'+state.monitor+'"]');if(pill)pill.click();}
            }
            if(kind==='reference'){
              refPreviewId='ssh';
              refSelected=new Set(['keyboard','steam']);
              document.querySelectorAll('#referenceSelection [data-refsection]').forEach(box=>{box.checked=refSelected.has(box.dataset.refsection);});
              renderReferencePreviewSelector();renderReferencePreview();updateReferenceControls();
            }
            if(kind==='custom-method'){
              const button=document.querySelector('[data-custom-method="'+state.method+'"]');if(button)button.click();
            }
            if(kind==='keyboard-recording'){
              window.__auditActionBefore=fixtureActionRequests.length;
              const button=document.querySelector('#keyboardRows [data-krow="0"] [data-krecord]');if(button)button.click();
            }
            if(kind==='clipboard'){
              if(state.empty){
                renderTransfers('transferPending',[],{},true);
                renderTransfers('transferActivity',[],{});
                document.querySelector('#transferDiskUsage').textContent='0 B in temporary outgoing copies';
                document.querySelector('#clearStaged').disabled=true;
              }else{
                renderTransfers('transferPending',savedWaiting,{recipient:'Fixture phone'},true);
                renderTransfers('transferActivity',savedActivity,{recipient:'Fixture phone'});
                document.querySelector('#transferDiskUsage').textContent='0 B in temporary outgoing copies';
                document.querySelector('#clearStaged').disabled=false;
              }
            }
            if(kind==='aliases'){
              const search=document.querySelector('#aliasSearch');search.value='';search.dispatchEvent(new Event('input'));
            }
            if(kind==='aliases-search'){
              const search=document.querySelector('#aliasSearch');search.value='long';search.dispatchEvent(new Event('input'));
            }
            if(kind==='guides'){
              const search=document.querySelector('#guideSearch');search.value='';search.dispatchEvent(new Event('input'));
              showGuide('docs-remote');
            }
            if(kind==='guides-search'){
              showGuide('docs-remote');
              const search=document.querySelector('#guideSearch');search.value='KScreen';search.dispatchEvent(new Event('input'));
            }
            document.querySelectorAll('.view.visible details').forEach(details=>{details.open=true;});
            const issues=window.__auditPage(state.label);
            if(issues)failures.push(state.label+': '+issues);
            if(kind==='keyboard-recording'){
              document.body.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape',bubbles:true,cancelable:true}));
              if(fixtureActionRequests.length!==window.__auditActionBefore)failures.push(state.label+': recorder triggered an action');
              if(document.querySelector('#keyboardRows .shortcut-row.recording'))failures.push(state.label+': recorder did not stop on Escape');
            }
          }catch(error){failures.push(state.label+': exception '+error.message);}
        }
        try{
          const search=document.querySelector('#aliasSearch');search.value='';search.dispatchEvent(new Event('input'));
          const guideSearch=document.querySelector('#guideSearch');guideSearch.value='';guideSearch.dispatchEvent(new Event('input'));
          showGuide('docs-remote');
          renderTransfers('transferPending',savedWaiting,{recipient:'Fixture phone'},true);
          renderTransfers('transferActivity',savedActivity,{recipient:'Fixture phone'});
        }catch(_){}
        const entries=[...savedDetails];
        setTimeout(()=>{detailsState.clear();for(const [key,value] of entries)detailsState.set(key,value);},0);
        return failures.join(' @@ ');
      };
      return true;
    """)
    # Dashboard shortcut targets.
    shortcut_result = run(r"""
        const targets=[...new Set([...document.querySelectorAll('#overview [data-goto]')].map(el=>el.dataset.goto))];
        const failures=[];
        for(const token of targets){
          document.querySelector('#mainNav [data-tab=overview]').click();
          const route=routeForToken(token);
          if(!route){failures.push(token+': unknown route');continue;}
          const control=document.querySelector('#overview [data-goto="'+token+'"]');
          if(!control||!window.__auditVisible(control)){failures.push(token+': shortcut missing or hidden');continue;}
          control.click();
          if(pageOfTab(currentTab)!==route.page||currentTab!==route.tab)failures.push(token+': went to '+pageOfTab(currentTab)+'/'+currentTab);
        }
        document.querySelector('#mainNav [data-tab=overview]').click();
        return failures.join(' | ');
    """)
    assert not shortcut_result, shortcut_result
    # Every page and internal tab exposes the right contextual guide button and opens the linked guide.
    guide_result = run(r"""
        const routes=[['overview','overview'],['bcm-remote','remote-connections'],['bcm-remote','remote-paired'],
          ['bcm-remote','remote-integrations'],['bcm-remote','remote-wake'],['bcm-remote','remote-streaming'],
          ['screens','screens-profiles'],['screens','screens-gamemode'],['screens','screens-cec'],
          ['controllers','controller-devices'],['controllers','controller-wake'],['shortcuts','controller-mappings'],
          ['clipboard','clipboard'],['actions','steam'],['actions','automation'],['actions','custom'],['actions','aliases'],
          ['shortcuts','keyboard'],['shortcuts','reference'],['system','install'],['system','manager-settings'],
          ['system','diagnostics'],['guides','guides']];
        const failures=[];
        for(const [page,tab] of routes){
          document.querySelector('#mainNav [data-tab="'+page+'"]').click();
          if(page!==tab){const internal=document.querySelector('.subtabs [data-tab="'+tab+'"]');if(internal)internal.click();}
          const button=document.querySelector('#'+page+' > .page-heading [data-context-guide]');
          if(!button){failures.push(page+'/'+tab+': missing Guide button');continue;}
          const expected=contextGuideFor(page,tab)||[];
          if(button.dataset.guideTopic!==(expected[0]||'')||(button.dataset.guideAnchor||'')!==(expected[1]||''))
            failures.push(page+'/'+tab+': wrong context '+button.dataset.guideTopic+'#'+button.dataset.guideAnchor);
          button.click();
          await new Promise(resolve=>setTimeout(resolve,0));
          if(currentTab!=='guides')failures.push(page+'/'+tab+': Guide button did not open Guides');
          if(document.querySelector('#guideContent').dataset.guide!==(expected[0]||''))
            failures.push(page+'/'+tab+': opened wrong guide '+document.querySelector('#guideContent').dataset.guide);
          const anchor=expected[1];
          if(anchor&&!document.getElementById('guide-'+anchor))failures.push(page+'/'+tab+': missing guide anchor '+anchor);
        }
        document.querySelector('#mainNav [data-tab=overview]').click();
        return failures.join(' | ');
    """)
    assert not guide_result, guide_result
    view.set_zoom_level(1)
    for theme in ('light','dark'):
        run(f"""
          document.documentElement.dataset.theme={theme!r};
          const themeSelect=document.querySelector('#managerTheme');
          if(themeSelect)themeSelect.value={theme!r};
          return true;
        """)
        variables = run("""
          const style=getComputedStyle(document.documentElement);
          const body=getComputedStyle(document.body);
          return [style.getPropertyValue('--good').trim(),style.getPropertyValue('--warn').trim(),
            style.getPropertyValue('--bad').trim(),style.getPropertyValue('--panel').trim(),
            body.backgroundColor,body.color].join('|');
        """)
        good, warn, bad, panel, background, color = variables.split('|')
        assert all((good, warn, bad, panel)), variables
        assert background not in ('rgba(0, 0, 0, 0)', 'transparent'), variables
        assert color != background, variables
        for width, height, zoom in ((900,680,1),(1280,800,1),(1920,1080,1),(1280,800,1.5)):
            view.set_zoom_level(zoom)
            window.set_default_size(width,height)
            # GTK allocates logical pixels. WebKit reports CSS pixels after zoom.
            # Wait for both axes so the previous allocation cannot pass transiently.
            wait_for(lambda: view.get_width()==width and view.get_height()==height and
                     run(f"""return Math.abs(innerWidth-{width/zoom})<=1 &&
                               Math.abs(innerHeight-{height/zoom})<=1;""") == 'true')
            run("await new Promise(resolve=>requestAnimationFrame(resolve));return true;")
            run("tab('guides');return true;")
            wait_for(lambda: run("return Boolean(manuals?.readme)") == "true")
            guide_issues = run("""
              const previous=selectedGuide,issues=[];
              for(const id of Object.keys(manuals)){
                showGuide(id);
                const article=$('guideContent');
                if(!article.clientWidth || article.scrollWidth>article.clientWidth+1 ||
                  [...article.querySelectorAll(':scope>p,:scope>ul,:scope>ol')].some(element=>
                    getComputedStyle(element).maxWidth==='none'))issues.push(id);
              }
              showGuide(previous);tab('overview');return issues.join(',');
            """)
            assert not guide_issues, f'{theme} {width} {zoom}: {guide_issues}'
            issues = run("return window.__runVisualAudit();")
            run("await new Promise(resolve=>setTimeout(resolve,0));return true;")
            assert not issues, f'{theme} {width}x{height} zoom {zoom}: {issues}'
    page_errors = run("return window.__pageErrors.join(' | ')")
    assert not page_errors, page_errors
    view.set_zoom_level(1)
    window.set_default_size(1180,760)
    wait_for(lambda: int(run("return innerWidth")) == 1180)
    run("document.documentElement.dataset.theme='light';document.querySelector('#managerTheme').value='system';return true;")


def exercise_quick_layout(html, origin):
    view = WebKit.WebView(network_session=WebKit.NetworkSession.new_ephemeral())
    window = Gtk.Window(default_width=380, default_height=540)
    window.set_child(view)
    window.present()
    try:
        view.load_html(html.replace('__SESSION_TOKEN__','fixture').replace('__CONTROLLER_GLYPHS__','{}')
                       .replace('<head>','<head>'+FIXTURE,1), origin+'?mode=mini')
        run = browser_script(view)
        wait_for(lambda: not view.is_loading())
        run("fixtureModules.power=true;fixtureActionFavorites={desktop:'',game:''};fixtureActionCatalog.groups.push({id:'sessions',entries:[{id:'desktop',name:'Switch to KDE Plasma'},{id:'game',name:'Switch to Game Mode'}]});setManagerMode('mini');return true;")
        wait_for(lambda:run("return document.querySelectorAll('#miniStatusSummary strong').length")=='4')
        assert run("""const buttons=[...document.querySelectorAll('[data-mini-quick]:not([hidden])')];
          return buttons.filter(b=>['select-audio','select-display','app-launcher'].includes(b.dataset.miniQuick)).every(b=>b.querySelector('span').offsetHeight<20) && buttons.length===12 && document.querySelectorAll('#miniFavorites svg').length===2 &&
            document.querySelector('#miniFavorites').textContent.includes('Switch to Desktop Mode') &&
            buttons.every(b=>b.offsetHeight===buttons[0].offsetHeight&&Math.abs(b.querySelector('svg').getBoundingClientRect().left-b.getBoundingClientRect().left-5)<2)&&
            buttons.every(b=>b.querySelectorAll('svg').length===1 && Math.abs(b.offsetWidth-buttons[0].offsetWidth)<=1&&b.scrollWidth<=b.clientWidth)
            && document.querySelector('#miniStatusSummary strong').textContent==='0%'
            && document.querySelector('#miniBody').scrollWidth<=innerWidth;""")=='true'
        run("window.panelHeight=document.querySelector('#miniBody').scrollHeight;return true;")
        for key,title,ready in [('search-actions','Search Actions','input[type=search]'),
                                ('select-display','Select Display','select'),
                                ('select-audio','Select Audio','select'),
                                ('app-launcher','App Launcher','.app-results'),
                                ('sleep-timer','Power Timer','[aria-label="Timer action"]')]:
            run(f"document.querySelector('[data-mini-quick={key}]').click();return true;")
            wait_for(lambda:run(f"return !!document.querySelector('.quick-control-dialog[open] {ready}')")=='true')
            assert run("""const dialog=document.querySelector('.quick-control-dialog[open]');
              const body=dialog.querySelector('.quick-control-body');
              body.scrollTop=body.scrollHeight;
              return getComputedStyle(dialog.querySelector('h3')).outlineStyle==='none' &&
                body.scrollWidth<=body.clientWidth && dialog.offsetWidth<=innerWidth &&
                dialog.offsetHeight<=innerHeight && dialog.querySelector('.topline button:last-child').getBoundingClientRect().top>0 &&
                document.querySelector('#miniBody').scrollHeight===panelHeight && dialog.querySelector('h3').textContent;""")==title,key
            if key=='search-actions':
                run('''const search=document.querySelector('.quick-control-body input[type=search]');
                  search.value='Volume up';search.dispatchEvent(new Event('input'));
                  document.querySelector('.quick-control-body .mini-chip-grid button').click();return true;''')
                wait_for(lambda:run('''return fixtureActionRequests.some(r=>r.path==='/api/actions-test/run' &&
                    r.action==='audio-111111111111') && $('toast').getBoundingClientRect().height>0;''')=='true')
                continue
            if key=='sleep-timer':
                run("document.querySelector('.quick-control-body .sleep-timer-presets button[data-minutes=\"15\"]').click();return true;")
                assert run("return document.querySelector('.quick-control-body .sleep-timer-status')?.textContent")=='No active Power Timer.'
                run("document.querySelector('.quick-control-body .mini-timer-controls button.primary').click();return true;")
                wait_for(lambda:run("return document.querySelector('.quick-control-body .sleep-timer-status')?.textContent.includes('15:')")=='true')
                run("document.querySelector('.quick-control-body .warning').click();return true;")
                wait_for(lambda:run("return document.querySelector('.quick-control-body .sleep-timer-status')?.textContent")=='No active Power Timer.')
            if key=='app-launcher':
                assert run("""const body=document.querySelector('.quick-control-body');
                  return !body.querySelector('[role=tab]') && !body.textContent.includes('Save as action') &&
                    body.querySelector('.app-results').scrollHeight>body.querySelector('.app-results').clientHeight && body.querySelectorAll('.app-results .automation-entry').length===10;""")=='true'
                run("document.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape',cancelable:true}));return true;")
            else:
                run("document.querySelector('.quick-control-dialog .topline button').click();return true;")
            wait_for(lambda:run("return !document.querySelector('.quick-control-dialog')")=='true')
            assert run("return document.documentElement.dataset.mode==='mini'&&!requests.includes('/api/window/compact')")=='true'
        run("""fixtureModules={};fixtureControllers=false;fixtureTransfer=false;requests.length=0;
          for(let i=0;i<3;i++)window.dispatchEvent(new Event('focus'));
          document.dispatchEvent(new Event('visibilitychange'));return true;""")
        wait_for(lambda:run("return document.querySelector('[data-mini-quick=file-transfer]').hidden")=='true')
        assert run("""return requests.filter(p=>p==='/api/state').length===1 &&
          !requests.some(p=>p==='/api/screens'||p==='/api/lan/remote') &&
          document.querySelector('[data-mini-quick=devices]').hidden;""")=='true'
        run("setManagerMode('full','manager-settings');return true;")
        wait_for(lambda:run("""return requests.some(p=>p.startsWith('/api/manager/changes')) &&
          $('lanWakeAdapters').textContent.includes('Ethernet fixture');""")=='true')
    finally:
        window.destroy()


def exercise(html, origin, width):
    session = WebKit.NetworkSession.new_ephemeral()
    view = WebKit.WebView(network_session=session)
    window = Gtk.Window(default_width=width, default_height=760)
    window.set_child(view)
    window.present()
    view.load_html(html.replace('__SESSION_TOKEN__','fixture')
                   .replace('__CONTROLLER_GLYPHS__','{}').replace('<head>','<head>'+FIXTURE,1),
                   origin)
    run = browser_script(view)
    wait_for(lambda: not view.is_loading())
    wait_for(lambda: run("return document.querySelector('#overviewRemoteStatus')?.textContent") == 'Backend · active')
    wait_for(lambda: run("return document.querySelector('#dependencyInventory').textContent.includes('Sunshine')") == 'true')
    assert run("return document.querySelector('#dependencyInventory').textContent.includes('Missing (required)') && document.querySelector('#dependencyInventory').textContent.includes('Installed') && document.querySelector('#dependencyInventory').textContent.includes('Optional')") == 'true'
    assert run("return document.querySelector('#dependencyInventory [data-dependency=sunshine]').dataset.status === 'missing' && document.querySelector('#dependencyInventory [data-dependency=python3]').dataset.status === 'installed' && document.querySelector('#dependencyInventory [data-dependency=ethtool]').dataset.status === 'not-required'") == 'true'
    assert run(Path(__file__).with_name('ui_interactions.js').read_text())=='true'
    assert run("""const container=document.createElement('div');
      container.style.cssText='position:fixed;top:10px;left:10px;width:220px;height:110px;overflow:auto;z-index:9999';
      const gap=document.createElement('div');gap.style.height='300px';
      const field=document.createElement('input');container.append(gap,field);document.body.append(container);
      try{
        revealContext(field,{focus:true});
        const revealed=()=>document.activeElement!==field&&container.scrollTop>=200&&field.getBoundingClientRect().bottom<=container.getBoundingClientRect().bottom+1;
        const deadline=performance.now()+2000;
        while(!revealed()&&performance.now()<deadline)await new Promise(resolve=>setTimeout(resolve,40));
        if(!revealed())throw Error('Context reveal: '+JSON.stringify({active:document.activeElement?.id,scroll:container.scrollTop,field:field.getBoundingClientRect().bottom,bottom:container.getBoundingClientRect().bottom}));
        const offset=container.scrollTop;revealContext(field,{focus:true});
        await new Promise(resolve=>setTimeout(resolve,200));return Math.abs(container.scrollTop-offset)<2;
      }finally{container.remove();}""") == 'true'
    assert run("return !!document.querySelector('#dependencyServices') && !!document.querySelector('#managedServices')") == 'true'
    assert run("""const later=window.setTimeout,log=$('operationResult');
      const pending=[];
      window.setTimeout=(fn,ms)=>ms===20000?pending.push(fn):later(fn,ms);
      try{
        beginOperationLog('completed');output('operationLog','Finished');finishOperationLog(true);
        if(pending.length!==1)return false;
        pending.shift()();
        if(!log.hidden)return false;
        beginOperationLog('failure');finishOperationLog(false);
        output('operationLog','Warning: Check the service');finishOperationLog(true);
        return !log.hidden&&!pending.length;
      }finally{window.setTimeout=later;log.hidden=true;delete log.dataset.operation;}""") == 'true'
    assert run('''return [...document.querySelectorAll('#mainNav button[data-tab]')].map(button=>button.dataset.tab).join() ===
      'overview,bcm-remote,screens,controllers,clipboard,actions,automation,steam-library,shortcuts,system,guides' &&
      [...document.querySelectorAll('#mainNav button[data-tab]')].map(button=>button.textContent.trim()).join('|') ===
      'Dashboard|Remote|Displays|Devices & Wake|File Transfer|Actions|Apps & Automation|Steam|Shortcuts|System Management|Guides' &&
      [...document.querySelectorAll('#mainNav .nav-group-title')].map(item=>item.textContent).join('|') ===
      'Overview|Devices & Connections|Automation|Management' &&
      document.querySelector('#mainNav .bottom').id === 'enterMini' &&
      !!document.querySelector('#mainNav #quit');''') == 'true'
    assert run('''const bars = Object.fromEntries([...document.querySelectorAll('.subtabs')].map(bar=>[bar.dataset.subtabBar,
      [...bar.querySelectorAll('[role=tab]')].map(tab=>tab.textContent)]));
      return bars['bcm-remote'].join('|') === 'Connections|Paired Devices|Wake-on-LAN|External Integrations|Streaming' &&
        bars.controllers.join('|') === 'Devices|Wake Settings' &&
        bars.actions.join('|') === 'Run Actions|Custom Actions|Aliases & SSH' &&
        bars.shortcuts.join('|') === 'Controller Mappings|Keyboard|Reference & PDF' &&
        bars.system.join('|') === 'Install & Updates|Settings|Diagnostics' &&
        [...document.querySelectorAll('.subtabs')].every(bar=>bar.getAttribute('role') === 'tablist') &&
        [...document.querySelectorAll('.tab-panel')].every(panel=>panel.getAttribute('role') === 'tabpanel');''') == 'true'
    assert run('''const ssh=diagFeature({componentState:{'ssh-commands':{installed:false,state:'missing',missing:[]}}},'ssh-commands','SSH Commands','Run actions.');
      const incomplete=diagFeature({componentState:{'ssh-commands':{installed:true,state:'missing',missing:[]}}},'ssh-commands','SSH Commands','Run actions.');
      return ssh.status==='unavailable' && !ssh.detail.includes('Missing: .') &&
        incomplete.status==='failed' && incomplete.detail.includes('Repair') &&
        !!document.querySelector('#diagnostics #dashboardDetails') &&
        !!document.querySelector('[data-summary=remote] #dashboardDevices');''') == 'true'
    assert run('''const cards=[...document.querySelectorAll('#dashboardSummary .summary-card')];
      return cards.length === 6 && cards.filter(card=>!card.hidden).length === 6 &&
        getComputedStyle(document.querySelector('#dashboardSummary')).alignItems==='start' &&
        cards.every(card=>card.offsetHeight>60&&card.scrollWidth<=card.clientWidth+1&&card.scrollHeight<=card.clientHeight+1) &&
        !document.querySelector('#overviewReset') &&
        document.querySelector('#dashboardWarnings').textContent.includes('Sunshine') &&
        !!document.querySelector('#dashboardManagerServices') &&
        !!document.querySelector('#dashboardSystemDependencies') &&
        !!document.querySelector('#dashboardSystemDependencies #dependencyInventory') &&
        !!document.querySelector('#dashboardManagerServices #managedServices');''') == 'true'
    assert run("return $('remoteFeatureSettingsPanel').open") == 'true'
    assert run('''const collapsed=['remotePairDevice','remoteAutomatic','remoteAdvanced','remoteStreamingDiagnosticsDetails','remoteStreamingCodecs',
        'remoteStreamingQuality','remoteStreamingEncoderTuning','wakeAdvanced','controllerTestDetails',
        'actionCommandDetails','fileStoragePanel','resetPanel','diagnosticRawDetails',
        'bugReportDetails','detectedOtherDevices'];
      return collapsed.every(id=>{const el=document.getElementById(id);return el&&el.tagName==='DETAILS'&&!el.open;});''') == 'true'
    assert run("return document.querySelector('[data-tab=steam]').textContent.trim()") == 'Run Actions'
    assert run("return document.querySelector('#actions > .page-heading h2').textContent === 'Actions' && !document.querySelector('#steam h2') && !document.querySelector('#steam .page-heading')") == 'true'
    assert run("return !!document.querySelector('#steam #sleepTimerPanel') && !!document.querySelector('#steam #actionTestCommand')") == 'true'
    run("document.querySelector('[data-tab=steam]').click();return true;")
    assert run("return currentTab === 'steam' && document.querySelector('#steam').classList.contains('visible')") == 'true'
    run("document.querySelector('[data-tab=overview]').click();return true;")
    assert run("return !document.querySelector('#overviewLanStatus')") == 'true'
    assert run("return !!document.querySelector('#dashboardCheckUpdates') && !!document.querySelector('#dashboardTransfersDetails')") == 'true'
    run("document.querySelector('#dashboardCheckUpdates').click();return true;")
    wait_for(lambda: run("return requests.includes('/api/update/check') && !document.querySelector('#dashboardCheckUpdates').disabled") == 'true')
    assert run("return !!document.querySelector('#installAll') && !document.querySelector('#uninstallDecky')") == 'true'
    wait_for(lambda: 'Local HTTP · Active' in run(
        "return document.querySelector('#overviewRemoteConnections').textContent"))
    assert run("return document.querySelectorAll('#overviewRemoteConnections .chip').length") == '3'
    assert run("return !document.querySelector('#installRemoteConnections') && !document.querySelector('#overview [data-goto=screens]')") == 'true'
    open_remote = "document.querySelector('[data-tab=bcm-remote]').click();return true;"
    leave = "document.querySelector('[data-tab=overview]').click();return true;"
    run("document.querySelector('[data-tab=install]').click();return true;")
    assert run("return !document.querySelector('#install [data-package]:checked')") == 'true'
    assert run("""const grid=$('componentInventory');
        const fixture=grid.cloneNode(true);
        fixture.style.cssText='position:fixed;left:0;top:0;width:310px';
        document.body.append(fixture);
        try{
          const cards=[...fixture.children];
          if(cards.length<2||cards.some(c=>getComputedStyle(c).borderTopWidth!=='1px'||c.scrollWidth>c.clientWidth+1))return false;
          if(cards[0].offsetTop===cards[1].offsetTop)return false;
          fixture.style.width='980px';
          return cards[0].offsetTop===cards[1].offsetTop && cards[0].offsetHeight===cards[1].offsetHeight;
        }finally{fixture.remove();}""") == 'true'
    assert run("""return !!document.querySelector('#componentInventory [data-installed="system-features"]') &&
        !document.querySelector('#componentInventory input[type=checkbox]') &&
        document.querySelectorAll('#installWizard [data-package]').length===5 &&
        !document.querySelector('#installWizard').open &&
        !document.querySelector('#removeComponentsPanel');""") == 'true'
    run("document.querySelector('#manageComponents').click();return true;")
    wait_for(lambda: run("return wizard.open&&!wizardLoading") == 'true')
    assert run("""const wizard=document.querySelector('#installWizard');
        if(!wizard.open)throw Error('Component wizard did not open');
        if(!wizard.querySelector('[data-wizard-step="1"]').hidden)document.querySelector('#wizardNext').click();
        if(wizard.querySelector('[data-wizard-step="2"]').hidden)throw Error('Missing optional step');
        document.querySelector('#installAll').click();
        document.querySelector('#clearPackages').click();
        if(selectedComponents().length)throw Error('Optional selection changed installed state');
        document.querySelector('#wizardCancel').click();return !wizard.open;
    """) == 'true'
    assert run('''const routes={overview:['overview','overview'],dashboard:['overview','overview'],
      'bcm-remote':['bcm-remote','remote-connections'],remote:['bcm-remote','remote-connections'],
      connections:['bcm-remote','remote-connections'],'paired-devices':['bcm-remote','remote-paired'],
      wakeonlan:['bcm-remote','remote-wake'],'remote-streaming':['bcm-remote','remote-streaming'],
      screens:['screens','screens-profiles'],
      'gamemode-display':['screens','screens-gamemode'],'hdmi-cec':['screens','screens-cec'],
      controllers:['controllers','controller-devices'],wakeoncontroller:['controllers','controller-wake'],
      'controller-devices':['controllers','controller-devices'],'controller-wake':['controllers','controller-wake'],
      'controller-mappings':['shortcuts','controller-mappings'],
      clipboard:['clipboard','clipboard'],steam:['actions','steam'],
      actions:['actions','steam'],custom:['actions','custom'],aliases:['actions','aliases'],
      keyboard:['shortcuts','keyboard'],shortcuts:['shortcuts','controller-mappings'],reference:['shortcuts','reference'],
      install:['system','install'],system:['system','install'],'manager-settings':['system','manager-settings'],
      settings:['system','manager-settings'],tools:['system','manager-settings'],diagnostics:['system','diagnostics'],
      guides:['guides','guides']};
      return Object.entries(routes).every(([token,[page,tab]])=>{const route=routeForToken(token);
        return route && route.page===page && route.tab===tab;});''') == 'true'
    assert run('''const consolidated=['bcm-remote','screens','controllers','actions','shortcuts','system'];
      const pages=[...document.querySelectorAll('.view')];
      return pages.length===11 && pages.every(page=>{
        const headings=page.querySelectorAll(':scope > .page-heading');
        const heading=headings[0];
        const h2=heading?.querySelector('h2');
        const lead=heading?.querySelector('.lead');
        const guide=heading?.querySelector('[data-context-guide]');
        const tabs=page.querySelector(':scope > .subtabs');
        if(headings.length!==1||!h2||!lead||!guide)return false;
        if(page.querySelectorAll('.tab-panel h2,.tab-panel .page-heading').length)return false;
        if(consolidated.includes(page.id)){
          if(!tabs||!tabs.querySelector('[role=tab]'))return false;
          if(!(heading.compareDocumentPosition(tabs)&Node.DOCUMENT_POSITION_FOLLOWING))return false;
        }else if(tabs)return false;
        return true;
      }) && consolidated.every(id=>document.querySelector('#'+id+' > .page-heading h2').textContent.trim().length>0);''') == 'true'
    assert run('''document.querySelector('[data-tab=custom]').click();
      const draft=document.querySelector('#customActionName');
      draft.value='phase-one-draft';
      draft.dispatchEvent(new Event('input',{bubbles:true}));
      document.querySelector('[data-tab=steam]').click();
      document.querySelector('[data-tab=custom]').click();
      if (!document.querySelector('#custom').classList.contains('visible') || draft.value !== 'phase-one-draft')
        throw Error('Internal tab draft was not preserved.');
      bcmCompanion.ask=async()=>false;
      document.querySelector('#mainNav [data-tab=overview]').click();
      if (currentTab !== 'custom' || !document.querySelector('#custom').classList.contains('visible'))
        throw Error('Page change ignored dirty editor confirmation.');
      bcmCompanion.ask=async()=>true;
      document.querySelector('#mainNav [data-tab=overview]').click();
      await Promise.resolve();
      return currentTab === 'overview' && document.querySelector('#customActionName').value === '';''') == 'true'
    assert run("""const before=installedModules.controllers;
      try {
        installedModules.controllers=false;
        return routeForToken('shortcuts').tab==='keyboard' &&
          routeForToken('shortcuts/reference').tab==='reference';
      } finally { installedModules.controllers=before; }""") == 'true'
    run("location.hash='#tools';return true;")
    wait_for(lambda: run("return currentTab") == 'manager-settings')
    assert run('''return document.querySelector('#system').classList.contains('visible') &&
      document.querySelector('#manager-settings').classList.contains('visible') &&
      document.querySelector('#mainNav [data-tab=system]').getAttribute('aria-current') === 'page';''') == 'true'
    assert run('''document.querySelector('[data-tab=diagnostics]').click();
      document.querySelector('#mainNav [data-tab=guides]').click();
      document.querySelector('#mainNav [data-tab=system]').click();
      return currentTab === 'install' && document.querySelector('#install').classList.contains('visible');''') == 'true'
    run("location.hash='#install';return true;")
    wait_for(lambda: run("return currentTab") == 'install')
    run("location.hash='#remote';return true;")
    wait_for(lambda: run("return currentTab") == 'remote-connections')
    assert run('''return document.querySelector('#bcm-remote').classList.contains('visible') &&
      document.querySelector('#remote-connections').classList.contains('visible') &&
      document.querySelector('#tab-remote-connections').getAttribute('aria-selected') === 'true' &&
      document.querySelector('#remote-connections #remoteHttpsPanels #remoteAutomatic') !== null &&
      document.querySelector('#remote-connections #remoteHttpsPanels #remoteAdvanced') !== null &&
      document.querySelector('#remote-paired #remotePairDevice') !== null &&
      document.querySelector('#remote-paired #remoteDevices') !== null &&
      document.querySelector('#remote-wake #lanWakePanel') !== null &&
      document.querySelector('#remote-connections [data-remote-connection=http]').parentElement.children.length === 3;''') == 'true'
    run("document.querySelector('[data-tab=remote-streaming]').click();return true;")
    wait_for(lambda: run("return currentTab") == 'remote-streaming')
    assert run("return document.querySelector('#remote-streaming').classList.contains('visible') && document.querySelector('#tab-remote-streaming').getAttribute('aria-selected') === 'true'") == 'true'
    run("document.querySelector('#mainNav [data-tab=overview]').click();return true;")
    run("document.querySelector('#mainNav [data-tab=bcm-remote]').click();return true;")
    wait_for(lambda: run("return currentTab") == 'remote-connections')
    assert run("return document.querySelector('#remote-connections').classList.contains('visible')") == 'true'
    run("document.querySelector('[data-tab=remote-connections]').click();return true;")
    run(leave)
    wait_for(lambda: run("return currentTab") == 'overview')
    run(open_remote)
    assert run("return currentTab === 'remote-connections' && document.querySelector('#remoteConnections').textContent.includes('Local HTTP')") == 'true'
    # Paired devices take visual priority above the collapsible pairing panel.
    assert run('''const devices=document.querySelector('#remoteDevicePanel');
      const pair=document.querySelector('#remotePairDevice');
      const toggle=document.querySelector('#remotePairToggle');
      return Boolean(devices && pair && toggle &&
        (devices.compareDocumentPosition(pair)&Node.DOCUMENT_POSITION_FOLLOWING)!==0 &&
        !pair.open && toggle.getAttribute('aria-expanded')==='false');''') == 'true'
    run("document.querySelector('#remotePairToggle').click();return true;")
    assert run("return document.querySelector('#remotePairDevice').open && document.querySelector('#remotePairToggle').getAttribute('aria-expanded')==='true'") == 'true'
    # All available grants are selected. HTTP retains a separate warning and confirmation.
    pair_defaults = '''const select=document.querySelector('#remotePairConnection');
      select.value=%r;select.dispatchEvent(new Event('change'));
      return [...document.querySelectorAll('#remotePairDevice input[type=checkbox]')].every(box=>
        box.checked===(box.id!=='remoteMic'&&!('%s'==='http'&&['remoteIntegrations','remoteOpenPath'].includes(box.id)))) &&
        document.querySelector('#remoteMic').disabled===(select.value==='http') &&
        document.querySelector('#remoteHttpPairWarning').hidden===('%s'!=='http');'''
    for kind in ('http', 'https'):
        assert run(pair_defaults % (kind, kind, kind)) == 'true', kind
    wait_for(lambda: run("return document.querySelector('#remoteInvite').disabled") == 'false')
    assert run("return document.querySelector('#remoteFileScope').hidden") == 'false'
    assert run('''const row=document.querySelector('#remoteDevices .device-card');
      return !!row && row.querySelector('strong').textContent.includes('Paired phone') &&
        row.querySelector('.device-meta .chip').textContent === 'Local HTTP' &&
        row.querySelector('.device-meta').textContent.includes('Authorized:') &&
        !!row.querySelector('details.device-permissions') &&
        [...row.querySelectorAll('.device-permission-list label')].every(label=>!label.textContent.includes('Paired phone')) &&
        [...row.querySelectorAll('.device-permission-list label')].some(label=>label.textContent.trim()==='File Transfer');''') == 'true'
    assert run("return document.querySelector('#lanWakeAdapters [data-lan-wake-adapter]') !== null && document.querySelector('#lanWakeAdapters').textContent.includes('Driver · Unknown') && document.querySelector('#lanWakeAdapters').textContent.includes('02:00:00:00:00:01') && document.querySelector('#lanWakeAdapters').textContent.includes('Profile · System default') && !!document.querySelector('#lanWakeAdapters [aria-label=\"Copy MAC\"]')") == 'true'
    assert run("return !document.querySelector('#remoteDevices [data-permission=file-transfer]').checked") == 'true'
    run("document.querySelector('#remoteDevices [data-permission=file-transfer]').click();return true;")
    wait_for(lambda: run("return fileAccess && document.querySelector('#remoteDevices [data-permission=file-transfer]').checked") == 'true')
    wait_for(lambda: run("return document.querySelector('#lanWakeAdapters [aria-label=\"Copy MAC\"]')?.previousElementSibling.textContent") == '02:00:00:00:00:01')
    run("document.querySelector('[data-lan-wake-action=enable]').click();document.querySelector('.bcm-question .primary').click();return true;")
    wait_for(lambda: 'Ethernet wake setting saved' in run("return document.querySelector('#lanWakeMessage').textContent"))

    run("""
      document.querySelector('[data-connection-action=connection-tailscale]').click();
      return true;
    """)
    wait_for(lambda: run("return document.querySelector('#remoteConnectionError').textContent") ==
             'Tailscale HTTPS approval was not detected.')
    assert run("return document.querySelector('[data-connection-action=connection-https]').disabled") == 'true'
    assert run("return document.querySelector('[data-connection-action=connection-http]').disabled") == 'true'
    assert run("return document.querySelector('#remotePairConnection').options.length") == '2'
    assert run("return document.querySelector('[data-connection-action=disable-https]').disabled") == 'false'
    run("""
      remoteStates.https.state='Unavailable';
      await refreshConnectionStatus();
      return true;
    """)
    assert run("return document.querySelector('#remotePairConnection').options.length") == '1'
    assert run("return document.querySelector('[data-connection-action=connection-https]').disabled") == 'false'
    run("remoteStates.https.state='Active';await refreshConnectionStatus();return true;")
    assert run("return document.querySelector('#remotePairConnection').options.length") == '2'
    assert run("return !document.querySelector('#remoteTailnetDns').hidden") == 'true'
    run("document.querySelector('#remoteTailnetDns').click();return true;")
    assert run("return requests.includes('/api/lan/remote/tailnet-dns')") == 'true'

    run("document.querySelector('[data-tab=remote-streaming]').click();return true;")
    assert run("return currentTab === 'remote-streaming' && document.querySelector('#remote-streaming').classList.contains('visible')") == 'true'
    run("document.querySelector('#remoteStreamingStop').click();return true;")
    wait_for(lambda: run("return document.querySelector('#remoteStreamingStop').disabled") == 'true')
    assert run("return requests.includes('streaming-stop')") == 'true'
    assert run("return document.querySelector('#operationResult').parentElement.tagName") == 'MAIN'
    assert run("return document.querySelector('#bcm-remote').classList.contains('visible')") == 'true'

    run("""
      await refreshRemote();
      streamingFailure=true;
      document.querySelector('#remoteStreamingSetup').click();
      return true;
    """)
    assert run("return document.querySelector('#remoteStreamingSetup').textContent") == 'Configuring…'
    assert run("return document.querySelector('#remoteStreamingSetup').disabled") == 'true'
    assert run("return requests.filter(item=>item==='streaming-configure').length") == '1'
    run("document.querySelector('#operationClose').click();return true;")
    assert run("return document.querySelector('#operationResult').hidden") == 'true'
    run("finishStreamingCheck();return true;")
    wait_for(lambda: run("return document.querySelector('#remoteStreamingStatus').textContent") == 'Sunshine screen capture was denied.')
    assert run("return !document.querySelector('#remoteStreamingSetup').disabled") == 'true'
    assert run("return document.querySelector('#operationResult').hidden") == 'true'
    assert run("return !document.querySelector('#remotePairDevice').open && document.querySelector('#remoteQr').hidden") == 'true'
    run("streamingFailure=false;document.querySelector('#remoteStreamingSetup').click();finishStreamingCheck();return true;")
    wait_for(lambda: 'enable Remote Streaming for your paired device' in run(
        "return document.querySelector('#remoteStreamingStatus').textContent"))
    assert run("return document.querySelector('#remotePairDevice').open") == 'true'
    assert run("return document.querySelector('#remoteQr').hidden && !document.querySelector('#remoteCode').value && !document.querySelector('#remoteLink').value && document.querySelector('#remoteCopyLink').disabled && document.querySelector('#remoteCopyCode').disabled") == 'true'
    assert run("return document.querySelector('#toast').textContent") == 'Remote Streaming configured.'
    assert run("return !document.querySelector('#remoteStreamingManagedSettings').hidden && document.querySelector('#remoteStreamingEncoder').value === 'auto'") == 'true'
    assert run('''const sections=[...document.querySelectorAll('#remoteStreamingConfig > .streaming-section')];
      return sections.map(section=>section.id).join() ===
          'remoteStreamingConfiguration,remoteStreamingCompatibility,remoteStreamingServices' &&
        sections[1].textContent.includes('Hardware & compatibility') &&
        sections[0].textContent.includes('Streaming Configuration') &&
        sections[2].textContent.includes('Sunshine Service Management') &&
        !!document.querySelector('#remoteStreamingConfig #remoteStreamingStatus') &&
        !!document.querySelector('#remoteStreamingCompatibility #remoteStreamingDiagnosticsDetails') &&
        document.querySelector('#remoteStreamingDiagnosticsDetails').tagName === 'DETAILS' &&
        !document.querySelector('#remoteStreamingDiagnosticsDetails').open &&
        !document.querySelector('#remoteStreamingServices').open && !!document.querySelector('#remoteStreamingServices #remoteStreamingSetup') &&
        !!document.querySelector('#remoteStreamingServices #remoteStreamingRestart') &&
        !!document.querySelector('#remoteStreamingServices #remoteStreamingStop') &&
        document.querySelector('#remoteStreamingSave').parentElement.contains(document.querySelector('#remoteStreamingDefaults')) &&
        /new streaming session/i.test(document.querySelector('#remoteStreamingSessionNote').textContent);''') == 'true'
    assert run("return document.querySelector('#remoteStreamingHardware').textContent.includes('AMD Radeon RX 580 Series') && document.querySelector('#remoteStreamingHardware').textContent.includes('driver amdgpu') && document.querySelector('#remoteStreamingHardware').textContent.includes('VAAPI') && document.querySelector('#remoteStreamingHardware').textContent.includes('Wayland desktop') && document.querySelector('#remoteStreamingHardware').textContent.includes('H.264 supported') && document.querySelector('#remoteStreamingHardware').textContent.includes('Streaming configured')") == 'true'
    assert run("return document.querySelector('#remoteStreamingRenderNodes').textContent.includes('/dev/dri/renderD128') && document.querySelector('#remoteStreamingDiagnostics').textContent.includes('Wayland') && document.querySelector('#remoteStreamingDiagnostics').textContent.includes('Capture methods:')") == 'true'
    assert run("return [...document.querySelector('#remoteStreamingAdapter').options].some(option=>option.value==='/dev/dri/renderD128') && document.querySelector('#remoteStreamingCapture').options.length===7") == 'true'
    assert run("return ['remoteStreamingCodecs','remoteStreamingQuality','remoteStreamingEncoderTuning'].every(id=>{const el=document.getElementById(id);return el.tagName==='DETAILS'&&!el.open})") == 'true'
    assert run("return !document.querySelector('[data-encoder-tuning=vaapi]').hidden && document.querySelector('[data-encoder-tuning=nvenc]').hidden && document.querySelector('[data-encoder-tuning=vulkan]').hidden && document.querySelector('[data-encoder-tuning=software]').hidden && document.querySelector('#remoteStreamingTuningNote').textContent.includes('Automatic uses VAAPI') && !document.querySelector('#remoteStreamingQuality').contains(document.querySelector('#remoteStreamingSwPreset'))") == 'true'
    run("""
      document.querySelector('#remoteStreamingCodecs').open=true;
      document.querySelector('#remoteStreamingQuality').open=true;
      document.querySelector('#remoteStreamingEncoderTuning').open=true;
      return true;
    """)
    assert run("return ['remoteStreamingCodecs','remoteStreamingQuality','remoteStreamingEncoderTuning'].every(id=>document.getElementById(id).open) && !!document.querySelector('#remoteStreamingHevcMode') && !!document.querySelector('#remoteStreamingQp') && !!document.querySelector('#remoteStreamingNvencPreset')") == 'true'
    run("""
      const encoder=document.querySelector('#remoteStreamingEncoder');
      encoder.value='software';
      encoder.dispatchEvent(new Event('change'));
      return true;
    """)
    wait_for(lambda: run("return requests.includes('streaming-encoder') && document.querySelector('#remoteStreamingEncoder').value === 'software'") == 'true')
    wait_for(lambda: run("return document.querySelector('#toast').textContent") == 'Video encoder saved: Software (CPU).')
    assert run("return !document.querySelector('[data-encoder-tuning=software]').hidden && document.querySelector('[data-encoder-tuning=vaapi]').hidden && document.querySelector('[data-encoder-tuning=nvenc]').hidden && document.querySelector('#remoteStreamingTuningNote').textContent.includes('Software (CPU)')") == 'true'
    run("""
      const set=(id,value)=>{const field=document.getElementById(id);field.value=value;field.dispatchEvent(new Event('change'));};
      set('remoteStreamingCapture','x11');
      set('remoteStreamingAv1Mode','2');
      set('remoteStreamingNvencPreset','4');
      document.querySelector('#remoteStreamingSave').click();
      return true;
    """)
    wait_for(lambda: run("return requests.includes('streaming-settings') && !document.querySelector('#remoteStreamingWarnings').hidden && document.querySelector('#remoteStreamingWarnings').textContent.includes('AV1') && document.querySelector('#remoteStreamingWarnings').textContent.includes('NVENC tuning') && document.querySelector('#remoteStreamingSaveStatus').textContent.includes('Saved for the next stream start')") == 'true')
    assert run("return document.querySelector('#toast').textContent") == 'Sunshine settings saved.'
    run("document.querySelector('#remoteStreamingDefaults').click();return true;")
    wait_for(lambda: run("return requests.includes('streaming-defaults') && document.querySelector('#remoteStreamingCapture').value==='auto' && document.querySelector('#remoteStreamingAv1Mode').value==='0' && document.querySelector('#remoteStreamingNvencPreset').value==='1' && document.querySelector('#remoteStreamingWarnings').hidden && document.querySelector('#remoteStreamingEncoder').value==='auto' && document.querySelector('#remoteStreamingSaveStatus').textContent.includes('Recommended defaults restored')") == 'true')
    assert run("return document.querySelector('#toast').textContent") == 'Recommended Sunshine settings restored.'
    assert run("return !document.querySelector('[data-encoder-tuning=vaapi]').hidden && document.querySelector('[data-encoder-tuning=software]').hidden") == 'true'
    run("streamingHardware.recommendedEncoder='auto';await refreshRemote();return true;")
    wait_for(lambda: run("return document.querySelector('#remoteStreamingTuningNote').textContent.includes('not resolved') && !document.querySelector('[data-encoder-tuning=software]').hidden && document.querySelector('[data-encoder-tuning=vaapi]').hidden") == 'true')
    run("streamingHardware.recommendedEncoder='vaapi';await refreshRemote();return true;")
    wait_for(lambda: run("return !document.querySelector('[data-encoder-tuning=vaapi]').hidden") == 'true')
    run("streamingManaged=false;await refreshRemote();return true;")
    wait_for(lambda: run("return document.querySelector('#remoteStreamingManagedSettings').hidden && !document.querySelector('#remoteStreamingExternalNote').hidden") == 'true')
    run("streamingManaged=true;await refreshRemote();return true;")
    wait_for(lambda: run("return !document.querySelector('#remoteStreamingManagedSettings').hidden && document.querySelector('#remoteStreamingExternalNote').hidden") == 'true')
    assert run("return document.querySelector('#remoteDevices label:last-of-type input').checked") == 'false'
    assert run("return [...document.querySelectorAll('#remoteDevices .device-permission-list label')].every(label=>!label.textContent.includes('Paired phone')) && document.querySelector('#remoteDevices .device-permission-list label:last-of-type').textContent.trim() === 'Remote Streaming' && ['configuration','control','clipboard','custom','file-transfer'].every(key=>document.querySelector('#remoteDevices [data-permission='+key+']'))") == 'true'
    run("bcmCompanion.ask=async()=>true;document.querySelector('#remoteDevices label:last-of-type input').click();return true;")
    wait_for(lambda: 'Remote Streaming is ready. Open Remote Streaming on your paired device and select Start Streaming.' == run(
        "return document.querySelector('#remoteStreamingStatus').textContent"))
    # All five Sunshine Service Management states have distinct labels and guidance.
    assert run("""return (()=>{
      const base={...remoteConnection.streaming};
      const check=(streaming,label,disabled,needle)=>{
        remoteConnection.streaming=streaming;remoteStreamingError='';renderRemoteStreaming();
        return document.querySelector('#remoteStreamingSetup').textContent===label &&
          document.querySelector('#remoteStreamingSetup').disabled===disabled &&
          document.querySelector('#remoteStreamingStatus').textContent.includes(needle);
      };
      const ok=[
        check({...base,installed:true,serviceState:'unconfigured',configured:false,paired:false,hostConfigured:false},
          'Configure Remote Streaming',false,'Select Configure to prepare it'),
        check({...base,installed:true,serviceState:'unpaired',configured:false,paired:false,hostConfigured:true},
          'Finish Streaming Setup',false,'Select Finish Streaming Setup to continue'),
        check({...base,installed:true,serviceState:'paired',configured:true,paired:true,hostConfigured:true},
          'Verify Sunshine Setup',false,'Remote Streaming is ready'),
        check({...base,installed:false,serviceState:'unavailable',configured:false,paired:false,
          serviceMessage:'Sunshine is missing or waiting for a reboot.'},
          'Sunshine Unavailable',true,'missing or waiting for a reboot'),
      ];
      remoteConnection.streaming={...base,installed:true,serviceState:'paired',configured:true,paired:true,hostConfigured:true};
      remoteStreamingError='Streaming setup failed. Retry after checking access.';
      renderRemoteStreaming();
      ok.push(document.querySelector('#remoteStreamingSetup').textContent==='Retry Sunshine Setup' &&
        !document.querySelector('#remoteStreamingSetup').disabled &&
        document.querySelector('#remoteStreamingStatus').textContent==='Streaming setup failed. Retry after checking access.' &&
        document.querySelector('#remoteStreamingServiceNote').textContent.includes('Remote Streaming access') &&
        document.querySelector('#remoteStreamingServiceNote').textContent.includes('Paired Devices'));
      remoteStreamingError='';remoteConnection.streaming=base;renderRemoteStreaming();
      return ok.every(Boolean);
    })()""") == 'true'
    run("document.querySelector('[data-tab=remote-connections]').click();certificateSupportState='missing';return true;")
    run("await refreshRemote();return true;")
    assert run("return document.querySelector('#remoteAutomatic').hidden") == 'true'
    run("document.querySelector('#remoteConfigureHttps').click();return true;")
    wait_for(lambda: run("return certificateSupportState==='restart'&&!remoteCertificateInstalling") == 'true')
    assert run("return document.querySelector('#remoteAutomatic').hidden && document.querySelector('#remoteConfigureHttps').disabled && fixtureHttpsDraft.requested") == 'true'
    # Simulate the next boot. Opening Connections resumes the previous setup.
    run("fixtureHttpsDraft={requested:true,provider:'duckdns',hostname:'fixture',suffix:'duckdns.org',manageDns:false,interface:document.querySelector('#remoteHttpsNetwork').value};certificateSupportState='ready';remoteSetupRequested=false;remoteSetupDraftLoaded=false;remoteDnsEdited=false;await refreshRemote();return true;")
    wait_for(lambda: run("return !document.querySelector('#remoteAutomatic').hidden && document.querySelector('#remoteAutomatic').open") == 'true')
    assert run("return [...document.querySelector('#remoteProvider').options].map(option=>[option.value,option.textContent]).filter(([value,label])=>value==='hetzner'&&label==='Hetzner'||value==='gandiv5'&&label==='Gandi LiveDNS').length===2") == 'true'
    assert run("return document.querySelector('#remoteDnsToken').closest('label').textContent.trim()") == 'DNS API token'
    assert run("return document.querySelector('#remoteDnsName').value==='fixture' && !document.querySelector('#remoteManageDns').checked && !document.querySelector('#remoteDnsToken').value") == 'true'
    wait_for(lambda: run("return document.querySelector('#remoteGeneratedUrl').textContent") == 'https://fixture.duckdns.org:8766')
    assert run("return document.querySelector('#remoteProvision').disabled") == 'true'
    run("document.querySelector('#remoteAgreement').click();document.querySelector('#remoteAgreementLink').click();return true;")
    assert run("return document.querySelector('#remoteProvision').disabled") == 'false'
    assert run("return requests.includes('/api/lan/remote/agreement')") == 'true'
    run("""
      document.querySelector('#remoteDnsToken').value = 'fixture-token-not-in-operation-log';
      document.querySelector('#remoteDnsToken').dispatchEvent(new Event('input'));
      document.querySelector('#remoteProvision').click();
      return true;
    """)
    wait_for(lambda: 'Waiting for DNS propagation' in run("return document.querySelector('#operationLog').textContent"))
    assert run("return document.querySelector('#remoteProvision').disabled") == 'true'
    run("certificateRunning=false;return true;")
    wait_for(lambda: 'timed out' in run("return document.querySelector('#remoteProvisionStatus').textContent"))
    assert 'fixture-token' not in run("return document.querySelector('#operationLog').textContent")
    run("document.querySelector('#remoteAgreement').click();return true;")
    assert run("return !document.querySelector('#remoteProvision').disabled") == 'true'
    run("""
      const provider = document.querySelector('#remoteProvider');
      const domain = document.querySelector('#remoteDnsName');
      provider.value = 'desec';
      provider.dispatchEvent(new Event('change'));
      domain.value = 'fixture';
      domain.dispatchEvent(new Event('input'));
      return true;
    """)
    wait_for(lambda: run("return document.querySelector('#remoteGeneratedUrl').textContent") == 'https://fixture.dedyn.io:8766')
    assert run("return document.querySelector('#remoteSuffixField').hidden") == 'false'
    run("""
      const domain = document.querySelector('#remoteDnsName');
      domain.value = 'https://Staging.Example.NET:443/';
      domain.dispatchEvent(new Event('input'));
      return true;
    """)
    wait_for(lambda: run("return document.querySelector('#remoteGeneratedUrl').textContent") == 'https://staging.example.net:8766')
    assert run("return document.querySelector('#remoteSuffix').value") == ''
    run("""
      failHostnamePreview = true;
      document.querySelector('#remoteDnsName').dispatchEvent(new Event('input'));
      return true;
    """)
    wait_for(lambda: run("return document.querySelector('#remoteDnsPreviewError').hidden") == 'false')
    assert run("return document.querySelector('#remoteProvision').disabled") == 'true'
    run("""
      failHostnamePreview = false;
      document.querySelector('#remoteDnsName').dispatchEvent(new Event('input'));
      return true;
    """)
    wait_for(lambda: run("return document.querySelector('#remoteGeneratedUrl').textContent") == 'https://staging.example.net:8766')
    assert run("return document.querySelector('#remoteDnsPreviewError').hidden") == 'true'
    run("document.querySelector('[data-tab=remote-paired]').click();document.querySelector('#remotePairToggle').click();document.querySelector('#remotePairConnection').value='https';document.querySelector('#remotePairConnection').dispatchEvent(new Event('change'));document.querySelector('#remoteAdvanced').open=true;document.querySelector('#remoteCustom').checked=false;document.querySelector('#remoteInvite').click();return true;")
    wait_for(lambda: run("return document.querySelector('#remoteCode').value.length") == '43')
    assert run("return invitePermission.configuration && invitePermission['file-transfer'] && !invitePermission.custom") == 'true'
    assert run("return !document.querySelector('#remoteCopyCode').disabled && !document.querySelector('#openFileTransfer')") == 'true'
    assert run(r"""const values=[];Object.defineProperty(navigator,'clipboard',{configurable:true,value:{writeText:async value=>values.push(value)}});
      await document.querySelector('#remoteCopyLink').onclick();await document.querySelector('#remoteCopyCode').onclick();
      return values[0]===document.querySelector('#remoteLink').value&&values[1]===document.querySelector('#remoteCode').value;""") == 'true'
    assert run("return document.querySelector('#remoteQr').hidden") == 'false'
    assert run("const qr=document.querySelector('#remoteQr');return qr.getContext('2d').getImageData(25,25,1,1).data[0]") == '0'
    run('bcmCompanion.ask=async()=>true;' + leave)
    assert run("return document.querySelector('#remoteCode').value.length") == '0'
    assert run("return document.querySelector('#remoteQr').hidden") == 'true'
    assert run("return !document.querySelector('#remoteAdvanced').open") == 'true'
    assert run("return requests.filter(item=>item==='cancel-invite').length") == '1'
    run(open_remote)
    assert run("return !document.querySelector('#remoteAgreement').checked && !document.querySelector('#remoteDnsToken').value") == 'true'
    run("delayInvitation=true;document.querySelector('#remoteInvite').click();return true;")
    run(leave)
    wait_for(lambda: run("return requests.filter(item=>item==='cancel-invite').length") == '2')
    assert run("return document.querySelector('#remoteCode').value.length") == '0'
    run("""
      document.querySelector('[data-tab=controllers]').click();
      return true;
    """)
    wait_for(lambda: 'Via USB hub' in run("return document.querySelector('#wakeControllerRows').textContent"))
    wait_for(lambda: run("return !!document.querySelector('[data-device-id=usb-fixture] [data-device-battery]') && document.querySelector('[data-device-id=usb-fixture] [data-device-battery]').textContent.includes('72%')") == 'true')
    assert run("return currentTab === 'controller-devices' && document.querySelector('#controller-devices').classList.contains('visible') && document.querySelector('#tab-controller-devices').getAttribute('aria-selected') === 'true'") == 'true'
    assert run("return document.querySelector('#controllerBatteryPanel').hidden === true && document.querySelector('#controllerDetected').tagName === 'SECTION' && document.querySelector('#controllerWake').tagName === 'SECTION'") == 'true'
    assert run("""return document.querySelectorAll('#controller-devices .classification-note').length === 1 &&
      document.querySelector('#controller-devices .classification-note').textContent.includes('Changing a classification does not enable wake') &&
      ![...document.querySelectorAll('#detectedControllerRows .device-row')].some(row=>row.textContent.includes('Changing a classification does not enable wake'));""") == 'true'
    assert run("""const fixture=document.createElement('div'),page=document.createElement('section'),host=document.createElement('div');
      fixture.style.cssText='position:fixed;left:0;top:0;container-type:inline-size;visibility:hidden';
      page.id='automation';fixture.append(page);page.append(host);document.body.append(fixture);
      try{
        const items=Array.from({length:42},(_,i)=>({id:'item'+i,name:'VeryLongApplication'.repeat(7)+i,
          kind:'launch',enabled:true,local:true,registered:true,steps:[],app:'app'+i}));
        const request=async()=>({items,apps:[],actions:[],zone:'UTC',events:{}});
        await bcmCompanion.actions(host,request,'launch',true);
        for(const [width,columns] of [[1200,2],[365,1]]){
          fixture.style.width=width+'px';
          const rows=host.querySelectorAll('.saved-app-results .automation-entry');
          if(rows.length!==42||rows[0].scrollWidth>rows[0].clientWidth+1||
             (rows[0].offsetTop===rows[1].offsetTop)!==(columns===2))throw Error('App columns '+width);
        }
        await bcmCompanion.actions(host,request,'schedule',true);
        [...host.querySelectorAll('button')].find(b=>b.textContent==='Add schedule').click();
        const date=host.querySelector('input[type=date]'),time=host.querySelector('input[placeholder="HH:MM"]');
        if(!date||!time||date.getBoundingClientRect().bottom>time.getBoundingClientRect().top)return false;
        fixture.style.width='1200px';
        return Math.abs(date.getBoundingClientRect().top-time.getBoundingClientRect().top)<6&&date.getBoundingClientRect().right<=time.getBoundingClientRect().left;
      }finally{fixture.remove();}""")=='true'
    for device_width,columns in [(2300,2),(760,1),(1180,1)]:
        window.set_default_size(device_width,900)
        wait_for(lambda:run("return innerWidth")==str(device_width))
        assert run("""const list=document.querySelector('#detectedDevices');
          const cats=[...list.querySelectorAll('.wake-category:not([hidden])')];
          const bounds=c=>c.querySelector('summary').getBoundingClientRect();
          if(cats.length<2||cats.some(c=>c.open!==(c.id!=='detectedOtherDevices')||bounds(c).height<38||
            Math.abs(bounds(c).height-bounds(cats[0]).height)>1||getComputedStyle(c).borderTopWidth!=='1px')||
            document.documentElement.scrollWidth>innerWidth)throw Error('Device categories at '+innerWidth);
          return cats.filter(c=>bounds(c).top===bounds(cats[0]).top).length;""")=='1'
        assert run("""const group=document.querySelector('#detectedCategoryControllers');
          const summary=group.querySelector('summary');
          if(!group.open)return false;
          const rows=[...group.querySelectorAll('.device-row')];
          const count=rows.filter(row=>row.offsetTop===rows[0].offsetTop).length;
          const fits=group.scrollWidth<=group.clientWidth+1&&rows.every(row=>row.scrollWidth<=row.clientWidth+1);
          if(rows.some(row=>getComputedStyle(row).backgroundColor===getComputedStyle(row.parentElement).backgroundColor))
            throw Error('Device cards blend into category');
          return fits&&count;""")==str(columns)

    assert run("""const rows=[...document.querySelectorAll('#detectedControllerRows .device-row')];
      const details=document.querySelectorAll('#detectedControllerRows details.device-detail');
      const selects=[...document.querySelectorAll('#detectedControllerRows [data-wake-classify]')].map(el=>el.getBoundingClientRect());
      return rows.length === 2 && rows.every(row=>row.dataset.deviceId && row.querySelector('.device-row-main .device-row-name strong') && row.querySelector('[data-device-connection]') && row.querySelector('[data-device-state]') && row.querySelector('[data-device-classification]') && row.querySelector('[data-wake-classify]') && row.querySelector('[data-device-details-toggle]') && row.querySelector('[data-device-details-toggle]').getAttribute('aria-expanded') === 'false' &&
          row.querySelectorAll('details.device-detail').length === 1 &&
          row.querySelector('details.device-detail > summary') !== null &&
          row.querySelector('[data-device-detail-section=technical]') && row.querySelector('[data-device-detail-section=adapter]') && row.querySelector('[data-device-detail-section=classification]')) &&
        details.length === 2 && [...details].every(item=>!item.open) &&
        selects.length === 2 && selects.every(rect=>Math.abs(rect.left-selects[0].left)<2 && Math.abs(rect.width-selects[0].width)<2) &&
        document.querySelectorAll('#controller-devices [data-wake-classify]').length === 4 &&
        document.querySelector('#detectedOtherDevices').tagName === 'DETAILS' && !document.querySelector('#detectedOtherDevices').open &&
        document.querySelector('#detectedOtherDevices').hidden === false &&
        document.querySelector('#detectedOtherDevices summary').textContent.includes('Uncategorized') &&
        document.querySelector('#detectedOtherCount').textContent === '(2)';""") == 'true'
    assert run("""const row=document.querySelector('[data-device-id=usb-fixture]');
      const bt=document.querySelector('[data-device-id=bt-fixture]');
      const audio=row.querySelector('[data-device-detail-section=audio]');
      const technical=row.querySelector('[data-device-detail-section=technical]');
      return row.querySelector('[data-device-connection]').textContent === 'USB' &&
        row.querySelector('[data-device-state]').textContent === 'Connected' &&
        row.querySelector('[data-device-classification]').textContent.includes('Effective: Controller') &&
        row.querySelector('[data-device-battery]').textContent.includes('72%') &&
        row.querySelector('[data-wake-rename]') && row.querySelector('[data-wake-rename]').getAttribute('aria-label').startsWith('Rename ') &&
        audio && audio.tagName === 'DETAILS' && !audio.open &&
        audio.querySelector('[data-controller-audio=usb-fixture]') !== null &&
        !audio.querySelector('[data-controller-audio=usb-fixture]').checked &&
        technical && technical.tagName === 'DETAILS' && !technical.open &&
        row.querySelector('[data-device-detail-section=adapter]').tagName === 'DETAILS' && !row.querySelector('[data-device-detail-section=adapter]').open &&
        row.querySelector('[data-device-detail-section=classification]').tagName === 'DETAILS' && !row.querySelector('[data-device-detail-section=classification]').open &&
        !bt.querySelector('[data-controller-audio]') &&
        bt.querySelector('[data-device-detail-section=audio]').textContent.includes('DualShock 4 audio output is available over USB only (not supported over Bluetooth on Linux).') &&
        !document.querySelector('[data-device-id=generic-fixture] [data-device-battery]');""") == 'true'
    assert run("return document.querySelectorAll('#detectedOtherDevices [data-controller-audio]').length === 0") == 'true'
    assert run("""const row=document.querySelector('[data-device-id=usb-fixture]');
      const header=row.querySelector('.device-row-main'), details=row.querySelector('details.device-detail');
      const before=header.getBoundingClientRect(), toggle=row.querySelector('[data-device-details-toggle]');
      toggle.click();
      const after=header.getBoundingClientRect(), dr=details.getBoundingClientRect(), rr=row.getBoundingClientRect();
      if (!details.open || toggle.getAttribute('aria-expanded') !== 'true') throw Error('Details did not open from header');
      if (Math.abs(before.left-after.left)>1 || Math.abs(before.width-after.width)>1 || Math.abs(before.height-after.height)>1)
        throw Error('Expanding details changed header geometry');
      if (dr.top < after.bottom - 1 || Math.abs(dr.width - after.width) > 3 || Math.abs(dr.left - after.left) > 3)
        throw Error('Details are not full width below header');
      row.querySelector('[data-controller-audio=usb-fixture]').click();
      return true;""") == 'true'
    wait_for(lambda: run("return audioRequests.length === 1 && audioRequests[0].id === 'usb-fixture' && audioRequests[0].enabled === true && document.querySelector('[data-controller-audio=usb-fixture]').checked") == 'true')
    run("""document.querySelector('[data-device-id=usb-fixture] [data-controller-audio=usb-fixture]').click();return true;""")
    wait_for(lambda: run("return audioRequests.length === 2 && audioRequests[1].enabled === false && !document.querySelector('[data-controller-audio=usb-fixture]').checked") == 'true')
    run("""extraWakeDevices=[{id:'bt-audio-fixture',name:'DualSense Wireless Controller',state:'Disabled',connection:'Bluetooth',present:true,classification:'Controller',manualClassification:false,automaticClassification:'Controller',names:[],enabled:false,canToggle:true,canRetry:true,canClassify:true,audio:{supported:true,available:true,enabled:false,outputTarget:'auto',transport:'bluetooth',mode:'bluetooth_hid',sink_name:'bcm_dualsense_bt_020000000101',note:'Routes audio output (3.5 mm headphone jack or built-in speaker) over Bluetooth through a managed PipeWire output, without blocking gamepad input.'},diagnostic:'',canTest:false,gameModeEnabled:true}];
      document.querySelector('#detectedRefresh').click();return true;""")
    wait_for(lambda: run("return document.querySelectorAll('#detectedControllerRows .device-row').length === 3 && !!document.querySelector('[data-device-id=bt-audio-fixture] [data-controller-audio=bt-audio-fixture]')") == 'true')
    assert run("""const btRow=document.querySelector('[data-device-id=bt-audio-fixture]');
      const section=btRow.querySelector('[data-device-detail-section=audio]');
      return section.textContent.includes('3.5 mm headphone jack') && section.textContent.includes('without blocking gamepad input') &&
        !section.querySelector('[data-controller-audio]').checked &&
        !section.querySelector('[data-controller-audio-target]') &&
        !section.querySelector('[data-controller-mic]') &&
        !section.querySelector('[data-controller-mic-source]') &&
        !section.querySelector('[data-controller-mute-sync]') &&
        !section.querySelector('.device-audio-demux-note');""") == 'true'
    run("""const row=document.querySelector('[data-device-id=bt-audio-fixture]');
      row.querySelector('[data-device-details-toggle]').click();
      row.querySelector('[data-controller-audio=bt-audio-fixture]').click();return true;""")
    wait_for(lambda: run("return audioRequests.length === 3 && audioRequests[2].id === 'bt-audio-fixture' && audioRequests[2].enabled === true && document.querySelector('[data-controller-audio=bt-audio-fixture]').checked && !!document.querySelector('[data-controller-audio-target=bt-audio-fixture]')") == 'true')
    run("""const sel=document.querySelector('[data-controller-audio-target=bt-audio-fixture]');
      sel.value='speaker';sel.dispatchEvent(new Event('change',{bubbles:true}));return true;""")
    wait_for(lambda: run("return audioRequests.length === 4 && audioRequests[3].outputTarget === 'speaker' && document.querySelector('[data-controller-audio-target=bt-audio-fixture]').value === 'speaker'") == 'true')
    run("extraWakeDevices=[];document.querySelector('#detectedRefresh').click();return true;")
    wait_for(lambda: run("return document.querySelectorAll('#detectedControllerRows .device-row').length === 2") == 'true')
    run("await new Promise(resolve=>setTimeout(resolve,0));return true;")
    assert run("return document.querySelector('[data-device-id=usb-fixture] > details.device-detail').open") == 'true'
    run("await loadWakeDevices();await new Promise(resolve=>setTimeout(resolve,0));return true;")
    assert run("return document.querySelector('[data-device-id=usb-fixture] > details.device-detail').open && document.querySelector('[data-device-id=usb-fixture] [data-device-details-toggle]').getAttribute('aria-expanded') === 'true'") == 'true'
    run("const row=document.querySelector('[data-device-id=usb-fixture]');row.querySelector('[data-device-details-toggle]').click();await new Promise(resolve=>setTimeout(resolve,0));return !row.querySelector('details.device-detail').open;")
    assert run("return !document.querySelector('[data-device-id=usb-fixture] > details.device-detail').open && document.querySelector('[data-device-id=usb-fixture] [data-device-details-toggle]').getAttribute('aria-expanded') === 'false'") == 'true'
    run("await loadWakeDevices();await new Promise(resolve=>setTimeout(resolve,0));return true;")
    assert run("return !document.querySelector('[data-device-id=usb-fixture] > details.device-detail').open") == 'true'
    run("""const row=document.querySelector('[data-device-id=usb-fixture]');
      row.querySelector('[data-device-details-toggle]').click();
      const technical=row.querySelector('[data-device-detail-section=technical]');
      technical.querySelector('summary').click();
      row.querySelector('[data-device-detail-section=audio] summary').click();
      await new Promise(resolve=>setTimeout(resolve,0));
      return row.querySelector('details.device-detail').open && technical.open &&
        row.querySelector('[data-device-detail-section=audio]').open &&
        !row.querySelector('[data-device-detail-section=adapter]').open;""")
    assert run("return document.querySelector('[data-device-id=usb-fixture] > details.device-detail').open && document.querySelector('[data-device-id=usb-fixture] [data-device-detail-section=technical]').open") == 'true'
    run("await loadWakeDevices();await new Promise(resolve=>setTimeout(resolve,0));return true;")
    assert run("""const row=document.querySelector('[data-device-id=usb-fixture]');
      return row.querySelector('details.device-detail').open &&
        row.querySelector('[data-device-detail-section=technical]').open &&
        row.querySelector('[data-device-detail-section=audio]').open &&
        !row.querySelector('[data-device-detail-section=classification]').open;""") == 'true'
    run("""const row=document.querySelector('[data-device-id=usb-fixture]');
      row.querySelector('[data-device-details-toggle]').click();
      row.querySelector('[data-device-detail-section=technical] summary').click();
      row.querySelector('[data-device-detail-section=audio] summary').click();
      await new Promise(resolve=>setTimeout(resolve,0));
      return !row.querySelector('details.device-detail').open &&
        !row.querySelector('[data-device-detail-section=technical]').open &&
        !row.querySelector('[data-device-detail-section=audio]').open;""")
    run("await loadWakeDevices();await new Promise(resolve=>setTimeout(resolve,0));return true;")
    assert run("""const row=document.querySelector('[data-device-id=usb-fixture]');
      return !row.querySelector('details.device-detail').open &&
        !row.querySelector('[data-device-detail-section=technical]').open &&
        !row.querySelector('[data-device-detail-section=audio]').open;""") == 'true'
    run("""const row=document.querySelector('[data-device-id=usb-fixture]');
      row.querySelector('[data-device-details-toggle]').click();
      await new Promise(resolve=>setTimeout(resolve,0));
      return row.querySelector('details.device-detail').open;""")
    run("""extraWakeDevices=[{id:'usb-fixture-copy',name:'Fixture wireless controller',state:'Disabled for this controller',connection:'Wireless receiver',location:'1-2.4.4',present:true,
      classification:'Controller',manualClassification:false,automaticClassification:'Controller',names:[],enabled:false,canToggle:true,canRetry:true,canClassify:true,
      audio:{supported:false,available:false,enabled:false,note:''},diagnostic:'Fixture duplicate receiver.',canTest:false,gameModeEnabled:false}];
      document.querySelector('#detectedRefresh').click();return true;""")
    wait_for(lambda: run("return document.querySelectorAll('#detectedControllerRows .device-row').length === 3") == 'true')
    assert run("""const rows=[...document.querySelectorAll('#detectedControllerRows .device-row')].filter(row=>row.querySelector('.device-row-name strong').textContent === 'Fixture wireless controller');
      const ids=rows.map(row=>row.dataset.deviceId);
      return rows.length === 2 && new Set(ids).size === 2 && rows.every(row=>row.querySelector('.device-identity-line').textContent.includes('ID')) &&
        document.querySelector('[data-device-id=usb-fixture-copy] [data-device-role]').textContent === 'Wireless receiver' &&
        document.querySelector('[data-device-id=usb-fixture] [data-device-battery]').textContent.includes('72%') &&
        !document.querySelector('[data-device-id=usb-fixture-copy] [data-device-battery]');""") == 'true'
    assert run('''const saved=lastWakePayload;
      const receiver={...extraWakeDevices[0],name:'Puck',steamReceiver:true};
      const linked={...saved.devices.find(row=>row.id==='usb-fixture'),connection:'Wireless',receiverId:receiver.id};
      renderDetectedDevices({...saved,devices:[linked,receiver]});
      const family=document.querySelector('#detectedControllerRows .controller-family');
      const grouped=family?.querySelector('[data-device-id=usb-fixture] meter')?.value===72 &&
        family.querySelector('.receiver-settings [data-device-id=usb-fixture-copy]') &&
        document.querySelector('#detectedCount').textContent==='1 controller';
      renderDetectedDevices({...saved,devices:[receiver]});
      const card=document.querySelector('#detectedControllerRows .controller-family');
      const receiverDetails=card.querySelector('.receiver-settings'),height=card.offsetHeight;
      if(receiverDetails.open||getComputedStyle(card).borderTopWidth!=='1px'||!card.querySelector('.badge.neutral').textContent.includes('Disconnected'))return false;
      receiverDetails.open=true;
      const standby=card.offsetHeight>height&&document.querySelector('#detectedCount').textContent==='0 controllers' &&
        document.querySelector('.receiver-settings summary').textContent.includes('Connected');
      renderDetectedDevices(saved);
      return grouped&&standby;''') == 'true'
    run("""extraWakeDevices=[];document.querySelector('#detectedRefresh').click();return true;""")
    wait_for(lambda: run("return document.querySelectorAll('#detectedControllerRows .device-row').length === 2 && !!document.querySelector('[data-device-id=usb-fixture] [data-device-battery]')") == 'true')
    run("document.querySelector('#detectedOtherDevices summary').click();return true;")
    assert run('''const btns=[...document.querySelectorAll('#detectedDeviceFilters [data-device-filter]')];
      const all=document.querySelectorAll('#detectedControllerRows .device-row').length;
      btns.find(b=>b.dataset.deviceFilter==='wake').click();
      const wakeRows=document.querySelectorAll('#detectedControllerRows .device-row').length;
      btns.find(b=>b.dataset.deviceFilter==='connected').click();
      const connRows=document.querySelectorAll('#detectedControllerRows .device-row').length;
      btns.find(b=>b.dataset.deviceFilter==='all').click();
      const restored=document.querySelectorAll('#detectedControllerRows .device-row').length;
      return btns.length===3 && all===2 && wakeRows>=1 && wakeRows<=all && connRows<=all && restored===all &&
        btns.find(b=>b.dataset.deviceFilter==='all').getAttribute('aria-pressed')==='true';''') == 'true'
    assert run("""const other=document.querySelector('#detectedOtherDevices').innerText;
      return other.includes('Fixture keyboard') && other.includes('Fixture receiver') &&
        document.querySelector('#detectedOtherDevices').open &&
        [...document.querySelectorAll('#controller-devices select option')].some(option=>option.textContent==='Mouse') &&
        ![...document.querySelectorAll('#controller-devices select option')].some(option=>option.textContent.includes('Not a Controller')) &&
        document.querySelectorAll('#detectedOtherDevices [data-wake-toggle],#detectedOtherDevices [data-wake-session]').length === 0;""") == 'true'
    assert run("return document.querySelector('#wakeCount').textContent === 'Enabled · 1 of 2 wake sources' && !document.querySelector('#wakeModeSummary')") == 'true'
    run("document.querySelector('[data-tab=controller-wake]').click();return true;")
    assert run("""return currentTab === 'controller-wake' && document.querySelector('#controller-wake').classList.contains('visible') &&
      document.querySelector('#tab-controller-wake').getAttribute('aria-selected') === 'true' &&
      window.scrollY === 0;""") == 'true'
    assert run("""return !document.querySelector('#wakeGameMode,#wakeAllowedControllers') &&
        !!document.querySelector('#controller-wake #wakeRefresh') &&
        document.querySelector('#wakeAdvanced').tagName === 'DETAILS' && !document.querySelector('#wakeAdvanced').open &&
        document.querySelector('#wakeAdvanced summary').textContent.includes('Advanced Wake Settings') &&
        document.querySelector('#wakeAdvanced').querySelector('#wakeAdapters') !== null &&
        document.querySelector('#wakeAdvanced').querySelector('#wakeSleep') !== null &&
        document.querySelector('#wakeAdvanced').querySelector('#wakeDiagnostics') !== null;""") == 'true'
    assert run("""const head=document.querySelector('.wake-table-head').textContent;
      const rows=[...document.querySelectorAll('#wakeControllerRows .wake-row')];
      return head.includes('Device') && head.includes('Connection status') && head.includes('Enable Wake') &&
        rows.length === 2 && rows.every(row=>row.querySelector('.wake-row-status') && row.querySelector('[data-wake-toggle]') && row.querySelector('details[data-options]')) &&
        !document.querySelector('[data-wake-session]') &&
        rows.every(row=>!row.querySelector('details[data-options]').open) &&
        document.querySelector('[data-wake-device=usb-fixture] .wake-row-toggle [data-wake-test]').offsetWidth > 0 &&
        document.querySelector('[data-wake-device=usb-fixture] details[data-options=usb-fixture]').querySelector('[data-wake-retry]') !== null &&
        document.querySelector('[data-wake-device=usb-fixture] details[data-options=usb-fixture]').querySelector('[data-wake-restore]') !== null &&
        document.querySelector('[data-wake-device=usb-fixture] details[data-options=usb-fixture]').querySelector('[data-wake-remove]') !== null &&
        document.querySelectorAll('#wakeControllerRows [data-wake-rename]').length === 0 &&
        !document.querySelector('#wakeDevices').textContent.includes('audio output') &&
        !document.querySelector('#wakeDevices').textContent.includes('headphone jack') &&
        document.querySelector('[data-wake-device=usb-fixture] details[data-options=usb-fixture]').textContent.includes('USB hub · USB hub fixture · 1-2.4');""") == 'true'
    assert run("return document.querySelector('#wakeDevices').textContent.includes('Via USB hub') && !document.querySelector('#wakeDevices').textContent.includes('Fixture keyboard')") == 'true'
    run("document.querySelector('[data-wake-device=usb-fixture] details[data-options=usb-fixture] summary').click();return true;")
    assert run("return document.querySelector('[data-wake-device=usb-fixture] details[data-options=usb-fixture]').open && document.querySelector('[data-wake-device=usb-fixture]').innerText.includes('Verify Wake')") == 'true'
    run("document.querySelector('[data-wake-toggle=usb-fixture]').click();return true;")
    wait_for(lambda: 'Disabled for this controller' in run("return document.querySelector('#wakeControllerRows').textContent"))
    assert run("return wakeRequests[0].id === 'usb-fixture' && wakeRequests[0].action === 'disable' && document.querySelector('#wakeCount').textContent === 'Disabled · 0 of 2 wake sources'") == 'true'
    assert 'hub may still wake the PC' in run("return document.querySelector('#wakeControllerRows').textContent")
    run("document.querySelector('[data-wake-toggle=usb-fixture]').click();return true;")
    wait_for(lambda: run("return document.querySelector('[data-wake-toggle=usb-fixture]').checked") == 'true')
    run("document.querySelector('[data-wake-test]').click();return true;")
    wait_for(lambda: 'Test ready' in run("return document.querySelector('#wakeDevices').textContent"))
    assert run("return !document.querySelector('#detectedOtherDevices').open") == 'true'
    assert run("return wakeRequests[2].action") == 'test'
    run("wakeTest='verified';document.querySelector('#wakeRefresh').click();return true;")
    wait_for(lambda: 'Game Mode confirmed' in run("return document.querySelector('#wakeDevices').textContent"))
    run("wakeGameModeResult='returned';document.querySelector('#wakeRefresh').click();return true;")
    wait_for(lambda: 'Returned to Desktop Mode during startup' in run("return document.querySelector('#wakeDevices').textContent"))
    run("""document.querySelector('[data-tab=controller-devices]').click();return true;""")
    assert run("""return currentTab==='controller-devices' &&
      !document.querySelector('#detectedOtherDevices').open &&
      [...document.querySelectorAll('#detectedControllerRows details.device-detail')].every(item=>!item.open);""") == 'true'
    run("""
      bcmCompanion.ask = async () => 'Living Room DS4';
      document.querySelector('[data-device-id=bt-fixture] [data-wake-rename]').click();
      return true;
    """)
    wait_for(lambda: run("return document.querySelector('[data-device-id=bt-fixture] .device-row-name strong').textContent === 'Living Room DS4' && document.querySelector('#wakeControllerRows').textContent.includes('Living Room DS4')") == 'true')
    assert run("""const row=document.querySelector('[data-device-id=bt-fixture]');
      return row.querySelector('.device-identity-line').textContent.includes('Detected as Wireless Controller') &&
        row.querySelector('[data-device-detail-section=technical]').textContent.includes('Wireless Controller') &&
        !document.querySelector('#wakeControllerRows [data-wake-rename]');""") == 'true'
    run("document.querySelector('[data-tab=controller-wake]').click();return true;")
    assert run("return !!document.querySelector('[data-wake-reconnect]') === false") == 'true'
    run("document.querySelector('[data-wake-retry=usb-fixture]').click();return true;")
    wait_for(lambda: run("return wakeRequests.some(request=>request.action==='retry')") == 'true')
    wait_for(lambda: run("return !document.querySelector('[data-wake-remove=usb-fixture]').disabled") == 'true')
    run("document.querySelector('[data-wake-remove=usb-fixture]').click();return true;")
    wait_for(lambda: run("return wakeRemoved&&!document.querySelector('[data-wake-retry=usb-fixture]')") == 'true')
    run("document.querySelector('[data-tab=controller-devices]').click();return true;")
    run("""
      const select = document.querySelector('[data-wake-classify="generic-fixture"]');
      select.value = 'Controller';
      select.dispatchEvent(new Event('change',{bubbles:true}));
      return true;
    """)
    wait_for(lambda: run("return wakeRequests.some(request=>request.action==='classify'&&request.id==='generic-fixture'&&request.name==='Controller')&&document.querySelector('#wakeControllerRows').textContent.includes('Fixture keyboard')") == 'true')
    wait_for(lambda: run("return document.querySelector('#controllerBatteryPanel').hidden&&document.querySelector('[data-device-id=generic-fixture] [data-device-battery]').textContent.includes('80%')") == 'true')
    assert run("return wakeRequests.some(request=>request.action==='classify')&&!wakeRequests.some(request=>request.id==='generic-fixture'&&['enable','disable'].includes(request.action))") == 'true'
    run("""fixtureBatteries['unassociated-fixture']={name:'Orphan Controller',capacity:14,status:'Discharging',model:'',unassociated:true};
      await loadState();await loadWakeDevices();return true;""")
    wait_for(lambda: run("return !document.querySelector('#controllerBatteryPanel').hidden && document.querySelector('#controllerBatteries').textContent.includes('Orphan Controller') && document.querySelector('#controllerBatteries').textContent.includes('Low battery') && document.querySelector('#controllerBatteries [data-unassociated-battery]')!==null") == 'true')
    assert run("return !document.querySelector('[data-device-id=generic-fixture] [data-device-battery]').textContent.includes('14%')") == 'true'
    run("""delete fixtureBatteries['unassociated-fixture'];
      wakeRemoved=false;fixtureBatteries['usb-fixture'].capacity=12;fixtureBatteries['usb-fixture'].status='Discharging';
      await loadState();await loadWakeDevices();return true;""")
    wait_for(lambda: run("return document.querySelector('[data-device-id=usb-fixture] [data-device-battery]').textContent.includes('12%') && document.querySelector('[data-device-id=usb-fixture] [data-device-battery]').textContent.includes('Low battery') && document.querySelector('[data-device-id=usb-fixture] [data-device-battery]').dataset.batteryLow === '1' && document.querySelector('#controllerBatteryPanel').hidden") == 'true')
    run("""fixtureBatteries['usb-fixture'].capacity=72;fixtureBatteries['usb-fixture'].status='Discharging';
      wakeRemoved=true;await loadState();await loadWakeDevices();return true;""")
    run("""
      const select = document.querySelector('[data-wake-classify="generic-fixture"]');
      select.value = 'Keyboard';
      select.dispatchEvent(new Event('change',{bubbles:true}));
      return true;
    """)
    wait_for(lambda: run("return controllerOverrides['generic-fixture']==='Keyboard'&&document.querySelector('#wakeControllerRows').textContent.includes('Fixture keyboard')&&!document.querySelector('#controllerBatteries').textContent.includes('Fixture keyboard')&&!document.querySelector('[data-device-id=generic-fixture] [data-device-battery]')") == 'true')
    run("document.querySelector('[data-tab=controller-wake]').click();document.querySelector('#wakeAdvanced').open=true;return true;")
    assert run("return document.querySelector('#wakeAdvanced').open") == 'true'
    run("document.querySelector('[data-setup-scan]').click();return true;")
    wait_for(lambda: run("return scanMs===160 && !document.querySelector('[data-setup-scan]') && !!document.querySelector('[data-interval]')") == 'true')
    run("document.querySelector('#wakeAdapterRows details').open=true;document.querySelector('[data-interval]').value='240';document.querySelector('[data-apply-scan]').click();return true;")
    wait_for(lambda: run("return scanMs===240 && document.querySelector('#wakeAdapterRows details').open && !document.querySelector('[data-reset-scan]').disabled") == 'true')
    run("document.querySelector('[data-reset-scan]').click();return true;")
    wait_for(lambda: run("return scanMs===160 && document.querySelector('[data-interval]').value==='160'") == 'true')
    run("document.querySelector('#operationClose').click();return true;")
    assert run("return document.querySelector('#operationResult').hidden") == 'true'
    run("document.querySelector('[data-tab=controller-mappings]').click();return true;")
    wait_for(lambda: run("return document.querySelectorAll('#controllerRows details[data-crow]').length > 0 && !!document.querySelector('#controllerSinglePreview [data-reference-section]')") == 'true')
    assert run("""return currentTab === 'controller-mappings' && document.querySelector('#controller-mappings').classList.contains('visible') &&
      !document.querySelector('#controllerMappings').hidden && document.querySelector('#controllerMappingHelp').hidden &&
      document.querySelector('#controllerSelect').options.length === 4 && document.querySelector('#controllerPreferred').options.length === 4 &&
      document.querySelector('label[for=controllerSelect]').textContent.includes('Controller (used for editing mappings)') &&
      document.querySelector('label[for=controllerPreferred]').textContent.includes('Preferred Controller (default in Decky and quick selection)') &&
      document.querySelector('#controllerMappings').textContent.includes('Preferred Controller only sets the default controller used in Decky and quick selection') &&
      [...document.querySelectorAll('#controllerRows details[data-crow]')].every(row=>!row.open) &&
      !!document.querySelector('#controllerRows details[data-crow] [data-f=hold_ms]') &&
      !!document.querySelector('#controllerRows details[data-crow] [data-f=cooldown_ms]') &&
      !!document.querySelector('#controllerRows details[data-crow] [data-button-slot]');""") == 'true'
    window.set_default_size(1440,900)
    wait_for(lambda: int(run("return innerWidth")) == 1440)
    assert run("""const grid=document.querySelector('#controllerMappings');
      const preview=document.querySelector('.controller-reference-panel');
      return getComputedStyle(grid).gridTemplateColumns.split(' ').length >= 2 &&
        getComputedStyle(preview).position === 'sticky' &&
        !!document.querySelector('#controllerSinglePreview [data-reference-section=steam]') &&
        document.querySelector('#controllerSinglePreview').textContent.includes('Volume up') &&
        document.querySelector('#controllerSinglePreview').textContent.includes('1.80s');""") == 'true'
    window.set_default_size(760,900)
    wait_for(lambda: int(run("return innerWidth")) == 760)
    assert run("""const grid=document.querySelector('#controllerMappings');
      const preview=document.querySelector('.controller-reference-panel');
      return getComputedStyle(grid).gridTemplateColumns.split(' ').length === 1 &&
        getComputedStyle(preview).position !== 'sticky';""") == 'true'
    window.set_default_size(1180,900)
    wait_for(lambda: int(run("return innerWidth")) == 1180)
    assert run('''const search=document.querySelector('#controllerSearch');
      const list=document.querySelector('#controllerRows');
      const count=list.children.length;
      search.value='unmatched-xyz';search.dispatchEvent(new Event('input'));
      const filtered=[...list.children].every(row=>row.hidden);
      search.value='';search.dispatchEvent(new Event('input'));
      return filtered && count===list.children.length && [...list.children].every(row=>!row.hidden);''') == 'true'
    run("document.querySelector('#controllerRows details[data-crow] summary').click();return true;")
    assert run("return document.querySelector('#controllerRows details[data-crow]').open") == 'true'
    run("""const name=document.querySelector('#controllerRows [data-f=name]');
      name.value='Volume up edited';name.dispatchEvent(new Event('input',{bubbles:true}));
      document.querySelector('#controllerSave').click();return true;""")
    wait_for(lambda: run("return fixtureControllerSaves.length === 1 && fixtureControllerSaves[0].which === 'steam' && fixtureControllerSaves[0].bindings[0].name === 'Volume up edited'") == 'true')
    wait_for(lambda: run("return document.querySelector('#toast').textContent.includes('Controller mappings saved')") == 'true')
    run("document.querySelector('#mainNav [data-tab=overview]').click();return true;")
    run("document.querySelector('#mainNav [data-tab=shortcuts]').click();return true;")
    wait_for(lambda: run("return currentTab === 'controller-mappings'") == 'true')
    run("document.querySelector('[data-tab=controller-devices]').click();return true;")
    run('''
      document.querySelector('[data-tab=install]').click();
      const cleanup=document.querySelector('#resetPanel');
      if (!cleanup || cleanup.open) throw Error('Cleanup & Restore must start collapsed.');
      cleanup.open=true;
      document.querySelector('#completeCleanupPreview').click();
      return true;
    ''')
    wait_for(lambda: run("return !document.querySelector('#resetConfirmArea').hidden") == 'true')
    run("""
      const word = document.querySelector('#resetWord');
      word.value = 'CLEANUP';
      word.dispatchEvent(new Event('input'));
      document.querySelector('#removeDependencies').checked = true;
      document.querySelector('#resetCheck').click();
      document.querySelector('#resetNow').click();
      return true;
    """)
    wait_for(lambda: run("return cleanupRequest?.confirmed && cleanupRequest.removeDependencies") == 'true')
    wait_for(lambda: run("return document.querySelector('#operationLog').textContent") == 'COMPLETE CLEANUP FINISHED')
    run("document.querySelector('[data-tab=clipboard]').click();return true;")
    assert run('''const page = document.querySelector('#clipboard.visible');
    return page.querySelector('h2').textContent === 'File Transfer' &&
        document.querySelector('[data-tab=clipboard]').textContent.trim() === 'File Transfer' &&
        page.querySelector('#fileStoragePanel #transferRetention') !== null &&
        document.querySelector('#manager-settings #fileStoragePanel') === null &&
        !page.querySelector('[data-clipboard], #actionTestText');''') == 'true'
    wait_for(lambda: run("return document.querySelector('#transferRecipient').value") == 'recipient')
    run("document.querySelector('#transferChoose').click();return true;")
    wait_for(lambda: 'Résumé.pdf' in run("return document.querySelector('#transferSelection').textContent"))
    run("document.querySelector('#transferSend').click();return true;")
    wait_for(lambda: 'ready for the selected device' in run("return document.querySelector('#transferStatus').textContent"))
    wait_for(lambda: run("return document.querySelectorAll('#transferPending .transfer-row').length") == '5')
    run("""
      activity=waitingFiles.map(row=>({...row, name:'Recent '+row.id}));
      pushLocalChange(['file-transfer-changes.json']);
      document.querySelector('#transferRecipient').focus();
      return true;
    """)
    wait_for(lambda: run("return document.querySelectorAll('#transferActivity .transfer-row').length") == '3')
    assert run("return document.activeElement.id+' '+document.activeElement.value") == 'transferRecipient recipient'
    run("document.querySelector('#clipboard [data-clear-activity]').click();return true;")
    wait_for(lambda: run("return document.querySelectorAll('#transferActivity .transfer-row').length") == '0')
    assert run("return document.querySelectorAll('#transferPending .transfer-row').length") == '5'
    assert run('''const module=document.querySelector('#managerFiles');
      const send=module.querySelector('.transfer-send-panel');
      const receive=module.querySelector('.transfer-receive-panel');
      const pending=module.querySelector('.transfer-pending-panel');
      const activity=module.querySelector('.transfer-activity-panel');
      const storage=module.querySelector('#fileStoragePanel');
      const sr=module.querySelector('.transfer-send-receive').getBoundingClientRect();
      const s=send.getBoundingClientRect(), r=receive.getBoundingClientRect();
      const p=pending.getBoundingClientRect(), a=activity.getBoundingClientRect();
      return module.children[1].classList.contains('transfer-send-receive') &&
        send.querySelector('#transferDropzone #transferChoose') !== null &&
        send.querySelector('#transferRecipient') !== null &&
        receive.querySelector('#transferFolder') !== null &&
        receive.querySelector('#transferDirectory') !== null &&
        receive.querySelector('#transferOpen') !== null &&
        r.height<s.height && sr.width>s.width+r.width && Math.abs(s.top-r.top)<3 && s.right<=r.left+1 &&
        p.width>s.width*1.4 && a.width>s.width*1.4 &&
        storage.tagName==='DETAILS' && !storage.open &&
        storage.querySelector('summary').textContent.includes('Storage Settings') &&
        storage.querySelector('#transferRetention') !== null &&
        storage.querySelector('#clearStaged') !== null &&
        module.lastElementChild === storage &&
        document.querySelector('#manager-settings #fileStoragePanel') === null;''') == 'true'
    run('''document.querySelector('#fileStoragePanel summary').click();return true;''')
    assert run("return document.querySelector('#fileStoragePanel').open && document.querySelector('#fileStoragePanel #transferRetention').getBoundingClientRect().height>0") == 'true'
    run("""
      const zone=document.querySelector('#transferDropzone');
      const file=new File(['dropped body'],'Drop Test.txt',{type:'text/plain'});
      const drag=new Event('dragover',{bubbles:true,cancelable:true});
      Object.defineProperty(drag,'dataTransfer',{value:{types:['Files'],files:[],dropEffect:'none'}});
      zone.dispatchEvent(drag);
      if (!zone.classList.contains('dragover')) throw Error('Dropzone did not show drag state.');
      const drop=new Event('drop',{bubbles:true,cancelable:true});
      Object.defineProperty(drop,'dataTransfer',{value:{types:['Files'],files:[file],dropEffect:'copy'}});
      zone.dispatchEvent(drop);
      return true;
    """)
    wait_for(lambda: run("return droppedUploads.length===1 && droppedUploads[0].name==='Drop Test.txt' && document.querySelector('#transferSelection').textContent.includes('Drop Test.txt')") == 'true')
    assert run("return !document.querySelector('#transferDropzone').classList.contains('dragover') && requests.some(item=>String(item).startsWith('/api/file-transfer/upload?name=Drop'))") == 'true'
    run("document.querySelector('#transferSend').click();return true;")
    wait_for(lambda: run("return !document.querySelector('#transferSelection').textContent.includes('Drop Test.txt') && requests.includes('send') && document.querySelector('#transferStatus').textContent.includes('ready for the selected device')") == 'true')
    assert run("return document.querySelector('#fileStoragePanel').open && document.querySelectorAll('#transferPending .transfer-row').length===5") == 'true'

    run("document.querySelector('[data-tab=screens]').click();return true;")
    wait_for(lambda: run("return document.querySelectorAll('#displayMonitorBar [data-monitor-select]').length") == '4')
    assert run("""document.querySelector('#streamType').click();
      const host=document.querySelector('#streamProfiles');
      const base=host.querySelector('.sp-base-field select');
      if(!base||parseFloat(getComputedStyle(base).paddingTop)!==0||base.clientHeight<1.4*parseFloat(getComputedStyle(base).fontSize))return false;
      const hasBase=host.textContent.includes('Base layout')&&host.textContent.includes('Current physical layout');
      host.querySelector('button').click();
      const dlg=document.querySelector('.sp-dialog');
      const primarySelect=dlg.querySelector('select[aria-label="Primary"]');
      const inheritedPhysical=primarySelect&&primarySelect.value!=='Virtual Display';
      const fields=[...dlg.querySelectorAll('.sp-grid select,.sp-grid input')];
      const svg=dlg.querySelector('svg');
      const ok=fields.length===6&&fields.every(f=>Math.abs(f.offsetWidth-fields[0].offsetWidth)<2)&&
        !document.activeElement.matches('input,textarea,select')&&svg.getBoundingClientRect().height>145&&
        svg.querySelector('rect').getBoundingClientRect().width>100&&dlg.scrollWidth<=dlg.clientWidth+1&&
        hasBase&&inheritedPhysical&&dlg.open&&dlg.textContent.includes('Illustrative')&&
        dlg.querySelector('[data-layout-output="Virtual Display"]')&&
        document.querySelector('#standardProfiles').hidden&&!host.textContent.includes('Apply');
      window.rejectDisplaySave=true;
      dlg.querySelector('input').value='Tablet';
      dlg.querySelector('.sp-footer button:last-child').click();
      return !!ok;""")=='true'
    wait_for(lambda:run("""const dlg=document.querySelector('.sp-dialog[open]');
      return dlg?.querySelector('[role=alert]').textContent==='Review this layout.' &&
        dlg.querySelector('input').value==='Tablet'&&!dlg.querySelector('.sp-footer button:last-child').disabled;""")=='true')
    assert run("""window.dispatchEvent(new Event('resize'));
      const dlg=document.querySelector('.sp-dialog');
      window.rejectDisplaySave=false;
      if(dlg.querySelector('[role=alert]').textContent!=='Review this layout.')return false;
      dlg.querySelector('.sp-footer button:last-child').click();return true;""")=='true'
    wait_for(lambda:run("""return !document.querySelector('.sp-dialog')&&scrollY===0&&
      document.querySelector('#toast').textContent==='Display profiles saved.'&&
      document.querySelector('#streamProfiles').textContent.includes('Tablet')&&
      !document.querySelector('#streamProfiles details').open;""")=='true')
    run("document.querySelector('#standardType').click();return true;")
    assert run("""const dialog=$('screenProfileDialog'),form=$('screenProfileForm');
      const original=JSON.stringify(screens),profile=screens.profiles.desktop;
      const writes=()=>requests.filter(path=>['/api/screens/save','/api/screens/apply'].includes(path)).length;
      const before=writes();
      $('screenCapture').click();
      if(!dialog.open||!$('screenReplaceMessage').textContent.includes('desktop'))return false;
      $('screenProfileCancel').click();
      if(JSON.stringify(screens)!==original)return false;
      $('screenCapture').click();
      const detect=loadDetected;
      loadDetected=async()=>({available:false,displays:[]});
      try{await form.onsubmit(new Event('submit'));}finally{loadDetected=detect;}
      if(!dialog.open||!dialog.querySelector('[role=alert]')||JSON.stringify(screens)!==original)return false;
      await form.onsubmit(new Event('submit'));
      if(dialog.open||profile!==screens.profiles.desktop||!profile.outputs['DP-3']||profile.outputs['DP-2']||
         profile.description!=='Fixture desktop'||profile.audio.target.sink_name!=='alsa_output.fixture'||
         !changedSections.has('screens')||$('screenDiscard').disabled)return false;
      const cancel=bcmCompanion.ask;
      try{
        bcmCompanion.ask=async()=>false;
        await $('screenApply').onclick();
      }finally{bcmCompanion.ask=cancel;}
      if(writes()!==before||!changedSections.has('screens'))return false;
      discardScreenDraft();displayScreen();
      if(JSON.stringify(screens)!==original||changedSections.has('screens'))return false;
      $('screenNew').click();
      if(form.elements.layout.value!=='capture'||document.activeElement!==$('screenProfileTitle'))return false;
      $('screenProfileName').value='TV';
      await form.onsubmit(new Event('submit'));
      if(curScreen!=='TV'||!screens.profiles.TV?.outputs['DP-1']||!changedSections.has('screens'))return false;
      $('screenNew').click();
      form.elements.layout.value='manual';
      $('screenProfileName').value='Manual';
      await form.onsubmit(new Event('submit'));
      if(curScreen!=='Manual'||Object.keys(screens.profiles.Manual.outputs).length)return false;
      curScreen='TV';displayScreen();
      const ask=bcmCompanion.ask,request=api,calls=[],drafts=JSON.stringify(screens);
      try{
        bcmCompanion.ask=async()=>true;
        api=async path=>path.endsWith('/apply')?{exit:1}:{command:'preview'};
        await $('screenApply').onclick();
        if(JSON.stringify(screens)!==drafts||JSON.stringify(screenBaseline)!==original||!changedSections.has('screens'))return false;
        api=async(path,data)=>{calls.push({path,data});return {exit:0,command:'preview'};};
        await $('screenApply').onclick();
      }finally{bcmCompanion.ask=ask;api=request;}
      if(calls.map(c=>c.path).join()!=='/api/screens/preview,/api/screens/apply'||
         Object.keys(calls[0].data.doc.profiles).join()!=='TV'||calls[1].data.name!=='TV'||
         JSON.stringify(calls[1].data.profile)!==JSON.stringify(screens.profiles.TV)||
         JSON.stringify(screens)!==drafts||JSON.stringify(screenBaseline)!==original||!changedSections.has('screens'))return false;
      for(let i=0;i<7;i++)screens.profiles['Test'+i]=structuredClone(profile);
      displayScreen();
      if(!$('screenNew').disabled||$('screenCapture').disabled)return false;
      screens.profiles={};displayScreen();
      if(!$('screenCapture').disabled)return false;
      discardScreenDraft();displayScreen();
      return writes()===before&&JSON.stringify(screens)===original;""")=='true'
    assert run('''const editor=document.querySelector('#screens .display-editor');
      const toolbar=editor.querySelector('.profile-toolbar');
      const preview=editor.querySelector('.layout-preview.display-preview-hero');
      const outputs=editor.querySelector('#screenOutputs');
      const audio=editor.querySelector('#screenAudioPanel');
      const save=editor.querySelector('#screenSave'), apply=editor.querySelector('#screenApply');
      return !!preview && outputAbove(toolbar,preview) && outputAbove(preview,outputs) &&
        (preview.compareDocumentPosition(outputs)&Node.DOCUMENT_POSITION_FOLLOWING)!==0 &&
        save.parentElement.contains(apply) && !save.disabled && !apply.disabled &&
        (preview.getBoundingClientRect().right <= outputs.getBoundingClientRect().left ||
         preview.getBoundingClientRect().bottom <= outputs.getBoundingClientRect().top) &&
        document.querySelectorAll('#screenOutputs [data-output]').length === 1 &&
        document.querySelector('#screenOutputs [data-output]').dataset.output === 'DP-1' &&
        audio.tagName === 'DETAILS' && audio.open &&
        audio.querySelector('summary').textContent.includes('Profile Audio Output') &&
        audio.querySelector('#screenAudioMode') !== null &&
        audio.querySelector('#screenAudioDevice') !== null &&
        audio.querySelector('#screenAudioCapture') !== null &&
        audio.querySelector('#screenAudioTest') !== null &&
        audio.querySelector('#screenAudioMoveStreams') !== null &&
        document.querySelector('#screenOutputs').textContent.includes('Rotation') &&
        document.querySelector('#screenOutputs').textContent.includes('Resolution and refresh rate') &&
        document.querySelector('#screenOutputs').textContent.includes('Scale');
      function outputAbove(first,second){return (first.compareDocumentPosition(second)&Node.DOCUMENT_POSITION_FOLLOWING)!==0;}''') == 'true'
    assert run('''const pills=[...document.querySelectorAll('#displayMonitorBar [data-monitor-select]')];
      return pills.map(pill=>pill.dataset.monitorSelect).join()==='DP-1,HDMI-A-1,DP-2,DP-3' &&
        pills[0].getAttribute('aria-selected')==='true' &&
        pills.find(pill=>pill.dataset.monitorSelect==='DP-2').textContent.includes('Disabled') &&
        pills.find(pill=>pill.dataset.monitorSelect==='DP-3').textContent.includes('Not in profile');''') == 'true'
    run("document.querySelector('#displayMonitorBar [data-monitor-select=HDMI-A-1]').click();return true;")
    assert run('''const rows=document.querySelectorAll('#screenOutputs [data-output]');
      const row=rows[0];
      return rows.length===1 && row.dataset.output==='HDMI-A-1' &&
        row.querySelector('[data-f=orientation]').value==='left' &&
        Number(row.querySelector('[data-f=scale]').value)===1.5 &&
        document.querySelector('#displayMonitorBar [data-monitor-select=HDMI-A-1]').getAttribute('aria-selected')==='true' &&
        document.querySelectorAll('#displayMonitorBar [aria-selected=true]').length===1;''') == 'true'
    assert run('''const bar=document.getElementById('displayMonitorBar');
      const first=bar.querySelector('[aria-selected=true]');
      first.dispatchEvent(new KeyboardEvent('keydown',{key:'ArrowRight',bubbles:true}));
      return first!==document.activeElement && bar.querySelector('[aria-selected=true]')===document.activeElement;''')=='true'
    run("tab('screens-cec');document.getElementById('hdmiCecRefresh').click();return true;")
    wait_for(lambda: run("return document.getElementById('hdmiCecBadge').textContent") == 'Enabled')
    assert run("""return [...document.querySelectorAll('[data-cec-action]')].filter(btn=>!btn.hidden)
      .map(btn=>btn.dataset.cecAction).join(',')""") == 'active-source'
    run("return loadGameModeAndCec().then(()=>true)")
    assert run("return document.getElementById('hdmiCecDirectWrap').hidden") == 'true'
    run("tab('screens-profiles');return true;")
    assert run("""const profile=screens.profiles[curScreen], id=selectedOutputId;
      const saved=profile.outputs[id];
      try {
        profile.outputs[id]={enabled:true};
        renderSelectedOutput(profile);
        readScreen();
        if(Object.keys(profile.outputs[id]).join(',')!=='enabled')return false;
        profile.outputs[id]={enabled:true,scale:1.333333,hdr:false,mirror:'',mode:'1920x1080@75.5'};
        renderSelectedOutput(profile);
        const toggle=()=>document.querySelector('#screenOutputs [data-f=enabled]').click();
        toggle();
        if(JSON.stringify(profile.outputs[id])!==JSON.stringify({enabled:false}))return false;
        toggle();
        renderSelectedOutput(profile);
        const label=document.querySelector('#screenOutputs [data-f=scale] option:checked').textContent;
        readScreen();
        const result=profile.outputs[id];
        return label==='133.3333%' && result.scale===1.333333 && result.hdr===false &&
          result.mirror==='' && result.mode==='1920x1080@75.5' && Object.keys(result).length===5;
      } finally {
        profile.outputs[id]=saved;
        renderSelectedOutput(profile);
      }""") == 'true'
    assert run('''const original=screens;
      await loadKeyboard();
      if(screens!==original||!screenBaseline)return false;
      switchProfileType(true);
      switchProfileType(false);
      return screens===original;''')=='true'
    assert run('''const before=structuredClone(screenBaseline),id=curScreen;
      const ask=bcmCompanion.ask;
      try{
        bcmCompanion.ask=async()=>true;
        await $('screenRemove').onclick();
        await new Promise(resolve=>setTimeout(resolve,0));
        if(screens.profiles[id]||!changedSections.has('screens'))return false;
        bcmCompanion.ask=async()=>false;
        tab('overview');
        await Promise.resolve();
        if(currentTab!=='screens-profiles'||screens.profiles[id])return false;
        bcmCompanion.ask=async()=>true;
        await $('screenDiscard').onclick();
        await new Promise(resolve=>setTimeout(resolve,0));
        if(JSON.stringify(screens)!==JSON.stringify(before)||changedSections.has('screens'))return false;
        delete screens.profiles[id];syncScreenDraftState();
        tab('overview');await new Promise(resolve=>setTimeout(resolve,0));
        tab('screens-profiles');
        curScreen=id;selectedOutputId='HDMI-A-1';displayScreen();
        return JSON.stringify(screens)===JSON.stringify(before)&&!changedSections.has('screens-profiles');
      }finally{bcmCompanion.ask=ask;}''')=='true'
    run("document.querySelector('#screenOutputs [data-f=posX]').value='222';document.querySelector('#screenOutputs [data-f=posX]').dispatchEvent(new Event('input',{bubbles:true}));return true;")
    assert run("return document.querySelector('#screens-profiles').classList.contains('has-draft') && getComputedStyle(document.querySelector('#screenDraftBadge')).display!=='none'") == 'true'
    run("document.querySelector('#screenOutputs [data-f=posX]').value='1920';document.querySelector('#screenOutputs [data-f=posX]').dispatchEvent(new Event('input',{bubbles:true}));return true;")
    assert run("return !document.querySelector('#screens-profiles').classList.contains('has-draft')") == 'true'
    run("document.querySelector('#screenOutputs [data-f=posX]').value='222';document.querySelector('#screenOutputs [data-f=posX]').dispatchEvent(new Event('input',{bubbles:true}));document.querySelector('#screenOutputs [data-f=posX]').dispatchEvent(new Event('change',{bubbles:true}));return true;")
    run("document.querySelector('#displayMonitorBar [data-monitor-select=DP-2]').click();return true;")
    assert run('''const row=document.querySelector('#screenOutputs [data-output]');
      return row.dataset.output==='DP-2' && !row.querySelector('[data-f=enabled]').checked &&
        screens.profiles.desktop.outputs['DP-2'].enabled===false &&
        document.querySelector('#displayMonitorBar [data-monitor-select=DP-2]').textContent.includes('Disabled') &&
        document.querySelector('#screenOutputs').textContent.includes('Primary') &&
        document.querySelector('#screenOutputs').textContent.includes('HDR');''') == 'true'
    run("document.querySelector('#displayMonitorBar [data-monitor-select=DP-3]').click();return true;")
    assert run("return document.querySelector('#screenOutputs [data-detected-only=DP-3]') !== null && document.querySelector('#screenOutputs [data-add-selected-output]').textContent.includes('Add to profile') && document.querySelector('#displayMonitorBar [data-monitor-select=DP-3]').textContent.includes('Not in profile')") == 'true'
    run("""
      const group=document.querySelector('#displayLayoutSvg [data-layout-output="DP-1"]');
      if (!group) throw Error('DP-1 is missing from the layout preview.');
      group.dispatchEvent(new MouseEvent('click',{bubbles:true,cancelable:true}));
      return true;
    """)
    assert run('''const row=document.querySelector('#screenOutputs [data-output]');
      return row.dataset.output==='DP-1' && row.querySelector('[data-f=posX]').value==='0' &&
        document.querySelector('#displayMonitorBar [data-monitor-select=DP-1]').getAttribute('aria-selected')==='true' &&
        document.querySelector('#displayLayoutSvg [data-layout-output=DP-1]').classList.contains('selected');''') == 'true'
    run("document.querySelector('#displayMonitorBar [data-monitor-select=HDMI-A-1]').click();return true;")
    assert run("return document.querySelector('#screenOutputs [data-output]').dataset.output==='HDMI-A-1' && document.querySelector('#screenOutputs [data-f=posX]').value==='222'") == 'true'
    assert run('''const live={modes:[{value:'1920x1080@60',resolution:'1920x1080'}]};
      const rotated=CompanionDisplayLayout.geometry('HDMI-A-1',
        {mode:'1920x1080@60',scale:1.5,orientation:'left',position:'10,20'},live);
      const right=CompanionDisplayLayout.geometry('DP-1',
        {mode:'1920x1080@60',scale:1.25,orientation:'right',position:'0,0'},live);
      return rotated.w===720 && rotated.h===1280 && rotated.x===10 && rotated.y===20 &&
        right.w===864 && right.h===1536;''') == 'true'
    run("document.querySelector('#displayMonitorBar [data-monitor-select=DP-1]').click();return true;")
    assert run("return document.querySelector('#screenAudioPanel').open && document.querySelector('#screenAudioMode').value==='auto' && document.querySelector('#screenAudioStatusChip').textContent==='Automatic' && document.querySelector('#screenAudioDevice').options.length===2 && document.querySelector('#displayMonitorBar [data-monitor-select=DP-1]').getAttribute('aria-selected')==='true'") == 'true'

    assert run("return document.querySelector('#screenAudioPanel').open") == 'true'
    run("await loadScreens();displayScreen();return true;")
    assert run("return document.querySelector('#screenAudioPanel').open") == 'true'
    run("document.querySelector('#screenAudioPanel summary').click();return true;")
    assert run("return !document.querySelector('#screenAudioPanel').open") == 'true'
    run("await loadScreens();displayScreen();return true;")
    assert run("return !document.querySelector('#screenAudioPanel').open") == 'true'
    run("changedSections.delete('screens');changedSections.delete('screens-profiles');document.querySelector('[data-tab=overview]').click();return true;")
    run("document.querySelector('[data-tab=screens]').click();return true;")
    assert run("return currentTab==='screens-profiles' && document.querySelector('#screenAudioPanel').open") == 'true'
    run("document.querySelector('#streamType').click();document.querySelector('[data-tab=overview]').click();document.querySelector('[data-tab=screens]').click();return true;")
    assert run("return document.querySelector('#streamProfiles').hidden&&!document.querySelector('#standardProfiles').hidden")=='true'
    assert run("return currentTab==='screens-profiles' && document.querySelector('#screenAudioPanel').open") == 'true'
    run("document.querySelector('#screenAudioPanel summary').click();document.querySelector('[data-tab=overview]').click();return true;")
    # Regression guard for intermittent empty Layout preview on rapid tab / page switches.
    assert run('''
      tab('screens-profiles');
      tab('screens-gamemode');
      tab('screens-cec');
      tab('screens-profiles');
      tab('overview');
      tab('screens-profiles');
      const svg=document.querySelector('#displayLayoutSvg');
      const fallback=document.querySelector('#displayLayoutFallback');
      return !svg.hidden && fallback.hidden && svg.querySelectorAll('[data-layout-output]').length===2;
    ''') == 'true'
    assert run('''
      const saved=screens.profiles[curScreen].outputs;
      try {
        screens.profiles[curScreen].outputs={'DP-1':{enabled:false}};
        layoutPreview(false);
        const svg=document.querySelector('#displayLayoutSvg');
        const fallback=document.querySelector('#displayLayoutFallback');
        return svg.hidden && !fallback.hidden && fallback.textContent.includes('No enabled displays');
      } finally {
        screens.profiles[curScreen].outputs=saved;
        layoutPreview(false);
      }
    ''') == 'true'
    run("document.querySelector('[data-tab=overview]').click();return true;")
    # Apps & Automation uses horizontal subtabs in Manager.
    run("document.querySelector('#mainNav [data-tab=automation]').click();return true;")
    wait_for(lambda: run("return document.querySelectorAll('#automationTools .automation-subtabs [role=tab]').length") == '4')
    assert run('''const tabs=[...document.querySelectorAll('#automationTools .automation-subtabs [role=tab]')];
      return tabs.map(t=>t.textContent).join('|')==='App Launcher|Routines|Scheduled Actions|Automations' &&
        tabs[0].getAttribute('aria-selected')==='true';''') == 'true'
    run("document.querySelector('#automationTools .automation-subtabs [data-automation-tab=routine]').click();return true;")
    assert run("return document.querySelector('#automationTools .automation-subtabs [data-automation-tab=routine]').getAttribute('aria-selected')==='true'") == 'true'
    wait_for(lambda:run("return document.querySelector('#automationTools .primary')?.textContent")=='Add routine')
    run("""const root=document.querySelector('#automationTools');
      root.querySelector('.primary').click();
      root.querySelector('input[type=text]').value='Monitor';
      const action=root.querySelector('.tool-entry select');
      action.value='selector';action.dispatchEvent(new Event('change'));return true;""")
    wait_for(lambda:run("return document.querySelectorAll('#automationTools .tool-entry select[data-parameter=display]').length")=='1')
    run("""const root=document.querySelector('#automationTools');
      const screen=root.querySelector('.tool-entry select[data-parameter=display]');
      screen.value='monitor';screen.dispatchEvent(new Event('change'));
      root.querySelector('.primary').click();return true;""")
    wait_for(lambda:run("return window.savedSelector?.steps[0].params.display")=='monitor')
    run("document.querySelector('[data-tab=overview]').click();return true;")

    run("""
      pairedExtra=[{id:'new-device',name:'New paired tablet',scopes:['file-transfer'],realm:'https'}];
      pushLocalChange(['remote-devices.json']);
      return true;
    """)
    wait_for(lambda: 'New paired tablet' in run("return document.querySelector('#dashboardDevices').textContent"))
    run("document.querySelector('[data-tab=manager-settings]').click();return true;")
    wait_for(lambda: run("""return !!document.querySelector('[data-feature="bcm-remote"]:checked')""") == 'true')
    assert run('''document.querySelector('[data-tab=install]').click();
      const card=document.querySelector('#managerInstallCard');
      const ok=!!card && !!document.querySelector('#runningVersion') && !!document.querySelector('#installedAppVersion') &&
        document.querySelector('#installKdeLauncher').textContent==='Install Application' && document.querySelector('#refreshKdeMenu').closest('details') &&
        !!document.querySelector('#maintenancePanel #selfUpdateNow') && !!card.querySelector('#chooseManagerUpdate') &&
        !!card.querySelector('#applyManagerUpdate');
      document.querySelector('[data-tab=manager-settings]').click();
      return ok && !document.querySelector('#resetPanel').open;''') == 'true'
    run("""fixtureReleaseAvailable=true;tab('install');$('checkForUpdates').click();return true;""")
    wait_for(lambda: run("""return !$('downloadManagerUpdate').hidden && !$('releaseNotes').hidden &&
        $('releaseNotesText').textContent==='Fixture release notes'""") == 'true')
    run("""$('downloadManagerUpdate').click();return true;""")
    wait_for(lambda: run("""return !$('applyManagerUpdate').disabled &&
        $('managerUpdatePreview').textContent.includes('GitHub')""") == 'true')
    assert run("""const previous=bcmCompanion.ask;bcmCompanion.ask=async()=>false;
        $('applyManagerUpdate').click();bcmCompanion.ask=previous;
        return !requests.includes('/api/update/start')""") == 'true'
    assert run("""const previous=bcmCompanion.ask;let question='';
      bcmCompanion.ask=async text=>{question=text;return false;};
      try{
        $('releaseChannel').value='stable';await previewChannel();
        if($('downloadManagerUpdate').textContent!=='Switch to Stable'||!$('applyManagerUpdate').disabled)return false;
        $('downloadManagerUpdate').click();
        for(let i=0;i<60&&!question;i++)await new Promise(r=>setTimeout(r,25));
        return question.includes('Experimental 9.0.0-experimental.1')&&question.includes('Stable 1.5.2')&&!requests.includes('/api/update/start');
      }finally{bcmCompanion.ask=previous;}""")=='true'
    run("""fixtureReleaseAvailable=false;await loadReleaseCheck();tab('manager-settings');return true;""")
    assert run("""const [appearance,backup]=document.querySelector('.settings-preferences').children;
      const a=appearance.getBoundingClientRect(),b=backup.getBoundingClientRect();
      return a.height>0&&b.top>=a.bottom&&Math.abs(a.left-b.left)<1&&Math.abs(a.width-b.width)<1;""")=='true'
    run('''
      bcmCompanion.ask=async()=>true;
      const theme=document.querySelector('#managerTheme');
      theme.value='dark';theme.dispatchEvent(new Event('change'));
      document.querySelector('[data-tab=clipboard]').click();
      const expiry=document.querySelector('#transferRetention');
      expiry.value='3600';expiry.dispatchEvent(new Event('change'));
      document.querySelector('[data-tab=manager-settings]').click();
      document.querySelector('[data-feature="bcm-remote"]').click();
      return true;
    ''')
    wait_for(lambda: run("return preferences.theme+' '+document.documentElement.dataset.theme+' '+retainSeconds") == 'dark dark 3600')
    wait_for(lambda: run("""return !document.querySelector('[data-feature="bcm-remote"]').checked &&
        document.querySelector('#interfaceSettings').textContent.includes('Disabled')""") == 'true')
    assert run("""return !!document.querySelector('[data-feature="remote-input"]:checked') &&
        document.querySelector('#remoteFeatureSettings').textContent.includes('Unavailable')""") == 'true'
    run("""bcmCompanion.ask=async()=>false;
      document.querySelector('[data-feature="clipboard"]').click();return true;""")
    wait_for(lambda: run("""return !clipboardActive && !document.querySelector('[data-feature="clipboard"]').disabled""") == 'true')
    run("bcmCompanion.ask=async()=>true;return true;")
    assert run("return !$('resetAppearance')") == 'true'
    assert run("""const features=$('remoteFeatureSettingsPanel');
      features.open=false;
      await loadState();
      return !features.open && $('startMaximized').closest('details').querySelector('summary').textContent==='System tray and startup';""") == 'true'
    run("""if ($('startMaximized').checked) $('startMaximized').click();return true;""")
    wait_for(lambda: run("return preferences.startMaximized===false") == 'true')
    run("""const theme=$('managerTheme');theme.value='system';
      theme.dispatchEvent(new Event('change'));return true;""")
    wait_for(lambda: run("return preferences.theme==='system' && preferences.startMaximized===false") == 'true')
    run("document.querySelector('[data-tab=guides]').click();return true;")
    wait_for(lambda: run("return document.querySelector('#guideTopics').childElementCount>15") == 'true')
    assert run("""const labels=[...document.querySelectorAll('#guideTopics .guide-group-label')].map(item=>item.textContent);
      return ['Getting Started','Remote & Streaming','Displays','Devices & Wake','Actions','Shortcuts','Maintenance & Reference']
        .every(label=>labels.includes(label)) &&
        document.querySelector('#guideTopics button[aria-current=page]') !== null;""") == 'true'
    run("""
      const search=document.querySelector('#guideSearch');
      search.value='KScreen';search.dispatchEvent(new Event('input'));
      return true;
    """)
    assert run("return document.querySelector('#guideTopics').textContent.includes('KScreen') && document.querySelector('#guideTopics mark') !== null && document.querySelector('#guideSearchStatus').textContent.includes('matching')") == 'true'
    run("""
      const search=document.querySelector('#guideSearch');
      search.value='';search.dispatchEvent(new Event('input'));
      const article = document.querySelector('#guideContent');
      article.style.minHeight = '175vh';
      window.scrollTo(0,document.documentElement.scrollHeight);
      document.querySelector('#guideTopics button').click();
      return true;
    """)
    wait_for(lambda: run("return Math.abs(document.querySelector('#guideContent').getBoundingClientRect().top) < 2") == 'true')
    run("""
      window.scrollTo(0,document.documentElement.scrollHeight);
      document.querySelector('#guideTopics button[aria-current=page]').click();
      return true;
    """)
    wait_for(lambda: run("return Math.abs(document.querySelector('#guideContent').getBoundingClientRect().top) < 2") == 'true')
    run("tab('guides','docs-remote');return true;")
    wait_for(lambda: run("return document.querySelector('#guideContent').dataset.guide") == 'docs-remote')
    assert run("""const toc=document.querySelector('#guideToc');
      return !!toc && toc.tagName === 'DETAILS' && !toc.open &&
        toc.querySelectorAll('a[data-toc-anchor]').length >= 3 &&
        [...toc.querySelectorAll('a[data-toc-anchor]')].every(link=>!!document.getElementById('guide-'+link.dataset.tocAnchor));""") == 'true'
    geometry = run("""
      const article=document.querySelector('#guideContent');
      article.style.minHeight='';
      const toc=document.querySelector('#guideToc');
      const tocRect=toc.getBoundingClientRect();
      const articleRect=article.getBoundingClientRect();
      const children=[...article.children].filter(el=>el.getBoundingClientRect().height>0);
      const contentBottom=Math.max(...children.map(el=>el.getBoundingClientRect().bottom));
      const gap=articleRect.bottom-contentBottom;
      const ok=toc.tagName==='DETAILS' && !toc.open && tocRect.height>0 && tocRect.height<180 && tocRect.height<innerHeight*0.25 &&
        article.querySelectorAll('.guide-table').length>=1 && article.querySelectorAll('h3,h4').length>=3 &&
        article.querySelectorAll('code').length>=1 &&
        [...article.querySelectorAll('.guide-table')].every(table=>table.getBoundingClientRect().right<=innerWidth+1) &&
        gap>=0 && gap<160 && !document.querySelector('nav.guide-toc') &&
        article.textContent.includes('Uninstall');
      return ok?'ok':'toc='+Math.round(tocRect.height)+' gap='+Math.round(gap)+' article='+Math.round(articleRect.height);
    """)
    assert geometry == 'ok', geometry
    assert run("""
      const toc=document.querySelector('#guideToc');
      toc.querySelector('summary').click();
      await new Promise(resolve=>setTimeout(resolve,0));
      const height=toc.getBoundingClientRect().height;
      const header=toc.querySelector('summary');
      const list=toc.querySelector('ul');
      const ok=toc.open && height>0 && height<innerHeight*0.65 && height<340 &&
        toc.clientWidth>toc.parentElement.clientWidth*.9 && list.scrollWidth<=list.clientWidth+1 &&
        list.querySelector('a').getBoundingClientRect().top>header.getBoundingClientRect().bottom;
      toc.querySelector('summary').click();
      return ok;
    """) == 'true'
    run("tab('guides','docs-remote_streaming');return true;")
    wait_for(lambda: run("return document.querySelector('#guideContent').dataset.guide") == 'docs-remote_streaming')
    geometry = run("""
      const article=document.querySelector('#guideContent');
      article.style.minHeight='';
      const toc=document.querySelector('#guideToc');
      const tocRect=toc.getBoundingClientRect();
      const articleRect=article.getBoundingClientRect();
      const children=[...article.children].filter(el=>el.getBoundingClientRect().height>0);
      const contentBottom=Math.max(...children.map(el=>el.getBoundingClientRect().bottom));
      const gap=articleRect.bottom-contentBottom;
      const ok=toc.tagName==='DETAILS' && !toc.open && tocRect.height>0 && tocRect.height<180 && tocRect.height<innerHeight*0.25 &&
        article.querySelectorAll('h3,h4').length>=3 && article.querySelectorAll('li').length>=5 &&
        article.querySelectorAll('code').length>=1 &&
        gap>=0 && gap<160 && article.textContent.includes('Components and licenses');
      return ok?'ok':'toc='+Math.round(tocRect.height)+' gap='+Math.round(gap)+' article='+Math.round(articleRect.height);
    """)
    assert geometry == 'ok', geometry
    assert run("""
      const topics = [...document.querySelectorAll('#mainNav button[data-tab]')].map(button=>button.dataset.tab);
      return topics.every(id=>document.querySelectorAll('#'+id+' > .page-heading [data-context-guide]').length===1) &&
        !document.querySelector('#diagnostics [data-doc], [data-tab=ssh]');
    """) == 'true'
    for tab_id, topic, anchor in (
        ('controller-devices','docs-devices',''),('controller-wake','docs-devices','wake-on-controller'),
        ('controller-mappings','docs-shortcuts','controller-mappings'),
        ('steam','docs-desktop','run-actions'),('custom','docs-custom_actions',''),
        ('aliases','docs-action_aliases',''),('keyboard','docs-shortcuts','keyboard-shortcuts'),
        ('reference','docs-shortcuts','shortcut-reference'),('install','docs-installation_and_updates',''),
        ('manager-settings','docs-desktop','manager-settings'),('diagnostics','docs-maintenance','diagnostics'),
    ):
        run(f"document.querySelector('[data-tab={tab_id}]').click();return true;")
        run("document.querySelector('#'+pageOfTab(currentTab)+' > .page-heading [data-context-guide]').click();return true;")
        wait_for(lambda topic=topic: run("return currentTab === 'guides' && document.querySelector('#guideContent').dataset.guide") == topic)
        if anchor:
            assert run(f"return !!document.getElementById('guide-{anchor}')") == 'true'
    assert run("""
      const navigate = id => document.querySelector('[data-tab="'+id+'"]').click();
      const ids = ['install','bcm-remote','guides'];
      const pages = ids.map(id=>document.getElementById(id));
      for (const page of pages) page.style.minHeight = '175vh';
      try {
        for (const id of ids) {
          window.scrollTo(0,400);
          if (window.scrollY < 200) throw Error('Expected to start partway down the previous section.');
          navigate(id);
          await new Promise(resolve=>requestAnimationFrame(resolve));
          const active = id === 'bcm-remote' ? pageOfTab(currentTab) === 'bcm-remote' : currentTab === id;
          if (!active || window.scrollY !== 0) throw Error('Section did not start at the top: '+id);
        }
        window.scrollTo(0,400);
        const previous = window.scrollY;
        navigate('guides');
        return previous > 0 && window.scrollY === previous;
      } finally {
        for (const page of pages) page.style.minHeight = '';
      }
    """) == 'true'
    run("document.querySelector('[data-tab=steam]').click();return true;")
    wait_for(lambda: run("return document.querySelectorAll('#actionTestOperation option').length===1 && document.querySelector('#actionTestDescription').textContent.includes('Volume up')") == 'true')
    wait_for(lambda: run("return document.querySelector('#sleepTimerPanel').hidden===false") == 'true')
    run("document.querySelector('#steam [data-device-select=audio]').click();return true;")
    wait_for(lambda:run("return document.querySelectorAll('.device-selector select').length")=='2')
    assert run("""const [output,input]=document.querySelectorAll('.device-selector select');
      if(output.value||input.value||!document.querySelector('.device-selector').textContent.includes('Current: Speakers'))return false;
      input.value='mic';input.dispatchEvent(new Event('change'));
      document.querySelector('.device-selector .primary').click();return true;""")=='true'
    wait_for(lambda:run("return window.fixtureSelection?.params.input==='mic'&&!fixtureSelection.params.output&&!document.querySelector('.device-selector')")=='true')
    assert run("""const page=document.querySelector('#steam');
      return currentTab==='steam' && !/Test an operation/i.test(page.textContent) && !/Test a complete command/i.test(page.textContent) &&
        page.querySelector('#actionRunPanel h3').textContent==='Run an Action' &&
        page.querySelector('#actionTestExecute').textContent==='Run Action' &&
        page.querySelector('#actionTestExecute').classList.contains('primary') && !page.querySelector('#actionTestExecute').classList.contains('warning') &&
        page.querySelector('#actionTestPreview')!==null && page.querySelector('#actionTestFavorite')!==null && page.querySelector('#actionTestRefresh')!==null &&
        page.querySelector('#actionTestCategory')!==null && page.querySelector('#actionTestOperation')!==null &&
        page.querySelector('#actionCommandDetails').tagName==='DETAILS' && !page.querySelector('#actionCommandDetails').open &&
        page.querySelector('#actionCommandDetails summary').textContent.includes('Run Registered Command') &&
        page.querySelector('#actionCommandDetails #actionTestCommand')!==null &&
        page.querySelector('#actionCommandDetails #actionTestCommandExecute').classList.contains('primary') &&
        page.querySelector('#sleepTimerPanel').classList.contains('sleep-timer-card');""") == 'true'
    run("document.querySelector('#actionTestPreview').click();return true;")
    wait_for(lambda: run("return fixtureActionRequests.some(r=>r.path==='/api/actions-test/preview'&&r.action==='audio-111111111111') && document.querySelector('#actionTestLog').hidden===false && document.querySelector('#actionTestLog').textContent.includes('PREVIEW ONLY')") == 'true')
    run("document.querySelector('#actionTestExecute').click();return true;")
    wait_for(lambda: run("return fixtureActionRequests.some(r=>r.path==='/api/actions-test/run'&&r.action==='audio-111111111111') && document.querySelector('#toast').textContent==='Action started.'") == 'true')
    run("const category=document.querySelector('#actionTestCategory');category.value='power';category.dispatchEvent(new Event('change'));return true;")
    wait_for(lambda: run("return document.querySelector('#actionTestOperation').value==='power-222222222222' && document.querySelector('#actionTestExecute').classList.contains('warning') && document.querySelector('#actionTestDescription').textContent.includes('WARNING')") == 'true')
    run("document.querySelector('[data-sleep-timer=\"15\"]').click();return true;")
    assert run("return fixtureSleepRequests.length") == '0'
    assert run("return document.querySelector('#sleepTimerMinutes').value") == '15'
    assert run("return document.querySelector('[data-sleep-timer=\"15\"]').getAttribute('aria-pressed')") == 'true'
    run("document.querySelector('#sleepTimerStart').click();return true;")
    wait_for(lambda: run("return fixtureSleepRequests.length>=1 && fixtureSleepTimer.active && document.querySelector('#sleepTimerState').textContent==='Active' && document.querySelector('#sleepTimerStatus').textContent.includes('Suspends in') && document.querySelector('#sleepTimerCancel').disabled===false") == 'true')
    run("document.querySelector('#sleepTimerAction').value='shutdown';document.querySelector('[data-sleep-timer=\"30\"]').click();return true;")
    assert run("return fixtureSleepTimer.action") != 'shutdown'
    run("document.querySelector('#sleepTimerStart').click();return true;")
    wait_for(lambda: run("return fixtureSleepTimer.action==='shutdown' && document.querySelector('#sleepTimerStatus').textContent.includes('Shuts down in')") == 'true')
    run("document.querySelector('#sleepTimerCancel').click();return true;")
    wait_for(lambda: run("return fixtureSleepTimer.active===false && document.querySelector('#sleepTimerState').textContent==='Off' && document.querySelector('#sleepTimerCancel').disabled===true") == 'true')
    run("document.querySelector('#actionCommandDetails summary').click();return true;")
    assert run("return document.querySelector('#actionCommandDetails').open") == 'true'
    run("""const input=document.querySelector('#actionTestCommand');
      input.value='~/.local/share/bazzite-companion-manager/bin/audio-control volume-up';
      document.querySelector('#actionTestCommandPreview').click();return true;""")
    wait_for(lambda: run("return fixtureActionRequests.some(r=>r.path==='/api/actions-test/command/preview'&&r.command.endsWith('audio-control volume-up')) && document.querySelector('#actionTestLog').textContent.includes('PREVIEW ONLY')") == 'true')
    run("document.querySelector('#actionTestCommandExecute').click();return true;")
    wait_for(lambda: run("return fixtureActionRequests.some(r=>r.path==='/api/actions-test/command/run') && document.querySelector('#toast').textContent==='Action completed.'") == 'true')
    run("document.querySelector('#actionTestCommand').value='rm -rf /';document.querySelector('#actionTestCommandPreview').click();return true;")
    wait_for(lambda: run("return document.querySelector('#toast').textContent.includes('Command is not registered')") == 'true')
    assert run("return !fixtureActionRequests.some(r=>r.path==='/api/actions-test/command/run'&&String(r.command).includes('rm -rf'))") == 'true'

    run("document.querySelector('[data-tab=custom]').click();return true;")
    wait_for(lambda: run("return document.querySelectorAll('#customActionsList [data-custom-action]').length===2") == 'true')
    assert run("""const page=document.querySelector('#custom');
      const panels=[...page.querySelectorAll(':scope > .panel')];
      return currentTab==='custom' && panels[0].id==='customRegisteredPanel' && panels[1].id==='customAddPanel' &&
        page.querySelector('#customActionsList').textContent.includes('volume toggle') &&
        page.querySelector('#customActionsList').textContent.includes('volume on') &&
        page.querySelector('#customActionsList').textContent.includes('Variant') &&
        page.querySelector('#customActionsList').textContent.includes('Shared script with 2 actions') &&
        page.querySelectorAll('[data-custom-method]').length===3 &&
        [...page.querySelectorAll('[data-custom-method]')].map(button=>button.textContent).join('|')==='Import Script|Add Variant|Register Existing Script' &&
        page.querySelectorAll('[data-custom-method-fields]').length===3 &&
        !page.querySelector('[data-custom-method-fields=import]').hidden &&
        page.querySelector('[data-custom-method-fields=variant]').hidden &&
        page.querySelector('[data-custom-method-fields=register]').hidden &&
        page.querySelectorAll('#customActionName').length===1 &&
        page.querySelectorAll('#customActionCategory').length===1 &&
        page.querySelectorAll('#customActionArgs').length===1 &&
        !page.textContent.includes('Run a custom action remotely') &&
        page.querySelector('a[data-goto=aliases]') && page.querySelector('a[data-goto=aliases]').textContent.includes('Aliases & SSH');""") == 'true'
    run("document.querySelector('[data-custom-method=variant]').click();return true;")
    assert run("""return document.querySelector('[data-custom-method=variant]').getAttribute('aria-pressed')==='true' &&
      document.querySelector('[data-custom-method-fields=variant]').hidden===false &&
      document.querySelector('[data-custom-method-fields=import]').hidden===true &&
      document.querySelector('[data-custom-method-fields=register]').hidden===true &&
      document.querySelector('#customActionSubmit').textContent==='Add Variant';""") == 'true'
    run("""const name=document.querySelector('#customActionName');name.value='volume-off';name.dispatchEvent(new Event('input',{bubbles:true}));
      const args=document.querySelector('#customActionArgs');args.value='off';args.dispatchEvent(new Event('input',{bubbles:true}));
      document.querySelector('#variantScript').value='volume-control.sh';
      document.querySelector('#customActionSubmit').click();return true;""")
    wait_for(lambda: run("return fixtureCustomRequests.some(r=>r.path==='/api/actions/register'&&r.slug==='volume-off'&&r.script==='volume-control.sh'&&r.args==='off') && document.querySelectorAll('#customActionsList [data-custom-action]').length===3") == 'true')
    assert run("return document.querySelector('#customActionsList').textContent.includes('volume off') && document.querySelector('#customActionsList').textContent.includes('Shared script with 3 actions')") == 'true'
    run("document.querySelector('[data-custom-method=register]').click();return true;")
    assert run("""return document.querySelector('[data-custom-method-fields=register]').hidden===false &&
      document.querySelector('[data-custom-method-fields=import]').hidden===true &&
      document.querySelector('#customActionSubmit').textContent==='Register Existing Script' &&
      document.querySelector('#customActionScript')!==null;""") == 'true'
    run("document.querySelector('[data-custom-method=import]').click();return true;")
    run("""const input=document.querySelector('#customImportFile');
      const file=new File(['#!/usr/bin/env bash\\necho ok\\n'],'my-task.sh',{type:'text/plain'});
      Object.defineProperty(input,'files',{value:[file],configurable:true});
      input.dispatchEvent(new Event('change',{bubbles:true}));
      return true;""")
    assert run("return document.querySelector('#customActionName').value==='my-task' && document.querySelector('#customImportFileLabel').textContent.includes('my-task.sh')") == 'true'
    run("bcmCompanion.ask=async()=>true;document.querySelector('#customActionSubmit').click();return true;")
    wait_for(lambda: run("return fixtureCustomRequests.some(r=>r.path==='/api/actions/import'&&r.slug==='my-task'&&r.filename==='my-task.sh') && document.querySelectorAll('#customActionsList [data-custom-action]').length===4") == 'true')

    run("document.querySelector('[data-tab=keyboard]').click();return true;")
    wait_for(lambda: run("return document.querySelectorAll('#keyboardRows details.shortcut-row').length===2") == 'true')
    assert run("""const input=document.querySelector('#keyboardRows [data-f="hold_ms"]');
      input.value='812'; return input.max==='15000' && rowShortcutValues(input.closest('details')).hold_ms===812;""") == 'true'
    assert run("""const rows=[...document.querySelectorAll('#keyboardRows details.shortcut-row')];
      return currentTab==='keyboard' && rows.every(row=>!row.open) &&
        rows[0].querySelector('summary [data-shortcut-name]').textContent==='Volume up' &&
        rows[0].querySelector('summary [data-shortcut-action]').textContent.toLowerCase().includes('volume') &&
        !rows[0].querySelector('summary [data-shortcut-action]').textContent.toLowerCase().includes('volumeup') &&
        rows[0].querySelectorAll('summary kbd.keycap').length>=3 &&
        rows[0].querySelector('summary [data-enabled-state]').textContent==='Enabled' &&
        rows[1].querySelector('summary [data-enabled-state]').textContent==='Disabled' &&
        !!document.querySelector('#keyboardAdd') && !!document.querySelector('#keyboardSave') &&
        !!document.querySelector('#keyboardPdf') && !!document.querySelector('#keyboardExport') &&
        !!document.querySelector('#keyboardImport') && !!document.querySelector('#keyboardRestoreDefaults');""") == 'true'
    run("document.querySelector('#keyboardRows details.shortcut-row summary').click();return true;")
    assert run("""const row=document.querySelector('#keyboardRows [data-krow="0"]');
      const key=row.querySelector('[data-f=key]'), warning=row.querySelector('[data-key-risk]');
      for(let n=1;n<=12;n++){
        key.value='F'+n;key.dispatchEvent(new Event('change'));
        if(warning.hidden||!warning.textContent.includes('TTY'))return false;
      }
      key.value='K';key.dispatchEvent(new Event('change'));
      if(!warning.hidden)return false;
      key.value='F10';key.dispatchEvent(new Event('change'));
      for(const name of ['Escape','Backspace','Delete']){
        row.querySelector('[data-krecord]').click();
        document.body.dispatchEvent(new KeyboardEvent('keydown',{key:name,ctrlKey:true,altKey:true,bubbles:true,cancelable:true}));
        if(warning.hidden||warning.textContent.includes('TTY')||key.value!=='F10'||row.classList.contains('recording'))return false;
      }
      return row.open && !!row.querySelector('[data-f=name]') && !!row.querySelector('[data-f=action]') &&
        !!row.querySelector('[data-f=key]') && row.querySelectorAll('[data-mod]').length===3 &&
        !!row.querySelector('[data-f=enabled]') && !!row.querySelector('[data-krecord]') && !!row.querySelector('[data-kdel]');""") == 'true'
    run("""const row=document.querySelector('#keyboardRows [data-krow="0"]');
      row.querySelector('[data-krecord]').click();return row.classList.contains('recording');""")
    assert run("return document.querySelector('#keyboardRows [data-krow=\"0\"] [data-krecord-status]').textContent.includes('Recording')") == 'true'
    assert run("""const row=document.querySelector('#keyboardRows [data-krow="0"]');
      const before=fixtureActionRequests.length;
      document.body.dispatchEvent(new KeyboardEvent('keydown',{key:'A',ctrlKey:true,altKey:false,shiftKey:false,bubbles:true,cancelable:true}));
      return fixtureActionRequests.length===before && row.classList.contains('recording') &&
        row.querySelector('[data-f=key]').value==='F10' &&
        row.querySelector('[data-krecord-status]').textContent.includes('at least two');""") == 'true'
    assert run("""const row=document.querySelector('#keyboardRows [data-krow="0"]');
      const before=fixtureActionRequests.length;
      document.body.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape',bubbles:true,cancelable:true}));
      return fixtureActionRequests.length===before && !row.classList.contains('recording') &&
        row.querySelector('[data-f=key]').value==='F10';""") == 'true'
    assert run("""const row=document.querySelector('#keyboardRows [data-krow="0"]');
      const before=fixtureActionRequests.length;
      row.querySelector('[data-krecord]').click();
      document.body.dispatchEvent(new KeyboardEvent('keydown',{key:'j',ctrlKey:true,altKey:true,shiftKey:false,bubbles:true,cancelable:true}));
      return fixtureActionRequests.length===before && row.querySelector('[data-f=key]').value==='J' &&
        row.querySelector('[data-mod=CTRL]').checked && row.querySelector('[data-mod=ALT]').checked &&
        !row.querySelector('[data-mod=SHIFT]').checked && !row.classList.contains('recording') &&
        row.querySelector('summary [data-keycaps]').textContent.includes('J') && changedSections.has('keyboard');""") == 'true'
    assert run("""const rows=[...document.querySelectorAll('#keyboardRows [data-krow]')];
      rows[1].querySelector('[data-krecord]').click();
      const before=rows[1].querySelector('[data-f=key]').value;
      document.body.dispatchEvent(new KeyboardEvent('keydown',{key:'J',ctrlKey:true,altKey:true,shiftKey:false,bubbles:true,cancelable:true}));
      const rejected=rows[1].classList.contains('recording') && rows[1].querySelector('[data-f=key]').value===before &&
        rows[1].querySelector('[data-krecord-status]').textContent.includes('already assigned');
      document.body.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape',bubbles:true,cancelable:true}));
      return rejected && !rows[1].classList.contains('recording');""") == 'true'
    assert run("""const row=document.querySelector('#keyboardRows [data-krow="0"]');
      const key=row.querySelector('[data-f=key]');key.value='K';key.dispatchEvent(new Event('change',{bubbles:true}));
      return row.querySelector('summary [data-keycaps]').textContent.includes('K');""") == 'true'
    run("document.querySelector('#keyboardAdd').click();return true;")
    wait_for(lambda: run("return document.querySelectorAll('#keyboardRows details.shortcut-row').length===3 && document.querySelector('#keyboardRows [data-krow=\"2\"]').open") == 'true')
    run("document.querySelector('#keyboardSave').click();return true;")
    wait_for(lambda: run("return fixtureHotkeySaves.length>=1 && document.querySelector('#toast').textContent.includes('Shortcuts saved')") == 'true')
    assert run("return fixtureHotkeySaves[0].hotkeys.bindings.length===3 && fixtureHotkeySaves[0].hotkeys.bindings[0].key==='K' && fixtureHotkeySaves[0].hotkeys.bindings[0].modifiers.includes('CTRL') && fixtureHotkeySaves[0].hotkeys.bindings[0].modifiers.includes('ALT') && fixtureHotkeySaves[0].hotkeys.bindings.some(binding=>binding.id.startsWith('shortcut-'))") == 'true'

    run("document.querySelector('[data-tab=reference]').click();return true;")
    wait_for(lambda: run("return document.querySelectorAll('#referencePreviewSelector [data-ref-preview]').length===6 && !!document.querySelector('#referencePreview [data-reference-section]')") == 'true')
    assert run("""const selector=[...document.querySelectorAll('#referencePreviewSelector [data-ref-preview]')];
      const checks=[...document.querySelectorAll('#referenceSelection [data-refsection]')];
      return currentTab==='reference' && selector.map(button=>button.dataset.refPreview).join()==='keyboard,steam,dualsense,dualshock4,xbox,ssh' &&
        checks.map(box=>box.dataset.refsection).join()==='keyboard,steam,dualsense,dualshock4,xbox,ssh' &&
        checks.every(box=>!box.checked) && document.querySelector('#downloadReferencePdf').disabled===true &&
        document.querySelectorAll('#referencePreview .ref-group').length===1 &&
        document.querySelector('#referencePreview [data-reference-section]').dataset.referenceSection==='keyboard' &&
        document.querySelector('#referencePreview').textContent.includes('Volume up') &&
        document.querySelector('#referencePreview kbd.keycap')!==null;""") == 'true'
    assert run("return getComputedStyle(document.querySelector('#referenceSelection')).flexWrap === 'wrap'") == 'true'
    run("document.querySelector('#referencePreviewSelector [data-ref-preview=steam]').click();return true;")
    assert run("""return document.querySelector('#referencePreview [data-reference-section]').dataset.referenceSection==='steam' &&
      document.querySelectorAll('#referencePreview .ref-group').length===1 &&
      document.querySelectorAll('#referencePreview .reference-button').length===2 &&
      document.querySelector('#referencePreview').textContent.includes('1.80s') &&
      document.querySelector('#downloadReferencePdf').disabled===true &&
      [...document.querySelectorAll('#referenceSelection input')].every(box=>!box.checked);""") == 'true'
    run("document.querySelector('#referencePreviewSelector [data-ref-preview=ssh]').click();return true;")
    assert run("""const groups=[...document.querySelectorAll('#referencePreview [data-ssh-preview-group]')].map(group=>group.dataset.sshPreviewGroup);
      return groups.join()==='Audio actions,Display profiles and HDR' &&
        document.querySelector('#referencePreview [data-copy-alias]').dataset.copyAlias==='VolumeUp' &&
        document.querySelector('#referencePreview [data-copy-ssh]').dataset.copySsh.endsWith('audio-control volume-up');""") == 'true'
    run("""Object.defineProperty(navigator,'clipboard',{value:{writeText:async text=>{window.copiedCommand=text;}},configurable:true});
      document.querySelector('#referencePreview [data-copy-alias]').click();return true;""")
    wait_for(lambda: run("return window.copiedCommand==='VolumeUp' && document.querySelector('#toast').textContent==='Alias copied.'") == 'true')
    run("document.querySelector('#selectAllReference').click();return true;")
    wait_for(lambda: run("return [...document.querySelectorAll('#referenceSelection input')].every(box=>box.checked) && document.querySelector('#downloadReferencePdf').disabled===false && document.querySelector('#referencePreview [data-reference-section]').dataset.referenceSection==='ssh'") == 'true')
    run("document.querySelector('#clearReference').click();return true;")
    wait_for(lambda: run("return [...document.querySelectorAll('#referenceSelection input')].every(box=>!box.checked) && document.querySelector('#downloadReferencePdf').disabled===true && document.querySelector('#referencePreview [data-reference-section]').dataset.referenceSection==='ssh'") == 'true')
    run("document.querySelector('[data-refsection=keyboard]').click();document.querySelector('[data-refsection=steam]').click();return true;")
    assert run("return !document.querySelector('#downloadReferencePdf').disabled && document.querySelector('#referencePreview [data-reference-section]').dataset.referenceSection==='ssh'") == 'true'
    run("window.__refBefore=fixtureReferenceRequests;document.querySelector('#refreshReference').click();return true;")
    wait_for(lambda: run("return fixtureReferenceRequests===window.__refBefore+1 && document.querySelector('[data-refsection=keyboard]').checked && document.querySelector('[data-refsection=steam]').checked && document.querySelector('#referencePreview [data-reference-section]').dataset.referenceSection==='ssh'") == 'true')
    run("""window.savedPdf=null;window.saveBlob=(blob,filename)=>{window.savedPdf=filename;};
      document.querySelector('#downloadReferencePdf').click();return true;""")
    wait_for(lambda: run("return fixturePdfRequests.length===1 && fixturePdfRequests[0].sections.join()==='keyboard,steam' && window.savedPdf==='fixture-reference.pdf'") == 'true')

    run("document.querySelector('[data-tab=aliases]').click();return true;")
    wait_for(lambda: run("return document.querySelectorAll('#aliasActionRows [data-alias-row]').length===3") == 'true')
    assert run("""const panel=document.getElementById('aliases');
      const allDirect=[...document.querySelectorAll('.tab-panel')].every(p=>p.parentElement&&p.parentElement.classList.contains('view'));
      const rows=[...document.querySelectorAll('#aliasActionRows [data-alias-row]')];
      const up=document.querySelector('[data-alias-primary="builtin:VolumeUp"]').closest('[data-alias-row]');
      const down=document.querySelector('[data-alias-primary="builtin:VolumeDown"]').closest('[data-alias-row]');
      const groups=[...document.querySelectorAll('#aliasActionRows details[data-alias-group]')];
      const saveBar=document.querySelector('#aliasSave').closest('.alias-save-bar');
      return allDirect && panel && panel.parentElement.id==='actions' && panel.getBoundingClientRect().height>100 &&
        rows.length===3 && up.classList.contains('has-alias') && up.querySelector('[data-alias-state]').textContent==='Configured' &&
        !down.classList.contains('has-alias') && down.querySelector('[data-alias-state]').textContent==='Not configured' &&
        up.querySelector('[data-copy-alias]') && up.querySelector('[data-copy-alias]').dataset.copyAlias==='VolumeUp' &&
        up.querySelector('[data-copy-ssh]').dataset.copySsh.endsWith('audio-control volume-up') &&
        !down.querySelector('[data-copy-alias]') && down.querySelector('[data-copy-ssh]').dataset.copySsh.endsWith('audio-control volume-down') &&
        up.querySelector('[data-alias-pending]').hidden &&
        up.querySelector('details.alias-full-command') && !up.querySelector('.alias-full-command').open &&
        up.querySelector('.alias-full-command').textContent.includes('builtin:VolumeUp') &&
        up.querySelector('.alias-full-command').textContent.includes('audio-control volume-up') &&
        !up.textContent.includes('Saved alias') &&
        groups.length===2 && groups.every(group=>!group.open) &&
        saveBar && getComputedStyle(saveBar).position==='sticky' &&
        !!document.querySelector('#aliasSearch') && !!document.querySelector('#sshAdditional') && !document.querySelector('#sshAdditional').hidden &&
        document.querySelectorAll('#sshCatalog details[data-ssh-group]').length===2 &&
        [...document.querySelectorAll('#sshCatalog details[data-ssh-group]')].every(group=>!group.open);""") == 'true'
    run("const group=document.querySelector('#aliasActionRows details[data-alias-group=audio]');group.querySelector('summary').click();await new Promise(resolve=>setTimeout(resolve,0));return group.open;")
    assert run("return document.querySelector('#aliasActionRows details[data-alias-group=audio]').open") == 'true'
    run("""const group=document.querySelector('#aliasActionRows details[data-alias-group=audio]');
      const technical=group.querySelector('details.alias-full-command');
      technical.querySelector('summary').click();
      await new Promise(resolve=>setTimeout(resolve,0));
      window.__aliasDraftInput=document.querySelector('[data-alias-primary="builtin:VolumeDown"]');
      window.__aliasDraftSaved=window.__aliasDraftInput.value;
      window.__aliasDraftInput.value='SamePageDraft';
      window.__aliasDraftInput.dispatchEvent(new Event('input',{bubbles:true}));
      return group.open && technical.open;""")
    assert run("return document.querySelector('#aliasActionRows details[data-alias-group=audio] details.alias-full-command').open && changedSections.has('aliases') && document.querySelector('[data-alias-primary=\"builtin:VolumeDown\"]').value==='SamePageDraft'") == 'true'
    run("await loadAliases(true);pushLocalChange(['action-aliases.json']);await new Promise(resolve=>setTimeout(resolve,280));return true;")
    assert run("""const group=document.querySelector('#aliasActionRows details[data-alias-group=audio]');
      return group.open && group.querySelector('details.alias-full-command').open &&
        document.querySelector('[data-alias-primary=\"builtin:VolumeDown\"]').value==='SamePageDraft' &&
        changedSections.has('aliases');""") == 'true'
    run("""window.__aliasDraftInput.value=window.__aliasDraftSaved;
      window.__aliasDraftInput.dispatchEvent(new Event('input',{bubbles:true}));
      changedSections.delete('aliases');
      await new Promise(resolve=>setTimeout(resolve,0));
      return true;""")
    run("await loadAliases();await new Promise(resolve=>setTimeout(resolve,0));return true;")
    assert run("return document.querySelector('#aliasActionRows details[data-alias-group=audio]').open && document.querySelector('#aliasActionRows details[data-alias-group=audio] details.alias-full-command').open") == 'true'
    run("const search=document.querySelector('#aliasSearch');search.value='Volume up';search.dispatchEvent(new Event('input'));return true;")
    assert run("""const visible=[...document.querySelectorAll('#aliasActionRows [data-alias-row]')].filter(row=>!row.hidden).map(row=>row.querySelector('[data-alias-primary]').dataset.aliasPrimary);
      return visible.join()==='builtin:VolumeUp' && document.querySelector('#aliasSearchStatus').textContent==='1 matching action';""") == 'true'
    run("const search=document.querySelector('#aliasSearch');search.value='displays';search.dispatchEvent(new Event('input'));return true;")
    assert run("""const visible=[...document.querySelectorAll('#aliasActionRows [data-alias-row]')].filter(row=>!row.hidden).map(row=>row.querySelector('[data-alias-primary]').dataset.aliasPrimary);
      return visible.join()==='builtin:DisplayStatus' && document.querySelector('#aliasActionRows details[data-alias-group=displays]').open &&
        document.querySelector('#aliasActionRows details[data-alias-group=audio]').hidden;""") == 'true'
    run("const search=document.querySelector('#aliasSearch');search.value='';search.dispatchEvent(new Event('input'));return true;")
    assert run("""return [...document.querySelectorAll('#aliasActionRows [data-alias-row]')].every(row=>!row.hidden) &&
      document.querySelector('#aliasSearchStatus').textContent==='' &&
      document.querySelector('#aliasActionRows details[data-alias-group=audio]').open &&
      !document.querySelector('#aliasActionRows details[data-alias-group=displays]').open;""") == 'true'
    run("const search=document.querySelector('#aliasSearch');search.value='volumeup';search.dispatchEvent(new Event('input'));return true;")
    assert run("""const visible=[...document.querySelectorAll('#aliasActionRows [data-alias-row]')].filter(row=>!row.hidden).map(row=>row.querySelector('[data-alias-primary]').dataset.aliasPrimary);
      return visible.join()==='builtin:VolumeUp';""") == 'true'
    run("const search=document.querySelector('#aliasSearch');search.value='';search.dispatchEvent(new Event('input'));return true;")
    assert run("return [...document.querySelectorAll('#aliasActionRows [data-alias-row]')].every(row=>!row.hidden) && document.querySelector('#aliasSearchStatus').textContent==='' && document.querySelector('#aliasActionRows details[data-alias-group=audio]').open && !document.querySelector('#aliasActionRows details[data-alias-group=displays]').open") == 'true'
    run("""const up=document.querySelector('[data-alias-primary="builtin:VolumeUp"]');
      up.value='VolumeUpPending';up.dispatchEvent(new Event('input',{bubbles:true}));
      const row=up.closest('[data-alias-row]'),pending=row.querySelector('[data-alias-pending]');
      if (pending.hidden || !pending.textContent.includes('Saved: VolumeUp') || !pending.textContent.includes('Pending edit: VolumeUpPending') ||
          !row.classList.contains('has-pending')) throw Error('Pending alias indicator missing');
      up.value='VolumeUp';up.dispatchEvent(new Event('input',{bubbles:true}));
      if (!row.querySelector('[data-alias-pending]').hidden || row.classList.contains('has-pending')) throw Error('Pending alias indicator did not clear');
      return true;""")
    run("""Object.defineProperty(navigator,'clipboard',{value:{writeText:async text=>{window.copiedCommand=text;}},configurable:true});
      document.querySelector('[data-alias-primary="builtin:VolumeUp"]').closest('[data-alias-row]').querySelector('[data-copy-alias]').click();return true;""")
    wait_for(lambda: run("return window.copiedCommand==='VolumeUp' && document.querySelector('#toast').textContent==='Alias copied.'") == 'true')
    run("document.querySelector('[data-alias-primary=\"builtin:VolumeDown\"]').closest('[data-alias-row]').querySelector('[data-copy-ssh]').click();return true;")
    wait_for(lambda: run("return window.copiedCommand==='~/.local/share/bazzite-companion-manager/bin/audio-control volume-down' && document.querySelector('#toast').textContent==='SSH command copied.'") == 'true')
    run("""const field=document.querySelector('[data-alias-primary="builtin:VolumeDown"]');
      field.value='volumeup';field.dispatchEvent(new Event('input',{bubbles:true}));
      document.querySelector('#aliasSave').click();return true;""")
    wait_for(lambda: run("return document.querySelector('#toast').textContent.includes('already assigned') && !fixtureDownAlias") == 'true')
    assert run("""const down=document.querySelector('[data-alias-primary="builtin:VolumeDown"]').closest('[data-alias-row]');
      return down.classList.contains('has-pending') && !down.querySelector('[data-alias-pending]').hidden &&
        down.querySelector('[data-alias-pending]').textContent.includes('Unsaved new alias: volumeup');""") == 'true'
    run("""const field=document.querySelector('[data-alias-primary="builtin:VolumeDown"]');
      field.value='VolumeLower';field.dispatchEvent(new Event('input',{bubbles:true}));
      document.querySelector('#aliasSave').click();return true;""")
    wait_for(lambda: run("return fixtureDownAlias") == 'VolumeLower')
    wait_for(lambda: run("""const down=document.querySelector('[data-alias-primary="builtin:VolumeDown"]').closest('[data-alias-row]');
      return down.classList.contains('has-alias') && !down.classList.contains('has-pending') &&
        down.querySelector('[data-alias-pending]').hidden &&
        down.querySelector('[data-alias-state]').textContent==='Configured' &&
        down.querySelector('[data-copy-alias]')?.dataset.copyAlias==='VolumeLower';""") == 'true')
    run("const search=document.querySelector('#aliasSearch');search.value='VolumeLower';search.dispatchEvent(new Event('input'));return true;")
    assert run("""const visible=[...document.querySelectorAll('#aliasActionRows [data-alias-row]')].filter(row=>!row.hidden).map(row=>row.querySelector('[data-alias-primary]').dataset.aliasPrimary);
      return visible.join()==='builtin:VolumeDown';""") == 'true'
    run("const search=document.querySelector('#aliasSearch');search.value='';search.dispatchEvent(new Event('input'));return true;")
    run("""const group=document.querySelector('#sshCatalog details[data-ssh-group=displays]');
      group.querySelector('summary').click();return group.open;""")
    run("document.querySelector('#sshCatalog details[data-ssh-group=displays] [data-copy-ssh]').click();return true;")
    wait_for(lambda: run("return window.copiedCommand==='~/.local/share/bazzite-companion-manager/bin/display-profiles list'") == 'true')
    assert run("return !!document.querySelector('#sshPdf') && document.querySelector('#sshStatus').textContent.includes('SSH control method is installed')") == 'true'
    run("document.querySelector('[data-tab=custom]').click();document.querySelector('[data-tab=aliases]').click();await new Promise(resolve=>setTimeout(resolve,0));return true;")
    assert run("""const groups=[...document.querySelectorAll('#aliasActionRows details[data-alias-group]')];
      return groups.every(group=>!group.open) &&
        [...document.querySelectorAll('#aliasActionRows details.alias-full-command')].every(item=>!item.open) &&
        [...document.querySelectorAll('#sshCatalog details[data-ssh-group]')].every(group=>!group.open);""") == 'true'
    run("""
      document.querySelector('[data-tab=clipboard]').click();
      fixtureModules={};fixtureControllers=false;fixtureTransfer=false;
      pushLocalChange(['components.json']);
      return true;
    """)
    wait_for(lambda: run("return currentTab") == 'overview')
    # Uninstalled pages stay in the menu, marked as not installed; their tabs are hidden.
    assert run("""return ['bcm-remote','screens','controllers','clipboard'].every(id=>{
        const item=document.querySelector('#mainNav [data-tab="'+id+'"]');
        return !item.hidden && item.classList.contains('locked') && item.title.endsWith('Not installed');}) &&
      ['keyboard','aliases','reference','steam']
      .every(id=>document.querySelector('[data-tab="'+id+'"]').hidden) &&
      document.querySelector('#dashboardTransfers').closest('.panel').hidden &&
      document.querySelector('#manager-settings #lanWakePanel') !== null;""") == 'true'
    run("document.querySelector('#mainNav [data-tab=screens]').click();return true;")
    wait_for(lambda: run("return currentTab") == 'install')
    run("""
      fixtureModules={'bcm-remote':true,audio:true,displays:true,clipboard:true,keyboard:true,ssh:true};
      fixtureControllers=true;fixtureTransfer=true;
      pushLocalChange(['components.json']);
      return true;
    """)
    wait_for(lambda: run("return document.querySelector('#mainNav .locked') === null") == 'true')
    for section, selector in (('manager-settings', '#managerTheme'), ('screens', '#screenSelect')):
        assert run(f"""
          if(!tab('{section}'))throw Error('Unable to open {section}');
          await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
          const field=document.querySelector('{selector}');
          field.dispatchEvent(new PointerEvent('pointerdown', {{bubbles:true, pointerType:'mouse'}}));
          field.focus({{preventScroll:true}});
          if(document.activeElement!==field||getComputedStyle(field).outlineStyle!=='none')
            throw Error('Pointer focus: '+JSON.stringify({{active:document.activeElement?.id,tab:currentTab,outline:getComputedStyle(field).outlineStyle,visible:field.getClientRects().length}}));
          return true;
        """) == 'true', selector
        assert run(f"""
          const field=document.querySelector('{selector}');
          field.dispatchEvent(new KeyboardEvent('keydown', {{bubbles:true, key:'ArrowDown'}}));
          const style=getComputedStyle(field);
          const hasInsetOutline=style.outlineStyle==='solid' && parseFloat(style.outlineOffset)<0;
          field.blur();
          return hasInsetOutline;
        """) == 'true', selector
    run("document.querySelector('[data-tab=clipboard]').click();return true;")
    for width,height in ((620,480),(620,900),(860,600),(900,680),(1024,768),(1180,760),(1280,800),(1440,900),(1920,1080),(2560,1440),(3840,2160)):
        window.set_default_size(width,height)
        wait_for(lambda: int(run("return innerWidth")) == width)
        overflow = run("""
          const views=[...document.querySelectorAll('.view')], current=document.querySelector('.view.visible');
          const activePanel=document.querySelector('.tab-panel.visible');
          const wasActivePanel=activePanel?activePanel.classList.contains('visible'):false;
          current.classList.remove('visible');
          const overflow=views.filter(view=>{view.classList.add('visible');
            const tooWide=document.documentElement.scrollWidth>innerWidth;
            view.classList.remove('visible');return tooWide;});
          current.classList.add('visible');
          const panelOverflow=[];
          for(const panel of document.querySelectorAll('.tab-panel')){
            const page=panel.closest('.view');
            const wasView=page.classList.contains('visible'),wasPanel=panel.classList.contains('visible');
            page.classList.add('visible');panel.classList.add('visible');
            if(activePanel&&activePanel!==panel)activePanel.classList.remove('visible');
            if(document.documentElement.scrollWidth>innerWidth)panelOverflow.push(panel.id);
            panel.classList.toggle('visible',wasPanel);
            if(!wasView)page.classList.remove('visible');
          }
          if(activePanel&&wasActivePanel)activePanel.classList.add('visible');
          return overflow.map(view=>view.id).concat(panelOverflow).join(',');
        """)
        assert not overflow,(width,overflow)
        assert run("""
          const view=document.querySelector('#screens');
          view.classList.add('visible');
          const select=document.querySelector('#screenSelect');
          select.replaceChildren(new Option('A'.repeat(140),'long'));
          const field=select.getBoundingClientRect();
          const button=document.querySelector('#screenNew').getBoundingClientRect();
          view.classList.remove('visible');
          return field.right<=innerWidth && (field.right<=button.left||field.bottom<=button.top);
        """) == 'true'
    run("document.querySelector('[data-tab=diagnostics]').click();return true;")
    wait_for(lambda: run("return document.querySelectorAll('#diagnosticCategories .diagnostic-category').length") == '6')
    assert run("""const root=document.querySelector('#diagnosticCategories');
      const categories=[...root.querySelectorAll('.diagnostic-category')];
      const text=document.documentElement.textContent;
      return categories.map(item=>item.dataset.diagnosticCategory).join() === 'dependencies,services,network,controllers-input,displays-session,sunshine-streaming' &&
        categories.every(item=>item.tagName==='DETAILS' && item.querySelector(':scope > summary') && item.querySelector('.check-list')) &&
        root.textContent.includes('Not checked') &&
        !root.textContent.includes('No issues') &&
        !/(Failed|Passed|Warning|Warnings|Unavailable|Unsupported|Disabled|Not checked)\\s*·\\s*\\1/.test(text) &&
        !root.querySelector('[data-diagnostic-category=dependencies]').textContent.includes('Sunshine') &&
        root.querySelector('[data-diagnostic-category=sunshine-streaming]').textContent.includes('Sunshine') &&
        root.querySelector('[data-diagnostic-category=dependencies]').textContent.includes('python3') &&
        !!document.querySelector('#runDiagnostic') && !!document.querySelector('#refreshDiagnosticState') &&
        !!document.querySelector('#exportSupportBundle') &&
        !document.querySelector('#diagnosticRawDetails').open;""") == 'true'
    assert run("""const root=document.querySelector('#diagnosticCategories');
      const rects=[...root.querySelectorAll('.diagnostic-category')].map(item=>item.getBoundingClientRect());
      const rr=root.getBoundingClientRect();
      const controls=document.querySelector('#diagnosticToolbar .controls');
      return getComputedStyle(root).gridTemplateColumns.split(' ').filter(Boolean).length===1 &&
        rects.length===6 && rects.every(rect=>rect.left>=rr.left-1 && rect.right<=rr.right+1 && rect.width>=rr.width-2) &&
        rects.every((rect,index)=>index===0||rect.top>=rects[index-1].bottom-1) &&
        ['runDiagnostic','refreshDiagnosticState','exportSupportBundle'].every(id=>controls.contains(document.getElementById(id)));""") == 'true'
    run("document.querySelector('#runDiagnostic').click();return true;")
    wait_for(lambda: run("return document.querySelector('#diagnosticLog').textContent.includes('Fixture diagnostics output') && document.querySelector('#diagnosticSummaryText').textContent.includes('passed')") == 'true')
    assert run("""const allRows=[...document.querySelectorAll('#diagnosticCategories .check-row')];
      const counts={};for(const row of allRows)counts[row.dataset.status]=(counts[row.dataset.status]||0)+1;
      const sunshine=document.querySelector('[data-diagnostic-category=sunshine-streaming]');
      const deps=document.querySelector('[data-diagnostic-category=dependencies]');
      const categories=[...document.querySelectorAll('#diagnosticCategories .diagnostic-category')];
      const issueCats=categories.filter(item=>item.querySelector('.check-row[data-status=failed],.check-row[data-status=warning]'));
      return document.querySelector('[data-diagnostic-count=failed]').textContent==='Failed · '+(counts.failed||0) &&
        document.querySelector('[data-diagnostic-count=passed]').textContent==='Passed · '+(counts.passed||0) &&
        counts.failed>=1 && issueCats.length>=1 && issueCats.every(item=>item.open) &&
        sunshine.tagName==='DETAILS' && sunshine.open &&
        sunshine.querySelector('.check-list').contains([...sunshine.querySelectorAll('.check-row')].find(row=>['failed','warning'].includes(row.dataset.status))) &&
        deps.tagName==='DETAILS' && deps.open===issueCats.includes(deps) &&
        !/(Failed|Passed|Warning|Warnings|Unavailable|Unsupported|Disabled|Not checked)\\s*·\\s*\\1/.test(document.documentElement.textContent) &&
        !document.querySelector('#diagnosticCategories').textContent.includes('No issues') &&
        !document.querySelector('#diagnosticRawDetails').open &&
        !!document.querySelector('#diagnosticLog').closest('details#diagnosticRawDetails') &&
        !document.querySelector('#diagnosticCategories .check-passed');""") == 'true'
    run("const cat=document.querySelector('[data-diagnostic-category=sunshine-streaming]');cat.querySelector(':scope>summary').click();await new Promise(resolve=>setTimeout(resolve,0));return cat.open;")
    assert run("return document.querySelector('[data-diagnostic-category=sunshine-streaming]').open") == 'false'
    run("renderDiagnostics();await new Promise(resolve=>setTimeout(resolve,0));return true;")
    assert run("return document.querySelector('[data-diagnostic-category=sunshine-streaming]').open") == 'false'
    run("const cat=document.querySelector('[data-diagnostic-category=dependencies]');if(!cat.open)cat.querySelector(':scope>summary').click();await new Promise(resolve=>setTimeout(resolve,0));return cat.open;")
    assert run("return document.querySelector('[data-diagnostic-category=dependencies]').open") == 'true'
    run("renderDiagnostics();await new Promise(resolve=>setTimeout(resolve,0));return true;")
    assert run("return document.querySelector('[data-diagnostic-category=dependencies]').open") == 'true'
    assert run("""return !!document.querySelector('#openBugReport') &&
      ['runDiagnostic','refreshDiagnosticState','exportSupportBundle','openBugReport'].every(id=>document.querySelector('#diagnosticToolbar .controls').contains(document.getElementById(id))) &&
      !!document.querySelector('#diagnostics #bugReportDetails') &&
      !document.querySelector('#bugReportDetails').open &&
      !document.querySelector('#bugReportDetails').closest('details#diagnosticRawDetails') &&
      document.querySelector('#bugReportDetails').previousElementSibling.id==='diagnosticRawDetails' &&
      document.querySelector('#bugReportDetails').nextElementSibling.querySelector('h3').textContent==='Safety' &&
      document.querySelector('#bugIncludeSystem').checked &&
      !!document.querySelector('#bugArea') && document.querySelectorAll('#bugArea option').length===10 &&
      document.querySelector('#bugTitle').maxLength===120 &&
      ['bugSteps','bugActual'].every(id=>document.getElementById(id).rows===3) &&
      ['bugOpenGitHub','bugCopyReport','bugExportBundle'].every(id=>!!document.getElementById(id));""") == 'true'
    run("document.querySelector('#openBugReport').click();return true;")
    wait_for(lambda: run("return document.querySelector('#bugReportDetails').open && document.querySelector('#bugPreview').textContent.includes('Bazzite Companion: fixture')") == 'true')
    assert run("return requests.includes('/api/diagnostics/bug-report')") == 'true'
    run("""const set=(id,value)=>{const el=document.getElementById(id);el.value=value;el.dispatchEvent(new Event(el.type==='checkbox'?'change':'input',{bubbles:true}));};
      set('bugArea','Remote Streaming');set('bugTitle','Streaming stops');set('bugSteps','1. Open streaming');set('bugActual','Expected video; saw stop.');
      return true;""")
    assert run("""const preview=document.querySelector('#bugPreview').textContent;
      return preview.includes('# Streaming stops — Remote Streaming') &&
        preview.includes('### Steps to reproduce') && preview.includes('1. Open streaming') &&
        preview.includes('Expected video; saw stop.') &&
        preview.includes('### System summary') && preview.includes('Bazzite Companion: fixture');""") == 'true'
    run("const box=document.querySelector('#bugIncludeSystem');box.checked=false;box.dispatchEvent(new Event('change',{bubbles:true}));return true;")
    assert run("return !document.querySelector('#bugPreview').textContent.includes('### System summary')") == 'true'
    run("const box=document.querySelector('#bugIncludeSystem');box.checked=true;box.dispatchEvent(new Event('change',{bubbles:true}));return true;")
    assert run("return document.querySelector('#bugPreview').textContent.includes('### System summary')") == 'true'
    run("document.querySelector('#bugOpenGitHub').click();return true;")
    wait_for(lambda: run("return fixtureBugReportPayload !== null") == 'true')
    assert run("""return fixtureBugReportPayload.title==='Streaming stops — Remote Streaming' &&
      fixtureBugReportPayload.body.includes('### Steps to reproduce') &&
      fixtureBugReportPayload.body.includes('1. Open streaming') &&
      fixtureBugReportPayload.body.includes('Expected video; saw stop.') &&
      fixtureBugReportPayload.body.includes('### System summary') &&
      fixtureBugReportPayload.body.includes('Bazzite Companion: fixture') &&
      Object.keys(fixtureBugReportPayload).sort().join(',')==='body,title';""") == 'true'
    window.set_default_size(900,680)
    wait_for(lambda: int(run("return innerWidth")) == 900)
    assert run("""const details=document.querySelector('#bugReportDetails');
      document.querySelector('#bugPreview').textContent='LongToken'.repeat(600);
      const preview=document.querySelector('#bugPreview').getBoundingClientRect();
      const box=details.getBoundingClientRect();
      return details.scrollWidth<=details.clientWidth+1 && box.right<=innerWidth &&
        preview.right<=innerWidth && document.documentElement.scrollWidth<=innerWidth+1;""") == 'true'
    view.set_zoom_level(1.5)
    run("await new Promise(resolve=>requestAnimationFrame(resolve));return true;")
    assert run("return document.documentElement.scrollWidth<=innerWidth+1 && document.querySelector('#bugReportDetails').getBoundingClientRect().right<=innerWidth+1") == 'true'
    run("document.querySelector('[data-tab=manager-settings]').click();document.querySelector('[data-tab=diagnostics]').click();return true;")
    wait_for(lambda: run("return document.querySelectorAll('#diagnosticCategories .diagnostic-category').length") == '6')
    assert run("""const categories=[...document.querySelectorAll('#diagnosticCategories .diagnostic-category')];
      const issueCats=categories.filter(item=>item.querySelector('.check-row[data-status=failed],.check-row[data-status=warning]'));
      const deps=document.querySelector('[data-diagnostic-category=dependencies]');
      return currentTab==='diagnostics' && issueCats.length>=1 && issueCats.every(item=>item.open) &&
        deps && deps.open===issueCats.includes(deps) && !document.querySelector('#diagnosticRawDetails').open &&
        !document.querySelector('#bugReportDetails').open;""") == 'true'
    view.set_zoom_level(1.0)
    window.set_default_size(1180,760)
    wait_for(lambda: int(run("return innerWidth")) == 1180)
    run("updateBugPreview();return true;")
    run("document.querySelector('[data-tab=guides]').click();return true;")
    for theme in ('light','dark','system'):
        selected = repr(theme)
        run(f"""
          const field=document.querySelector('#managerTheme');
          field.value={selected};field.dispatchEvent(new Event('change'));
          document.querySelector('#guideSearch').value='Requirements';
          tab('guides','docs-dependencies');
          return true;
        """)
        wait_for(lambda: run(f"return preferences.theme==={selected}") == 'true')
        assert run("""
          const notice=managerClosedNotice();
          document.body.append(notice);
          const css=getComputedStyle(notice),body=getComputedStyle(document.body);
          const ok=css.color===body.color && css.backgroundColor===body.backgroundColor &&
                   css.color!==css.backgroundColor && notice.textContent.includes('Manager closed');
          notice.remove();
          return ok;
        """) == 'true'
        for width in (860,1440):
            window.set_default_size(width,760)
            wait_for(lambda: int(run("return innerWidth")) == width)
            assert run("""
              const article=document.querySelector('#guideContent');
              return article.dataset.guide==='docs-dependencies' &&
                article.querySelectorAll('.guide-table[tabindex="0"]').length>=2 &&
                [...article.querySelectorAll('.guide-table')].every(table=>table.getBoundingClientRect().right<=innerWidth) &&
                document.documentElement.scrollWidth<=innerWidth;
            """) == 'true'
    run("tab('clipboard');return true;")
    for zoom in (1.25,1.5,2):
        view.set_zoom_level(zoom)
        run("await new Promise(resolve=>requestAnimationFrame(resolve));return true;")
        assert run("return document.documentElement.scrollWidth <= innerWidth") == 'true'
    verify_visual_layout(run, view, window)
    assert run("""
      const original=api,steps=[],watch=watchComponentOperation;
      tab('manager-settings');
      lastState={application:{installed:false}};
      bcmCompanion.ask=async()=>true;
      const requirements={components:['bcm-remote'],services:{'bcm-remote':true},connections:['tailscale'],streaming:true};
      pendingConfigBackup={doc:{},preview:{requirements,counts:{automations:1},skippedCustomActions:{}}};
      api=async(path,data)=>{
        if(path==='/api/install/preview'){steps.push('plan');return {components:requirements.components};}
        if(path==='/api/install/start'){steps.push(data.components[0]);return {jobToken:'install'};}
        if(path==='/api/launcher/install'){steps.push('launcher');return {menu_refreshed:true};}
        if(path==='/api/backup/restore'){steps.push('restore');return {activate:requirements.services,warnings:[],
           configureStreaming:true,connections:requirements.connections};}
        if(path==='/api/components/activation'){steps.push('start');return {};}
        if(path==='/api/lan/remote/status')return {};
        if(path==='/api/lan/remote'&&data?.operation){steps.push(data.operation);return {};}
        return original(path,data);
      };
      try{
        watchComponentOperation=async()=>({success:false});
        await $('restoreConfigBackup').onclick();
        if(!pendingConfigBackup||steps.join()!=='plan,bcm-remote')return false;
        steps.length=0;
        watchComponentOperation=async()=>({success:true});
        await $('restoreConfigBackup').onclick();
        return steps.join()==='plan,bcm-remote,launcher,restore,start,streaming-configure,connection-tailscale';
      }finally{api=original;watchComponentOperation=watch;}
    """) == 'true'
    window.destroy()


def exercise_packaged_live_transfer(pyz, profile):
    from file_transfer import Transfers, access
    profile.mkdir()
    app = profile/'.local/share/bazzite-companion-manager'
    from zipfile import ZipFile
    with ZipFile(pyz) as package:
        for path,member in (('backend/release.json','release.json'),('backend/file_transfer.py','file_transfer.py'),
                            *((f'remote-app/{name}',f'BCM-Remote/{name}') for name in ('index.html','sw.js','file-transfer.js'))):
            output = app/path
            output.parent.mkdir(parents=True,exist_ok=True)
            output.write_bytes(package.read(member))
    token = secrets.token_urlsafe(32)
    read_fd, write_fd = os.pipe()
    with os.fdopen(write_fd,'wb') as pipe:
        pipe.write(token.encode('ascii'))
    code = """
import runpy, sys
from pathlib import Path
home = Path(sys.argv.pop(1))
Path.home = classmethod(lambda cls: home)
sys.argv = sys.argv[1:]
sys.path.insert(0, sys.argv[0])
runpy.run_path(sys.argv[0], run_name='test_bootstrap')['launch'](Path(sys.argv[0]))
"""
    try:
        manager = subprocess.Popen([sys.executable,'-c',code,str(profile),str(pyz),
                                    '--no-browser','--restart-fd',str(read_fd)],
                                   pass_fds=(read_fd,),stdout=subprocess.PIPE,text=True)
    finally:
        os.close(read_fd)
    view = WebKit.WebView(network_session=WebKit.NetworkSession.new_ephemeral())
    window = Gtk.Window(default_width=1180,default_height=760,child=view)
    try:
        with selectors.DefaultSelector() as selector:
            selector.register(manager.stdout,selectors.EVENT_READ)
            assert selector.select(10), 'Packaged Manager did not start'
            address = re.search(r'127\.0\.0\.1:\d+',manager.stdout.readline())
        assert address, 'Packaged Manager did not report its loopback address'
        origin = 'http://' + address[0]
        with urlopen(Request(origin+'/api/manager/changes', headers={'X-Bazzite-Token':token}),timeout=5) as response:
            assert response.status == 200
        window.present()
        view.load_uri(origin+'/?token='+token)
        run = browser_script(view)
        wait_for(lambda: not view.is_loading())
        wait_for(lambda: run("return currentTab") == 'install')
        run("document.querySelector('[data-tab=clipboard]').click();return true;")
        wait_for(lambda: 'No recent transfers' in run("return document.querySelector('#transferActivity').textContent"))

        spool = Transfers(profile/'.config/bazzite-companion-manager')
        inbox = profile/'inbox'
        inbox.mkdir()
        with patch.object(Path,'home',return_value=profile), patch.object(access,'ROOT',spool.base):
            spool.set_folder(inbox)
        wait_for(lambda: 'inbox' in run("return document.querySelector('#transferFolder').textContent"),seconds=5)

        # A slow host status check must not delay live transfer notifications.
        # Hold its real response until both pages have shown a saved file.
        wait_for(lambda: run("return !liveRunning && !livePending.size && liveTimer===undefined") == 'true')
        run("""
          const original=api;
          window.transferReads=0;
          api=async (...args)=>{
            const result=await original(...args);
            if(args[0]==='/api/file-transfer')window.transferReads++;
            if(args[0]==='/api/state')await new Promise(resolve=>window.releaseState=resolve);
            return result;
          };
          queueLive(['*']);
          return true;
        """)
        wait_for(lambda: run("return !!window.releaseState && liveRunning") == 'true')
        previous_reads = 0
        for index, name, panel in (('1','From Remote.txt','transferActivity'),('2','New on Dashboard.txt','dashboardTransfers')):
            page = 'clipboard' if index == '1' else 'overview'
            wait_for(lambda: run(f"""
              return currentTab==='{page}' && !transferRead && window.transferReads>{previous_reads};
            """) == 'true')
            key = index*32
            with patch.object(Path,'home',return_value=profile), patch.object(access,'ROOT',spool.base):
                result = spool.receive(key,'a'*32,name,7,BytesIO(b'fixture'),lambda: None)
            assert result == {'state':'completed','name':name}, result
            assert (inbox/name).read_bytes() == b'fixture'
            assert any(row['id']==key and row['state']=='completed' for row in spool.activity()['recent'])
            try:
                wait_for(lambda: run(f"""
                  const panel = document.getElementById('{panel}');
                  const row = panel.querySelector('[data-id="{key}"]');
                  return !!row && row.querySelector('small').textContent.includes('Saved on this PC');
                """) == 'true',seconds=5)
            except AssertionError as error:
                detail = run(f"""
                  return JSON.stringify({{page:currentTab,visible:!document.hidden,
                    status:document.querySelector('#{panel} [data-id="{key}"] small')?.textContent,
                    pending:[...livePending],liveRunning,transferRead:!!transferRead,
                    reads:window.transferReads}});
                """)
                raise AssertionError(f'{name} saved on disk but {panel} did not show completion: {detail}') from error
            assert run(f"""return document.querySelector('#{panel} [data-id="{key}"] strong').textContent""") == name
            previous_reads = int(run("return window.transferReads"))
            run("document.querySelector('[data-tab=overview]').click();return true;")
        run("window.releaseState();return true;")
    finally:
        window.destroy()
        manager.terminate()
        manager.communicate(timeout=10)


def exercise_fresh_aliases(html, origin):
    """Open Actions -> Aliases & SSH on a fresh load without visiting Displays."""
    session = WebKit.NetworkSession.new_ephemeral()
    view = WebKit.WebView(network_session=session)
    window = Gtk.Window(default_width=1180, default_height=760)
    window.set_child(view)
    window.present()
    view.load_html(html.replace('__SESSION_TOKEN__','fixture')
                   .replace('__CONTROLLER_GLYPHS__','{}').replace('<head>','<head>'+FIXTURE,1),
                   origin)
    run = browser_script(view)
    wait_for(lambda: not view.is_loading())
    wait_for(lambda: run("return document.querySelector('#dependencyInventory').textContent.includes('Sunshine')") == 'true')
    assert run("return currentTab==='overview' && !requests.includes('/api/screens')") == 'true'
    run("document.querySelector('#mainNav [data-tab=actions]').click();return true;")
    run("document.querySelector('.subtabs [data-tab=aliases]').click();return true;")
    wait_for(lambda: run("return currentTab") == 'aliases')
    wait_for(lambda: run("return document.querySelectorAll('#aliasActionRows [data-alias-row]').length") == '3')
    assert run("""const groups=[...document.querySelectorAll('#aliasActionRows details[data-alias-group]')];
      return currentTab==='aliases' && document.querySelector('#aliases').classList.contains('visible') &&
        groups.length===2 && groups.map(group=>group.dataset.aliasGroup).join()==='audio,displays' &&
        groups.every(group=>!group.open) &&
        document.querySelectorAll('#aliasActionRows [data-alias-row]').length===3 &&
        document.querySelector('#sshCatalog details[data-ssh-group]')!==null &&
        !requests.includes('/api/screens');""") == 'true'
    run("""const field=document.querySelector('[data-alias-primary="builtin:VolumeDown"]');
      field.value='FreshAliasDraft';field.dispatchEvent(new Event('input',{bubbles:true}));
      return true;""")
    for _ in range(2):
        run("document.querySelector('[data-tab=steam]').click();return true;")
        wait_for(lambda: run("return currentTab==='steam' && document.querySelector('#actionTestOperation').options.length>0") == 'true')
        assert run('''const input=document.querySelector('#actionSearch');
          input.value='__no_matching_action__';input.dispatchEvent(new Event('input'));
          const empty=document.querySelector('#actionTestExecute').disabled &&
            document.querySelector('#actionTestOperation').options.length===0;
          input.value='';input.dispatchEvent(new Event('input'));
          return empty && !document.querySelector('#actionTestExecute').disabled;''') == 'true'
        run("document.querySelector('[data-tab=custom]').click();return true;")
        wait_for(lambda: run("return currentTab==='custom' && document.querySelectorAll('#customActionsList [data-custom-action]').length===2") == 'true')
        run("document.querySelector('[data-tab=aliases]').click();return true;")
        wait_for(lambda: run("return currentTab==='aliases'") == 'true')
        assert run('''return document.querySelectorAll('#aliasActionRows [data-alias-row]').length===3 &&
          document.querySelector('[data-alias-primary="builtin:VolumeDown"]').value==='FreshAliasDraft' &&
          changedSections.has('aliases');''') == 'true'
        run("await new Promise(resolve=>setTimeout(resolve,260));return true;")
        assert run('''return document.querySelector('[data-alias-primary="builtin:VolumeDown"]').value==='FreshAliasDraft';''') == 'true'
    run("document.querySelector('#aliasSave').click();return true;")
    wait_for(lambda: run("return fixtureDownAlias") == 'FreshAliasDraft')
    assert run("return !requests.includes('/api/screens')") == 'true'
    assert run("return window.__pageErrors.join(' | ')") == ''
    window.destroy()


if __name__ == '__main__':
    Gtk.init()
    root = Path(__file__).resolve().parents[1]
    html = manager_page()
    sys.path.insert(0,str(root))
    from build_release import build_pyz, current_version

    with TemporaryDirectory() as work:
        staging = Path(work)
        pyz = build_pyz(current_version(),staging)
        payload = staging/'payload'
        sys.path.insert(0,str(root/'sources'))
        from release_manager import extract_payload
        extract_payload(pyz,payload)
        sys.path.insert(0,str(payload))
        from manager_http import Handler, LocalServer

        class PreviewHandler(Handler):
            def do_POST(self):
                if self.path == '/api/lan/remote/hostname':
                    return super().do_POST()
                self.send_error(404)

        with LocalServer(('127.0.0.1',0),PreviewHandler) as server:
            server.secret = 'fixture'
            origin = f'http://127.0.0.1:{server.server_port}/'
            worker = Thread(target=server.serve_forever,kwargs={'poll_interval':.05},daemon=True)
            worker.start()
            try:
                exercise_quick_layout(html,origin)
                exercise(html,origin,1180)
                exercise_fresh_aliases(html,origin)
            finally:
                server.shutdown()
                worker.join()
        exercise_packaged_live_transfer(pyz,staging/'live-profile')
    print('WebKitGTK verified Manager layouts, live packaged File Transfer, controller wake, pairing, DNS and uninstall feedback.')
