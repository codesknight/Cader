import assert from 'node:assert/strict';
import test from 'node:test';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { readFile } from 'node:fs/promises';
import { createLiveRuntime, LlmError, defineTool, CadObservationTimeoutError } from '@cader/dsh-adapter';
import type { StreamChunk } from '@cader/dsh-adapter';
import { runTask, runLiveSmoke, describeFailure, failureFromError,agentFailure } from '@cader/profile';

const captureCases = [
  ['CAD_CAPTURE_FAILED_FROZEN', 'inspect /mcp doctor and original capture audit; no export replay', /CAD写入已冻结/, /不得重复导出/],
  ['CAD_CAPTURE_PENDING_VERIFICATION', 'native receipt proves no plot mutation or complete restoration; image review has not passed', /状态完整恢复/, /尚未通过视觉或整图验收/],
] as const;
for(const code of ['DWG_SAVE_FAILED','DWG_DELIVERY_VERIFICATION_FAILED'])test('terminal file failure supersedes an earlier truncated reader: '+code,()=>{
 const runs:any[]=[{id:'reader',status:'failed',errorCode:'OUTPUT_TRUNCATED'},{id:'main',status:'succeeded'}];
 for(const raw of [code,...code==='DWG_SAVE_FAILED'?['DWG_SAVE_FAILED: '+JSON.stringify({message:'private-path-and-body'})]:[]]){
  const result=agentFailure(runs,[],'main',{code:raw,source:'verification',stage:'saving'});
  assert.equal(result!.errorCode,code);assert.equal(result!.source,'verification');assert.doesNotMatch(JSON.stringify(result),/private-path-and-body/);
 }
 assert.equal(agentFailure(runs,[],'main',{code,source:'verification',stage:'vision'})!.errorCode,'OUTPUT_TRUNCATED');
});
for(const code of ['QUOTA','AUTH','TRANSPORT'])test('a file failure does not erase a concrete provider failure: '+code,()=>{
 const runs:any[]=[{id:'main',status:'failed',errorCode:code}],events:any[]=[{type:'model.error',agentId:'main',code}];
 assert.equal(agentFailure(runs,events,'main',{code:'DWG_SAVE_FAILED',source:'verification',stage:'saving'})!.errorCode,code);
});
test('legacy file failure envelopes remain bounded diagnostics, never arbitrary raw bodies',()=>{
 const raw='DWG_SAVE_FAILED: '+JSON.stringify({message:'private-body'});
 assert.equal(describeFailure(raw,'verification').errorCode,'DWG_SAVE_FAILED');
 assert.equal(failureFromError(new Error(raw)).errorCode,'DWG_SAVE_FAILED');
 assert.equal(describeFailure(raw,'provider').errorCode,'UNKNOWN');
 for(const suffix of ['private-body','[]','{}','{"message":42}'])assert.equal(describeFailure('DWG_SAVE_FAILED: '+suffix,'verification').errorCode,'UNKNOWN');
});
for (const [code, legacy, meaning, safety] of captureCases) {
  for (const message of [code, code + ': ' + legacy]) test('capture diagnostics preserve the exact internal cause: ' + message, () => {
    for (const result of [describeFailure(message, 'verification'), failureFromError(new Error(message))]) {
      assert.equal(result.errorCode, code); assert.equal(result.source, 'verification');
      assert.match(result.hint, meaning); assert.match(result.hint, safety);
    }
  });
  test('capture diagnostics reject arbitrary suffixed messages: ' + code, () => {
    const secret = code + ': private-response-sk-sensitive';
    assert.equal(describeFailure(secret, 'verification').errorCode, 'UNKNOWN');
    assert.equal(describeFailure(code + ': ' + legacy, 'provider').errorCode, 'UNKNOWN');
    assert.equal(failureFromError(new Error(secret)).errorCode, 'RUNTIME_INIT_FAILED');
    assert.doesNotMatch(JSON.stringify(describeFailure(secret, 'verification')), /private-response|sk-sensitive/);
  });
}

