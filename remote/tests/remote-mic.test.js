import test from 'node:test';
import assert from 'node:assert/strict';
import {RemoteMicController,remoteMicAvailable} from '../public/remote-mic.js';

const pc={id:'fixture',endpoint:'https://fixture.invalid',scopes:['remote-mic']};
test('microphone requires explicit secure permission',()=>{
  assert.equal(remoteMicAvailable(pc),true);
  assert.equal(remoteMicAvailable({...pc,scopes:[]}),false);
  assert.equal(remoteMicAvailable({...pc,endpoint:'http://fixture.invalid'}),false);
  assert.equal(remoteMicAvailable(pc,{remoteMicReady:false}),false);
  assert.equal(new RemoteMicController().isActive(),false);
});

test('one capture across standalone and streaming, late permission cannot replace a new track',async t=>{
  const mic=new RemoteMicController();
  const track=()=>Object.assign(new EventTarget(),{readyState:'live',stop(){this.readyState='ended';}});
  const media=track=>({getTracks:()=>[track],getAudioTracks:()=>[track]});
  const old=track(),current=track();
  let resolveFirst,requests=0;
  const first=new Promise(resolve=>{resolveFirst=resolve;});
  Object.defineProperty(globalThis,'navigator',{configurable:true,value:{mediaDevices:{
    getUserMedia:()=>++requests===1?first:Promise.resolve(media(current)),
  }}});
  globalThis.WebSocket=class extends EventTarget{
    static OPEN=1;
    readyState=1;
    bufferedAmount=0;
    frames=[];
    constructor(url){
      super();
      assert.equal(url,'wss://fixture.invalid/bcm/v1/remote-mic-socket');
      queueMicrotask(()=>this.dispatchEvent(new MessageEvent('message',{data:'{"type":"ready","opus":false}'})));
    }
    send(frame){this.frames.push(frame);}
    close(){this.readyState=3;}
  };
  globalThis.AudioContext=class{
    state='running';
    createMediaStreamSource(){return {connect(){},disconnect(){}};}
    createScriptProcessor(){return {connect(){},disconnect(){}};}
    async close(){this.state='closed';}
  };
  t.after(()=>mic.stop());
  const pending=mic.start(pc);
  mic.stop();
  assert.ok(await mic.start(pc));
  resolveFirst(media(old));
  assert.equal(await pending,false);
  assert.equal(old.readyState,'ended');
  assert.equal(mic.stream.getTracks()[0],current);
  await mic.start(pc,'streaming');
  mic.onStreamingStopped();
  assert.equal(mic.state,'active');
  assert.equal(requests,2);
  const silence={inputBuffer:{getChannelData:()=>new Float32Array(480)}};
  mic.processor.onaudioprocess(silence);
  assert.equal(mic.socket.frames[0].byteLength,973);
  mic.toggleMute();
  mic.processor.onaudioprocess(silence);
  assert.equal(mic.socket.frames.length,2);
  mic.toggleMute();
  mic.socket.bufferedAmount=50000;
  mic.processor.onaudioprocess(silence);
  assert.equal(mic.socket.frames.length,3);
  assert.equal(mic.level,0);
  await new Promise(resolve=>setTimeout(resolve,100));
  mic.processor.onaudioprocess({inputBuffer:{getChannelData:()=>new Float32Array(480).fill(.5)}});
  assert.equal(mic.level,1);
  mic.toggleMute();
  assert.equal(mic.level,0);
  mic.recovering=true;
  mic.state='reconnecting';
  mic.socket.dispatchEvent(new Event('close'));
  assert.ok(mic.reconnectTimer);
  assert.equal(current.readyState,'ended');
  mic.stop();
  assert.equal(mic.reconnectTimer,null);
  assert.equal(mic.watchdogTimer,null);
  mic.origin='streaming';
  mic.desired=true;
  mic.onStreamingStopped();
  assert.equal(mic.isActive(),false);
});
