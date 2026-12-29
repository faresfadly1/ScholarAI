/** The assistant's light text format: blank lines, "- " bullets, **bold** and [1] references. */
export type Block = { type: "p" | "ul"; lines: string[] };
export function toBlocks(text: string): Block[] {
  const blocks: Block[] = [];
  for (const chunk of text.trim().split(/\n{2,}/)) {
    for (const line of chunk.split("\n")) {
      const bullet = /^\s*[-•]\s+/.exec(line);
      const type = bullet ? "ul" : "p";
      const last = blocks[blocks.length - 1];
      const value = bullet ? line.slice(bullet[0].length) : line.trim();
      if (!value) continue;
      if (type === "ul" && last?.type === "ul") last.lines.push(value);
      else blocks.push({ type, lines: [value] });
    }
  }
  return blocks;
}

/** The plain text of an answer with its sources, for pasting elsewhere. */
export function copyText(answer: {
  text: string;
  sources: { n: number; title: string; url: string | null }[];
}): string {
  const text = answer.text.replace(/\*\*/g, "");
  if (!answer.sources.length) return text;
  const list = answer.sources.map((s) => `[${s.n}] ${s.title}${s.url ? `: ${s.url}` : ""}`);
  return `${text}\n\n${list.join("\n")}`;
}
