export type CatalogRequirement = {
  id: string;
  kind: string;
  label: string;
  degree_level: string | null;
  mandatory: boolean;
  page: number | null;
  quote: string;
};
export type CatalogFunding = {
  item: string;
  amount: number | null;
  currency: string | null;
  period: string | null;
  note: string | null;
  degree_level: string | null;
  page: number | null;
  quote: string;
};
export type Tracking = {
  status: string;
  notes: string;
  checklist: Record<string, boolean>;
  updated_at: string | null;
};
export type CatalogScholarship = {
  id: string;
  slug: string;
  name: string;
  provider: string;
  host_country: string;
  degree_levels: string[];
  cycle: string;
  application_opens: string | null;
  application_deadline: string | null;
  deadline_note: string;
  official_url: string;
  summary: string;
  verified: boolean;
  synthetic: boolean;
  last_verified_at: string;
  nationality_rule: string;
  status: "Open" | "Closed" | "Upcoming" | "Unknown";
  label: string;
  days_left?: number;
  nationality_check?: "listed" | "check_official_list" | "no_restriction_recorded";
  tracking_status?: string | null;
  source: { key: string; title: string | null; url: string | null; version: string | null };
  requirements?: CatalogRequirement[];
  funding?: CatalogFunding[];
  tracking?: Tracking | null;
};
export type EligibilityRow = {
  requirement: string;
  kind: string;
  status: "met" | "not_met" | "unknown" | "informational";
  reason: string;
  page: number | null;
  quote: string;
  mandatory: boolean;
};
export type Eligibility = {
  scholarship: string;
  level: string | null;
  results: EligibilityRow[];
  missing_information: string[];
  summary: { met: number; not_met: number; unknown: number };
  overall: "not_eligible" | "needs_information" | "meets_checked_requirements";
  disclaimer: string;
  profile_used: Record<string, unknown>;
};
export type ExternalEnvelope<T> = {
  provider: string;
  provider_url: string;
  fetched_at: string;
  cache: string;
  stale: boolean;
  error: string | null;
  data: T | null;
};
export type Evidence = {
  id: string;
  type: "document" | "database" | "external_api";
  label: string;
  text: string;
  url?: string | null;
  page_start?: number;
  page_end?: number;
  is_current?: boolean;
  source_key?: string;
  provider?: string;
  eligibility?: Eligibility;
};
export type Checks = {
  json_valid: boolean;
  has_citations?: boolean;
  citations: string[];
  invalid_citations: string[];
  unsupported_numbers: string[];
  /** true when the generated text contradicts the deterministic eligibility verdict */
  verdict_conflict?: boolean | null;
  grounded?: boolean;
  abstained: boolean;
};
export type StructuredAnswer = {
  answer?: string;
  key_facts?: { fact: string; source: string }[];
  missing_information?: string[];
  conflicts?: string[];
  next_steps?: string[];
  citations?: string[];
  insufficient_evidence?: boolean;
};
export type ModelInfo = {
  model: string;
  variant: string;
  adapter: string | null;
  latency_ms: number;
  prompt_tokens?: number;
  completion_tokens?: number;
  provider?: string;
  runtime?: {
    generated_on?: "client";
    model_id?: string;
    latency_ms?: number;
    decode_tokens_per_s?: number;
    webgpu_adapter?: string;
  };
} | null;
export type AskResult = {
  trace_id: string | null;
  question: string;
  answer: string | null;
  structured: StructuredAnswer | null;
  checks: Checks | null;
  error: string | null;
  gate: string | null;
  model: ModelInfo;
  prompt_version: string | null;
  evidence: Evidence[];
  rewrite: { rewritten: string; queries: string[]; method: string } | null;
  filters: Record<string, unknown> | null;
  crag: Record<string, unknown> | null;
  timings_ms: Record<string, number>;
  latency_ms: number;
};
export type RetrievedItem = {
  chunk_id: string;
  text: string;
  citation: string;
  source_key: string;
  page_start: number;
  page_end: number;
  section: string;
  is_current: boolean;
  scores: Record<string, number>;
  ranks: Record<string, number>;
};
