import assert from 'node:assert/strict';
import test from 'node:test';
import {parseSourceGeometrySupport, parseSourceLabelLocations} from '@cader/dsh-adapter';
import {sourceGeometrySupportInput} from '@cader/profile';
import {geometryFixture} from './source-geometry-fixture.js';

const meta = {asset_sha256:'a'.repeat(64),not_source_approval:true};
const line = {kind:'line',start:[60,60],end:[80,60],width:1};
const symbol = {...meta,category:'contact',similarity:.97,bounds:[60,59,81,72],shapes:[line]};

test('P2 hypotheses stay in the read-only group and cannot certify proposals',()=>{
    const f=geometryFixture();
    const input={...sourceGeometrySupportInput(f.index,f.group,[]),observations_only:true as const};
    const report={...f.support,geometry_supported:false,path_checks:[],proposed_item_ids:[],
        symbol_hypothesis:symbol};
    assert.equal(parseSourceGeometrySupport(report,input).symbol_hypothesis?.category,'contact');
    const repeated={...symbol,basis:'registered',bounds:[60,59,81,63],lead_shapes:[
        {kind:'line',start:[60,60],end:[60,67],width:1}],copies:[
        {bounds:[60,66,81,70],similarity:.99,shapes:[{...line,start:[60,67],end:[80,67],width:1.2}]}
    ]};
    const parse=(s:unknown)=>parseSourceGeometrySupport({...report,symbol_hypothesis:s},input);
    assert.equal(parse(repeated).symbol_hypothesis?.copies?.length,1);
    for(const bad of [{...repeated,basis:'vector',similarity:.96}, {...repeated,copies:[...repeated.copies,...repeated.copies]},
        {...repeated,lead_shapes:[{...line,end:[120,50]}]},
        {...repeated,copies:[{...repeated.copies[0],shapes:[{...line,start:[60,67],end:[79,67]}]}]},
        {...repeated,copies:[{...repeated.copies[0],similarity:.8}]},
        {...repeated,copies:[{...repeated.copies[0],bounds:[60,66,81,120]}]}]){
        assert.throws(()=>parse(bad),/SYMBOL_HYPOTHESIS/);
    }
    const circle={kind:'circle',center:[66,65],radius:4,width:1};
    assert.equal(parseSourceGeometrySupport({...report,symbol_hypothesis:{...symbol,shapes:[circle]}},
        input).symbol_hypothesis?.shapes[0]?.kind,'circle');
    for(const fault of [null,{...symbol,category:'unknown'}, {...symbol,asset_sha256:'x'},
        {...symbol,similarity:.8},{...symbol,not_source_approval:false},{...symbol,extra:true},
        {...symbol,bounds:[20,50,90,90]}, {...symbol,shapes:Array(17).fill(line)},
        {...symbol,shapes:[{...circle,radius:12}]},
        {...symbol,shapes:[{...line,width:0}]},{...symbol,shapes:[{...line,end:[81,60]}]}]){
        assert.throws(()=>parseSourceGeometrySupport({...report,symbol_hypothesis:fault},input),
            /SYMBOL_HYPOTHESIS/);
    }
    assert.throws(()=>parseSourceGeometrySupport({...f.support,symbol_hypothesis:symbol},
        sourceGeometrySupportInput(f.index,f.group,f.candidate.inside)),/SYMBOL_HYPOTHESIS/);
});

test('P2 OCR alternatives cannot replace raw readings, escape the crop or claim isolation',()=>{
    const crop:[number,number,number,number]=[100,200,80,60],source='b'.repeat(64);
    const candidate={text_hypothesis:'Q1',bounds:[110,210,150,225],score_not_acceptance:.9};
    const extra={...meta,removed_pixels:30,alternatives:[candidate]};
    const report={contract:'cader-source-label-locations/1',method:'bounded-rapidocr-orthogonal/1',
        source_sha256:source,crop,quality_accepted:false,candidates:[],separated_ocr:extra};
    const result=parseSourceLabelLocations(report,source,crop);
    assert.equal(result.separated_ocr?.alternatives.length,1);
    assert.equal(result.candidates.length,0);
    for(const fault of [null,{...extra,removed_pixels:9000},{...extra,alternatives:[]},
        {...extra,alternatives:[{...candidate,bounds:[90,210,150,225]}]},
        {...extra,alternatives:[{...candidate,isolation_status:'clear'}]},
        {...extra,alternatives:[{...candidate,text_hypothesis:'bad\ntext'}]}]){
        assert.throws(()=>parseSourceLabelLocations({...report,separated_ocr:fault},source,crop),
            /SEPARATED_OCR/);
    }
});
