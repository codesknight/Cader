import { localReview } from './eagle_review_runtime.mjs';
import { runRepairReview } from '@cader/profile';

const args=process.argv.slice(2);
const [campaign,id,run,sha]=args;
if (args.length!==4 || !/^p\d{3,4}-\d{8}$/.test(campaign) || !/^(9|1[0-9]|2[0-9]|3[0-3])$/.test(id) ||
    !/^engineering-[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/.test(run) || !/^[a-f0-9]{64}$/.test(sha)) {
  console.error('Usage: node benchmark/eagle_agent.mjs <campaign> <case> <fixed-run-id> <fixed-dwg-sha256>');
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
