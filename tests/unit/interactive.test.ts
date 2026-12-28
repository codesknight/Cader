import assert from 'node:assert/strict';
import test from 'node:test';
import { createHash } from 'node:crypto';
import { mkdir, mkdtemp, cp, readFile, writeFile, rm, readdir } from 'node:fs/promises';
import { resolve, sep, join } from 'node:path';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { InteractiveSession, runEngineering, runTask, SafeTextStream } from '@cader/profile';
import type { TaskRunner } from '@cader/profile';
import { createLiveRuntime } from '@cader/dsh-adapter';
import type { StreamChunk } from '@cader/dsh-adapter';

test('a failed DWG review shows only verified counts and never triggers an explanation or a plan',async()=>{
  const f=await setup();
  let reviews=0, models=0;
  const runner:typeof runEngineering=async(_root,opts)=>{
    assert.ok(opts.terminalReview);
    reviews++;
    const blocks=reviews===1 ? {definitions:10,unreadable_definitions:1,unreadable_slots:2,readable_edges:5,
      invalid_reference_ids:2,audit_errors:2,repaired:0 as const,erased:0 as const,reachable_model_roots:3,
      reachable_paper_roots:1,readable_parent_definitions:0} : null;
    return {ok:false,runDirectory:f.root,error:'ENGINEERING_UNVERIFIED',retry:false,native_failure:{
      status:blocks?'partial_model_and_block_audit':'partial_model',review_only:true,complete_database:false,
      engineering_verified:false,write_authorized:false,plot_verified:false,signoff_verified:false,
      model:{main_entities:15,survey_core:10},blocks}};
  };
  const chat=await InteractiveSession.create(f.root,f.root,async()=>{models++;throw Error('unexpected');},undefined,runner);
  try {
    const yes={confirm:async()=>true};
    const report=await chat.execute('/drawing --terminal-review --explain test.dwg',yes);
    assert.ok(report.error);
    assert.match(report.text,/15 个模型对象[\s\S]+2 个无效块引用[\s\S]+3 个模型实例和 1 个图纸空间实例/);
    const limited=await chat.execute('/drawing --terminal-review test.dwg',yes);
    assert.ok(limited.error);
    assert.match(limited.text,/块引用尚未核实/);
    assert.doesNotMatch(limited.text,/无效块引用/);
    assert.ok((await chat.execute('/drawing --apply-terminal-plan',yes)).error);
    assert.equal(reviews,2);
    assert.equal(models,0);
  } finally {await chat.dispose();await f.cleanup();}
});

async function setup() {
  const parent = resolve('.cader/tests'); await mkdir(parent, { recursive: true });
  const root = await mkdtemp(join(parent, 'tui-'));
  await cp('configs', join(root, 'configs'), { recursive: true, filter: path => !/\.local\.(yaml|json)$/.test(path) });
  await cp('benchmark/fixtures/vision-calibration.png', join(root, 'draft.png'));
  await cp('benchmark/fixtures/vision-calibration.png', join(root, 'drawing with space.png'));
  await writeFile(join(root, 'test.dwg'), 'AC1032 fixture header only; never open in CAD');
  return { root, async cleanup() { assert.ok(root.startsWith(parent + sep)); await rm(root, { recursive: true }); } };
}

