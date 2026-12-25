import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {mkdir,mkdtemp,readFile,writeFile} from 'node:fs/promises';
import {createRequire} from 'node:module';
import {join,resolve} from 'node:path';
import test from 'node:test';
import {pathToFileURL} from 'node:url';
import {runVectorRedraw} from '@cader/profile';

const root=process.cwd();
const sharp=createRequire(resolve('packages/dsh-adapter/package.json'))('sharp');
const hash=(data:Buffer)=>createHash('sha256').update(data).digest('hex');
const dwg=Buffer.from('AC1032 fixture');
const dxf=Buffer.from('original');
const copy=Buffer.from('trial');
const ready={status:'ready',safe:true,delivery:false,added:1,sha256:hash(copy)};
type Batch=NonNullable<Parameters<typeof runVectorRedraw>[3]>;
type Trial=NonNullable<Parameters<typeof runVectorRedraw>[4]>;

async function input(){
  const base=join(root,'.cader/tests');
  await mkdir(base,{recursive:true});
  const workspace=await mkdtemp(join(base,'text-agent-'));
  const image=join(workspace,'source.png');
  await sharp({create:{width:128,height:80,channels:3,background:'#fff'}}).png().toFile(image);
  return {workspace,image,authorizeWrite:true,localOnly:true,smallTextTrial:true};
}

// Exercise actual receipt verification on a synthetic private batch. No COM or model.
const batch:Batch=async(_root,dir,source)=>{
  const {verifyBatch}=await import(pathToFileURL(resolve('packages/profile/dist/vector-redraw.js')).href);
  const name='engine/final/B'+source.slice(0,12);
  const data=Buffer.from(JSON.stringify({source:{sha256:source},entities:[{type:'TEXT'}],blocks:{}}));
  const save=(path:string,value:unknown)=>writeFile(join(dir,path),JSON.stringify(value));
  const score={f1:.91,support:.91,recall:.91};
  await mkdir(join(dir,'engine/final'),{recursive:true});
  await mkdir(join(dir,'native'));
  await writeFile(join(dir,name+'.cad.json'),data);
  await writeFile(join(dir,name+'.dxf'),dxf);
  await save(name+'.semantic.json',{source:{sha256:source},after:{missing:[],unexpected:[]}});
  await save('dispatch.json',{source,batch:hash(data),target:'native'});
  await writeFile(join(dir,'native/result.dwg'),dwg);
  await writeFile(join(dir,'native/proof.png'),await readFile(join(dir,'source.png')));
  await save('native/report.json',{ok:true,run:'native',dwg_sha256:hash(dwg),batch_sha256:hash(data),
    verified_entities:1,verified_blocks:0,counts:{TEXT:1},redraw_passes:1,correction_passes:1,
    before:score,after:score,proposed:0,corrected:0,retained:0,local_verified:true});
  return verifyBatch(dir,source);
};

async function candidate(dir:string){
  await mkdir(join(dir,'text-trial'));
  await writeFile(join(dir,'text-trial/candidate.dxf'),copy);
}

async function observation(dir:string,source:string,added:number){
  const folder=join(dir,'text-trial');
  await mkdir(folder,{recursive:true});
  const review=Buffer.from(JSON.stringify({
    source:{sha256:source,id:'B'+source.slice(0,12)},delivery:false,review_only:true,
    limit:1440,orthogonal:1,oblique_rows:[],
  }));
  await writeFile(join(folder,'review-only.json'),review);
  await writeFile(join(folder,'verification.json'),JSON.stringify({
    printed:false,delivery:false,content_review_required:true,
    checks:{added,safe:true,issues:[]},review_only_sha256:hash(review),
  }));
}

test('local text trial keeps the reviewed DWG, binding and independent receipt',async()=>{
  const request=await input();
  let calls=0;
  const report=await runVectorRedraw(root,request,async()=>assert.fail(),batch,async(args,signal)=>{
    calls++;
    assert.equal(args.root,root);
    assert.notEqual(args.workspace,root);
    assert.equal(signal.aborted,false);
    assert.equal(args.authorized(),true);
    const claim=JSON.parse(await readFile(join(args.dir,'text-trial-claim.json'),'utf8'));
    assert.equal(claim.source,args.source);
    assert.equal(claim.original,hash(dxf));
    await candidate(args.dir);
    await observation(args.dir,args.source,1);
    return JSON.stringify(ready)+'\n';
  });
  assert.equal(calls,1);
  assert.equal(report.ok,true);
  assert.equal(report.artifact,join(report.runDirectory,'native/result.dwg'));
  assert.equal(report.quality_accepted,false);
  assert.equal(report.reported_tokens,0);
  assert.equal(report.text_trial?.file,'text-trial/candidate.dxf');
  const receipt=JSON.parse(await readFile(join(report.runDirectory,'text-trial-receipt.json'),'utf8'));
  assert.equal(receipt.dwg,hash(dwg));
  assert.equal(receipt.source,report.source);
  assert.equal(receipt.sha256,hash(copy));
  assert.equal(receipt.delivery,false);
});

