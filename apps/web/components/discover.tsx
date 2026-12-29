"use client";
import Link from "next/link";
import { useRef, useState } from "react";
import { useSearchParams } from "next/navigation";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { X } from "lucide-react";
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
import type { DiscoveryItem, DiscoveryResult } from "@/types";
import { Entry } from "./entry";
import { Funding, KeyFacts, SaveButton, short } from "./listing";
import { Button } from "./ui/button";
import { Empty, ErrorState, Loading, Modal, More, PageHeader } from "./ui/common";

const MAIN: { name: FacetName; label: string }[] = [
  { name: "level", label: "Study level" },
  { name: "country", label: "Country" },
  { name: "field", label: "Subject" },
  { name: "funding", label: "Funding" },
];
const EXTRA: { name: FacetName; label: string }[] = [
  { name: "university", label: "University" },
  { name: "duration", label: "Length" },
  { name: "year", label: "Academic year" },
  { name: "source", label: "Source" },
];
const KINDS = [
  { value: "", label: "All" },
  { value: "scholarship", label: "Scholarships" },
  { value: "programme", label: "Study programmes" },
];
const MAX_COMPARE = 3;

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

export function DiscoverPage() {
  const { params, update } = useSearchState();
  const [more, setMore] = useState(false);
  const [compare, setCompare] = useState<{ slug: string; name: string }[]>([]);
  const results = useRef<HTMLElement>(null);
  const query = toApiQuery(params);
  const q = useQuery({
    queryKey: ["discovery", query],
    queryFn: () => api<DiscoveryResult>(`/discovery?${query}`),
    placeholderData: keepPreviousData,
  });
  const facets = q.data?.facets;
  const chips = activeFilters(params, facets).filter((c) => c.name !== "kind");
  const kind = params.getAll("kind").length === 1 ? params.get("kind") : "";
  const openOnly = params.getAll("status").join() === "Open";
  const set = (name: string, value: string) => {
    const next = setPage(params, 1);
    if (value) next.set(name, value);
    else next.delete(name);
    update(next);
  };
  const picker = (f: { name: FacetName; label: string }) => (
    <select
      key={f.name}
      aria-label={`Filter by ${f.label.toLowerCase()}`}
      value=""
      onChange={(e) => update(toggleValue(params, f.name, e.target.value))}
    >
      <option value="">{f.label}</option>
      {facets?.[f.name]
        ?.filter((o) => !params.getAll(f.name).includes(o.value))
        .map((o) => (
          <option key={o.value} value={o.value}>
            {o.label} ({o.count})
          </option>
        ))}
    </select>
  );
  return (
    <>
      <PageHeader title="Discover" />
      <div className="section">
        <form
          className="search"
          role="search"
          key={params.get("q") || ""}
          onSubmit={(e) => {
            e.preventDefault();
            set("q", String(new FormData(e.currentTarget).get("q") || "").trim());
          }}
        >
          <input
            name="q"
            type="search"
            defaultValue={params.get("q") || ""}
            maxLength={200}
            aria-label="Search scholarships"
            placeholder="Name, university, country or subject"
          />
          <Button type="submit">Search</Button>
        </form>
        <div className="subnav" role="group" aria-label="What to show">
          {KINDS.map((k) => (
            <button
              key={k.value}
              type="button"
              aria-pressed={kind === k.value}
              onClick={() => set("kind", k.value)}
            >
              {k.label}
            </button>
          ))}
        </div>
        {kind === "programme" && (
          <p className="hint">
            Degree programmes, most of them joint master’s. Being admitted does not mean you get
            money: funding is shown only when the programme’s own page confirms it.
          </p>
        )}
        <div className="filters">
          <label className="check">
            <input
              type="checkbox"
              checked={openOnly}
              onChange={(e) => set("status", e.target.checked ? "Open" : "")}
            />
            Open now
          </label>
          {MAIN.map((f) => (
            <span key={f.name} className="wide-only">
              {picker(f)}
            </span>
          ))}
          <Button type="button" variant="ghost" onClick={() => setMore(true)}>
            <span className="wide-only">More filters</span>
            <span className="narrow-only">Filters</span>
          </Button>
        </div>
        {chips.some((c) => !(openOnly && c.name === "status")) && (
          <ul className="chips" aria-label="Active filters">
            {chips
              .filter((c) => !(openOnly && c.name === "status"))
              .map((c) => (
                <li key={`${c.name}-${c.value}`}>
                  <button type="button" className="chip" onClick={() => update(c.without)}>
                    <span className="sr-only">Remove filter: </span>
                    {c.label} <X size={14} aria-hidden />
                  </button>
                </li>
              ))}
            <li>
              <button
                type="button"
                className="link-button"
                onClick={() => {
                  const next = clearFilters(params);
                  if (kind) next.set("kind", kind);
                  update(next);
                }}
              >
                Clear all
              </button>
            </li>
          </ul>
        )}
      </div>
      <section className="section" aria-label="Results" ref={results} tabIndex={-1}>
        <div className="toolbar">
          <p role="status">
            {q.isLoading
              ? "Searching…"
              : `${q.data?.total ?? 0} ${q.data?.total === 1 ? "result" : "results"}`}
          </p>
          <label>
            Sort by
            <select
              value={params.get("sort") || "relevance"}
              onChange={(e) => set("sort", e.target.value === "relevance" ? "" : e.target.value)}
            >
              <option value="relevance">Best match</option>
              <option value="deadline">Nearest deadline</option>
              <option value="name">Name</option>
              <option value="verified">Recently checked</option>
            </select>
          </label>
        </div>
        {q.isLoading ? (
          <Loading text="Searching…" />
        ) : q.error ? (
          <ErrorState error={q.error} retry={() => q.refetch()} />
        ) : q.data?.items.length ? (
          <>
            <ul className="entries" aria-busy={q.isPlaceholderData}>
              {q.data.items.map((item) => (
                <Result
                  key={item.slug}
                  item={item}
                  comparing={compare.some((c) => c.slug === item.slug)}
                  full={compare.length >= MAX_COMPARE}
                  onCompare={(on) =>
                    setCompare(
                      on
                        ? [...compare, { slug: item.slug, name: item.name }]
                        : compare.filter((c) => c.slug !== item.slug),
                    )
                  }
                />
              ))}
            </ul>
            {q.data.pages > 1 && (
              <nav className="pager" aria-label="Result pages">
                {[
                  { text: "Previous", page: q.data.page - 1, off: q.data.page <= 1 },
                  null,
                  { text: "Next", page: q.data.page + 1, off: q.data.page >= q.data.pages },
                ].map((b) =>
                  b ? (
                    <Button
                      key={b.text}
                      variant="outline"
                      disabled={b.off}
                      onClick={() => {
                        update(setPage(params, b.page));
                        results.current?.focus({ preventScroll: true });
                        results.current?.scrollIntoView();
                      }}
                    >
                      {b.text}
                    </Button>
                  ) : (
                    <span key="now">
                      Page {q.data.page} of {q.data.pages}
                    </span>
                  ),
                )}
              </nav>
            )}
          </>
        ) : (
          <Empty
            title="Nothing matches"
            description="Remove a filter or try a broader word. You can also add a scholarship from its own page."
          >
            <div className="actions">
              <Button onClick={() => update(new URLSearchParams())}>Clear search</Button>
              <Button asChild variant="outline">
                <Link href="/scholarships/new?tab=import">Add from a link or file</Link>
              </Button>
            </div>
          </Empty>
        )}
      </section>
      <div>
        <More title="Can’t find it?">
          <p>
            <Link href="/scholarships/new?tab=import">Add a scholarship from a link or file</Link>{" "}
            and check your eligibility against its official requirements.
          </p>
        </More>
        <Sources />
      </div>
      {compare.length > 0 && (
        <div className="compare-bar" role="region" aria-label="Compare">
          <span>
            {compare.length} of {MAX_COMPARE} selected
          </span>
          <span className="actions">
            <Button variant="ghost" size="sm" onClick={() => setCompare([])}>
              Clear
            </Button>
            {compare.length > 1 && (
              <Button asChild size="sm">
                <Link href={`/discover/compare?slugs=${compare.map((c) => c.slug).join(",")}`}>
                  Compare
                </Link>
              </Button>
            )}
          </span>
        </div>
      )}
      <Modal side open={more} onOpenChange={setMore} title="Filters">
        {[...MAIN, ...EXTRA].map((f) => (
          <div className={MAIN.includes(f) ? "field narrow-only" : "field"} key={f.name}>
            {picker(f)}
          </div>
        ))}
        <label className="field">
          Deadline from
          <input
            type="date"
            value={params.get("deadline_from") || ""}
            max={params.get("deadline_to") || undefined}
            onChange={(e) => set("deadline_from", e.target.value)}
          />
        </label>
        <label className="field">
          Deadline until
          <input
            type="date"
            value={params.get("deadline_to") || ""}
            min={params.get("deadline_from") || undefined}
            onChange={(e) => set("deadline_to", e.target.value)}
          />
        </label>
        <Button onClick={() => setMore(false)}>Show {q.data?.total ?? 0} results</Button>
      </Modal>
    </>
  );
}

