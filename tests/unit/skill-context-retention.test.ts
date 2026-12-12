import assert from 'node:assert/strict';
import test from 'node:test';
import {resolve} from 'node:path';
import {loadConfig} from '@cader/config';
import {createLiveRuntime} from '@cader/dsh-adapter';
import type {StreamChunk} from '@cader/dsh-adapter';

test('actual DSH projects only current Available state while retaining real tool feedback',async(t)=>{
 const old=process.env.CADER_AVAILABLE_FIXTURE;process.env.CADER_AVAILABLE_FIXTURE='offline-available-fixture';
 const config=await loadConfig(process.cwd());config.profiles=config.profiles.map(p=>({...p,api_key_env:'CADER_AVAILABLE_FIXTURE'}));
 const runtime=await createLiveRuntime({...config,root:process.cwd(),runDirectory:resolve('.cader/tests/current-available')});
 let state=0;const requests:string[]=[];
 runtime.ctx.on('llm/stream',async function*(request):AsyncGenerator<StreamChunk>{
  requests.push(JSON.stringify(request.messages));
  if(state<3){const id=('available-step-'+state)as Extract<StreamChunk,{type:'tool-call-delta'}>['id'];yield{type:'block-start',index:0,blockType:'tool-call'};yield{type:'tool-call-delta',index:0,id,name:'fixture_advance_available',argumentsDelta:'{}'};yield{type:'block-end',index:0,block:{type:'tool-call',id,name:'fixture_advance_available',arguments:'{}'}};yield{type:'finish',reason:{kind:'tool-calls'}};}
  else{yield{type:'block-start',index:0,blockType:'text'};yield{type:'text-delta',index:0,text:'Complete readonly fixture.'};yield{type:'block-end',index:0,block:{type:'text',text:'Complete readonly fixture.'}};yield{type:'finish',reason:{kind:'stop'}};}
 });
 try{
  const result=await runtime.run('MainAgent','Readonly current-state fixture. No provider or CAD.',{harnessTask:true,skill:'progressive-drawing',skillResource:'verification-and-repair',taskState:()=>({current_snapshot_marker:'CURRENT_AVAILABLE_'+state,diagnostic:'x'.repeat(12000),phase:state===3?'vision':'correcting',quality_accepted:false}),onlyTools:['fixture_advance_available'],extraTools:[{name:'fixture_advance_available',description:'Advance fixture status only.',parameters:{type:'object',properties:{},additionalProperties:false},output:{schema:{type:'string'},render:(_a,v)=>[{type:'text',text:String(v)}]},async execute(){return 'READONLY_HISTORY_'+state++;}}]});
  assert.equal(result.status,'succeeded');assert.equal(requests.length,4);
  t.diagnostic(JSON.stringify({request_chars:requests.map(s=>s.length),state_copies:requests.map(s=>s.split('CURRENT_AVAILABLE_').length-1),real_provider:false,real_CAD:false}));
  for(const [i,s]of requests.entries()){assert.equal(s.split('CURRENT_AVAILABLE_').length-1,1,'old Available task/budget/image snapshots must not remain in model history');assert(s.includes('CURRENT_AVAILABLE_'+i));for(let j=0;j<i;j++){assert(!s.includes('CURRENT_AVAILABLE_'+j));assert(s.includes('READONLY_HISTORY_'+j),'real tool observations must remain in conversation');}assert(!s.includes('offline-available-fixture'));}
  assert(requests[3]!.length-requests[0]!.length<5000,'three state refreshes must not copy the large current diagnostic');
 }finally{await runtime.dispose();if(old===undefined)delete process.env.CADER_AVAILABLE_FIXTURE;else process.env.CADER_AVAILABLE_FIXTURE=old;}
});

