import assert from 'node:assert/strict';
import test from 'node:test';
import {createRequire} from 'node:module';
import {resolve} from 'node:path';
import {createHash} from 'node:crypto';
import {pathToFileURL} from 'node:url';
import {parseOcrResponse,recognizeWindow,runSheetOcr,runVectorRedraw} from '@cader/profile';
import {sheetWindow} from '@cader/dsh-adapter';

const sharp=createRequire(resolve('packages/dsh-adapter/package.json'))('sharp');
const page={index:0,finish_reason:'stop',text:'<｜ref｜>text<｜/ref｜>'};
const response={object:'ocr.result',purpose:'rich_layout_recognition',page_count:1,pages:[page]};

test('only the first bound disagreement gets an independent visual read',async()=>{
  const {conflict}=await import(pathToFileURL(resolve('packages/profile/dist/sheet-joint.js')).href);
  const hash=(bytes:Buffer)=>createHash('sha256').update(bytes).digest('hex');
  const patch=Buffer.from('pixels');
  const digest='a'.repeat(64);
  const windows=[[5,6,75,22,0],[55,60,30,85,90]];
  const plan={source:{sha256:digest},lines:windows.map((window,i)=>({
    window,kind:i?'identifier':'chinese',text:i?'K11':'开关'
  }))};
  const reads=windows.map((window,i)=>{
    const binding={source:digest,window,png:hash(patch)};
    return {...binding,patch,id:hash(Buffer.from(JSON.stringify(binding))),text:i?'K12':'升关'};
  });
  assert.equal(conflict(plan,digest,windows,reads.slice().reverse()).kind,'chinese');
  assert.equal(conflict(plan,digest,windows,[]),undefined);
  assert.throws(()=>conflict(plan,digest,windows,[{...reads[0],patch:Buffer.from('other')}]),/OCR_SCOPE/);
  assert.throws(()=>conflict(plan,digest,windows.slice().reverse(),reads),/OCR_SCOPE/);
  assert.throws(()=>conflict(plan,'b'.repeat(64),windows,reads),/OCR_SCOPE/);
  assert.throws(()=>conflict(plan,digest,windows,[{...reads[0],id:'fake'}]),/OCR_SCOPE/);
  reads[0]!.text=' 开关 ';
  assert.equal(conflict(plan,digest,windows,reads).local,'K11');
  reads[1]!.text='%%';
  assert.equal(conflict(plan,digest,windows,reads),undefined);
});

test('OCR fails closed before reading files or accepting partial text',async()=>{
  await assert.rejects(runSheetOcr(process.cwd(),'absent',false),/USAGE_ERROR/);
  await assert.rejects(runVectorRedraw(process.cwd(),{image:'absent.png',authorizeWrite:false,reviewWindow:[0,0,50,60]}),/USAGE_ERROR/);
  for(const r of [{...response,error:{}},{...response,pages:[]},{...response,pages:[{...page,finish_reason:'length'}]},
    {...response,purpose:'text_recognition'},{...response,page_count:2}])assert.throws(()=>parseOcrResponse(r),/OCR_/);
});

test('single native rotated PNG is sent as multipart without document storage',async()=>{
  const data=await sharp({create:{width:88,height:42,channels:3,background:'#fff'}}).png().toBuffer();
  await assert.rejects(sheetWindow(data,[78,0,20,20],0),/INVALID_OCR_WINDOW/);
  const patch=await sheetWindow(data,[7,2,70,24],90);
  const meta=await sharp(patch).metadata();
  assert.deepEqual([meta.width,meta.height],[24,70]);
  const text=await recognizeWindow(patch,'fixture',async(url,init)=>{
    assert.equal(url,'https://api.deepseek.com/v1/tools/ocr');
    assert.equal(init?.method,'POST');
    assert.equal(init?.redirect,'error');
    assert.equal(new Headers(init?.headers).get('authorization'),'Bearer fixture');
    const form=init?.body as FormData;
    assert.deepEqual(Array.from(form.keys()),['purpose','file']);
    assert.equal(form.get('purpose'),response.purpose);
    assert.deepEqual(Buffer.from(await (form.get('file') as Blob).arrayBuffer()),patch);
    return Response.json(response);
  });
  assert.equal(text,page.text);
  await assert.rejects(recognizeWindow(patch,'fixture',async()=>new Response(null,{status:429})),/OCR_HTTP_429/);
});

test('rotated line extraction keeps the exact source corner through 3x display scaling',async()=>{
  const pixels=Buffer.alloc(120*50,255);
  pixels[10*120+80]=0;
  const image=await sharp(pixels,{raw:{width:120,height:50,channels:1}}).png().toBuffer();
  const patch=await sheetWindow(image,[80,10,30,20],90,3);
  const {info,data}=await sharp(patch).greyscale().raw().toBuffer({resolveWithObject:true});
  assert.deepEqual([info.width,info.height],[60,90]);
  assert.equal(data[59],0);
  assert.equal(data[0],255);
  const result=await recognizeWindow(patch,'fixture',async(_url,init)=>{
    assert.equal((init!.body as FormData).get('purpose'),'text_recognition');
    return Response.json({...response,purpose:'text_recognition',pages:[{...page,text:'QF2'}]});
  },true);
  assert.equal(result,'QF2');
  await assert.rejects(runVectorRedraw(process.cwd(),{image:'absent.png',authorizeWrite:true,localOnly:true,authorizeOcr:true}),/USAGE_ERROR/);
});
