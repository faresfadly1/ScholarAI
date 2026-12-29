import { describe, expect, it } from "vitest";
import { toBlocks } from "../lib/prose";
import { parseEvents } from "../lib/api";
import { plain, shortFit } from "../lib/fit";
import {
  type Application,
  eligibilityText,
  groupApplications,
  upcoming,
} from "../lib/applications";

describe("event stream", () => {
  it("keeps an event that is cut between two chunks", () => {
    const first = parseEvents('event: status\ndata: {"stage":"searching"}\n\nevent: answer\nda');
    expect(first.events).toEqual([{ event: "status", data: { stage: "searching" } }]);
    const second = parseEvents(first.rest + 'ta: {"text":"مرحبا"}\n\n');
    expect(second.events).toEqual([{ event: "answer", data: { text: "مرحبا" } }]);
    expect(second.rest).toBe("");
  });
});

describe("answer text", () => {
  it("separates paragraphs and lists", () => {
    expect(toBlocks("**Deadline**\n- 1 May [1]\n- 2 June [2]\n\nNot stated.")).toEqual([
      { type: "p", lines: ["**Deadline**"] },
      { type: "ul", lines: ["1 May [1]", "2 June [2]"] },
      { type: "p", lines: ["Not stated."] },
    ]);
  });
});

const item = (over: Partial<Application>) =>
  ({ stage: null, status: "Open", days_left: 5, ...over }) as Application;
describe("everyday wording", () => {
  it("replaces symbols and system words", () => {
    expect(plain("TOEFL >= 90 or IELTS >= 6.5")).toBe("TOEFL 90 or higher or IELTS 6.5 or higher");
    expect(plain("GPA >= 3 / 4.0")).toBe("GPA 3 / 4.0 or higher");
    expect(plain("Provide evidence: 2 × Recommendation letter")).toBe(
      "Add proof: Recommendation letter (2)",
    );
  });
  it("shows a range, not one number, when little is decided", () => {
    const fit = { status: "provisional" as const, value: 86, range: { min: 22, max: 92 } };
    expect(shortFit({ ...fit, coverage: 20 })).toBe("Fit Score open, 22 to 92");
    expect(shortFit({ ...fit, coverage: 80 })).toBe("Fit Score 86, provisional");
  });
});

describe("applications", () => {
  it("groups by stage and separates what the student dropped", () => {
    const { groups, dropped } = groupApplications([
      item({}),
      item({ stage: "Submitted" }),
      item({ stage: "Not applying" }),
    ]);
    expect(groups.map((g) => [g.title, g.items.length])).toEqual([
      ["In progress", 1],
      ["Submitted", 1],
    ]);
    expect(dropped).toHaveLength(1);
  });
  it("shows only deadlines the student can still meet", () => {
    const list = [
      item({}),
      item({ status: "Closed", days_left: -3 }),
      item({ stage: "Submitted" }),
      item({ days_left: null }),
    ];
    expect(upcoming(list)).toHaveLength(1);
  });
  it("never words missing evidence as a failure", () => {
    expect(eligibilityText({ eligibility_status: "missing_evidence" })).toBe(
      "Your documents do not show everything yet",
    );
    expect(eligibilityText({ eligibility_status: "not_eligible", critical_gaps: 2 })).toContain(
      "2 mandatory",
    );
  });
});
