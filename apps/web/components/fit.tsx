"use client";
import { AlertTriangle, ShieldCheck, ShieldAlert, ShieldQuestion } from "lucide-react";
import type { Result } from "@/types";
import { label } from "@/lib/utils";
import {
  ELIGIBILITY_LABELS,
  eligibilityTone,
  fitOf,
  fitStatusLabel,
  STATUS_LABELS,
} from "@/lib/fit";
import { ScoreRing } from "./dashboard";

/** Mandatory eligibility, kept apart from the Fit Score. */
export function EligibilityBanner({ result }: { result: Result }) {
  const tone = eligibilityTone(result);
  const Icon = tone === "good" ? ShieldCheck : tone === "bad" ? ShieldAlert : ShieldQuestion;
  const text =
    (result.eligibility_status && ELIGIBILITY_LABELS[result.eligibility_status]) ||
    result.eligibility;
  return (
    <div
      className={`eligibility-banner ${tone === "good" ? "eligible" : tone === "bad" ? "not-eligible" : ""}`}
    >
      <Icon size={23} aria-hidden="true" />
      <div>
        <span className="eyebrow">MANDATORY ELIGIBILITY</span>
        <strong>{text}</strong>
        <p>
          Decided only from mandatory requirements and your evidence. It is shown separately from
          the Fit Score and is never changed by an AI model.
        </p>
      </div>
    </div>
  );
}

/** Fit Score with its status, possible range and evidence coverage. */
export function FitSummary({ result }: { result: Result }) {
  const fit = fitOf(result);
  const provisional = fit.status === "provisional";
  return (
    <div className={`panel overall-fit fit-${fit.legacy ? "legacy" : fit.status}`}>
      <ScoreRing score={fit.value} size={98} provisional={provisional} />
      <div className="fit-summary-text">
        <span className="eyebrow">
          FIT SCORE · <span className="fit-status">{fitStatusLabel(fit).toUpperCase()}</span>
        </span>
        {fit.status === "insufficient" ? (
          <>
            <h2>Not enough information to score</h2>
            <p>
              None of the qualification requirements can be decided from your evidence yet. Nothing
              is counted as failed; add evidence or the official requirements to get a score.
            </p>
          </>
        ) : (
          <>
            <h2>
              {Math.round(fit.value ?? 0)}
              <small> / 100</small>
              {fit.range && provisional && (
                <span className="fit-range">
                  {" "}
                  · possible range {Math.round(fit.range.min)}–{Math.round(fit.range.max)}
                </span>
              )}
            </h2>
            <p>
              {fit.legacy
                ? fit.message
                : `Evidence coverage ${fit.coverage}% — ${fit.decided} of ${fit.applicable} qualification requirements could be decided.`}
            </p>
          </>
        )}
        {provisional && (
          <p className="fit-warning" role="note">
            <AlertTriangle size={14} aria-hidden="true" /> Provisional:{" "}
            {fit.applicable - fit.decided} requirement
            {fit.applicable - fit.decided === 1 ? "" : "s"} still need evidence or review. The final
            score can be anywhere in the range shown.
          </p>
        )}
      </div>
    </div>
  );
}

/** Lists what is still open, so the user knows what would change the score. */
export function OpenRequirements({ result }: { result: Result }) {
  const fit = fitOf(result);
  if (fit.legacy || !fit.open_requirements.length) return null;
  return (
    <section className="panel open-requirements">
      <div className="panel-heading">
        <div>
          <h2>Missing information</h2>
          <p>Not counted in the score — neither as met nor as failed.</p>
        </div>
        <span className="count-pill">{fit.open_requirements.length}</span>
      </div>
      <ul>
        {fit.open_requirements.map((o, i) => (
          <li key={i}>
            <span className="open-title">{o.title}</span>
            <span className="muted">
              {STATUS_LABELS[o.status as keyof typeof STATUS_LABELS] || label(o.status)}
              {o.category ? ` · ${label(o.category)}` : ""}
            </span>
          </li>
        ))}
      </ul>
    </section>
  );
}

/** The maths, written out with the actual numbers of this analysis. */
export function FitMaths({ result }: { result: Result }) {
  const fit = fitOf(result);
  const scored = Object.entries(result.categories).filter(([, c]) => c.score !== null);
  const totalWeight = scored.reduce((sum, [, c]) => sum + c.weight, 0);
  return (
    <div className="fit-maths">
      <p>{result.score_method}</p>
      {!fit.legacy && (
        <>
          <p>
            Only requirements decided as <strong>Met</strong> or <strong>Not met</strong> (and
            required-document readiness) are scored. Missing evidence, unknown and manual-review
            items are excluded and lower the evidence coverage instead. Eligibility gates such as
            age, nationality and declarations decide eligibility, not fit.
          </p>
          <div className="table-scroll" tabIndex={0} aria-label="Category calculation">
            <table className="maths-table">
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
                    <td>{c.met ?? "—"}</td>
                    <td>{c.not_met ?? "—"}</td>
                    <td>{c.open ?? "—"}</td>
                    <td>{c.score === null ? "not scored" : Math.round(c.score)}</td>
                    <td>{c.weight}%</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {fit.value !== null && (
            <p className="maths-formula">
              Fit Score = (
              {scored
                .map(
                  ([, c]) => `${Math.round((c.raw_score ?? c.score ?? 0) * 10) / 10} × ${c.weight}`,
                )
                .join(" + ")}
              ) ÷ {totalWeight} = <strong>{Math.round(fit.value * 10) / 10}</strong>
            </p>
          )}
          {fit.range && fit.status === "provisional" && (
            <p>
              Range: the same formula with every open requirement counted as not met (
              {Math.round(fit.range.min * 10) / 10}) or as met (
              {Math.round(fit.range.max * 10) / 10}).
            </p>
          )}
        </>
      )}
      {fit.legacy && <p>{fit.message}</p>}
    </div>
  );
}
