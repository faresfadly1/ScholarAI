"use client";
import Link from "next/link";
import { useState } from "react";
import { useSearchParams } from "next/navigation";
import { useMutation, useQueries, useQuery, useQueryClient } from "@tanstack/react-query";
import { ChevronLeft } from "lucide-react";
import { api } from "@/lib/api";
import { formatDate } from "@/lib/utils";
import type { DiscoveryItem } from "@/types";
import type { CatalogScholarship, Eligibility, ExternalEnvelope } from "@/types/genai";
import { CheckEligibility } from "./check-eligibility";
import { Due } from "./entry";
import {
  COUNTRY,
  duration,
  Funding,
  fundingText,
  LEVELS,
  levels,
  type Listing,
  loadListing,
  SaveButton,
  short,
  STATUS_TEXT,
} from "./listing";
import { Progress } from "./progress";
import { Button } from "./ui/button";
import { Empty, ErrorState, Loading, More, PageHeader } from "./ui/common";

const NOT_STATED = "Not stated";
const Back = () => (
  <Link href="/discover" className="back-link">
    <ChevronLeft size={18} aria-hidden /> Discover
  </Link>
);

export function ListingPage({ slug }: { slug: string }) {
  const q = useQuery({ queryKey: ["listing", slug], queryFn: () => loadListing(slug) });
  if (q.isLoading) return <Loading />;
  if (q.error || !q.data)
    return (
      <>
        <Back />
        <ErrorState error={q.error} retry={() => q.refetch()} />
      </>
    );
  return q.data.kind === "discovery" ? (
    <DiscoveryDetail item={q.data.item} />
  ) : (
    <CatalogDetail s={q.data.item} />
  );
}

function DiscoveryDetail({ item }: { item: DiscoveryItem }) {
  const note =
    item.status_note ||
    item.change_note ||
    (item.stale ? "This was checked a while ago. Confirm the details on the official page." : "");
  return (
    <>
      <PageHeader
        before={<Back />}
        title={item.name}
        description={item.universities.length ? short(item.universities, 4) : item.provider}
      />
      {item.summary && <p>{item.summary}</p>}
      <dl className="facts">
        <div>
          <dt className="sr-only">Deadline</dt>
          <dd>
            <Due
              deadline={item.deadline}
              daysLeft={item.days_left}
              status={item.status}
              opens={item.opens}
            />
          </dd>
        </div>
        <div>
          <dt>Applications</dt>
          <dd>
            {STATUS_TEXT[item.status]}
            {item.opens && item.status === "Upcoming" && (
              <span>Opens {formatDate(item.opens)}</span>
            )}
            {item.deadline_note && <span>{item.deadline_note}</span>}
          </dd>
        </div>
        <div>
          <dt>Funding</dt>
          <dd>
            {fundingText(item)}
            {item.funding_summary && <span>{item.funding_summary}</span>}
          </dd>
        </div>
        <div>
          <dt>Study level</dt>
          <dd>
            {levels(item.degree_levels) || NOT_STATED}
            {duration(item) && <span>{duration(item)}</span>}
          </dd>
        </div>
        <div>
          <dt>Country</dt>
          <dd>{short(item.country_names, 6) || NOT_STATED}</dd>
        </div>
        {item.field_names.length > 0 && (
          <div>
            <dt>Subjects</dt>
            <dd>{short(item.field_names, 4)}</dd>
          </div>
        )}
      </dl>
      {item.kind === "programme" && (
        <p className="notice">
          This is a study programme. A place on it does not include funding unless you also win one
          of its scholarships.
        </p>
      )}
      {note && <p className="notice is-due">{note}</p>}
      <div className="actions">
        <CheckEligibility slug={item.slug} scholarshipId={item.scholarship_id} />
        <SaveButton item={item} />
        <Button asChild variant="outline">
          <a href={item.official_url} target="_blank" rel="noreferrer">
            Official page
          </a>
        </Button>
        <Button asChild variant="ghost">
          <Link
            href={`/assistant?q=${encodeURIComponent(`What are the requirements for ${item.name}?`)}`}
          >
            Ask the assistant
          </Link>
        </Button>
      </div>
      <section className="section" aria-labelledby="req">
        <h2 id="req">Requirements we found</h2>
        {item.eligibility.length ? (
          <>
            <ul className="entries">
              {item.eligibility.map((e) => (
                <li
                  key={e.text}
                  style={{ padding: "12px 0", borderBottom: "1px solid var(--line)" }}
                >
                  <q>{e.text}</q>
                </li>
              ))}
            </ul>
            <p className="hint">
              Quoted from the{" "}
              <a href={item.eligibility[0].url} target="_blank" rel="noreferrer">
                official page
              </a>
              . The page may list more.
            </p>
          </>
        ) : (
          <p className="muted">
            None recorded yet. Checking your eligibility reads the official page for you.
          </p>
        )}
      </section>
      <p className="hint">
        Source:{" "}
        <a href={item.source.url} target="_blank" rel="noreferrer">
          {item.source.name}
        </a>
        . Last checked {formatDate(item.last_verified)}.
      </p>
      <Progress slug={item.slug} />
    </>
  );
}