test('local engineering import enforces permissions and never sends drawing paths to a model', async () => {
  const f=await setup();
  let calls=0;
  const chat=await InteractiveSession.create(f.root,f.root,async()=>{calls++;throw Error('unexpected model');});
  try {
    await assert.rejects(runEngineering(f.root,{authorizeWrite:false,input:'draft.png'}),/WRITE_DENIED/);
    await assert.rejects(runEngineering(f.root,{authorizeWrite:true,input:'draft.png',edits:'plan.json'}),/USAGE_ERROR/);
    await assert.rejects(runEngineering(f.root,{authorizeWrite:true,input:'draft.png',page:1}),/USAGE_ERROR/);
    await assert.rejects(runEngineering(f.root,{authorizeWrite:true,input:'draft.dxf',smallText:true}),/USAGE_ERROR/);
    await assert.rejects(runEngineering(f.root,{authorizeWrite:false,input:'draft.png',smallTextTrial:true}),/WRITE_DENIED/);
    for (const input of ['draft.dxf','draft.dwg','draft.pdf']) {
      await assert.rejects(runEngineering(f.root,{authorizeWrite:true,input,smallTextTrial:true}),/USAGE_ERROR/);
    }
    await assert.rejects(runEngineering(f.root,{authorizeWrite:true,input:'document.txt'}),/USAGE_ERROR/);
    assert.match((await chat.execute('/help')).text,/\/drawing/);
    assert.match((await chat.execute('/drawing draft.png')).text,/WRITE_DENIED/);
    let asked=0;
    const deny={confirm:async()=>{asked++;return false;}};
    for(const line of ['解析工程图 "a b.dxf"','请导入 draft.png','读取 test.dwg','import draft.pdf']){
      assert.match((await chat.execute(line,deny)).text,/WRITE_DENIED/);
    }
    assert.equal(asked,4);
    await chat.execute('/permissions read-only');
    assert.match((await chat.execute('/drawing test.dwg',deny)).text,/WRITE_DENIED/);
    assert.equal(asked,4);
    assert.equal(calls,0);
    // This fixture has no Python installation. No valid receipt can be published.
    const result=await runEngineering(f.root,{input:'draft.png',authorizeWrite:true});
    assert.equal(result.ok,false);
    assert.deepEqual(await readFile(join(result.runDirectory,'source.png')),await readFile(join(f.root,'draft.png')));
    await assert.rejects(readFile(join(result.runDirectory,'manifest.json')));
  } finally { await chat.dispose(); await f.cleanup(); }
});

test('interactive terminal diagnosis is explicit, local and requires permission to stage a private copy', async()=>{
  const f=await setup();
  const chat=await InteractiveSession.create(f.root,f.root,async()=>{throw Error('no model expected');});
  try {
    assert.match((await chat.execute('/help')).text,/--terminal-review/);
    let asked=0;
    const deny={confirm:async(command:string)=>{
      assert.match(command,/只读端子诊断报告.*不执行修复.*a b\.dxf/);
      asked++;
      return false;
    }};
    for (const request of ['/drawing --terminal-review "a b.dxf"','诊断端子 "a b.dxf"','review terminals "a b.dxf"']) {
      assert.match((await chat.execute(request,deny)).text,/WRITE_DENIED/);
    }
    for (const request of ['/drawing --terminal-review','诊断端子 draft.png','诊断端子 "a b.dxf" --save-dwg']) {
      assert.match((await chat.execute(request,deny)).text,/仅限一个 DXF 或 DWG/);
    }
    const revoked=await chat.execute('诊断端子 test.dwg',{confirm:async()=>{
      chat.state.permission='read-only';
      return true;
    }});
    assert.match(revoked.text,/WRITE_DENIED/);
    assert.match((await chat.execute('诊断端子 test.dwg',deny)).text,/WRITE_DENIED/);
    assert.equal(asked,3);
    assert.equal(chat.state.messages.length,0);
  } finally { await chat.dispose(); await f.cleanup(); }
});

test('interactive selections, references, paths, sessions and checkpoints never invent CAD execution', async () => {
  const f = await setup(); let dispatched = 0;
  const runner = (async () => { dispatched++; throw new Error('No model expected'); }) as TaskRunner;
  try {
    const chat = await InteractiveSession.create(f.root, f.root, runner);
    assert.match((await chat.execute('/help')).text, /\/checkpoint/);
    await chat.execute('/model SubAgent'); assert.equal(chat.model.model, 'deepseek-v4-pro');
    await chat.execute('/domain electrical'); await chat.execute('/skills use cad-redraw-review');
    await chat.execute('/mcp use configs/mcp/AutoCAD.example.yaml'); assert.ok(chat.state.mcp);
    await chat.execute('/mcp off');
    assert.ok((await chat.complete('/con')).includes('/context'));
    assert.ok((await chat.complete('@dra')).includes('@draft.png'));
    assert.ok((await chat.complete('@drawing')).includes('@"drawing with space.png"'));
    assert.equal((await chat.execute('/open draft.png')).error, false);
    const opening = await chat.execute('/open test.dwg'); assert.match(opening.text, /CAD_OPEN_UNAVAILABLE/); assert.equal(opening.error, true);
    assert.equal((await chat.execute('/undo')).error, true);
    const checkpoint = await chat.execute('/checkpoint'); assert.match(checkpoint.text, /不含DWG/);
    const old = chat.state.id; await chat.execute('/clear'); assert.notEqual(chat.state.id, old);
    await chat.execute('/resume ' + old); assert.equal(chat.state.id, old); assert.equal(chat.state.references.length, 2);
    await mkdir(join(f.root, 'other')); await chat.execute('/cd other'); assert.equal(chat.state.references.length, 0);
    assert.equal(chat.state.workspace, await import('node:fs/promises').then(fs => fs.realpath(join(f.root, 'other'))));
    const unknown = await chat.execute('/unknown'); assert.equal(unknown.error, true); assert.equal(dispatched, 0);
    await assert.rejects(chat.execute('/resume ../../bad'));
  } finally { await f.cleanup(); }
});

