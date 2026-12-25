import assert from 'node:assert/strict';
import test from 'node:test';
import {createRequire} from 'node:module';
import {createHash} from 'node:crypto';
import {join,resolve} from 'node:path';
import {mkdir,mkdtemp,writeFile} from 'node:fs/promises';
import {runVectorRedraw} from '@cader/profile';

const sharp=createRequire(resolve('packages/dsh-adapter/package.json'))('sharp');
const root=process.cwd();
const input=async()=>{
  const dir=await mkdtemp(resolve('.cader/tests/vector-'));
  const image=join(dir,'sample.png');
  await sharp({create:{width:1280,height:640,channels:3,background:'#fff'}}).png().toFile(image);
  return {image,authorizeWrite:true};
};
type Factory=NonNullable<Parameters<typeof runVectorRedraw>[2]>;
type Runtime=Awaited<ReturnType<Factory>>;
type Batch=NonNullable<Parameters<typeof runVectorRedraw>[3]>;
const score={recall:0.9,support:0.9,f1:0.9};
const synthetic:Batch=async(_root,dir)=>{
  const proof=Buffer.from('synthetic comparison data');
  await mkdir(join(dir,'native'));
  await writeFile(join(dir,'native/proof.png'),proof);
  return {ok:true,run:'native',verified_entities:4,verified_blocks:0,counts:{MTEXT:4},
    dwg_sha256:'fixture',batch_sha256:'fixture',proof_sha256:createHash('sha256').update(proof).digest('hex'),
    redraw_passes:1,correction_passes:1,before:score,after:score,proposed:2,corrected:1,
    content:{total:4,supported:4,fragment:0,conflict:0,uncertain:0,validator:'print-pair-v1' as const,sha256:'0'.repeat(64)},
    retained:1,local_verified:true,missing:0,unexpected:0};
};

test('vector redraw denies missing authorization before touching a path',async()=>{
  await assert.rejects(runVectorRedraw(root,{image:'absent.png',authorizeWrite:false}),/USAGE_ERROR/);
});

test('62 MP sheet remains outside ordinary image permissions',async()=>{
  const {readPng}=await import('@cader/config');
  const file=await input();
  const header=Buffer.alloc(33);
  Buffer.from('89504e470d0a1a0a','hex').copy(header);
  header.write('IHDR',12);
  header.writeUInt32BE(9362,16);
  header.writeUInt32BE(6622,20);
  await writeFile(file.image,header);
  await assert.rejects(readPng(root,file.image),/oversized/);
  assert.deepEqual(await readPng(root,file.image,'sheet'),header);
  header.writeUInt32BE(9999,16);
  await writeFile(file.image,header);
  await assert.rejects(readPng(root,file.image,'sheet'),/oversized/);
});

test('late denial, changed source and mixed review/write are rejected',async()=>{
  const image=await input();
  const never=async()=>assert.fail('No external calls');
  await assert.rejects(runVectorRedraw(root,{...image,canWrite:()=>false},never,never),/BATCH_DENIED/);
  await assert.rejects(runVectorRedraw(root,{...image,sourceSha:'changed'},never,never),/VECTOR_IMAGE_INVALID/);
  await assert.rejects(runVectorRedraw(root,{...image,existing:'batch'},never,never),/USAGE_ERROR/);
});
test('local-only mode cannot start a model or accept visual quality',async()=>{
  const result=await runVectorRedraw(root,{...await input(),localOnly:true},async()=>assert.fail(),synthetic);
  assert.equal(result.ok,true);
  assert.equal(result.quality_accepted,false);
  assert.equal(result.reported_tokens,0);
});

for(const verdict of ['consistent','uncertain','different','missing-content','content-conflict','legacy-content']){
  test('one bound dispatch followed by isolated review, labels '+verdict,async()=>{
    let tokens=0,dispatches=0,ended=0;
    const factory:Factory=async options=>{
      const exec={concludeTurn(){ended++;}} as never;
      const run=async (...args:Parameters<Runtime['run']>)=>{
        const request=args[2]!;
        if(!tokens){
          const tool=options.executionTools![0]!;
          assert.deepEqual(request.onlyTools,['cader_rebuild_sheet']);
          assert.ok(request.reserveAfterTurnTokens!>0);
          assert.equal((await sharp(request.image).metadata()).width,896);
          await assert.rejects(async()=>tool.execute({layout:'table',path:'target.dwg'},exec));
          assert.equal(dispatches,0);
          await tool.execute({layout:'mixed'},exec);
          await assert.rejects(async()=>tool.execute({layout:'table'},exec),/BATCH_DENIED/);
          tokens+=100;
        }else{
          assert.equal(request.independentEvidence,true);
          assert.deepEqual(request.onlyTools,['cader_submit_sheet_review']);
          assert.equal((await sharp(request.image).metadata()).width,1280);
          assert.match(request.comparisonImage!,/proof\.png$/);
          await request.extraTools![0]!.execute({layout:'consistent',labels:verdict.includes('content')?'consistent':verdict,symbols:'consistent',
            connections:'consistent',detail:'Test evidence'},exec);
          tokens+=200;
        }
        return {status:'succeeded',modelSteps:1};
      };
      return {run,enableTaskBudget(){},budgetState:()=>({reported_tokens:tokens}),dispose(){}} as unknown as Runtime;
    };
    const result=await runVectorRedraw(root,await input(),factory,async(...args)=>{
      dispatches++;
      const evidence=await synthetic(...args);
      if(verdict==='missing-content')delete evidence.content;
      if(verdict==='legacy-content')evidence.content={...evidence.content!,validator:undefined};
      if(verdict==='content-conflict')evidence.content={...evidence.content!,supported:3,conflict:1};
      return evidence;
    });
    assert.equal(result.failure,undefined);
    assert.equal(dispatches,1);
    assert.equal(ended,2);
    assert.equal(result.reported_tokens,300);
    assert.equal(result.quality_accepted,verdict==='consistent');
    assert.equal(result.engineering_verified,false);
  });
}
test('unknown batch outcome is never replayed or delivered',async()=>{
  let calls=0;
  const result=await runVectorRedraw(root,{...await input(),localOnly:true},undefined,async()=>{
    calls++;throw Error('unconfirmed');
  });
  assert.equal(calls,1);
  assert.equal(result.artifact,null);
  assert.match(result.failure!,/NO_AUTOMATIC_RETRY/);
});