/** Calls whose rules and amounts are recorded one by one, each with its page in the official PDF. */
function CatalogDetail({ s }: { s: CatalogScholarship }) {
  return (
    <>
      <PageHeader before={<Back />} title={s.name} description={s.summary} />
      <dl className="facts">
        <div>
          <dt className="sr-only">Deadline</dt>
          <dd>
            <Due
              deadline={s.application_deadline}
              daysLeft={s.days_left ?? null}
              status={s.status}
              opens={s.application_opens}
            />
          </dd>
        </div>
        <div>
          <dt>Applications</dt>
          <dd>
            {STATUS_TEXT[s.status]}
            <span>{s.deadline_note}</span>
          </dd>
        </div>
        <div>
          <dt>Study level</dt>
          <dd>{levels(s.degree_levels)}</dd>
        </div>
        <div>
          <dt>Country</dt>
          <dd>{COUNTRY[s.host_country] || s.host_country}</dd>
        </div>
      </dl>
      {s.status === "Closed" && (
        <p className="notice is-due">
          This call has closed. The next one can have different rules and dates.
        </p>
      )}
      <div className="actions">
        <TrackCatalog s={s} />
        <Button asChild variant="outline">
          <a href={s.official_url} target="_blank" rel="noreferrer">
            Official page
          </a>
        </Button>
        <Button asChild variant="ghost">
          <Link
            href={`/assistant?q=${encodeURIComponent(`What are the eligibility requirements for ${s.name}?`)}`}
          >
            Ask the assistant
          </Link>
        </Button>
      </div>
      <ProfileCheck s={s} />
      <CatalogFunding s={s} />
      <section className="section" aria-labelledby="rules">
        <h2 id="rules">Requirements</h2>
        <div>
          {s.requirements?.map((r) => (
            <details className="need" key={r.id}>
              <summary>
                <span className="need-title">
                  {r.label}
                  {(r.degree_level || !r.mandatory) && (
                    <small>
                      {[r.degree_level && LEVELS[r.degree_level], !r.mandatory && "for information"]
                        .filter(Boolean)
                        .join(", ")}
                    </small>
                  )}
                </span>
              </summary>
              <Quote page={r.page} quote={r.quote} title={s.source.title} />
            </details>
          ))}
        </div>
      </section>
      <div>
        <More title="Look up a host university">
          <InstitutionLookup country={s.host_country} />
        </More>
      </div>
      <p className="hint">
        Source: {s.source.title}
        {s.source.version && ` (${s.source.version})`}. Last checked{" "}
        {formatDate(s.last_verified_at)}.
      </p>
      <Progress slug={s.slug} />
    </>
  );
}

function Quote({
  page,
  quote,
  title,
}: {
  page: number | null;
  quote: string;
  title?: string | null;
}) {
  return (
    <div className="need-body">
      <blockquote>{quote}</blockquote>
      <p className="hint">
        {title || "Official call"}
        {page != null && `, page ${page}`}
      </p>
    </div>
  );
}

