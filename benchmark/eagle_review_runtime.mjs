// Local DSH/Cordis exercise. An in-process deterministic stream requests the
// registered tool. No provider request or model access to the campaign.
import { execFile } from 'node:child_process';
import { resolve } from 'node:path';
import { promisify } from 'node:util';
import { createLiveRuntime } from '@cader/dsh-adapter';

export function localReview(kind,args) {
  const repair=kind==='repair';
  if (!repair && kind!=='power') throw Error('Unknown review');
  const name=repair?'cader_recheck_repair':'cader_review_power_contacts';
  const moduleName=repair?'eagle_recheck':'eagle_power_review';
  const python=resolve('cader-mcp/.venv',process.platform==='win32'?'Scripts/python.exe':'bin/python');
  const execute=promisify(execFile);
  const env=Object.fromEntries(['SystemRoot','PATH','TEMP','TMP','HOME','USERPROFILE'].flatMap(name=>
    process.env[name] ? [[name,process.env[name]]] : []));
  const load="import sys,runpy;sys.path.insert(0,'benchmark');runpy.run_module('"+moduleName+"',run_name='__main__')";
  async function read(action,signal) {
    const {stdout}=await execute(python,['-I','-B','-c',load,action,...args],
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
      const id='local-'+kind+'-review';
      yield {type:'block-start',index:0,blockType:'tool-call'};
      yield {type:'tool-call-delta',index:0,id,name,argumentsDelta:'{}'};
      yield {type:'block-end',index:0,block:{type:'tool-call',id,name,arguments:'{}'}};
      yield {type:'finish',reason:{kind:'tool-calls'}};
    });
    return runtime;
  };
  process.env.CADER_LOCAL_REVIEW_FIXTURE='local-component-only';
  return {offline,read,stats:()=>({model:'deterministic',streams,dispatches})};
}
