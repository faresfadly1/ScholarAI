/** Pure helpers for the scholarship search state, which is kept in the page address. */
import type { DiscoveryFacet } from "@/types";

export const LIST_FILTERS = [
  "kind",
  "status",
  "level",
  "funding",
  "country",
  "field",
  "university",
  "duration",
  "year",
  "source",
] as const;
export type FacetName = (typeof LIST_FILTERS)[number];
const DATES = { deadline_from: "Deadline from", deadline_to: "Deadline until" } as const;
const SINGLE = ["q", "sort", "page", "deadline_from", "deadline_to"];

const copy = (params: URLSearchParams) => new URLSearchParams(params.toString());

export function setPage(params: URLSearchParams, page: number) {
  const next = copy(params);
  if (page > 1) next.set("page", String(page));
  else next.delete("page");
  return next;
}

/** Add or remove one value of a filter; a changed filter always goes back to the first page. */
export function toggleValue(params: URLSearchParams, name: string, value: string) {
  const next = setPage(params, 1);
  const values = next.getAll(name);
  next.delete(name);
  for (const v of values.includes(value) ? values.filter((v) => v !== value) : [...values, value])
    next.append(name, v);
  return next;
}

/** Remove every filter but keep the keywords and the sort order. */
export function clearFilters(params: URLSearchParams) {
  const next = setPage(params, 1);
  for (const name of [...LIST_FILTERS, ...Object.keys(DATES)]) next.delete(name);
  return next;
}

/** Only known parameters reach the API, so a mistyped or outdated link still works. */
export function toApiQuery(params: URLSearchParams) {
  const query = new URLSearchParams();
  for (const name of SINGLE) {
    const value = params.get(name);
    if (value) query.set(name, value);
  }
  for (const name of LIST_FILTERS) for (const v of params.getAll(name)) query.append(name, v);
  return query.toString();
}

export function activeFilters(
  params: URLSearchParams,
  facets?: Partial<Record<FacetName, DiscoveryFacet[]>>,
) {
  const chips: { name: string; value: string; label: string; without: URLSearchParams }[] = [];
  for (const name of LIST_FILTERS)
    for (const value of params.getAll(name))
      chips.push({
        name,
        value,
        label: facets?.[name]?.find((f) => f.value === value)?.label || value,
        without: toggleValue(params, name, value),
      });
  for (const [name, label] of Object.entries(DATES)) {
    const value = params.get(name);
    if (!value) continue;
    const without = setPage(params, 1);
    without.delete(name);
    chips.push({ name, value, label: `${label} ${value}`, without });
  }
  return chips;
}