test('plain PNG redraw uses one authorized batch and never replays on continue',async()=>{
  const f=await setup();
  let calls=0,other=0;
  const chat=await InteractiveSession.create(f.root,f.root,async()=>{other++;throw Error('normal route');},
    (async(_root:string,input:{canWrite:()=>boolean;localOnly:boolean;sourceSha:string;workspace:string;smallTextTrial:boolean})=>{
      assert.ok(input.canWrite());
      assert.equal(input.workspace,chat.state.workspace);
      assert.equal(input.sourceSha,chat.state.references[0]!.sha256);
      assert.equal(input.localOnly,true);
      assert.equal(input.smallTextTrial,true);
      calls++;
      return {ok:true,receipt:{verified_entities:123,retained:2},artifact:'private/result.dwg',mode:'local',reported_tokens:0,
        runDirectory:'private',text_trial:{status:'ready',file:'text-trial/candidate.dxf',added:2,delivery:false,
          review_only:{oblique:3,file:'text-trial/review-only.json'}}};
    }) as never);
  try{
    await chat.execute('/open draft.png');
    assert.equal((await chat.execute('完整重绘这张图',{confirm:async()=>false})).error,true);
    await chat.execute('/permissions read-only');
    assert.equal((await chat.execute('完整重绘这张图',{confirm:async()=>true})).error,true);
    assert.equal(calls,0);
    await chat.execute('/permissions ask');
    const result=await chat.execute('仅本机完整重绘这张图',{confirm:async message=>message.includes('仅在本机')&&message.includes('DXF 副本')});
    assert.match(result.text,/123 个实体/);
    assert.match(result.text,/试写新增 2 条.*未合并.*candidate\.dxf/);
    assert.match(result.text,/3 条斜向文字候选.*未写入.*review-only\.json/);
    assert.doesNotMatch(result.text,/高墨迹/);
    assert.equal(calls,1);
    assert.match((await chat.execute('继续')).text,/未重复/);
    assert.equal(calls,1);
    assert.equal(other,0);
    await assert.rejects(chat.execute('把这张图重绘并保存为 example.dwg'),/normal route/);
    assert.equal(other,1);
  }finally{await chat.dispose();await f.cleanup();}
});

for(const oblique of [0,3])test('tall ink remains local in the chat summary, oblique count '+oblique,async()=>{
  const f=await setup();
  const chat=await InteractiveSession.create(f.root,f.root,async()=>assert.fail(),
    (async()=>({ok:true,runDirectory:'private',artifact:'private/result.dwg',mode:'local',reported_tokens:0,
      text_trial:{status:'empty',added:0,safe:true,delivery:false,
        review_only:{oblique,tall:5,file:'text-trial/review-only.json'}}})) as never);
  try{
    await chat.execute('/open draft.png');
    const result=await chat.execute('仅本机完整重绘这张图',{confirm:async()=>true});
    assert.match(result.text,/小字试写未发现可写入的候选/);
    assert.match(result.text,/5 条高墨迹文字候选，仅供本机复核，未写入。.*review-only\.json/);
    assert.doesNotMatch(result.text,/试写新增|candidate\.dxf|0 条斜向/);
    if(oblique)assert.match(result.text,/3 条斜向文字候选、5 条高墨迹文字候选/);
    else assert.doesNotMatch(result.text,/斜向文字/);
  }finally{await chat.dispose();await f.cleanup();}
});

