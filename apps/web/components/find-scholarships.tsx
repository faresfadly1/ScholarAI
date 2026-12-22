"use client";
import Link from "next/link";
import { useId, useState } from "react";
import { useSearchParams } from "next/navigation";
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import * as Dialog from "@radix-ui/react-dialog";
import {
  Bookmark,
  BookmarkCheck,
  CalendarDays,
  Check,
  ChevronLeft,
  ChevronRight,
  Clock,
  ExternalLink,
  Globe2,
  GraduationCap,
  Info,
  Landmark,
  Plus,
  Search,
  ShieldCheck,
  SlidersHorizontal,
  Wallet,
  X,
} from "lucide-react";
import { api } from "@/lib/api";
import {
  activeFilters,
  clearFilters,
  type FacetName,
  setPage,
  toApiQuery,
  toggleValue,
} from "@/lib/discovery";
import { formatDate } from "@/lib/utils";
import type { DiscoveryFacet, DiscoveryItem, DiscoveryResult, Scholarship } from "@/types";
import { Button } from "./ui/button";
import { Empty, ErrorState, Loading } from "./ui/common";

const FILTERS: { name: FacetName; label: string; open?: boolean }[] = [
  { name: "status", label: "Application status", open: true },
  { name: "level", label: "Study level", open: true },
  { name: "funding", label: "Funding", open: true },
  { name: "country", label: "Country", open: true },
  { name: "field", label: "Field of study" },
  { name: "university", label: "University" },
  { name: "duration", label: "Duration and credits" },
  { name: "year", label: "Academic year" },
  { name: "source", label: "Source" },
];
const SORTS = [
  { value: "relevance", label: "Best match" },
  { value: "deadline", label: "Nearest deadline" },
  { value: "name", label: "Name A–Z" },
  { value: "verified", label: "Recently verified" },
];

/** Search state lives in the address, so results can be bookmarked, shared and reached with Back.
 * A choice shows at once; the address follows without asking the server for the page again. */
function useSearchState() {
  const address = useSearchParams().toString();
  const [state, setState] = useState({ address, query: address });
  if (state.address !== address) setState({ address, query: address });
  const update = (next: URLSearchParams) => {
    const query = next.toString();
    setState({ address, query });
    window.history.replaceState(
      null,
      "",
      query ? `${window.location.pathname}?${query}` : window.location.pathname,
    );
  };
  return { params: new URLSearchParams(state.query), update };
}

