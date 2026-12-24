import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {mkdtemp,rm,writeFile} from 'node:fs/promises';
import {createRequire} from 'node:module';
import {tmpdir} from 'node:os';
import {join,resolve} from 'node:path';
import test from 'node:test';
import {pathToFileURL} from 'node:url';
import {runSheetOcr} from '@cader/profile';
import {sheetOcrPage} from '@cader/dsh-adapter';

const sharp=createRequire(resolve('packages/dsh-adapter/package.json'))('sharp');
const {parseBaidu,recognizeBaidu,prepareBaiduPage}=await import(pathToFileURL(resolve('packages/profile/dist/baidu-ocr.js')).href);
const model='unlimited-ocr-2';
const sample=(body:string,finish_reason='stop')=>({model,choices:[{index:0,finish_reason,
  message:{role:'assistant',content:'<PAGE>'+body}}],usage:{total_tokens:41}});
const first='<BLOCK>text[43,300,272,368]<FORK>R01: K12';
const pair='<BLOCK>text[41,500,400,800]<FORK>R02： 接线\nR03: A-2';

test('Baidu rows need valid, unique labels and matching locations within the same complete page',()=>{
  assert.deepEqual(parseBaidu(sample(first+pair),3).lines,['K12','接线','A-2']);
  assert.deepEqual(parseBaidu(sample(first+first+pair),3).lines,['','接线','A-2']);
  assert.deepEqual(parseBaidu(sample(first.replace('01','02')),3).lines,['','','']);
  for(const bad of ['K12 R02: 23','\\P','%%34','A\uFFFD','23\u0000','#','x'.repeat(49)])
    assert.deepEqual(parseBaidu(sample(first.replace('K12',bad)),1).lines,['']);
  for(const bad of [null,{...sample(first),error_code:403},sample(first,'length'),
    {...sample(first),model:'other'},sample(first+'<PAGE>'),{choices:[]}])
    assert.throws(()=>parseBaidu(bad,1),/OCR_/);
  assert.throws(()=>parseBaidu(sample(first),13),/OCR_SCOPE/);
});

test('only the numbered PNG is posted with a fixed model and no reference text',async()=>{
  const page=Buffer.from('synthetic');
  const result=await recognizeBaidu(page,'fixture',5000,1,async(url:string,init:RequestInit)=>{
    assert.equal(url,'https://qianfan.baidubce.com/v2/chat/completions');
    assert.equal(init.method,'POST');
    assert.equal(init.redirect,'error');
    assert.equal(new Headers(init.headers).get('authorization'),'Bearer fixture');
    assert.deepEqual(JSON.parse(String(init.body)),{model,stream:false,messages:[{role:'user',
      content:[{type:'image_url',image_url:{url:'data:image/png;base64,'+page.toString('base64')}}]}]});
    return Response.json(sample(first));
  });
  assert.deepEqual(result.lines,['K12']);
  await assert.rejects(recognizeBaidu(page,'fixture',1000,1,async()=>new Response(null,{status:429})),/OCR_HTTP_429/);
  await assert.rejects(runSheetOcr(process.cwd(),'absent',false,true,undefined,'baidu'),/USAGE_ERROR/);
  await assert.rejects(runSheetOcr(process.cwd(),'absent',true,false,undefined,'baidu'),/USAGE_ERROR/);
});

test('Baidu bounds crop count and cumulative source area across repeated plan entries',async(t)=>{
  const root=await mkdtemp(join(tmpdir(),'cader-ocr-'));
  t.after(()=>rm(root,{recursive:true,force:true}));
  const png=await sharp({create:{width:160,height:100,channels:3,background:'#000'}}).png().toBuffer();
  const item={sha256:createHash('sha256').update(png).digest('hex'),path:'local.png',windows:[[0,0,60,40,0]]};
  await writeFile(join(root,item.path),png);
  const {page,patches}=await prepareBaiduPage(root,[item]);
  assert.equal(patches.length,1);
  const {data,info}=await sharp(page).removeAlpha().raw().toBuffer({resolveWithObject:true});
  assert.equal(info.height,480);
  assert.equal(data[(160*info.width+200)*info.channels],0);
  assert.equal(data[(260*info.width+200)*info.channels],255);
  await assert.rejects(sheetOcrPage([]),/INVALID_OCR_WINDOW/);
  await assert.rejects(prepareBaiduPage(root,Array(13).fill(item)),/OCR_SCOPE/);
  await assert.rejects(prepareBaiduPage(root,[item,{...item,windows:[[60,30,60,40,90]]}]),/OCR_SCOPE/);
  await assert.rejects(prepareBaiduPage(root,[{...item,windows:[[0,0,160,100,0]]}]),/OCR_SCOPE/);
  await assert.rejects(prepareBaiduPage(root,[{...item,windows:Array(2).fill([0,0,20,20,0])}]),/OCR_SCOPE/);
  await assert.rejects(prepareBaiduPage(root,[{...item,sha256:'0'.repeat(64)}]),/OCR_SOURCE_CHANGED/);
});