for(const [code,repeat,spaced]of [[0,0,0],[3,0,0],[0,5,0],[3,5,0],[0,0,7],[3,5,7]] as const){
  test('code review notice is local and skips zero counts: '+code+'/'+repeat+'/'+spaced,async()=>{
    const f=await setup();
    const sent:string[]=[];
    const runner:TaskRunner=async(_root,input)=>{
      sent.push(JSON.stringify({task:input.task,history:input.history}));
      throw Error('model-stub');
    };
    const chat=await InteractiveSession.create(f.root,f.root,runner,
      (async()=>({ok:true,runDirectory:'private',artifact:'private/result.dwg',mode:'local',reported_tokens:0,
        text_trial:{status:'empty',added:0,safe:true,delivery:false,
          review_only:{oblique:0,tall:0,code,repeat,spaced,review_attempts:987,file:'text-trial/review-only.json'}}})) as never);
    try{
      await chat.execute('/open draft.png');
      const result=await chat.execute('仅本机完整重绘这张图',{confirm:async()=>true});
      assert.equal(result.text.includes('3 条编号复核候选'),Boolean(code));
      assert.equal(result.text.includes('5 条重复短码候选'),Boolean(repeat));
      assert.equal(result.text.includes('7 条宽字距中文候选'),Boolean(spaced));
      assert.equal(result.text.includes('仅供本机复核，未写入。'),Boolean(code||repeat||spaced));
      assert.equal(result.text.includes('review-only.json'),Boolean(code||repeat||spaced));
      assert.doesNotMatch(result.text,/0 条|987|试写新增/);
      const resume=await chat.execute('继续');
      assert.equal(resume.text.includes('review-only.json'),Boolean(code||repeat||spaced));
      assert.equal(sent.length,0);
      if((code&&repeat)||spaced){
        await assert.rejects(chat.execute('/compact'),/model-stub/);
        await assert.rejects(chat.execute('普通问答'),/model-stub/);
        assert.equal(sent.length,2);
        for(const data of sent){
          assert.match(data,/整图矢量重绘/);
          assert.doesNotMatch(data,/review-only\.json|编号复核候选|重复短码候选|宽字距中文候选/);
        }
      }
    }finally{await chat.dispose();await f.cleanup();}
  });
}

test('PNG batch checks the existing write barrier before approval',async()=>{
  const f=await setup();
  let calls=0;
  await mkdir(join(f.root,'.cader/locks'),{recursive:true});
  await writeFile(join(f.root,'.cader/locks/managed-write.json'),'{"frozen":true}');
  const chat=await InteractiveSession.create(f.root,f.root,async()=>assert.fail(),async()=>assert.fail());
  try{
    const reply=await chat.execute('请完整重绘 @"drawing with space.png"',{confirm:async()=>{calls++;return true;}});
    assert.equal(calls,0);
    assert.match(reply.text,/冻结/);
  }finally{await chat.dispose();await f.cleanup();}
});

test('terminal review only sends explicit scalar summaries to a tool-free DSH turn', async()=>{
  const f=await setup();
  const previous=process.env.CADER_REVIEW_FIXTURE;
  process.env.CADER_REVIEW_FIXTURE='offline-fixture';
  const requests:{messages:string;tools:string[]}[]=[];
  const factory:typeof createLiveRuntime=async options=>{
    const runtime=await createLiveRuntime({...options,profiles:options.profiles.map(
      profile=>({...profile,api_key_env:'CADER_REVIEW_FIXTURE'}))});
    runtime.ctx.on('llm/stream',async function*(request):AsyncGenerator<StreamChunk>{
      requests.push({messages:JSON.stringify(request.messages),tools:request.tools?.map(t=>t.name)??[]});
      const text='请先核对现场端子表。';
      yield {type:'block-start',index:0,blockType:'text'};
      yield {type:'text-delta',index:0,text};
      yield {type:'block-end',index:0,block:{type:'text',text}};
      yield {type:'finish',reason:{kind:'stop'}};
    });
    return runtime;
  };
  let fail=false,unavailable=false;
  const agent:TaskRunner=async(root,input)=>{
    if(fail)throw Error('offline');
    return runTask(root,input,factory);
  };
  const engineering:typeof runEngineering=async(_root,opts)=>{
    assert.equal(opts.terminalReview,true);
    assert.equal(opts.input,'PRIVATE-12.dxf');
    return {ok:true,edits:0,runDirectory:join(f.root,'PRIVATE-RUN'),sheets:[{
      directory:'sheet-1',dxf_sha256:'a'.repeat(64),model_sha256:'b'.repeat(64),dwg_sha256:null,
      network_passed:null,entities:21,text_entities:6,route:{strategy:'native',ocr:false,review:true,
        terminal_review:{file:'terminal-review.json',sha256:'c'.repeat(64),
          status:unavailable?'unavailable':'review',rows:1,contacts:6,schedule_entries:0,
          ground_bars:0,annotation_paths:0,candidates:unavailable?0:1,unresolved:2,
          review_only:true,engineering_verified:false,write_authorized:false}}}]};
  };
  const chat=await InteractiveSession.create(f.root,f.root,agent,undefined,engineering);
  try {
    const explain='/drawing --terminal-review --explain PRIVATE-12.dxf';
    chat.state.summary='PRIVATE-HISTORY';
    assert.match((await chat.execute(explain)).text,/WRITE_DENIED/);
    const confirm=async()=>true;
    assert.match((await chat.execute('诊断端子 PRIVATE-12.dxf',{confirm})).text,/1 项候选/);
    assert.equal((await chat.execute('诊断端子 --explain PRIVATE-12.dxf',{confirm})).error,true);
    assert.equal(requests.length,0);
    const reply=await chat.execute(explain,{confirm:async command=>command.includes('可能计费')});
    assert.match(reply.text,/请先核对现场端子表/);
    assert.equal(reply.error,false);
    assert.equal(requests.length,1);
    assert.deepEqual(requests[0]!.tools,[]);
    assert.match(requests[0]!.messages,/candidates.{1,5}1/);
    assert.doesNotMatch(requests[0]!.messages,/PRIVATE-|c{64}|terminal-review\.json/);
    unavailable=true;
    assert.equal((await chat.execute(explain,{confirm})).error,true);
    assert.equal(requests.length,1);
    unavailable=false;fail=true;
    const failed=await chat.execute(explain,{confirm});
    assert.equal(failed.error,true);
    assert.match(failed.text,/terminal-review\.json[\s\S]+模型解读未完成/);
    assert.equal(chat.state.messages.length,0);
  } finally {
    if(previous===undefined)delete process.env.CADER_REVIEW_FIXTURE;
    else process.env.CADER_REVIEW_FIXTURE=previous;
    await chat.dispose();await f.cleanup();
  }
});

