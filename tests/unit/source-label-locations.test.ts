import assert from 'node:assert/strict';import test from 'node:test';
import {parseSourceLabelLocations,sourceLabelSearchCrop}from'@cader/dsh-adapter';

test('bounded local text search preserves its proposed box and owner perception',()=>{
 assert.deepEqual(sourceLabelSearchCrop([100,200,130,310],[50,150,300,400]),[68,168,94,174]);
 assert.deepEqual(sourceLabelSearchCrop([1,2,513,514],[0,0,1000,1000]),[1,2,512,512]);
 assert.deepEqual(sourceLabelSearchCrop([0,0,20,10],[0,0,30,25]),[0,0,30,25]);
 for(const b of [[0,0,513,10],[-1,0,10,10],[5,5,1,10],[0,0,NaN,10]])assert.throws(()=>sourceLabelSearchCrop(b,[0,0,1000,1000]),/SCOPE_INVALID/);
});
for(const fault of ['none','source','crop','count','approved','outside','quad','literal','rotation','score','null','ink']as const)test('OCR boxes remain bounded hypotheses with no source or write approval: '+fault,()=>{
 const crop:[number,number,number,number]=[100,200,80,60],source='a'.repeat(64),value:any={contract:'cader-source-label-locations/1',method:'bounded-rapidocr-orthogonal/1',source_sha256:source,crop,quality_accepted:false,candidates:[{id:'b'.repeat(24),text_hypothesis:'UntrustedValue',bounds:[110,210,130,230],quad:[[110,210],[130,210],[130,230],[110,230]],input_rotation_clockwise:90,score_not_acceptance:.99,isolation_status:'clear',ink_bounds:[110,210,130,230],touches_crop_edge:false,source_approved:false}]};
 if(fault==='source')value.source_sha256='c'.repeat(64);if(fault==='crop')value.crop=[0,0,80,60];if(fault==='count')value.candidates=Array(17).fill(value.candidates[0]);if(fault==='approved')value.candidates[0].source_approved=true;if(fault==='outside')value.candidates[0].bounds[0]=99;if(fault==='quad')value.candidates[0].quad[0][0]=0;if(fault==='literal')value.candidates[0].text_hypothesis='X\nY';if(fault==='rotation')value.candidates[0].input_rotation_clockwise=45;if(fault==='score')value.candidates[0].score_not_acceptance=Infinity;if(fault==='null')value.candidates=[null];if(fault==='ink')value.candidates[0].ink_bounds=[0,0,1000,1000];
 if(fault!=='none'){assert.throws(()=>parseSourceLabelLocations(value,source,crop));return;}
 const report=parseSourceLabelLocations(value,source,crop);assert.equal(report.quality_accepted,false);assert.equal(report.candidates[0]!.source_approved,false);value.candidates[0].bounds[0]=0;assert.equal(report.candidates[0]!.bounds[0],110);
});