for(const cause of ['REPAIR_ROUND_LIMIT_INVALID','arbitrary-private-provider-response'])test('quality runtime init failure preserves prior task context without invented0/3 or a missing quality report: '+cause,async()=>{
 const prior={task_id:'existing-task',phase:'pending_verification',correction_round:64,correction_round_limit:64},factory:typeof createLiveRuntime=async()=>{throw Error(cause);};
 const owner:any={facts:()=>({transport:'connected',frozen:false,operations:[],session_counts:{committed:0,unknown:0}})};
 const report=await runTask(process.cwd(),{task:'新建图纸，绘制一个房子和树',permissionMode:'ask',executionTools:[],executionOwner:owner,executionState:owner.facts,taskState:()=>prior},factory);
 assert.equal(report.ok,false);assert.equal(report.quality,null);assert.deepEqual(report.task_context,prior);assert.equal(report.errorCode,cause==='REPAIR_ROUND_LIMIT_INVALID'?cause:'RUNTIME_INIT_FAILED');
 assert.match(report.text,/本次未返回有效的质量验收结果/);assert.match(report.text,/verification\.json/);assert.doesNotMatch(report.text,/修正轮次：0\/3|验收计划未建立|quality\.json|arbitrary-private-provider-response/);
 const saved=JSON.parse(await readFile(report.runDirectory+'/verification.json','utf8'));assert.deepEqual(saved.task_context,prior);assert.equal(saved.errorCode,report.errorCode);assert.doesNotMatch(JSON.stringify(saved),/arbitrary-private-provider-response/);
 if(cause==='REPAIR_ROUND_LIMIT_INVALID')assert.equal(report.source,'configuration');
});

test('typed readonly CAD timeout preserves evidence and reports pending observation without a write outcome claim',()=>{
 const original={error:{message:'TimeoutError: The operation was aborted due to timeout'}};
 const error=new CadObservationTimeoutError('execute_observed_operation',original);
 assert.equal(error.failure,original);
 for(const result of [failureFromError(error),describeFailure(error.message,'verification')]){
  assert.equal(result.errorCode,'CAD_OBSERVATION_TIMEOUT');assert.equal(result.source,'verification');
  assert.match(result.hint,/不证明写入未知或保存完成/);assert.match(result.hint,/未知写入仍须先对账/);
 }
});

test('a failed source gap batch reports pending visual quality rather than UNKNOWN or CAD outcome uncertainty',()=>{
 const result=describeFailure('SOURCE_GAP_BATCH_VISUAL_PENDING','verification');assert.equal(result.errorCode,'SOURCE_GAP_BATCH_VISUAL_PENDING');assert.equal(result.source,'verification');assert.match(result.hint,/已确认操作不重放/);assert.match(result.hint,/保存校验不等于整图质量通过/);
});

for(const cause of ['SOURCE_RESIDUAL_HELPER_FAILED','SOURCE_HELPER_RESOURCE_EXHAUSTED'])for(const secondary of ['INVOCATION_MODEL_STEP_BUDGET_EXCEEDED','AGENT_FAILED'])test('terminal source worker cause supersedes an earlier secondary reader result: '+cause+'/'+secondary,()=>{
 const runs:any[]=[{id:'main',status:'succeeded'},{id:'earlier-reader',status:'failed',errorCode:secondary}];
 const result=agentFailure(runs,[],'main',{code:cause,source:'verification'});assert.equal(result!.errorCode,cause);assert.equal(result!.source,'verification');
});
test('source worker precedence retains a real provider quota failure',()=>{
 const runs:any[]=[{id:'main',status:'failed',errorCode:'QUOTA'}],events:any[]=[{type:'model.error',agentId:'main',code:'QUOTA'}];
 assert.deepEqual(agentFailure(runs,events,'main',{code:'SOURCE_RESIDUAL_HELPER_FAILED',source:'verification'}),describeFailure('QUOTA','provider'));
});
test('source worker precedence does not hide unrelated model failures',()=>{
 const runs:any[]=[{id:'main',status:'failed',errorCode:'INVOCATION_MODEL_STEP_BUDGET_EXCEEDED'}];
 assert.equal(agentFailure(runs,[],'main',{code:'QUALITY_NOT_ACCEPTED',source:'verification'})!.errorCode,'INVOCATION_MODEL_STEP_BUDGET_EXCEEDED');
});