test('real DSH turns receive prior dialogue, scoped model and domain; compaction has no tools and keeps archive', async () => {
  const f = await setup(); const previous = process.env.CADER_TUI_FIXTURE;
  process.env.CADER_TUI_FIXTURE = 'sk-no-network-tui';
  const requests: { messages: string; model: string; tools: string[] }[] = [];
  const factory: typeof createLiveRuntime = async options => {
    const runtime = await createLiveRuntime({ ...options, profiles: options.profiles.map(profile => ({ ...profile, api_key_env: 'CADER_TUI_FIXTURE' })) });
    runtime.ctx.on('llm/stream', async function* (request): AsyncGenerator<StreamChunk> {
      requests.push({ messages: JSON.stringify(request.messages), model: request.model, tools: request.tools?.map(tool => tool.name) ?? [] });
      const text = options.disableTools ? 'Unverified summary: project ALPHA17; no CAD edits.' : 'Remembered ALPHA17';
      yield { type: 'block-start', index: 0, blockType: 'text' };
      yield { type: 'text-delta', index: 0, text };
      yield { type: 'block-end', index: 0, block: { type: 'text', text } };
      yield { type: 'finish', reason: { kind: 'stop' } };
    }); return runtime;
  };
  const runner: TaskRunner = (root, input) => runTask(root, input, factory);
  try {
    const chat = await InteractiveSession.create(f.root, f.root, runner);
    await chat.execute('/model SubAgent'); await chat.execute('/domain electrical');
    let deltas = '';
    assert.equal((await chat.execute('Project ALPHA17', { onEvent: event => { if (event.type === 'assistant.delta') deltas += event.text; } })).error, false);
    await chat.execute('What did I say earlier?');
    assert.match(requests[1]!.messages, /Project ALPHA17/); assert.match(requests[1]!.messages, /ports/);
    assert.equal(requests[1]!.model, 'deepseek-v4-pro'); assert.ok(deltas.includes('ALPHA17'));
    assert.ok(requests.every(row => row.tools.every(tool => ['cader_delegate', 'cader_load_skill', 'cader_read_file', 'cader_list_files', 'cader_glob', 'cader_edit_file', 'cader_write_file', 'cader_shell', 'cader_cad_health', 'cader_cad_recover'].includes(tool))));
    const compact = await chat.execute('/compact'); assert.equal(compact.error, undefined);
    assert.equal(requests[2]!.tools.length, 0); assert.equal(chat.state.contextFrom, 4); assert.equal(chat.state.messages.length, 4);
    const resumed = await InteractiveSession.create(f.root, f.root, runner);
    await resumed.execute('/resume ' + chat.state.id); await resumed.execute('Continue');
    assert.match(requests[3]!.messages, /Unverified summary/);
    assert.ok(!requests.some(row => row.messages.includes('sk-no-network-tui')));
    const saved = await readFile(join(f.root, '.cader/sessions', chat.state.id + '.json'), 'utf8'); assert.ok(!saved.includes('sk-no-network-tui'));
  } finally {
    if (previous === undefined) delete process.env.CADER_TUI_FIXTURE; else process.env.CADER_TUI_FIXTURE = previous;
    await f.cleanup();
  }
});

