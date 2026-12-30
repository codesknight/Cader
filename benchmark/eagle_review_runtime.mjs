// Local DSH/Cordis exercise. An in-process deterministic stream requests the
// registered tool. No provider request or model access to the campaign.
import { execFile } from 'node:child_process';
import { resolve } from 'node:path';
import { promisify } from 'node:util';
import { createLiveRuntime } from '@cader/dsh-adapter';

const reviews=new Map([
  ['pair',['cader_review_pair_study','eagle_pair_study']],
  ['contacts',['cader_review_contact_study','eagle_contact_study']],
  ['repair',['cader_recheck_repair','eagle_recheck']],
  ['power',['cader_review_power_contacts','eagle_power_review']],
  ['sheet',['cader_review_sheet_cycle','eagle_sheet_review']],
  ['ground',['cader_review_ground_branches','eagle_sheet_review']],
]);

function boundArgs(args,campaign) {
  return args.length===3 && args[0]===campaign && args[1]!==args[2] &&
    args.slice(1).every(value=>typeof value==='string' && /^[a-f0-9]{64}$/.test(value));
}

export const pairStudyArgs=args=>boundArgs(args,'p3119-20261230');
export const contactStudyArgs=args=>boundArgs(args,'p3113-20261230');
export const sheetReviewArgs=args=>boundArgs(args,'p3109-20261230');

// The sheet reader emits one sorted compact ASCII object. Re-encode to
// catch duplicate keys (including nested ones) before TS sees the result.
export function parseSheetResponse(stdout) {
  const keys=new Set();
  const normalized=JSON.parse(stdout,(key,value)=>{
    keys.add(key);
    // The sole float is a distance in [0,0.12]. Python writes 0.0 and
    // uses exponents below 1e-4, with at least two exponent digits.
    if (key==='max_error_pt' && typeof value==='number' && value>=0 && value<1e-4) {
      return JSON.rawJSON(value===0?'0.0':value.toExponential().replace(/e-(\d)$/,'e-0$1'));
    }
    return value;
  });
  const line=JSON.stringify(normalized,[...keys].sort());
  if (stdout!==line+'\n' && stdout!==line+'\r\n') throw Error('Invalid sheet review response');
  return JSON.parse(stdout);
}

export function localReview(kind,args) {
  if (!reviews.has(kind)) throw Error('Unknown review');
  const [name,moduleName]=reviews.get(kind);
  const inputs=[...args];
  const registered=kind==='sheet' || kind==='ground';
  if (kind==='pair' && !pairStudyArgs(inputs)) throw Error('Invalid paired study binding');
  if (kind==='contacts' && !contactStudyArgs(inputs)) throw Error('Invalid contact binding');
  if (registered && !sheetReviewArgs(inputs)) throw Error('Invalid sheet binding');
  if (kind==='ground') inputs.push('--ground');
  const python=resolve('cader-mcp/.venv',process.platform==='win32'?'Scripts/python.exe':'bin/python');
  const execute=promisify(execFile);
  const env=Object.fromEntries(['SystemRoot','PATH','TEMP','TMP','HOME','USERPROFILE'].flatMap(name=>
    process.env[name] ? [[name,process.env[name]]] : []));
  const load="import sys,runpy;sys.path.insert(0,'benchmark');runpy.run_module('"+moduleName+"',run_name='__main__')";
  async function read(action,signal) {
    if (action!=='snapshot' && action!=='inspect') throw Error('Unknown review action');
    const {stdout}=await execute(python,['-I','-B','-c',load,action,...inputs],
      {signal,env,windowsHide:true,maxBuffer:1<<18,timeout:90000});
    return registered || kind==='contacts' || kind==='pair'?parseSheetResponse(stdout):JSON.parse(stdout);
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
