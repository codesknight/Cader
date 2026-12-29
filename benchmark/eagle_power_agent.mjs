import { runPowerReview } from '@cader/profile';
import { localReview } from './eagle_review_runtime.mjs';

const args=process.argv.slice(2);
const [campaign,sch,brd]=args;
if (args.length!==3 || !/^p(?:(369|372)-20261228|(378|383)-20261229)$/.test(campaign) ||
    ![sch,brd].every(v=>/^[a-f0-9]{64}$/.test(v)) || sch===brd) {
  console.error('Usage: node benchmark/eagle_power_agent.mjs <p369-20261228|p372-20261228|p378-20261229|p383-20261229> <schematic-sha256> <board-sha256>');
  process.exit(2);
}
const {offline,read,stats}=localReview('power',args);
const result=await runPowerReview(process.cwd(),{
  currentPair:{schematic_sha256:sch,board_sha256:brd},authorized:()=>true,
  snapshot:signal=>read('snapshot',signal),inspect:signal=>read('inspect',signal),
},offline);
const metrics=stats();
console.log(JSON.stringify({...metrics,...result}));
if (result.status!=='needs_evidence' || metrics.streams!==1 || metrics.dispatches!==1) process.exitCode=1;
