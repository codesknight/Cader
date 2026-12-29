import { localReview } from './eagle_review_runtime.mjs';
import { runRepairReview } from '@cader/profile';

const args=process.argv.slice(2);
const usage='Usage: node benchmark/eagle_agent.mjs <campaign> <case> <fixed-run-id> <fixed-dwg-sha256>';
if (args.length===1 && args[0]==='--help') {
  console.log(usage);
  console.log('Read-only review of registered cases 9 through 35. Requires eight existing receipts. No CAD or provider calls.');
  console.log('Case 34 uses p395-20261229. Review text crossings, the remote supply, two tees and mirrored labels. No electrical sign-off.');
  console.log('Case 35 uses p396-20261229. Check two print gaps, then compare the separate four-arm trial including the remote supply. No edits.');
  console.log('Inspection compares raw INSERT, ATTRIB and SEQEND owners on two projections and ten registered binary reads, before accepting decoded results.');
  console.log('Checks binding before the run, before tool output and after cleanup. Discard provisional observations on failure.');
  process.exit(0);
}
const [campaign,id,run,sha]=args;
if (args.length!==4 || !/^p\d{3,4}-\d{8}$/.test(campaign) || !/^(9|1[0-9]|2[0-9]|3[0-5])$/.test(id) ||
    !/^engineering-[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/.test(run) || !/^[a-f0-9]{64}$/.test(sha)) {
  console.error(usage);
  process.exit(2);
}

const root=process.cwd();
const {offline,read,stats}=localReview('repair',args);
const result=await runRepairReview(root,{
  caseNumber:Number(id),currentSha256:sha,authorized:()=>true,
  snapshot:signal=>read('snapshot',signal),inspect:signal=>read('inspect',signal),
},offline);
const {streams,dispatches,model}=stats();
console.log(JSON.stringify({case:Number(id),model,streams,dispatches,...result}));
if (result.status!=='scoped_match' || streams!==1 || dispatches!==1) process.exitCode=1;