function Result({
  item,
  comparing,
  full,
  onCompare,
}: {
  item: DiscoveryItem;
  comparing: boolean;
  full: boolean;
  onCompare: (on: boolean) => void;
}) {
  return (
    <Entry
      title={item.name}
      href={`/discover/${item.slug}`}
      due={{
        deadline: item.deadline,
        daysLeft: item.days_left,
        status: item.status,
        opens: item.opens,
      }}
      side={
        <>
          <SaveButton item={item} size="sm" />
          <Button
            size="sm"
            variant="ghost"
            aria-pressed={comparing}
            disabled={!comparing && full}
            onClick={() => onCompare(!comparing)}
          >
            {comparing ? "Comparing" : "Compare"}
            <span className="sr-only"> {item.name}</span>
          </Button>
        </>
      }
    >
      <p className="muted">
        {item.universities.length ? short(item.universities, 2) : item.provider}
      </p>
      <KeyFacts item={item} />
      <Funding item={item} />
    </Entry>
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
  const [open, setOpen] = useState(false);
  const q = useQuery({
    queryKey: ["discovery-sources"],
    queryFn: () => api<{ items: Source[] }>("/discovery/sources"),
    staleTime: 600_000,
    enabled: open,
  });
  return (
    <More title="Where this information comes from" onOpen={() => setOpen(true)}>
      <p>
        Every entry is read from an official page. “Fully funded” means that page says tuition is
        covered and a living allowance is paid. Always confirm the deadline there before you apply.
      </p>
      {q.data && (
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
              : {s.count}
              {s.last_verified && `, last checked ${formatDate(s.last_verified)}`}
              {s.status === "unavailable" && ". It could not be reached at the last update"}.
            </li>
          ))}
        </ul>
      )}
    </More>
  );
}
