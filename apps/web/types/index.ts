export type User = {
  id: string;
  name: string;
  email: string;
  role: "student" | "admin";
  email_verified: boolean;
};
export type Auth = { user: User; csrf_token: string };
export type Evidence = {
  value: unknown;
  source: string;
  document_id?: string;
  page?: number;
  snippet: string;
  confidence: number;
  verified?: boolean;
  corrected_at?: string | null;
  original_value?: unknown;
};
export type Criterion = {
  id: string;
  category: string;
  title: string;
  description: string;
  criterion_type: string;
  key: string;
  operator: string;
  required_value: unknown;
  unit: string;
  mandatory: boolean;
  weight: number;
  source_text: string;
  source_page: number | null;
  source_url: string | null;
  confidence: number;
  admin_verified: boolean;
  children: Criterion[];
  conditions?: Record<string, unknown>;
};
export type Evaluation = {
  criterion: Criterion;
  status:
    | "SATISFIED"
    | "NOT_SATISFIED"
    | "MISSING_EVIDENCE"
    | "UNCERTAIN"
    | "MANUAL_REVIEW"
    | "NOT_APPLICABLE";
  reason: string;
  evidence: Evidence[];
  confidence: number;
  score: number | null;
  /** v2.0.3+: plain-language status, fit category and whether it counts in the score. */
  status_label?: string;
  fit_category?: string | null;
  counted_in_score?: boolean;
};
export type Category = {
  score: number | null;
  raw_score?: number | null;
  weight: number;
  evaluated: number;
  met?: number;
  not_met?: number;
  open?: number;
  method: string;
};
export type FitStatus = "complete" | "provisional" | "insufficient";
export type Fit = {
  status: FitStatus;
  value: number | null;
  provisional_value: number | null;
  range: { min: number; max: number } | null;
  coverage: number;
  decided: number;
  applicable: number;
  open_requirements: { title: string; status: string; category: string | null }[];
  message: string;
};
export type Action = {
  title: string;
  description: string;
  priority: string;
  category: string;
  criterion_id: string;
  evidence: Evidence[];
  impact?: number;
  urgency?: number;
  feasibility?: number;
  priority_score?: number;
  deadline?: string;
  historical?: boolean;
};
export type Result = {
  eligibility: string;
  /** Absent in analyses created before v2.0.3. */
  eligibility_status?:
    "eligible" | "missing_evidence" | "manual_review" | "not_eligible" | "insufficient";
  /** null when no requirement can be decided (v2.0.3+). */
  overall_score: number | null;
  fit?: Fit;
  status_counts?: Record<string, number>;
  scoring_version?: string;
  categories: Record<string, Category>;
  evaluations: Evaluation[];
  strengths: Action[];
  gaps: Action[];
  recommendations: Action[];
  documents_complete: number;
  documents_required: number;
  critical_gaps: number;
  scoring_coverage: number;
  days_remaining: number | null;
  closed: boolean;
  disclaimer: string;
  score_method: string;
};
export type Scholarship = {
  id: string;
  name: string;
  data: {
    university?: string;
    country?: string;
    degree_level?: string;
    field?: string;
    deadline?: string;
    funding_type?: string;
    stipend?: string;
    funding_summary?: string;
    tuition_covered?: boolean;
    extra_sources?: { url?: string; text?: string; label: string }[];
    extraction?: Extraction;
  };
  source_text: string;
  source_url: string | null;
  source_type: string;
  status: string;
  error: string | null;
  active: boolean;
  version: number;
  created_at: string;
  weights: Record<string, number>;
  requirements?: { id: string; data: Criterion; admin_verified: boolean; version: number }[];
};
export type Analysis = {
  id: string;
  scholarship_id: string;
  version: number;
  status: string;
  progress: number;
  error: string | null;
  created_at: string;
  snapshot: {
    scholarship: Scholarship["data"] & {
      id: string;
      name: string;
      source_url: string | null;
      source_type: string;
    };
    profile: Profile;
    profile_version: number;
    as_of: string;
    documents: { id: string; filename: string; version: number }[];
    model_metadata: { provider: string };
    weights: Record<string, number>;
  };
  result: Result;
};
export type Fact = {
  id: string;
  key: string;
  value: unknown;
  original_value: unknown;
  page: number;
  snippet: string;
  confidence: number;
  verified: boolean;
  corrected_at: string | null;
};
export type Document = {
  id: string;
  filename: string;
  document_type: string;
  mime_type: string;
  file_size: number;
  page_count: number;
  status: string;
  progress: number;
  error: string | null;
  created_at: string;
  version: number;
  extraction: Record<string, unknown>;
  facts?: Fact[];
};
export type Profile = {
  full_name?: string;
  nationality?: string;
  country_of_residence?: string;
  date_of_birth?: string | null;
  university?: string;
  degree?: string;
  field_of_study?: string;
  gpa?: number | null;
  gpa_scale?: number;
  graduation_date?: string | null;
  graduation_year?: number | null;
  english_test?: string;
  english_score?: number | null;
  test_date?: string | null;
  skills?: string[];
  research?: string[];
  experience?: string[];
  courses?: string[];
  target_degree?: string;
  target_fields?: string[];
  preferred_countries?: string[];
  ai_enabled?: boolean;
};
export type Task = {
  id: string;
  analysis_id: string;
  data: Action;
  status: "Not Started" | "In Progress" | "Completed";
};
export type ChatMessage = {
  id: string;
  data: {
    question: string;
    status: string;
    answer?: string;
    mode?: string;
    sources?: {
      id: string;
      title: string;
      requirement?: string;
      evidence?: Evidence[];
      text?: string;
      reason?: string;
    }[];
  };
};
export type Simulation = {
  qualitative_method?: string;
  label: string;
  changes: Record<string, unknown>;
  current_score: number | null;
  simulated_score: number | null;
  current_fit?: Fit;
  simulated_fit?: Fit;
  current_eligibility?: string;
  difference: number | null;
  categories: Record<string, Category>;
  current_categories: Record<string, Category>;
  eligibility: string;
  evaluations: Evaluation[];
  disclaimer: string;
};
export type ExtractionSource = {
  label: string;
  url?: string;
  kind?: string;
  status: string;
  error?: string;
  title?: string;
  linked_documents?: { text: string; href: string }[];
};
export type Extraction = {
  status: "ok" | "partial" | "insufficient";
  page_type: string;
  message?: string;
  requirement_count: number;
  document_count: number;
  preference_count?: number;
  sections?: { title: string; mode: string }[];
  sources?: ExtractionSource[];
};
export type DiscoveryFacet = { value: string; label: string; count: number };
export type DiscoveryItem = {
  slug: string;
  name: string;
  provider: string;
  summary?: string | null;
  /** A study programme may award scholarships; a scholarship is the award itself. */
  kind: "scholarship" | "programme";
  source_key: string;
  countries: string[];
  country_names: string[];
  universities: string[];
  degree_levels: string[];
  field_names: string[];
  duration_months: number[];
  cycle: string | null;
  funding_type: "full" | "partial" | "unknown";
  funding_summary?: string | null;
  opens: string | null;
  deadline: string | null;
  deadline_note?: string | null;
  status: "Open" | "Upcoming" | "Closed" | "Unknown";
  label: string;
  status_note?: string | null;
  change_note?: string | null;
  days_left: number | null;
  stale: boolean;
  verification_age_days: number;
  eligibility: { text: string; url: string }[];
  official_url: string;
  source: { key: string; name: string; url: string };
  last_verified: string;
  scholarship_id: string | null;
  tracking: string | null;
};
export type DiscoveryResult = {
  items: DiscoveryItem[];
  total: number;
  page: number;
  pages: number;
  page_size: number;
  catalog_total: number;
  facets: Record<
    | "kind"
    | "status"
    | "level"
    | "funding"
    | "country"
    | "field"
    | "university"
    | "duration"
    | "year"
    | "source",
    DiscoveryFacet[]
  >;
};