test('changed references fail before a provider and split credentials/control sequences cannot stream to terminal', async () => {
  const f = await setup(); let calls = 0;
  try {
    const chat = await InteractiveSession.create(f.root, f.root, (async () => { calls++; throw new Error('unexpected'); }) as TaskRunner);
    await chat.execute('/open draft.png'); await writeFile(chat.state.references[0]!.path, 'changed');
    await assert.rejects(chat.execute('Review the selected image'), /REFERENCE_CHANGED/); assert.equal(calls, 0);
    let output = ''; const stream = new SafeTextStream(['sk-secret-12345'], chunk => { output += chunk; });
    stream.push('你好 sk-sec'); stream.push('ret-12345 \x1b['); stream.push('2J done'); stream.finish();
    assert.equal(output, '你好 [redacted]  done');
  } finally { await f.cleanup(); }
});

test('visual preferences and historical status bypass models/CAD; continuation binds the recorded task',async()=>{
  const f=await setup();let calls=0;
  let captured:Parameters<TaskRunner>[1]|undefined;
  const runner=(async(_root,input)=>{calls++;captured=input;throw new Error('CONTINUATION_ROUTED');}) as TaskRunner;
  try{
    const chat=await InteractiveSession.create(f.root,f.root,runner);
    assert.match((await chat.execute('每次绘制都应该启动视觉验证。')).text,/已记录/);
    assert.equal(chat.state.visualPolicy,'always');assert.equal(calls,0);assert.equal(chat.state.qualityRun,null);
    const loaded=await chat.store.load(chat.state.id);assert.equal(loaded.visualPolicy,'always');
    await chat.execute('以后按需做视觉检查。');assert.equal(chat.state.visualPolicy,'auto');assert.equal(calls,0);
    const directory=join(f.root,'.cader/runs/fixture-quality');await mkdir(directory,{recursive:true});
    const saved={task_id:'fixture-task',phase:'pending_verification',original_request:'画图',round:0,checks:[{id:'capture_bounds',status:'not_run',evidence:'fixture clipping warning'}],plan:{version:1},reviews:[{image_evidence:{sha256:'fixture-image'},visual_report:{verdict:'pass'}}],execution:{local_connection_id:'fixture',scratch:'fixture.dwg'}};
    chat.state.qualityRun=join(directory,'quality.json');await writeFile(chat.state.qualityRun,JSON.stringify(saved));
    const status=await chat.execute('是否使用了视觉验证？');
    assert.match(status.text,/视觉模型请求 1 次，截图尝试 1 次/);assert.match(status.text,/fixture-image/);assert.match(status.text,/capture_bounds/);assert.equal(calls,0);
    assert.match((await chat.execute('你做过视觉校验吗？')).text,/视觉模型请求 1 次/);assert.equal(calls,0);
    await assert.rejects(chat.execute('继续'),/CONTINUATION_ROUTED/);
    assert.equal(captured?.originalTask,'画图');assert.equal(captured?.qualityResume?.task_id,'fixture-task');
  }finally{await f.cleanup();}
});

