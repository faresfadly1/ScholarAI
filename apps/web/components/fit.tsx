"use client";
import type { Result } from "@/types";
import { eligibilityText, toneOf } from "@/lib/applications";
import { eligibilityTone, fitOf, isEarly, rangeText } from "@/lib/fit";
import { label } from "@/lib/utils";

/** The answer first: eligibility in words, then the score with how certain it is. */
export function Verdict({ result }: { result: Result }) {
  const fit = fitOf(result);
  const tone = result.eligibility_status
    ? toneOf(result.eligibility_status)
    : eligibilityTone(result);
  const open = fit.applicable - fit.decided;
  return (
    <section className={`verdict ${tone}`} aria-label="Result">
      <div>
        <h2>{eligibilityText(result)}</h2>
        {fit.status === "insufficient" ? (
          <p>
            There is no Fit Score yet, because none of the scored requirements can be decided from
            your documents. Nothing is counted against you.
          </p>
        ) : fit.legacy ? (
          <p>{fit.message}</p>
        ) : (
          <p>
            The score is based on {fit.decided} of {fit.applicable} requirements (
            {Math.round(fit.coverage)}%).
            {open > 0 &&
              ` The other ${open} ${open === 1 ? "is" : "are"} still open and ${open === 1 ? "does" : "do"} not lower it.`}
          </p>
        )}
        <p className="hint">
          Fit is how well your documents match the requirements, not your chance of being chosen.
        </p>
      </div>
      <Score
        value={fit.value}
        range={fit.status === "provisional" ? fit.range : null}
        early={isEarly(fit)}
      />
    </section>
  );
}
export function Score({
  value,
  range,
  early = false,
  text = "Fit Score",
}: {
  value: number | null;
  range?: { min: number; max: number } | null;
  /** Too little is decided for one number to mean something. */
  early?: boolean;
  text?: string;
}) {
  if (early && range)
    return (
      <div className="score">
        <small>{text}, too early for one number</small>
        <strong className="score-range">{rangeText(range)}</strong>
        <small>Add the missing documents to narrow it</small>
      </div>
    );
  return (
    <div className="score">
      <small>{text}</small>
      {value === null ? (
        <span>Not available</span>
      ) : (
        <span>
          <strong>{Math.round(value)}</strong> of 100
        </span>
      )}
      {range && <small>Provisional, between {rangeText(range).replace(" to ", " and ")}</small>}
    </div>
  );
}

/** The maths, written out with the actual numbers of this result. */
export function FitMaths({ result }: { result: Result }) {
  const fit = fitOf(result);
  const scored = Object.entries(result.categories).filter(([, c]) => c.score !== null);
  const totalWeight = scored.reduce((sum, [, c]) => sum + c.weight, 0);
  if (fit.legacy) return <p>{fit.message}</p>;
  return (
    <>
      <p>
        Only requirements that are met or not met are scored. Missing or unclear evidence is left
        out and shown as open. Age, nationality and declarations decide eligibility, not the score.
      </p>
      <div className="table-scroll" tabIndex={0} role="region" aria-label="Score by category">
        <table>
          <thead>
            <tr>
              <th scope="col">Category</th>
              <th scope="col">Met</th>
              <th scope="col">Not met</th>
              <th scope="col">Open</th>
              <th scope="col">Score</th>
              <th scope="col">Weight</th>
            </tr>
          </thead>
          <tbody>
            {Object.entries(result.categories).map(([key, c]) => (
              <tr key={key}>
                <th scope="row">{label(key)}</th>
                <td>{c.met ?? "–"}</td>
                <td>{c.not_met ?? "–"}</td>
                <td>{c.open ?? "–"}</td>
                <td>{c.score === null ? "Not scored" : Math.round(c.score)}</td>
                <td>{c.weight}%</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {fit.value !== null && (
        <p>
          Fit Score = (
          {scored
            .map(([, c]) => `${Math.round((c.raw_score ?? c.score ?? 0) * 10) / 10} × ${c.weight}`)
            .join(" + ")}
          ) ÷ {totalWeight} = <strong>{Math.round(fit.value * 10) / 10}</strong>
        </p>
      )}
      {fit.range && fit.status === "provisional" && (
        <p>
          The range counts every open requirement as not met ({Math.round(fit.range.min * 10) / 10})
          or as met ({Math.round(fit.range.max * 10) / 10}).
        </p>
      )}
    </>
  );
}
