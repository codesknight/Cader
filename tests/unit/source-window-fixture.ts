/** Deterministic capture metadata only. Never evidence of actual CAD. */
export function fixtureWindowEvidence(scope:any){
 return {sha256:'c'.repeat(64),width:2560,height:1440,view_request:scope.view,view_evidence:{configuration_verified:true,projection:'WCS_XY_TOP',world_window:scope.view.world_window},capture_receipt:{stage:'complete',restoration_verified:true,cleanup_verified:true,mutation_uncertain:false}};
}