for(const code of ['VISUAL_REVIEW_BUDGET_EXCEEDED','SOURCE_REVIEW_BUDGET_EXCEEDED'])test('verification scope exhaustion retains its actual diagnostic: '+code,()=>{
 const result=describeFailure(code,'verification');assert.equal(result.errorCode,code);assert.equal(result.source,'verification');assert.match(result.hint,/证据范围/);assert.match(result.hint,/累计成本和时限/);
});

test('task and smoke propagate actual DSH QUOTA to terminal and saved verification without secrets', async () => {
  const prior = process.env.CADER_PROVIDER_FIXTURE;
  const secret = 'sk-quotafixture-private';
  process.env.CADER_PROVIDER_FIXTURE = secret;
  let framed = false;
  const factory: typeof createLiveRuntime = async options => {
    const runtime = await createLiveRuntime({ ...options, mcp: undefined,
      profiles: options.profiles.map(profile => ({ ...profile, api_key_env: 'CADER_PROVIDER_FIXTURE' })) });
    runtime.ctx.tools.register(defineTool({ name: 'mcp__autocad__list_layers', description: 'Offline discovery fixture',
      parameters: {}, output: { schema: { type: 'string' }, render: (_args, value) => [{ type: 'text', text: value }] },
      async execute() { throw new Error('QUOTA must prevent tool dispatch'); } }));
    runtime.ctx.on('llm/stream', async function* (): AsyncGenerator<StreamChunk> {
      if (framed) {
        yield { type: 'finish', reason: { kind: 'error', failure: { code: 'QUOTA', message: secret, status: 402 } } };
        return;
      }
      throw new LlmError(secret, 'QUOTA');
    });
    const dispose = runtime.dispose;
    runtime.dispose = async () => { await dispose(); throw new Error(secret); };
    return runtime;
  };
  try {
    for (const variant of [false, true]) {
      framed = variant;
      for (const report of [await runTask(process.cwd(), { task: '检查图层' }, factory),
        await runLiveSmoke(process.cwd(), { mcpPath: 'configs/mcp/AutoCAD.example.yaml' }, factory)]) {
        assert.equal(report.ok, false);
        assert.equal(report.errorCode, 'QUOTA');
        assert.equal(report.source, 'provider');
        assert.match(report.hint!, /balance|quota|配额/);
        assert.equal(report.cleanupError, 'CLEANUP_FAILED');
        const saved = await readFile(report.runDirectory + '/verification.json', 'utf8');
        assert.equal(JSON.parse(saved).errorCode, 'QUOTA');
        assert.ok(!saved.includes(secret));
        assert.ok(!(await readFile(report.runDirectory + '/events.jsonl', 'utf8')).includes(secret));
        assert.ok(!JSON.stringify(report).includes(secret));
        if ('checks' in report) assert.equal(report.checks.mcp_discovery, true);
      }
    }
  } finally {
    if (prior === undefined) delete process.env.CADER_PROVIDER_FIXTURE; else process.env.CADER_PROVIDER_FIXTURE = prior;
  }
});

test('setup failures identify MCP/configuration and never forward raw exception data', async () => {
  assert.deepEqual(describeFailure('QUOTA sk-sensitive', 'provider').errorCode, 'UNKNOWN');
  assert.equal(describeFailure('INVOCATION_MODEL_STEP_BUDGET_EXCEEDED','verification').errorCode,'INVOCATION_MODEL_STEP_BUDGET_EXCEEDED');
  const failed = await runLiveSmoke(process.cwd(), { mcpPath: 'configs/mcp/AutoCAD.example.yaml' },
    async () => { throw new Error('private provider body sk-sensitive'); });
  assert.equal(failed.errorCode, 'MCP_CONNECTION_FAILED');
  assert.equal(failed.source, 'mcp');
  assert.ok(!JSON.stringify(failed).includes('sk-sensitive'));
  assert.equal(failureFromError(Object.assign(new Error('private'), { name: 'ConfigError' })).source, 'configuration');
});

