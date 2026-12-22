"use client";
import Link from "next/link";
import { useState } from "react";
import { useSearchParams } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  BadgeCheck,
  Banknote,
  Building2,
  CalendarDays,
  Check,
  CircleHelp,
  Columns3,
  ExternalLink,
  FileText,
  Globe2,
  GraduationCap,
  ListChecks,
  Search,
  ShieldCheck,
  X,
} from "lucide-react";
import { api } from "@/lib/api";
import { formatDate } from "@/lib/utils";
import type { CatalogScholarship, Eligibility, ExternalEnvelope, Tracking } from "@/types/genai";
import { Button } from "./ui/button";
import { Empty, ErrorState, Loading, PageHeader } from "./ui/common";

const COUNTRY = {
  KR: "South Korea",
  HU: "Hungary",
  NL: "Netherlands",
  TR: "Türkiye",
} as Record<string, string>;
const LEVELS = {
  bachelor: "Bachelor's",
  master: "Master's",
  doctoral: "Doctoral",
  research: "Research programme",
  "one-tier-master": "One-tier master's",
  "non-degree": "Non-degree",
} as Record<string, string>;
export const TRACK_STATUSES = [
  "Interested",
  "Preparing",
  "Submitted",
  "Interview",
  "Result",
  "Not applying",
];

export function StatusPill({ status, label }: { status: string; label?: string }) {
  const cls = status === "Open" ? "badge-green" : status === "Closed" ? "badge-red" : "badge-amber";
  return (
    <span className={`badge ${cls}`} title={label}>
      {status}
    </span>
  );
}

