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

/** Below half of the requirements a single number says little, so the range is shown instead. */
export const EARLY_COVERAGE = 50;
export function isEarly(fit: { status: string; coverage?: number; legacy?: boolean }) {
  return !fit.legacy && fit.status === "provisional" && (fit.coverage ?? 100) < EARLY_COVERAGE;
}
export function rangeText(range: { min: number; max: number }) {
  return `${Math.round(range.min)} to ${Math.round(range.max)}`;
}
/** Fit Score for a list row. */
export function shortFit(fit: Pick<Fit, "status" | "value" | "range" | "coverage">) {
  if (typeof fit.value !== "number") return "";
  if (isEarly(fit) && fit.range) return `Fit Score open, ${rangeText(fit.range)}`;
  return `Fit Score ${Math.round(fit.value)}${fit.status === "provisional" ? ", provisional" : ""}`;
}

const VALUE = "([\\d.]+(?:\\s*/\\s*[\\d.]+)?%?)";
/** Requirement and task titles in everyday words instead of ">=" and "Provide evidence". */
export function plain(title: string) {
  return title
    .replace(new RegExp(`>=\\s*${VALUE}`, "g"), "$1 or higher")
    .replace(new RegExp(`<=\\s*${VALUE}`, "g"), "$1 or lower")
    .replace(/^Provide evidence: /, "Add proof: ")
    .replace(/^Review: /, "Check: ")
    .replace(/document\(s\)/g, "documents")
    .replace(/(\d+) × (.+)$/, "$2 ($1)");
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
/** Shorter wording for the result page. */
export const STATUS_WORDS: Record<Evaluation["status"], string> = {
  SATISFIED: "Met",
  NOT_SATISFIED: "Not met",
  MISSING_EVIDENCE: "Not shown in your documents",
  UNCERTAIN: "Unclear",
  MANUAL_REVIEW: "Needs your own check",
  NOT_APPLICABLE: "Does not apply",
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

/** Where the student can fix an open or unmet requirement. Nothing is offered when only the
 * official source can answer. */
export function nextAction(e: Evaluation): { text: string; href: string } | null {
  if (e.status !== "MISSING_EVIDENCE" && e.status !== "UNCERTAIN") return null;
  const { category, criterion_type: type, title } = e.criterion;
  if (type === "document_required" || category === "documents")
    return { text: `Add this document`, href: "/documents" };
  if (["nationality", "age"].includes(category))
    return { text: "Fill this in on your profile", href: "/profile" };
  if (category === "language" || /toefl|ielts|language/i.test(title))
    return { text: "Add your language certificate", href: "/documents" };
  if (["academic", "degree", "field_of_study", "graduation"].includes(category))
    return { text: "Add your transcript or degree certificate", href: "/documents" };
  return { text: "Add a document that shows this", href: "/documents" };
}
