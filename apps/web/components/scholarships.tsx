"use client";
import Link from "next/link";
import { useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  CalendarDays,
  Globe2,
  GraduationCap,
  Plus,
  Search,
  Link2,
  FileText,
  Upload,
  Sparkles,
  ExternalLink,
  Settings2,
  Trash2,
} from "lucide-react";
import { requirementKind } from "@/lib/fit";
import { api } from "@/lib/api";
import { uploadDocument } from "@/lib/uploads";
import { formatDate } from "@/lib/utils";
import type { Analysis, Document, Scholarship } from "@/types";
import { FindScholarships } from "./find-scholarships";
import { Button } from "./ui/button";
import { Badge, Empty, ErrorState, Loading, PageHeader } from "./ui/common";
export function ScholarshipsPage() {
  const params = useSearchParams();
  const [search, setSearch] = useState(params.get("q") || "");
  const q = useQuery({
    queryKey: ["scholarships"],
    queryFn: () => api<Scholarship[]>("/scholarships"),
    refetchInterval: 5000,
  });
  const filtered = q.data?.filter((s) =>
    `${s.name} ${s.data.country} ${s.data.university}`.toLowerCase().includes(search.toLowerCase()),
  );
  return (
    <>
      <PageHeader
        eyebrow="FIND YOUR NEXT CHAPTER"
        title="My scholarships"
        description="Your opportunities, organized. Add official requirements and understand your fit."
      >
        <Button asChild>
          <Link href="/scholarships/new">
            <Plus size={17} /> Add scholarship
          </Link>
        </Button>
      </PageHeader>
      <div className="list-toolbar">
        <div className="tabs">
          <span className="active">
            All scholarships <b>{q.data?.length || 0}</b>
          </span>
        </div>
        <div className="search-box">
          <Search size={16} />
          <input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search opportunities…"
            aria-label="Search opportunities"
          />
        </div>
      </div>
      {q.isLoading ? (
        <Loading />
      ) : q.error ? (
        <ErrorState error={q.error} retry={() => q.refetch()} />
      ) : filtered?.length ? (
        <div className="scholarship-grid">
          {filtered.map((s, i) => (
            <Link className="panel scholarship-card" href={`/scholarships/${s.id}`} key={s.id}>
              <div className="split">
                <span className={`university-mark mark-${i % 3}`}>
                  <GraduationCap size={28} />
                </span>
                <Badge status={s.status} />
              </div>
              <h2>{s.name}</h2>
              <p>{s.data.university || "Provider not specified"}</p>
              <div className="scholarship-tags">
                <span>
                  <Globe2 size={14} />
                  {s.data.country || "Not specified"}
                </span>
                <span>{s.data.degree_level || "Degree not specified"}</span>
              </div>
              <div className="scholarship-card-bottom">
                <span>
                  <CalendarDays size={15} />
                  {formatDate(s.data.deadline)}
                </span>
                <strong>{s.data.funding_type || "Funding not specified"}</strong>
              </div>
            </Link>
          ))}
        </div>
      ) : (
        <Empty
          title="Make room for your next opportunity"
          description="Search real scholarships from official sources, or import one from its own page, PDF or Word guide."
        >
          <Button asChild>
            <Link href="/scholarships/new">
              <Search size={16} /> Find a scholarship
            </Link>
          </Button>
        </Empty>
      )}
    </>
  );
}
export function NewScholarship() {
  const tab = useSearchParams().get("tab") === "import" ? "import" : "find";
  return (
    <>
      <PageHeader
        eyebrow="A NEW OPPORTUNITY"
        title="Add a scholarship"
        description={
          tab === "find"
            ? "Search real scholarships from official sources, then add one and check your CV against it."
            : "Import a scholarship from its official text, web page, PDF or Word guide."
        }
      />
      <nav className="tabs finder-tabs" aria-label="Ways to add a scholarship">
        <Link
          href="/scholarships/new"
          className={tab === "find" ? "active" : ""}
          aria-current={tab === "find" ? "page" : undefined}
        >
          <Search size={15} /> Find a scholarship
        </Link>
        <Link
          href="/scholarships/new?tab=import"
          className={tab === "import" ? "active" : ""}
          aria-current={tab === "import" ? "page" : undefined}
        >
          <Upload size={15} /> Import your own
        </Link>
      </nav>
      {tab === "find" ? <FindScholarships /> : <ImportScholarship />}
    </>
  );
}
function ImportScholarship() {
  const [method, setMethod] = useState("url"),
    [error, setError] = useState("");
  const router = useRouter();
  const docs = useQuery({
    queryKey: ["documents"],
    queryFn: () => api<Document[]>("/documents"),
    refetchInterval: 3000,
  });
  const mutation = useMutation({
    mutationFn: async (form: FormData) => {
      if (method === "url")
        return api<Scholarship>("/scholarships/from-url", {
          method: "POST",
          body: JSON.stringify({
            name: form.get("name") || "",
            url: form.get("url"),
            extra_urls: String(form.get("extra_urls") || "")
              .split(/\s+/)
              .map((u) => u.trim())
              .filter(Boolean)
              .slice(0, 4),
          }),
        });
      if (method === "pdf") {
        const id = form.get("document_id");
        if (!id) throw new Error("Select a processed scholarship guide");
        return api<Scholarship>(
          `/scholarships/from-document?document_id=${id}&name=${encodeURIComponent(String(form.get("name")))}`,
          { method: "POST" },
        );
      }
      return api<Scholarship>("/scholarships/manual", {
        method: "POST",
        body: JSON.stringify({
          ...Object.fromEntries(form),
          deadline: form.get("deadline") || null,
        }),
      });
    },
    onSuccess: (s) => router.push(`/scholarships/${s.id}`),
  });
  const upload = useMutation({
    mutationFn: (file: File) => uploadDocument(file, "Scholarship guide"),
    onSuccess: () => docs.refetch(),
    onError: (e) => setError(e.message),
  });
  return (
    <>
      <div className="narrow-page">
        <div className="method-tabs">
          {[
            { id: "url", title: "Scholarship URL", icon: Link2 },
            { id: "pdf", title: "PDF or Word guide", icon: Upload },
            { id: "text", title: "Paste requirements", icon: FileText },
          ].map((m) => (
            <button
              className={method === m.id ? "active" : ""}
              key={m.id}
              onClick={() => setMethod(m.id)}
            >
              <m.icon size={21} />
              {m.title}
            </button>
          ))}
        </div>
        <form
          className="panel padded form-stack"
          onSubmit={(e) => {
            e.preventDefault();
            mutation.mutate(new FormData(e.currentTarget));
          }}
        >
          <label>
            Scholarship or program name
            <input
              name="name"
              placeholder={
                method === "url"
                  ? "Optional: leave blank to use the official page title"
                  : "e.g. Global AI Excellence Scholarship"
              }
              required={method !== "url"}
              minLength={3}
              maxLength={250}
            />
          </label>
          {method === "text" && (
            <>
              <div className="form-grid">
                <label>
                  University / provider
                  <input name="university" placeholder="University name" />
                </label>
                <label>
                  Country
                  <input name="country" placeholder="Country" />
                </label>
                <label>
                  Degree level
                  <select name="degree_level">
                    <option>Master&apos;s</option>
                    <option>PhD</option>
                    <option>Bachelor&apos;s</option>
                  </select>
                </label>
                <label>
                  Field
                  <input name="field" placeholder="Artificial Intelligence" />
                </label>
                <label>
                  Application deadline
                  <input type="date" name="deadline" />
                </label>
                <label>
                  Funding
                  <select name="funding_type">
                    <option>Not specified</option>
                    <option>Fully funded</option>
                    <option>Partial funding</option>
                    <option>Tuition waiver</option>
                  </select>
                </label>
              </div>
              <label>
                Official requirements
                <textarea
                  name="text"
                  required
                  minLength={10}
                  rows={10}
                  placeholder={
                    "Paste the exact requirements, one per line. For example:\nGPA >= 3.0/4\nTOEFL >= 90 OR IELTS >= 6.5\n2 recommendation letters required\nResearch experience preferred"
                  }
                />
                <span className="field-hint">
                  Use the original wording. We flag unclear requirements for review.
                </span>
              </label>
            </>
          )}
          {method === "url" && (
            <>
              <label>
                Public scholarship URL
                <input
                  type="url"
                  name="url"
                  required
                  placeholder="https://university.edu/scholarships/program"
                />
              </label>
              <label>
                More official pages or PDFs (optional)
                <textarea
                  name="extra_urls"
                  rows={3}
                  placeholder={
                    "https://university.edu/scholarships/program/eligibility\nhttps://university.edu/call-for-applications.pdf"
                  }
                />
                <span className="field-hint">
                  Up to four, one per line — for example a separate eligibility page or the call
                  PDF. Requirements from all sources are combined, each with its own citation.
                </span>
              </label>
              <div className="info-box">
                We read public pages only. If the page is restricted or cannot be retrieved, switch
                to pasted requirements.
              </div>
            </>
          )}
          {method === "pdf" && (
            <>
              <label>
                Upload official guide
                <input
                  type="file"
                  accept=".pdf,.docx"
                  disabled={upload.isPending}
                  onChange={(e) => {
                    if (e.target.files?.[0]) upload.mutate(e.target.files[0]);
                  }}
                />
              </label>
              {upload.isSuccess && (
                <p className="info-box">
                  Guide uploaded. Wait until it appears in the processed guides below.
                </p>
              )}
              <label>
                Choose a processed guide
                <select name="document_id" required>
                  <option value="">Select a guide</option>
                  {docs.data
                    ?.filter(
                      (d) => d.document_type === "Scholarship guide" && d.status === "Processed",
                    )
                    .map((d) => (
                      <option key={d.id} value={d.id}>
                        {d.filename}
                      </option>
                    ))}
                </select>
              </label>
            </>
          )}
          {(mutation.error || error) && (
            <p role="alert" className="error-message">
              {mutation.error?.message || error}
            </p>
          )}
          <div className="form-footer">
            <Button disabled={mutation.isPending} type="submit">
              <Sparkles size={17} />
              {mutation.isPending ? "Adding scholarship…" : "Extract requirements"}
            </Button>
          </div>
        </form>
        <p className="disclaimer">
          Extracted requirements may need human verification. Always consult the official
          scholarship source.
        </p>
      </div>
    </>
  );
}
export function ScholarshipDetail({ id }: { id: string }) {
  const router = useRouter(),
    client = useQueryClient();
  const q = useQuery({
    queryKey: ["scholarship", id],
    queryFn: () => api<Scholarship>(`/scholarships/${id}`),
    refetchInterval: 3000,
  });
  const analysis = useMutation({
    mutationFn: () =>
      api<Analysis>("/analyses", { method: "POST", body: JSON.stringify({ scholarship_id: id }) }),
    onSuccess: (a) => router.push(`/analysis/${a.id}`),
  });
  const retry = useMutation({
    mutationFn: () => api(`/scholarships/${id}/retry`, { method: "POST" }),
    onSuccess: () => q.refetch(),
  });
  const docs = useQuery({
    queryKey: ["documents"],
    queryFn: () => api<Document[]>("/documents"),
  });
  const hasCv = docs.data?.some((d) => d.document_type === "CV" && d.status === "Processed");
  const [weightsOpen, setWeightsOpen] = useState(false);
  const update = useMutation({
    mutationFn: (weights: Record<string, number>) =>
      api(`/scholarships/${id}`, { method: "PUT", body: JSON.stringify({ weights }) }),
    onSuccess: () => {
      client.invalidateQueries({ queryKey: ["scholarship", id] });
      setWeightsOpen(false);
    },
  });
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorState error={q.error} retry={() => q.refetch()} />;
  const s = q.data;
  if (!s) return null;
  return (
    <>
      <PageHeader
        eyebrow="SCHOLARSHIP WORKSPACE"
        title={s.name}
        description={`${s.data.university || "Provider not specified"} · ${s.data.country || "Country not specified"}`}
      >
        <Button variant="outline" onClick={() => setWeightsOpen(!weightsOpen)}>
          <Settings2 size={16} /> Scoring weights
        </Button>
        <Button
          disabled={
            s.status !== "Ready" || !s.active || analysis.isPending || !s.requirements?.length
          }
          title={
            s.status === "Ready" && !s.requirements?.length
              ? "No requirements were found yet. Add the official eligibility page, PDF or text first."
              : undefined
          }
          onClick={() => analysis.mutate()}
        >
          <Sparkles size={16} />
          {analysis.isPending ? "Starting…" : "Analyze my application"}
        </Button>
      </PageHeader>
      <div className="detail-meta">
        <Badge status={s.status} />
        <span>
          <CalendarDays size={16} /> Deadline: {formatDate(s.data.deadline)}
        </span>
        <span>{s.source_type}</span>
        {s.source_url && (
          <a href={s.source_url} target="_blank" rel="noreferrer" className="text-link">
            View source <ExternalLink size={14} />
          </a>
        )}
      </div>
      {analysis.error && <p className="error-message">{analysis.error.message}</p>}
      {s.status === "Ready" && docs.data && !hasCv && (
        <p className="info-box">
          <FileText size={16} aria-hidden />
          <span>
            No processed CV yet. <Link href="/documents">Upload your CV</Link> first so the analysis
            can compare your evidence with these requirements.
          </span>
        </p>
      )}
      {s.status === "Processing" && (
        <Loading text="Reading the source and extracting requirements…" />
      )}
      {s.status === "Failed" && (
        <div className="error-message">
          {s.error}
          <Button variant="outline" onClick={() => retry.mutate()}>
            Retry extraction
          </Button>
          <Link href="/scholarships/new?tab=import">Paste requirements instead</Link>
        </div>
      )}
      {s.status !== "Processing" && <SourcesPanel scholarship={s} />}
      {weightsOpen && (
        <form
          className="panel padded form-stack"
          onSubmit={(e) => {
            e.preventDefault();
            update.mutate(
              Object.fromEntries(
                Array.from(new FormData(e.currentTarget)).map(([k, v]) => [k, Number(v)]),
              ),
            );
          }}
        >
          <h2>Transparent scoring weights</h2>
          <p>Weights must total 100%. Changes affect future analyses only.</p>
          <div className="form-grid">
            {Object.entries(s.weights).map(([k, v]) => (
              <label key={k}>
                {k}
                <input name={k} type="number" min="0" max="100" defaultValue={v} required />
              </label>
            ))}
          </div>
          {update.error && <p className="error-message">{update.error.message}</p>}
          <Button disabled={update.isPending}>Save scoring weights</Button>
        </form>
      )}
      <section className="panel">
        <div className="panel-heading">
          <div>
            <h2>
              Structured requirements{" "}
              <span className="count-pill">{s.requirements?.length || 0}</span>
            </h2>
            <p>Exact source wording, with mandatory and preferred requirements separated.</p>
          </div>
        </div>
        <div className="requirements-list">
          {s.requirements?.map((r) => (
            <div className="requirement-row" key={r.id}>
              <span className={`requirement-icon ${r.data.mandatory ? "required" : ""}`}>
                <FileText size={18} />
              </span>
              <div>
                <h3>{r.data.title}</h3>
                <blockquote>{r.data.source_text}</blockquote>
                {r.data.source_url && (
                  <a
                    className="text-link source-link"
                    href={r.data.source_url}
                    target="_blank"
                    rel="noreferrer"
                  >
                    {hostOf(r.data.source_url)} <ExternalLink size={12} />
                  </a>
                )}
                <span className="muted">
                  {r.data.category.replaceAll("_", " ")} · {Math.round(r.data.confidence * 100)}%
                  extraction confidence ·{" "}
                  {r.admin_verified ? "Admin verified" : "Unverified extraction"}
                </span>
              </div>
              <span className={`tiny-tag ${r.data.mandatory ? "" : "optional"}`}>
                {requirementKind(r.data)}
              </span>
            </div>
          ))}
        </div>
      </section>
      <details className="panel source-details">
        <summary>Original supplied source</summary>
        <pre>{s.source_text}</pre>
      </details>
    </>
  );
}
function hostOf(url: string) {
  try {
    const u = new URL(url);
    const file = u.pathname.split("/").pop() || "";
    return u.hostname.replace(/^www\./, "") + (/\.pdf$/i.test(file) ? ` · ${file}` : "");
  } catch {
    return url;
  }
}
const EXTRACTION_TEXT: Record<string, string> = {
  ok: "Requirements found",
  partial: "Partly found — check the sources",
  insufficient: "No eligibility requirements found",
};
function SourcesPanel({ scholarship: s }: { scholarship: Scholarship }) {
  const client = useQueryClient();
  const [kind, setKind] = useState<"url" | "text">("url");
  const extraction = s.data.extraction;
  const extras = s.data.extra_sources || [];
  const sources = extraction?.sources || [];
  const refresh = () => client.invalidateQueries({ queryKey: ["scholarship", s.id] });
  const add = useMutation({
    mutationFn: (body: { url?: string; text?: string; label?: string }) =>
      api(`/scholarships/${s.id}/sources`, { method: "POST", body: JSON.stringify(body) }),
    onSuccess: refresh,
  });
  const remove = useMutation({
    mutationFn: (index: number) =>
      api(`/scholarships/${s.id}/sources/${index}`, { method: "DELETE" }),
    onSuccess: refresh,
  });
  const known = new Set(
    [s.source_url, ...extras.map((e) => e.url), ...sources.map((x) => x.url)].filter(Boolean),
  );
  const suggestions = sources
    .flatMap((x) => x.linked_documents || [])
    .filter((l, i, all) => !known.has(l.href) && all.findIndex((o) => o.href === l.href) === i)
    .slice(0, 6);
  const full = extras.length >= 4;
  return (
    <section className="panel sources-panel">
      <div className="panel-heading">
        <div>
          <h2>Official sources</h2>
          <p>
            Requirements are read from every source below and combined; each one keeps its own
            citation.
          </p>
        </div>
        {extraction && (
          <Badge
            status={
              extraction.status === "ok"
                ? "SATISFIED"
                : extraction.status === "partial"
                  ? "MISSING_EVIDENCE"
                  : "NOT_SATISFIED"
            }
          >
            {EXTRACTION_TEXT[extraction.status] || extraction.status}
          </Badge>
        )}
      </div>
      {extraction?.message && <p className="info-box">{extraction.message}</p>}
      {extraction && (
        <p className="muted">
          {extraction.requirement_count} eligibility requirement
          {extraction.requirement_count === 1 ? "" : "s"} · {extraction.document_count} document
          {extraction.document_count === 1 ? "" : "s"}
          {extraction.preference_count
            ? ` · ${extraction.preference_count} preferences or conditional items`
            : ""}
          {" · page type: "}
          {extraction.page_type.replaceAll("_", " ")}
        </p>
      )}
      <ol className="source-list">
        {sources.map((x, i) => (
          <li key={i} className={x.status === "ok" ? "" : "source-failed"}>
            <div>
              <strong>{x.title || x.label}</strong>
              {x.url ? (
                <a className="text-link source-link" href={x.url} target="_blank" rel="noreferrer">
                  {hostOf(x.url)} <ExternalLink size={12} />
                </a>
              ) : (
                <span className="muted">{x.label}</span>
              )}
              {x.status !== "ok" && <p className="error-message">{x.error}</p>}
            </div>
            {i > 0 && i - 1 < extras.length && (
              <Button
                size="sm"
                variant="ghost"
                aria-label={`Remove source ${i + 1}`}
                disabled={remove.isPending}
                onClick={() => remove.mutate(i - 1)}
              >
                <Trash2 size={14} /> Remove
              </Button>
            )}
          </li>
        ))}
      </ol>
      {suggestions.length > 0 && !full && (
        <div className="linked-documents">
          <h3>Documents linked from the official page</h3>
          <p className="muted">
            Requirements are often in a separate call or guide. Add the ones that apply to you.
          </p>
          <ul>
            {suggestions.map((l) => (
              <li key={l.href}>
                <span>
                  <FileText size={14} /> {l.text || hostOf(l.href)}
                  <small className="muted"> {hostOf(l.href)}</small>
                </span>
                <Button
                  size="sm"
                  variant="outline"
                  disabled={add.isPending}
                  onClick={() => add.mutate({ url: l.href, label: l.text.slice(0, 120) })}
                >
                  <Plus size={14} /> Add
                </Button>
              </li>
            ))}
          </ul>
        </div>
      )}
      {full ? (
        <p className="muted">This scholarship already has the maximum of five sources.</p>
      ) : (
        <form
          className="form-stack add-source"
          onSubmit={(e) => {
            e.preventDefault();
            const form = new FormData(e.currentTarget);
            const value = String(form.get("value") || "").trim();
            if (!value) return;
            add.mutate(
              kind === "url"
                ? { url: value, label: String(form.get("label") || "") }
                : { text: value, label: String(form.get("label") || "") },
              { onSuccess: () => (e.target as HTMLFormElement).reset() },
            );
          }}
        >
          <fieldset className="segmented" aria-label="Source type">
            <label>
              <input type="radio" checked={kind === "url"} onChange={() => setKind("url")} /> Page
              or PDF link
            </label>
            <label>
              <input type="radio" checked={kind === "text"} onChange={() => setKind("text")} />{" "}
              Pasted official text
            </label>
          </fieldset>
          <label>
            {kind === "url" ? "Official URL" : "Official requirements text"}
            {kind === "url" ? (
              <input name="value" type="url" required placeholder="https://…/eligibility" />
            ) : (
              <textarea name="value" rows={5} required minLength={10} />
            )}
          </label>
          <label>
            Label (optional)
            <input name="label" maxLength={120} placeholder="e.g. Eligibility page" />
          </label>
          {add.error && <p className="error-message">{add.error.message}</p>}
          {remove.error && <p className="error-message">{remove.error.message}</p>}
          <Button disabled={add.isPending} type="submit" variant="outline">
            <Plus size={15} /> {add.isPending ? "Adding…" : "Add source and re-extract"}
          </Button>
        </form>
      )}
    </section>
  );
}
