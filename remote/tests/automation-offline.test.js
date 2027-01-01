import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {runInNewContext} from 'node:vm';
import {equal} from '../public/model.js';

const source=readFileSync(new URL('../src/app/sync.js',import.meta.url),'utf8');

function fixture(){
  const pair={id:'one',device:'device',endpoint:'https://example.test',scopes:['automation'],autoSync:true};
  const runtime={connection:'Online'};
  const sent=[];
  const context={view:{addEventListener(){}},paired:[pair],state:()=>runtime,structuredClone,equal,selected:'two',
    localId:()=>'a'.repeat(32),save:async pc=>(context.paired[0]=structuredClone(pc)),
    request:async(pc,route,body)=>{
      if(body.op==='list')return {items:[{id:'one',stamp:'first',kind:'profile',history:['private'],steps:[]}]};
      sent.push(body);
      if(runtime.conflict)throw Error('Conflict');
      return {message:'Saved.'};
    }};
  const reload=()=>runInNewContext(source+'\n;({automationRequest,flushAutomations})',{...context,paired:context.paired});
  return {pair,runtime,sent,reload,context};
}

test('offline drafts survive restart and never queue live commands',async()=>{
  const {pair,runtime,sent,reload,context}=fixture();
  const api=reload();
  await api.automationRequest(pair,{op:'list'});
  assert.ok(!JSON.stringify(context.paired).includes('private'));
  runtime.connection='Offline';
  for(const op of ['run','launch','register','cancel','validate','quitGame'])
    await assert.rejects(api.automationRequest(pair,{op,id:'one'}));
  await api.automationRequest(pair,{op:'save',kind:'routine',steps:[],name:'Draft'});
  const next=reload();
  const pending=await next.automationRequest(pair,{op:'list'});
  assert.equal(pending.pendingCount,1);
  const draft=pending.items.find(r=>r.pending);
  await next.automationRequest(pair,{op:'save',kind:'routine',id:draft.id,name:'Edited',steps:[]});
  assert.equal(sent.length,0);
  runtime.connection='Online';
  await next.flushAutomations(pair);
  assert.equal(sent.length,1);
  assert.equal(sent[0].name,'Edited');
  assert.equal(sent[0].createKey,draft.id);
  assert.equal(context.paired[0].ruleQueue.length,0);
});

test('a stale removal retains the edit stamp and cannot cross pairing boundaries',async()=>{
  const {pair,runtime,sent,reload,context}=fixture();
  const api=reload();
  await api.automationRequest(pair,{op:'list'});
  runtime.connection='Offline';
  await api.automationRequest(pair,{op:'remove',id:'one',stamp:'first'});
  runtime.connection='Online';
  runtime.conflict=true;
  await api.flushAutomations(pair);
  assert.equal(sent[0].stamp,'first');
  assert.equal(context.paired[0].ruleQueue.length,1);
  assert.ok(context.paired[0].ruleError);
  context.paired[0].device='new';
  await assert.rejects(api.flushAutomations(pair));
  assert.equal(sent.length,1);
});

test('offline changes coalesce and revoking automation blocks pending writes',async()=>{
  const {pair,runtime,sent,reload,context}=fixture();
  const api=reload();
  await api.automationRequest(pair,{op:'list'});
  runtime.connection='Offline';
  await api.automationRequest(pair,{op:'save',kind:'schedule',name:'Draft',steps:[]});
  const draft=(await api.automationRequest(pair,{op:'list'})).items.find(r=>r.pending);
  await api.automationRequest(pair,{op:'disable',id:draft.id});
  assert.equal(context.paired[0].ruleQueue[0].data.enabled,false);
  await api.automationRequest(pair,{op:'remove',id:draft.id});
  assert.equal(context.paired[0].ruleQueue.length,0);
  for(const op of ['disable','enable'])await api.automationRequest(pair,{op,id:'one',stamp:'first'});
  assert.equal(context.paired[0].ruleQueue.length,1);
  context.paired[0].scopes=[];
  runtime.connection='Online';
  await assert.rejects(api.flushAutomations(pair));
  assert.equal(sent.length,0);
});
