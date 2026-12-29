import { runPowerReview } from '@cader/profile';
import { localReview } from './eagle_review_runtime.mjs';

const args=process.argv.slice(2);
const [campaign,sch,brd,pdf]=args;
const differences=campaign==='p393-20261229';
const supplyPrint=campaign==='p394-20261229';
const published=supplyPrint || campaign==='p390-20261229' || campaign==='p392-20261229' ||
  (differences && args.length===4);
if (args.length!==(published ? 4 : 3) ||
    !(published || differences || /^p(?:(369|372)-20261228|(378|383|391)-20261229)$/.test(campaign)) ||
    !args.slice(1).every(v=>/^[a-f0-9]{64}$/.test(v)) || new Set(args.slice(1)).size!==args.length-1) {
  console.error('Usage: node benchmark/eagle_power_agent.mjs <p369-20261228|p372-20261228|p378-20261229|p383-20261229|p391-20261229|p393-20261229> <schematic-sha256> <board-sha256>\n'+
    '       node benchmark/eagle_power_agent.mjs <p390-20261229|p392-20261229|p393-20261229|p394-20261229> <schematic-sha256> <board-sha256> <publication-sha256>');
  process.exit(2);
}
const {offline,read,stats}=localReview('power',args);
const result=await runPowerReview(process.cwd(),{
  currentPair:{schematic_sha256:sch,board_sha256:brd,...(published && {publication_sha256:pdf}),
    ...(differences && {scope:published?'ground_sites':'supply_alias'}),
    ...(supplyPrint && {scope:'supply_print'})},
  authorized:()=>true,
  snapshot:signal=>read('snapshot',signal),inspect:signal=>read('inspect',signal),
},offline);
const metrics=stats();
console.log(JSON.stringify({...metrics,...result}));
if (result.status!=='needs_evidence' || metrics.streams!==1 || metrics.dispatches!==1) process.exitCode=1;
