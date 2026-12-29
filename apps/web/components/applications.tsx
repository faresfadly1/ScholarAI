"use client";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { LoaderCircle } from "lucide-react";
import {
  type Application,
  eligibilityText,
  fetchApplications,
  groupApplications,
  isWorking,
  saveProgress,
  STAGES,
  type Stage,
  toneOf,
} from "@/lib/applications";
import { shortFit } from "@/lib/fit";
import { CheckEligibility } from "./check-eligibility";
import { Entry } from "./entry";
import { Button } from "./ui/button";
import { Empty, ErrorState, Loading, More, PageHeader } from "./ui/common";

export function ApplicationsPage() {
  const q = useQuery({
    queryKey: ["applications"],
    queryFn: fetchApplications,
    refetchInterval: (query) => (isWorking(query.state.data) ? 3000 : false),
  });
  const items = q.data?.items || [];
  const { groups, dropped } = groupApplications(items);
  const checked = items.filter((i) => i.analysis?.status === "Completed").length;
  return (
    <>
      <PageHeader title="My applications">
        {!!q.data?.tasks.length && (
          <Button asChild variant="outline" size="sm">
            <Link href="/roadmap">All tasks</Link>
          </Button>
        )}
        {checked > 1 && (
          <Button asChild variant="outline" size="sm">
            <Link href="/compare">Compare results</Link>
          </Button>
        )}
        <Button asChild size="sm" variant={items.length ? "outline" : "default"}>
          <Link href="/scholarships/new?tab=import">Add from a link or file</Link>
        </Button>
      </PageHeader>
      {q.isLoading ? (
        <Loading />
      ) : q.error ? (
        <ErrorState error={q.error} retry={() => q.refetch()} />
      ) : !items.length ? (
        <Empty
          title="Nothing saved yet"
          description="Save a scholarship in Discover and it appears here with its deadline."
        >
          <Button asChild>
            <Link href="/discover">Find a scholarship</Link>
          </Button>
        </Empty>
      ) : (
        <>
          {groups.map((g) => (
            <section className="section" key={g.title} aria-label={g.title}>
              <h2>{g.title}</h2>
              <ul className="entries">
                {g.items.map((i) => (
                  <Row key={i.key} item={i} />
                ))}
              </ul>
            </section>
          ))}
          {dropped.length > 0 && (
            <More title={`Not applying (${dropped.length})`} open={!groups.length}>
              <ul className="entries">
                {dropped.map((i) => (
                  <Row key={i.key} item={i} />
                ))}
              </ul>
            </More>
          )}
        </>
      )}
    </>
  );
}

function Row({ item }: { item: Application }) {
  const a = item.analysis;
  return (
    <Entry
      title={item.name}
      href={item.href}
      due={{
        deadline: item.deadline,
        daysLeft: item.days_left,
        status: item.status,
        quiet: ![null, "Interested", "Preparing"].includes(item.stage),
      }}
      side={
        <>
          <StageSelect item={item} />
          {a?.status === "Completed" ? (
            <Button asChild size="sm">
              <Link href={`/analysis/${a.id}`}>
                See result<span className="sr-only"> for {item.name}</span>
              </Link>
            </Button>
          ) : a?.status === "Processing" ? (
            <span className="hint">
              <LoaderCircle size={16} className="spin" aria-hidden /> Checking…
            </span>
          ) : item.reading === "Failed" || item.kind === "catalog" ? (
            <Button asChild size="sm" variant="outline">
              <Link
                href={
                  item.reading === "Failed" ? `/scholarships/${item.scholarship_id}` : item.href
                }
              >
                {item.reading === "Failed" ? "Add the requirements" : "Check my profile"}
              </Link>
            </Button>
          ) : item.status !== "Closed" && [null, "Interested", "Preparing"].includes(item.stage) ? (
            <CheckEligibility
              slug={item.slug}
              scholarshipId={item.scholarship_id}
              size="sm"
              variant="outline"
              text="Check eligibility"
            />
          ) : null}
        </>
      }
    >
      {item.provider && <p className="muted">{item.provider}</p>}
      {a?.status === "Completed" && (
        <p className="entry-facts">
          <span className={`tone-${toneOf(a.eligibility_status)}`}>{eligibilityText(a)}</span>
          {a.fit && shortFit(a.fit) && <span>{shortFit(a.fit)}</span>}
          {item.open_tasks > 0 && <span>{item.open_tasks} to do</span>}
        </p>
      )}
      {a?.status === "Failed" && <p className="tone-bad">The last check did not finish.</p>}
      {item.reading === "Failed" && (
        <p className="tone-bad">The official page could not be read.</p>
      )}
    </Entry>
  );
}

export function StageSelect({ item, label = false }: { item: Application; label?: boolean }) {
  const client = useQueryClient();
  const save = useMutation({
    mutationFn: (stage: Stage) => saveProgress(item, { stage }),
    onSettled: () => client.invalidateQueries({ queryKey: ["applications"] }),
  });
  return (
    <label className={label ? "field" : ""}>
      <span className={label ? "" : "sr-only"}>Stage{label ? "" : ` of ${item.name}`}</span>
      <select
        value={(save.isPending && save.variables) || item.stage || "Interested"}
        disabled={save.isPending}
        onChange={(e) => save.mutate(e.target.value as Stage)}
      >
        {STAGES.map((s) => (
          <option key={s}>{s}</option>
        ))}
      </select>
      {save.error && (
        <span className="field-error" role="alert">
          {save.error.message}
        </span>
      )}
    </label>
  );
}
