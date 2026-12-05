import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtemp,writeFile,readFile} from 'node:fs/promises';
import {resolve,join} from 'node:path';
import {createRequire} from 'node:module';
import {createHash} from 'node:crypto';
import {prepareImageView,IMAGE_VIEW_PREPARATION} from '@cader/dsh-adapter';

const sharp=createRequire(resolve('packages/dsh-adapter/package.json'))('sharp');
const colors=[[255,0,0],[0,255,0],[0,0,255],[0,0,0],[255,0,255]];
// Independently specified pixel locations: asymmetric non-origin source crop.
const positions={0:[[0,0],[4,0],[0,2],[4,2],[2,1]],90:[[2,0],[2,4],[0,0],[0,4],[1,2]],180:[[4,2],[0,2],[4,0],[0,0],[2,1]],270:[[0,4],[0,0],[2,4],[2,0],[1,2]]};
for(const rotation of [0,90,180,270]as const)for(const scale of [1,3,8])test('offset crop preserves actual pixels and source coordinates: '+rotation+'/'+scale,async()=>{
 const directory=await mkdtemp(resolve('.cader/tests/offset-pixels-')),file=join(directory,'source.png'),pixels=Buffer.alloc(16*12*3,255),sourceLocations=[[7,5],[11,5],[7,7],[11,7],[9,6]];
 for(const [i,[x,y]]of sourceLocations.entries())for(let c=0;c<3;c++)pixels[(y!*16+x!)*3+c]=colors[i]![c]!;
 // A distracting coloured point outside the crop must never enter the view.
 pixels[0]=0;pixels[1]=255;pixels[2]=255;
 const original=await sharp(pixels,{raw:{width:16,height:12,channels:3}}).png().toBuffer();await writeFile(file,original);
 const view=await prepareImageView(process.cwd(),file,{crop:{left:7,top:5,width:5,height:3},rotation,display_scale:scale}),decoded=await sharp(view.data).removeAlpha().raw().toBuffer({resolveWithObject:true});
 const width=(rotation%180?3:5)*scale,height=(rotation%180?5:3)*scale,expected=Buffer.alloc(width*height*3,255);
 for(const [i,[x,y]]of positions[rotation].entries())for(let dy=0;dy<scale;dy++)for(let dx=0;dx<scale;dx++)for(let c=0;c<3;c++)expected[(((y!*scale+dy)*width)+(x!*scale+dx))*3+c]=colors[i]![c]!;
 assert.equal(decoded.info.width,width);assert.equal(decoded.info.height,height);assert.equal(decoded.info.channels,3);assert.deepEqual(decoded.data,expected,'Dimensions and hashes cannot substitute for pixel-content correctness');
 const m=view.audit.view_to_source;
 for(const [i,[x,y]]of positions[rotation].entries()){
  const cx=(x!+.5)*scale,cy=(y!+.5)*scale,[sx,sy]=sourceLocations[i]!;
  assert.ok(Math.abs(m[0]!*cx+m[1]!*cy+m[2]!-(sx!+.5))<1e-10);
  assert.ok(Math.abs(m[3]!*cx+m[4]!*cy+m[5]!-(sy!+.5))<1e-10);
 }
 assert.equal(view.audit.preparation_revision,IMAGE_VIEW_PREPARATION);assert.equal(view.audit.source_sha256,createHash('sha256').update(original).digest('hex'));assert.deepEqual(await readFile(file),original);
});
