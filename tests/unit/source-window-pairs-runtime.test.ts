import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdir,writeFile,readFile} from 'node:fs/promises';
import {resolve,join} from 'node:path';
import {createHash} from 'node:crypto';
import {deflateSync} from 'node:zlib';
import {loadConfig} from '@cader/config';
import {createLiveRuntime} from '@cader/dsh-adapter';
import type {StreamChunk} from '@cader/dsh-adapter';
import {reviewSourceWindowPairs,sourceWindowPairsAccepted} from '@cader/profile';
import {fixtureWindowEvidence} from './source-window-fixture.js';

// Synthetic PNG and deterministic model/Native callbacks. Actual DSH only;
// this test never asserts real visual correctness or actual CAD execution.
function png(w:number,h:number){
 const crc=(b:Buffer)=>{let n=0xffffffff;for(const v of b){n^=v;for(let j=0;j<8;j++)n=(n>>>1)^((n&1)?0xedb88320:0);}return(n^0xffffffff)>>>0;};
 const chunk=(name:string,data:Buffer)=>{const b=Buffer.alloc(data.length+12);b.writeUInt32BE(data.length);b.write(name,4);data.copy(b,8);b.writeUInt32BE(crc(b.subarray(4,-4)),b.length-4);return b;};
 const header=Buffer.alloc(13);header.writeUInt32BE(w);header.writeUInt32BE(h,4);header[8]=8;
 const raw=Buffer.alloc((w+1)*h,255);for(let y=0;y<h;y++)raw[y*(w+1)]=0;
 return Buffer.concat([Buffer.from([137,80,78,71,13,10,26,10]),chunk('IHDR',header),chunk('IDAT',deflateSync(raw)),chunk('IEND',Buffer.alloc(0))]);
}
test('actual DSH reviews two HD pairs independently with exactly two attached images per model call',async()=>{
 const root=process.cwd(),dir=resolve('.cader/tests/source-window-independent-pairs');await mkdir(dir,{recursive:true});const image=join(dir,'source-fixture.png');await writeFile(image,png(2048,2048));const sha=createHash('sha256').update(await readFile(image)).digest('hex');
 const config=await loadConfig(root);process.env.CADER_PAIR_RUNTIME_FIXTURE='offline-fixture';let captures=0,models=0,attachments=0;
 const runtime=await createLiveRuntime({...config,root,runDirectory:dir,profiles:config.profiles.map(p=>({...p,api_key_env:'CADER_PAIR_RUNTIME_FIXTURE'})),onEvent:e=>{if(e.type==='image.attached')attachments++;},captureCadView:async(_s,view)=>{captures++;return {path:image,evidence:{document:'owned',...fixtureWindowEvidence({view}),sha256:sha}};}});
 runtime.ctx.on('llm/stream',async function*(request):AsyncGenerator<StreamChunk>{models++;assert.equal(attachments,models*2);assert.doesNotMatch(JSON.stringify(request.messages),/Paired ORIGINAL detail/);const schema:any=request.tools!.find(t=>t.name==='cader_submit_visual_report')!.parameters,id=('pair-'+models)as any,args=JSON.stringify({scope_id:schema.properties.scope_id.const,checked_entity_ids:[],verdict:'pass',defects:[],checklist:[{requirement_id:'indexed_region_fidelity',status:'pass',evidence:'deterministic pair fixture'}],uncertainties:[]});yield{type:'block-start',index:0,blockType:'tool-call'};yield{type:'tool-call-delta',index:0,id,name:'cader_submit_visual_report',argumentsDelta:args};yield{type:'block-end',index:0,block:{type:'tool-call',id,name:'cader_submit_visual_report',arguments:args}};yield{type:'finish',reason:{kind:'tool-calls'}};});
 const index:any={source:{sha256:sha,width:2048,height:2048},tiles:[{owner:[0,0,2048,2048],view:[0,0,2048,2048]}]},entities=[{object_id:1,bounding_box:{min:[0,0,0],max:[1000,1000,0]}}];
 try{const bundle=await reviewSourceWindowPairs({runtime,index,tile:0,entities,document:'owned',snapshot:'state',sourcePath:image,task:'generic source drawing'});assert.equal(captures,2);assert.equal(models,2);assert.equal(attachments,4);assert.ok(sourceWindowPairsAccepted(bundle,index,0,entities,'owned','state','state'));}finally{await runtime.dispose();}
});
