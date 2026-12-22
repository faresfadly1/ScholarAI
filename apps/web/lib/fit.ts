import type { Evaluation, Fit, Result } from "@/types";

/** A Fit Score view that works for analyses created before and after v2.0.3. */
export type FitView = Fit & { legacy: boolean };

export function fitOf(result: Result): FitView {
  if (result.fit) return { ...result.fit, legacy: false };
  // Analyses from before v2.0.3 stored only a number. Show it as it was recorded, marked as legacy,
  // without inventing a range or coverage it never had.
  const value = typeof result.overall_score === "number" ? result.overall_score : null;
  return {
    status: value === null ? "insufficient" : "complete",
    value,
    provisional_value: value,
    range: null,
    coverage: result.scoring_coverage ?? 0,
    decided: result.evaluations.filter(
      (e) => e.status === "SATISFIED" || e.status === "NOT_SATISFIED",
    ).length,
    applicable: result.evaluations.length,
    open_requirements: [],
    message:
      "Recorded before v2.0.3 with the earlier scoring method. Rerun the analysis for evidence coverage and a score range.",
    legacy: true,
  };
}

export function scoreText(fit: Pick<Fit, "value">) {
  return fit.value === null ? "—" : String(Math.round(fit.value));
}

export function fitStatusLabel(fit: FitView) {
  if (fit.legacy) return "Earlier method";
  if (fit.status === "insufficient") return "Unavailable";
  if (fit.status === "provisional") return "Provisional";
  return "Complete";
}

export const ELIGIBILITY_LABELS: Record<string, string> = {
  eligible: "Eligible based on available evidence",
  missing_evidence: "Potentially eligible — missing evidence",
  manual_review: "Manual review required",
  not_eligible: "Not eligible — a mandatory requirement is not met",
  insufficient: "Insufficient information",
};

export function eligibilityTone(result: Result) {
  const status = result.eligibility_status;
  if (status === "eligible" || (!status && result.eligibility.startsWith("Eligible ")))
    return "good";
  if (status === "not_eligible" || (!status && result.eligibility.startsWith("Not eligible")))
    return "bad";
  return "open";
}

export const STATUS_LABELS: Record<Evaluation["status"], string> = {
  SATISFIED: "Met",
  NOT_SATISFIED: "Not met",
  MISSING_EVIDENCE: "Missing evidence",
  UNCERTAIN: "Unknown",
  MANUAL_REVIEW: "Manual review required",
  NOT_APPLICABLE: "Not applicable",
};

export function statusLabel(e: Evaluation) {
  return e.status_label || STATUS_LABELS[e.status] || e.status;
}

/** Sort key for comparisons: unavailable scores go last, never counted as 0. */
export function compareFit(a: Result, b: Result) {
  const x = fitOf(a).value,
    y = fitOf(b).value;
  if (x === null && y === null) return 0;
  if (x === null) return 1;
  if (y === null) return -1;
  return y - x;
}

/** Maps a requirement to the score category it feeds (legacy evaluations lack fit_category). */
export function categoryOf(e: Evaluation) {
  if (e.fit_category !== undefined) return e.fit_category;
  const c = e.criterion.category;
  if (["degree", "field_of_study", "graduation", "academic"].includes(c)) return "academic";
  if (["age", "nationality", "other"].includes(c)) return null;
  return c;
}

/** How the source treats a requirement. A sentence no rule could read is neither required nor
 * preferred: the student has to read it. */
export function requirementKind(c: {
  mandatory: boolean;
  conditions?: Record<string, unknown>;
}): "REQUIRED" | "PREFERRED" | "TO CHECK" {
  if (c.conditions?.unread) return "TO CHECK";
  return c.mandatory ? "REQUIRED" : "PREFERRED";
}

/** Statements without a rule (declarations, application instructions, unread sentences). They are
 * listed after the requirements that were evaluated, so a long page stays readable. */
export function onlyToCheck(e: { status: string; criterion: { category: string } }) {
  return e.status === "MANUAL_REVIEW" && e.criterion.category === "other";
}
