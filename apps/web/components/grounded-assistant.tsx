"use client";
import { useEffect, useRef, useState } from "react";
import { useSearchParams } from "next/navigation";
import { useMutation } from "@tanstack/react-query";
import {
  AlertTriangle,
  BookOpenCheck,
  Database,
  FileText,
  Globe2,
  LoaderCircle,
  Send,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import {
  apiWithOnDeviceGeneration,
  OnDeviceConsentRequired,
  OnDeviceUnsupported,
} from "@/lib/browser-llm";
import type { AskResult, Evidence } from "@/types/genai";
import { Button } from "./ui/button";
import { PageHeader } from "./ui/common";
import { OnDeviceGate, OnDeviceStatus } from "./on-device";

const SUGGESTIONS = [
  "What is the minimum GPA for the GKS graduate programme?",
  "How much is the monthly stipend for Stipendium Hungaricum master's students?",
  "Am I eligible for GKS 2026 as a master's applicant?",
  "What changed in the GKS allowance between 2025 and 2026?",
  "What is the deadline for the Stipendium Hungaricum Dissertation Scholarship?",
  "Will I get the Chevening scholarship?",
];

const ICONS = { document: FileText, database: Database, external_api: Globe2 };

export function EvidenceList({ evidence, cited }: { evidence: Evidence[]; cited?: string[] }) {
  return (
    <ol className="evidence-list">
      {evidence.map((e) => {
        const Icon = ICONS[e.type] || FileText;
        const isCited = cited?.includes(e.id);
        return (
          <li key={e.id} id={`evidence-${e.id}`} className={isCited ? "cited" : ""}>
            <div className="evidence-head">
              <span className="evidence-id">{e.id}</span>
              <Icon size={14} />
              <strong>{e.label}</strong>
              {e.is_current === false && (
                <span className="badge badge-amber">superseded version</span>
              )}
              {isCited && <span className="badge badge-green">cited</span>}
            </div>
            <details>
              <summary>Show passage</summary>
              <blockquote>{e.text}</blockquote>
              {e.url && (
                <a href={e.url} target="_blank" rel="noreferrer" className="green-text">
                  Open official source
                </a>
              )}
            </details>
          </li>
        );
      })}
    </ol>
  );
}

function Cite({ id }: { id: string }) {
  return (
    <a className="cite" href={`#evidence-${id}`}>
      {id}
    </a>
  );
}

export function CheckBadges({ checks }: { checks: AskResult["checks"] }) {
  if (!checks) return null;
  return (
    <div className="check-badges">
      <span className={`badge ${checks.json_valid ? "badge-green" : "badge-amber"}`}>
        {checks.json_valid ? "Structured output valid" : "Free-text output"}
      </span>
      <span className={`badge ${checks.invalid_citations.length ? "badge-red" : "badge-green"}`}>
        {checks.invalid_citations.length
          ? `Invalid citations: ${checks.invalid_citations.join(", ")}`
          : `${checks.citations.length} valid citations`}
      </span>
      <span className={`badge ${checks.unsupported_numbers.length ? "badge-red" : "badge-green"}`}>
        {checks.unsupported_numbers.length
          ? `Numbers to verify: ${checks.unsupported_numbers.join(", ")}`
          : "No unmatched numbers detected"}
      </span>
      {checks.verdict_conflict && (
        <span className="badge badge-red" role="alert">
          The generated text contradicts the rule-based check — rely on the rule-based check
        </span>
      )}
      {checks.abstained && (
        <span className="badge badge-amber">Abstained — insufficient evidence</span>
      )}
    </div>
  );
}

export function AnswerView({ r }: { r: AskResult }) {
  const s = r.structured;
  const verdictLabels = {
    not_eligible: "A mandatory requirement was not met",
    needs_information: "More information is needed",
    meets_checked_requirements: "The checked requirements are met",
  };
  return (
    <div className="answer-card">
      {r.evidence.map(({ eligibility, id }) =>
        eligibility ? (
          <section className="answer-block" key={id}>
            <strong>Rule-based check · {eligibility.scholarship}</strong>
            <p>
              {verdictLabels[eligibility.overall]} <Cite id={id} />
            </p>
            <p className="field-hint">{eligibility.disclaimer}</p>
          </section>
        ) : null,
      )}
      {r.error ? (
        <div className="state" role="alert">
          <AlertTriangle size={26} />
          <h3>The local language model is offline</h3>
          <p>
            Retrieval worked ({r.evidence.length} evidence items are listed under Evidence), but no
            answer could be generated. Start the model server with <code>ml/serve.sh</code>.
          </p>
        </div>
      ) : (
        <>
          <p className="answer-text">{s?.answer || r.answer}</p>
          {s?.key_facts?.length ? (
            <ul className="key-facts">
              {s.key_facts.map((f, i) => (
                <li key={i}>
                  {f.fact} <Cite id={f.source} />
                </li>
              ))}
            </ul>
          ) : null}
          {s?.conflicts?.length ? (
            <div className="answer-block warn">
              <strong>
                <AlertTriangle size={14} /> Conflicts between sources
              </strong>
              <ul>
                {s.conflicts.map((c, i) => (
                  <li key={i}>{c}</li>
                ))}
              </ul>
            </div>
          ) : null}
          {s?.missing_information?.length ? (
            <div className="answer-block">
              <strong>Missing information</strong>
              <ul>
                {s.missing_information.map((c, i) => (
                  <li key={i}>{c}</li>
                ))}
              </ul>
            </div>
          ) : null}
          {s?.next_steps?.length ? (
            <div className="answer-block">
              <strong>Next steps</strong>
              <ul>
                {s.next_steps.map((c, i) => (
                  <li key={i}>{c}</li>
                ))}
              </ul>
            </div>
          ) : null}
          <CheckBadges checks={r.checks} />
        </>
      )}
      <p className="field-hint">
        {r.model
          ? `${r.model.variant === "finetuned" ? "Fine-tuned (QLoRA)" : "Base"} ${r.model.model} · `
          : ""}
        {r.model?.runtime?.generated_on === "client"
          ? `generated on your device (WebGPU${
              r.model.runtime.decode_tokens_per_s
                ? `, ${Math.round(r.model.runtime.decode_tokens_per_s)} tokens/s`
                : ""
            }) · verified by the server · `
          : ""}
        {r.prompt_version ? `prompt ${r.prompt_version} · ` : ""}
        {r.latency_ms} ms total
        {r.gate === "crag_abstain" ? " · corrective-RAG gate abstained" : ""}
      </p>
    </div>
  );
}

export function GroundedAssistant() {
  const params = useSearchParams();
  const [question, setQuestion] = useState(params.get("q") || "");
  const [variant, setVariant] = useState<"finetuned" | "base">("base");
  const [useProfile, setUseProfile] = useState(false);
  const [history, setHistory] = useState<AskResult[]>([]);
  const asked = useRef(false);
  const ask = useMutation({
    mutationFn: (q: string) =>
      apiWithOnDeviceGeneration<AskResult>("/assistant/ask", {
        question: q,
        use_profile: useProfile,
        model_variant: variant,
      }),
    onSuccess: (r) => {
      setHistory((h) => [r, ...h]);
      setQuestion("");
    },
  });
  useEffect(() => {
    const initial = params.get("q");
    if (initial && !asked.current) {
      asked.current = true;
      ask.mutate(initial);
    }
  }, [params, ask]);
  const latest = history[0];
  return (
    <>
      <PageHeader
        eyebrow="GROUNDED · CITED · LOCAL MODEL"
        title="Scholarship assistant"
        description="Ask about official scholarship documents, the verified catalog and public data. Check the cited evidence before acting on an answer."
      />
      <div className="dashboard-columns">
        <div className="dashboard-primary">
          <section className="panel assistant-panel">
            <form
              className="chat-input"
              onSubmit={(e) => {
                e.preventDefault();
                if (question.trim().length >= 3) ask.mutate(question.trim());
              }}
            >
              <input
                aria-label="Ask about scholarships"
                value={question}
                onChange={(e) => setQuestion(e.target.value)}
                maxLength={600}
                placeholder="Ask about eligibility, deadlines, stipends, documents…"
              />
              <Button
                type="submit"
                size="icon"
                aria-label="Ask"
                disabled={ask.isPending || question.trim().length < 3}
              >
                {ask.isPending ? <LoaderCircle size={18} className="spin" /> : <Send size={18} />}
              </Button>
            </form>
            <div className="assistant-options">
              <label className="check-row">
                Model
                <select
                  value={variant}
                  onChange={(e) => setVariant(e.target.value as "finetuned" | "base")}
                >
                  <option value="base">Base model (default)</option>
                  <option value="finetuned">Fine-tuned (QLoRA)</option>
                </select>
              </label>
              <label className="check-row">
                <input
                  type="checkbox"
                  checked={useProfile}
                  onChange={(e) => setUseProfile(e.target.checked)}
                />
                Use my profile for eligibility
              </label>
            </div>
            {useProfile && (
              <p className="field-hint consent-note">
                <ShieldCheck size={13} /> Only GPA, degree, date of birth, nationality, graduation
                date and test score are used. They are processed by ScholarAI&apos;s own server and
                model (which runs in your browser on the public site) and never sent to an external
                AI provider. Eligibility verdicts come from deterministic rules, not the model.
              </p>
            )}
            {!history.length && !ask.isPending && (
              <div className="question-suggestions">
                {SUGGESTIONS.map((s) => (
                  <button key={s} onClick={() => ask.mutate(s)}>
                    {s}
                  </button>
                ))}
              </div>
            )}
            {ask.isPending && (
              <p className="muted pending-line">
                <LoaderCircle size={15} className="spin" /> Rewriting query, searching documents,
                reranking evidence and generating a cited answer…
              </p>
            )}
            <OnDeviceStatus />
            {ask.error instanceof OnDeviceConsentRequired ||
            ask.error instanceof OnDeviceUnsupported ? (
              <OnDeviceGate
                error={ask.error}
                onEnable={() => ask.variables && ask.mutate(ask.variables)}
              />
            ) : (
              ask.error && <p className="error-message">{ask.error.message}</p>
            )}
            {history.map((r) => (
              <div className="chat-pair" key={r.trace_id || r.question + r.latency_ms}>
                <div className="chat-user">{r.question}</div>
                <div className="chat-answer">
                  <Sparkles size={18} />
                  <AnswerView r={r} />
                </div>
              </div>
            ))}
          </section>
        </div>
        <div className="dashboard-secondary">
          <section className="panel padded">
            <h2>
              <BookOpenCheck size={18} /> Evidence
            </h2>
            {latest ? (
              <>
                <p className="field-hint">
                  S = official document passage · D = ScholarAI database record · A = external API
                  record
                </p>
                <EvidenceList evidence={latest.evidence} cited={latest.checks?.citations} />
                {latest.rewrite && latest.rewrite.rewritten !== latest.question && (
                  <p className="field-hint">
                    Search query rewritten to: “{latest.rewrite.rewritten}”
                  </p>
                )}
              </>
            ) : (
              <p className="muted">The passages used for the latest answer will appear here.</p>
            )}
          </section>
          <p className="disclaimer">
            <Sparkles size={14} /> Confirm requirements on the official programme website.
            Eligibility checks do not predict admission.
          </p>
        </div>
      </div>
    </>
  );
}