export function DiscoverPage() {
  const params = useSearchParams();
  const [q, setQ] = useState(params.get("q") || "");
  const [country, setCountry] = useState("");
  const [degree, setDegree] = useState("");
  const [status, setStatus] = useState("");
  const [funding, setFunding] = useState("");
  const [nationality, setNationality] = useState("");
  const [verifiedNationality, setVerifiedNationality] = useState(false);
  const [compare, setCompare] = useState<string[]>([]);
  const useNationalityFilter = verifiedNationality && /^[A-Z]{2}$/.test(nationality);
  const query = new URLSearchParams(
    Object.entries({
      q,
      country,
      degree,
      status,
      funding,
      nationality: nationality.length === 2 ? nationality : "",
      verified_nationality: useNationalityFilter ? "true" : "",
    }).filter(([, v]) => v),
  ).toString();
  const list = useQuery({
    queryKey: ["catalog", query],
    queryFn: () =>
      api<{ items: CatalogScholarship[]; count: number }>(`/catalog/scholarships?${query}`),
  });
  const stats = useQuery({
    queryKey: ["catalog-stats"],
    queryFn: () =>
      api<{
        scholarships: number;
        requirements: number;
        funding_items: number;
        universities: number;
      }>("/catalog/stats"),
  });
  return (
    <>
      <PageHeader
        eyebrow="VERIFIED FROM OFFICIAL DOCUMENTS"
        title="Discover scholarships"
        description="Find current application windows and compare requirements from official scholarship calls."
      >
        {compare.length >= 2 && (
          <Button asChild>
            <Link href={`/discover/compare?slugs=${compare.join(",")}`}>
              <Columns3 size={17} /> Compare {compare.length}
            </Link>
          </Button>
        )}
      </PageHeader>
      {stats.data && (
        <div className="stats-grid">
          {[
            ["Scholarships", stats.data.scholarships, "verified programmes"],
            ["Requirements", stats.data.requirements, "each with page + quote"],
            ["Funding items", stats.data.funding_items, "from official tables"],
            ["Universities", stats.data.universities, "enriched via ROR & OpenAlex"],
          ].map(([label, value, caption]) => (
            <div className="stat-card" key={label as string}>
              <div className="stat-top">{label}</div>
              <span className="stat-value">{value}</span>
              <span className="stat-caption">{caption}</span>
            </div>
          ))}
        </div>
      )}
      <div className="panel filter-bar">
        <div className="search-box">
          <Search size={16} />
          <input
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder="Search by name, provider or keyword…"
            aria-label="Search scholarships"
          />
        </div>
        <select
          aria-label="Host country"
          value={country}
          onChange={(e) => setCountry(e.target.value)}
        >
          <option value="">All countries</option>
          {Object.entries(COUNTRY).map(([code, name]) => (
            <option key={code} value={code}>
              {name}
            </option>
          ))}
        </select>
        <select
          aria-label="Degree level"
          value={degree}
          onChange={(e) => setDegree(e.target.value)}
        >
          <option value="">All degree levels</option>
          {Object.entries(LEVELS).map(([k, v]) => (
            <option key={k} value={k}>
              {v}
            </option>
          ))}
        </select>
        <select
          aria-label="Application status"
          value={status}
          onChange={(e) => setStatus(e.target.value)}
        >
          <option value="">Any status</option>
          <option>Open</option>
          <option>Upcoming</option>
          <option>Closed</option>
          <option>Unknown</option>
        </select>
        <select aria-label="Funding" value={funding} onChange={(e) => setFunding(e.target.value)}>
          <option value="">Any funding</option>
          <option value="tuition">Tuition support</option>
          <option value="stipend">Living stipend</option>
          <option value="housing">Housing support</option>
        </select>
        <input
          aria-label="Your nationality (ISO code)"
          placeholder="Nationality, e.g. TR"
          maxLength={2}
          value={nationality}
          onChange={(e) => setNationality(e.target.value.toUpperCase().replace(/[^A-Z]/g, ""))}
        />
        <label className="compare-toggle">
          <input
            type="checkbox"
            disabled={nationality.length !== 2}
            checked={useNationalityFilter}
            onChange={(e) => setVerifiedNationality(e.target.checked)}
          />
          Only published matches for my nationality
        </label>
      </div>
      <OpportunityWatch filters={{ q, country, degree, status, funding, useNationalityFilter }} />
      <h2>Verified scholarship calls</h2>
      {list.isLoading ? (
        <Loading text="Loading verified scholarships…" />
      ) : list.error ? (
        <ErrorState error={list.error} retry={() => list.refetch()} />
      ) : list.data?.items.length ? (
        <div className="scholarship-grid">
          {list.data.items.map((s, i) => (
            <article className="panel scholarship-card" key={s.slug}>
              <div className="split">
                <span className={`university-mark mark-${i % 3}`}>
                  <GraduationCap size={28} />
                </span>
                <StatusPill status={s.status} label={s.label} />
              </div>
              <h2>
                <Link href={`/discover/${s.slug}`}>{s.name}</Link>
              </h2>
              <p>{s.provider}</p>
              <div className="scholarship-tags">
                <span>
                  <Globe2 size={14} />
                  {COUNTRY[s.host_country] || s.host_country}
                </span>
                <span>{s.degree_levels.map((d) => LEVELS[d] || d).join(" · ")}</span>
                {s.verified && (
                  <span title="Requirements verified against the official document">
                    <BadgeCheck size={14} /> Verified
                  </span>
                )}
              </div>
              {s.nationality_check && (
                <p className={`nationality-note ${s.nationality_check}`}>
                  {s.nationality_check === "listed"
                    ? `${nationality} appears in the verified partner list.`
                    : s.nationality_check === "check_official_list"
                      ? `${nationality} is not in our partial verified list — check the official list. This does not mean ineligible.`
                      : "No nationality restriction recorded in the catalog."}
                </p>
              )}
              <div className="scholarship-card-bottom">
                <span>
                  <CalendarDays size={15} />
                  {s.application_deadline ? formatDate(s.application_deadline) : "Not published"}
                </span>
                <label className="compare-toggle">
                  <input
                    type="checkbox"
                    checked={compare.includes(s.slug)}
                    disabled={!compare.includes(s.slug) && compare.length >= 4}
                    onChange={(e) =>
                      setCompare((c) =>
                        e.target.checked ? [...c, s.slug] : c.filter((x) => x !== s.slug),
                      )
                    }
                  />
                  Compare
                </label>
              </div>
              {s.tracking_status && (
                <span className="tracking-chip">Tracking · {s.tracking_status}</span>
              )}
            </article>
          ))}
        </div>
      ) : (
        <Empty title="No scholarships match" description="Try removing a filter." />
      )}
    </>
  );
}

type Opportunity = {
  id: string;
  programme: string;
  cycle: string;
  provider: string;
  host_country: string;
  degree_levels?: string[];
  funding?: string | null;
  funding_types?: string[];
  study_fields?: string[];
  study_fields_url?: string;
  eligibility?: string | null;
  official_url: string;
  evidence_url: string;
  evidence_title?: string | null;
  evidence_published?: string | null;
  evidence_quote: string;
  opens: string | null;
  deadline: string | null;
  not_yet_published?: string | null;
  last_verified: string;
  status: string;
  label: string;
  stale: boolean;
};

