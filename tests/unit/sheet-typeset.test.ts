import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {mkdir,mkdtemp,readFile,writeFile} from 'node:fs/promises';
import {join,resolve} from 'node:path';
import {pathToFileURL} from 'node:url';
import test from 'node:test';

const sha=(b:Buffer)=>createHash('sha256').update(b).digest('hex');
const encode=(v:unknown)=>Buffer.from(JSON.stringify(v));

test('native paragraph counts are bound to the authorized TEXT, correction and layout',async()=>{
  const {verifyBatch}=await import(pathToFileURL(resolve('packages/profile/dist/vector-redraw.js')).href);
  const root=resolve('.cader/tests');
  await mkdir(root,{recursive:true});
  const dir=await mkdtemp(join(root,'typeset-'));
  for (const d of ['engine/final','native'])await mkdir(join(dir,d),{recursive:true});
  const png=Buffer.from('89504e470d0a1a0a','hex'),digest=sha(png);
  const key='B'+digest.slice(0,12);
  const save=(name:string,data:Buffer)=>writeFile(join(dir,name),data);
  const source={sha256:digest}, dwg=Buffer.from('AC1032');
  const original={type:'TEXT',layer:'LABELS',align:'MIDDLE',value:'T1',at:[40,-20]};
  let batch=encode({source,text_trials:1,entities:[original],blocks:{},label_targets:[[25,10,55,30]]});
  await save('engine/final/'+key+'.cad.json',batch);
  await save('engine/final/'+key+'.semantic.json',encode({source,after:{missing:[],unexpected:[]}}));
  await save('dispatch.json',encode({source:digest,batch:sha(batch),target:'native'}));
  await save('native/result.dwg',dwg);
  await save('native/proof.png',png);
  await save('source.png',png);
  const changes=encode({accepted:[{index:0,at:[40,-18]}]});
  await save('native/changes.json',changes);
  const score={f1:.8,recall:.8,support:.8};
  const item={index:0,row:{type:'MTEXT',value:'T1',layer:'LABELS',at:[40,-18],paragraph:{head:1.2,vertical:2,track:1}}};
  async function setup(accepted:unknown[]){
    const layout=encode({accepted});
    await save('native/typeset.json',layout);
    await save('native/report.json',encode({ok:true,run:'native',dwg_sha256:sha(dwg),batch_sha256:sha(batch),
      verified_entities:1,verified_blocks:0,counts:{MTEXT:1},redraw_passes:1,correction_passes:1,
      before:score,after:score,proposed:1,corrected:1,retained:1,local_verified:true,typeset:{
        verified:true,outside_pixels:0,accepted:accepted.length,retained:accepted.length,
        changes_sha256:sha(changes),typeset_sha256:sha(layout)}}));
  }
  await setup([item]);
  assert.equal((await verifyBatch(dir,digest)).counts.MTEXT,1);
  const originalReport=JSON.parse((await readFile(join(dir,'native/report.json'))).toString());
  for(const check of [undefined,'weight-contrast-v1','weight-gray-v2',null,'unknown']){
    const audit=encode({source:digest,dwg:sha(dwg),batch:sha(batch),proof:sha(png),
      validator:'print-pair-v1',stroke_check:check,decisions:['uncertain']});
    const content={validator:'print-pair-v1',sha256:sha(audit),total:1,uncertain:1,supported:0,fragment:0,conflict:0};
    await save('native/content.json',audit);
    await save('native/report.json',encode({...originalReport,content}));
    if(check==='unknown'||check===null)await assert.rejects(verifyBatch(dir,digest));
    else assert.equal((await verifyBatch(dir,digest)).content?.uncertain,1);
  }
  await setup([item]);
  await save('native/typeset.json',Buffer.from('{}'));
  await assert.rejects(verifyBatch(dir,digest),/LAYOUT_BINDING/);
  for(const patch of [{value:'T2'},{layer:'WIRE'},{at:[40,-20]}]){
    await setup([{index:0,row:{...item.row,...patch}}]);
    await assert.rejects(verifyBatch(dir,digest),/LAYOUT_REPLACEMENT/);
  }
  await setup([item,item]);
  await assert.rejects(verifyBatch(dir,digest),/LAYOUT_REPLACEMENT/);
  const runs=[[1,1],[.9,.8]];
  const paragraph={...item.row.paragraph,head:1,runs,family:1};
  for(const invalid of [{bottom:true},{runs:[runs[0]]},{tail:.95},{family:undefined}]){
    await setup([{...item,row:{...item.row,paragraph:{...paragraph,...invalid}}}]);
    await assert.rejects(verifyBatch(dir,digest),/LAYOUT_REPLACEMENT/);
  }
  await setup([{...item,row:{...item.row,paragraph}}]);
  assert.equal((await verifyBatch(dir,digest)).counts.MTEXT,1);
  batch=encode({...JSON.parse(batch.toString()),entities:[{...original,align:undefined}]});
  await save('engine/final/'+key+'.cad.json',batch);
  await save('dispatch.json',encode({source:digest,batch:sha(batch),target:'native'}));
  await setup([{...item,row:{...item.row,paragraph:{...paragraph,bottom:true}}}]);
  assert.equal((await verifyBatch(dir,digest)).counts.MTEXT,1);
});
