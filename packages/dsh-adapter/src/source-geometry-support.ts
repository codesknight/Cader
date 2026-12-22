import {validSymbol, type SymbolHypothesis} from './drawing-priors.js';
import {validStructure, type StructureObservation} from './source-structure.js';
import type { PixelBox, ReferenceIndex, SourceItem } from './reference-index.js';
import type {SourceGeometryClassification} from './source-geometry-observation.js';
export interface SourceFrameTargetInput {
 contract:'source-user-frame-target/1';confirmations:SourceGeometryClassification[];
 frames:{item_id:string;confirmation_id:string;bounds:PixelBox;width:number}[];
}
export interface SourceFrameTargetReport extends Omit<SourceFrameTargetInput,'contract'> {
 contract:'source-confirmed-frame-target/1';eligible:boolean;added_pixels:number;raw_source_pixels:number;
 witnesses:{item_id:string;corner_max_distance:number;edge_support:number[];measured_width:number;width_supported:boolean;anchored:boolean}[];
 quality_accepted:false;
}
type Point = [
    number,
    number
];
export type SourceGeometryPrimitive = {
    kind: 'line';
    start: Point;
    end: Point;
    width?: number;
} | {
    kind: 'rectangle';
    bounds: PixelBox;
    width?: number;
} | {
    kind: 'circle';
    center: Point;
    radius: number;
    width?: number;
} | {
    kind: 'arc';
    center: Point;
    radius: number;
    start_degrees: number;
    sweep_degrees: number;
    width?: number;
} | {
    kind: 'polyline';
    points: Point[];
    closed: boolean;
    width?: number;
};
/** A named endpoint in the exact freshly queried geometry group, not a pixel. */
export type SourceGeometryPortReference = { protected_port: number };
export type SourceGeometryInputPrimitive = Exclude<SourceGeometryPrimitive, { kind: 'line' | 'polyline' }>
    | { kind: 'line'; start: Point | SourceGeometryPortReference; end: Point | SourceGeometryPortReference; width?: number }
    | { kind: 'polyline'; points: (Point | SourceGeometryPortReference)[]; closed: boolean; width?: number };