for(const [status,safe] of [['empty',true],['held',false],['unavailable',false]] as const){
  test('no candidate for '+status,async()=>{
    const message={status,safe,added:0,delivery:false};
    const report=await runVectorRedraw(root,await input(),undefined,batch,async({dir,source})=>{
      if(status==='empty')await observation(dir,source,0);
      return JSON.stringify(message);
    });
    assert.deepEqual(report.text_trial,message);
    assert.equal(report.ok,true);
    assert.equal(report.artifact,join(report.runDirectory,'native/result.dwg'));
  });
}

for(const fault of ['none','digest','oversize','writable']){
  test('oblique observations stay local and review-only: '+fault,async()=>{
    const report=await runVectorRedraw(root,await input(),undefined,batch,async({dir,source})=>{
      const folder=join(dir,'text-trial');
      await mkdir(folder);
      const proof=Buffer.from(JSON.stringify({
        source:{sha256:source,id:'B'+source.slice(0,12)},delivery:false,review_only:true,
        limit:1440,orthogonal:fault==='oversize'?1440:1439,
        oblique_rows:[{review_only:fault!=='writable',text:'fixture-private'}],
      }));
      await writeFile(join(folder,'review-only.json'),proof);
      await writeFile(join(folder,'verification.json'),JSON.stringify({
        printed:false,delivery:false,content_review_required:true,
        checks:{added:0,safe:true,issues:[]},review_only_sha256:fault==='digest'?hash(copy):hash(proof),
      }));
      return JSON.stringify({status:'empty',added:0,safe:true,delivery:false});
    });
    assert.equal(report.ok,true);
    assert.equal(report.text_trial?.status,fault==='none'?'empty':'held');
    assert.equal(report.text_trial?.review_only?.oblique,fault==='none'?1:undefined);
    assert.equal(report.text_trial?.review_only?.tall,fault==='none'?0:undefined);
    assert.equal(report.text_trial?.file,undefined);
    assert.ok(!JSON.stringify(report).includes('fixture-private'));
  });
}

for(const fault of ['none','mixed','over-budget','over-count','writable','unknown-kind','null','non-orthogonal']){
  test('tall ink is counted separately and cannot justify DXF insertions: '+fault,async()=>{
    const mixed=fault==='mixed'||fault==='over-budget';
    const valid=fault==='none'||fault==='mixed';
    const report=await runVectorRedraw(root,await input(),undefined,batch,async({dir,source})=>{
      await candidate(dir);
      const folder=join(dir,'text-trial');
      const packet=Buffer.from(JSON.stringify({
        source:{sha256:source,id:'B'+source.slice(0,12)},delivery:false,review_only:true,
        limit:1440,orthogonal:fault==='non-orthogonal'?0:fault==='over-count'?1000:fault==='mixed'?1343:1344,
        oblique_rows:mixed?[{review_only:true}]:[],
        tall_rows:fault==='null'?null:Array(fault==='over-count'?97:96).fill({
          kind:fault==='unknown-kind'?'other':'tall_ink',review_only:fault!=='writable',text:'local-only-private',
        }),
      }));
      await writeFile(join(folder,'review-only.json'),packet);
      await writeFile(join(folder,'verification.json'),JSON.stringify({
        printed:false,delivery:false,content_review_required:true,
        checks:{added:1,safe:true,issues:[]},review_only_sha256:hash(packet),
      }));
      return JSON.stringify(ready);
    });
    assert.equal(report.ok,true);
    assert.equal(report.artifact,join(report.runDirectory,'native/result.dwg'));
    assert.equal(report.text_trial?.status,valid?'ready':'held');
    assert.equal(report.text_trial?.delivery,false);
    assert.equal(report.text_trial?.added,valid?1:0);
    assert.equal(report.text_trial?.file,valid?'text-trial/candidate.dxf':undefined);
    assert.equal(report.text_trial?.review_only?.tall,valid?96:undefined);
    assert.equal(report.text_trial?.review_only?.oblique,valid?Number(mixed):undefined);
    const receipt=await readFile(join(report.runDirectory,'text-trial-receipt.json'),'utf8');
    assert.equal(JSON.stringify(report).includes('local-only-private'),false);
    assert.equal(receipt.includes('local-only-private'),false);
  });
}

