import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {lstatSync,mkdtempDisposableSync,realpathSync} from 'node:fs';
import {mkdir,readFile,writeFile} from 'node:fs/promises';
import {createRequire} from 'node:module';
import {tmpdir} from 'node:os';
import {dirname,join,resolve} from 'node:path';
import test,{type TestContext} from 'node:test';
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

async function input(ctx:TestContext){
  const temp=mkdtempDisposableSync(join(realpathSync.native(tmpdir()),'text-agent-'));
  const workspace=temp.path;
  const owner=lstatSync(workspace,{bigint:true});
  // Allocate only for selected tests. Register cleanup before image setup can fail.
  ctx.after(()=>{
    const current=lstatSync(workspace,{bigint:true});
    assert.ok(current.isDirectory()&&current.dev===owner.dev&&current.ino===owner.ino);
    assert.equal(realpathSync.native(workspace),workspace);
    temp.remove();
  });
  const image=join(workspace,'source.png');
  await sharp({create:{width:128,height:80,channels:3,background:'#fff'}}).png().toFile(image);
  return {workspace,image,authorizeWrite:true,localOnly:true,smallTextTrial:true};
}

// Exercise actual receipt verification on a synthetic private batch. No COM or model.
const batch:Batch=async(batchRoot,dir,source)=>{
  assert.equal(batchRoot,root);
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

async function observation(dir:string,source:string,added:number,counts:Record<string,unknown>={},notesHash?:string){
  const folder=join(dir,'text-trial');
  await mkdir(folder,{recursive:true});
  const review=Buffer.from(JSON.stringify({
    source:{sha256:source,id:'B'+source.slice(0,12)},delivery:false,review_only:true,
    limit:1440,orthogonal:1,oblique_rows:[],...counts,
  }));
  await writeFile(join(folder,'review-only.json'),review);
  await writeFile(join(folder,'verification.json'),JSON.stringify({
    printed:false,delivery:false,content_review_required:true,
    checks:{added,safe:true,issues:[]},review_only_sha256:hash(review),inclined_notes_sha256:notesHash,
  }));
}

for(const fault of ['none','mixed','extra','bad-index','stale-window','missing','unbound','writable',
  'counted','overflow','numeric','truncated','changed-source','changed-budget','changed-space','word']){
  test('private inclined layout cannot expand the Agent trial: '+fault,async ctx=>{
    const valid=fault==='none'||fault==='mixed';
    const report=await runVectorRedraw(root,await input(ctx),undefined,batch,async({dir,source})=>{
      await candidate(dir);
      const text=(fault==='numeric'?'1.2':'1.注')+'编号X1的本地核对说明fixture-private';
      const row={
        review_only:true,kind:'paragraph',frame:[0,0,100,55],box:[5,4,84,21],
        interval:[3,5,87,20],grayscale:[text,.98],binary:['编号X2',.91],
      };
      const slots=fault==='overflow'?13:2;
      const check={index:fault==='bad-index'?1:0,spaces_after_marker:slots,content_disagreement:true,
        identifier_disagreement:true,review_only:fault!=='writable',...(fault==='word'?{text}:{})};
      const link=[0,row.kind,row.frame,row.interval,row.box,text,row.binary[0],slots,true,true];
      const signature=hash(Buffer.from(JSON.stringify([source,1440,[link]])));
      const notes={schema:'cader.inclined-notes.v1',delivery:false,review_only:true,
        additional_attempts:fault==='counted'?1:0,bindings_sha256:signature,checks:[check]};
      if(fault==='stale-window')row.interval[0]=4;
      if(fault==='changed-space')check.spaces_after_marker=3;
      await observation(dir,source,1,{
        oblique_rows:fault==='truncated'?[]:fault==='extra'?[row,row]:
          fault==='mixed'?[row,{review_only:true,kind:'steep_local'}]:[row],
        code_rows:[],repeat_rows:[],spaced_rows:[],review_attempts:fault==='changed-budget'?1439:1440,
        inclined_notes:fault==='missing'?undefined:notes,
      },fault==='unbound'?undefined:fault==='changed-source'?hash(copy):signature);
      return JSON.stringify(ready);
    });
    assert.equal(report.ok,true);
    assert.equal(report.text_trial?.status,valid?'ready':'held');
    assert.equal(report.text_trial?.review_only?.oblique,valid?(fault==='mixed'?2:1):undefined);
    assert.equal(report.text_trial?.review_only?.review_attempts,valid?1440:undefined);
    assert.equal(report.text_trial?.added,valid?1:0);
    for(const key of ['fixture-private','spaces_after_marker','bindings_sha256','编号X2'])
      assert.ok(!JSON.stringify(report).includes(key));
  });
}

for(const fault of ['none','empty','missing-pin','wrong-pin','changed-binding','stale-peer','renumbered',
    'self-peer','bar-at-one','unknown','marker','absent','strip','downgrade','overlap','writable',
    'expanded','dropped','changed-score','prior-space','weak-reference','binary-denial']){
  test('private geometry pin and source binding: '+fault,async ctx=>{
    const valid=fault==='none'||fault==='empty';
    const added=fault==='empty'?0:1;
    const report=await runVectorRedraw(root,await input(ctx),undefined,batch,async({dir,source})=>{
      if(added)await candidate(dir);
      const title='𠀀要：<导线安装>>另见<<QF-01>>。';
      const label=(fault==='renumbered'?'2':'川')+'电压测量表';
      const peer=fault==='stale-peer'?'其他参考行':'电压测量表';
      const rows=[title,label,peer].map((text,i)=>{
        const bounds=[0,30*i,84,30*i+16];
        const other=i===0?title.replace('<导','《导'):fault==='binary-denial'?label:peer;
        const q=i===1?.83:i===2&&fault==='weak-reference'?.8:.99;
        return {kind:i===0?'paragraph':'callout',review_only:true,
          frame:[0,0,200,100],interval:bounds,box:i===2&&fault==='overlap'?[1,30,84,46]:bounds,
          grayscale:[text,q],binary:[other,.81]};
      });
      const geometry=[
        {reason:'double_chevron',at:fault==='marker'?4:3,reference:12},
        {reason:fault==='unknown'?'delete':'left_bar',at:fault==='bar-at-one'?1:0,
          reference:fault==='self-peer'?1:2,...(fault==='expanded'?{text:peer}:{})},
      ];
      const legacy=fault==='downgrade';
      const schema=legacy?'cader.inclined-notes.v1':'cader.inclined-notes.v2';
      const checks=rows.map((_,i)=>({
        index:i,review_only:fault!=='writable',content_disagreement:i===1,identifier_disagreement:false,
        spaces_after_marker:fault==='prior-space'&&i===0?2:null,
        geometry:legacy||fault==='absent'?undefined:geometry[i],
      }));
      const links=rows.map((row,i)=>{
        const g=checks[i]!.geometry;
        return [i,row.kind,row.frame,row.interval,row.box,row.grayscale[0],row.binary[0],
          checks[i]!.spaces_after_marker,i===1,false,...(legacy?[]:[g?[g.reason,g.at,g.reference]:null])];
      });
      const signature=hash(Buffer.from(JSON.stringify([...(legacy?[]:[schema]),source,1440,links])));
      const notes={schema,review_only:true,delivery:false,additional_attempts:0,checks,
        bindings_sha256:signature};
      if(fault==='dropped')delete checks[1]!.geometry;
      const folder=join(dir,'text-trial');
      await observation(dir,source,added,{oblique_rows:rows,code_rows:[],repeat_rows:[],spaced_rows:[],
        review_attempts:1440,inclined_notes:fault==='strip'?undefined:notes},
        fault==='strip'?undefined:fault==='changed-binding'?hash(copy):signature);
      const bytes=await readFile(join(folder,'review-only.json'));
      if(fault==='changed-score'){
        rows[0]!.grayscale[1]=.93;
        await observation(dir,source,added,{oblique_rows:rows,code_rows:[],repeat_rows:[],spaced_rows:[],
          review_attempts:1440,inclined_notes:notes},signature);
      }
      return JSON.stringify({
        ...(added?ready:{status:'empty',safe:true,added:0,delivery:false}),
        note_v2_sha256:fault==='missing-pin'?undefined:fault==='wrong-pin'?hash(copy):hash(bytes),
      });
    });
    assert.equal(report.text_trial?.status,valid?(added?'ready':'empty'):'held');
    assert.equal(report.text_trial?.added,valid?added:0);
    assert.equal(report.quality_accepted,false);
    assert.equal(report.artifact,join(report.runDirectory,'native/result.dwg'));
    const receipt=await readFile(join(report.runDirectory,'text-trial-receipt.json'),'utf8');
    for(const value of [JSON.stringify(report),receipt]){
      assert.doesNotMatch(value,/note_v2_sha256|inclined_notes|left_bar|geometry|电压测量表|导线安装/);
    }
  });
}

for(const fault of ['none','same','second','wrong-at','overlap','same-frame','bad-box','angle','weak','symbol',
    'number','protected','self','different-peer','wrong-bar','legacy','write','extra','drop','no-pin']){
  test('indexed three-region comparison: '+fault,async ctx=>{
    const valid=fault==='none';
    const report=await runVectorRedraw(root,await input(ctx),undefined,batch,async({dir,source})=>{
      await candidate(dir);
      const target=fault==='number'?'电压测两表':fault==='symbol'?'电压测\u4dc0表':fault==='same'?'电压测量表':
        fault==='second'?'电流测童表':'电压测童表';
      const peer='电压测量表';
      const rows=[target,peer,'川'+peer,peer].map((text,i)=>{
        const region=[0,30*i,84,30*i+16];
        return {kind:'callout',review_only:true,frame:[0,0,200,150],
          deskew:i===0&&fault==='angle'?4:1,interval:i===0&&fault==='same-frame'?[0,30,84,46]:region,
          box:i===0&&fault==='overlap'?[0,30,84,46]:i===0&&fault==='bad-box'?[0,0,0,16]:region,
          grayscale:[text,i===2?.82:i===1&&fault==='weak'?.9499:.98],binary:[peer,.85]};
      });
      const legacy=fault==='legacy';
      const schema=legacy?'cader.inclined-notes.v1':'cader.inclined-notes.v2';
      const checks=rows.map((_,i)=>({
        index:i,review_only:fault!=='write',content_disagreement:i===0||i===2,
        identifier_disagreement:i===0&&fault==='protected',spaces_after_marker:null,
        geometry:!legacy&&i===2?{reason:'left_bar',at:0,reference:1}:undefined,
        triplet:i===0?{at:fault==='wrong-at'?2:3,literal:fault==='self'?0:fault==='different-peer'?3:1,
          bar:fault==='wrong-bar'?3:2,...(fault==='extra'?{text:peer}:{})}:undefined,
      }));
      const links=rows.map((row,i)=>{
        const {geometry:g,triplet:t,identifier_disagreement,content_disagreement}=checks[i]!;
        return [i,row.kind,row.frame,row.interval,row.box,row.grayscale[0],row.binary[0],null,
          content_disagreement,identifier_disagreement,...(legacy?[]:[g?[g.reason,g.at,g.reference]:null]),
          ...(t&&!legacy?[[t.at,t.literal,t.bar]]:[])];
      });
      const signature=hash(Buffer.from(JSON.stringify([...(legacy?[]:[schema]),source,1440,links])));
      if(fault==='drop')delete checks[0]!.triplet;
      const notes={schema,review_only:true,delivery:false,additional_attempts:0,checks,bindings_sha256:signature};
      await observation(dir,source,1,{oblique_rows:rows,code_rows:[],repeat_rows:[],spaced_rows:[],
        review_attempts:1440,inclined_notes:notes},signature);
      const pin=hash(await readFile(join(dir,'text-trial/review-only.json')));
      return JSON.stringify({...ready,note_v2_sha256:legacy||fault==='no-pin'?undefined:pin});
    });
    assert.equal(report.text_trial?.status,valid?'ready':'held');
    assert.equal(report.text_trial?.added,valid?1:0);
    assert.equal(report.quality_accepted,false);
    assert.equal(report.artifact,join(report.runDirectory,'native/result.dwg'));
    const receipt=await readFile(join(report.runDirectory,'text-trial-receipt.json'),'utf8');
    assert.doesNotMatch(receipt+JSON.stringify(report),/triplet|literal|电压测|inclined_notes|note_v2_sha256/);
  });
}

for(const fault of ['none','empty','no-pin','old-pin','v1','self','half','third','reversed-at',
    'unknown','copy-text','writable','identifier','ordinary-colon','unbalanced','binary','no-ending',
    'weak','weak-other','callout','overlap','frame','angle','height','short','unaligned','excess',
    'prior-spacing','deleted','protected-change','unbound','unexpected-cost','total-area']){
  test('paired dash-dot hints remain private: '+fault,async ctx=>{
    const valid=fault==='none'||fault==='empty';
    const added=fault==='empty'?0:1;
    const report=await runVectorRedraw(root,await input(ctx),undefined,batch,async({dir,source})=>{
      if(added)await candidate(dir);
      const legacy=fault==='v1';
      const schema=legacy?'cader.inclined-notes.v1':'cader.inclined-notes.v2';
      const title='𠀁请核对设备编号QF-05及线路。：';
      const first=fault==='ordinary-colon'?title.replace('。',''):
        fault==='identifier'?title.replace('线路。：','线路21.：'):
        fault==='unbalanced'?'('+title:fault==='no-ending'?title.slice(0,-1):title;
      const texts=[first,'请检查保护回路及接线端子。:'];
      if(fault==='third')texts.push('请复核所有接触器的编号。:');
      if(fault==='total-area')texts.push(first,texts[1]!);
      const rows=texts.map((text,i)=>{
        const top=18+70*i;
        const right=i===0&&fault==='unaligned'?154:192;
        const height=i===0&&fault==='height'?20:16;
        const bounds=[i===0&&fault==='short'?164:8,top,right,top+height];
        const other=fault==='binary'&&i===0?title.slice(0,-1):text.replace('05','03');
        return {kind:i===0&&fault==='callout'?'callout':'paragraph',review_only:true,
          frame:fault==='total-area'?(i<2?[0,0,1024,1024]:[1024,0,2048,1024]):
            [0,i===0&&fault==='frame'?1:0,fault==='excess'?11000:200,210],
          interval:bounds,box:i===0&&fault==='overlap'?[20,80,140,100]:bounds,
          deskew:i===0&&fault==='angle'?1:2,
          grayscale:[text,i===0&&fault==='weak'?.87:.95],binary:[other,i===0&&fault==='weak-other'?.71:.88]};
      });
      const checks=texts.map((text,i)=>({
        index:i,review_only:fault!=='writable',content_disagreement:i===0,identifier_disagreement:i===0,
        spaces_after_marker:fault==='prior-spacing'&&i===0?1:null,
        geometry:i>=2||i===1&&fault==='half'?undefined:{
          reason:fault==='unknown'?'drop':'dash_dot',reference:fault==='self'?i:1-i,
          at:Array.from(text).length-(i===0&&fault==='reversed-at'?2:1),
          ...(fault==='copy-text'?{text}:{}),
        },
      }));
      const links=rows.map((row,i)=>{
        const {geometry:g,spaces_after_marker:s,content_disagreement:c,identifier_disagreement:id}=checks[i]!;
        return [i,row.kind,row.frame,row.interval,row.box,row.grayscale[0],row.binary[0],s,c,id,
          ...(legacy?[]:[g?[g.reason,g.at,g.reference]:null])];
      });
      const signature=hash(Buffer.from(JSON.stringify([...(legacy?[]:[schema]),source,1440,links])));
      const notes={schema,review_only:true,delivery:false,additional_attempts:fault==='unexpected-cost'?1:0,
        checks,bindings_sha256:signature};
      if(fault==='deleted')delete checks[0]!.geometry;
      if(fault==='protected-change')rows[0]!.grayscale[0]=title.replace('05','03');
      await observation(dir,source,added,{oblique_rows:rows,code_rows:[],repeat_rows:[],spaced_rows:[],
        review_attempts:1440,inclined_notes:notes},fault==='unbound'?undefined:signature);
      const pin=hash(await readFile(join(dir,'text-trial/review-only.json')));
      return JSON.stringify({
        ...(added?ready:{status:'empty',safe:true,added:0,delivery:false}),
        note_v2_sha256:legacy||fault==='no-pin'?undefined:fault==='old-pin'?hash(copy):pin,
      });
    });
    assert.equal(report.text_trial?.status,valid?(added?'ready':'empty'):'held');
    assert.equal(report.text_trial?.added,valid?added:0);
    assert.equal(report.artifact,join(report.runDirectory,'native/result.dwg'));
    assert.equal(report.quality_accepted,false);
    const receipt=await readFile(join(report.runDirectory,'text-trial-receipt.json'),'utf8');
    assert.doesNotMatch(receipt+JSON.stringify(report),/dash_dot|QF-05|核对设备|inclined_notes|note_v2_sha256/);
  });
}

for(const fault of ['none','empty','slash','punctuation','same-body','both','v1','no-pin','unbound','old-link',
    'drop','offset','choice','promote','attempt','text','self','reverse','same','peer-bad','missing',
    'peer-score','score','binary-score','digit','symbol','foreign','funds','other-number','weak-peer',
    'id','content','zero','moving','class','width','height','angle','frame','overlap','donors','reader',
    'blank','binary','other','column','duplicate','bounds','prior','observer','observed-id','no-height',
    'unrelated','heavy','many','total','pair-hash','target-id','alias']){
  test('slanted line position preserves prefix and both witnesses: '+fault,async ctx=>{
    const valid=['none','empty','slash','punctuation','same-body','both'].includes(fault);
    const added=fault==='empty'?0:1;
    const report=await runVectorRedraw(root,await input(ctx),undefined,batch,async({dir,source})=>{
      if(added)await candidate(dir);
      const legacy=fault==='v1';
      const schema=legacy?'cader.inclined-notes.v1':'cader.inclined-notes.v2';
      const word=fault==='funds'?'断路器壹线':'断路器接线';
      const prefix=fault==='slash'?'\\':fault==='punctuation'?'，':fault==='same-body'?'/':
        fault==='symbol'?'+':fault==='foreign'?'•':fault==='other-number'?'５':fault==='blank'?'':'1';
      const targets=fault==='many'?9:fault==='both'?2:fault==='total'?7:1;
      const observers=fault==='heavy'?13:fault==='total'?10:2;
      const rows=Array.from({length:targets+observers},(_,i)=>{
        const target=i<targets,y=40*i;
        const rect=[0,y,!i&&fault==='width'?31:94,y+(!i&&fault==='height'?8:16)];
        const text=target?(i?'2':prefix)+word:
          i===targets&&fault==='peer-bad'?'断路器连线':word;
        const other=target?fault==='binary'?text:
          ['reader','punctuation'].includes(fault)?'断路器连线':word:
          fault==='weak-peer'?'7'+word:word;
        return {kind:!i&&fault==='class'?'paragraph':'callout',review_only:true,frame:[0,0,128,800],
          deskew:!i&&fault==='angle'?4:!i&&fault==='no-height'?undefined:1.5,
          box:fault==='donors'&&i===2?[0,40,94,56]:!i&&fault==='overlap'?[0,40,94,56]:rect,
          interval:!i&&fault==='frame'?[0,40,94,56]:rect,
          grayscale:[text,target?fault==='score'?.79:.86:fault==='peer-score'?.94:.98],
          binary:[other,fault==='binary-score'?.59:.75]};
      });
      const checks=rows.map((row,i)=>{
        const target=i<targets;
        const digit=target&&/^[0-9]/u.test(String(row.grayscale[0]));
        const id=digit||fault==='weak-peer'&&!target;
        const content=id||target&&row.binary[0]!==word;
        const hint=target?{at:fault==='offset'?1:fault==='zero'?false:0,
          first:fault==='self'?0:fault==='reverse'?targets+1:fault==='column'?true:targets,
          second:fault==='reverse'||fault==='same'?targets:fault==='bounds'?160:fault==='missing'?undefined:
            fault==='unrelated'?99:targets+1,protected:fault==='id'?!digit:fault==='alias'?1:digit,
          ...(fault==='choice'?{value:word}:fault==='text'?{text:word}:{})}:undefined;
        return {index:i,review_only:true,
          spaces_after_marker:fault==='prior'&&target||fault==='observer'&&!target?1:null,
          content_disagreement:fault==='content'?false:content,
          identifier_disagreement:fault==='target-id'?false:fault==='observed-id'&&!target?true:id,
          leader_review:hint};
      });
      const links=rows.map((row,i)=>{
        const {leader_review:h,spaces_after_marker:s,content_disagreement:c,identifier_disagreement:id}=checks[i]!;
        const position=h?['leader_review',h.at,h.first,h.second,fault==='pair-hash'?!h.protected:h.protected]:[];
        return [i,row.kind,row.frame,row.interval,row.box,row.grayscale[0],row.binary[0],s,c,id,
          ...(legacy?[]:[null]),...(h&&fault!=='old-link'?[position]:[])];
      });
      const signature=hash(Buffer.from(JSON.stringify([...(legacy?[]:[schema]),source,1440,links])));
      if(fault==='drop')delete checks[0]!.leader_review;
      if(fault==='duplicate')checks[1]!.leader_review=checks[0]!.leader_review;
      if(fault==='moving')rows[0]!.box=[0,0,104,16];
      if(fault==='other')rows[0]!.grayscale[0]='2'+word;
      if(fault==='digit')rows[0]!.grayscale[0]=word;
      const notes={schema,review_only:true,delivery:fault==='promote',additional_attempts:0,
        checks,bindings_sha256:signature};
      await observation(dir,source,added,{oblique_rows:rows,code_rows:[],repeat_rows:[],spaced_rows:[],
        review_attempts:fault==='attempt'?1441:1440,inclined_notes:notes},fault==='unbound'?undefined:signature);
      const pin=hash(await readFile(join(dir,'text-trial/review-only.json')));
      return JSON.stringify({
        ...(added?ready:{status:'empty',safe:true,added:0,delivery:false}),
        note_v2_sha256:legacy||fault==='no-pin'?undefined:pin,
      });
    });
    assert.equal(report.text_trial?.status,valid?(added?'ready':'empty'):'held');
    assert.equal(report.text_trial?.added,valid?added:0);
    assert.equal(report.artifact,join(report.runDirectory,'native/result.dwg'));
    assert.equal(report.quality_accepted,false);
    const receipt=await readFile(join(report.runDirectory,'text-trial-receipt.json'),'utf8');
    assert.doesNotMatch(receipt+JSON.stringify(report),/leader_review|断路器接线|inclined_notes|note_v2_sha256/);
  });
}

for(const fault of ['none','empty','reverse','v1','no-pin','unbound','same','letters','digits',
    'unsupported','prior','self','third','blank','drop-both','drop-one','offset','old-link','text',
    'choice','width','height','angle','overlap','frame','weak','weak-binary','context','ambiguous',
    'third-choice','agreement','attempt','no-conflict','changed','fee','other','different','deskew',
    'wrong-flags','insufficient','other-code']){
  test('protected identifiers have only reciprocal positions: '+fault,async ctx=>{
    const valid=['none','empty','reverse'].includes(fault);
    const added=fault==='empty'?0:1;
    const report=await runVectorRedraw(root,await input(ctx),undefined,batch,async({dir,source})=>{
      if(added)await candidate(dir);
      const legacy=fault==='v1';
      const schema=legacy?'cader.inclined-notes.v1':'cader.inclined-notes.v2';
      const original='核对电气设备65Q62及开关55Q12与母线65';
      const word=fault==='unsupported'?original.replace('65Q','65B'):fault==='insufficient'?
        original.replace('65Q62','6Q').replace('线65','线AB'):original;
      const at=word.indexOf('55Q')+2;
      const digit=word.replace('55Q','556');
      const first=fault==='same'?digit:fault==='digits'?word.replace('55Q','551'):word;
      const last=fault==='letters'?digit.replace('556','55K'):
        fault==='different'?digit.replace('母','总'):digit;
      const titles=[first,last,...(fault==='third'?[last]:[])];
      const rows=titles.map((title,i)=>{
        const y=i*30;
        const rect=[0,y,240+(!i&&fault==='width'?40:0),y+16+(!i&&fault==='height'?5:0)];
        const conflict=fault==='agreement'?first:fault==='ambiguous'?digit+'55Q12':
          fault==='context'?digit.replace('556','456'):fault==='third-choice'?digit.replace('556','55S'):digit;
        return {kind:'paragraph',review_only:true,frame:[0,0,512,90],
          deskew:!i&&fault==='angle'?4:fault==='deskew'?undefined:1,
          box:!i&&fault==='overlap'?[0,30,240,46]:rect,
          interval:!i&&fault==='frame'?[0,30,240,46]:rect,
          grayscale:[fault==='other-code'?title+'55Q12':title,!i&&fault==='weak'?.89:.95],
          binary:[i||fault==='reverse'?(fault==='reverse'?word:digit):conflict,!i&&fault==='weak-binary'?.79:.90]};
      });
      const checks=rows.map((row,i)=>({
        index:i,review_only:true,content_disagreement:fault==='wrong-flags'||row.grayscale[0]!==row.binary[0],
        identifier_disagreement:fault==='wrong-flags'?i===1:fault!=='no-conflict'&&row.grayscale[0]!==row.binary[0],
        spaces_after_marker:fault==='prior'&&i===1?2:null,
        identifier_review:i>1||fault==='blank'&&!i?undefined:{
          peer:!i&&fault==='self'?0:1-i,at:!i&&fault==='offset'?at+1:at,
          ...(fault==='text'?{text:word}:fault==='choice'?{preferred:0}:{})},
      }));
      const links=rows.map((row,i)=>{
        const {identifier_review:p,spaces_after_marker:s,content_disagreement:c,identifier_disagreement:id}=checks[i]!;
        return [i,row.kind,row.frame,row.interval,row.box,row.grayscale[0],row.binary[0],s,c,id,
          ...(legacy?[]:[null]),...(p&&fault!=='old-link'?[['identifier_review',p.at,p.peer]]:[])];
      });
      const signature=hash(Buffer.from(JSON.stringify([...(legacy?[]:[schema]),source,1440,links])));
      if(fault==='drop-both'||fault==='drop-one')delete checks[0]!.identifier_review;
      if(fault==='drop-both')delete checks[1]!.identifier_review;
      if(fault==='changed')rows[1]!.grayscale[0]=word;
      if(fault==='other')rows[0]!.binary[0]=digit+'0';
      const notes={schema,review_only:true,delivery:false,additional_attempts:fault==='fee'?1:0,
        checks,bindings_sha256:signature};
      await observation(dir,source,added,{oblique_rows:rows,code_rows:[],repeat_rows:[],spaced_rows:[],
        review_attempts:fault==='attempt'?1441:1440,inclined_notes:notes},fault==='unbound'?undefined:signature);
      const pin=hash(await readFile(join(dir,'text-trial/review-only.json')));
      return JSON.stringify({
        ...(added?ready:{status:'empty',safe:true,added:0,delivery:false}),
        note_v2_sha256:legacy||fault==='no-pin'?undefined:pin,
      });
    });
    assert.equal(report.text_trial?.status,valid?(added?'ready':'empty'):'held');
    assert.equal(report.text_trial?.added,valid?added:0);
    assert.equal(report.artifact,join(report.runDirectory,'native/result.dwg'));
    assert.equal(report.quality_accepted,false);
    const receipt=await readFile(join(report.runDirectory,'text-trial-receipt.json'),'utf8');
    assert.doesNotMatch(receipt+JSON.stringify(report),/identifier_review|55Q12|核对电气|inclined_notes|note_v2_sha256/);
  });
}

for(const fault of ['none','empty','double','missing-pin','v1','same','unchallenged','wrong-pos',
    'self','third','twice','overlap','frame','angle','pitch','height','neighbor','competing',
    'weak','weak-other','no-conflict','id','numeric','finance','binary-number','code','prior',
    'punctuation','added-words','unbound','drop','cost','changed']){
  test('read-only local Han glyph comparison: '+fault,async ctx=>{
    const valid=fault==='none'||fault==='empty'||fault==='double';
    const added=fault==='empty'?0:1;
    const report=await runVectorRedraw(root,await input(ctx),undefined,batch,async({dir,source})=>{
      if(added)await candidate(dir);
      const legacy=fault==='v1';
      const schema=legacy?'cader.inclined-notes.v1':'cader.inclined-notes.v2';
      const word='请核对设备接线方案与开关说明。';
      const k=word.indexOf('线');
      const text=fault==='same'?word:word.replace('线',fault==='numeric'?'两':fault==='finance'?'佰':
        fault==='code'?'F':fault==='punctuation'?'，':'钱');
      const peer=fault==='twice'?word.replace('备','案'):word;
      const titles=[text,peer,...(fault==='third'?[peer]:[])];
      const rows=titles.map((title,i)=>{
        const top=i*30;
        const bounds=[0,top,13*word.length+(!i&&fault==='pitch'?24:0),top+(!i&&fault==='height'?3:0)+16];
        const local=fault==='unchallenged'?text:fault==='binary-number'?word.replace('线','2'):
          fault==='neighbor'?word.replace('接','节'):fault==='double'?word:word.replace('线','浅');
        return {kind:'paragraph',review_only:true,interval:!i&&fault==='frame'?[0,30,195,46]:bounds,
          frame:[0,0,280,100],box:!i&&fault==='overlap'?[0,30,195,46]:bounds,
          deskew:i===0&&fault==='angle'?4:1,
          grayscale:[title,i===0?.92:fault==='weak'?.94:.98],
          binary:[i===0?local:fault==='competing'?text:peer,i===0?.84:fault==='weak-other'?.88:.96]};
      });
      const checks=rows.map((_,i)=>({
        index:i,review_only:true,content_disagreement:i===0&&fault!=='no-conflict',
        identifier_disagreement:i===0&&fault==='id',spaces_after_marker:fault==='prior'&&i===1?1:null,
        geometry:i!==0?undefined:{reason:'han_glyph',at:fault==='wrong-pos'?k+1:k,
          reference:fault==='self'?0:1,...(fault==='added-words'?{alternative:word}:{})},
      }));
      const links=rows.map((row,i)=>{
        const {geometry:g,spaces_after_marker:s,content_disagreement:c,identifier_disagreement:id}=checks[i]!;
        return [i,row.kind,row.frame,row.interval,row.box,row.grayscale[0],row.binary[0],s,c,id,
          ...(legacy?[]:[g?[g.reason,g.at,g.reference]:null])];
      });
      const signature=hash(Buffer.from(JSON.stringify([...(legacy?[]:[schema]),source,1440,links])));
      if(fault==='drop')delete checks[0]!.geometry;
      if(fault==='changed')rows[0]!.grayscale[0]=word;
      const notes={schema,review_only:true,delivery:false,additional_attempts:fault==='cost'?1:0,
        checks,bindings_sha256:signature};
      await observation(dir,source,added,{oblique_rows:rows,code_rows:[],repeat_rows:[],spaced_rows:[],
        review_attempts:1440,inclined_notes:notes},fault==='unbound'?undefined:signature);
      const pin=hash(await readFile(join(dir,'text-trial/review-only.json')));
      return JSON.stringify({
        ...(added?ready:{status:'empty',safe:true,added:0,delivery:false}),
        note_v2_sha256:legacy||fault==='missing-pin'?undefined:pin,
      });
    });
    assert.equal(report.text_trial?.status,valid?(added?'ready':'empty'):'held');
    assert.equal(report.text_trial?.added,valid?added:0);
    assert.equal(report.artifact,join(report.runDirectory,'native/result.dwg'));
    assert.equal(report.quality_accepted,false);
    const receipt=await readFile(join(report.runDirectory,'text-trial-receipt.json'),'utf8');
    assert.doesNotMatch(receipt+JSON.stringify(report),/han_glyph|核对设备|inclined_notes|note_v2_sha256/);
  });
}

test('local text trial keeps the reviewed DWG, binding and independent receipt',async ctx=>{
  const request=await input(ctx);
  let calls=0;
  const report=await runVectorRedraw(root,request,async()=>assert.fail(),batch,async(args,signal)=>{
    calls++;
    assert.equal(args.root,root);
    assert.notEqual(args.workspace,root);
    assert.equal(args.workspace,request.workspace);
    assert.equal(dirname(realpathSync.native(args.dir)),join(request.workspace,'.cader','runs'));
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
  test('no candidate for '+status,async ctx=>{
    const message={status,safe,added:0,delivery:false};
    const report=await runVectorRedraw(root,await input(ctx),undefined,batch,async({dir,source})=>{
      if(status==='empty')await observation(dir,source,0);
      return JSON.stringify(message);
    });
    assert.deepEqual(report.text_trial,message);
    assert.equal(report.ok,true);
    assert.equal(report.artifact,join(report.runDirectory,'native/result.dwg'));
  });
}

for(const fault of ['none','digest','oversize','writable']){
  test('oblique observations stay local and review-only: '+fault,async ctx=>{
    const report=await runVectorRedraw(root,await input(ctx),undefined,batch,async({dir,source})=>{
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
    assert.equal(report.text_trial?.review_only?.code,undefined);
    assert.equal(report.text_trial?.review_only?.repeat,undefined);
    assert.equal(report.text_trial?.review_only?.review_attempts,undefined);
    assert.equal(report.text_trial?.file,undefined);
    assert.ok(!JSON.stringify(report).includes('fixture-private'));
  });
}

for(const fault of ['none','mixed','over-budget','over-count','writable','unknown-kind','null','non-orthogonal']){
  test('tall ink is counted separately and cannot justify DXF insertions: '+fault,async ctx=>{
    const mixed=fault==='mixed'||fault==='over-budget';
    const valid=fault==='none'||fault==='mixed';
    const report=await runVectorRedraw(root,await input(ctx),undefined,batch,async({dir,source})=>{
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

const reviewItems=(n:number)=>Array(n).fill({review_only:true,text:'review-only-private'});
for(const [code,repeat,attempts]of [[0,0,0],[1,0,39],[0,13,77],[192,192,1440]] as const){
  test('code review reports only local counts, including discarded reads in its budget: '+code+'/'+repeat,async ctx=>{
    const full=attempts===1440;
    const report=await runVectorRedraw(root,await input(ctx),async()=>assert.fail(),batch,async({dir,source})=>{
      if(full)await candidate(dir);
      await observation(dir,source,full?1:0,{
        orthogonal:full?800:0,oblique_rows:reviewItems(full?160:0),tall_rows:reviewItems(full?96:0),
        code_rows:reviewItems(code),repeat_rows:reviewItems(repeat),review_attempts:attempts,
      });
      return JSON.stringify(full?ready:{status:'empty',added:0,safe:true,delivery:false});
    });
    assert.equal(report.ok,true);
    assert.equal(report.text_trial?.status,full?'ready':'empty');
    assert.equal(report.text_trial?.added,full?1:0);
    assert.equal(report.text_trial?.delivery,false);
    const review=report.text_trial?.review_only;
    if(code||repeat){
      assert.equal(review?.code,code);
      assert.equal(review?.repeat,repeat);
      assert.equal(review?.review_attempts,attempts);
      assert.equal(review?.file,'text-trial/review-only.json');
    }else assert.equal(review,undefined);
    assert.equal(report.reported_tokens,0);
    const raw=await readFile(join(report.runDirectory,'text-trial-receipt.json'),'utf8');
    assert.doesNotMatch(raw+JSON.stringify(report),/review-only-private|code_rows|repeat_rows/);
  });
}

const label={kind:'spaced_han',review_only:true,proposal:'review-only-private'};
test('spaced labels are summarized without exposing suggestions or incrementing added',async ctx=>{
  const report=await runVectorRedraw(root,await input(ctx),undefined,batch,async({dir,source})=>{
    await observation(dir,source,0,{orthogonal:1344,oblique_rows:[],code_rows:[],repeat_rows:[],
      spaced_rows:Array(96).fill(label),review_attempts:1440});
    return JSON.stringify({status:'empty',added:0,safe:true,delivery:false});
  });
  assert.equal(report.text_trial?.review_only?.spaced,96);
  assert.equal(report.text_trial?.added,0);
  assert.doesNotMatch(JSON.stringify(report),/spaced_rows|review-only-private/);
});

const packetFaults={
  wrongSpaced:{spaced_rows:[{...label,kind:'repeated_code'}]},
  writableSpaced:{spaced_rows:[{...label,review_only:false}]},
  overSpaced:{spaced_rows:Array(97).fill(label)},
  missingSpacedAttempts:{spaced_rows:[label],review_attempts:5},
  onlySpaced:{spaced_rows:[label],code_rows:undefined,repeat_rows:undefined,review_attempts:undefined},
  missingCode:{code_rows:undefined},missingRepeat:{repeat_rows:undefined},missingAttempts:{review_attempts:undefined},
  attemptsOnly:{code_rows:undefined,repeat_rows:undefined},overflow:{review_attempts:1441},
  discarded:{review_attempts:4},fraction:{review_attempts:6.5},nullable:{review_attempts:null},
  codeCap:{code_rows:reviewItems(193)},repeatCap:{repeat_rows:reviewItems(193)},
  obliqueCap:{oblique_rows:reviewItems(161)},merged:{orthogonal:0},
  codeWritable:{code_rows:[{review_only:false}]},repeatUnknown:{repeat_rows:[{}]},
};
for(const [name,change]of Object.entries(packetFaults)){
  test('code review rejects incomplete or unsafe accounting: '+name,async ctx=>{
    const report=await runVectorRedraw(root,await input(ctx),async()=>assert.fail(),batch,async({dir,source})=>{
      await candidate(dir);
      await observation(dir,source,1,{
        orthogonal:1,oblique_rows:reviewItems(1),tall_rows:reviewItems(1),
        code_rows:reviewItems(1),repeat_rows:reviewItems(1),review_attempts:1440,...change,
      });
      return JSON.stringify(ready);
    });
    assert.equal(report.ok,true);
    assert.equal(report.artifact,join(report.runDirectory,'native/result.dwg'));
    assert.equal(report.text_trial?.status,'held');
    assert.equal(report.text_trial?.file,undefined);
    assert.equal(report.text_trial?.review_only,undefined);
  });
}

test('engineering review shares the detection budget without raising the writable count',async()=>{
  const {checkSmallTextReview}=await import(pathToFileURL(resolve('packages/profile/dist/engineering.js')).href);
  const legacy={file:'small-text.json',sha256:hash(copy),review_only:true,candidates:960};
  assert.deepEqual(checkSmallTextReview(legacy,false),legacy);
  assert.throws(()=>checkSmallTextReview({...legacy,code_candidates:undefined},false));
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
    const limit=trial?1440:960;
    const full={...current,candidates:candidates-384,code_candidates:192,repeat_candidates:192,
      review_attempts:limit};
    assert.deepEqual(checkSmallTextReview(full,trial),full);
    const sparse={...full,candidates:1};
    assert.deepEqual(checkSmallTextReview(sparse,trial),sparse);
    assert.throws(()=>checkSmallTextReview({...legacy,spaced_candidates:0},trial));
    assert.throws(()=>checkSmallTextReview({...full,spaced_candidates:1},trial));
    assert.throws(()=>checkSmallTextReview({...sparse,spaced_candidates:97},trial));
    const labels={...sparse,spaced_candidates:96};
    assert.deepEqual(checkSmallTextReview(labels,trial),labels);
    assert.throws(()=>checkSmallTextReview({...full,review_attempts:limit-1},trial));
    assert.throws(()=>checkSmallTextReview({...sparse,review_attempts:limit+1},trial));
    for(const field of ['code_candidates','repeat_candidates','review_attempts']){
      const missing=Object.fromEntries(Object.entries(full).filter(([k])=>k!==field));
      assert.throws(()=>checkSmallTextReview(missing,trial));
      for(const bad of [-1,null,'2',2.5]){
        assert.throws(()=>checkSmallTextReview({...sparse,[field]:bad},trial));
      }
      if(field!=='review_attempts')assert.throws(()=>checkSmallTextReview({...sparse,[field]:193},trial));
    }
    assert.throws(()=>checkSmallTextReview({...sparse,code_rows:reviewItems(1)},trial));
  }
});

for(const fault of ['hash','extra-line','over-budget','input-changed','delivery','unsafe','file','missing','missing-proof','threw','cancel']){
  test('a failed independent trial preserves the original without retry: '+fault,async ctx=>{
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
    const report=await runVectorRedraw(root,{...await input(ctx),signal:controller.signal},undefined,batch,run);
    assert.equal(calls,1);
    assert.equal(report.ok,true);
    assert.equal(report.artifact,join(report.runDirectory,'native/result.dwg'));
    assert.equal(report.text_trial?.status,'held');
    assert.equal(report.text_trial?.reason,fault==='cancel'?'cancelled':'unverified');
    assert.equal(report.text_trial?.file,undefined);
  });
}

test('changed original after trial invalidates the combined proof and suppresses both artifacts',async ctx=>{
  const result=await runVectorRedraw(root,await input(ctx),undefined,batch,async({dir})=>{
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

test('the diagnostic cannot run for existing reviews, revoked writes or an unknown CAD result',async ctx=>{
  const request=await input(ctx);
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

test('an existing claim blocks replay, even if no receipt was recorded',async ctx=>{
  let calls=0;
  const result=await runVectorRedraw(root,await input(ctx),undefined,async(...args)=>{
    const receipt=await batch(...args);
    await writeFile(join(args[1],'text-trial-claim.json'),'pending');
    return receipt;
  },async()=>{calls++; throw Error();});
  assert.equal(calls,0);
  assert.equal(result.ok,true);
  assert.equal(result.text_trial?.status,'held');
  assert.equal(await readFile(join(result.runDirectory,'text-trial-claim.json'),'utf8'),'pending');
});