export function FindScholarships() {
  const { params, update } = useSearchState();
  const [sheet, setSheet] = useState(false);
  const query = toApiQuery(params);
  const q = useQuery({
    queryKey: ["discovery", query],
    queryFn: () => api<DiscoveryResult>(`/discovery?${query}`),
    placeholderData: keepPreviousData,
  });
  const chips = activeFilters(params, q.data?.facets);
  const filters = <Filters params={params} update={update} facets={q.data?.facets} />;
  const total = q.data?.total ?? 0;
  return (
    <div className="finder">
      <form
        className="finder-search"
        role="search"
        key={params.get("q") || ""}
        onSubmit={(e) => {
          e.preventDefault();
          const value = String(new FormData(e.currentTarget).get("q") || "").trim();
          const next = setPage(params, 1);
          if (value) next.set("q", value);
          else next.delete("q");
          update(next);
        }}
      >
        <label className="finder-keywords">
          <span className="sr-only">Keywords</span>
          <Search size={18} aria-hidden />
          <input
            name="q"
            type="search"
            defaultValue={params.get("q") || ""}
            maxLength={200}
            placeholder="Scholarship, university, country or subject"
          />
        </label>
        <Button type="submit">Search</Button>
        <Dialog.Root open={sheet} onOpenChange={setSheet}>
          <Dialog.Trigger asChild>
            <Button type="button" variant="outline" className="finder-open-filters">
              <SlidersHorizontal size={16} /> Filters
              {chips.length > 0 && <b className="finder-count">{chips.length}</b>}
            </Button>
          </Dialog.Trigger>
          <Dialog.Portal>
            <Dialog.Overlay className="modal-overlay" />
            <Dialog.Content className="finder-sheet" aria-describedby={undefined}>
              <div className="finder-sheet-head">
                <Dialog.Title>Filters</Dialog.Title>
                <Dialog.Close asChild>
                  <Button variant="ghost" size="icon" aria-label="Close filters">
                    <X size={20} />
                  </Button>
                </Dialog.Close>
              </div>
              <div className="finder-sheet-body">{filters}</div>
              <div className="finder-sheet-foot">
                <Button
                  type="button"
                  variant="outline"
                  disabled={!chips.length}
                  onClick={() => update(clearFilters(params))}
                >
                  Clear filters
                </Button>
                <Dialog.Close asChild>
                  <Button type="button">
                    Show {total} {total === 1 ? "result" : "results"}
                  </Button>
                </Dialog.Close>
              </div>
            </Dialog.Content>
          </Dialog.Portal>
        </Dialog.Root>
      </form>
      <div className="finder-layout">
        <aside className="panel finder-filters" aria-label="Filters">
          <div className="finder-filters-head">
            <h2>Filter by</h2>
            {chips.length > 0 && (
              <button
                type="button"
                className="text-link"
                onClick={() => update(clearFilters(params))}
              >
                Clear filters
              </button>
            )}
          </div>
          {filters}
        </aside>
        <section aria-label="Search results" className="finder-results">
          <div className="finder-bar">
            <p role="status" aria-live="polite">
              {q.isLoading ? (
                "Searching…"
              ) : (
                <>
                  <strong>{total}</strong> of {q.data?.catalog_total ?? 0} scholarships
                </>
              )}
            </p>
            <label className="finder-sort">
              <span>Sort by</span>
              <select
                value={params.get("sort") || "relevance"}
                onChange={(e) => {
                  const next = setPage(params, 1);
                  if (e.target.value === "relevance") next.delete("sort");
                  else next.set("sort", e.target.value);
                  update(next);
                }}
              >
                {SORTS.map((s) => (
                  <option key={s.value} value={s.value}>
                    {s.label}
                  </option>
                ))}
              </select>
            </label>
          </div>
          {chips.length > 0 && (
            <ul className="finder-chips" aria-label="Active filters">
              {chips.map((c) => (
                <li key={`${c.name}-${c.value}`}>
                  <button type="button" onClick={() => update(c.without)}>
                    {c.label} <X size={13} aria-hidden />
                    <span className="sr-only">Remove filter</span>
                  </button>
                </li>
              ))}
            </ul>
          )}
          {q.isLoading ? (
            <Loading text="Searching official scholarships…" />
          ) : q.error ? (
            <ErrorState error={q.error} retry={() => q.refetch()} />
          ) : q.data?.items.length ? (
            <>
              <ul className="finder-list" aria-busy={q.isPlaceholderData}>
                {q.data.items.map((item) => (
                  <li key={item.slug}>
                    <ResultCard item={item} />
                  </li>
                ))}
              </ul>
              <Pagination
                page={q.data.page}
                pages={q.data.pages}
                go={(page) => {
                  update(setPage(params, page));
                  window.scrollTo({ top: 0 });
                }}
              />
            </>
          ) : (
            <Empty
              title="No scholarship matches this search"
              description="Try fewer filters or a broader keyword. You can also import a scholarship yourself from its official page, PDF or Word guide."
            >
              <div className="actions">
                <Button variant="outline" onClick={() => update(new URLSearchParams())}>
                  Clear search and filters
                </Button>
                <Button asChild>
                  <Link href="/scholarships/new?tab=import">Import your own</Link>
                </Button>
              </div>
            </Empty>
          )}
          <Sources />
        </section>
      </div>
    </div>
  );
}

function Filters({
  params,
  update,
  facets,
}: {
  params: URLSearchParams;
  update: (next: URLSearchParams) => void;
  facets?: DiscoveryResult["facets"];
}) {
  const setDate = (name: string, value: string) => {
    const next = setPage(params, 1);
    if (value) next.set(name, value);
    else next.delete(name);
    update(next);
  };
  return (
    <div className="finder-groups">
      {FILTERS.slice(0, 1).map((f) => (
        <FacetGroup key={f.name} {...f} {...{ params, update }} options={facets?.[f.name]} />
      ))}
      <fieldset className="finder-dates">
        <legend>Application deadline</legend>
        <label>
          From
          <input
            type="date"
            value={params.get("deadline_from") || ""}
            max={params.get("deadline_to") || undefined}
            onChange={(e) => setDate("deadline_from", e.target.value)}
          />
        </label>
        <label>
          Until
          <input
            type="date"
            value={params.get("deadline_to") || ""}
            min={params.get("deadline_from") || undefined}
            onChange={(e) => setDate("deadline_to", e.target.value)}
          />
        </label>
      </fieldset>
      {FILTERS.slice(1).map((f) => (
        <FacetGroup key={f.name} {...f} {...{ params, update }} options={facets?.[f.name]} />
      ))}
    </div>
  );
}

