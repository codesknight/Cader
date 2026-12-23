import assert from 'node:assert/strict';
import test from 'node:test';
import {createRequire} from 'node:module';
import {resolve} from 'node:path';
import {parseOcrResponse,recognizeWindow,runSheetOcr,runVectorRedraw} from '@cader/profile';
import {sheetWindow} from '@cader/dsh-adapter';

const sharp=createRequire(resolve('packages/dsh-adapter/package.json'))('sharp');
const page={index:0,finish_reason:'stop',text:'<｜ref｜>text<｜/ref｜>'};
const response={object:'ocr.result',purpose:'rich_layout_recognition',page_count:1,pages:[page]};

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
