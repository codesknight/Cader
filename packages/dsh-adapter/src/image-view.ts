import sharp from 'sharp';
import { createHash } from 'node:crypto';
import { readReferenceImage, ConfigError } from '@cader/config';

export const IMAGE_VIEW_PREPARATION='crop-local-orthogonal/2' as const;

export interface ImageView { rotation?: 0 | 90 | 180 | 270; crop?: { left: number; top: number; width: number; height: number };display_scale?:number }
export interface CadCaptureRequest {world_window:[number,number,number,number];min_long_edge:number;entity_ids?:number[]}
export interface CadReviewView extends CadCaptureRequest {sourceView?:ImageView;details?:{request:CadCaptureRequest;sourceView?:ImageView;entity_ids:number[]}[]}
/** Conservative clipping evidence for plotted CAD PNGs. A border hit is uncertainty,
 * never a claimed CAD coordinate transform or permission to repair geometry. */
export async function inspectCadImageBorder(path:string){
  const {data,info}=await sharp(path,{limitInputPixels:40_000_000}).flatten({background:'#ffffff'}).removeAlpha().raw().toBuffer({resolveWithObject:true});
  const at=(x:number,y:number)=>Array.from(data.subarray((y*info.width+x)*info.channels,(y*info.width+x)*info.channels+3));
  const corners=[at(0,0),at(info.width-1,0),at(0,info.height-1),at(info.width-1,info.height-1)];
  const background=[0,1,2].map(c=>corners.map(p=>p[c]!).sort((a,b)=>a-b)[1]!);
  const ink=(x:number,y:number)=>at(x,y).some((v,c)=>Math.abs(v-background[c]!)>64);
  let hits=0;
  const band=Math.min(4,Math.floor(Math.min(info.width,info.height)/2));
  for(let offset=0;offset<band;offset++){
    for(let x=0;x<info.width;x++)for(const y of [offset,info.height-1-offset])if(ink(x,y))hits++;
    for(let y=band;y<info.height-band;y++)for(const x of [offset,info.width-1-offset])if(ink(x,y))hits++;
  }
  return {foreground_border_pixels:hits,possible_clipping:hits>0,method:'corner-background contrast; conservative uncertainty, not geometric mapping'};
}

/** Crop source pixels before any display resize or provider-side conversion. */
export async function sheetWindow(png:Buffer, box:[number,number,number,number],turn:0|90|270,zoom:1|3=1){
  const [left,top,width,height]=box;
  const image=sharp(png,{limitInputPixels:64_000_000});
  const meta=await image.metadata();
  if(meta.format!=='png'||![0,90,270].includes(turn)||box.some(v=>!Number.isSafeInteger(v)||v<0)||
    Math.min(width,height)<16||Math.max(width,height)>2048||left+width>meta.width||top+height>meta.height)
    throw Error('INVALID_OCR_WINDOW');
  const crop=await image.extract({left,top,width,height}).flatten({background:'white'}).png().toBuffer();
  const part=sharp(crop).rotate(turn);
  if(zoom===3){
    if(Math.max(width,height)>680)throw Error('INVALID_OCR_WINDOW');
    const rotated=await part.png().toBuffer();
    return sharp(rotated).resize((turn?height:width)*3,(turn?width:height)*3,{kernel:'nearest'}).png().toBuffer();
  }
  return part.png().toBuffer();
}

/** Numbered rows supply layout context for document OCR. Never include any
 * source pixels outside the authorized crops, filenames or candidate strings. */
export async function sheetOcrPage(crops:Buffer[]){
  if(!crops.length||crops.length>12)throw Error('INVALID_OCR_WINDOW');
  const width=1100,height=Math.max(480,180+100*crops.length);
  const parts=await Promise.all(crops.map(async(input,i)=>{
    const {data,info}=await sharp(input,{limitInputPixels:4_200_000})
      .flatten({background:'white'}).resize(850,72,{fit:'inside',kernel:'nearest'}).png().toBuffer({resolveWithObject:true});
    return {input:data,left:192,top:160+i*100-Math.floor(info.height/2)};
  }));
  const indices=crops.map((_,i)=>'<text x="66" y="'+(173+100*i)+'">R'+String(i+1).padStart(2,'0')+':</text>').join('');
  const layout=Buffer.from('<svg xmlns="http://www.w3.org/2000/svg" width="'+width+'" height="'+height+
    '"><rect width="100%" height="100%" fill="white"/><g font-family="Arial,sans-serif" fill="black" font-size="38">'+
    '<text x="66" y="76" font-size="44">CAD NOTES</text>'+indices+'</g></svg>');
  return sharp(layout).composite(parts).png().toBuffer();
}