function FacetGroup({
  name,
  label,
  open,
  options = [],
  params,
  update,
}: {
  name: FacetName;
  label: string;
  open?: boolean;
  options?: DiscoveryFacet[];
  params: URLSearchParams;
  update: (next: URLSearchParams) => void;
}) {
  const id = useId();
  const [text, setText] = useState("");
  const chosen = params.getAll(name);
  const long = options.length > 10;
  const visible = options.filter(
    (o) => chosen.includes(o.value) || o.label.toLowerCase().includes(text.trim().toLowerCase()),
  );
  if (!options.length) return null;
  return (
    <details className="finder-group" open={open || chosen.length > 0}>
      <summary>
        {label}
        {chosen.length > 0 && <b className="finder-count">{chosen.length}</b>}
      </summary>
      {long && (
        <input
          type="text"
          value={text}
          onChange={(e) => setText(e.target.value)}
          placeholder={`Find ${label.toLowerCase()}`}
          aria-label={`Find ${label.toLowerCase()}`}
        />
      )}
      <div className={long ? "finder-options is-long" : "finder-options"} role="group">
        {visible.map((o) => (
          <label key={o.value} htmlFor={`${id}-${o.value}`}>
            <input
              id={`${id}-${o.value}`}
              type="checkbox"
              checked={chosen.includes(o.value)}
              onChange={() => update(toggleValue(params, name, o.value))}
            />
            <span>{o.label}</span>
            <small>{o.count}</small>
          </label>
        ))}
        {!visible.length && <p className="field-hint">Nothing matches “{text}”.</p>}
      </div>
    </details>
  );
}

const LEVELS: Record<string, string> = {
  bachelor: "Bachelor's",
  master: "Master's",
  doctoral: "PhD",
};
const FUNDING: Record<string, string> = {
  full: "Fully funded",
  partial: "Partially funded",
  unknown: "Not available",
};
const NOT_AVAILABLE = "Not available";

function short(values: string[], limit: number) {
  return values.length > limit
    ? `${values.slice(0, limit).join(", ")} and ${values.length - limit} more`
    : values.join(", ");
}

export function StatusBadge({ status, label }: { status: string; label: string }) {
  return <span className={`finder-status is-${status.toLowerCase()}`}>{label}</span>;
}