test('actual DSH retains one selected skill body while every step receives fresh task and budget state',async(t)=>{
  const old=process.env.CADER_SKILL_RETENTION_FIXTURE;
  process.env.CADER_SKILL_RETENTION_FIXTURE='offline-skill-retention-fixture';
  const config=await loadConfig(process.cwd());
  config.profiles=config.profiles.map(p=>({...p,api_key_env:'CADER_SKILL_RETENTION_FIXTURE'}));
  const runtime=await createLiveRuntime({...config,root:process.cwd(),runDirectory:resolve('.cader/tests/skill-context-retention')});
  const requests:string[]=[];let probes=0;
  runtime.ctx.on('llm/stream',async function*(request):AsyncGenerator<StreamChunk>{
    requests.push(JSON.stringify(request.messages));
    if(requests.length<=2){
      const id=('skill-probe-'+requests.length) as Extract<StreamChunk,{type:'tool-call-delta'}>['id'];
      yield{type:'block-start',index:0,blockType:'tool-call'};
      yield{type:'tool-call-delta',index:0,id,name:'fixture_readonly_probe',argumentsDelta:'{}'};
      yield{type:'block-end',index:0,block:{type:'tool-call',id,name:'fixture_readonly_probe',arguments:'{}'}};
      yield{type:'finish',reason:{kind:'tool-calls'}};
    }else{
      yield{type:'block-start',index:0,blockType:'text'};
      yield{type:'text-delta',index:0,text:'Read-only fixture complete.'};
      yield{type:'block-end',index:0,block:{type:'text',text:'Read-only fixture complete.'}};
      yield{type:'finish',reason:{kind:'stop'}};
    }
  });
  try{
    const result=await runtime.run('MainAgent','Read-only fixture, no CAD or provider I/O.',{
      skill:'progressive-drawing',skillResource:'verification-and-repair',harnessTask:true,progressiveStep:true,
      taskState:()=>({phase:'correcting',fixture_step:requests.length,quality_accepted:false}),
      onlyTools:['fixture_readonly_probe'],extraTools:[{name:'fixture_readonly_probe',description:'Read-only fixture.',parameters:{type:'object',properties:{},additionalProperties:false},
        output:{schema:{type:'string'},render:(_a,v)=>[{type:'text',text:String(v)}]},execute:async()=>{probes++;return 'Observed; no writes.';}}],
    });
    assert.equal(result.status,'succeeded',JSON.stringify({errorCode:result.errorCode,modelSteps:result.modelSteps,tools:result.tools}));assert.equal(probes,2);assert.equal(requests.length,3);
    const marker='# Verification and repair';
    t.diagnostic(JSON.stringify({request_chars:requests.map(m=>m.length),selected_skill_copies:requests.map(m=>m.split(marker).length-1),stable_capability_description_copies:requests.map(m=>m.split('Read-only fixture.').length-1),real_provider:false,real_CAD:false}));
    assert.deepEqual(requests.map(m=>m.split('Read-only fixture.').length-1),[2,2,2], 'purpose and trigger of the same invariant capability must each appear once, not accumulate in budget reminders');
    for(const [i,messages]of requests.entries()){
      assert.equal(messages.split(marker).length-1,1,'unchanged selected knowledge must not accumulate in retained per-step reminders');
      assert(messages.includes('remaining_model_steps'));assert(messages.includes('execution_budget'));
      assert(messages.includes('fixture_step\\\":'+i),'latest task state must remain visible');
      assert(!messages.includes('offline-skill-retention-fixture'));
    }
    assert(requests[2]!.length-requests[0]!.length<50000,'two updates must not repeat the long selected resource');
    const next=await runtime.run('MainAgent','Next stage, read-only fixture.',{skill:'progressive-drawing',skillResource:'task-decomposition'});
    assert.equal(next.status,'succeeded');assert.equal(requests.length,4);
    assert(requests[3]!.includes('# Task decomposition'));
    assert(!requests[3]!.includes(marker),'a fresh stage must load its selected resource without retaining the previous body');
  }finally{await runtime.dispose();if(old===undefined)delete process.env.CADER_SKILL_RETENTION_FIXTURE;else process.env.CADER_SKILL_RETENTION_FIXTURE=old;}
});