test('real DSH cancellation settles, records an incomplete turn, and permits the next turn', async () => {
  const f = await setup(); const previous = process.env.CADER_CANCEL_FIXTURE;
  process.env.CADER_CANCEL_FIXTURE = 'sk-cancel-fixture-only';
  const runner: TaskRunner = (root, input) => runTask(root, input, async options => {
    const runtime = await createLiveRuntime({ ...options, profiles: options.profiles.map(profile => ({ ...profile, api_key_env: 'CADER_CANCEL_FIXTURE' })) });
    runtime.ctx.on('llm/stream', async function* (): AsyncGenerator<StreamChunk> {
      yield { type: 'block-start', index: 0, blockType: 'text' };
      yield { type: 'text-delta', index: 0, text: 'Visible text' };
      if (input.task.startsWith('cancel-me')) await new Promise<void>(resolve => {
        if (input.signal?.aborted) resolve(); else input.signal?.addEventListener('abort', () => resolve(), { once: true });
      });
      yield { type: 'block-end', index: 0, block: { type: 'text', text: 'Visible text' } };
      yield { type: 'finish', reason: { kind: 'stop' } };
    }); return runtime;
  });
  try {
    const chat = await InteractiveSession.create(f.root, f.root, runner); const controller = new AbortController();
    const cancelled = await chat.execute('cancel-me', { signal: controller.signal, onEvent: event => {
      if (event.type === 'assistant.delta') controller.abort();
    } });
    assert.equal(cancelled.error, true); assert.equal(chat.state.messages.at(-1)?.status, 'cancelled');
    const next = await chat.execute('Continue normally'); assert.equal(next.error, false);
    assert.equal(chat.state.messages.at(-1)?.status, 'succeeded');
  } finally {
    if (previous === undefined) delete process.env.CADER_CANCEL_FIXTURE; else process.env.CADER_CANCEL_FIXTURE = previous;
    await f.cleanup();
  }
});

test('shell asks once, respects deny and cancellation, and never becomes dialogue', async () => {
  const f = await setup();
  try {
    const chat = await InteractiveSession.create(f.root);
    const command = process.platform === 'win32' ? '!Write-Output "中文-shell"' : '!printf "中文-shell"';
    assert.equal((await chat.execute(command)).error, true);
    let approvals = 0;
    const result = await chat.execute(command, { confirm: async (_command, cwd) => { approvals++; assert.equal(cwd, f.root); return true; } });
    assert.equal(result.error, false, result.text); assert.match(result.text, /中文-shell/); assert.equal(approvals, 1);
    assert.equal(chat.state.messages.length, 0);
    await chat.execute('/permissions shell deny');
    assert.equal((await chat.execute(command, { confirm: async () => { throw new Error('must not ask'); } })).error, true);
    await chat.execute('/permissions shell ask'); const controller = new AbortController();
    const pending = chat.execute(process.platform === 'win32' ? '!Start-Sleep -Seconds 20' : '!sleep 20', { signal: controller.signal, confirm: async () => true });
    setTimeout(() => controller.abort(), 250);
    assert.match((await pending).text, /已取消/);
    assert.equal((await chat.execute('/context')).error, undefined);
  } finally { await f.cleanup(); }
});

test('CLI no-argument/help/version, scripted Chinese commands and package launcher work without a key', async () => {
  const cli = fileURLToPath(new URL('../../../apps/cli/dist/index.js', import.meta.url));
  const bin = fileURLToPath(new URL('../../../apps/cli/bin/cader.cjs', import.meta.url));
  for (const args of [[], ['--help'], ['--version']]) {
    const run = spawnSync(process.execPath, [bin, ...args], { encoding: 'utf8', cwd: process.env.TEMP ?? '/tmp' });
    assert.equal(run.status, 0, JSON.stringify({args,status:run.status,signal:run.signal,error:run.error?.message,stderr:run.stderr,stdout:run.stdout})); assert.match(run.stdout, /Cader/);
  }
  if (process.platform !== 'win32') {
    const direct = spawnSync(bin, ['--version'], { encoding: 'utf8', cwd: '/tmp' });
    assert.equal(direct.status, 0, direct.stderr);
  }
  const f = await setup();
  try {
    const run = spawnSync(process.execPath, [cli, 'chat', '--stdio', '--workspace', f.root], { encoding: 'utf8', cwd: f.root,
      env: { ...process.env, DEEPSEEK_API_KEY: '' }, input: '/help\n/domain electrical\n/permissions shell deny\n!echo blocked\n/checkpoint\n/exit\n', timeout: 15000 });
    assert.equal(run.status, 0, run.stderr); assert.match(run.stdout, /会话已保存/); assert.match(run.stdout, /electrical/);
    assert.match(run.stdout, /Shell 未获批准/); assert.match(run.stdout, /checkpoint-/);
  } finally { await f.cleanup(); }
});

