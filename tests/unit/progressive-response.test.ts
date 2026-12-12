import test from 'node:test';
import assert from 'node:assert/strict';
import {isProgressiveStageSubmission,progressiveStageTools,progressiveResponseCode,progressiveRecoveryEvidence,sourceDigest} from '@cader/profile';
import {createLiveRuntime,defineTool} from '@cader/dsh-adapter';
import type {StreamChunk,ToolDefinition} from '@cader/dsh-adapter';
import {loadConfig} from '@cader/config';
import {mkdtemp} from 'node:fs/promises';
import {resolve} from 'node:path';

test('only actual progressive control submissions are stage data, not successful lookups',()=>{
    for(const name of ['cader_order_source_regions','cader_submit_progressive_plan','cader_submit_progressive_partition','cader_split_progressive_region','cader_submit_acceptance_plan','cader_finish_drawing_unit'])assert.equal(isProgressiveStageSubmission(name),true);
    for(const name of ['cader_source_geometry_group','cader_source_label_group','cader_locate_source_labels','cader_fit_source_path','cader_review_source_label','cader_review_region_uncertainties','cader_submit_unknown_tool'])assert.equal(isProgressiveStageSubmission(name),false);
});

test('large interrupted task gets bounded recovery evidence without losing durable ledger or snapshot hashes',()=>{
    const ids=Array.from({length:2500},(_,i)=>'known-operation-'+i);
    const snapshot={document:'owned.dwg',entities:Array.from({length:4000},(_,i)=>({object_id:i+1,coordinates:Array.from({length:100},(_,j)=>j),private_native_text:'private-native-contents'}))};
    const before=sourceDigest({ids,snapshot}),summary=progressiveRecoveryEvidence(true,ids,snapshot),raw=JSON.stringify(summary);
    assert.ok(raw.length<4096);assert.ok(!raw.includes('private-native-contents'));assert.ok(!raw.includes('coordinates'));
    assert.equal(summary.confirmed_operations.count,2500);assert.equal(summary.confirmed_operations.omitted,2468);assert.deepEqual(summary.confirmed_operations.recent_operation_ids,ids.slice(-32));assert.equal(summary.confirmed_operations.sha256,sourceDigest(ids));
    assert.equal(summary.native_snapshot!.entity_count,4000);assert.equal(summary.native_snapshot!.sha256,sourceDigest(snapshot.entities));assert.equal(summary.quality_accepted,false);assert.equal(summary.no_replay,true);
    assert.equal(sourceDigest({ids,snapshot}),before);assert.equal(progressiveRecoveryEvidence(false,[],null).native_snapshot,null);
});

test('only a source repair with readonly queries and no decision is classified as empty response',()=>{
    const base={status:'failed',text:'',public_text:'',tools:['cader_source_geometry_group','cader_view_image']};
    assert.equal(progressiveResponseCode(base,true),'EMPTY_RESPONSE');assert.equal(progressiveResponseCode(base,false),undefined);
    for(const extra of [{tools:[]},{tools:['mcp__autocad__draw_polyline']},{status:'cancelled'},{text:'Observed result'},{handoff:{kind:'verification'}},{status:'succeeded'}])assert.equal(progressiveResponseCode({...base,...extra},true),undefined);
    assert.equal(progressiveResponseCode({...base,errorCode:'QUOTA'},true),'QUOTA');
});

const lookupCases=[...['cader_source_geometry_group','cader_source_label_group','cader_locate_source_labels','cader_fit_source_path','cader_review_source_label'].map(name=>({name,ending:'max-tokens' as const})),{name:'cader_source_geometry_group',ending:'stop' as const}];
for(const {name,ending} of lookupCases)test('real DSH reports '+(ending==='max-tokens'?'max-token':'empty-stop')+' failure after readonly lookup: '+name,async()=>{
    const config=await loadConfig(process.cwd()),directory=await mkdtemp(resolve('.cader/tests/progressive-response-')),prior=process.env.CADER_RESPONSE_FIXTURE;
    process.env.CADER_RESPONSE_FIXTURE='deterministic-no-provider';let submitted=false,steps=0,queries=0;const events:any[]=[];
    const tool:ToolDefinition={name,description:'Readonly deterministic query fixture; not CAD evidence',parameters:{type:'object',properties:{},additionalProperties:false},output:{schema:{type:'string'},render:(_args,value)=>[{type:'text',text:String(value)}]},async execute(){queries++;return JSON.stringify({observed:true,quality_accepted:false});}};
    const runtime=await createLiveRuntime({...config,root:process.cwd(),runDirectory:directory,profiles:config.profiles.map(p=>({...p,api_key_env:'CADER_RESPONSE_FIXTURE'})),onEvent:e=>events.push(e)});
    runtime.ctx.on('llm/stream',async function*():AsyncGenerator<StreamChunk>{
        steps++;if(steps===1){const id='lookup-fixture' as any;yield {type:'block-start',index:0,blockType:'tool-call'};yield {type:'tool-call-delta',index:0,id,name,argumentsDelta:'{}'};yield {type:'block-end',index:0,block:{type:'tool-call',id,name,arguments:'{}'}};yield {type:'finish',reason:{kind:'tool-calls'}};}
        else yield {type:'finish',reason:{kind:ending}};
    });
    try{
        const result=await runtime.run('MainAgent','Deterministic readonly query followed by output truncation',{harnessTask:true,onlyTools:[name],extraTools:progressiveStageTools([tool],()=>{submitted=true;},async()=>{}),resultText:()=>(process.env.CADER_SUBMISSION_NEGATIVE_CONTROL==='1'?queries>0:submitted)?'Controlled stage submitted':undefined});
        assert.equal(result.status,'failed');assert.equal(result.errorCode,ending==='max-tokens'?'OUTPUT_TRUNCATED':undefined);assert.equal(steps,2);assert.equal(queries,1);assert.deepEqual(result.tools,[name]);
        assert.ok(events.some(e=>e.type==='model.finish'&&e.reason===ending));
        assert.ok(!events.some(e=>e.type==='tool.dispatch'&&e.tool?.startsWith('mcp__')));
    }finally{await runtime.dispose();if(prior===undefined)delete process.env.CADER_RESPONSE_FIXTURE;else process.env.CADER_RESPONSE_FIXTURE=prior;}
});

