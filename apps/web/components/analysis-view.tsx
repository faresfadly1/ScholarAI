"use client";
import Link from "next/link";
import { useState } from "react";
import { useRouter } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ChevronLeft } from "lucide-react";
import { api, downloadJson } from "@/lib/api";
import { fetchApplications } from "@/lib/applications";
import { formatDate } from "@/lib/utils";
import type { Analysis, Evaluation, Task } from "@/types";
import { nextAction, onlyToCheck, plain, STATUS_WORDS } from "@/lib/fit";
import { Questions } from "./assistant";
import { daysText } from "./entry";
import { FitMaths, Verdict } from "./fit";
import { useTaskStatus } from "./planning";
import { Button } from "./ui/button";
import { ErrorState, Loading, Modal, More, PageHeader } from "./ui/common";

const Back = () => (
  <Link href="/applications" className="back-link">
    <ChevronLeft size={18} aria-hidden /> My applications
  </Link>
);
export function AnalysisPage({ id }: { id: string }) {
  const router = useRouter(),
    client = useQueryClient();
  const [deleting, setDeleting] = useState(false);
  const q = useQuery({
    queryKey: ["analysis", id],
    queryFn: () => api<Analysis>(`/analyses/${id}`),
    refetchInterval: (query) => (query.state.data?.status === "Processing" ? 1500 : false),
  });
  const done = q.data?.status === "Completed";
  const tasks = useQuery({
    queryKey: ["roadmap", id],
    queryFn: () => api<Task[]>(`/analyses/${id}/roadmap`),
    enabled: done,
  });
  const mine = useQuery({ queryKey: ["applications"], queryFn: fetchApplications });
  const history =
    mine.data?.items.find((i) => i.analysis?.history.some((h) => h.id === id))?.analysis?.history ||
    [];
  const rerun = useMutation({
    mutationFn: () => api<Analysis>(`/analyses/${id}/rerun`, { method: "POST" }),
    onSuccess: (a) => {
      client.invalidateQueries({ queryKey: ["applications"] });
      router.push(`/analysis/${a.id}`);
    },
  });
  const remove = useMutation({
    mutationFn: () => api(`/analyses/${id}`, { method: "DELETE" }),
    onSuccess: () => {
      client.invalidateQueries({ queryKey: ["applications"] });
      router.push("/applications");
    },
  });
  if (q.isLoading) return <Loading />;
  if (q.error || !q.data) return <ErrorState error={q.error} retry={() => q.refetch()} />;
  const a = q.data;
  if (a.status === "Processing")
    return (
      <>
        <PageHeader before={<Back />} title={a.snapshot.scholarship?.name || "Checking"} />
        <Loading text="Comparing the requirements with your documents…" />
      </>
    );
  if (a.status === "Failed")
    return (
      <>
        <PageHeader before={<Back />} title={a.snapshot.scholarship?.name || "Eligibility check"} />
        <ErrorState
          error={new Error(rerun.error?.message || a.error || "The check did not finish.")}
          retry={() => rerun.mutate()}
        />
      </>
    );
  const r = a.result,
    s = a.snapshot.scholarship;
  const newest = !history.length || history[0].id === id;
  return (
    <>
      <PageHeader
        before={<Back />}
        title={s.name}
        description={
          <>
            {s.deadline ? `Deadline ${formatDate(s.deadline)}` : "No deadline stated"}
            {r.closed
              ? ", applications closed"
              : r.days_remaining !== null && r.days_remaining >= 0
                ? `, ${daysText(r.days_remaining)}`
                : ""}
          </>
        }
      />
      {!newest && (
        <p className="notice is-due">
          This is an older check from {formatDate(a.created_at)}.{" "}
          <Link href={`/analysis/${history[0].id}`}>Open the latest</Link>
        </p>
      )}
      <Verdict result={r} />
      <div className="actions">
        <Button disabled={rerun.isPending} variant="outline" onClick={() => rerun.mutate()}>
          {rerun.isPending ? "Checking…" : "Check again"}
        </Button>
        <Button asChild variant="outline">
          <Link href={`/analysis/${id}/simulate`}>Try “what if”</Link>
        </Button>
        <Button asChild variant="outline">
          <Link href={`/analysis/${id}/report`}>Report</Link>
        </Button>
        {s.source_url && (
          <Button asChild variant="ghost">
            <a href={s.source_url} target="_blank" rel="noreferrer">
              Official page
            </a>
          </Button>
        )}
      </div>
      {rerun.error && (
        <p className="error-message" role="alert">
          {rerun.error.message}
        </p>
      )}
      <Requirements
        evaluations={r.evaluations}
        tasks={tasks.data || []}
        documents={
          r.documents_required > 0
            ? `${r.documents_complete} of ${r.documents_required} required documents found`
            : ""
        }
      />
      <div>
        <More title="Ask about this result">
          <Questions analysisId={id} />
        </More>
        <More title="How the Fit Score is calculated">
          <FitMaths result={r} />
        </More>
        <More title="Earlier checks and data">
          {history.length > 1 && (
            <ul>
              {history.map((h) => (
                <li key={h.id}>
                  {h.id === id ? (
                    <strong>
                      Check {h.version}, {formatDate(h.created_at)} (shown)
                    </strong>
                  ) : (
                    <Link href={`/analysis/${h.id}`}>
                      Check {h.version}, {formatDate(h.created_at)}
                    </Link>
                  )}
                </li>
              ))}
            </ul>
          )}
          <p className="hint">
            Check {a.version}, made on {formatDate(a.created_at)} with version{" "}
            {a.snapshot.profile_version} of your profile and scoring method{" "}
            {r.scoring_version || "1.0"}.
          </p>
          <div className="actions">
            <Button
              variant="outline"
              size="sm"
              onClick={() => downloadJson(a, `scholarai-analysis-${id}.json`)}
            >
              Download data (JSON)
            </Button>
            <Button variant="ghost" size="sm" onClick={() => setDeleting(true)}>
              Delete this check
            </Button>
          </div>
        </More>
      </div>
      <Modal
        open={deleting}
        onOpenChange={setDeleting}
        title="Delete this check?"
        description="The result, its tasks, simulations and questions are deleted. Your documents stay."
      >
        {remove.error && (
          <p className="error-message" role="alert">
            {remove.error.message}
          </p>
        )}
        <div className="actions">
          <Button variant="destructive" disabled={remove.isPending} onClick={() => remove.mutate()}>
            Delete
          </Button>
          <Button variant="outline" onClick={() => setDeleting(false)}>
            Keep
          </Button>
        </div>
      </Modal>
    </>
  );
}