function TrackCatalog({ s }: { s: CatalogScholarship }) {
  const client = useQueryClient();
  const save = useMutation({
    mutationFn: () =>
      api(`/tracker/${s.slug}`, {
        method: "PUT",
        body: JSON.stringify({ status: "Interested", notes: "", checklist: {} }),
      }),
    onSuccess: () => {
      client.invalidateQueries({ queryKey: ["applications"] });
      client.invalidateQueries({ queryKey: ["listing", s.slug] });
    },
  });
  if (s.tracking) return null;
  return (
    <Button disabled={save.isPending} onClick={() => save.mutate()}>
      {save.isPending ? "Saving…" : "Save"}
    </Button>
  );
}

function CatalogFunding({ s }: { s: CatalogScholarship }) {
  const [target, setTarget] = useState("");
  const currency = s.funding?.find((f) => f.amount && f.currency)?.currency;
  const fx = useQuery({
    queryKey: ["fx", currency, target],
    queryFn: () =>
      api<ExternalEnvelope<{ base: string; date: string; rates: Record<string, number> }>>(
        `/external/fx?amount=1&currency=${currency}&targets=${target}`,
      ),
    enabled: !!currency && !!target && currency !== target,
    retry: false,
  });
  const rate = fx.data?.data?.rates?.[target];
  if (!s.funding?.length) return null;
  return (
    <section className="section" aria-labelledby="money">
      <div className="section-head">
        <h2 id="money">What it pays</h2>
        {currency && (
          <label className="toolbar">
            <span className="hint">Convert to</span>
            <select
              style={{ width: "auto" }}
              value={target}
              onChange={(e) => setTarget(e.target.value)}
            >
              <option value="">{currency}</option>
              {["USD", "EUR", "TRY", "GBP"].map((c) => (
                <option key={c}>{c}</option>
              ))}
            </select>
          </label>
        )}
      </div>
      <div>
        {s.funding.map((f, i) => (
          <details className="need" key={i}>
            <summary>
              <span className="need-title">
                <span>
                  {f.item}
                  {f.degree_level && ` (${LEVELS[f.degree_level]})`}
                </span>
                {f.amount != null && (
                  <strong>
                    {f.amount.toLocaleString("en-GB")} {f.currency}
                    {f.period && ` per ${f.period.replace(/^per /, "")}`}
                    {rate &&
                      f.currency === currency &&
                      `, about ${Math.round(f.amount * rate).toLocaleString("en-GB")} ${target}`}
                  </strong>
                )}
                {f.note && <small>{f.note}</small>}
              </span>
            </summary>
            <Quote page={f.page} quote={f.quote} title={s.source.title} />
          </details>
        ))}
      </div>
      {target && target !== currency && (
        <p className="hint" role="status">
          {fx.isFetching
            ? "Getting the exchange rate…"
            : fx.data?.data
              ? `Rate from ${fx.data.provider}, ${fx.data.data.date}. The official amount is in ${currency}.`
              : "The exchange rate is not available now."}
        </p>
      )}
    </section>
  );
}