/** Low-bandwidth layout classification only. Geometry and review use the source. */
export function sheetOverview(input:Buffer,edge:896|2304=896){
  return sharp(input,{limitInputPixels:64_000_000})
    .resize(edge,edge,{fit:'inside',withoutEnlargement:true}).png().toBuffer();
}
export async function prepareImageView(root: string, path: string, view: ImageView = {}) {
  const source = await readReferenceImage(root, path);
  const crop = view.crop ?? { left: 0, top: 0, width: source.width, height: source.height };
  const rotation = view.rotation ?? 0;
  const scale=view.display_scale??1;
  if (!Number.isSafeInteger(scale)||scale<1||scale>8||crop.width*crop.height*scale*scale>40_000_000||![0, 90, 180, 270].includes(rotation) || Object.values(crop).some(value => !Number.isSafeInteger(value))
    || crop.left < 0 || crop.top < 0 || crop.width <= 0 || crop.height <= 0
    || crop.left + crop.width > source.width || crop.top + crop.height > source.height)
    throw new ConfigError('Invalid original-pixel crop or rotation');
  // Explicit pixel coordinates: ignore EXIF orientation here, strip metadata on output.
  const metadata = await sharp(source.data).metadata();
  let pipeline=sharp(source.data, { limitInputPixels: 40_000_000 }).extract(crop);
  if(rotation!==0){
    // Materialize the original-pixel crop, then its orthogonal rotation,
    // before resize. A combined extract/rotate/resize pipeline can optimize
    // the coordinate stages and select blank pixels at the global offset.
    const cropped=await pipeline.png().toBuffer();
    const rotated=await sharp(cropped,{limitInputPixels:40_000_000}).rotate(rotation).png().toBuffer();
    pipeline=sharp(rotated,{limitInputPixels:40_000_000});
  }
  if(scale!==1)pipeline=pipeline.resize((rotation%180?crop.height:crop.width)*scale,(rotation%180?crop.width:crop.height)*scale,{kernel:'nearest'});
  const transformed = await pipeline.png().toBuffer({ resolveWithObject: true });
  const { left: x, top: y, width: w, height: h } = crop;
  const matrix = rotation === 0 ? [1, 0, x, 0, 1, y] : rotation === 90 ? [0, 1, x, -1, 0, y + h]
    : rotation === 180 ? [-1, 0, x + w, 0, -1, y + h] : [0, -1, x + w, 1, 0, y];
  return { data: transformed.data, mediaType: 'image/png' as const,
    audit: { preparation_revision:IMAGE_VIEW_PREPARATION,source_sha256: createHash('sha256').update(source.data).digest('hex'),
      source_width: source.width, source_height: source.height, source_media_type: source.mediaType,
      exif_orientation: metadata.orientation ?? null, orientation_policy: 'explicit-pixel-rotation',
      crop, rotation, view_width: transformed.info.width, view_height: transformed.info.height,
      view_sha256: createHash('sha256').update(transformed.data).digest('hex'),
      ...(scale!==1?{display_enlargement:{scale,kernel:'nearest' as const,new_source_information:false}}:{}),
      view_to_source: matrix.map((v,i)=>i===2||i===5?v:v/scale), coordinates: 'continuous pixel edges, top-left origin' } };
}

export function attachmentToSource(viewMatrix: readonly number[], viewWidth: number, viewHeight: number,
  attachmentWidth: number, attachmentHeight: number) {
  return [viewMatrix[0]! * viewWidth / attachmentWidth, viewMatrix[1]! * viewHeight / attachmentHeight, viewMatrix[2]!,
    viewMatrix[3]! * viewWidth / attachmentWidth, viewMatrix[4]! * viewHeight / attachmentHeight, viewMatrix[5]!];
}
