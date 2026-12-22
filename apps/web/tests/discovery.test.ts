import { describe, expect, it } from "vitest";
import { activeFilters, clearFilters, setPage, toApiQuery, toggleValue } from "../lib/discovery";

const p = (s: string) => new URLSearchParams(s);

describe("scholarship search address", () => {
  it("adds and removes one value and returns to the first page", () => {
    const added = toggleValue(p("country=DE&page=3"), "country", "FR");
    expect(added.toString()).toBe("country=DE&country=FR");
    expect(toggleValue(added, "country", "DE").toString()).toBe("country=FR");
    expect(toggleValue(p("country=DE"), "country", "DE").toString()).toBe("");
  });
  it("does not change the address object it was given", () => {
    const before = p("country=DE");
    toggleValue(before, "country", "FR");
    expect(before.toString()).toBe("country=DE");
  });
  it("clears filters and dates but keeps keywords and sorting", () => {
    const cleared = clearFilters(
      p("q=data&sort=deadline&country=DE&status=Open&deadline_from=2027-01-01&page=2"),
    );
    expect(cleared.toString()).toBe("q=data&sort=deadline");
  });
  it("sends only known parameters to the API", () => {
    expect(toApiQuery(p("q=ai&tab=find&country=DE&evil=1&page=2"))).toBe("q=ai&page=2&country=DE");
  });
  it("describes active filters with their labels", () => {
    const chips = activeFilters(p("country=DE&deadline_to=2027-03-01&page=4"), {
      country: [{ value: "DE", label: "Germany", count: 3 }],
    });
    expect(chips.map((c) => c.label)).toEqual(["Germany", "Deadline until 2027-03-01"]);
    expect(chips[0].without.toString()).toBe("deadline_to=2027-03-01");
    expect(chips[1].without.toString()).toBe("country=DE");
  });
  it("leaves the first page out of the address", () => {
    expect(setPage(p("page=5"), 1).toString()).toBe("");
    expect(setPage(p(""), 2).toString()).toBe("page=2");
  });
});