function ProfileCheck({ s }: { s: CatalogScholarship }) {
  const [level, setLevel] = useState(s.degree_levels[0] || "");
  const check = useMutation({
    mutationFn: () =>
      api<Eligibility>(`/catalog/scholarships/${s.slug}/eligibility`, {
        method: "POST",
        body: JSON.stringify({ level: level || null, use_profile: true }),
      }),
  });
  const r = check.data;
  const words = {
    met: "Met",
    not_met: "Not met",
    unknown: "Not known",
    informational: "Read this",
  };
  return (
    <section className="section" aria-labelledby="pc">
      <h2 id="pc">Check my profile against the rules</h2>
      <div className="inline-edit" style={{ maxWidth: 460 }}>
        <select
          aria-label="Study level to check"
          value={level}
          onChange={(e) => setLevel(e.target.value)}
        >
          {s.degree_levels.map((d) => (
            <option key={d} value={d}>
              {LEVELS[d]}
            </option>
          ))}
        </select>
        <Button variant="outline" onClick={() => check.mutate()} disabled={check.isPending}>
          {check.isPending ? "Checking…" : "Check"}
        </Button>
      </div>
      {check.error && (
        <p className="error-message" role="alert">
          {check.error.message}
        </p>
      )}
      {r && (
        <div className="section" role="status">
          <div
            className={`verdict ${r.overall === "not_eligible" ? "bad" : r.overall === "needs_information" ? "open" : "good"}`}
          >
            <div>
              <h3>
                {r.overall === "not_eligible"
                  ? "You do not meet at least one rule"
                  : r.overall === "needs_information"
                    ? "Your profile is missing information"
                    : "You meet the rules we could check"}
              </h3>
              <p>
                {r.summary.met} met, {r.summary.not_met} not met, {r.summary.unknown} not known.
              </p>
              {r.missing_information.length > 0 && (
                <p>
                  <Link href="/profile">Add to your profile</Link>:{" "}
                  {r.missing_information.join(", ")}.
                </p>
              )}
            </div>
          </div>
          <div>
            {r.results.map((row, i) => (
              <details className="need" key={i}>
                <summary>
                  <span
                    className={
                      row.status === "met"
                        ? "tone-good"
                        : row.status === "not_met"
                          ? "tone-bad"
                          : "muted"
                    }
                    style={{ flex: "0 0 86px" }}
                  >
                    {words[row.status]}
                  </span>
                  <span className="need-title">
                    {row.requirement}
                    <small>{row.reason}</small>
                  </span>
                </summary>
                <Quote page={row.page} quote={row.quote} title={s.source.title} />
              </details>
            ))}
          </div>
        </div>
      )}
    </section>
  );
}

type Institution = {
  ror: ExternalEnvelope<{
    match: {
      name: string;
      country: string;
      city: string;
      website: string | null;
      established: number | null;
    } | null;
  }>;
  openalex: ExternalEnvelope<{
    match: { works_count: number; h_index: number | null; top_topics: string[] } | null;
  }>;
};
const SUGGESTED: Record<string, string[]> = {
  KR: ["Seoul National University", "KAIST", "Korea University"],
  HU: ["Eötvös Loránd University", "University of Debrecen"],
};
function InstitutionLookup({ country }: { country: string }) {
  const [name, setName] = useState(""),
    [submitted, setSubmitted] = useState("");
  const q = useQuery({
    queryKey: ["institution", submitted],
    queryFn: () => api<Institution>(`/external/institution?name=${encodeURIComponent(submitted)}`),
    enabled: submitted.length >= 3,
    retry: false,
  });
  const ror = q.data?.ror.data?.match,
    oa = q.data?.openalex.data?.match;
  return (
    <>
      <form
        className="inline-edit"
        style={{ maxWidth: 520 }}
        onSubmit={(e) => {
          e.preventDefault();
          setSubmitted(name.trim());
        }}
      >
        <input
          value={name}
          onChange={(e) => setName(e.target.value)}
          aria-label="University name"
          placeholder="University name"
          list="host-universities"
        />
        <datalist id="host-universities">
          {(SUGGESTED[country] || []).map((s) => (
            <option key={s} value={s} />
          ))}
        </datalist>
        <Button type="submit" variant="outline" disabled={name.trim().length < 3}>
          Look up
        </Button>
      </form>
      {q.isFetching && <Loading text="Looking it up…" />}
      {q.error && <p className="error-message">{q.error.message}</p>}
      {q.data && !q.isFetching && (
        <div className="section" role="status">
          {ror ? (
            <p>
              <strong>{ror.name}</strong>, {ror.city}, {ror.country}
              {ror.established && `, founded ${ror.established}`}.{" "}
              {ror.website && (
                <a href={ror.website} target="_blank" rel="noreferrer">
                  Website
                </a>
              )}
            </p>
          ) : (
            <p>No university with this name was found.</p>
          )}
          {oa && (
            <p className="muted">
              {oa.works_count.toLocaleString("en-GB")} published works.{" "}
              {oa.top_topics.length > 0 &&
                `Main research topics: ${oa.top_topics.slice(0, 3).join("; ")}.`}
            </p>
          )}
          <p className="hint">Data from the Research Organization Registry and OpenAlex.</p>
        </div>
      )}
    </>
  );
}

