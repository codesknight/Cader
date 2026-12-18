import {assertToolArguments} from './tool-validation.js';
import type {CaptureReceipt} from './capture-evidence.js';
const pair={type:'array',minItems:2,maxItems:2,items:{type:'number'}};
const paperSchema={name:'observed_plot_paper',parameters:{oneOf:[
 {type:'object',additionalProperties:false,properties:{observed:{const:false},reason:{type:'string'}},required:['observed','reason']},
 {type:'object',additionalProperties:false,properties:{observed:{const:true},verified_after_plot:{const:true},paper_size:pair,paper_margins:{type:'array',minItems:2,maxItems:2,items:pair},paper_units:{type:'integer',minimum:0,maximum:2},plot_origin:pair,configuration:{type:'object',additionalProperties:false,properties:{ConfigName:{type:'string'},CanonicalMediaName:{type:'string'},PlotType:{type:'integer'},PlotRotation:{type:'integer'},UseStandardScale:{type:'boolean'},StandardScale:{type:'integer'},CenterPlot:{type:'boolean'},window:{type:'array',minItems:2,maxItems:2,items:pair},custom_scale:pair},required:['ConfigName','CanonicalMediaName','PlotType','PlotRotation','UseStandardScale','StandardScale','CenterPlot','window','custom_scale']}},required:['observed','verified_after_plot','paper_size','paper_margins','paper_units','plot_origin','configuration']}
]}};

/** Nominal geometric page projection, not pixel/entity ownership. Restrict to
 * observed zero-margin centered fit; unsupported devices retain their raw PNG. */
export function nominalPlotFrame(receipt:CaptureReceipt|undefined,width:number,height:number){
 const view=receipt?.view_evidence,paper=view?.plot_paper as any;
 if(paper===undefined)return;
 assertToolArguments(paperSchema,paper);
 if(!paper.observed)return;
 const c=paper.configuration,world=view!.world_window,dcs=view!.dcs_window as number[][]|null;
 if(receipt!.contract!=='autocad-capture/1'||receipt!.stage!=='complete'||!receipt!.restoration_verified||!receipt!.cleanup_verified||receipt!.mutation_uncertain||view!.configuration_verified!==true||view!.projection!=='WCS_XY_TOP'||!world||!dcs||!Array.isArray(view!.expected_pixels)||view!.expected_pixels[0]!==width||view!.expected_pixels[1]!==height)return;
 if(!Number.isSafeInteger(width)||!Number.isSafeInteger(height)||width<1||height<1||c.ConfigName!=='PublishToWeb PNG.pc3'||c.CanonicalMediaName!==view!.canonical_media||c.PlotType!==4||c.PlotRotation!==0||!c.UseStandardScale||c.StandardScale!==0||!c.CenterPlot||paper.paper_size.some((v:number)=>v<=0)||paper.paper_margins.flat().some((v:number)=>Math.abs(v)>1e-9)||paper.paper_units!==2||Math.abs(paper.paper_size[0]-width)>1e-7||Math.abs(paper.paper_size[1]-height)>1e-7)return;
 const dw=world[2]!-world[0]!,dh=world[3]!-world[1]!;
 if(dw<=0||dh<=0||dcs[1]![0]!<=dcs[0]![0]!||dcs[1]![1]!<=dcs[0]![1]!||Math.abs((dcs[1]![0]!-dcs[0]![0]!)-dw)>1e-7||Math.abs((dcs[1]![1]!-dcs[0]![1]!)-dh)>1e-7||Math.abs(paper.paper_size[0]/paper.paper_size[1]-width/height)>1e-7)return;
 if(JSON.stringify(c.window)!==JSON.stringify(dcs)||c.custom_scale.some((v:number)=>v<=0))return;
 const scale=Math.min(width/dw,height/dh);if(Math.abs(c.custom_scale[0]/c.custom_scale[1]-scale)*Math.max(dw,dh)>1)return;
 const expectedLeft=(width-dw*scale)/2,expectedBottom=(height-dh*scale)/2;
 if(Math.abs(paper.plot_origin[0]-expectedLeft)>1e-6||Math.abs(paper.plot_origin[1]-expectedBottom)>1e-6)return;
 const left=paper.plot_origin[0] as number,top=height-paper.plot_origin[1]-dh*scale,right=left+dw*scale,bottom=height-paper.plot_origin[1];
 const x=Math.max(0,Math.floor(left+1e-9)),y=Math.max(0,Math.floor(top+1e-9)),endX=Math.min(width,Math.ceil(right-1e-9)),endY=Math.min(height,Math.ceil(bottom-1e-9));
 return {basis:'Observed full-bleed PNG media, axis-aligned WCS window and centered scale-to-fit',raw_pixels:[width,height],nominal_pixel_window:[left,top,right,bottom],world_window:[...world],crop:{left:x,top:y,width:endX-x,height:endY-y},pixel_to_world:[1/scale,0,world[0]!-left/scale,0,-1/scale,world[3]!+top/scale],raster_tolerance_pixels:1,entity_pixel_ownership:false,quality_accepted:false};
}
