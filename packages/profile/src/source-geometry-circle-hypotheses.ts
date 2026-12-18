import type {SourceGeometrySupportReport} from '@cader/dsh-adapter';
import type {SourceGeometryGroup} from './source-geometry-group.js';
import {MAX_SOURCE_GEOMETRY_SHAPES} from './source-geometry-primitives.js';

/** Optional complete circular-ink hypotheses. No port snapping, classification
 * or selected plan: rejected/partial measurements remain explicit diagnostics. */
export function sourceGeometryCircleHypotheses(group:Pick<SourceGeometryGroup,'group_ref'|'source_sha256'|'bounds'>,observations:SourceGeometrySupportReport['source_circle_observations']){
 const candidates=observations?.candidates??[],bounds=group.bounds;
 const hypotheses:{observation_index:number;shape:{kind:'circle';center:[number,number];radius:number;width:number};support_fraction:number;fit_residual_pixels:number}[]=[];
 const omitted:{observation_index:number;reason:string}[]=[];
 for(const [i,c]of candidates.entries()){
  const finite=Array.isArray(c.center)&&c.center.length===2&&c.center.every(Number.isFinite)&&Number.isFinite(c.radius)&&c.radius>0;
  const inside=finite&&c.extent_inside_bounds&&c.center[0]-c.radius>=bounds[0]&&c.center[0]+c.radius<bounds[2]&&c.center[1]-c.radius>=bounds[1]&&c.center[1]+c.radius<bounds[3];
  const reason=!finite?'INVALID_CIRCLE_MEASUREMENT':!inside?'FULL_CIRCLE_EXTENT_OUTSIDE_QUERIED_BOUNDS':!Number.isFinite(c.effective_ink_width)||c.effective_ink_width<.25||c.effective_ink_width>20?'EFFECTIVE_WIDTH_UNAVAILABLE_OR_OUTSIDE_LIMIT':!Number.isFinite(c.support_fraction)||c.support_fraction<.85||c.support_fraction>1||!Number.isSafeInteger(c.observable_angles)||c.observable_angles<256*.65||c.observable_angles>256||!Number.isFinite(c.fit_residual_pixels)||c.fit_residual_pixels<0||c.fit_residual_pixels>3?'INSUFFICIENT_OBSERVED_CIRCULAR_INK':hypotheses.length>=MAX_SOURCE_GEOMETRY_SHAPES?'HYPOTHESIS_LIMIT':undefined;
  if(reason){omitted.push({observation_index:i,reason});continue;}
  hypotheses.push({observation_index:i,shape:{kind:'circle',center:[...c.center],radius:c.radius,width:c.effective_ink_width},support_fraction:c.support_fraction,fit_residual_pixels:c.fit_residual_pixels});
 }
 return {contract:'source-measured-circle-hypotheses/1' as const,source_sha256:group.source_sha256,group_ref:group.group_ref,bounds:[...bounds],coordinate_space:'source-pixels' as const,hypotheses,observed_candidate_count:candidates.length,offered_count:hypotheses.length,omitted,source_observations_truncated:observations?.truncated??false,complete_drawing_plan:false,read_only:true,native_writes_dispatched:0,quality_accepted:false,
  meaning:'Optional unclassified circular-ink measurements, not a symbol/glyph classification or selected complete plan. Copy selected measured positions/radii/widths without snapping or clamping. An out-of-box circle needs a separately permitted complete query, not an enlarged old certificate. Other strokes, curves and circles may be absent. Complete membership, source coverage/grayscale/topology/roles, Native, permissions, budget and actual visual gates remain mandatory.'};
}