// ------------------------------------------------------------------------------------- compare
type Row = [string, (l: Listing) => React.ReactNode];
const ROWS: Row[] = [
  [
    "Deadline",
    ({ kind, item }) => {
      const d = kind === "discovery" ? item.deadline : item.application_deadline;
      return (
        <>
          <strong>{d ? formatDate(d) : NOT_STATED}</strong>
          <br />
          {STATUS_TEXT[item.status]}
        </>
      );
    },
  ],
  [
    "Type",
    (l) =>
      l.kind === "discovery" && l.item.kind === "programme" ? "Study programme" : "Scholarship",
  ],
  [
    "Funding",
    (l) =>
      l.kind === "discovery" ? (
        <Funding item={l.item} />
      ) : (
        <ul>
          {l.item.funding
            ?.filter((f) => f.amount)
            .map((f, i) => (
              <li key={i}>
                {f.item}: {f.amount?.toLocaleString("en-GB")} {f.currency}
                {f.degree_level && ` (${LEVELS[f.degree_level]})`}
              </li>
            ))}
        </ul>
      ),
  ],
  ["Study level", ({ item }) => levels(item.degree_levels) || NOT_STATED],
  [
    "Country",
    (l) =>
      l.kind === "discovery"
        ? short(l.item.country_names, 5) || NOT_STATED
        : COUNTRY[l.item.host_country] || l.item.host_country,
  ],
  ["Length", (l) => (l.kind === "discovery" && duration(l.item)) || NOT_STATED],
  [
    "Requirements found",
    (l) => {
      const list =
        l.kind === "discovery"
          ? l.item.eligibility.map((e) => e.text)
          : (l.item.requirements || []).filter((r) => r.mandatory).map((r) => r.label);
      return list.length ? (
        <ul style={{ display: "grid", gap: 8 }}>
          {list.slice(0, 6).map((t) => (
            <li key={t}>{t}</li>
          ))}
          {list.length > 6 && <li className="muted">and {list.length - 6} more</li>}
        </ul>
      ) : (
        "None recorded"
      );
    },
  ],
  [
    "Last checked",
    (l) => formatDate(l.kind === "discovery" ? l.item.last_verified : l.item.last_verified_at),
  ],
  [
    "Apply",
    ({ item }) => (
      <a href={item.official_url} target="_blank" rel="noreferrer">
        Official page<span className="sr-only"> of {item.name}</span>
      </a>
    ),
  ],
];
export function CompareListings() {
  const slugs = (useSearchParams().get("slugs") || "").split(",").filter(Boolean).slice(0, 4);
  const all = useQueries({
    queries: slugs.map((slug) => ({
      queryKey: ["listing", slug],
      queryFn: () => loadListing(slug),
    })),
  });
  const found = all.flatMap((q) => (q.data ? [q.data] : []));
  return (
    <>
      <PageHeader before={<Back />} title="Compare scholarships" />
      {all.some((q) => q.isLoading) ? (
        <Loading />
      ) : found.length ? (
        <div className="table-scroll" tabIndex={0} role="region" aria-label="Comparison">
          <table className="compare-table">
            <thead>
              <tr>
                <td />
                {found.map((l) => (
                  <th key={l.item.slug} scope="col">
                    <Link href={`/discover/${l.item.slug}`}>{l.item.name}</Link>
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {ROWS.map(([name, cell]) => (
                <tr key={name}>
                  <th scope="row">{name}</th>
                  {found.map((l) => (
                    <td key={l.item.slug}>{cell(l)}</td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <Empty title="Nothing to compare" description="Choose “Compare” on two or three results.">
          <Button asChild>
            <Link href="/discover">Go to Discover</Link>
          </Button>
        </Empty>
      )}
    </>
  );
}
