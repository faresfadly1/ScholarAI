"use client";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { ChevronLeft } from "lucide-react";
import { api } from "@/lib/api";
import { formatDate } from "@/lib/utils";
import type { Analysis, Task } from "@/types";
import { Button } from "./ui/button";
import { ErrorState, Loading } from "./ui/common";
import { FitMaths } from "./fit";
import { BOILERPLATE } from "./planning";
import { eligibilityText } from "@/lib/applications";
import {
  fitOf,
  fitStatusLabel,
  isEarly,
  plain,
  rangeText,
  requirementKind,
  scoreText,
  STATUS_WORDS,
} from "@/lib/fit";
export function Report({ id }: { id: string }) {
  const q = useQuery({
    queryKey: ["report", id],
    queryFn: async () => ({
      analysis: await api<Analysis>(`/analyses/${id}`),
      tasks: await api<Task[]>(`/analyses/${id}/roadmap`),
    }),
  });
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorState error={q.error} retry={() => q.refetch()} />;
  if (!q.data) return null;
  const a = q.data.analysis;
  if (a.status !== "Completed")
    return <Loading text="The report is ready when the check finishes." />;
  const fit = fitOf(a.result);
  const s = a.snapshot.scholarship;
  return (
    <article className="print-report">
      <div className="split no-print">
        <Link href={`/analysis/${id}`} className="back-link">
          <ChevronLeft size={18} aria-hidden /> Result
        </Link>
        <Button onClick={() => window.print()}>Print or save as PDF</Button>
      </div>
      <h1>{s.name}</h1>
      <dl>
        <dt>Student</dt>
        <dd>{a.snapshot.profile.full_name || "Student"}</dd>
        <dt>Deadline</dt>
        <dd>{formatDate(s.deadline)}</dd>
        <dt>Checked on</dt>
        <dd>
          {formatDate(a.created_at)} (check {a.version})
        </dd>
        <dt>Eligibility</dt>
        <dd>
          <strong>{eligibilityText(a.result)}</strong>
        </dd>
        <dt>Fit Score</dt>
        <dd>
          {isEarly(fit) && fit.range ? (
            <>
              <strong>{rangeText(fit.range)}</strong> of 100, too early for one number
            </>
          ) : (
            <>
              <strong>{fit.value === null ? "Not available" : `${scoreText(fit)} of 100`}</strong> (
              {fitStatusLabel(fit).toLowerCase()})
              {fit.range &&
                fit.status === "provisional" &&
                `, between ${rangeText(fit.range).replace(" to ", " and ")}`}
            </>
          )}
          {!fit.legacy && `, ${fit.decided} of ${fit.applicable} requirements decided`}
        </dd>
        <dt>Documents</dt>
        <dd>
          {a.result.documents_complete} of {a.result.documents_required} required documents
        </dd>
      </dl>
      {fit.message && <p>{fit.message}</p>}
      {q.data.tasks.length > 0 && (
        <>
          <h2>To do</h2>
          {q.data.tasks.map((t) => (
            <div key={t.id} className="report-item">
              <h3>
                {plain(t.data.title)}
                {t.status === "Completed" && " (done)"}
              </h3>
              <p>{plain(t.data.description.replace(BOILERPLATE, ""))}</p>
            </div>
          ))}
        </>
      )}
      <h2>Requirements and evidence</h2>
      {a.result.evaluations.map((e, i) => (
        <section className="report-item" key={i}>
          <h3>
            {plain(e.criterion.title)}: {STATUS_WORDS[e.status].toLowerCase()}
            {
              { REQUIRED: "", PREFERRED: " (preferred)", "TO CHECK": " (read this yourself)" }[
                requirementKind(e.criterion)
              ]
            }
          </h3>
          <blockquote>{e.criterion.source_text}</blockquote>
          {e.criterion.source_url && <p className="hint wrap">Source: {e.criterion.source_url}</p>}
          <p>{plain(e.reason)}</p>
          {e.evidence.map((f, j) => (
            <p key={j} className="hint">
              {f.source}
              {f.page ? `, page ${f.page}` : ""}: “{f.snippet}”
              {f.corrected_at ? ` (corrected to ${String(f.value)})` : ""}
            </p>
          ))}
        </section>
      ))}
      <h2>How the Fit Score is calculated</h2>
      <FitMaths result={a.result} />
      <footer className="hint">
        This report compares your documents with the published requirements. It does not predict or
        guarantee selection. Confirm every requirement on the official page.
      </footer>
    </article>
  );
}
