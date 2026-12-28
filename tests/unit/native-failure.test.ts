import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { appendFile, mkdir, mkdtemp, readFile, rm, writeFile } from 'node:fs/promises';
import { join, resolve } from 'node:path';
import { pathToFileURL } from 'node:url';
import test from 'node:test';

const { checkNativeFailure, checkNativeTruncation } = await import(pathToFileURL(resolve('packages/profile/dist/engineering.js')).href);

test('only source-bound failures can supply a redacted model or block summary',async()=>{
  const parent=resolve('.cader/tests');
  await mkdir(parent,{recursive:true});
  const dir=await mkdtemp(join(parent,'native-failure-'));
  const work=join(dir,'dwg-read'), probe=join(work,'model-only');
  await mkdir(probe,{recursive:true});
  async function save(folder:string,file:string,data:unknown) {
    const bytes=typeof data==='string'?data:JSON.stringify(data);
    await writeFile(join(folder,file),bytes);
    return createHash('sha256').update(bytes).digest('hex');
  }
  try {
    const source=await save(dir,'source.dwg','PRIVATE INPUT');
    for (const path of [probe,work]) await save(path,'source.dwg','PRIVATE INPUT');
    const failure={stage:'native-import',error:'DXFStructureError',retry:false};
    await save(dir,'failure.json',failure);
    await save(dir,'claim.json',{source,autocad:true});
    await save(work,'dispatch.json',{source,operation:'DXFOUT',target:'database.dxf'});
    await save(probe,'dispatch.json',{source,operation:'MODEL_OBSERVATIONS'});
    const truncated='AutoCAD Binary DXF\r\n\x1a\x00partial';
    const common={source_sha256:source,incomplete_dxf_sha256:await save(work,'database.dxf',truncated),
      write_authorized:false,complete_database:false,review_only:true,engineering_verified:false};
    const idx={...common,schema:'cader.model-observations.v1',scope:'model_space_main_entities_group_410',
      survey_sha256:await save(work,'native.txt','source.dwg\nACBD:INSERT\nF:INSERT\n7:LINE\nEND\n'),
      observations_sha256:await save(probe,'observations.txt',
        'source.dwg\nS:ACBD:INSERT\nS:ABCD:OTHER\nE:ABCD:OTHER:\nE:ACBD:INSERT:1,2,0\nEND\n'),
      selection_count:2,traversal_count:2,survey_core_entities:3,
      rows:[{type:'INSERT',handle:'ACBD',text:'PRIVATE ENTITY'},{type:'OTHER',handle:'ABCD'}]};
    const partial={...common,schema:'cader.native-failure-summary.v1',status:'partial_model',
      ok:false,retry:false,signoff_verified:false,plot_verified:false,model:{main_entities:2,survey_core:3},
      model_index_sha256:await save(probe,'index.json',idx),block_graph_sha256:null,blocks:null};
    const read=()=>checkNativeFailure(dir,source);
    const emit=(s:unknown)=>save(probe,'summary.json',s);
    await emit(partial);
    const basic=await read();
    assert.equal(basic.status,'partial_model');
    assert.deepEqual(basic.model,partial.model);
    assert.equal(basic.blocks,null);
    for (const bad of ['not a binary export',truncated+'\0\0EOF\0']) {
      const incomplete_dxf_sha256=await save(work,'database.dxf',bad);
      await emit({...partial,incomplete_dxf_sha256,
        model_index_sha256:await save(probe,'index.json',{...idx,incomplete_dxf_sha256})});
      await assert.rejects(read);
    }
    await save(work,'database.dxf',truncated);
    for (const change of [{rows:[{type:'INSERT',handle:'F'},idx.rows[1]]},{survey_core_entities:1}]) {
      await emit({...partial,model_index_sha256:await save(probe,'index.json',{...idx,...change})});
      await assert.rejects(read);
    }
    await save(probe,'index.json',idx);
    for (const mismatch of [{ok:true},{retry:true},{review_only:false},{write_authorized:true},{plot_verified:true},
      {complete_database:true},{engineering_verified:true},{signoff_verified:true},{note:'PRIVATE'},
      {source_sha256:'0'.repeat(64)},{model:{main_entities:3,survey_core:1}},{status:'partial_model_and_block_audit'}]) {
      await emit({...partial,...mismatch});
      await assert.rejects(read);
    }
    await emit(partial);
    await save(dir,'failure.json',{...failure,error:'OtherFailure'});
    await assert.rejects(read);
    await save(dir,'failure.json',failure);
    await save(probe,'index.json',{...idx,selection_count:3});
    await assert.rejects(read);
    await save(probe,'index.json',idx);
    const evidence:Record<string,string>={'index.json':partial.model_index_sha256};
    for (const file of ['focus.txt','blocks.txt','audit.txt','console.log','job.scr'])
      evidence[file]=await save(probe,file,'PRIVATE '+file);
    const graph={...common,schema:'cader.block-observations.v1',evidence,
      focus:{owner:'A',insert:'D',records:{A:false,B:false,'5':true,'6':true}},
      definitions:{A:{},B:{}},unreadable_by_definition:{A:1},
      references:[{scope:'M',owner:'5',handle:'ACBD',target:'B'},{scope:'I',owner:'B',handle:'E',target:'A'},
        {scope:'P',owner:'6',handle:'F',target:'A'},{scope:'I',owner:'A',handle:'C',target:'B'}]
        .map(r=>({...r,kind:'INSERT'})),
      reverse:{definitions:['A','B'],layout_instances:['ACBD','F']},
      audit:{errors:1,invalid_block_references:['D'],repaired:0,erased:0}};
    const blocks={definitions:2,unreadable_definitions:1,unreadable_slots:1,readable_edges:4,invalid_reference_ids:1,
      audit_errors:1,repaired:0,erased:0,reachable_model_roots:1,reachable_paper_roots:1,readable_parent_definitions:1};
    const audited={...partial,status:'partial_model_and_block_audit',blocks,
      block_graph_sha256:await save(probe,'block-observations.json',graph)};
    await emit(audited);
    const parsed=await read();
    assert.deepEqual(parsed.blocks,blocks);
    assert.doesNotMatch(JSON.stringify(parsed),/PRIVATE|[a-f0-9]{64}|ACBD|ABCD|handle|job.scr/);
    for (const mismatch of [{reachable_model_roots:2},{erased:1},{repaired:1},{unreadable_slots:2},{invalid_reference_ids:2}]) {
      await emit({...audited,blocks:{...blocks,...mismatch}});
      await assert.rejects(read);
    }
    for (const change of [{reverse:{...graph.reverse,layout_instances:['ACBD','ACBD']}},
      {focus:{...graph.focus,insert:'9'}},{unreadable_by_definition:{B:1}},
      {references:graph.references.map(r=>r.handle==='C'?{...r,target:'7'}:r)},
      {audit:{...graph.audit,invalid_block_references:['ACBD']}},{source_sha256:'0'.repeat(64)}]) {
      await emit({...audited,block_graph_sha256:await save(probe,'block-observations.json',{...graph,...change})});
      await assert.rejects(read);
    }
    await save(probe,'block-observations.json',graph);
    await emit(audited);
    for (const [base,file] of [[dir,'manifest.json'],[work,'receipt.json'],[probe,'block-observation-failure.json']] as const) {
      await save(base,file,{});
      await assert.rejects(read);
      await rm(join(base,file));
    }
    for (const [base,file] of [[work,'native.txt'],[work,'database.dxf'],[probe,'job.scr'],[probe,'observations.txt'],
      [probe,'source.dwg'],[probe,'block-observations.json']] as const) {
      const p=join(base,file);
      const saved=await readFile(p);
      await appendFile(p,' ');
      await assert.rejects(read);
      await writeFile(p,saved);
    }
    assert.deepEqual(await read(),parsed);
    await save(work,'model-observation-failure.json',{source,error:'ValueError',retry:false});
    await assert.rejects(read);
    const header='AutoCAD Binary DXF\r\n\x1a\x00\0\0SECTION\0\x02\0BLOCKS\0';
    const entitySection='\0\0ENDSEC\0\0\0SECTION\0\x02\0ENTITIES\0';
    const insert='\0\0INSERT\0\x05\0D\0\x4a\x01A\0\x64\0AcDbEntity\0\x08\0HIDDEN-LAYER\0\x64\0AcDbBlockReference\0';
    const diagnose=()=>checkNativeTruncation(dir,source);
    const rec={...common,schema:'cader.native-truncation.v1',survey_sha256:idx.survey_sha256,
      ok:false,retry:false,plot_verified:false,signoff_verified:false,reason:'insert_break_after_subclass',status:'located',
      location:{section:'ENTITIES',owner_kind:'model_space',entity:'INSERT',last_subclass:'AcDbBlockReference',
        missing_export_fields:['block_name','insertion_point'],visibility_verified:false,source_field_loss_verified:false,
        survey_scope:'all_layouts_core_types',survey_core:3,matched_before_break:0,
        interrupted_in_survey:false,survey_absent_from_prefix:3}};
    async function bindCut(data:string,change:object={}) {
      await save(work,'truncation.json',{...rec,location:{...rec.location,...change},
        incomplete_dxf_sha256:await save(work,'database.dxf',data)});
    }
    const prefix=header+entitySection+insert;
    await bindCut(prefix);
    const cut=await diagnose();
    assert.equal(cut.section,'ENTITIES');
    assert.equal(cut.write_authorized,false);
    assert.equal(cut.survey_core,3);
    assert.doesNotMatch(JSON.stringify(cut),/HIDDEN|model_space|survey_absent_from_prefix|[a-f0-9]{64}/);
    for (const change of [{section:'BLOCKS'},{owner_kind:'block_definition'},{source_field_loss_verified:true},
      {interrupted_in_survey:true,survey_absent_from_prefix:2},{survey_core:4,survey_absent_from_prefix:4},
      {missing_export_fields:[]},{matched_before_break:1},{edits:[]}]) {
      await bindCut(prefix,change);
      await assert.rejects(diagnose);
    }
    for (const bytes of [header+insert,prefix+'\0\0EOF\0',prefix.replace('INSERT','SUBENT'),
      header+entitySection+'\0\0ENDSEC\0\0\0EOF\0'+insert,header+entitySection+'\0\0ENDSEC\0'+insert,
      header+entitySection+'\0\0SECTION\0\x02\0OBJECTS\0'+insert,header+entitySection.slice(9)+insert,
      prefix.replace('\x4a\x01A','\x4a\x010'),prefix.replace('\x4a\x01A','\x4a\x01D'),
      prefix.replace('AcDbBlockReference','AcDbUnknown'),prefix.replace('D\0\x4a','F\0\x4a')]) {
      await bindCut(bytes);
      await assert.rejects(diagnose);
    }
    await bindCut(header+insert,{section:'BLOCKS',owner_kind:'block_definition'});
    assert.equal((await diagnose()).section,'BLOCKS');
    await appendFile(join(work,'database.dxf'),' ');
    await assert.rejects(diagnose);
  } finally {await rm(dir,{recursive:true,force:true});}
});

