"use client";
import Link from "next/link";
import { useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { ChevronLeft } from "lucide-react";
import { api } from "@/lib/api";
import { eligibilityText, fetchApplications } from "@/lib/applications";
import { formatDate, label } from "@/lib/utils";
import { compareFit, fitOf, type FitView, isEarly, plain, scoreText, shortFit } from "@/lib/fit";
import type { Analysis, Simulation, Task } from "@/types";
import { Score } from "./fit";
import { Button } from "./ui/button";
import { Empty, ErrorState, Loading, PageHeader } from "./ui/common";

const Back = ({ href, text }: { href: string; text: string }) => (
  <Link href={href} className="back-link">
    <ChevronLeft size={18} aria-hidden /> {text}
  </Link>
);

// --------------------------------------------------------------------------------------- tasks
export const BOILERPLATE =
  / Check the source requirement and upload genuine supporting evidence\.$|^Historical application: /g;
export function useTaskStatus() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ id, status }: { id: string; status: Task["status"] }) =>
      api(`/roadmap/tasks/${id}`, { method: "PATCH", body: JSON.stringify({ status }) }),
    // Stay pending until the lists are fresh, so the tick does not jump back.
    onSettled: () =>
      Promise.all([
        client.invalidateQueries({ queryKey: ["roadmap"] }),
        client.invalidateQueries({ queryKey: ["applications"] }),
      ]),
  });
}
export function TaskList({ tasks, limit = Infinity }: { tasks: Task[]; limit?: number }) {
  const [all, setAll] = useState(false);
  const update = useTaskStatus();
  const sorted = [...tasks].sort(
    (a, b) =>
      Number(a.status === "Completed") - Number(b.status === "Completed") ||
      (b.data.priority_score || 0) - (a.data.priority_score || 0),
  );
  const shown = all ? sorted : sorted.slice(0, limit);
  return (
    <>
      {update.error && (
        <p className="error-message" role="alert">
          {update.error.message}
        </p>
      )}
      <ul className="tasks">
        {shown.map((t) => {
          const status =
            update.isPending && update.variables.id === t.id ? update.variables.status : t.status;
          const done = status === "Completed";
          return (
            <li key={t.id} className={done ? "is-done" : ""}>
              <input
                id={`task-${t.id}`}
                type="checkbox"
                checked={done}
                disabled={update.isPending}
                onChange={() =>
                  update.mutate({ id: t.id, status: done ? "Not Started" : "Completed" })
                }
              />
              <div>
                <label htmlFor={`task-${t.id}`}>{plain(t.data.title)}</label>
                {!done && (
                  <p className="muted">{plain(t.data.description.replace(BOILERPLATE, ""))}</p>
                )}
              </div>
            </li>
          );
        })}
      </ul>
      {sorted.length > shown.length && (
        <div>
          <button type="button" className="link-button" onClick={() => setAll(true)}>
            Show {sorted.length - shown.length} more
          </button>
        </div>
      )}
    </>
  );
}

export function RoadmapPage({ id }: { id?: string }) {
  const q = useQuery({
    queryKey: ["roadmap", id || "all"],
    queryFn: () => api<Task[]>(id ? `/analyses/${id}/roadmap` : "/roadmap"),
  });
  const mine = useQuery({ queryKey: ["applications"], queryFn: fetchApplications });
  const items = mine.data?.items || [];
  // Only the newest check of each scholarship has current tasks.
  const groups = (id ? [id] : items.flatMap((i) => (i.analysis ? [i.analysis.id] : [])))
    .map((analysis) => ({
      analysis,
      name: items.find((i) => i.analysis?.history.some((h) => h.id === analysis))?.name,
      tasks: (q.data || []).filter((t) => t.analysis_id === analysis),
    }))
    .filter((g) => g.tasks.length);
  return (
    <>
      <PageHeader
        before={
          <Back
            href={id ? `/analysis/${id}` : "/applications"}
            text={id ? "Result" : "My applications"}
          />
        }
        title="Tasks"
      />
      {q.isLoading || mine.isLoading ? (
        <Loading />
      ) : q.error ? (
        <ErrorState error={q.error} retry={() => q.refetch()} />
      ) : groups.length ? (
        groups.map((g) => (
          <section className="section" key={g.analysis}>
            <h2>
              <Link href={`/analysis/${g.analysis}`}>{g.name || "Scholarship"}</Link>
            </h2>
            <TaskList tasks={g.tasks} />
          </section>
        ))
      ) : (
        <Empty
          title="No tasks yet"
          description="Check your eligibility for a scholarship. Whatever is missing becomes a task here."
        >
          <Button asChild variant="outline">
            <Link href="/applications">My applications</Link>
          </Button>
        </Empty>
      )}
    </>
  );
}