export interface SourceGeometryProposal {
    group_ref: string;
    bounds: PixelBox;
    shapes: SourceGeometryInputPrimitive[];
    coordinate_space?: 'source-pixels' | 'group-normalized';
    preserve_ids?: string[];
}
export interface SourceGeometryPort {
    side: 'top' | 'bottom' | 'left' | 'right';
    coordinate: number;
}
export interface SourceGeometryTopology {
    components: number;
    holes: number;
    ports: SourceGeometryPort[];
    port_groups: number[][];
}
export interface SourceGeometrySupportReport {
    frame_completion?:SourceFrameTargetReport;
    method: 'source-geometry-candidate-support/1';
    source_sha256: string;
    input_sha256: string;
    bounds: PixelBox;
    proposed_item_ids: string[];
    geometry_supported: boolean;
    source_blank: boolean;
    source_pixels: number;
    proposal_pixels: number;
    missing_pixels: number;
    unexplained_pixels: number;
    source_topology: SourceGeometryTopology;
    proposal_topology: SourceGeometryTopology;
    ports_match: boolean;
    port_groups_match: boolean;
    protected_ports_match: boolean;
    topology_diagnostics?: {
        contract:'source-geometry-topology-diagnostics/1';
        failure_reasons:string[];
        coordinate_system:'original-source-pixels; half-open crop';
        sample_limit:16;
        raster_voids?: {
            contract:'source-geometry-raster-voids/1';
            source:{count:number;samples:{bounds:PixelBox;pixels:number;raster_seed:Point}[];truncated:boolean};
            proposal:{count:number;samples:{bounds:PixelBox;pixels:number;raster_seed:Point}[];truncated:boolean};
            not_source_approval:true;scope:string;
        };
        missing_source_contacts:{count:number;samples:(SourceGeometryPort&{raster_contact:Point})[]};
        unexpected_proposal_contacts:{count:number;samples:(SourceGeometryPort&{raster_contact:Point})[]};
        ambiguous_contacts:{count:number;samples:(SourceGeometryPort&{raster_contact:Point})[]};
        protected_ports_observed_in_source:boolean;
        not_source_approval:true;scope:string;
    };
    coverage_diagnostics?: {
        contract: 'source-geometry-coverage-diagnostics/1';
        coordinate_system: 'original-source-pixels';
        tolerance_pixels: 1;
        sample_limit: 16;
        missing: {count: number; allowed: number; samples: Point[]; truncated: boolean};
        unexplained: {count: number; allowed: number; samples: Point[]; truncated: boolean};
        not_source_approval: true;
    };
    symbol_hypothesis?: SymbolHypothesis;
    structure_hypothesis?: StructureObservation;
    structure_regions?: PixelBox[][];
    source_observations?: {contract:'source-axis-observations/1';coordinate_system:'original-source-pixels';min_run_pixels:number;truncated:boolean;runs:{axis:'horizontal'|'vertical';start:Point;end:Point;thickness:number;pixels:number;effective_ink_width?:number}[];not_source_approval:true};
    source_circle_observations?: {
        contract:'source-circle-observations/1';coordinate_system:'original-source-pixels';sample_count:256;
        detected_count:number;evaluated_count:number;measured_count:number;truncated:boolean;
        candidates:{center:Point;radius:number;effective_ink_width:number;observable_angles:number;
            supported_angles:number;support_fraction:number;fit_residual_pixels:number;extent_inside_bounds:boolean}[];
        not_source_approval:true;meaning:string;
    };
    ink_fidelity?: {contract:'source-grayscale-ink-mass/1';source_mass:number;proposal_mass:number;ratio:number|null;interior_margin:number;supersampling:16;matched:boolean;not_source_approval:true};
    path_checks: {
        id: string;
        source_supported: boolean;
        rendered_pixels: number;
        unexplained_pixels: number;
        width_envelope_pixels: number;
        width_envelope_unexplained_pixels: number;
    }[];
    quality_accepted: false;
    semantics: 'not_verified';
}
export interface SourceGeometrySupportInput {
    known_structure_keys?: string[];
    frame_completion?:SourceFrameTargetInput;
    observations_only?:true;
    source: ReferenceIndex['source'];
    bounds: PixelBox;
    items: SourceItem[];
    outside: Extract<SourceItem, {
        kind: 'path';
    }>[];
    ports: SourceGeometryPort[];
    context_sha256: string;
}
const same = (a: unknown, b: unknown) => JSON.stringify(a) === JSON.stringify(b);
const near = (a: SourceGeometryPort, b: SourceGeometryPort) => a.side === b.side && Math.abs(a.coordinate - b.coordinate) <= 1.5;
/** Shared by proposal and final residual readers. No target may appear without
 * the exact host-selected receipt and frame definitions in its hashed input. */
export function assertSourceFrameTargetReport(value:unknown,input:SourceFrameTargetInput,source:ReferenceIndex['source']):asserts value is SourceFrameTargetReport{
 const f=value as SourceFrameTargetReport,integer=(n:unknown)=>Number.isSafeInteger(n)&&Number(n)>=0;
 if(!f||f.contract!=='source-confirmed-frame-target/1'||!same(f.confirmations,input.confirmations)||!same(f.frames,input.frames)||f.quality_accepted!==false||typeof f.eligible!=='boolean'||!integer(f.added_pixels)||!integer(f.raw_source_pixels)||f.added_pixels>source.width*source.height||f.raw_source_pixels>source.width*source.height||!Array.isArray(f.witnesses)||f.witnesses.length!==input.frames.length)throw Error('SOURCE_FRAME_TARGET_REPORT_INVALID');
 for(const [i,w]of f.witnesses.entries()){
  const frame=input.frames[i]!,width=w?.measured_width;
  if(!w||w.item_id!==frame.item_id||typeof w.anchored!=='boolean'||typeof w.width_supported!=='boolean'||!Number.isFinite(w.corner_max_distance)||w.corner_max_distance<0||!Number.isFinite(width)||width<0||!Array.isArray(w.edge_support)||w.edge_support.length!==4||w.edge_support.some(v=>!Number.isFinite(v)||v<0||v>1)||w.width_supported!==(width>0&&frame.width>=width*.6&&frame.width<=width*1.35+.1)||w.anchored!==(w.width_supported&&w.corner_max_distance<=2.5&&w.edge_support.filter(v=>v>=.5).length>=3&&w.edge_support.reduce((a,b)=>a+b,0)/4>=.55))throw Error('SOURCE_FRAME_TARGET_REPORT_INVALID');
 }
 if(f.eligible!==f.witnesses.every(w=>w.anchored)||!f.eligible&&f.added_pixels!==0)throw Error('SOURCE_FRAME_TARGET_REPORT_INVALID');
}
/** Validate the host worker's proposal evidence, never turn it into a CAD or
 * semantic verdict. Exact source and input hashes are checked by its runner. */