const GROUPS: { title: string; note?: string; test: (e: Evaluation) => boolean }[] = [
  { title: "Not met", test: (e) => e.status === "NOT_SATISFIED" },
  {
    title: "Still open",
    note: "Not counted against you. Tick what you have taken care of.",
    test: (e) =>
      ["MISSING_EVIDENCE", "UNCERTAIN", "MANUAL_REVIEW"].includes(e.status) && !onlyToCheck(e),
  },
  { title: "Met", test: (e) => e.status === "SATISFIED" },
];
function Requirements({
  evaluations,
  tasks,
  documents,
}: {
  evaluations: Evaluation[];
  tasks: Task[];
  documents: string;
}) {
  const taskOf = (e: Evaluation) => tasks.find((t) => t.data.criterion_id === e.criterion.id);
  const read = evaluations.filter(onlyToCheck);
  const other = evaluations.filter((e) => e.status === "NOT_APPLICABLE");
  return (
    <>
      {GROUPS.map((g) => {
        const list = evaluations.filter(g.test);
        if (!list.length) return null;
        return (
          <section className="section" key={g.title} aria-label={g.title}>
            <div className="section-head">
              <h2>
                {g.title} ({list.length})
              </h2>
              {g.title === "Still open" && <span className="muted">{documents}</span>}
            </div>
            {g.note && <p className="muted">{g.note}</p>}
            <div>
              {list.map((e, i) => (
                <EvidenceRow evaluation={e} task={taskOf(e)} key={i} />
              ))}
            </div>
          </section>
        );
      })}
      {read.length + other.length > 0 && (
        <div>
          {read.length > 0 && (
            <More
              title={`Read these yourself (${read.length})`}
              open={read.length === evaluations.length}
            >
              <p className="muted">
                Statements from the official page that no rule can check. They are not scored.
              </p>
              <div>
                {read.map((e, i) => (
                  <EvidenceRow evaluation={e} key={i} />
                ))}
              </div>
            </More>
          )}
          {other.length > 0 && (
            <More title={`Does not apply to you (${other.length})`}>
              <div>
                {other.map((e, i) => (
                  <EvidenceRow evaluation={e} key={i} />
                ))}
              </div>
            </More>
          )}
        </div>
      )}
    </>
  );
}

export function EvidenceRow({ evaluation: e, task }: { evaluation: Evaluation; task?: Task }) {
  const action = nextAction(e);
  const mark = useTaskStatus();
  const status = mark.isPending ? mark.variables.status : task?.status;
  const done = status === "Completed";
  const open = e.status !== "SATISFIED" && e.status !== "NOT_APPLICABLE";
  const tone =
    e.status === "SATISFIED" ? "tone-good" : e.status === "NOT_SATISFIED" ? "tone-bad" : "tone-due";
  return (
    <div className={`need-row${done ? " is-done" : ""}`}>
      {task && (
        <input
          type="checkbox"
          aria-label={`Taken care of: ${plain(e.criterion.title)}`}
          checked={done}
          disabled={mark.isPending}
          onChange={() => mark.mutate({ id: task.id, status: done ? "Not Started" : "Completed" })}
        />
      )}
      <details className="need">
        <summary>
          <span className="need-title">
            <span>{plain(e.criterion.title)}</span>
            {open && !done && (
              <small>
                <span className={tone}>{STATUS_WORDS[e.status]}</span>
                {!e.criterion.mandatory && !e.criterion.conditions?.unread && ", preferred only"}
              </small>
            )}
          </span>
        </summary>
        <div className="need-body">
          <p>{plain(e.reason)}</p>
          {action && (
            <p>
              <Link href={action.href}>{action.text}</Link>
            </p>
          )}
          <h4>The official wording</h4>
          <blockquote>{e.criterion.source_text}</blockquote>
          {e.criterion.source_url && (
            <a href={e.criterion.source_url} target="_blank" rel="noreferrer">
              {sourceHost(e.criterion.source_url)}
            </a>
          )}
          {e.evidence.length > 0 && (
            <>
              <h4>In your documents</h4>
              {e.evidence.map((f, i) => (
                <div key={i}>
                  <blockquote>{f.snippet}</blockquote>
                  <span className="hint">
                    {f.source}
                    {f.page ? `, page ${f.page}` : ""}
                    {f.corrected_at ? `, corrected by you to ${String(f.value)}` : ""}
                  </span>
                </div>
              ))}
            </>
          )}
        </div>
      </details>
    </div>
  );
}
function sourceHost(url: string) {
  try {
    const u = new URL(url);
    return u.hostname.replace(/^www\./, "") + (/\.pdf$/i.test(u.pathname) ? " (PDF)" : "");
  } catch {
    return "Official page";
  }
}