test('terminal copy and inverse require fresh confirmation, are session-only and never replay',async()=>{
  const f=await setup();
  const source='a'.repeat(64), edits='b'.repeat(64), fixed='c'.repeat(64), inverse='d'.repeat(64);
  const digest=(s:string)=>createHash('sha256').update(s).digest('hex');
  const model=JSON.stringify({verification:{revision:{rollback:{sha256:inverse}}}});
  const folder=join(f.root,'sheet-1');
  await mkdir(folder);
  await writeFile(join(folder,'model.json'),model);
  let plans=0,applied=0,undone=0,fail=false;
  const engineering:typeof runEngineering=async(_root,opts)=>{
    const base={directory:'sheet-1',dxf_sha256:source,model_sha256:digest(model),
      dwg_sha256:null,network_passed:null,entities:21,text_entities:6};
    const route={strategy:'native',ocr:false,review:true};
    if (opts.terminalPlan) {
      plans++;
      assert.equal(opts.edits,undefined);
      assert.equal(opts.input,'test drawing.dxf');
      return {ok:true,edits:0,runDirectory:f.root,sheets:[{...base,route:{...route,
        terminal_review:{file:'terminal-review.json',sha256:source,status:'review',rows:1,contacts:6,
          schedule_entries:0,ground_bars:0,annotation_paths:0,candidates:1,unresolved:0,
          review_only:true,engineering_verified:false,write_authorized:false},
        terminal_plan:{file:'terminal-plan.json',sha256:source,source_sha256:source,status:'ready_for_review',identity_sha256:inverse,
          edits_file:'terminal-edits.json',edits_sha256:edits,write_authorized:false,engineering_verified:false}}}]};
    }
    assert.equal(opts.terminalCheck,true);
    const restoring=opts.edits===join(folder,'rollback.json');
    if(restoring) {
      undone++;
      assert.equal(opts.input,join(folder,'drawing.dxf'));
      assert.deepEqual(opts.terminalApproval,{source:fixed,edits:inverse,identity:inverse});
    } else {
      applied++;
      assert.equal(opts.edits,join(folder,'terminal-edits.json'));
      assert.deepEqual(opts.terminalApproval,{source,edits,identity:inverse});
    }
    if(fail)return {ok:false,runDirectory:f.root,error:'ENGINEERING_UNVERIFIED',retry:false};
    return {ok:true,edits:1,runDirectory:f.root,sheets:[{...base,dxf_sha256:fixed,route:{...route,
      terminal_check:{file:'terminal-check.json',sha256:source,identity_sha256:inverse,
        status:restoring?'damage_reproduced':'leads_restored',candidates_before:restoring?0:1,
        candidates_after:restoring?1:0,matched:1,unresolved:0,unchanged_entities:20,
        engineering_verified:false,write_authorized:false}}}]};
  };
  const chat=await InteractiveSession.create(f.root,f.root,async()=>{throw Error('no model');},undefined,engineering);
  try{
    const apply='/drawing --apply-terminal-plan', undo='/drawing --undo-terminal';
    const yes={confirm:async()=>true},plan='规划端子修复 "test drawing.dxf"';
    assert.match((await chat.execute('/help')).text,/--terminal-plan/);
    assert.ok((await chat.execute('/drawing --terminal-plan --explain test.dxf',yes)).error);
    await chat.execute('/permissions read-only');
    assert.ok((await chat.execute(plan,yes)).error);
    await chat.execute('/permissions workspace-write');
    assert.match((await chat.execute(plan)).text,/--apply-terminal-plan/);
    assert.equal(plans,1);
    assert.ok((await chat.execute(apply)).error);
    assert.ok((await chat.execute(undo,yes)).error);
    assert.ok((await chat.execute(apply,{confirm:async()=>{chat.state.permission='read-only';return true;}})).error);
    assert.equal(applied,0);
    await chat.execute('/permissions workspace-write');
    assert.match((await chat.execute(apply,yes)).text,/复检候选 1 → 0，20 个非目标对象未变化[\s\S]+--undo-terminal/);
    assert.ok((await chat.execute(apply,yes)).error);
    assert.ok((await chat.execute(undo)).error);
    assert.ok((await chat.execute(undo+' extra')).error);
    await chat.execute('/permissions ask');
    assert.ok((await chat.execute(plan,{confirm:async()=>false})).error);
    assert.match((await chat.execute(undo,yes)).text,/撤销并复读/);
    assert.ok((await chat.execute(undo,yes)).error);
    await chat.execute('/permissions workspace-write');
    await chat.execute(plan);
    fail=true;
    assert.match((await chat.execute(apply,yes)).text,/对账/);
    assert.ok((await chat.execute(apply,yes)).error);
    await chat.execute(plan);
    await chat.execute('/clear');
    assert.ok((await chat.execute(apply,yes)).error);
    assert.deepEqual([plans,applied,undone],[3,2,1]);
  }finally{await chat.dispose();await f.cleanup();}
});
