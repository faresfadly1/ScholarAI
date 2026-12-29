import { describe, expect, it } from "vitest";
import { parseEvents } from "../lib/api";
import { fetchedMegabytes, repetitionStart } from "../lib/browser-llm";
import { copyText, toBlocks } from "../lib/prose";

describe("assistant stream", () => {
  it("keeps an unfinished event for the next chunk", () => {
    const first = parseEvents('event: status\ndata: {"stage":"searching"}\n\nevent: answer\nda');
    expect(first.events).toEqual([{ event: "status", data: { stage: "searching" } }]);
    const second = parseEvents(first.rest + 'ta: {"text":"a\\n\\nb"}\n\n');
    expect(second.events[0].data.text).toBe("a\n\nb");
    expect(second.rest).toBe("");
  });
});

describe("answer text", () => {
  it("separates paragraphs and lists", () => {
    expect(toBlocks("Intro\n- one\n- two\n\nEnd")).toEqual([
      { type: "p", lines: ["Intro"] },
      { type: "ul", lines: ["one", "two"] },
      { type: "p", lines: ["End"] },
    ]);
  });
  it("copies plain text with its sources", () => {
    const text = copyText({
      text: "**KTH** is open [1].",
      sources: [{ n: 1, title: "KTH", url: "https://kth.se" }],
    });
    expect(text).toBe("KTH is open [1].\n\n[1] KTH: https://kth.se");
  });
});

describe("on-device writing", () => {
  it("finds a repeated sentence", () => {
    const once = "The monthly stipend is 140,000 HUF for two years [1]. ";
    expect(repetitionStart(once + "Housing is not included in the amount. ")).toBe(-1);
    expect(repetitionStart(once + once)).toBe(once.length - 1);
  });
  it("finds a loop without full stops", () => {
    const loop = "and the scholarship covers the tuition fee in full ";
    expect(repetitionStart(loop.repeat(2))).toBe(-1);
    expect(repetitionStart(loop.repeat(4))).toBeGreaterThan(0);
  });
  it("does not stop at short repeated items", () => {
    expect(repetitionStart("Tuition: covered.\nFlight: covered.\nTuition: covered.\n")).toBe(-1);
  });
  it("reads the downloaded size only while files are fetched", () => {
    expect(fetchedMegabytes("Fetching param cache[3/30]: 100MB fetched. 12% completed")).toBe(105);
    expect(fetchedMegabytes("Loading model from cache[3/30]: 100MB loaded.")).toBeUndefined();
  });
});