test('exec passes the user task through the real DSH loop while preserving tool restrictions', async () => {
  const prior = process.env.CADER_PROVIDER_FIXTURE;
  process.env.CADER_PROVIDER_FIXTURE = 'sk-fake-offline';
  let messages = '';
  const factory: typeof createLiveRuntime = async options => {
    const runtime = await createLiveRuntime({ ...options,
      profiles: options.profiles.map(profile => ({ ...profile, api_key_env: 'CADER_PROVIDER_FIXTURE' })) });
    runtime.ctx.on('llm/stream', async function* (request): AsyncGenerator<StreamChunk> {
      messages = JSON.stringify(request.messages);
      assert.ok(request.tools?.every(tool => ['cader_delegate', 'cader_load_skill','cader_open_image'].includes(tool.name)));
      yield { type: 'block-start', index: 0, blockType: 'text' };
      yield { type: 'text-delta', index: 0, text: '中文结果' };
      yield { type: 'block-end', index: 0, block: { type: 'text', text: '中文结果' } };
      yield { type: 'finish', reason: { kind: 'stop' } };
    });
    return runtime;
  };
  try {
    const report = await runTask(process.cwd(), { task: '独立的用户任务：检查图层' }, factory);
    assert.equal(report.ok, true);
    assert.equal(report.text, '中文结果');
    assert.equal(report.mode, 'read-only');
    assert.ok(messages.includes('独立的用户任务：检查图层'));
    assert.ok(!messages.includes('Perform a read-only connectivity smoke test'));
  } finally {
    if (prior === undefined) delete process.env.CADER_PROVIDER_FIXTURE; else process.env.CADER_PROVIDER_FIXTURE = prior;
  }
});

test('CLI help and invalid exec arguments do not require repository config, credentials or CAD', () => {
  const cli = fileURLToPath(new URL('../../../apps/cli/dist/index.js', import.meta.url));
  for (const args of [['--help'], ['exec', '--help'], ['exec'], ['exec', '任务', '--write'], ['exec', '任务', '--mcp'],
    ['drawing','--input','file.dxf','--terminal-check','--permissions','workspace-write'],
    ['drawing','--input','file.dxf','--terminal-plan','--permissions','read-only'],
    ['live-smoke','--engineering','file.dxf','--terminal-plan','--authorize-write','--terminal-review'],
    ['drawing','--input','file.dxf','--terminal-review','--permissions','read-only'],
    ['live-smoke','--engineering','file.dxf','--terminal-review','--authorize-write','--save-dwg'],
    ['exec', '任务', '--image'], ['exec', '任务', '--skill', 'cad-inspection', '--skill', 'cad-inspection'],
    ['live-smoke', '--mcp', 'local.yaml', '--execution-evidence', '--execution'],
    ['live-smoke', '--mcp', 'local.yaml', '--execution-evidence', '--image', 'file.png'],
    ['live-smoke', '--mcp', 'local.yaml', '--task', '画圆'],
    ['live-smoke', '--mcp', 'local.yaml', '--round-cad-budget', '4'],
    ['live-smoke', '--mcp', 'local.yaml', '--quality', '--round-cad-budget', '0'],
    ['live-smoke', '--mcp', 'local.yaml', '--quality', '--round-cad-budget', '1.5'],
    ['live-smoke', '--mcp', 'local.yaml', '--quality', '--round-cad-budget', '65']]) {
    const result = spawnSync(process.execPath, [cli, ...args], { cwd: process.env.TEMP ?? '/tmp', encoding: 'utf8' });
    if (args.includes('--help')) {
      assert.equal(result.status, 0, result.stderr);
      assert.match(result.stdout, /read-only/);
      assert.match(result.stdout, /--terminal-review/);
      assert.match(result.stdout, /--terminal-plan/);
      assert.match(result.stdout, /--terminal-check/);
    } else {
      assert.equal(result.status, 2, result.stderr);
      assert.equal(JSON.parse(result.stderr).errorCode, 'USAGE_ERROR');
    }
  }
});