test('engineering review shares the detection budget without raising the writable count',async()=>{
  const {checkSmallTextReview}=await import(pathToFileURL(resolve('packages/profile/dist/engineering.js')).href);
  const legacy={file:'small-text.json',sha256:hash(copy),review_only:true,candidates:960};
  assert.deepEqual(checkSmallTextReview(legacy,false),legacy);
  for(const trial of [false,true]){
    const candidates=(trial?1440:960)-96-10;
    const current={...legacy,candidates,tall_candidates:96,oblique_candidates:10};
    assert.deepEqual(checkSmallTextReview(current,trial),current);
    assert.throws(()=>checkSmallTextReview({...current,candidates:candidates+1},trial));
    for(const bad of [-1,97,null,'3',0.25]){
      assert.throws(()=>checkSmallTextReview({...current,candidates:1,tall_candidates:bad},trial));
    }
    assert.throws(()=>checkSmallTextReview({...current,review_only:false},trial));
    assert.throws(()=>checkSmallTextReview({...current,tall_rows:[{text:'private'}]},trial));
  }
});

for(const fault of ['hash','extra-line','over-budget','input-changed','delivery','unsafe','file','missing','missing-proof','threw','cancel']){
  test('a failed independent trial preserves the original without retry: '+fault,async()=>{
    const controller=new AbortController();
    let calls=0;
    const run:Trial=async({dir,source},signal)=>{
      calls++;
      if(fault==='threw')throw Error('failed');
      if(fault==='cancel'){
        controller.abort();
        assert.equal(signal.aborted,true);
      }
      if(fault==='input-changed')await writeFile(join(dir,'engine/final/B'+source.slice(0,12)+'.dxf'),copy);
      if(fault!=='missing')await candidate(dir);
      if(fault!=='missing-proof')await observation(dir,source,1);
      if(fault==='extra-line')return 'unexpected\n'+JSON.stringify(ready);
      const patch:Record<string,object>={hash:{sha256:'0'.repeat(64)},delivery:{delivery:true},
        'over-budget':{added:1441},unsafe:{safe:false},file:{file:'../export.dxf'}};
      return JSON.stringify({...ready,...patch[fault]});
    };
    const report=await runVectorRedraw(root,{...await input(),signal:controller.signal},undefined,batch,run);
    assert.equal(calls,1);
    assert.equal(report.ok,true);
    assert.equal(report.artifact,join(report.runDirectory,'native/result.dwg'));
    assert.equal(report.text_trial?.status,'held');
    assert.equal(report.text_trial?.reason,fault==='cancel'?'cancelled':'unverified');
    assert.equal(report.text_trial?.file,undefined);
  });
}

test('changed original after trial invalidates the combined proof and suppresses both artifacts',async()=>{
  const result=await runVectorRedraw(root,await input(),undefined,batch,async({dir})=>{
    await candidate(dir);
    await writeFile(join(dir,'native/result.dwg'),'AC1032 changed');
    return JSON.stringify(ready);
  });
  assert.equal(result.failure,'CHECK_PRIVATE_BATCH_NO_AUTOMATIC_RETRY');
  assert.equal(result.ok,false);
  assert.equal(result.artifact,null);
  assert.equal(result.text_trial,undefined);
  await assert.rejects(readFile(join(result.runDirectory,'text-trial-receipt.json')),{code:'ENOENT'});
});

test('the diagnostic cannot run for existing reviews, revoked writes or an unknown CAD result',async()=>{
  const request=await input();
  let allowed=true;
  const never=async()=>assert.fail('unauthorized trial');
  await assert.rejects(runVectorRedraw(root,{...request,existing:'old',localOnly:false,authorizeWrite:false},
    undefined,never,never),/USAGE_ERROR/);
  const revoked=await runVectorRedraw(root,{...request,canWrite:()=>allowed},undefined,async(...args)=>{
    const receipt=await batch(...args);
    allowed=false;
    return receipt;
  },never);
  assert.equal(revoked.text_trial,undefined);
  const failed=await runVectorRedraw(root,request,undefined,async()=>{throw Error();},never);
  assert.equal(failed.text_trial,undefined);
  assert.match(failed.failure!,/NO_AUTOMATIC_RETRY/);
});

test('an existing claim blocks replay, even if no receipt was recorded',async()=>{
  let calls=0;
  const result=await runVectorRedraw(root,await input(),undefined,async(...args)=>{
    const receipt=await batch(...args);
    await writeFile(join(args[1],'text-trial-claim.json'),'pending');
    return receipt;
  },async()=>{calls++; throw Error();});
  assert.equal(calls,0);
  assert.equal(result.ok,true);
  assert.equal(result.text_trial?.status,'held');
  assert.equal(await readFile(join(result.runDirectory,'text-trial-claim.json'),'utf8'),'pending');
});
