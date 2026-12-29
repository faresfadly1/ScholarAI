"use client";
import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { type Application, fetchApplications, saveProgress } from "@/lib/applications";
import { StageSelect } from "./applications";
import { Button } from "./ui/button";

const DEFAULT_CHECKLIST = [
  "Read the official call",
  "Transcript",
  "Language certificate",
  "Recommendation letters",
  "Personal statement or study plan",
  "Passport copy",
  "Submit application",
];

/** Stage, checklist and notes of a saved scholarship, on its own page. */
export function Progress({ slug }: { slug: string }) {
  const q = useQuery({ queryKey: ["applications"], queryFn: fetchApplications });
  const item = q.data?.items.find((i) => i.slug === slug && i.stage);
  if (!item) return null;
  return <ProgressForm key={item.key} item={item} />;
}

function ProgressForm({ item }: { item: Application }) {
  const client = useQueryClient();
  const [notes, setNotes] = useState(item.notes);
  const checklist = Object.keys(item.checklist).length
    ? item.checklist
    : Object.fromEntries(DEFAULT_CHECKLIST.map((k) => [k, false]));
  const refresh = () => {
    client.invalidateQueries({ queryKey: ["applications"] });
    client.invalidateQueries({ queryKey: ["listing"] });
    client.invalidateQueries({ queryKey: ["discovery"] });
  };
  const save = useMutation({
    mutationFn: (change: { notes?: string; checklist?: Record<string, boolean> }) =>
      saveProgress(item, change),
    onSettled: refresh,
  });
  const remove = useMutation({
    mutationFn: () =>
      api(item.kind === "catalog" ? `/tracker/${item.slug}` : `/discovery/${item.slug}/track`, {
        method: "DELETE",
      }),
    onSuccess: refresh,
  });
  const shown = (save.isPending && save.variables.checklist) || checklist;
  const kept = Object.values(shown).some(Boolean) || !!item.notes;
  return (
    <section className="section" aria-labelledby="progress">
      <h2 id="progress">Your application</h2>
      <div className="form">
        <StageSelect item={item} label />
        <fieldset className="check-list" style={{ gap: 0 }}>
          <legend style={{ fontSize: "1rem", marginBottom: 4 }}>Checklist</legend>
          {Object.entries(shown).map(([name, value]) => (
            <label key={name} className="check">
              <input
                type="checkbox"
                checked={value}
                disabled={save.isPending}
                onChange={(e) =>
                  save.mutate({ checklist: { ...checklist, [name]: e.target.checked } })
                }
              />
              {name}
            </label>
          ))}
        </fieldset>
        <label>
          Notes
          <textarea
            rows={3}
            maxLength={4000}
            value={notes}
            onChange={(e) => setNotes(e.target.value)}
          />
        </label>
        <div className="actions">
          <Button
            variant="outline"
            disabled={save.isPending || notes === item.notes}
            onClick={() => save.mutate({ notes })}
          >
            Save notes
          </Button>
          <Button
            variant="ghost"
            disabled={remove.isPending}
            onClick={() => {
              if (!kept || window.confirm("Remove it with its checklist and notes?"))
                remove.mutate();
            }}
          >
            Remove from my applications
          </Button>
        </div>
        {(save.error || remove.error) && (
          <p className="error-message" role="alert">
            {(save.error || remove.error)?.message}
          </p>
        )}
      </div>
    </section>
  );
}
