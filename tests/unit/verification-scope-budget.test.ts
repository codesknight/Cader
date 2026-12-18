import test,{after} from 'node:test';import assert from 'node:assert/strict';
import {loadConfig} from '@cader/config';
import {createLiveRuntime,ExecutionBudget} from '@cader/dsh-adapter';
import type {StreamChunk} from '@cader/dsh-adapter';
import {describeFailure} from '@cader/profile';
import {mkdtemp} from 'node:fs/promises';import {resolve} from 'node:path';
const priorCredential=process.env.CADER_SCOPE_BUDGET_FIXTURE;
process.env.CADER_SCOPE_BUDGET_FIXTURE='deterministic-no-provider';
after(()=>{if(priorCredential===undefined)delete process.env.CADER_SCOPE_BUDGET_FIXTURE;else process.env.CADER_SCOPE_BUDGET_FIXTURE=priorCredential;});

async function fixture(){
    const config=await loadConfig(process.cwd()),directory=await mkdtemp(resolve('.cader/tests/scope-budget-'));
    const limits={...config.runtime,max_task_model_steps:6000,max_task_tool_calls:14000,max_task_tokens:256000000,max_task_duration_ms:3600000};
    const events:any[]=[];const runtime=await createLiveRuntime({...config,profiles:config.profiles.map(p=>({...p,api_key_env:'CADER_SCOPE_BUDGET_FIXTURE'})),root:process.cwd(),runDirectory:directory,runtime:limits,onEvent:e=>events.push(e)});
    runtime.enableTaskBudget();return {runtime,events,empty:new ExecutionBudget(limits).snapshot()};
}
test('switching thousands of verification contexts allocates no paid retry history or task budget',async()=>{
    const {runtime}=await fixture();try{
        const before=runtime.budgetState();for(let i=0;i<5000;i++)runtime.setVerificationScope('unattempted-'+i);
        const after=runtime.budgetState();assert.deepEqual(after,before);assert.deepEqual(after.verification_scopes,{source:[],visual:[]});
        assert.throws(()=>runtime.setVerificationScope('x'.repeat(201)),/VERIFICATION_SCOPE_INVALID/);assert.deepEqual(runtime.budgetState(),after);
    }finally{await runtime.dispose();}
});
test('restore ignores legacy zero placeholders but retains every positive source and visual retry count',async()=>{
    const {runtime,events,empty}=await fixture();try{
        const source:Array<[string,number]>=Array.from({length:2048},(_,i)=>['source-'+i,i<1623?0:2]);
        const visual:Array<[string,number]>=Array.from({length:2050},(_,i)=>['visual-'+i,1]);
        const saved={...empty,reported_tokens:1234567,model_steps:4000,started_at:new Date(Date.now()-1000).toISOString(),source_review_reservations:851,verification_scopes:{source,visual}},original=structuredClone(saved);
        runtime.restoreTaskBudget(saved);runtime.setVerificationScope('new-current-context');const state=runtime.budgetState();
        assert.deepEqual(state.verification_scopes.source,source.filter(([,n])=>n>0));assert.deepEqual(state.verification_scopes.visual,visual);
        assert.equal(state.reported_tokens,saved.reported_tokens);assert.equal(state.model_steps,4000);assert.equal(state.source_review_reservations,851);assert.equal(state.started_at,saved.started_at);assert.deepEqual(saved,original);
        assert.ok(events.some(e=>e.type==='budget.verification_scopes_restored'&&e.ignored_empty_source_scopes===1623&&e.retained_source_scopes===425&&e.retained_visual_scopes===2050&&e.positive_scope_counts_preserved===true));
    }finally{await runtime.dispose();}
});
test('many scope switches and resume never replenish an exhausted source-reading allowance',async()=>{
    const {runtime,empty}=await fixture();let models=0;
    runtime.ctx.on('llm/stream',async function*():AsyncGenerator<StreamChunk>{models++;yield {type:'finish',reason:{kind:'stop'}};});
    try{
        const cap=runtime.reviewStats().source_review_limit;
        runtime.restoreTaskBudget({...empty,model_steps:100,started_at:new Date(Date.now()-1000).toISOString(),source_review_reservations:cap,verification_scopes:{source:[['spent-source',cap]],visual:[]}});
        for(let i=0;i<5000;i++)runtime.setVerificationScope('empty-context-'+i);runtime.setVerificationScope('spent-source');
        await assert.rejects(runtime.inspectProgressiveDraft('benchmark/fixtures/vision-calibration.png',{id:'fixture',bounds:[[0,0],[1,1]]},'Deterministic budget refusal'),/SOURCE_REVIEW_BUDGET_EXCEEDED/);
        assert.equal(models,0);assert.equal(runtime.budgetState().verification_scopes.source.find(([id])=>id==='spent-source')![1],cap+1);
        assert.equal(runtime.budgetState().source_review_reservations,cap+1);
    }finally{await runtime.dispose();}
});
for(const code of ['VERIFICATION_SCOPE_LIMIT','VERIFICATION_SCOPE_INVALID'])test('scope failure remains actionable rather than UNKNOWN: '+code,()=>{
    const failure=describeFailure(code,'verification');assert.equal(failure.errorCode,code);assert.equal(failure.source,'verification');assert.match(failure.hint,/保留/);
});