function OpportunityWatch({
  filters,
}: {
  filters: {
    q: string;
    country: string;
    degree: string;
    status: string;
    funding: string;
    useNationalityFilter: boolean;
  };
}) {
  const [field, setField] = useState("");
  const watch = useQuery({
    queryKey: ["opportunities"],
    queryFn: () => api<{ version: string; items: Opportunity[] }>("/opportunities"),
  });
  if (watch.isLoading) return <Loading text="Loading upcoming cycles…" />;
  if (watch.error) return <ErrorState error={watch.error} retry={() => watch.refetch()} />;
  if (!watch.data?.items.length) return null;
  const { country, degree, funding, q, status, useNationalityFilter } = filters;
  const terms = q.toLowerCase().trim().split(/\s+/).filter(Boolean);
  const fields = [...new Set(watch.data.items.flatMap((item) => item.study_fields || []))].sort();
  const matches = watch.data.items.filter(
    (item) =>
      !useNationalityFilter &&
      (!country || item.host_country === country) &&
      (!degree || item.degree_levels?.includes(degree)) &&
      (!status || item.status === status) &&
      (!funding || item.funding_types?.includes(funding)) &&
      (!field || item.study_fields?.includes(field)) &&
      terms.every((term) =>
        [item.programme, item.provider, ...(item.study_fields || [])]
          .join(" ")
          .toLowerCase()
          .includes(term),
      ),
  );
  return (
    <section className="panel padded opportunity-watch" aria-labelledby="watch-title">
      <div className="split">
        <h2 id="watch-title">Next application cycles — official announcements</h2>
        <span className="muted">Watch list v{watch.data.version}</span>
      </div>
      <p className="muted">
        Opening dates and deadlines come from official announcements. For joint masters, the country
        filter uses the location of the consortium coordinator.
      </p>
      <select
        aria-label="Study field for current opportunities"
        value={field}
        onChange={(e) => setField(e.target.value)}
      >
        <option value="">Any published field</option>
        {fields.map((name) => (
          <option key={name}>{name}</option>
        ))}
      </select>
      {matches.length === 0 && (
        <p className="muted">
          {useNationalityFilter
            ? "The current watch has no verified nationality lists. Clear the nationality match filter to review the official eligibility links."
            : "No watch entries match these filters."}
        </p>
      )}
      <ul className="opportunity-list">
        {matches.map((o) => (
          <li key={o.id}>
            <div className="split">
              <strong>
                {o.programme} · {o.cycle}
              </strong>
              <StatusPill status={o.status} label={o.label} />
            </div>
            <p className="muted">
              {o.provider}
              {o.degree_levels?.length
                ? ` · ${o.degree_levels.map((level) => level.replaceAll("-", " ")).join(", ")}`
                : ""}
            </p>
            <p>
              <span>
                <CalendarDays size={14} /> Opens: {o.opens ? formatDate(o.opens) : "not published"}{" "}
                · Deadline: {o.deadline ? formatDate(o.deadline) : "not published"}
              </span>
            </p>
            {o.funding && <p>{o.funding}</p>}
            {o.study_fields?.length && o.study_fields_url && (
              <p>
                <a href={o.study_fields_url} target="_blank" rel="noreferrer">
                  {o.study_fields.join(", ")}
                </a>
              </p>
            )}
            {o.eligibility && <p>{o.eligibility}</p>}
            {o.not_yet_published && <p className="muted">{o.not_yet_published}</p>}
            <blockquote>
              “{o.evidence_quote}” —{" "}
              <a href={o.evidence_url} target="_blank" rel="noreferrer">
                {o.evidence_title || "official source"} <ExternalLink size={12} />
              </a>
              {o.evidence_published ? `, published ${formatDate(o.evidence_published)}` : ""}
            </blockquote>
            <p className="muted">
              Last verified {formatDate(o.last_verified)}
              {o.stale ? " — over 30 days ago; re-check the official site." : ""}
            </p>
            {o.status !== "Closed" && (
              <a className="text-link" href={o.official_url} target="_blank" rel="noreferrer">
                View official application instructions <ExternalLink size={12} />
              </a>
            )}
          </li>
        ))}
      </ul>
    </section>
  );
}