// ------------------------------------------------------------------------------------- what if
type Form = {
  toefl: string;
  ielts: string;
  gpa: string;
  recommendation_letters: string;
  graduation_date: string;
  skills: string;
  research: string;
};
const NUMBERS: { name: keyof Form; label: string; max: number; step: string }[] = [
  { name: "gpa", label: "GPA, on your own scale", max: 100, step: "0.01" },
  { name: "ielts", label: "IELTS score", max: 9, step: "0.5" },
  { name: "toefl", label: "TOEFL score", max: 120, step: "1" },
  { name: "recommendation_letters", label: "Recommendation letters", max: 10, step: "1" },
];
export function SimulationPage({ id }: { id: string }) {
  const [form, setForm] = useState<Partial<Form>>({});
  const set = (name: keyof Form) => (e: { target: { value: string } }) =>
    setForm({ ...form, [name]: e.target.value });
  const q = useQuery({
    queryKey: ["analysis", id],
    queryFn: () => api<Analysis>(`/analyses/${id}`),
  });
  const run = useMutation({
    mutationFn: () => {
      const body: Record<string, unknown> = {};
      for (const n of NUMBERS) if (form[n.name]) body[n.name] = Number(form[n.name]);
      if (form.graduation_date) body.graduation_date = form.graduation_date;
      if (form.skills?.trim())
        body.skills = form.skills
          .split(",")
          .map((s) => s.trim())
          .filter(Boolean);
      if (form.research?.trim()) body.research = form.research.split("\n").filter((s) => s.trim());
      return api<Simulation>(`/analyses/${id}/simulate`, {
        method: "POST",
        body: JSON.stringify(body),
      });
    },
  });
  if (q.isLoading) return <Loading />;
  if (q.error || !q.data) return <ErrorState error={q.error} retry={() => q.refetch()} />;
  const a = q.data;
  const view = (fit: Simulation["current_fit"], fallback: FitView): FitView =>
    fit ? { ...fit, legacy: false } : fallback;
  const current = view(run.data?.current_fit, fitOf(a.result));
  const after = view(run.data?.simulated_fit, current);
  const empty = !Object.values(form).some((v) => v?.trim());
  return (
    <>
      <PageHeader
        before={<Back href={`/analysis/${id}`} text="Result" />}
        title="What if?"
        description={`See how a change would affect your result for ${a.snapshot.scholarship.name}. Nothing in your profile changes.`}
      />
      <form
        className="form"
        onSubmit={(e) => {
          e.preventDefault();
          run.mutate();
        }}
      >
        <div className="form-grid">
          {NUMBERS.map((n) => (
            <label key={n.name}>
              {n.label}
              <input
                type="number"
                inputMode="decimal"
                min="0"
                max={n.max}
                step={n.step}
                value={form[n.name] || ""}
                onChange={set(n.name)}
              />
            </label>
          ))}
          <label>
            Graduation date
            <input
              type="date"
              value={form.graduation_date || ""}
              onChange={set("graduation_date")}
            />
          </label>
          <label>
            Skills
            <input
              value={form.skills || ""}
              onChange={set("skills")}
              placeholder="Python, statistics"
            />
          </label>
        </div>
        <label>
          Research, one per line
          <textarea rows={2} value={form.research || ""} onChange={set("research")} />
        </label>
        <p className="hint">Fill in only what you want to change.</p>
        {run.error && (
          <p className="error-message" role="alert">
            {run.error.message}
          </p>
        )}
        <div>
          <Button disabled={run.isPending || empty} type="submit">
            {run.isPending ? "Calculating…" : "Show the difference"}
          </Button>
        </div>
      </form>
      {run.data && (
        <section className="section" aria-live="polite" aria-labelledby="diff">
          <h2 id="diff">
            {run.data.difference === null
              ? "The two results cannot be compared"
              : run.data.difference === 0
                ? "No change to your Fit Score"
                : `${run.data.difference > 0 ? "+" : ""}${run.data.difference} points`}
          </h2>
          <div className="actions" style={{ gap: 48 }}>
            <Score
              text="Now"
              value={current.value}
              range={current.status === "provisional" ? current.range : null}
              early={isEarly(current)}
            />
            <Score
              text="With this change"
              value={after.value}
              range={after.status === "provisional" ? after.range : null}
              early={isEarly(after)}
            />
          </div>
          <p>
            Eligibility
            {run.data.current_eligibility && run.data.current_eligibility !== run.data.eligibility
              ? ` goes from “${run.data.current_eligibility}” to “${run.data.eligibility}”.`
              : `: ${run.data.eligibility}.`}
          </p>
          <div className="table-scroll" tabIndex={0} role="region" aria-label="Score by category">
            <table>
              <thead>
                <tr>
                  <th scope="col">Category</th>
                  <th scope="col">Now</th>
                  <th scope="col">With this change</th>
                </tr>
              </thead>
              <tbody>
                {Object.entries(run.data.categories).map(([k, c]) => (
                  <tr key={k}>
                    <th scope="row">{label(k)}</th>
                    <td>{fmt(run.data.current_categories[k]?.score)}</td>
                    <td>{fmt(c.score)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="hint">
            A calculation, not a prediction. In your application, state only what you have achieved.
          </p>
        </section>
      )}
    </>
  );
}

// ------------------------------------------------------------------------------ compare results
export function ComparePage() {
  const [selected, setSelected] = useState<string[]>([]);
  const mine = useQuery({ queryKey: ["applications"], queryFn: fetchApplications });
  const options = (mine.data?.items || []).flatMap((i) =>
    i.analysis?.status === "Completed" ? [{ id: i.analysis.id, item: i, a: i.analysis }] : [],
  );
  const q = useQuery({
    queryKey: ["compare", [...selected].sort().join()],
    queryFn: () => api<Analysis[]>("/compare", { method: "POST", body: JSON.stringify(selected) }),
    enabled: selected.length > 1,
  });
  const rows = selected.length > 1 ? [...(q.data || [])] : [];
  rows.sort((a, b) => compareFit(a.result, b.result));
  const cell = (name: string, value: (a: Analysis) => React.ReactNode) => (
    <tr key={name}>
      <th scope="row">{name}</th>
      {rows.map((a) => (
        <td key={a.id}>{value(a)}</td>
      ))}
    </tr>
  );
  return (
    <>
      <PageHeader
        before={<Back href="/applications" text="My applications" />}
        title="Compare results"
      />
      {mine.isLoading ? (
        <Loading />
      ) : mine.error ? (
        <ErrorState error={mine.error} retry={() => mine.refetch()} />
      ) : options.length < 2 ? (
        <Empty
          title="You need two results"
          description="Check your eligibility for at least two scholarships to compare them."
        >
          <Button asChild variant="outline">
            <Link href="/applications">My applications</Link>
          </Button>
        </Empty>
      ) : (
        <fieldset className="check-list section">
          <legend className="muted">Choose two to four.</legend>
          {options.map(({ id, item, a }) => (
            <label key={id} className="check">
              <input
                type="checkbox"
                checked={selected.includes(id)}
                disabled={!selected.includes(id) && selected.length >= 4}
                onChange={(e) =>
                  setSelected(
                    e.target.checked ? [...selected, id] : selected.filter((x) => x !== id),
                  )
                }
              />
              {item.name}
              {a.fit && <span className="muted">{shortFit(a.fit)}</span>}
            </label>
          ))}
        </fieldset>
      )}
      {q.isFetching && <Loading text="Comparing…" />}
      {q.error && (
        <p className="error-message" role="alert">
          {q.error.message}
        </p>
      )}
      {rows.length > 0 && !q.isFetching && (
        <div className="table-scroll" tabIndex={0} role="region" aria-label="Comparison">
          <table className="compare-table">
            <thead>
              <tr>
                <td />
                {rows.map((a) => (
                  <th key={a.id} scope="col">
                    <Link href={`/analysis/${a.id}`}>{a.snapshot.scholarship.name}</Link>
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {cell("Eligibility", (a) => eligibilityText(a.result))}
              {cell("Fit Score", (a) => {
                const fit = fitOf(a.result);
                return (
                  <>
                    <strong>
                      {fit.value === null
                        ? "Not available"
                        : isEarly(fit)
                          ? "Too early"
                          : scoreText(fit)}
                    </strong>
                    {fit.status === "provisional" && fit.range && (
                      <span className="hint">
                        {" "}
                        provisional, {Math.round(fit.range.min)} to {Math.round(fit.range.max)}
                      </span>
                    )}
                  </>
                );
              })}
              {cell("Deadline", (a) => formatDate(a.snapshot.scholarship.deadline))}
              {cell(
                "Required documents",
                (a) => `${a.result.documents_complete} of ${a.result.documents_required}`,
              )}
              {["academic", "research", "technical", "language", "experience", "documents"].map(
                (c) => cell(label(c), (a) => fmt(a.result.categories[c]?.score)),
              )}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}
function fmt(value: number | null | undefined) {
  return value === null || value === undefined ? "Not scored" : Math.round(value);
}
