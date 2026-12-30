/** Read-only evidence collection for the local Cader archive. No model, CAD or network calls. */
import {readFileSync, writeFileSync, mkdirSync, readdirSync, realpathSync, lstatSync, existsSync, renameSync} from 'node:fs';
import {dirname, resolve, relative, isAbsolute, extname, sep} from 'node:path';
import {fileURLToPath,pathToFileURL} from 'node:url';
import {createHash} from 'node:crypto';
import {gzipSync} from 'node:zlib';
import {execFileSync} from 'node:child_process';
import assert from 'node:assert/strict';

const home=dirname(fileURLToPath(import.meta.url)), dev=dirname(home), repo=resolve(dev,'../..');
const posix=s=>s.split(sep).join('/'), rel=f=>posix(relative(repo,f));
const runs=resolve(repo,'.cader/runs'), out=resolve(runs,'atlas');
const inside=(parent,x)=>!isAbsolute(relative(parent,x))&&!/^\.\.(?:[\\/]|$)/.test(relative(parent,x));
const realRoot=realpathSync(repo);
for(const part of ['.cader','.cader/runs','.cader/runs/atlas']){
  const dir=resolve(repo,part);
  if(!existsSync(dir)) mkdirSync(dir);
  assert(!lstatSync(dir).isSymbolicLink()&&inside(realRoot,realpathSync(dir)),'Archive needs a local working directory');
}
const text=f=>readFileSync(f,'utf8').replace(/^\uFEFF/,'').replace(/\r\n/g,'\n');
const json=f=>JSON.parse(text(f)), lines=f=>text(f).trim().split('\n').map(x=>JSON.parse(x));
const sha=b=>createHash('sha256').update(b).digest('hex');
const readJson=(f,empty)=>existsSync(f)?json(f):empty;
const loc=readJson(resolve(out,'locations.json'),{});
const location=k=>loc[k]&&isAbsolute(loc[k])?resolve(loc[k]):null;
const corpus=location('corpus'), fonts=location('fonts'), fallback=location('fallback');
const pathOk=p=>Boolean(p&&existsSync(p));
const reference=(p)=>p?[posix(p),pathToFileURL(p).href,pathOk(p)]:['未设置','',false];
const roots={repo:reference(repo),runs:reference(runs),corpus:reference(corpus),fonts:reference(fonts),fallback:reference(fallback),pack:reference(resolve(repo,'.cader/skills/cad-fonts/cad-fonts.zip'))};
const rootItems=[['repo','仓库'],['runs','实验目录'],['corpus','图纸数据根目录'],['fonts','工程字体原库'],['fallback','指定回退 BIGFONT'],['pack','本机字体包']];
if(corpus)for(const name of ['源数据','dwg_staging','dxf_staging','raw_json','qa_and_png']){
  roots[name]=reference(resolve(corpus,name));rootItems.push([name,name]);
}
const miss=[], warnings=[], artifacts=[], directories={}, totals={}, paths=new Set(), modelFiles=[];
const skip=new Set(['.git','.venv','venv','site-packages','node_modules','__pycache__','.pytest_cache','ci-basic','.ruff_cache','qa-browser','cache-dir']);
const ignored=s=>skip.has(s)||/^\.env(?:\.|$)|^credentials?\.|\.pem$|\.key$|^id_rsa/i.test(s);
const matchRoot=name=>{
  let m=name.match(/^corpus-p([0-2])-/i);
  if(m)return 'P'+m[1];
  // A follow-up batch (e.g. p352b-20261227) belongs to its original stage.
  m=name.match(/^p3(?:(\d+)[a-z]?)?-/i);
  if(m)return m[1]?'P3.'+m[1]:'P3';
  return /^(sheet-|vector-|font-|engineering-|agent-|chat-|baidu-|ocr-)/.test(name)?'关联运行':'';
};
function scan(path,stage){
  const kids=readdirSync(path,{withFileTypes:true});
  for(const item of kids){
    if(ignored(item.name)||item.isSymbolicLink())continue;
    const p=resolve(path,item.name);
    if(item.isDirectory())scan(p,stage);
    if(!item.isFile())continue;
    const key=rel(p);artifacts.push([stage,key]);paths.add(key);
    if(/\.(onnx|pt|pth|safetensors|npz|bin|tflite|ckpt|joblib|pkl)$/i.test(item.name))modelFiles.push(key);
    const s=totals[stage]??={n:0,dwg:0,dxf:0,pdf:0,json:0,png:0,log:0};
    s.n++; const ext=extname(p).slice(1).toLowerCase();
    if(Object.hasOwn(s,ext)&&ext!=='n')s[ext]++;
  }
}
for(const ent of readdirSync(runs,{withFileTypes:true})){
  const name=ent.name,stage=matchRoot(name);
  if(!ent.isDirectory()||!stage||ent.isSymbolicLink())continue;
  const path=resolve(runs,name);
  if(stage!=='关联运行')(directories[stage]??=[]).push(rel(path));
  scan(path,stage);
}
const deployed=resolve(repo,'.cader/skills');
if(existsSync(deployed)&&!lstatSync(deployed).isSymbolicLink()){
  for(const e of readdirSync(deployed,{withFileTypes:true})){
    if(e.isDirectory()&&/^cad-[a-z-]+$/.test(e.name)&&!e.isSymbolicLink())scan(resolve(deployed,e.name),'本机技能');
  }
}
const p0=resolve(runs,'corpus-p0-20261222T073446304712Z/candidate.jsonl');
const p1=resolve(runs,'corpus-p1-20261222/benchmark/cases.jsonl');
const p37=resolve(runs,'p37-20261223'), p323=resolve(runs,'p323-20261225/catalog');
const optional=f=>{if(!existsSync(f)){miss.push(rel(f));return []}return lines(f)};
const candidates=optional(p0), cases=optional(p1), records=optional(resolve(p323,'index.jsonl'));
const projectMap=new Map(cases.map(c=>[c.row.png_sha256,c]));
const catalog=new Map(records.map(row=>[row.png_sha256,row]));
const scored=readJson(resolve(p37,'acceptance.json'),{details:{},totals:{}});
const verify=process.argv.includes('--verify');
const benchmark=cases.map(({id,category,row})=>{
  assert(/^[a-zA-Z0-9_-]+$/.test(id));
  const entry=scored.details[id];
  if(!entry){miss.push('P3.7 '+id);return {id,category}}
  const dir=resolve(p37,entry.retested?'fixed':'replay','acceptance',id,'native');
  const report=resolve(p37,'model',id+'.json'), orig=resolve(dirname(p1),'inputs',id+'.png');
  const links=[orig,resolve(dirname(p1),'reference',id+'.json'),report,...['result.dwg','proof.png','proof.pdf','report.json','changes.json'].map(s=>resolve(dir,s))];
  for(const f of links)if(!pathOk(f))miss.push(rel(f));
  const proof=readJson(report,{});
  if(verify)for(const [index,hash]of [[0,proof.source],[3,proof.receipt?.dwg_sha256],[4,proof.receipt?.proof_sha256]]){
    assert(hash&&sha(readFileSync(links[index]))===hash,'P3.7 file mismatch '+id);
  }
  return {id,category,links:links.map(rel),...entry};
});
const trace=candidates.map((q,i)=>{
  const rec=catalog.get(q.png_sha256),c=projectMap.get(q.png_sha256);
  const file=rec?resolve(p323,'sheets',rec.id+'.jsonl.gz'):null;
  if(!file||!/^[0-9a-f]{64}$/.test(rec.id)||!pathOk(file))miss.push('P3.23 #'+(i+1));
  if(verify&&rec)assert.equal(sha(readFileSync(file)),rec.sha256,'native sheet checksum');
  const files=[];
  for(const [k,arr]of Object.entries({...q.paths,original:q.originals})){
    for(const path of arr){
      assert(!isAbsolute(path)&&!path.split(/[\\/]/).includes('..'));
      const ok=corpus&&pathOk(resolve(corpus,path));
      if(!ok)miss.push('P0 #'+(i+1)+' '+k);
      files.push([k,path,Boolean(ok)]);
    }
  }
  return {n:i+1,key:q.key,files,id:c?.id||'',count:rec?.text_count,split:rec?.split,shard:file&&rel(file),hash:q.dxf_sha256};
});
if(verify){
  assert.equal(trace.length,1887);assert.equal(catalog.size,1887);
  assert.equal(trace.filter(x=>x.id).length,50);assert.equal(benchmark.length,50);
  assert.equal(trace.reduce((n,x)=>n+x.count,0),2092674);
  for(const [k,n]of Object.entries({oriented:44024,oriented_matched:1661,entities:1167225,tokens:529769,accepted:2})){
    assert.equal(benchmark.reduce((s,x)=>s+(x.counts[k]||0),0),n,k);
  }
}
// Deliberately bind release variants. A directory named 'final' can be a rejected trial.
const runMap=[
  [5,'p35-20261223/release',1412], [7,'p37-20261223/replay',1661],
  [8,'p38-20261223/final',2769], [9,'p39-20261223/final',3971],
  [10,'p310-20261223/retest/final',5224], [11,'p311-20261223/final',5382],
  [12,'p312-guarded-20261223/final',5843], [13,'p313-final-20261223/final',6467],
  [14,'p314-20261224/release/final',7653], [15,'p315-20261224/final',7661],
  [16,'p316-20261224/final',7661], [17,'p317-20261224/release/final',8866],
  [18,'p318-20261224/release/p1/final',9220], [19,'p319-20261224/p1/final',9249],
  [20,'p320-20261224/p1/final',9249], [21,'p321-20261225/p1/final',9249]
];
const evolution=[];
for(const [n,folder,total] of runMap){
  const base=resolve(runs,folder),source=resolve(base,'review.json');
  if(!pathOk(source)){miss.push(rel(source));continue}
  const {details,totals:t}=json(source);
  assert.equal(t.oriented,44024);assert.equal(t.oriented_matched,total);
  let sum=0;
  for(const b of benchmark){
    const sheet=details[b.id];
    assert.equal(sheet.oriented,b.counts.oriented);
    const value=sheet.oriented_matched??0;
    assert(Number.isSafeInteger(value)&&value>=0&&value<=sheet.oriented);
    const dir=rel(base)+'/'+b.id;
    for(const suffix of ['.dxf','.metrics.json','.cad.json'])if(!paths.has(dir+suffix))miss.push(dir+suffix);
    (b.series??=[]).push(value);sum+=value;
  }
  assert.equal(sum,total);
  evolution.push({id:'P3.'+n,total,dir:rel(base)});
}
const guides=[],metrics=[],stages=[],docs=[],known=new Set();
const chapters=readdirSync(home).filter(n=>/^\d\d-.*\.md$/.test(n)).sort();
const item=(dir,n)=>({file:rel(resolve(dir,n)),body:text(resolve(dir,n))});
const extras={};
const privateNotes=resolve(runs,'atlas-20261226');
for(const name of existsSync(privateNotes)?readdirSync(privateNotes).filter(s=>/^\d+-extra\.json$/.test(s)):[]){
  for(const [id,files] of Object.entries(json(resolve(privateNotes,name)))){
    (extras[id]??=[]).push(...files);
  }
}
if(verify)for(const name of ['01','02','03','04'])assert(pathOk(resolve(privateNotes,name+'-extra.json')),'private attachment manifest missing');
for(const file of chapters){
  const page=item(home,file);
  const parts=page.body.split(/^## (?=P\d+(?:\.\d+)?\s)/m);
  if(parts.length===1){guides.push(page);continue}
  for(const sec of parts.slice(1)){
    const [head,...rest]=sec.trim().split('\n'),[,id,title]=head.match(/^(P\d+(?:\.\d+)?)\s+(.+)/);
    assert(!known.has(id),'duplicate chapter '+id);known.add(id);
    const body=rest.join('\n').trim();
    const files=[...new Set([...Array.from(body.matchAll(/`(\.cader\/(?:runs|skills)\/[^`\n]+)`/g),m=>m[1]),...extras[id]||[]])];
    for(const path of files){
      assert(/^\.cader\/(runs|skills)\//.test(path)&&inside(repo,resolve(repo,path)));
      if(!existsSync(resolve(repo,path)))miss.push(id+' '+path);
    }
    let table=false;
    for(const row of rest){
      if(!row.trim().startsWith('|')){table=false;continue}
      const cells=row.trim().slice(1,-1).split('|').map(x=>x.trim());
      if(cells[0]==='指标'){table=true;continue}
      if(!table||/^[\s:-]+$/.test(cells[0]))continue;
      if(cells.length!==4)throw Error('Expected 4 metric cells '+id+' '+cells[0]);
      metrics.push([id,...cells]);
    }
    stages.push({id,title,body,files,file:page.file});
  }
}
const docPhase=n=>{
  const match=n.match(/-p3(\d*)(?:-|\.)/);
  if(match)return match[1]?'P3.'+match[1]:'P3';
  return n.includes('corpus-benchmark')?'P1':n.includes('corpus-plan')?'P0':n.includes('corpus-p2')?'P2':'综合';
};
for(const file of readdirSync(dev).filter(f=>/^\d{4}-\d\d-\d\d.*\.md$/.test(f)&&f>='2026-12-22').sort()){
  const data=item(dev,file);
  docs.push({...data,id:docPhase(file),title:data.body.split('\n')[0].replace(/^#+\s*/,'')});
}
for(const name of ['requirements.md','bugs.md','testing.md']){
  const page=item(dev,name);
  const off=page.body.search(/^(?:#+\s+)?2026-12-22\b/m);
  if(off>=0)docs.push({...page,body:page.body.slice(off),title:name+' · 研发阶段记录',id:'综合'});
  else warnings.push('无法定位研发记录起点 '+name);
}
for(const id of Object.keys(directories))if(!known.has(id))warnings.push('缺少阶段综述 '+id);
for(const s of stages)if(!metrics.some(m=>m[0]===s.id)||!s.files.length)warnings.push('缺少指标或证据 '+s.id);
for(const d of docs)if(d.id!=='综合'&&!known.has(d.id))warnings.push('未归档的专项记录 '+d.id);
const history=execFileSync('git',['log','--since=2026-12-21','--format=%h%x09%as%x09%s'],{cwd:repo,encoding:'utf8'}).trim().split('\n').filter(x=>/#(?:2[4-9]|[3-9]\d|\d{3,})\b/.test(x)).map(x=>x.split('\t'));
const stamp=new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Shanghai',dateStyle:'short',timeStyle:'short'}).format(new Date());
const meta={stamp,rootItems,roots,totals,directories,miss,warnings:[...new Set(warnings)],artifacts,modelFiles,trace,benchmark,evolution,stages,guides,metrics,docs,history};
const summary={stamp,stages:stages.length,metrics:metrics.length,docs:docs.length,artifacts:artifacts.length,candidates:trace.length,links:trace.flatMap(x=>x.files).length,shards:catalog.size,benchmark:benchmark.length,models:modelFiles.length,missing:miss.length,warnings:meta.warnings,checked:verify};
summary.evidence=stages.reduce((n,s)=>n+s.files.length,0);
summary.series=benchmark.length*evolution.length;
summary.guideLinks=0;
for(const name of [...chapters,'README.md']){
  if(!pathOk(resolve(home,name))){miss.push(name);continue}
  const body=text(resolve(home,name));
  for(const [,url]of body.matchAll(/\]\(([^)]+)\)/g)){
    if(/^(?:https?:|#)/.test(url))continue;
    summary.guideLinks++;
    if(!pathOk(resolve(home,url.split('#')[0])))miss.push(name+' '+url);
  }
}
summary.missing=miss.length;
console.log(JSON.stringify(summary));
if(miss.length)console.log(miss.slice(0,6).map(x=>x.split('/').slice(0,3).join('/')));
if(verify){
  assert.equal(sha(readFileSync(resolve(deployed,'cad-character-ocr/characters.bin'))),sha(readFileSync(resolve(runs,'p315-20261224/dataset/model/characters.bin'))));
  for(const [name,folder] of [['cad-sequence-ocr/sequence.bin','p316-20261224/sequence/sequence.bin'],['cad-print-ocr/sequence.bin','p317-20261224/sequence/sequence.bin'],['cad-instance-detector/regions.bin','p317-20261224/detector/regions.bin']]){
    assert.equal(sha(readFileSync(resolve(deployed,name))),sha(readFileSync(resolve(runs,folder))));
  }
  assert.equal(miss.length,0);assert.equal(meta.warnings.length,0);assert.ok(stages.length>=62);
  for(const id of ['P0','P1','P2','P3',...Array.from({length:121},(_,i)=>'P3.'+(i+1))])assert(known.has(id));
  for(const n of ['requirements','bugs','testing'])assert(docs.some(d=>d.file.endsWith('/'+n+'.md')));
  assert.equal(evolution.length,16);assert.ok(guides.length>0);
  assert.ok(Object.values(roots).every(x=>x[2]),'Check local data settings');
}
function publish(name,data){
  const tmp=resolve(out,name+'.'+process.pid+'.tmp');
  writeFileSync(tmp,data,{flag:'wx'});renameSync(tmp,resolve(out,name));
}
const html=text(resolve(home,'viewer.html'));
assert.equal(html.split('@@DATA@@').length,2);
const zip=gzipSync(JSON.stringify(meta),{level:6}).toString('base64');
publish('index.html',html.replace('@@DATA@@',zip));
publish('inventory.jsonl',artifacts.map(([id,f])=>JSON.stringify({stage:id,path:resolve(repo,f)})).join('\n')+'\n');
publish('checks.json',JSON.stringify(summary,null,2)+'\n');
