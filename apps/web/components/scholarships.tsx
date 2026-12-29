"use client";
import Link from "next/link";
import { useState } from "react";
import { useRouter } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ChevronLeft } from "lucide-react";
import { plain, requirementKind } from "@/lib/fit";
import { api } from "@/lib/api";
import { fetchApplications } from "@/lib/applications";
import { uploadDocument } from "@/lib/uploads";
import { formatDate, label } from "@/lib/utils";
import type { Document, Scholarship } from "@/types";
import { StageSelect } from "./applications";
import { CheckEligibility } from "./check-eligibility";
import { Button } from "./ui/button";
import { ErrorState, Loading, More, PageHeader } from "./ui/common";

const METHODS = [
  { id: "url", title: "Link" },
  { id: "pdf", title: "PDF or Word file" },
  { id: "text", title: "Pasted text" },
];
export function AddScholarship() {
  const [method, setMethod] = useState("url");
  const [file, setFile] = useState<File | null>(null);
  const router = useRouter(),
    client = useQueryClient();
  const add = useMutation({
    mutationFn: async (form: FormData) => {
      const name = String(form.get("name") || "").trim();
      if (method === "url")
        return api<Scholarship>("/scholarships/from-url", {
          method: "POST",
          body: JSON.stringify({
            name,
            url: form.get("url"),
            extra_urls: String(form.get("extra_urls") || "")
              .split(/\s+/)
              .filter(Boolean)
              .slice(0, 4),
          }),
        });
      if (method === "pdf") {
        if (!file) throw new Error("Choose the official PDF or Word file first.");
        let doc = await uploadDocument(file, "Scholarship guide");
        for (let i = 0; doc.status === "Processing" && i < 80; i += 1) {
          await new Promise((r) => setTimeout(r, 1500));
          doc = await api<Document>(`/documents/${doc.id}`);
        }
        if (doc.status !== "Processed")
          throw new Error(doc.error || "This file could not be read. Try pasting its text.");
        return api<Scholarship>(
          `/scholarships/from-document?document_id=${doc.id}&name=${encodeURIComponent(name)}`,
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
    onSuccess: (s) => {
      client.invalidateQueries({ queryKey: ["applications"] });
      router.push(`/scholarships/${s.id}`);
    },
  });
  return (
    <>
      <PageHeader
        before={
          <Link href="/discover" className="back-link">
            <ChevronLeft size={18} aria-hidden /> Discover
          </Link>
        }
        title="Add a scholarship"
        description="We read its official requirements so you can check your eligibility."
      />
      <form
        className="form"
        onSubmit={(e) => {
          e.preventDefault();
          add.mutate(new FormData(e.currentTarget));
        }}
      >
        <fieldset className="segments">
          <legend className="sr-only">Where the requirements are</legend>
          {METHODS.map((m) => (
            <label key={m.id}>
              <input
                type="radio"
                name="method"
                checked={method === m.id}
                onChange={() => setMethod(m.id)}
              />
              {m.title}
            </label>
          ))}
        </fieldset>
        {method === "url" && (
          <>
            <label>
              Link to the official page
              <input type="url" name="url" required placeholder="https://" />
            </label>
            <label>
              More official links (optional)
              <textarea name="extra_urls" rows={2} aria-describedby="extra-hint" />
              <span className="hint" id="extra-hint">
                For example a separate eligibility page or the call as a PDF. One per line, four at
                most.
              </span>
            </label>
          </>
        )}
        {method === "pdf" && (
          <label>
            Official file
            <input
              type="file"
              accept=".pdf,.docx"
              required
              onChange={(e) => setFile(e.target.files?.[0] || null)}
            />
          </label>
        )}
        <label>
          Name{method === "url" && " (optional)"}
          <input
            name="name"
            required={method !== "url"}
            minLength={3}
            maxLength={250}
            aria-describedby={method === "url" ? "name-hint" : undefined}
          />
          {method === "url" && (
            <span className="hint" id="name-hint">
              Left empty, we use the title of the page.
            </span>
          )}
        </label>
        {method === "text" && (
          <>
            <label>
              Requirements, copied from the official page
              <textarea name="text" required minLength={10} rows={9} />
              <span className="hint">One requirement per line, in the original wording.</span>
            </label>
            <div className="form-grid">
              <label>
                University or provider
                <input name="university" />
              </label>
              <label>
                Country
                <input name="country" />
              </label>
              <label>
                Study level
                <select name="degree_level">
                  <option>Master&apos;s</option>
                  <option>PhD</option>
                  <option>Bachelor&apos;s</option>
                </select>
              </label>
              <label>
                Subject
                <input name="field" />
              </label>
              <label>
                Deadline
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
          </>
        )}
        {add.error && (
          <p className="error-message" role="alert">
            {add.error.message}
          </p>
        )}
        <div className="actions">
          <Button disabled={add.isPending} type="submit">
            {add.isPending ? "Adding…" : "Add scholarship"}
          </Button>
          {add.isPending && method === "pdf" && (
            <span className="hint" role="status">
              Uploading and reading the file…
            </span>
          )}
        </div>
      </form>
    </>
  );
}

const CATEGORY_ORDER = { REQUIRED: 0, PREFERRED: 1, "TO CHECK": 2 };
const KIND_TEXT = {
  REQUIRED: "Required",
  PREFERRED: "Preferred",
  "TO CHECK": "Read this yourself",
};
/** The student's own copy of a scholarship: the requirements we read, and where from. */
export function OwnScholarship({ id }: { id: string }) {
  const client = useQueryClient();
  const q = useQuery({
    queryKey: ["scholarship", id],
    queryFn: () => api<Scholarship>(`/scholarships/${id}`),
    refetchInterval: (query) => (query.state.data?.status === "Processing" ? 2500 : false),
  });
  const mine = useQuery({ queryKey: ["applications"], queryFn: fetchApplications });
  const item = mine.data?.items.find((i) => i.scholarship_id === id);
  const refresh = () => client.invalidateQueries({ queryKey: ["scholarship", id] });
  const retry = useMutation({
    mutationFn: () => api(`/scholarships/${id}/retry`, { method: "POST" }),
    onSuccess: refresh,
  });
  if (q.isLoading) return <Loading />;
  if (q.error || !q.data) return <ErrorState error={q.error} retry={() => q.refetch()} />;
  const s = q.data;
  const requirements = [...(s.requirements || [])].sort(
    (a, b) => CATEGORY_ORDER[requirementKind(a.data)] - CATEGORY_ORDER[requirementKind(b.data)],
  );
  const extraction = s.data.extraction;
  return (
    <>
      <PageHeader
        before={
          <Link href="/applications" className="back-link">
            <ChevronLeft size={18} aria-hidden /> My applications
          </Link>
        }
        title={s.name}
        description={[s.data.university, s.data.country].filter(Boolean).join(", ") || undefined}
      />
      {s.status === "Processing" ? (
        <Loading text="Reading the official requirements. This can take a minute…" />
      ) : (
        <>
          <dl className="facts">
            <div>
              <dt>Deadline</dt>
              <dd>{s.data.deadline ? formatDate(s.data.deadline) : "Not stated"}</dd>
            </div>
            <div>
              <dt>Study level</dt>
              <dd>{s.data.degree_level || "Not stated"}</dd>
            </div>
            <div>
              <dt>Funding</dt>
              <dd>{s.data.funding_type || "Not stated"}</dd>
            </div>
            {item && <StageSelect item={item} label />}
          </dl>
          {s.status === "Failed" && (
            <div className="error-message" role="alert">
              {s.error || "The official page could not be read."} Add another official link or paste
              the requirements below.
            </div>
          )}
          {s.status === "Ready" && !requirements.length && (
            <p className="notice is-due">
              No requirements were found on this page. Add the page or PDF that lists them.
            </p>
          )}
          <div className="actions">
            {requirements.length > 0 && s.status === "Ready" && (
              <CheckEligibility scholarshipId={id} />
            )}
            {s.status === "Failed" && (
              <Button variant="outline" disabled={retry.isPending} onClick={() => retry.mutate()}>
                Try reading it again
              </Button>
            )}
            {s.source_url && (
              <Button asChild variant="outline">
                <a href={s.source_url} target="_blank" rel="noreferrer">
                  Official page
                </a>
              </Button>
            )}
          </div>
          {requirements.length > 0 && (
            <section className="section" aria-labelledby="req">
              <div className="section-head">
                <h2 id="req">Requirements ({requirements.length})</h2>
                {extraction?.status === "partial" && (
                  <span className="tone-due">Some may be missing. Compare with the page.</span>
                )}
              </div>
              <div>
                {requirements.map((r) => (
                  <details className="need" key={r.id}>
                    <summary>
                      <span className="need-title">
                        {plain(r.data.title)}
                        <small>{KIND_TEXT[requirementKind(r.data)]}</small>
                      </span>
                    </summary>
                    <div className="need-body">
                      <blockquote>{r.data.source_text}</blockquote>
                      {r.data.source_url && (
                        <a href={r.data.source_url} target="_blank" rel="noreferrer">
                          {hostOf(r.data.source_url)}
                        </a>
                      )}
                    </div>
                  </details>
                ))}
              </div>
            </section>
          )}
          <SourcesPanel scholarship={s} open={s.status === "Failed" || !requirements.length} />
        </>
      )}
    </>
  );
}

function hostOf(url: string) {
  try {
    const u = new URL(url);
    const file = u.pathname.split("/").pop() || "";
    return u.hostname.replace(/^www\./, "") + (/\.pdf$/i.test(file) ? `, ${file}` : "");
  } catch {
    return url;
  }
}

function SourcesPanel({ scholarship: s, open }: { scholarship: Scholarship; open: boolean }) {
  const client = useQueryClient();
  const [kind, setKind] = useState<"url" | "text">("url");
  const extras = s.data.extra_sources || [];
  const sources = s.data.extraction?.sources || [];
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
  const weights = useMutation({
    mutationFn: (value: Record<string, number>) =>
      api(`/scholarships/${s.id}`, { method: "PUT", body: JSON.stringify({ weights: value }) }),
    onSuccess: refresh,
  });
  const known = new Set(
    [s.source_url, ...extras.map((e) => e.url), ...sources.map((x) => x.url)].filter(Boolean),
  );
  const suggestions = sources
    .flatMap((x) => x.linked_documents || [])
    .filter((l, i, all) => !known.has(l.href) && all.findIndex((o) => o.href === l.href) === i)
    .slice(0, 6);
  const error = add.error || remove.error;
  return (
    <div>
      <More title="Sources" open={open}>
        {s.data.extraction?.message && <p>{s.data.extraction.message}</p>}
        <ul>
          {sources.map((x, i) => (
            <li key={i} className="doc">
              <div>
                {x.url ? (
                  <a href={x.url} target="_blank" rel="noreferrer">
                    {x.title || hostOf(x.url)}
                  </a>
                ) : (
                  x.title || x.label
                )}
                {x.status !== "ok" && <p className="tone-bad">{x.error}</p>}
              </div>
              {i > 0 && i - 1 < extras.length && (
                <Button
                  size="sm"
                  variant="ghost"
                  disabled={remove.isPending}
                  onClick={() => remove.mutate(i - 1)}
                >
                  Remove<span className="sr-only"> source {i + 1}</span>
                </Button>
              )}
            </li>
          ))}
          {extras.length < 4 &&
            suggestions.map((l) => (
              <li key={l.href} className="doc">
                <div>
                  {l.text || hostOf(l.href)}
                  <p className="hint">Linked from the official page</p>
                </div>
                <Button
                  size="sm"
                  variant="outline"
                  disabled={add.isPending}
                  onClick={() => add.mutate({ url: l.href, label: l.text.slice(0, 120) })}
                >
                  Add<span className="sr-only"> {l.text}</span>
                </Button>
              </li>
            ))}
        </ul>
        {extras.length >= 4 ? (
          <p className="muted">Five sources is the maximum.</p>
        ) : (
          <form
            className="form"
            onSubmit={(e) => {
              e.preventDefault();
              const form = e.currentTarget;
              const value = String(new FormData(form).get("value") || "").trim();
              if (value)
                add.mutate(
                  kind === "url" ? { url: value } : { text: value, label: "Pasted text" },
                  {
                    onSuccess: () => form.reset(),
                  },
                );
            }}
          >
            <fieldset className="segments">
              <legend className="sr-only">Add a source</legend>
              <label>
                <input type="radio" checked={kind === "url"} onChange={() => setKind("url")} />
                Link
              </label>
              <label>
                <input type="radio" checked={kind === "text"} onChange={() => setKind("text")} />
                Pasted text
              </label>
            </fieldset>
            <label>
              {kind === "url" ? "Official page or PDF" : "Official requirements"}
              {kind === "url" ? (
                <input name="value" type="url" required placeholder="https://" />
              ) : (
                <textarea name="value" rows={5} required minLength={10} />
              )}
            </label>
            {error && (
              <p className="error-message" role="alert">
                {error.message}
              </p>
            )}
            <div>
              <Button disabled={add.isPending} type="submit" variant="outline">
                {add.isPending ? "Adding…" : "Add source"}
              </Button>
            </div>
          </form>
        )}
      </More>
      <More title="Advanced: how the Fit Score is weighted">
        <form
          className="form"
          onSubmit={(e) => {
            e.preventDefault();
            weights.mutate(
              Object.fromEntries(
                Array.from(new FormData(e.currentTarget)).map(([k, v]) => [k, Number(v)]),
              ),
            );
          }}
        >
          <p className="hint">The numbers must add up to 100. They apply to your next check.</p>
          <div className="form-grid">
            {Object.entries(s.weights).map(([k, v]) => (
              <label key={k}>
                {label(k)}
                <input name={k} type="number" min="0" max="100" defaultValue={v} required />
              </label>
            ))}
          </div>
          {weights.error && (
            <p className="error-message" role="alert">
              {weights.error.message}
            </p>
          )}
          <div className="actions">
            <Button variant="outline" disabled={weights.isPending}>
              Save weights
            </Button>
            {weights.isSuccess && (
              <span className="success-text" role="status">
                Saved
              </span>
            )}
          </div>
        </form>
      </More>
      {s.source_text && (
        <More title="The text we read">
          <pre className="raw-page">{s.source_text}</pre>
        </More>
      )}
    </div>
  );
}
