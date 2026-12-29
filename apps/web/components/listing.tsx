"use client";
import Link from "next/link";
import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { api, ApiError } from "@/lib/api";
import { formatDate } from "@/lib/utils";
import type { DiscoveryItem } from "@/types";
import type { CatalogScholarship } from "@/types/genai";
import { Button } from "./ui/button";

export const LEVELS: Record<string, string> = {
  bachelor: "Bachelor’s",
  master: "Master’s",
  doctoral: "PhD",
  research: "Research programme",
  "one-tier-master": "One-tier master’s",
  "non-degree": "Non-degree",
};
export const COUNTRY: Record<string, string> = { KR: "South Korea", HU: "Hungary" };
export const STATUS_TEXT: Record<string, string> = {
  Open: "Open now",
  Upcoming: "Not open yet",
  Closed: "Closed",
  Unknown: "Opening not confirmed",
};
export function short(values: string[], limit: number) {
  return values.length > limit
    ? `${values.slice(0, limit).join(", ")} and ${values.length - limit} more`
    : values.join(", ");
}
export const levels = (list: string[]) => list.map((l) => LEVELS[l] || l).join(", ");

export function KeyFacts({ item }: { item: DiscoveryItem }) {
  const facts = [
    { text: STATUS_TEXT[item.status], tone: item.status === "Open" ? "tone-good" : "" },
    { text: item.kind === "programme" ? "Study programme" : "" },
    { text: short(item.country_names, 3) },
    { text: levels(item.degree_levels) },
    { text: checkedOn(item) },
  ].filter((f) => f.text);
  return (
    <p className="entry-facts muted">
      {facts.map((f) => (
        <span key={f.text} className={f.tone}>
          {f.text}
        </span>
      ))}
    </p>
  );
}

/** What the official page confirms about money. A programme is never called a scholarship. */
export function fundingText(item: Pick<DiscoveryItem, "kind" | "funding_type">) {
  if (item.kind === "programme")
    return {
      full: "Offers full scholarships",
      partial: "Offers partial scholarships",
      unknown: "Funding not confirmed",
    }[item.funding_type];
  return { full: "Fully funded", partial: "Partly funded", unknown: "Funding not stated" }[
    item.funding_type
  ];
}
export function Funding({ item }: { item: DiscoveryItem }) {
  return (
    <p>
      <span className={item.funding_type === "unknown" ? "muted" : "funded"}>
        {fundingText(item)}
      </span>
      {item.funding_summary && <span className="muted">. {item.funding_summary}</span>}
    </p>
  );
}

export type Listing =
  { kind: "discovery"; item: DiscoveryItem } | { kind: "catalog"; item: CatalogScholarship };
/** A page address can name a search entry or one of the calls whose rules are fully recorded. */
export async function loadListing(slug: string): Promise<Listing> {
  try {
    return { kind: "discovery", item: await api<DiscoveryItem>(`/discovery/${slug}`) };
  } catch (e) {
    if (!(e instanceof ApiError) || e.status !== 404) throw e;
    return {
      kind: "catalog",
      item: await api<CatalogScholarship>(`/catalog/scholarships/${slug}`),
    };
  }
}

export function duration(item: DiscoveryItem) {
  if (!item.duration_months.length) return "";
  const months = `${item.duration_months.join(" or ")} months`;
  return item.kind === "programme"
    ? `${months}, ${item.duration_months.map((m) => m * 5).join(" or ")} ECTS`
    : months;
}
export const checkedOn = (item: DiscoveryItem) => `Checked ${formatDate(item.last_verified)}`;

export function SaveButton({ item, size }: { item: DiscoveryItem; size?: "sm" }) {
  const client = useQueryClient();
  const [saved, setSaved] = useState<boolean | null>(null);
  const on = saved ?? !!item.tracking;
  const toggle = useMutation({
    mutationFn: (next: boolean) =>
      next
        ? api(`/discovery/${item.slug}/track`, {
            method: "PUT",
            body: JSON.stringify({ status: "Interested" }),
          })
        : api(`/discovery/${item.slug}/track`, { method: "DELETE" }),
    onSuccess: (_, next) => {
      setSaved(next);
      for (const key of ["applications", "discovery", "listing"])
        client.invalidateQueries({ queryKey: [key] });
    },
  });
  const shown = toggle.isPending ? toggle.variables : on;
  // A stage beyond "Interested" means recorded progress; it is removed on the detail page only.
  const locked = on && saved === null && item.tracking !== "Interested";
  if (locked)
    return (
      <Button asChild size={size} variant="outline">
        <Link href="/applications">
          Saved<span className="sr-only">: {item.name}, open my applications</span>
        </Link>
      </Button>
    );
  return (
    <>
      <Button
        size={size}
        variant="outline"
        aria-pressed={shown}
        disabled={toggle.isPending}
        onClick={() => toggle.mutate(!on)}
      >
        {shown ? "Saved" : "Save"}
        <span className="sr-only"> {item.name}</span>
      </Button>
      {toggle.error && (
        <span className="field-error" role="alert">
          {toggle.error.message}
        </span>
      )}
    </>
  );
}
