import type {VisualReview} from '@cader/config';
/** Exact empty native-export diagnostics. This can only produce FAIL. */
export function paletteOnlyNativeWmf(raw:Buffer):boolean{
 if(raw.length<46||raw.readUInt32LE(0)!==0x9ac6cdd7||raw.readUInt16LE(24)!==9||22+raw.readUInt32LE(28)*2!==raw.length)return false;
 let checksum=0;for(let i=0;i<20;i+=2)checksum^=raw.readUInt16LE(i);if(checksum!==raw.readUInt16LE(20))return false;
 const allowed=new Set([0x103,0x20b,0x20c,0xf7,0x234,0x35]);let offset=40;
 while(offset+6<=raw.length){const words=raw.readUInt32LE(offset),fn=raw.readUInt16LE(offset+4);if(words<3||offset+words*2>raw.length)return false;offset+=words*2;if(fn===0)return words===3&&offset===raw.length;if(!allowed.has(fn))return false;}
 return false;
}

/** No positive model verdict is substituted. Actual empty selected pixels are
 * conservative negative visibility evidence for the declared present targets. */
export function emptyNativeVisibilityFailure(scope:any,entities:any[],requirements:any[],ids:number[]){
 if(new Set(ids).size!==ids.length||entities.filter(e=>!e.expected_absent).length!==ids.length||scope?.geometry_only!==true||scope.mode==='source-gap-batch'||!ids.length||ids.some(id=>!entities.some(e=>e.object_id===id&&!e.expected_absent)))throw Error('CAD_EMPTY_NATIVE_NEGATIVE_SCOPE_INVALID');
 const geometry_checks=entities.flatMap(e=>e.expected_absent?[{entity_id:e.object_id,check:'expected_absence',status:'uncertain',evidence:'This negative selected-export observation does not independently recheck deleted targets.'}]:[{entity_id:e.object_id,check:'primitive_visibility',status:'fail',evidence:'The bound actual Native WMF selection contains no paint operations and its actual raster is empty; visibility is NOT established.'},...typeof e.text_string==='string'?[{entity_id:e.object_id,check:'text_readability',status:'fail',evidence:'No selected text ink is visible in this actual export; its Native literal is not readability proof.'}]:[]]);
 const structured:VisualReview={verdict:'fail' as const,defects:[{type:'primitive_not_visible',severity:'major' as const,location:'Bound selected Native export',entity_ids:[...ids],evidence:'Actual Native selection and restored capture receipt are bound, but no drawing records or foreground pixels were exported.',suggestion:'Inspect the actual original source and current Native text/geometry; preserve this failed observation and all source/Native/visual gates.'}],checklist:requirements.map(r=>({requirement_id:r.id,status:'fail' as const,evidence:'Required target visibility is not established by the empty actual selected export.'})),uncertainties:[]};return {structured,scope_report:{scope_id:scope.id,checked_entity_ids:entities.map(e=>e.object_id),geometry_checks}};
}
