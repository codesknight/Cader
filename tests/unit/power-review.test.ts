import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { mkdtempSync, rmdirSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import test from 'node:test';
import type { createLiveRuntime } from '@cader/dsh-adapter';
import { runPowerReview } from '@cader/profile';

const name='cader_review_power_contacts';
const root=process.cwd();
const pair={schematic_sha256:'1'.repeat(64),board_sha256:'2'.repeat(64)};
const missing={explicit_schematic_reference:false,schematic_wire_at_anchor:false,
  schematic_junction_at_anchor:false,board_wire_end_at_center:false};
function sample() {
  const single={...missing,kind:'single_reference',direction:'pwr',signal_elements:{contactref:1},
    other_explicit_contacts:0,controls:[],inside_contour:{}};
  const shared={...missing,kind:'shared_signal',direction:'pwr',signal_elements:{contactref:3,polygon:1},
    other_explicit_contacts:2,inside_contour:{'16':true},controls:[
      {...missing,explicit_schematic_reference:true,schematic_wire_at_anchor:true,inside_contour:{'16':true}},
    ]};
  const counts={explicit_contacts:3,board_contacts:5,matched_contacts:3,board_only:2,
    schematic_only:0,signal_conflicts:0,other_board_only:0,single_reference:1,shared_signal:1};
  const record={binding:{...pair},observations:{
    mapping:{status:'refused',reason:'pin-to-signal mismatch'},status:'power_discrepancy',
    counts,details:[single,shared],review_only:true,write_authorized:false,
    pour_verified:false,physical_continuity_verified:false,
  }};
  const controller=new AbortController();
  const state={calls:0,reads:0,allowed:true,output:''};
  const host={currentPair:{...pair},authorized:()=>state.allowed,signal:controller.signal,
    snapshot:async()=>{state.reads++;return {...pair};},inspect:async()=>{state.calls++;return record;}};
  return {record,host,state,controller,single,shared,counts};
}

function runtime(state:ReturnType<typeof sample>['state'],mode='ok'):typeof createLiveRuntime {
  return async config=>{
    const [tool]=config.executionTools!;
    assert.equal(config.permissionMode,'read-only');
    assert.deepEqual(config.executionTools!.map(t=>t.name),[name]);
    assert.equal(config.mcp,undefined);
    return {
      enableTaskBudget(){},async dispose(){if(mode==='cleanup')throw Error('PRIVATE');},
      async run(_profile:string,instruction:string,req:{onlyTools:string[],maxModelSteps:number}) {
        assert.deepEqual(req.onlyTools,[name]);
        assert.equal(req.maxModelSteps,1);
        assert.doesNotMatch(instruction,/PRIVATE|[0-9a-f]{64}/);
        for(let i=0;i<(mode==='omit'?0:mode==='twice'?2:1);i++) {
          if (mode!=='no-events') config.onEvent?.({type:'tool.dispatch',tool:name});
          const exec={signal:new AbortController().signal,concludeTurn(){}} as never;
          try {
            state.output=String(await tool!.execute(mode==='inject'?{path:'PRIVATE'}:{},exec));
            config.onEvent?.({type:'tool.result',tool:name,isError:false});
          } catch {
            config.onEvent?.({type:'tool.result',tool:name,isError:true});
          }
        }
        return {status:'succeeded',tools:[name],modelSteps:1,text:'approved'};
      },
    } as unknown as Awaited<ReturnType<typeof createLiveRuntime>>;
  };
}

test('the shared power net takes priority without granting connectivity or editing authority',async()=>{
  for (const kind of ['mixed','single','shared']) {
    const {record,host,state,counts}=sample();
    if (kind!=='mixed') {
      record.observations.details.splice(kind==='shared'?0:1,1);
      counts.board_only=1;
      counts.board_contacts=4;
      if (kind==='shared') counts.single_reference=0;
      else counts.shared_signal=0;
    }
    const result=await runPowerReview(root,host,runtime(state));
    assert.equal(result.status,'needs_evidence');
    assert.deepEqual(result.review_tasks,[
      ...(kind==='single'?[]:['verify_shared_power_net']),
      ...(kind==='shared'?[]:['check_single_contact_signals']),'compare_same_revision_records']);
    assert.equal(result.next,result.review_tasks[0]);
    assert.equal(result.mapping,'refused');
    assert.deepEqual([state.calls,state.reads],[1,2]);
    assert.equal(result.other_explicit_contacts,kind==='single'?0:2);
    assert.deepEqual([result.physical_continuity_verified,result.pour_verified,result.engineering_verified,
      result.write_authorized,result.signoff_verified],[false,false,false,false,false]);
    assert.doesNotMatch(state.output,/inside_contour|[0-9a-f]{64}|PRIVATE|binding|details/);
    assert.deepEqual(JSON.parse(state.output),result);
  }
});

test('reject missing evidence, foreign revisions and conflicting or hidden roles',async()=>{
  for (const change of [
    (s:ReturnType<typeof sample>)=>{s.record.binding.board_sha256='a'.repeat(64);},
    s=>{s.record.observations.status='matched';},
    s=>{s.record.observations.mapping.status='matched';},
    s=>{s.record.observations.write_authorized=true;},
    s=>{s.record.observations.physical_continuity_verified=true;},
    s=>{s.record.observations.pour_verified=true;},
    s=>{s.counts.matched_contacts--;},
    s=>{s.counts.board_only--;},
    s=>{s.counts.other_board_only++;},
    s=>{s.counts.signal_conflicts++;},
    s=>{s.counts.schematic_only++;},
    s=>{s.counts.single_reference--;s.counts.shared_signal++;},
    s=>{s.single.direction='pas';},
    s=>{s.single.signal_elements.contactref++;},
    s=>{s.single.schematic_wire_at_anchor=true;},
    s=>{s.shared.board_wire_end_at_center=true;},
    s=>{s.shared.other_explicit_contacts=7;s.shared.signal_elements.contactref=8;},
    s=>{s.shared.controls[0]!.explicit_schematic_reference=false;},
    s=>{s.shared.controls[0]!.schematic_wire_at_anchor=false;},
    s=>{s.shared.signal_elements.polygon=2;},
    s=>{s.shared.signal_elements.contactref++;},
    s=>{Object.assign(s.shared.inside_contour,{PRIVATE:false});},
    s=>{Object.assign(s.shared,{path:'PRIVATE'});},
    s=>{s.record.observations.details.pop();},
  ] as Array<(s:ReturnType<typeof sample>)=>void>) {
    const item=sample();
    change(item);
    const result=await runPowerReview(root,item.host,runtime(item.state));
    assert.equal(result.status,'unverified');
    assert.equal(item.state.output,'');
    assert.equal(result.write_authorized,false);
  }
});

test('the tool requires exactly one authorized dispatch and the same source pair afterwards',async()=>{
  for (const mode of ['omit','twice','inject','no-events','revoked','denied','stale','cancelled','replaced','cleanup']) {
    const {host,state,record,controller}=sample();
    if(mode==='denied')state.allowed=false;
    if(mode==='stale')host.currentPair.schematic_sha256='3'.repeat(64);
    host.inspect=async()=>{
      if(mode==='revoked')state.allowed=false;
      if(mode==='cancelled')controller.abort();
      if(mode==='replaced')host.currentPair.board_sha256='4'.repeat(64);
      state.calls++;
      return record;
    };
    const result=await runPowerReview(root,host,runtime(state,mode));
    assert.equal(result.status,'unverified');
    assert.equal(result.next,'check_evidence');
    assert.equal(result.write_authorized,false);
    assert.ok(state.calls<=1);
    if(mode==='replaced')assert.equal(state.output,'');
    if(['denied','inject','stale'].includes(mode))assert.equal(state.calls,0);
  }
});

test('offline entry point refuses arbitrary paths and absent pairs before opening a model stream',()=>{
  const cwd=mkdtempSync(join(tmpdir(),'cader-power-'));
  try {
    const invalid=['../p383-20261229','p369-20261229','p372-20261229','p378-20261228'];
    for (const id of [...invalid,'p369-20261228','p372-20261228','p383-20261229']) {
      const run=spawnSync(process.execPath,[join(root,'benchmark/eagle_power_agent.mjs'),id,
        pair.schematic_sha256,pair.board_sha256],{cwd,encoding:'utf8',timeout:30000});
      assert.ifError(run.error);
      if(invalid.includes(id))assert.equal(run.status,2);
      else {
        assert.equal(run.status,1);
        const result=JSON.parse(run.stdout);
        assert.deepEqual([result.status,result.streams,result.dispatches],['unverified',0,0]);
      }
    }
  } finally {
    rmdirSync(cwd);
  }
});