test('current capability section tracks activation and revocation without retaining stale catalog status',async()=>{
  const old=process.env.CADER_CATALOG_FIXTURE;process.env.CADER_CATALOG_FIXTURE='offline-catalog-fixture';
  const config=await loadConfig(process.cwd());config.profiles=config.profiles.map(p=>({...p,api_key_env:'CADER_CATALOG_FIXTURE'}));
  let phase=0;const snapshots:{tools:string[];catalog:any;body:string}[]=[];
  const tool=(name:string,execute:()=>Promise<string>)=>({name,description:name==='fixture_conditional'?'Conditional readonly capability.':'Advance fixture availability only.',parameters:{type:'object',properties:{},additionalProperties:false},output:{schema:{type:'string' as const},render:(_a:unknown,v:string)=>[{type:'text' as const,text:v}]},execute});
  const runtime=await createLiveRuntime({...config,root:process.cwd(),runDirectory:resolve('.cader/tests/catalog-retention'),
    toolAvailable:name=>name!=='fixture_conditional'||phase===1,
    executionTools:[tool('fixture_phase',async()=>{phase++;return 'Fixture availability changed; no CAD.';}),tool('fixture_conditional',async()=>{throw Error('Not requested');})]});
  const strings=(v:unknown):string[]=>typeof v==='string'?[v]:Array.isArray(v)?v.flatMap(strings):v&&typeof v==='object'?Object.values(v).flatMap(strings):[];
  runtime.ctx.on('llm/stream',async function*(request):AsyncGenerator<StreamChunk>{
    const candidates=strings(request.messages).flatMap(s=>s.split('\n')).filter(s=>s.startsWith('{"capabilities":'));
    assert.equal(candidates.length,1,'only the current catalog is projected, including after revocation');
    snapshots.push({tools:request.tools?.map(t=>t.name)??[],catalog:JSON.parse(candidates[0]!),body:JSON.stringify(request.messages)});
    if(phase<2){const id=('catalog-phase-'+phase)as Extract<StreamChunk,{type:'tool-call-delta'}>['id'];
      yield{type:'block-start',index:0,blockType:'tool-call'};yield{type:'tool-call-delta',index:0,id,name:'fixture_phase',argumentsDelta:'{}'};
      yield{type:'block-end',index:0,block:{type:'tool-call',id,name:'fixture_phase',arguments:'{}'}};yield{type:'finish',reason:{kind:'tool-calls'}};
    }else{yield{type:'block-start',index:0,blockType:'text'};yield{type:'text-delta',index:0,text:'Fixture complete.'};yield{type:'block-end',index:0,block:{type:'text',text:'Fixture complete.'}};yield{type:'finish',reason:{kind:'stop'}};}
  });
  try{
    const result=await runtime.run('MainAgent','Observe fixture status only.',{harnessTask:true,onlyTools:['fixture_phase','fixture_conditional'],taskState:()=>({phase,quality_accepted:false})});
    assert.equal(result.status,'succeeded');assert.equal(snapshots.length,3);
    assert.deepEqual(snapshots.map(s=>s.tools.includes('fixture_conditional')),[false,true,false]);
    const entry=snapshots.map(s=>s.catalog.capabilities.find((c:any)=>c.kind==='tool'&&c.name==='fixture_conditional'));
    assert.deepEqual(entry.map(c=>c.available),[false,true,false]);
    assert.deepEqual(entry.map(c=>c.input.schema_ref),[null,'tools.fixture_conditional.parameters',null]);
    assert.equal(entry[2].unavailable_reason,'ENTRY_NOT_AVAILABLE_IN_THIS_ROLE_OR_PHASE');
    assert(snapshots.every(s=>s.body.split('Conditional readonly capability.').length-1===2));
    assert(snapshots.every(s=>!s.body.includes('offline-catalog-fixture')));
  }finally{await runtime.dispose();if(old===undefined)delete process.env.CADER_CATALOG_FIXTURE;else process.env.CADER_CATALOG_FIXTURE=old;}
});
