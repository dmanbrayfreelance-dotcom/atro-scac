// Shared verdict helpers: INCONCLUSIVE and INSUFFICIENT_REFERENCE are "not assessed" and must never
// be rendered as SAFE.
export const isUnassessed = (verdict) =>
  verdict === 'INCONCLUSIVE' || verdict === 'INSUFFICIENT_REFERENCE';

export const VERDICT_LABEL = {
  VULNERABLE: 'Vulnerable',
  SAFE: 'Safe',
  INCONCLUSIVE: 'Inconclusive',
  INSUFFICIENT_REFERENCE: 'No Audited Reference',
};

export const verdictLabel = (verdict) => VERDICT_LABEL[verdict] || verdict || 'Unknown';

export const AMBER_BADGE = 'bg-amber-500/20 text-amber-300 border-amber-500/40';
