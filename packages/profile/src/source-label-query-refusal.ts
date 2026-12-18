/** Expected rejections of an optional readonly label hypothesis. These
 * never authorize a candidate, waive a source gate or release unknown CAD. */
export function isSourceLabelHypothesisRefusal(error:unknown){
 return error instanceof Error&&new Set([
  'SOURCE_LABEL_CANDIDATE_INVALID','SOURCE_LABEL_OWNED_PATH_REQUIRED',
  'SOURCE_LABEL_PATH_OUTSIDE_BOX','SOURCE_LABEL_CROSS_OWNER_VIEW_REQUIRED',
  'SOURCE_LABEL_OUTSIDE_REPAIR_SCOPE','SOURCE_LABEL_GROUP_CAPACITY_OR_INCOMPLETE',
  'SOURCE_LABEL_SCOPE_INVALID','SOURCE_LABEL_GROUP_INCOMPLETE',
  'SOURCE_LABEL_TARGET_OUTSIDE_OWNER_VIEW','SOURCE_LABEL_TARGET_OWNER_INVALID',
  'SOURCE_LABEL_EXPLICIT_GRAPHIC_PROTECTED',
 ]).has(error.message);
}
