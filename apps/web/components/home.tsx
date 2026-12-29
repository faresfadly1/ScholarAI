"use client";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { fetchApplications, isWorking, upcoming, type Applications } from "@/lib/applications";
import { plain } from "@/lib/fit";
import type { Auth, DiscoveryResult } from "@/types";
import { Entry } from "./entry";
import { Funding, KeyFacts } from "./listing";
import { Button } from "./ui/button";
import { ErrorState, Loading, PageHeader } from "./ui/common";

export function Home() {
  const router = useRouter();
  const session = useQuery({ queryKey: ["session"], queryFn: () => api<Auth>("/auth/me") });
  const q = useQuery({
    queryKey: ["applications"],
    queryFn: fetchApplications,
    refetchInterval: (query) => (isWorking(query.state.data) ? 4000 : false),
  });
  const next = upcoming(q.data?.items || []);
  return (
    <>
      <PageHeader title={`Welcome, ${session.data?.user.name.split(" ")[0] || ""}`} />
      <form
        className="search"
        role="search"
        onSubmit={(e) => {
          e.preventDefault();
          const value = String(new FormData(e.currentTarget).get("q") || "").trim();
          router.push(value ? `/discover?q=${encodeURIComponent(value)}` : "/discover");
        }}
      >
        <input
          name="q"
          type="search"
          maxLength={200}
          aria-label="Search scholarships"
          placeholder="Search by name, country or subject"
        />
        <Button type="submit">Search</Button>
      </form>
      {q.isLoading ? (
        <Loading />
      ) : q.error ? (
        <ErrorState error={q.error} retry={() => q.refetch()} />
      ) : (
        q.data && (
          <>
            <Start data={q.data} />
            {next.length > 0 && (
              <section className="section" aria-labelledby="next-deadlines">
                <div className="section-head">
                  <h2 id="next-deadlines">Your next deadlines</h2>
                  <Link href="/applications">All my applications</Link>
                </div>
                <ul className="entries">
                  {next.slice(0, 4).map((i) => (
                    <Entry
                      key={i.key}
                      title={i.name}
                      href={i.analysis ? `/analysis/${i.analysis.id}` : i.href}
                      due={{ deadline: i.deadline, daysLeft: i.days_left, status: i.status }}
                    >
                      <p className="muted">
                        {i.open_tasks
                          ? `${i.open_tasks} ${i.open_tasks === 1 ? "thing" : "things"} left to do`
                          : i.analysis
                            ? "Nothing left on your list"
                            : "Eligibility not checked yet"}
                      </p>
                    </Entry>
                  ))}
                </ul>
              </section>
            )}
            <Todo data={q.data} />
            {next.length < 3 && <ClosingSoon />}
          </>
        )
      )}
    </>
  );
}

/** The three steps before the product is useful. Gone once they are done. */
function Start({ data }: { data: Applications }) {
  const steps = [
    {
      done: data.documents.cv === "Processed",
      title: "Add your CV",
      text:
        data.documents.cv === "Processing"
          ? "We are reading it now."
          : "Your eligibility is checked against your own documents.",
      href: "/documents",
      action: "Add CV",
    },
    {
      done: data.items.length > 0,
      title: "Save a scholarship",
      text: "Deadlines and funding come from official pages.",
      href: "/discover",
      action: "Search",
    },
    {
      done: data.items.some((i) => i.analysis),
      title: "Check your eligibility",
      text: "See which requirements you meet and what is missing.",
      href: data.items.length ? "/applications" : "/discover",
      action: "Check",
    },
  ];
  if (steps.every((s) => s.done)) return null;
  const now = steps.findIndex((s) => !s.done);
  return (
    <section className="section" aria-labelledby="start">
      <h2 id="start">Get started</h2>
      <ol className="steps">
        {steps.map((s, i) => (
          <li key={s.title} className={s.done ? "is-done" : ""}>
            <div>
              <strong>{s.title}</strong>
              {s.done ? (
                <span className="sr-only"> (done)</span>
              ) : (
                <p className="muted">{s.text}</p>
              )}
            </div>
            {!s.done && (
              <Button asChild size="sm" variant={i === now ? "default" : "outline"}>
                <Link href={s.href}>{s.action}</Link>
              </Button>
            )}
          </li>
        ))}
      </ol>
    </section>
  );
}

function Todo({ data }: { data: Applications }) {
  const client = useQueryClient();
  const done = useMutation({
    mutationFn: (id: string) =>
      api(`/roadmap/tasks/${id}`, {
        method: "PATCH",
        body: JSON.stringify({ status: "Completed" }),
      }),
    onSuccess: () => client.invalidateQueries({ queryKey: ["applications"] }),
  });
  if (!data.tasks.length) return null;
  return (
    <section className="section" aria-labelledby="todo">
      <div className="section-head">
        <h2 id="todo">To do</h2>
        <Link href="/roadmap">All tasks</Link>
      </div>
      {done.error && (
        <p className="error-message" role="alert">
          {done.error.message}
        </p>
      )}
      <ul className="tasks">
        {data.tasks.map((t) => {
          const checked = done.isPending && done.variables === t.id;
          return (
            <li key={t.id} className={checked ? "is-done" : ""}>
              <input
                id={`t-${t.id}`}
                type="checkbox"
                checked={checked}
                disabled={done.isPending}
                onChange={() => done.mutate(t.id)}
              />
              <div>
                <label htmlFor={`t-${t.id}`}>{plain(t.title)}</label>
                <Link className="small" href={`/analysis/${t.analysis_id}`}>
                  {t.scholarship}
                </Link>
              </div>
            </li>
          );
        })}
      </ul>
    </section>
  );
}

function ClosingSoon() {
  const q = useQuery({
    queryKey: ["closing-soon"],
    queryFn: () =>
      api<DiscoveryResult>(
        "/discovery?kind=scholarship&status=Open&funding=full&funding=partial&sort=deadline&page_size=4",
      ),
    staleTime: 600_000,
  });
  if (!q.data?.items.length) return null;
  return (
    <section className="section" aria-labelledby="closing">
      <div className="section-head">
        <h2 id="closing">Funded scholarships open now</h2>
        <Link href="/discover?kind=scholarship&status=Open">See all open</Link>
      </div>
      <ul className="entries">
        {q.data.items.map((i) => (
          <Entry
            key={i.slug}
            title={i.name}
            href={`/discover/${i.slug}`}
            due={{ deadline: i.deadline, daysLeft: i.days_left, status: i.status, opens: i.opens }}
          >
            <KeyFacts item={i} />
            <Funding item={i} />
          </Entry>
        ))}
      </ul>
    </section>
  );
}
