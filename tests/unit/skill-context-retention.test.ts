import assert from 'node:assert/strict';
import test from 'node:test';
import {resolve} from 'node:path';
import {loadConfig} from '@cader/config';
import {createLiveRuntime} from '@cader/dsh-adapter';
import type {StreamChunk} from '@cader/dsh-adapter';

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
    const marker='Before writes: target identity, units/scale status, permissions, frozen state, operation schema, region ownership and dependencies.';
    t.diagnostic(JSON.stringify({request_chars:requests.map(m=>m.length),selected_skill_copies:requests.map(m=>m.split(marker).length-1),real_provider:false,real_CAD:false}));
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
