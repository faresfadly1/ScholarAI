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