test('rebuild the optional unreadable count only from two bound no-fix scans',async()=>{
  const parent=resolve('.cader/tests');
  await mkdir(parent,{recursive:true});
  const root=await mkdtemp(join(parent,'native-audited-'));
  const work=join(root,'dwg-read'),one=join(work,'model-only'),two=join(work,'identity-check');
  async function save(folder:string,file:string,data:unknown) {
    const bytes=Buffer.isBuffer(data)?data:Buffer.from(typeof data==='string'?data:JSON.stringify(data));
    await writeFile(join(folder,file),bytes);
    return createHash('sha256').update(bytes).digest('hex');
  }
  const failed={ok:false,retry:false,write_authorized:false,complete_database:false,review_only:true,engineering_verified:false};
  const proof={plot_verified:false,signoff_verified:false};
  const lines=(...rows:string[])=>['source.dwg',...rows,'END',''].join('\r\n');
  try {
    for (const folder of [one,two]) await mkdir(folder,{recursive:true});
    const source=await save(root,'source.dwg','PRIVATE');
    for (const folder of [work,one,two]) await save(folder,'source.dwg','PRIVATE');
    await save(root,'claim.json',{source,autocad:true});
    await save(root,'failure.json',{stage:'native-import',error:'DXFStructureError',retry:false});
    await save(work,'dispatch.json',{source,operation:'DXFOUT',target:'database.dxf'});
    await save(work,'model-observation-failure.json',{source,error:'ValueError',retry:false});
    await save(one,'dispatch.json',{source,operation:'MODEL_OBSERVATIONS'});
    const binary='AutoCAD Binary DXF\r\n\x1a\x00\0\0SECTION\0\x02\0BLOCKS\0\0\0ENDSEC\0\0\0SECTION\0\x02\0ENTITIES\0'+
      '\0\0INSERT\0\x05\0D1\0\x4a\x01A\0\x64\0AcDbEntity\0\x08\0PRIVATE\0\x64\0AcDbBlockReference\0';
    const cut=await save(work,'truncation.json',{...failed,...proof,schema:'cader.native-truncation.v1',
      source_sha256:source,survey_sha256:await save(work,'native.txt',lines('AB:LINE')),
      incomplete_dxf_sha256:await save(work,'database.dxf',binary),reason:'insert_break_after_subclass',status:'located',
      location:{section:'ENTITIES',owner_kind:'model_space',entity:'INSERT',last_subclass:'AcDbBlockReference',
        missing_export_fields:['block_name','insertion_point'],visibility_verified:false,source_field_loss_verified:false,
        survey_scope:'all_layouts_core_types',survey_core:1,matched_before_break:0,
        interrupted_in_survey:false,survey_absent_from_prefix:1}});
    const base={...failed,source_sha256:source,truncation_sha256:cut};
    type Change={identity?:string;log?:string;modes?:string;slots?:string;targets?:string;matches?:string;report?:object};
    const tokens=lines('BOUND','S:1:0:0','S:2:1:1','E:0:1:1','E:2:0:0');
    const log='_.AUDIT _No AcDbBlockReference(D1) BTR Id invalid\nAcDbBlockReference(C2) BTR Id invalid\n'+
      '共发现 2 个错误，已修复 0 个\n已删除 0 个对象\n_.QUIT';
    const modes='source.dwg:0:4\r\nsource.dwg:0:4\r\nEND\r\n';
    const slots=lines('S:BEGIN:3','S:0:OK','S:1:ENTGET_NIL','S:2:ENTGET_NIL','S:END:3',
      'E:BEGIN','E:0:ENTGET_NIL','E:1:SUBENTITY','E:2:ENTGET_NIL','E:3:OK','E:END:4');
    async function scan(folder:string,c:Change) {
      const core={
        'job.scr':await save(folder,'job.scr','PRIVATE SCRIPT '+(folder===one?'first':'second')),
        'console.log':await save(folder,'console.log',Buffer.from(c.log??log,'utf16le')),
        'slots.txt':await save(folder,'slots.txt',c.slots??slots),
        'observations.txt':await save(folder,'observations.txt',lines('S:AB:LINE','U:S:1:ENTGET_NIL','U:S:2:ENTGET_NIL',
          'U:E:0:ENTGET_NIL','U:E:2:ENTGET_NIL','E:AB:LINE:')),
      };
      const selection={visited:3,readable:1,unreadable:2,failures:{ENTGET_NIL:2},excluded:{}};
      const evidence={...core,'entity-slots.json':await save(folder,'entity-slots.json',{
        ...base,schema:'cader.native-entity-slots.v1',ordinal_base:0,status:'unreadable',evidence:core,
        counts:{selection,traversal:{...selection,visited:4,excluded:{SUBENTITY:1}}},
      }),'identity.txt':await save(folder,'identity.txt',c.identity??tokens),
        'identity-target.txt':await save(folder,'identity-target.txt','D1\n'),
        'identity-audit.txt':await save(folder,'identity-audit.txt',c.modes??modes)};
      return save(folder,'entity-identity.json',{...base,...proof,schema:'cader.native-entity-identity.v1',
        scope:'same_process_entget_nil_only',evidence,
        identity:{selection_nil:2,traversal_nil:2,paired:2,one_to_one:true,handle_resolved:true,
          tail_in_both:true,tail_first_in_traversal:true,prefix_agrees:true,tail_position_verified:true},
        audit:{status:'confirmed',errors:2,repaired:0,erased:0,invalid_reference_ids:2,tail_confirmed:true}});
    }
    const initial_identity_sha256=await scan(one,{});
    async function issue(c:Change) {
      const targets_sha256=await save(two,'targets.txt',c.targets??'C2\nD1\n');
      const dispatch_sha256=await save(two,'dispatch.json',{source,operation:'VERIFY_UNREADABLE_REFERENCES',
        initial_identity_sha256,truncation_sha256:cut,targets_sha256,retry:false});
      await save(two,'verification.json',{...base,...proof,schema:'cader.native-unreadable-references.v1',
        scope:'audited_invalid_references_in_independent_scan',initial_identity_sha256,targets_sha256,dispatch_sha256,
        independent_identity_sha256:await scan(two,c),matches_sha256:await save(two,'matches.txt',c.matches??lines('0:0','1:1')),
        matched_identifiers:2,same_audit_ids:true,same_slot_pairs:true,tail_position_verified:true,...c.report});
    }
    const read=()=>checkNativeTruncation(root,source);
    await issue({});
    const good=await read();
    assert.equal(good.audited_references,2);
    assert.doesNotMatch(JSON.stringify(good),/PRIVATE|C2|D1|[a-f0-9]{64}/);
    const {audited_references,...original}=good;
    assert.equal(audited_references,2);
    for (const c of [
      {targets:'D1\nC2\n'},{targets:'D1\nD1\n'},{matches:lines('0:0','1:0')},{matches:lines('0:1','1:0')},
      {identity:tokens.replace('E:0:1:1','E:0:0:0')},{identity:tokens.replace('E:2:0:0','E:3:0:0')},
      {slots:slots.replace('E:1:SUBENTITY','E:0:SUBENTITY')},{modes:modes.replace(':0:4',':1:4')},
      {log:log.replace('_No','_Yes')},{log:log.replace('C2','AB')},{log:log.replace('修复 0','修复 1')},
      {report:{matched_identifiers:3}},{report:{write_authorized:true}},{report:{handle:'PRIVATE'}},
    ]) {
      await issue(c);
      assert.deepEqual(await read(),original);
    }
    await issue({});
    for (const [folder,file] of [[work,'identity-check-failure.json'],[one,'index.json'],[two,'summary.json']] as const) {
      await save(folder,file,{});
      assert.deepEqual(await read(),original);
      await rm(join(folder,file));
    }
    assert.deepEqual(await read(),good);
    await appendFile(join(one,'identity.txt'),' ');
    assert.deepEqual(await read(),original);
  } finally {await rm(root,{recursive:true,force:true});}
});
