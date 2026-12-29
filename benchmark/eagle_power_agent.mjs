import { runPowerReview } from '@cader/profile';
import { localReview } from './eagle_review_runtime.mjs';

const args=process.argv.slice(2);
const [campaign,sch,brd,pdf]=args;
const differences=campaign==='p393-20261229';
const supplyPrint=campaign==='p394-20261229';
const peer=campaign==='p397-20261229';
const boardPaths=campaign==='p398-20261229';
const branches=campaign==='p3100-20261229';
const replay=campaign==='p3103-20261230';
const islandSource='cd91f7c73091537c021224ae7881ab877059897201d2a442b594361c2159b148';
const published=supplyPrint || campaign==='p390-20261229' || campaign==='p392-20261229' ||
  (differences && args.length===4);
const usage='Usage: node benchmark/eagle_power_agent.mjs <p369-20261228|p372-20261228|p378-20261229|p383-20261229|p391-20261229|p393-20261229|p397-20261229|p398-20261229|p3100-20261229|p3103-20261230> <schematic-sha256> <board-sha256>\n'+
  '       node benchmark/eagle_power_agent.mjs <p390-20261229|p392-20261229|p393-20261229|p394-20261229> <schematic-sha256> <board-sha256> <publication-sha256>';
if (args.length===1 && campaign==='--help') {
  console.log(usage);
  console.log('Read-only local comparison. No CAD, provider calls or writing to either input.');
  console.log('p397-20261229 reviews the two remote pins, shared return paths and board legends. No repair or electrical sign-off.');
  console.log('p398-20261229 checks via-only components or unassigned pad edges for the selected pair. No connectivity decision.');
  console.log('p3100-20261229 reviews three separate four-arm trials after reveal. Check marker identity, supply paths and routing. No repair authorization.');
  console.log('p3103-20261230 replays trial 3 in memory with the corpus dependencies. Compare four states and 16 endpoint subsets. No CAD or repair authorization.');
  console.log('Checks binding before the run, before tool output and after cleanup. Discard provisional observations on failure.');
  process.exit(0);
}
if (args.length!==(published ? 4 : 3) ||
    !(published || differences || peer || boardPaths || branches || replay || /^p(?:(369|372)-20261228|(378|383|391)-20261229)$/.test(campaign)) ||
    !args.slice(1).every(v=>/^[a-f0-9]{64}$/.test(v)) || new Set(args.slice(1)).size!==args.length-1) {
  console.error(usage);
  process.exit(2);
}
const {offline,read,stats}=localReview('power',args);
const result=await runPowerReview(process.cwd(),{
  currentPair:{schematic_sha256:sch,board_sha256:brd,...(published && {publication_sha256:pdf}),
    ...(differences && {scope:published?'ground_sites':'supply_alias'}),
    ...(supplyPrint && {scope:'supply_print'}),...(peer && {scope:'supply_peer'}),
    ...(branches && {scope:'branch_diagnosis'}),
    ...(replay && {scope:'six_terminal_replay'}),
    ...(boardPaths && {scope:sch===islandSource?'supply_islands':'pad_touch'})},
  authorized:()=>true,
  snapshot:signal=>read('snapshot',signal),inspect:signal=>read('inspect',signal),
},offline);
const metrics=stats();
console.log(JSON.stringify({...metrics,...result}));
if (result.status!=='needs_evidence' || metrics.streams!==1 || metrics.dispatches!==1) process.exitCode=1;