export function parseSourceGeometrySupport(value: unknown, input: SourceGeometrySupportInput): SourceGeometrySupportReport {
    const r = value as SourceGeometrySupportReport, b = input.bounds, area = (b[2] - b[0]) * (b[3] - b[1]), integer = (n: unknown) => Number.isSafeInteger(n) && Number(n) >= 0;
    const groups = (t: SourceGeometryTopology) => Array.isArray(t.port_groups) && t.port_groups.length <= t.ports.length && t.port_groups.every(g => Array.isArray(g) && g.length > 0 && g.every(n => Number.isSafeInteger(n) && n >= 0 && n < t.ports.length)) && same(t.port_groups.flat().sort((a, b) => a - b), t.ports.map((_, i) => i));
    const topology = (t: SourceGeometryTopology) => t && integer(t.components) && integer(t.holes) && Array.isArray(t.ports) && t.ports.length <= 2048 && t.ports.every(p => ['top', 'bottom', 'left', 'right'].includes(p.side) && Number.isFinite(p.coordinate) && p.coordinate >= b[p.side === 'top' || p.side === 'bottom' ? 0 : 1] && p.coordinate <= b[p.side === 'top' || p.side === 'bottom' ? 2 : 3]) && groups(t);
    if(input.frame_completion){assertSourceFrameTargetReport(r?.frame_completion,input.frame_completion,input.source);if(r.geometry_supported&&!r.frame_completion!.eligible)throw Error('SOURCE_FRAME_TARGET_REPORT_INVALID');}
    else if(r?.frame_completion!==undefined)throw Error('SOURCE_FRAME_TARGET_UNREQUESTED');
    if (!r || r.method !== 'source-geometry-candidate-support/1' || r.source_sha256 !== input.source.sha256 || !same(r.bounds, b) || !same(r.proposed_item_ids, input.items.map(i => i.id)) || r.quality_accepted !== false || r.semantics !== 'not_verified' || typeof r.geometry_supported !== 'boolean' || typeof r.source_blank !== 'boolean' || r.source_blank !== (r.source_pixels === 0) || ![r.source_pixels, r.proposal_pixels, r.missing_pixels, r.unexplained_pixels].every(integer) || r.source_pixels > area || r.proposal_pixels > area || r.missing_pixels > r.source_pixels || r.unexplained_pixels > r.proposal_pixels || !topology(r.source_topology) || !topology(r.proposal_topology) || !Array.isArray(r.path_checks) || r.path_checks.length !== input.items.length || r.path_checks.some((c, i) => c.id !== input.items[i]!.id || typeof c.source_supported !== 'boolean' || ![c.rendered_pixels, c.unexplained_pixels, c.width_envelope_pixels, c.width_envelope_unexplained_pixels].every(integer)))
        throw Error('SOURCE_GEOMETRY_SUPPORT_REPORT_INVALID');
    if (r.coverage_diagnostics !== undefined) {
        const d = r.coverage_diagnostics;
        const locations = (row: typeof d.missing, count: number, allowed: number) => {
            if (!row || row.count !== count || row.allowed !== allowed || row.truncated !== (count > 16) ||
                !Array.isArray(row.samples) || row.samples.length !== Math.min(count, 16)) return false;
            let previous = -1;
            for (const point of row.samples) {
                if (!Array.isArray(point) || point.length !== 2 || !point.every(Number.isSafeInteger) ||
                    point[0] < b[0] || point[0] >= b[2] || point[1] < b[1] || point[1] >= b[3]) return false;
                const ordinal = (point[1] - b[1]) * (b[2] - b[0]) + point[0] - b[0];
                if (ordinal <= previous) return false;
                previous = ordinal;
            }
            return true;
        };
        if (!d || d.contract !== 'source-geometry-coverage-diagnostics/1' ||
            d.coordinate_system !== 'original-source-pixels' || d.tolerance_pixels !== 1 ||
            d.sample_limit !== 16 || d.not_source_approval !== true ||
            !locations(d.missing, r.missing_pixels, Math.max(1, Math.floor(r.source_pixels * .015))) ||
            !locations(d.unexplained, r.unexplained_pixels, Math.max(1, Math.floor(r.proposal_pixels * .01)))) {
            throw Error('SOURCE_GEOMETRY_COVERAGE_DIAGNOSTICS_INVALID');
        }
    }
    if(r.structure_regions!==undefined){
        const groups=r.structure_regions, occupied:PixelBox[]=[];
        const invalid=()=>Error('SOURCE_STRUCTURE_REGIONS_INVALID');
        if(!input.observations_only || input.items.length || r.geometry_supported || !Array.isArray(groups) ||
            !groups.length || groups.length>8)throw invalid();
        for(const group of groups){
            if(!Array.isArray(group) || !group.length || group.length+occupied.length>8)throw invalid();
            for(const box of group){
                if(!Array.isArray(box)||box.length!==4||!box.every(Number.isSafeInteger))throw invalid();
                const [x,y,u,v]=box;
                if(x<b[0] || y<b[1] || u>b[2] || v>b[3] || u-x<12 || v-y<12 ||
                    occupied.some(([l,t,a,d])=>x<a && y<d && u>l && v>t))throw invalid();
                occupied.push(box);
            }
        }
    }
    if (r.structure_hypothesis!==undefined && (!input.observations_only || input.items.length ||
        r.geometry_supported || !r.source_topology.ports.length ||
        !validStructure(r.structure_hypothesis,input))) {
        throw Error('SOURCE_STRUCTURE_HYPOTHESIS_INVALID');
    }
    if (r.symbol_hypothesis!==undefined && (!input.observations_only || input.items.length ||
        r.geometry_supported || !validSymbol(r.symbol_hypothesis,b))) {
        throw Error('SOURCE_SYMBOL_HYPOTHESIS_INVALID');
    }
    if(r.source_observations!==undefined){
        const m=r.source_observations,point=(p:Point)=>Array.isArray(p)&&p.length===2&&p.every(Number.isFinite)&&p[0]>=b[0]&&p[0]<b[2]&&p[1]>=b[1]&&p[1]<b[3];
        if(!m||m.contract!=='source-axis-observations/1'||m.coordinate_system!=='original-source-pixels'||m.not_source_approval!==true||!Number.isSafeInteger(m.min_run_pixels)||m.min_run_pixels<3||m.min_run_pixels>11||typeof m.truncated!=='boolean'||!Array.isArray(m.runs)||m.runs.length>64||m.runs.some(v=>!['horizontal','vertical'].includes(v.axis)||!point(v.start)||!point(v.end)||!Number.isSafeInteger(v.thickness)||v.thickness<1||v.thickness>Math.max(b[2]-b[0],b[3]-b[1])||!integer(v.pixels)||v.pixels>area||v.pixels===0||(v.axis==='horizontal'?(v.start[1]!==v.end[1]||v.end[0]-v.start[0]+1<m.min_run_pixels):(v.start[0]!==v.end[0]||v.end[1]-v.start[1]+1<m.min_run_pixels))))throw Error('SOURCE_GEOMETRY_OBSERVATIONS_INVALID');
        if(m.runs.some(v=>v.effective_ink_width!==undefined&&(!Number.isFinite(v.effective_ink_width)||v.effective_ink_width<=0||v.effective_ink_width>v.thickness)))throw Error('SOURCE_GEOMETRY_EFFECTIVE_WIDTH_INVALID');
    }
    if(r.source_circle_observations!==undefined){
        const m=r.source_circle_observations,positive=(n:unknown)=>typeof n==='number'&&Number.isFinite(n)&&n>0;
        if(!input.observations_only||input.items.length||r.geometry_supported||!m||m.contract!=='source-circle-observations/1'||m.coordinate_system!=='original-source-pixels'||m.sample_count!==256||m.not_source_approval!==true||typeof m.meaning!=='string'||!m.meaning||!integer(m.detected_count)||!integer(m.evaluated_count)||m.evaluated_count!==Math.min(64,m.detected_count)||!integer(m.measured_count)||m.measured_count>m.evaluated_count||!Array.isArray(m.candidates)||m.candidates.length!==Math.min(16,m.measured_count)||m.truncated!==(m.detected_count>m.evaluated_count||m.measured_count>m.candidates.length))throw Error('SOURCE_CIRCLE_OBSERVATIONS_INVALID');
        for(const c of m.candidates){
            if(!c||!Array.isArray(c.center)||c.center.length!==2||!c.center.every(Number.isFinite)||c.center[0]<b[0]||c.center[0]>=b[2]||c.center[1]<b[1]||c.center[1]>=b[3]||!positive(c.radius)||c.radius>Math.max(b[2]-b[0],b[3]-b[1])||!positive(c.effective_ink_width)||c.effective_ink_width<.25||c.effective_ink_width>20||!integer(c.observable_angles)||c.observable_angles<1||c.observable_angles>256||!integer(c.supported_angles)||c.supported_angles>c.observable_angles||!Number.isFinite(c.support_fraction)||Math.abs(c.support_fraction-c.supported_angles/c.observable_angles)>1e-9||!Number.isFinite(c.fit_residual_pixels)||c.fit_residual_pixels<0||c.fit_residual_pixels>3||c.extent_inside_bounds!==(c.center[0]-c.radius>=b[0]&&c.center[0]+c.radius<b[2]&&c.center[1]-c.radius>=b[1]&&c.center[1]+c.radius<b[3]))throw Error('SOURCE_CIRCLE_OBSERVATIONS_INVALID');
        }
    }
    if(r.ink_fidelity!==undefined){const f=r.ink_fidelity,finite=(n:unknown)=>typeof n==='number'&&Number.isFinite(n)&&n>=0&&n<=area;
        if(!f||f.contract!=='source-grayscale-ink-mass/1'||f.not_source_approval!==true||f.supersampling!==16||!finite(f.source_mass)||!finite(f.proposal_mass)||!integer(f.interior_margin)||f.interior_margin*2>=Math.min(b[2]-b[0],b[3]-b[1])||typeof f.matched!=='boolean'||(f.source_mass===0?f.ratio!==null:typeof f.ratio!=='number'||!Number.isFinite(f.ratio)||Math.abs(f.ratio-f.proposal_mass/f.source_mass)>1e-9)||f.matched!==(f.ratio!==null&&f.ratio>=.7&&f.ratio<=1.35)||r.geometry_supported&&!f.matched)throw Error('SOURCE_GEOMETRY_INK_FIDELITY_INVALID');
    }
    const a = r.source_topology.ports, z = r.proposal_topology.ports, ports = a.length === z.length && a.every(p => z.filter(q => near(p, q)).length === 1) && z.every(q => a.filter(p => near(p, q)).length === 1), protectedPorts = input.ports.every(p => a.some(q => near(p, q)));
    const canonical = (g: number[][]) => g.map(r => [...r].sort((a, b) => a - b)).sort((a, b) => a[0]! - b[0]!);
    const mapping = z.map(q => a.findIndex(p => near(p, q))), portGroups = ports && same(canonical(r.source_topology.port_groups), canonical(r.proposal_topology.port_groups.map(g => g.map(i => mapping[i]!))));
    if (r.port_groups_match !== portGroups)
        throw Error('SOURCE_GEOMETRY_SUPPORT_CONNECTIONS_INVALID');
    if (r.ports_match !== ports || r.protected_ports_match !== protectedPorts)
        throw Error('SOURCE_GEOMETRY_SUPPORT_PORTS_INVALID');
    if(r.topology_diagnostics!==undefined){
        const d=r.topology_diagnostics,missing=a.filter(p=>!z.some(q=>near(p,q))),extra=z.filter(q=>!a.some(p=>near(p,q))),ambiguous=[...a.filter(p=>z.filter(q=>near(p,q)).length>1),...z.filter(q=>a.filter(p=>near(p,q)).length>1)];
        const contact=(p:SourceGeometryPort)=>({...p,raster_contact:p.side==='top'?[p.coordinate,b[1]]:p.side==='bottom'?[p.coordinate,b[3]-1]:p.side==='left'?[b[0],p.coordinate]:[b[2]-1,p.coordinate]});
        const reasons: [string,boolean][]=[['MISSING_BOUNDARY_CONTACT',missing.length>0],['UNEXPECTED_BOUNDARY_CONTACT',extra.length>0],['AMBIGUOUS_BOUNDARY_CONTACT',ambiguous.length>0],['BOUNDARY_CONNECTIVITY_CHANGED',ports&&!portGroups],['COMPONENT_COUNT_CHANGED',r.source_topology.components!==r.proposal_topology.components],['HOLE_COUNT_CHANGED',r.source_topology.holes!==r.proposal_topology.holes],['SOURCE_INK_MISSING',r.missing_pixels>Math.max(1,Math.floor(r.source_pixels*.015))],['PROPOSAL_INK_UNEXPLAINED',r.unexplained_pixels>Math.max(1,Math.floor(r.proposal_pixels*.01))],['PROTECTED_CONTACT_NOT_OBSERVED_IN_SOURCE',!protectedPorts],['FRAME_TARGET_UNSUPPORTED',r.frame_completion!==undefined&&!r.frame_completion.eligible],['PATH_SOURCE_SUPPORT_FAILED',r.path_checks.some(c=>!c.source_supported||c.width_envelope_unexplained_pixels>Math.max(1,Math.floor(c.width_envelope_pixels*.01)))]];
        const sample=(row:{count:number;samples:unknown[]},expected:SourceGeometryPort[])=>row?.count===expected.length&&same(row.samples,expected.slice(0,16).map(contact));
        if(!d||d.contract!=='source-geometry-topology-diagnostics/1'||d.coordinate_system!=='original-source-pixels; half-open crop'||d.sample_limit!==16||d.not_source_approval!==true||d.protected_ports_observed_in_source!==protectedPorts||typeof d.scope!=='string'||!d.scope.length||d.scope.length>2000||!same(d.failure_reasons,reasons.filter(([,failed])=>failed).map(([code])=>code))||!sample(d.missing_source_contacts,missing)||!sample(d.unexpected_proposal_contacts,extra)||!sample(d.ambiguous_contacts,ambiguous))throw Error('SOURCE_GEOMETRY_TOPOLOGY_DIAGNOSTICS_INVALID');
        if(d.raster_voids!==undefined){
            const v=d.raster_voids;
            const row=(r:typeof v.source,expected:number)=>{
                if(!r||r.count!==expected||!Array.isArray(r.samples)||r.samples.length!==Math.min(16,expected)||r.truncated!==(expected>16))return false;
                const seeds=new Set<string>();let prior:number[]|undefined;
                for(const s of r.samples){
                    if(!s||!Array.isArray(s.bounds)||s.bounds.length!==4||!s.bounds.every(Number.isSafeInteger))return false;
                    const box=s.bounds;
                    if(box[0]<=b[0]||box[1]<=b[1]||box[2]>=b[2]||box[3]>=b[3]||box[2]<=box[0]||box[3]<=box[1]||!integer(s.pixels)||s.pixels<1||s.pixels>(box[2]-box[0])*(box[3]-box[1])||!Array.isArray(s.raster_seed)||s.raster_seed.length!==2||!s.raster_seed.every(Number.isSafeInteger)||s.raster_seed[0]<box[0]||s.raster_seed[0]>=box[2]||s.raster_seed[1]<box[1]||s.raster_seed[1]>=box[3])return false;
                    const seed=JSON.stringify(s.raster_seed),order=[s.pixels,box[0],box[1]];
                    if(seeds.has(seed))return false;
                    if(prior){const changed=order.findIndex((n,i)=>n!==prior![i]);if(changed>=0&&order[changed]!<prior[changed]!)return false;}
                    seeds.add(seed);prior=order;
                }
                return true;
            };
            if(!v||v.contract!=='source-geometry-raster-voids/1'||v.not_source_approval!==true||typeof v.scope!=='string'||!v.scope.length||v.scope.length>2000||!row(v.source,r.source_topology.holes)||!row(v.proposal,r.proposal_topology.holes))throw Error('SOURCE_GEOMETRY_RASTER_VOIDS_INVALID');
        }
    }
    const supported = r.missing_pixels <= Math.max(1, Math.floor(r.source_pixels * .015)) && r.unexplained_pixels <= Math.max(1, Math.floor(r.proposal_pixels * .01)) && r.source_topology.components === r.proposal_topology.components && r.source_topology.holes === r.proposal_topology.holes && ports && portGroups && protectedPorts && r.path_checks.every(c => c.source_supported && c.width_envelope_unexplained_pixels <= Math.max(1, Math.floor(c.width_envelope_pixels * .01)));
    if (r.geometry_supported && !supported)
        throw Error('SOURCE_GEOMETRY_FALSE_SUPPORT');
    return r;
}