function ResultCard({ item }: { item: DiscoveryItem }) {
  const client = useQueryClient();
  const refresh = () => {
    client.invalidateQueries({ queryKey: ["discovery"] });
    client.invalidateQueries({ queryKey: ["tracker"] });
    client.invalidateQueries({ queryKey: ["scholarships"] });
  };
  const add = useMutation({
    mutationFn: () => api<Scholarship>(`/discovery/${item.slug}/add`, { method: "POST" }),
    onSuccess: refresh,
  });
  const track = useMutation({
    mutationFn: () =>
      item.tracking
        ? api(`/discovery/${item.slug}/track`, { method: "DELETE" })
        : api(`/discovery/${item.slug}/track`, {
            method: "PUT",
            body: JSON.stringify({ status: "Interested" }),
          }),
    onSuccess: refresh,
  });
  const mine = item.scholarship_id || add.data?.id;
  const levels = item.degree_levels.map((l) => LEVELS[l]).join(", ");
  const months = item.duration_months.length
    ? `${item.duration_months.join(" or ")} months${item.source_key === "erasmus_mundus" ? ` (${item.duration_months.map((m) => m * 5).join(" or ")} ECTS)` : ""}`
    : "";
  return (
    <article className="panel finder-card">
      <header>
        <div>
          <h3>{item.name}</h3>
          <p className="finder-provider">
            <Landmark size={14} aria-hidden />
            {item.universities.length ? short(item.universities, 3) : item.provider}
          </p>
        </div>
        <StatusBadge status={item.status} label={item.label} />
      </header>
      {item.summary && <p className="finder-summary">{item.summary}</p>}
      <dl className="finder-facts">
        <div>
          <dt>
            <Globe2 size={14} aria-hidden /> Country
          </dt>
          <dd>{item.country_names.length ? short(item.country_names, 4) : NOT_AVAILABLE}</dd>
        </div>
        <div>
          <dt>
            <GraduationCap size={14} aria-hidden /> Degree level
          </dt>
          <dd>
            {levels || NOT_AVAILABLE}
            {months && <span>{months}</span>}
          </dd>
        </div>
        <div>
          <dt>
            <Wallet size={14} aria-hidden /> Funding
          </dt>
          <dd>
            {FUNDING[item.funding_type]}
            {item.funding_summary && <span>{item.funding_summary}</span>}
          </dd>
        </div>
        <div>
          <dt>
            <CalendarDays size={14} aria-hidden /> Deadline
          </dt>
          <dd>
            {item.deadline ? formatDate(item.deadline) : NOT_AVAILABLE}
            {item.status === "Open" && item.days_left != null && (
              <span className={item.days_left <= 14 ? "finder-urgent" : ""}>
                {item.days_left === 0
                  ? "Last day today"
                  : `${item.days_left} ${item.days_left === 1 ? "day" : "days"} left`}
              </span>
            )}
            {item.deadline_note && <span>{item.deadline_note}</span>}
          </dd>
        </div>
      </dl>
      {(item.status_note || item.change_note || item.stale) && (
        <p className="info-box">
          <Info size={15} aria-hidden />
          <span>
            {item.status_note ||
              item.change_note ||
              `Last checked ${item.verification_age_days} days ago. Confirm the details on the official page.`}
          </span>
        </p>
      )}
      <details className="finder-eligibility">
        <summary>Eligibility requirements</summary>
        {item.eligibility.length ? (
          <>
            <ul>
              {item.eligibility.map((e) => (
                <li key={e.text}>
                  <q>{e.text}</q>
                </li>
              ))}
            </ul>
            <p className="field-hint">
              Quoted from the{" "}
              <a href={item.eligibility[0].url} target="_blank" rel="noreferrer">
                official page
              </a>
              . The list may not be complete.
            </p>
          </>
        ) : (
          <p>
            Not available here. Add the scholarship and we will read its official page, or check the
            page yourself.
          </p>
        )}
      </details>
      {(add.error || track.error) && (
        <p className="error-message" role="alert">
          {(add.error || track.error)?.message}
        </p>
      )}
      <footer>
        <p className="finder-source">
          <ShieldCheck size={14} aria-hidden />
          <span>
            Source:{" "}
            <a href={item.source.url} target="_blank" rel="noreferrer">
              {item.source.name}
            </a>
            . Last verified {formatDate(item.last_verified)}.
          </span>
        </p>
        <div className="actions">
          {mine ? (
            <Button asChild>
              <Link href={`/scholarships/${mine}`}>
                <Check size={16} /> Open and analyze
              </Link>
            </Button>
          ) : (
            <Button disabled={add.isPending} onClick={() => add.mutate()}>
              <Plus size={16} /> {add.isPending ? "Adding…" : "Add scholarship"}
            </Button>
          )}
          <Button
            variant="outline"
            aria-pressed={!!item.tracking}
            disabled={track.isPending}
            onClick={() => track.mutate()}
          >
            {item.tracking ? <BookmarkCheck size={16} /> : <Bookmark size={16} />}
            {item.tracking ? "Saved to tracker" : "Save to tracker"}
          </Button>
          <Button asChild variant="ghost">
            <a href={item.official_url} target="_blank" rel="noreferrer">
              Official page <ExternalLink size={14} />
            </a>
          </Button>
        </div>
      </footer>
    </article>
  );
}

function Pagination({
  page,
  pages,
  go,
}: {
  page: number;
  pages: number;
  go: (page: number) => void;
}) {
  if (pages <= 1) return null;
  return (
    <nav className="finder-pages" aria-label="Result pages">
      <Button variant="outline" disabled={page <= 1} onClick={() => go(page - 1)}>
        <ChevronLeft size={16} /> Previous
      </Button>
      <span>
        Page {page} of {pages}
      </span>
      <Button variant="outline" disabled={page >= pages} onClick={() => go(page + 1)}>
        Next <ChevronRight size={16} />
      </Button>
    </nav>
  );
}

type Source = {
  key: string;
  name: string;
  url: string;
  count: number;
  last_verified: string | null;
  status: string;
};
function Sources() {
  const q = useQuery({
    queryKey: ["discovery-sources"],
    queryFn: () => api<{ items: Source[] }>("/discovery/sources"),
    staleTime: 600_000,
  });
  if (!q.data) return null;
  return (
    <details className="finder-sources">
      <summary>
        <Clock size={14} aria-hidden /> Where this information comes from
      </summary>
      <ul>
        {q.data.items.map((s) => (
          <li key={s.key}>
            {s.url ? (
              <a href={s.url} target="_blank" rel="noreferrer">
                {s.name}
              </a>
            ) : (
              s.name
            )}
            : {s.count} scholarships
            {s.last_verified && `, last verified ${formatDate(s.last_verified)}`}
            {s.status === "unavailable" && ". The source could not be reached at the last refresh"}.
          </li>
        ))}
      </ul>
      <p>
        “Fully funded” means the official page says tuition is covered and a living allowance is
        paid. Anything a page does not state is shown as “Not available”. Always confirm the
        deadline on the official page before you apply.
      </p>
    </details>
  );
}
