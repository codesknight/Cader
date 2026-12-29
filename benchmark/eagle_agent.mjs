// Local DSH/Cordis exercise. An in-process deterministic stream requests the
// registered tool. No provider request or model access to the campaign.
import { execFile } from 'node:child_process';
import { resolve } from 'node:path';
import { promisify } from 'node:util';
import { createLiveRuntime } from '@cader/dsh-adapter';
import { runRepairReview } from '@cader/profile';

const args=process.argv.slice(2);
const [campaign,id,run,sha]=args;
if (args.length!==4 || !/^p\d{3,4}-\d{8}$/.test(campaign) || !/^(9|1[0-9]|2[0-9]|3[0-2])$/.test(id) ||
    !/^engineering-[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/.test(run) || !/^[a-f0-9]{64}$/.test(sha)) {
  console.error('Usage: node benchmark/eagle_agent.mjs <campaign> <case> <fixed-run-id> <fixed-dwg-sha256>');
  process.exit(2);
}

const root=process.cwd();
const python=resolve('cader-mcp/.venv',process.platform==='win32'?'Scripts/python.exe':'bin/python');
const execute=promisify(execFile);
const env=Object.fromEntries(['SystemRoot','PATH','TEMP','TMP','HOME','USERPROFILE'].flatMap(name=>
  process.env[name] ? [[name,process.env[name]]] : []));
const load="import sys,runpy;sys.path.insert(0,'benchmark');runpy.run_module('eagle_recheck',run_name='__main__')";
async function read(action,signal) {
  const {stdout}=await execute(python,['-I','-B','-c',load,action,campaign,id,run,sha],
    {signal,env,windowsHide:true,maxBuffer:1<<18,timeout:90000});
  return JSON.parse(stdout);
}

let streams=0,dispatches=0;
const offline=async options=>{
  const runtime=await createLiveRuntime({...options,
    profiles:options.profiles.map(p=>({...p,api_key_env:'CADER_LOCAL_REVIEW_FIXTURE',base_url:'http://127.0.0.1:1'})),
    onEvent(event) {
      if (event.type==='tool.dispatch') dispatches++;
      options.onEvent?.(event);
    },
  });
  runtime.ctx.on('llm/stream',async function*(){
    if (++streams!==1) throw Error('Unexpected extra turn');
    const name='cader_recheck_repair',id='local-repair-review';
    yield {type:'block-start',index:0,blockType:'tool-call'};
    yield {type:'tool-call-delta',index:0,id,name,argumentsDelta:'{}'};
    yield {type:'block-end',index:0,block:{type:'tool-call',id,name,arguments:'{}'}};
    yield {type:'finish',reason:{kind:'tool-calls'}};
  });
  return runtime;
};
process.env.CADER_LOCAL_REVIEW_FIXTURE='local-component-only';
const result=await runRepairReview(root,{
  caseNumber:Number(id),currentSha256:sha,authorized:()=>true,
  snapshot:signal=>read('snapshot',signal),inspect:signal=>read('inspect',signal),
},offline);
console.log(JSON.stringify({case:Number(id),model:'deterministic',streams,dispatches,...result}));
if (result.status!=='scoped_match' || streams!==1 || dispatches!==1) process.exitCode=1;