test('real DSH retains valid control submission with an empty final assistant message',async()=>{
    const config=await loadConfig(process.cwd()),prior=process.env.CADER_RESPONSE_FIXTURE,directory=await mkdtemp(resolve('.cader/tests/progressive-response-control-'));process.env.CADER_RESPONSE_FIXTURE='deterministic-no-provider';
    let submitted=false,steps=0;const name='cader_submit_progressive_plan';
    const tool:ToolDefinition={name,description:'Deterministic validated stage-data fixture',parameters:{type:'object',properties:{},additionalProperties:false},output:{schema:{type:'string'},render:(_args,value)=>[{type:'text',text:String(value)}]},async execute(_args,exec){exec.concludeTurn();return JSON.stringify({stage_data_received:true,quality_accepted:false});}};
    const runtime=await createLiveRuntime({...config,root:process.cwd(),runDirectory:directory,profiles:config.profiles.map(p=>({...p,api_key_env:'CADER_RESPONSE_FIXTURE'}))});
    runtime.ctx.on('llm/stream',async function*():AsyncGenerator<StreamChunk>{steps++;const id='stage-fixture' as any;yield {type:'block-start',index:0,blockType:'tool-call'};yield {type:'tool-call-delta',index:0,id,name,argumentsDelta:'{}'};yield {type:'block-end',index:0,block:{type:'tool-call',id,name,arguments:'{}'}};yield {type:'finish',reason:{kind:'tool-calls'}};});
    try{const result=await runtime.run('MainAgent','Validated control data fixture',{harnessTask:true,onlyTools:[name],extraTools:progressiveStageTools([tool],()=>{submitted=true;},async()=>{}),resultText:()=>submitted?'Controlled stage submitted; task acceptance pending':undefined});assert.equal(result.status,'succeeded');assert.equal(result.errorCode,undefined);assert.equal(steps,1);assert.deepEqual(result.tools,[name]);}
    finally{await runtime.dispose();if(prior===undefined)delete process.env.CADER_RESPONSE_FIXTURE;else process.env.CADER_RESPONSE_FIXTURE=prior;}
});

for(const ending of ['stop','max-tokens'] as const)test('real DSH settled source batch with '+ending+' preserves confirmed prefix without hiding truncation',async()=>{
    const config=await loadConfig(process.cwd()),directory=await mkdtemp(resolve('.cader/tests/response-prefix-')),prior=process.env.CADER_RESPONSE_FIXTURE;process.env.CADER_RESPONSE_FIXTURE='deterministic-no-provider';let steps=0,writes=0,settled=0;
    const tool=defineTool({name:'mcp__autocad__draw_circle',description:'Deterministic receipt fixture, not CAD',parameters:{radius:{type:'number',required:true}},output:{schema:{type:'string'},render:(_args,value)=>[{type:'text',text:String(value)}]},async execute(){writes++;return 'deterministic acknowledged prefix';}});
    const runtime=await createLiveRuntime({...config,root:process.cwd(),runDirectory:directory,profiles:config.profiles.map(p=>({...p,api_key_env:'CADER_RESPONSE_FIXTURE'})),executionTools:[tool]});
    runtime.ctx.on('llm/stream',async function*():AsyncGenerator<StreamChunk>{steps++;if(steps===1){const id='prefix-fixture' as any,name='cader_apply_source_batch',args=JSON.stringify({ids:['one']});yield {type:'block-start',index:0,blockType:'tool-call'};yield {type:'tool-call-delta',index:0,id,name,argumentsDelta:args};yield {type:'block-end',index:0,block:{type:'tool-call',id,name,arguments:args}};yield {type:'finish',reason:{kind:'tool-calls'}};}else yield {type:'finish',reason:{kind:ending}};});
    try{
        const result=await runtime.run('MainAgent','Deterministic source batch prefix',{harnessTask:true,onlyTools:[tool.name,'cader_apply_cad_patch'],sourceBatch:{async compile(){return {operations:[{tool:tool.name,arguments:{radius:1}}]};},async settled(){settled++;}}});
        assert.equal(writes,1);assert.equal(settled,1);assert.equal(steps,2);
        if(ending==='stop'){assert.equal(result.handoff?.code,'SOURCE_BATCH_OBSERVED');assert.equal(result.status,'succeeded');}
        else {assert.equal(result.errorCode,'OUTPUT_TRUNCATED');assert.equal(result.status,'failed');assert.equal(result.handoff,undefined);}
    }finally{await runtime.dispose();if(prior===undefined)delete process.env.CADER_RESPONSE_FIXTURE;else process.env.CADER_RESPONSE_FIXTURE=prior;}
});
