import { api } from "./api";
import type { Fit, Result } from "@/types";

export const STAGES = [
  "Interested",
  "Preparing",
  "Submitted",
  "Interview",
  "Result",
  "Not applying",
] as const;
export type Stage = (typeof STAGES)[number];
export type CheckVersion = { id: string; version: number; created_at: string; status: string };
export type Application = {
  key: string;
  kind: "discovery" | "catalog" | "own";
  slug: string | null;
  name: string;
  provider: string | null;
  deadline: string | null;
  status: "Open" | "Upcoming" | "Closed" | "Unknown";
  label: string;
  days_left: number | null;
  official_url: string | null;
  href: string;
  stage: Stage | null;
  notes: string;
  checklist: Record<string, boolean>;
  scholarship_id: string | null;
  /** Reading of the official requirements: Processing, Ready or Failed. */
  reading: string | null;
  open_tasks: number;
  analysis:
    | (CheckVersion & {
        fit: Pick<Fit, "status" | "value" | "range" | "coverage"> | null;
        overall_score: number | null;
        eligibility: string | null;
        eligibility_status: Result["eligibility_status"] | null;
        critical_gaps: number | null;
        documents_complete: number | null;
        documents_required: number | null;
        history: CheckVersion[];
      })
    | null;
};
export type Applications = {
  items: Application[];
  tasks: {
    id: string;
    analysis_id: string;
    title: string;
    priority: string;
    scholarship: string;
  }[];
  documents: { total: number; cv: "Processed" | "Processing" | "Failed" | null };
};

export const fetchApplications = () => api<Applications>("/applications");

/** True while the server still works on something the list shows. */
export function isWorking(data?: Applications) {
  return !!data?.items.some(
    (i) => i.reading === "Processing" || i.analysis?.status === "Processing",
  );
}

type Tracked = Pick<Application, "kind" | "slug" | "scholarship_id" | "notes" | "checklist"> & {
  stage: Stage | null;
};
/** Saves stage and notes where this kind of application keeps them. */
export function saveProgress(item: Tracked, change: Partial<Tracked>) {
  const next = { ...item, ...change };
  if (next.slug) {
    const path =
      next.kind === "catalog" ? `/tracker/${next.slug}` : `/discovery/${next.slug}/track`;
    return api(path, {
      method: "PUT",
      body: JSON.stringify({
        status: next.stage || "Interested",
        notes: next.notes,
        checklist: next.checklist,
      }),
    });
  }
  return api(`/scholarships/${next.scholarship_id}`, {
    method: "PUT",
    body: JSON.stringify({ stage: next.stage || "Interested" }),
  });
}

const GROUPS: { title: string; stages: (Stage | null)[] }[] = [
  { title: "In progress", stages: [null, "Interested", "Preparing"] },
  { title: "Submitted", stages: ["Submitted", "Interview", "Result"] },
];
export function groupApplications(items: Application[]) {
  const applying = items.filter((i) => i.stage !== "Not applying");
  return {
    groups: GROUPS.map((g) => ({
      title: g.title,
      items: applying.filter((i) => g.stages.includes(i.stage)),
    })).filter((g) => g.items.length),
    dropped: items.filter((i) => i.stage === "Not applying"),
  };
}
/** Applications the student can still act on, nearest deadline first (the server sorts them). */
export function upcoming(items: Application[]) {
  return items.filter(
    (i) =>
      i.days_left !== null &&
      i.status !== "Closed" &&
      [null, "Interested", "Preparing"].includes(i.stage),
  );
}

/** One plain sentence about the eligibility result. */
export function eligibilityText(a: {
  eligibility_status?: Result["eligibility_status"] | null;
  critical_gaps?: number | null;
  eligibility?: string | null;
}) {
  const gaps = a.critical_gaps || 0;
  switch (a.eligibility_status) {
    case "eligible":
      return "You meet the checked requirements";
    case "not_eligible":
      return gaps > 1
        ? `You do not meet ${gaps} mandatory requirements`
        : "You do not meet a mandatory requirement";
    case "manual_review":
      return "Some requirements need your own check";
    case "missing_evidence":
      return "Your documents do not show everything yet";
    case "insufficient":
      return "Not enough information to decide";
    default:
      return a.eligibility || "Checked";
  }
}
export function toneOf(status?: string | null): "good" | "bad" | "open" {
  return status === "eligible" ? "good" : status === "not_eligible" ? "bad" : "open";
}
