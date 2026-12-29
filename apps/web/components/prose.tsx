"use client";
import { Fragment } from "react";
import { toBlocks } from "@/lib/prose";

function Inline({ text, onCite }: { text: string; onCite?: (n: number) => void }) {
  return text.split(/(\*\*[^*]+\*\*|\[\d+\])/g).map((part, i) => {
    const cite = /^\[(\d+)\]$/.exec(part);
    if (cite)
      return onCite ? (
        <button
          key={i}
          type="button"
          className="cite"
          aria-label={`Source ${cite[1]}`}
          onClick={() => onCite(Number(cite[1]))}
        >
          {cite[1]}
        </button>
      ) : (
        <span key={i} className="cite">
          {cite[1]}
        </span>
      );
    if (part.startsWith("**") && part.endsWith("**") && part.length > 4)
      return <strong key={i}>{part.slice(2, -2)}</strong>;
    return <Fragment key={i}>{part}</Fragment>;
  });
}

export function Prose({
  text,
  lang,
  onCite,
}: {
  text: string;
  lang?: string;
  onCite?: (n: number) => void;
}) {
  return (
    <div className="prose" lang={lang} dir={lang === "ar" ? "rtl" : "ltr"}>
      {toBlocks(text).map((b, i) =>
        b.type === "ul" ? (
          <ul key={i}>
            {b.lines.map((l, j) => (
              // An English quote inside an Arabic answer keeps its own direction.
              <li key={j} dir={lang === "ar" && /^[“"]?[A-Za-z]/.test(l) ? "ltr" : undefined}>
                <Inline text={l} onCite={onCite} />
              </li>
            ))}
          </ul>
        ) : (
          <p key={i}>
            <Inline text={b.lines[0]} onCite={onCite} />
          </p>
        ),
      )}
    </div>
  );
}