function SourceRef({
  page,
  quote,
  title,
}: {
  page: number | null;
  quote: string;
  title?: string | null;
}) {
  return (
    <details className="source-ref">
      <summary>
        <FileText size={13} /> {title ? `${title}, ` : ""}p. {page ?? "—"}
      </summary>
      <blockquote>{quote}</blockquote>
    </details>
  );
}

export function ScholarshipDetail({ slug }: { slug: string }) {
  const q = useQuery({
    queryKey: ["catalog-detail", slug],
    queryFn: () => api<CatalogScholarship>(`/catalog/scholarships/${slug}`),
  });
  if (q.isLoading) return <Loading />;
  if (q.error || !q.data) return <ErrorState error={q.error} retry={() => q.refetch()} />;
  const s = q.data;
  return (
    <>
      <PageHeader
        eyebrow={`${s.provider.toUpperCase()} · ${s.cycle}`}
        title={s.name}
        description={s.summary}
      >
        <Button asChild variant="outline">
          <a href={s.official_url} target="_blank" rel="noreferrer">
            <ExternalLink size={16} /> Official page
          </a>
        </Button>
        <Button asChild>
          <Link
            href={`/assistant?q=${encodeURIComponent(`What are the eligibility requirements for ${s.name}?`)}`}
          >
            Ask the assistant
          </Link>
        </Button>
      </PageHeader>
      <div className="dashboard-columns">
        <div className="dashboard-primary">
          <section className="panel padded">
            <div className="split">
              <h2>
                <CalendarDays size={18} /> Application window
              </h2>
              <StatusPill status={s.status} />
            </div>
            <p>{s.label}</p>
            <p className="muted">{s.deadline_note}</p>
            <p className="field-hint">
              Source: {s.source.title} ({s.source.version}) · last verified{" "}
              {formatDate(s.last_verified_at)}
            </p>
          </section>
          <section className="panel">
            <div className="panel-heading">
              <h2>
                <ListChecks size={18} /> Requirements
              </h2>
              <p>{s.requirements?.length} rules, each quoted from the official call</p>
            </div>
            <div className="table-scroll">
              <table>
                <thead>
                  <tr>
                    <th>Requirement</th>
                    <th>Level</th>
                    <th>Type</th>
                    <th>Source</th>
                  </tr>
                </thead>
                <tbody>
                  {s.requirements?.map((r) => (
                    <tr key={r.id}>
                      <td>
                        {r.label} {!r.mandatory && <span className="muted">(informational)</span>}
                      </td>
                      <td>{r.degree_level ? LEVELS[r.degree_level] : "All"}</td>
                      <td>{r.kind}</td>
                      <td>
                        <SourceRef page={r.page} quote={r.quote} />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
          <FundingPanel s={s} />
          <EligibilityPanel s={s} />
        </div>
        <div className="dashboard-secondary">
          <TrackingPanel slug={s.slug} tracking={s.tracking || null} />
          <InstitutionLookup country={s.host_country} />
        </div>
      </div>
    </>
  );
}

function FundingPanel({ s }: { s: CatalogScholarship }) {
  const [target, setTarget] = useState("TRY");
  const amounts = (s.funding || []).filter((f) => f.amount && f.currency);
  const currency = amounts[0]?.currency;
  const fx = useQuery({
    queryKey: ["fx", currency, target],
    queryFn: () =>
      api<
        ExternalEnvelope<{ base: string; date: string; rates: Record<string, number> }> & {
          conversions?: Record<string, number>;
        }
      >(`/external/fx?amount=1&currency=${currency}&targets=${target}`),
    enabled: !!currency && currency !== target,
    retry: false,
  });
  const rate = fx.data?.data?.rates?.[target];
  return (
    <section className="panel">
      <div className="panel-heading">
        <h2>
          <Banknote size={18} /> Funding
        </h2>
        <label className="inline-select">
          Convert to
          <select value={target} onChange={(e) => setTarget(e.target.value)}>
            {["TRY", "USD", "EUR", "GBP"].map((c) => (
              <option key={c}>{c}</option>
            ))}
          </select>
        </label>
      </div>
      <div className="table-scroll">
        <table>
          <thead>
            <tr>
              <th>Item</th>
              <th>Amount (official)</th>
              <th>≈ {target}</th>
              <th>Source</th>
            </tr>
          </thead>
          <tbody>
            {s.funding?.map((f, i) => (
              <tr key={i}>
                <td>
                  {f.item}
                  {f.degree_level && <span className="muted"> · {LEVELS[f.degree_level]}</span>}
                  {f.note && <div className="field-hint">{f.note}</div>}
                </td>
                <td>
                  {f.amount != null
                    ? `${f.amount.toLocaleString()} ${f.currency || ""}${f.period ? ` / ${f.period}` : ""}`
                    : "—"}
                </td>
                <td>
                  {f.amount != null && f.currency === currency && rate
                    ? `${Math.round(f.amount * rate).toLocaleString()} ${target}`
                    : f.currency === target && f.amount != null
                      ? f.amount.toLocaleString()
                      : "—"}
                </td>
                <td>
                  <SourceRef page={f.page} quote={f.quote} />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="field-hint padded-x">
        {fx.data
          ? `Live rate via ${fx.data.provider}, ${fx.data.data?.date}${fx.data.stale ? " (cached — provider unavailable)" : ""}. Conversions are indicative; the official amount is authoritative.`
          : fx.error
            ? "Exchange-rate service unavailable — showing official amounts only."
            : ""}
      </p>
    </section>
  );
}

function EligibilityPanel({ s }: { s: CatalogScholarship }) {
  const [level, setLevel] = useState<string>(s.degree_levels[0] || "");
  const check = useMutation({
    mutationFn: () =>
      api<Eligibility>(`/catalog/scholarships/${s.slug}/eligibility`, {
        method: "POST",
        body: JSON.stringify({ level: level || null, use_profile: true }),
      }),
  });
  const r = check.data;
  const icon = (st: string) =>
    st === "met" ? (
      <Check size={14} />
    ) : st === "not_met" ? (
      <X size={14} />
    ) : (
      <CircleHelp size={14} />
    );
  return (
    <section className="panel">
      <div className="panel-heading">
        <div>
          <h2>
            <ShieldCheck size={18} /> Rule-based eligibility check
          </h2>
          <p>
            Deterministic checks of your saved profile against the quoted rules — no AI guessing.
          </p>
        </div>
        <div className="inline-edit">
          <select
            aria-label="Degree level to check"
            value={level}
            onChange={(e) => setLevel(e.target.value)}
          >
            {s.degree_levels.map((d) => (
              <option key={d} value={d}>
                {LEVELS[d]}
              </option>
            ))}
          </select>
          <Button onClick={() => check.mutate()} disabled={check.isPending}>
            Check my profile
          </Button>
        </div>
      </div>
      {check.error && <p className="error-message padded-x">{check.error.message}</p>}
      {r && (
        <div className="padded-x eligibility-result">
          <div className={`verdict verdict-${r.overall}`}>
            {r.overall === "not_eligible"
              ? "At least one checked rule is not met"
              : r.overall === "needs_information"
                ? "More information needed"
                : "All checked rules are met"}
            <span>
              {r.summary.met} met · {r.summary.not_met} not met · {r.summary.unknown} unknown
            </span>
          </div>
          {r.missing_information.length > 0 && (
            <p className="muted">
              Add to your profile: {r.missing_information.join(", ")}.{" "}
              <Link href="/profile" className="green-text">
                Update profile
              </Link>
            </p>
          )}
          <ul className="rule-list">
            {r.results.map((row, i) => (
              <li key={i} className={`rule-${row.status}`}>
                <span className="rule-icon">{icon(row.status)}</span>
                <div>
                  <strong>{row.requirement}</strong>
                  <p>{row.reason}</p>
                  <SourceRef page={row.page} quote={row.quote} />
                </div>
              </li>
            ))}
          </ul>
          <p className="disclaimer">{r.disclaimer}</p>
        </div>
      )}
    </section>
  );
}

const DEFAULT_CHECKLIST = [
  "Read the official call",
  "Transcript",
  "Language certificate",
  "Recommendation letters",
  "Personal statement / study plan",
  "Passport copy",
  "Submit application",
];

function TrackingPanel({ slug, tracking }: { slug: string; tracking: Tracking | null }) {
  const client = useQueryClient();
  const [status, setStatus] = useState(tracking?.status || "Interested");
  const [notes, setNotes] = useState(tracking?.notes || "");
  const [checklist, setChecklist] = useState<Record<string, boolean>>(
    tracking?.checklist && Object.keys(tracking.checklist).length
      ? tracking.checklist
      : Object.fromEntries(DEFAULT_CHECKLIST.map((k) => [k, false])),
  );
  const save = useMutation({
    mutationFn: () =>
      api<Tracking>(`/tracker/${slug}`, {
        method: "PUT",
        body: JSON.stringify({ status, notes, checklist }),
      }),
    onSuccess: () => {
      client.invalidateQueries({ queryKey: ["catalog-detail", slug] });
      client.invalidateQueries({ queryKey: ["tracker"] });
    },
  });
  const remove = useMutation({
    mutationFn: () => api(`/tracker/${slug}`, { method: "DELETE" }),
    onSuccess: () => client.invalidateQueries({ queryKey: ["catalog-detail", slug] }),
  });
  const done = Object.values(checklist).filter(Boolean).length;
  return (
    <section className="panel padded">
      <h2>
        <ListChecks size={18} /> Track this application
      </h2>
      <div className="form-stack compact">
        <label>
          Status
          <select value={status} onChange={(e) => setStatus(e.target.value)}>
            {TRACK_STATUSES.map((s) => (
              <option key={s}>{s}</option>
            ))}
          </select>
        </label>
        <div>
          <div className="split field-hint">
            <span>Checklist</span>
            <span>
              {done}/{Object.keys(checklist).length}
            </span>
          </div>
          <div className="progress-bar" aria-hidden>
            <span
              style={{ width: `${(done / Math.max(1, Object.keys(checklist).length)) * 100}%` }}
            />
          </div>
          <ul className="checklist">
            {Object.entries(checklist).map(([item, value]) => (
              <li key={item}>
                <label className="check-row">
                  <input
                    type="checkbox"
                    checked={value}
                    onChange={(e) => setChecklist((c) => ({ ...c, [item]: e.target.checked }))}
                  />
                  {item}
                </label>
              </li>
            ))}
          </ul>
        </div>
        <label>
          Notes
          <textarea
            rows={3}
            maxLength={4000}
            value={notes}
            onChange={(e) => setNotes(e.target.value)}
          />
        </label>
        <div className="inline-edit">
          <Button onClick={() => save.mutate()} disabled={save.isPending}>
            {tracking ? "Save progress" : "Start tracking"}
          </Button>
          {tracking && (
            <Button variant="ghost" onClick={() => remove.mutate()} disabled={remove.isPending}>
              Stop tracking
            </Button>
          )}
        </div>
        {save.isSuccess && <p className="field-hint">Saved.</p>}
        {save.error && <p className="error-message">{save.error.message}</p>}
      </div>
    </section>
  );
}

type RorMatch = {
  ror_id: string;
  name: string;
  country: string;
  city: string;
  website: string | null;
  established: number | null;
  types: string[];
};
type OpenAlexMatch = {
  openalex_id: string;
  name: string;
  works_count: number;
  cited_by_count: number;
  h_index: number | null;
  top_topics: string[];
};

const SUGGESTED = {
  KR: ["Seoul National University", "KAIST", "Korea University"],
  HU: [
    "Eötvös Loránd University",
    "Budapest University of Technology and Economics",
    "University of Debrecen",
  ],
} as Record<string, string[]>;

function InstitutionLookup({ country }: { country: string }) {
  const [name, setName] = useState("");
  const [submitted, setSubmitted] = useState("");
  const q = useQuery({
    queryKey: ["institution", submitted],
    queryFn: () =>
      api<{
        ror: ExternalEnvelope<{ match: RorMatch | null }>;
        openalex: ExternalEnvelope<{ match: OpenAlexMatch | null }>;
      }>(`/external/institution?name=${encodeURIComponent(submitted)}`),
    enabled: submitted.length >= 3,
    retry: false,
  });
  const ror = q.data?.ror.data?.match;
  const oa = q.data?.openalex.data?.match;
  return (
    <section className="panel padded">
      <h2>
        <Building2 size={18} /> Host university lookup
      </h2>
      <p className="field-hint">Live data from the Research Organization Registry and OpenAlex.</p>
      <form
        className="inline-edit"
        onSubmit={(e) => {
          e.preventDefault();
          setSubmitted(name.trim());
        }}
      >
        <input
          value={name}
          onChange={(e) => setName(e.target.value)}
          placeholder="University name"
          aria-label="University name"
        />
        <Button type="submit" variant="outline" disabled={name.trim().length < 3}>
          Look up
        </Button>
      </form>
      <div className="suggestions">
        {(SUGGESTED[country] || []).map((s) => (
          <button
            key={s}
            onClick={() => {
              setName(s);
              setSubmitted(s);
            }}
          >
            {s}
          </button>
        ))}
      </div>
      {q.isFetching && <Loading text="Querying ROR and OpenAlex…" />}
      {q.error && <p className="error-message">{q.error.message}</p>}
      {q.data && !q.isFetching && (
        <div className="institution-card">
          {ror ? (
            <>
              <strong>{ror.name}</strong>
              <span className="muted">
                {ror.city}, {ror.country}
                {ror.established ? ` · est. ${ror.established}` : ""}
              </span>
              {ror.website && (
                <a href={ror.website} target="_blank" rel="noreferrer" className="green-text">
                  {ror.website}
                </a>
              )}
            </>
          ) : (
            <span className="muted">No ROR match.</span>
          )}
          {oa && (
            <dl className="mini-stats">
              <div>
                <dt>Works</dt>
                <dd>{oa.works_count.toLocaleString()}</dd>
              </div>
              <div>
                <dt>Citations</dt>
                <dd>{oa.cited_by_count.toLocaleString()}</dd>
              </div>
              <div>
                <dt>h-index</dt>
                <dd>{oa.h_index ?? "—"}</dd>
              </div>
            </dl>
          )}
          {oa?.top_topics?.length ? (
            <p className="field-hint">
              Top research topics: {oa.top_topics.slice(0, 3).join("; ")}
            </p>
          ) : null}
          <p className="field-hint">
            Sources: {q.data.ror.provider} ({q.data.ror.cache}
            {q.data.ror.stale ? ", stale" : ""}) · {q.data.openalex.provider} (
            {q.data.openalex.cache}
            {q.data.openalex.stale ? ", stale" : ""}). Research output is context, not a ranking of
            your chances.
          </p>
        </div>
      )}
    </section>
  );
}

export function ComparePage() {
  const params = useSearchParams();
  const slugs = params.get("slugs") || "";
  const q = useQuery({
    queryKey: ["catalog-compare", slugs],
    queryFn: () => api<{ items: CatalogScholarship[] }>(`/catalog/compare?slugs=${slugs}`),
    enabled: !!slugs,
  });
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorState error={q.error} retry={() => q.refetch()} />;
  const items = q.data?.items || [];
  const rows: [string, (s: CatalogScholarship) => React.ReactNode][] = [
    ["Provider", (s) => s.provider],
    ["Host country", (s) => COUNTRY[s.host_country] || s.host_country],
    ["Degree levels", (s) => s.degree_levels.map((d) => LEVELS[d]).join(", ")],
    ["Status", (s) => <StatusPill status={s.status} label={s.label} />],
    [
      "Deadline",
      (s) => (s.application_deadline ? formatDate(s.application_deadline) : "Not published"),
    ],
    [
      "GPA / academic rule",
      (s) =>
        s.requirements
          ?.filter((r) => r.kind === "gpa")
          .map((r) => (
            <div key={r.id}>
              {r.label} <span className="muted">(p. {r.page})</span>
            </div>
          )),
    ],
    [
      "Age rule",
      (s) =>
        s.requirements
          ?.filter((r) => r.kind === "age")
          .map((r) => (
            <div key={r.id}>
              {r.label} <span className="muted">(p. {r.page})</span>
            </div>
          )) || "—",
    ],
    [
      "Monthly stipend",
      (s) =>
        s.funding
          ?.filter((f) => /stipend|allowance/i.test(f.item) && f.amount)
          .map((f, i) => (
            <div key={i}>
              {f.amount?.toLocaleString()} {f.currency}
              {f.degree_level ? ` (${LEVELS[f.degree_level]})` : ""}{" "}
              <span className="muted">p. {f.page}</span>
            </div>
          )),
    ],
  ];
  return (
    <>
      <PageHeader
        eyebrow="SIDE BY SIDE"
        title="Compare scholarships"
        description="All values come from the cited official pages."
      />
      <section className="panel table-scroll">
        <table className="compare-table">
          <thead>
            <tr>
              <th />
              {items.map((s) => (
                <th key={s.slug}>
                  <Link href={`/discover/${s.slug}`}>{s.name}</Link>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map(([label, render]) => (
              <tr key={label}>
                <td>
                  <strong>{label}</strong>
                </td>
                {items.map((s) => (
                  <td key={s.slug}>{render(s)}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </section>
    </>
  );
}

type TrackedItem = CatalogScholarship & {
  tracking: Tracking;
  kind?: "discovery";
  scholarship_id?: string | null;
};
/** A scholarship saved from search. Its stage is changed here, as it has no page in Discover. */
function TrackedDiscovery({ item }: { item: TrackedItem }) {
  const client = useQueryClient();
  const refresh = () => {
    client.invalidateQueries({ queryKey: ["tracker"] });
    client.invalidateQueries({ queryKey: ["discovery"] });
  };
  const move = useMutation({
    mutationFn: (status: string) =>
      api(`/discovery/${item.slug}/track`, {
        method: "PUT",
        body: JSON.stringify({
          status,
          notes: item.tracking.notes,
          checklist: item.tracking.checklist,
        }),
      }),
    onSuccess: refresh,
  });
  const remove = useMutation({
    mutationFn: () => api(`/discovery/${item.slug}/track`, { method: "DELETE" }),
    onSuccess: refresh,
  });
  return (
    <article className="panel tracker-card">
      <strong>
        {item.scholarship_id ? (
          <Link href={`/scholarships/${item.scholarship_id}`}>{item.name}</Link>
        ) : (
          <a href={item.official_url} target="_blank" rel="noreferrer">
            {item.name}
          </a>
        )}
      </strong>
      <span className="split field-hint">
        <span>
          <CalendarDays size={13} />{" "}
          {item.application_deadline ? formatDate(item.application_deadline) : "No deadline"}
        </span>
        <StatusPill status={item.status} label={item.label} />
      </span>
      <span className="tracker-card-actions">
        <select
          aria-label={`Stage of ${item.name}`}
          value={item.tracking.status}
          disabled={move.isPending}
          onChange={(e) => move.mutate(e.target.value)}
        >
          {TRACK_STATUSES.map((status) => (
            <option key={status}>{status}</option>
          ))}
        </select>
        <Button
          size="sm"
          variant="ghost"
          disabled={remove.isPending}
          onClick={() => remove.mutate()}
        >
          Remove
        </Button>
      </span>
      {(move.error || remove.error) && (
        <span className="field-error">{(move.error || remove.error)?.message}</span>
      )}
    </article>
  );
}
export function TrackerPage() {
  const q = useQuery({
    queryKey: ["tracker"],
    queryFn: () => api<{ items: TrackedItem[] }>("/tracker"),
  });
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorState error={q.error} retry={() => q.refetch()} />;
  const items = q.data?.items || [];
  return (
    <>
      <PageHeader
        eyebrow="DEADLINES & PROGRESS"
        title="Application tracker"
        description="Scholarships you are tracking, ordered by deadline."
      >
        <Button asChild variant="outline">
          <Link href="/scholarships/new">Find scholarships</Link>
        </Button>
      </PageHeader>
      {items.length ? (
        <div className="tracker-board">
          {TRACK_STATUSES.map((status) => {
            const col = items.filter((i) => i.tracking.status === status);
            return (
              <section key={status} className="tracker-column">
                <h3>
                  {status} <b>{col.length}</b>
                </h3>
                {col.map((s) => {
                  if (s.kind === "discovery") return <TrackedDiscovery key={s.slug} item={s} />;
                  const total = Object.keys(s.tracking.checklist).length;
                  const done = Object.values(s.tracking.checklist).filter(Boolean).length;
                  return (
                    <Link key={s.slug} href={`/discover/${s.slug}`} className="panel tracker-card">
                      <strong>{s.name}</strong>
                      <span className="split field-hint">
                        <span>
                          <CalendarDays size={13} />{" "}
                          {s.application_deadline
                            ? formatDate(s.application_deadline)
                            : "No deadline"}
                        </span>
                        <StatusPill status={s.status} label={s.label} />
                      </span>
                      {s.status === "Open" && s.days_left != null && (
                        <span className={`deadline-chip ${s.days_left <= 14 ? "urgent" : ""}`}>
                          {s.days_left} days left
                        </span>
                      )}
                      {total > 0 && (
                        <>
                          <div
                            className="progress-bar"
                            aria-label={`${done} of ${total} checklist items done`}
                          >
                            <span style={{ width: `${(done / total) * 100}%` }} />
                          </div>
                          <span className="field-hint">
                            {done}/{total} checklist items
                          </span>
                        </>
                      )}
                    </Link>
                  );
                })}
              </section>
            );
          })}
        </div>
      ) : (
        <Empty
          title="You are not tracking any scholarship yet"
          description="Search for a scholarship and choose “Save to tracker”, or open one in Discover and choose “Start tracking”."
        >
          <Button asChild>
            <Link href="/scholarships/new">Find scholarships</Link>
          </Button>
        </Empty>
      )}
    </>
  );
}
