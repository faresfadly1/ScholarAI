"use client";
import { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import {
  Activity,
  BrainCircuit,
  FileStack,
  FlaskConical,
  LoaderCircle,
  MessageSquareCode,
  SearchCode,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api } from "@/lib/api";
import {
  apiWithOnDeviceGeneration,
  OnDeviceConsentRequired,
  OnDeviceUnsupported,
} from "@/lib/browser-llm";
import { OnDeviceGate, OnDeviceStatus } from "./on-device";
import type { AskResult, Evidence, RetrievedItem, StructuredAnswer } from "@/types/genai";
import Link from "next/link";
import { Button } from "./ui/button";
import { ErrorState, Loading, PageHeader } from "./ui/common";
import { CheckBadges, EvidenceList } from "./grounded-assistant";

const TABS = [
  { id: "documents", label: "Document processing", icon: FileStack },
  { id: "rag", label: "RAG pipeline inspector", icon: SearchCode },
  { id: "finetune", label: "Fine-tuning lab", icon: BrainCircuit },
  { id: "prompts", label: "Prompt engineering", icon: MessageSquareCode },
  { id: "eval", label: "Evaluation", icon: FlaskConical },
  { id: "health", label: "System health", icon: Activity },
] as const;
type Tab = (typeof TABS)[number]["id"];
const SERIES = ["#227557", "#5c7580", "#a77523", "#7b6c8b", "#b3564a", "#6b7759"];

export function LabPage() {
  const [tab, setTab] = useState<Tab>("documents");
  return (
    <>
      <PageHeader
        title="AI lab"
        description="For evaluators: how ScholarAI's documents, retrieval, prompts and fine-tuned models work, and how they scored. Students do not need this page."
      >
        <Button asChild variant="outline">
          <Link href="/lab/assistant">Original lab assistant</Link>
        </Button>
      </PageHeader>
      <div className="list-toolbar">
        <div className="tabs lab-tabs" role="tablist">
          {TABS.map((t) => (
            <button
              key={t.id}
              role="tab"
              aria-selected={tab === t.id}
              className={tab === t.id ? "active" : ""}
              onClick={() => setTab(t.id)}
            >
              <t.icon size={15} /> {t.label}
            </button>
          ))}
        </div>
      </div>
      {tab === "documents" && <DocumentsTab />}
      {tab === "rag" && <RagTab />}
      {tab === "finetune" && <FinetuneTab />}
      {tab === "prompts" && <CompareTab kind="prompt" />}
      {tab === "eval" && <EvalTab />}
      {tab === "health" && <HealthTab />}
    </>
  );
}

// ------------------------------------------------------------------ documents
type DocRow = {
  id: string;
  source_key: string;
  title: string;
  institution: string;
  format: string;
  pages: number;
  meaningful_pages: number;
  version: string;
  is_current: boolean;
  source_url: string;
  sha256: string;
  retrieved_at: string | null;
  indexes: { strategy: string; model: string; chunks: number; avg_tokens: number }[];
};
type ChunkRow = {
  id: string;
  index: number;
  pages: [number, number];
  section: string;
  tokens: number;
  header: string;
  text: string;
};

function DocumentsTab() {
  const q = useQuery({
    queryKey: ["lab-docs"],
    queryFn: () =>
      api<{
        items: DocRow[];
        totals: {
          documents: number;
          pages: number;
          meaningful_pages: number;
          meaningful_pdf_pages: number;
          chunks: number;
        };
      }>("/lab/documents"),
  });
  const [doc, setDoc] = useState<string>("");
  const [strategy, setStrategy] = useState("section");
  const [page, setPage] = useState<number | "">("");
  const chunks = useQuery({
    queryKey: ["lab-chunks", doc, strategy, page],
    queryFn: () =>
      api<{ pages: { page: number; text: string }[]; chunks: ChunkRow[] }>(
        `/lab/documents/${doc}/chunks?strategy=${strategy}${page ? `&page=${page}` : ""}`,
      ),
    enabled: !!doc,
  });
  if (q.isLoading) return <Loading />;
  if (q.error || !q.data) return <ErrorState error={q.error} retry={() => q.refetch()} />;
  const t = q.data.totals;
  return (
    <div className="stack">
      <div className="stats-grid">
        {[
          ["Documents", t.documents, "official PDF / DOCX calls"],
          ["Pages / sections", t.pages, `${t.meaningful_pages} meaningful`],
          ["Meaningful PDF pages", t.meaningful_pdf_pages, "≥ 200 characters after cleaning"],
          ["Indexed chunks", t.chunks, "5 indexes · 3 strategies · 2 embedding models"],
        ].map(([l, v, c]) => (
          <div className="stat-card" key={l as string}>
            <div className="stat-top">{l}</div>
            <span className="stat-value">{v}</span>
            <span className="stat-caption">{c}</span>
          </div>
        ))}
      </div>
      <section className="panel table-scroll">
        <table>
          <thead>
            <tr>
              <th>Document</th>
              <th>Format</th>
              <th>Pages</th>
              <th>Version</th>
              <th>Chunks (bge-small)</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {q.data.items.map((d) => (
              <tr key={d.id}>
                <td>
                  <strong>{d.title}</strong>
                  <div className="field-hint">
                    {d.institution} · sha256 {d.sha256.slice(0, 10)}… ·{" "}
                    <a className="green-text" href={d.source_url} target="_blank" rel="noreferrer">
                      source
                    </a>
                  </div>
                </td>
                <td>{d.format.toUpperCase()}</td>
                <td>
                  {d.meaningful_pages}/{d.pages}
                </td>
                <td>
                  {d.version}{" "}
                  {!d.is_current && <span className="badge badge-amber">superseded</span>}
                </td>
                <td>
                  {d.indexes
                    .filter((i) => i.model.includes("bge"))
                    .map((i) => `${i.strategy} ${i.chunks}`)
                    .join(" · ")}
                </td>
                <td>
                  <Button size="sm" variant="outline" onClick={() => setDoc(d.id)}>
                    Inspect chunks
                  </Button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
      {doc && (
        <section className="panel padded">
          <div className="split">
            <h2>Chunk viewer</h2>
            <div className="inline-edit">
              <select
                aria-label="Chunking strategy"
                value={strategy}
                onChange={(e) => setStrategy(e.target.value)}
              >
                <option value="fixed">Fixed-size tokens (256 / 48 overlap)</option>
                <option value="section">Section-aware recursive (≤320)</option>
                <option value="semantic">Semantic breakpoints</option>
              </select>
              <input
                aria-label="Page"
                type="number"
                min={1}
                placeholder="Page"
                value={page}
                onChange={(e) => setPage(e.target.value ? Number(e.target.value) : "")}
              />
            </div>
          </div>
          {chunks.isLoading && <Loading />}
          {chunks.data?.pages.map((p) => (
            <details key={p.page} className="raw-page">
              <summary>Cleaned text of page {p.page}</summary>
              <blockquote>{p.text}</blockquote>
            </details>
          ))}
          <div className="chunk-list">
            {chunks.data?.chunks.map((c) => (
              <article key={c.id} className="chunk">
                <div className="field-hint">
                  #{c.index} · pages {c.pages[0]}–{c.pages[1]} · {c.tokens} tokens
                  {c.header ? ` · header: ${c.header}` : ""}
                </div>
                <p>{c.text}</p>
              </article>
            ))}
            {chunks.data && !chunks.data.chunks.length && (
              <p className="muted">No chunks for this selection.</p>
            )}
          </div>
        </section>
      )}
    </div>
  );
}

// ------------------------------------------------------------------ RAG inspector
type Trace = {
  question: string;
  config: Record<string, unknown>;
  rewrite?: { method: string; rewritten: string; sub_queries: string[]; queries: string[] };
  filters?: Record<string, unknown>;
  dense?: RetrievedItem[];
  sparse?: RetrievedItem[];
  hybrid?: RetrievedItem[];
  before_rerank?: RetrievedItem[];
  after_rerank?: RetrievedItem[];
  crag?: {
    initial_top_relevance: number;
    threshold: number;
    retried: boolean;
    [k: string]: unknown;
  };
  selected_context: Evidence[];
  generation?: {
    answer?: string;
    parsed?: StructuredAnswer;
    checks?: AskResult["checks"];
    error?: string;
    model?: AskResult["model"];
    prompt_version?: string;
  } | null;
  timings_ms: Record<string, number>;
  latency_ms: number;
};

function RankTable({
  title,
  items,
  score,
}: {
  title: string;
  items?: RetrievedItem[];
  score: string;
}) {
  if (!items?.length) return null;
  return (
    <div className="rank-table">
      <h3>{title}</h3>
      <ol>
        {items.slice(0, 8).map((c) => (
          <li key={c.chunk_id} title={c.text}>
            <span className="rank-score">{(c.scores[score] ?? 0).toFixed(3)}</span>
            <span className={c.is_current ? "" : "muted"}>{c.citation}</span>
          </li>
        ))}
      </ol>
    </div>
  );
}

function RagTab() {
  const [cfg, setCfg] = useState({
    question: "What is the minimum GPA for GKS graduate applicants?",
    strategy: "semantic",
    embedding_model: "BAAI/bge-small-en-v1.5",
    retrieval: "hybrid",
    rewrite: "rules",
    multi_query: false,
    rerank: true,
    adaptive_filters: true,
    crag: true,
    prompt: "advanced",
    model_variant: "none",
    structured_data: true,
    context_k: 5,
  });
  const run = useMutation({
    mutationFn: () => apiWithOnDeviceGeneration<Trace>("/lab/inspect", cfg),
  });
  const set = (k: string, v: unknown) => setCfg((c) => ({ ...c, [k]: v }));
  const t = run.data;
  const select = (k: keyof typeof cfg, options: [string, string][]) => (
    <label>
      {k.replace("_", " ")}
      <select value={String(cfg[k])} onChange={(e) => set(k, e.target.value)}>
        {options.map(([v, l]) => (
          <option key={v} value={v}>
            {l}
          </option>
        ))}
      </select>
    </label>
  );
  return (
    <div className="stack">
      <section className="panel padded">
        <form
          className="form-stack"
          onSubmit={(e) => {
            e.preventDefault();
            run.mutate();
          }}
        >
          <label>
            Question
            <input
              value={cfg.question}
              maxLength={600}
              onChange={(e) => set("question", e.target.value)}
            />
          </label>
          <div className="lab-config-grid">
            {select("strategy", [
              ["fixed", "Fixed tokens"],
              ["section", "Section-aware"],
              ["semantic", "Semantic"],
            ])}
            {select("embedding_model", [
              ["BAAI/bge-small-en-v1.5", "bge-small-en-v1.5"],
              ["intfloat/e5-small-v2", "e5-small-v2"],
            ])}
            {select("retrieval", [
              ["dense", "Dense (pgvector)"],
              ["sparse", "BM25"],
              ["hybrid", "Hybrid RRF"],
            ])}
            {select("rewrite", [
              ["none", "No rewrite"],
              ["rules", "Rule-based"],
              ["llm", "LLM rewrite"],
            ])}
            {select("model_variant", [
              ["none", "Retrieval only"],
              ["base", "Base model"],
              ["finetuned", "Fine-tuned model"],
            ])}
            {select("prompt", [
              ["advanced", "Advanced prompt"],
              ["basic", "Basic prompt"],
            ])}
          </div>
          <div className="inline-edit wrap">
            {(
              ["rerank", "adaptive_filters", "crag", "multi_query", "structured_data"] as const
            ).map((k) => (
              <label key={k} className="check-row">
                <input
                  type="checkbox"
                  checked={cfg[k] as boolean}
                  onChange={(e) => set(k, e.target.checked)}
                />
                {k.replace("_", " ")}
              </label>
            ))}
            <Button type="submit" disabled={run.isPending}>
              {run.isPending ? (
                <LoaderCircle size={16} className="spin" />
              ) : (
                <SearchCode size={16} />
              )}{" "}
              Run pipeline
            </Button>
          </div>
        </form>
        <OnDeviceStatus />
        {run.error instanceof OnDeviceConsentRequired ||
        run.error instanceof OnDeviceUnsupported ? (
          <OnDeviceGate error={run.error} onEnable={() => run.mutate()} />
        ) : (
          run.error && <p className="error-message">{run.error.message}</p>
        )}
      </section>
      {t && (
        <>
          <section className="panel padded">
            <h2>Pipeline trace</h2>
            <div className="trace-steps">
              <div>
                <strong>1 · Query rewriting</strong>
                <p>
                  {t.rewrite?.method}: “{t.rewrite?.rewritten}”
                </p>
                {t.rewrite?.sub_queries?.length ? (
                  <p className="field-hint">Sub-queries: {t.rewrite.sub_queries.join(" | ")}</p>
                ) : null}
              </div>
              <div>
                <strong>2 · Metadata filters</strong>
                <p>{t.filters ? JSON.stringify(t.filters) : "none"}</p>
              </div>
              <div>
                <strong>3 · CRAG gate</strong>
                <p>
                  {t.crag
                    ? `top relevance ${Number(t.crag.initial_top_relevance).toFixed(3)} vs threshold ${t.crag.threshold} → ${t.crag.retried ? "corrective retrieval triggered" : "sufficient"}`
                    : "off"}
                </p>
              </div>
              <div>
                <strong>Timings</strong>
                <p>
                  {Object.entries(t.timings_ms)
                    .map(([k, v]) => `${k} ${v} ms`)
                    .join(" · ")}{" "}
                  · total {t.latency_ms} ms
                </p>
              </div>
            </div>
            <div className="rank-grid">
              <RankTable title="Dense (cosine)" items={t.dense} score="dense" />
              <RankTable title="BM25" items={t.sparse} score="bm25" />
              <RankTable title="Hybrid (RRF)" items={t.hybrid} score="rrf" />
              <RankTable
                title="Before rerank"
                items={t.before_rerank}
                score={t.hybrid ? "rrf" : t.dense ? "dense" : "bm25"}
              />
              <RankTable title="After cross-encoder rerank" items={t.after_rerank} score="rerank" />
            </div>
          </section>
          <section className="panel padded">
            <h2>Context sent to the model</h2>
            <EvidenceList evidence={t.selected_context} cited={t.generation?.checks?.citations} />
          </section>
          {t.generation && (
            <section className="panel padded">
              <h2>Generated answer</h2>
              {t.generation.error ? (
                <p className="error-message">{t.generation.error}</p>
              ) : (
                <>
                  <p>{t.generation.parsed?.answer || t.generation.answer}</p>
                  <CheckBadges checks={t.generation.checks || null} />
                  <details>
                    <summary>Structured output</summary>
                    <pre className="code-block">{JSON.stringify(t.generation.parsed, null, 2)}</pre>
                  </details>
                </>
              )}
            </section>
          )}
        </>
      )}
    </div>
  );
}

// ------------------------------------------------------------------ fine-tuning
type FinetuneInfo = {
  status: {
    base_model: string;
    server_online: boolean;
    finetuned_available: boolean;
    adapter_path: string | null;
    runs_in_browser?: boolean;
  };
  dataset?: Record<string, { examples: number; families: Record<string, number> } | unknown>;
  config_yaml?: string;
  run: {
    id: string;
    metrics: { train: { iter: number; loss: number }[]; valid: { iter: number; loss: number }[] };
    environment?: string;
  } | null;
  evaluation?: Record<string, Record<string, number | null>>;
  evaluation_experiment?: string;
  evaluation_cases?: number;
  held_out_examples?: number;
};

function FinetuneTab() {
  const q = useQuery({ queryKey: ["lab-ft"], queryFn: () => api<FinetuneInfo>("/lab/finetune") });
  if (q.isLoading) return <Loading />;
  if (q.error || !q.data) return <ErrorState error={q.error} retry={() => q.refetch()} />;
  const d = q.data;
  const curve = d.run
    ? [
        ...d.run.metrics.train.map((p) => ({ iter: p.iter, train: p.loss })),
        ...d.run.metrics.valid.map((p) => ({ iter: p.iter, valid: p.loss })),
      ].sort((a, b) => a.iter - b.iter)
    : [];
  const ev = d.evaluation;
  const metricKeys = [
    "task_success",
    "json_valid",
    "schema_valid",
    "citation_f1",
    "abstain_correct",
    "fact_exact",
    "verdict_correct",
    "refused_prediction",
  ];
  return (
    <div className="stack">
      <div className="stats-grid">
        <div className="stat-card">
          <div className="stat-top">Base model</div>
          <span className="stat-value small-value">{d.status.base_model.split("/").pop()}</span>
          <span className="stat-caption">
            {d.status.runs_in_browser
              ? "4-bit, runs in your browser with WebGPU"
              : "4-bit, served locally by mlx_lm"}
          </span>
        </div>
        <div className="stat-card">
          <div className="stat-top">Adapter</div>
          <span className="stat-value small-value">
            {d.status.finetuned_available ? "QLoRA ready" : "not found"}
          </span>
          <span className="stat-caption">rank 16 · 16 layers · 0.68% trainable</span>
        </div>
        <div className="stat-card">
          <div className="stat-top">Training run</div>
          <span className="stat-value small-value">{d.run?.id || "—"}</span>
          <span className="stat-caption">
            {d.run
              ? `${d.run.metrics.train.at(-1)?.iter ?? 0} iterations logged`
              : "no training log available"}
          </span>
        </div>
        <div className="stat-card">
          <div className="stat-top">Original test split</div>
          <span className="stat-value">{d.held_out_examples ?? "—"}</span>
          <span className="stat-caption">
            Training overlap detected. See the independent evaluation.
          </span>
        </div>
      </div>
      {curve.length > 0 && (
        <section className="panel padded">
          <h2>Loss curves</h2>
          <div className="chart-box">
            <ResponsiveContainer width="100%" height={280}>
              <LineChart data={curve}>
                <CartesianGrid strokeDasharray="3 3" stroke="#edf0e8" />
                <XAxis dataKey="iter" fontSize={12} />
                <YAxis fontSize={12} domain={["auto", "auto"]} />
                <Tooltip />
                <Legend />
                <Line
                  type="monotone"
                  dataKey="train"
                  stroke={SERIES[0]}
                  dot={false}
                  connectNulls
                  name="Train loss"
                />
                <Line
                  type="monotone"
                  dataKey="valid"
                  stroke={SERIES[2]}
                  connectNulls
                  name="Validation loss"
                />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </section>
      )}
      {ev?.base && ev?.finetuned && (
        <section className="panel padded">
          <h2>
            Base vs fine-tuned ·{" "}
            {d.evaluation_experiment?.startsWith("e7d")
              ? "independent test"
              : "original test split"}
          </h2>
          <p className="field-hint">{d.evaluation_cases} cases per model · corrected scoring</p>
          <div className="chart-box">
            <ResponsiveContainer width="100%" height={300}>
              <BarChart
                data={metricKeys
                  .filter((k) => ev.base[k] != null)
                  .map((k) => ({
                    metric: k.replace("_", " "),
                    base: ev.base[k],
                    finetuned: ev.finetuned[k],
                  }))}
              >
                <CartesianGrid strokeDasharray="3 3" stroke="#edf0e8" />
                <XAxis dataKey="metric" fontSize={11} />
                <YAxis domain={[0, 1]} fontSize={12} />
                <Tooltip />
                <Legend />
                <Bar dataKey="base" fill={SERIES[1]} name="Base" />
                <Bar dataKey="finetuned" fill={SERIES[0]} name="Fine-tuned" />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </section>
      )}
      <CompareTab kind="model" />
      {d.config_yaml && (
        <details className="panel padded">
          <summary>Training configuration (YAML)</summary>
          <pre className="code-block">{d.config_yaml}</pre>
        </details>
      )}
    </div>
  );
}

// ------------------------------------------------------------------ side-by-side comparisons
type GenResult = {
  raw?: string;
  parsed?: StructuredAnswer | null;
  answer?: string | null;
  checks?: AskResult["checks"];
  model?: AskResult["model"];
  prompt_version?: string;
  error?: string;
};

function CompareTab({ kind }: { kind: "prompt" | "model" }) {
  const [question, setQuestion] = useState(
    kind === "prompt"
      ? "What is the age limit for GKS graduate applicants?"
      : "How much is the monthly stipend for Stipendium Hungaricum doctoral students?",
  );
  const run = useMutation({
    mutationFn: () =>
      apiWithOnDeviceGeneration<{ evidence: Evidence[]; results: Record<string, GenResult> }>(
        "/lab/compare",
        { question, compare: kind },
      ),
  });
  return (
    <section className="panel padded">
      <h2>
        {kind === "prompt"
          ? "Basic vs advanced prompt (same context, base model)"
          : "Base vs fine-tuned model (same context, advanced prompt)"}
      </h2>
      <form
        className="inline-edit"
        onSubmit={(e) => {
          e.preventDefault();
          run.mutate();
        }}
      >
        <input
          aria-label="Comparison question"
          value={question}
          maxLength={600}
          onChange={(e) => setQuestion(e.target.value)}
        />
        <Button type="submit" disabled={run.isPending}>
          {run.isPending ? <LoaderCircle size={16} className="spin" /> : null} Compare
        </Button>
      </form>
      <OnDeviceStatus />
      {run.error instanceof OnDeviceConsentRequired || run.error instanceof OnDeviceUnsupported ? (
        <OnDeviceGate error={run.error} onEnable={() => run.mutate()} />
      ) : (
        run.error && <p className="error-message">{run.error.message}</p>
      )}
      {run.data && (
        <>
          <div className="compare-columns">
            {Object.entries(run.data.results).map(([arm, r]) => (
              <article key={arm} className="compare-arm">
                <h3>
                  {arm
                    .replace("|", " prompt · ")
                    .replace("finetuned", "fine-tuned model")
                    .replace(/base$/, "base model")}
                </h3>
                {r.error ? (
                  <p className="error-message">{r.error}</p>
                ) : (
                  <>
                    <p>{r.parsed?.answer || r.answer}</p>
                    <CheckBadges checks={r.checks || null} />
                    <p className="field-hint">
                      {r.prompt_version} · {r.model?.latency_ms} ms · {r.model?.completion_tokens}{" "}
                      output tokens
                    </p>
                    <details>
                      <summary>Raw output</summary>
                      <pre className="code-block">{r.raw}</pre>
                    </details>
                  </>
                )}
              </article>
            ))}
          </div>
          <details>
            <summary>Shared evidence ({run.data.evidence.length})</summary>
            <EvidenceList evidence={run.data.evidence} />
          </details>
        </>
      )}
    </section>
  );
}

// ------------------------------------------------------------------ evaluation
type EvalItem = {
  experiment: string;
  ran_at: string;
  n_cases: number;
  config: Record<string, unknown>;
  summary: Record<string, Record<string, number | string | null> | number>;
};
const TITLES: Record<string, string> = {
  e1_chunking_embeddings: "E1 · Chunking strategies & embedding models",
  e2_reranking: "E2 · Before vs after cross-encoder reranking",
  e3_advanced_rag_retrieval: "E3 · Advanced RAG techniques (retrieval)",
  e4_prompt_engineering: "E4 · Basic vs advanced prompt",
  e5_e6_basic_vs_advanced_rag_end_to_end: "E5/E6 · Basic vs advanced RAG, end to end",
  e7_base_vs_finetuned: "E7 · Original test split (initial scorer)",
  e7_base_vs_finetuned_rescored: "E7 · Original test split (corrected)",
  e7d_independent_test_rescored: "E7d · Independent test (corrected)",
  e3b_crag_calibration: "E3b · Corrective-RAG threshold calibration",
  e7b_context_mismatch_semantic_rescored:
    "E7b · Semantic-chunk contexts (context mismatch, corrected)",
  e7c_overfitting_train_probe_rescored:
    "E7c · Training-split probe (over-fitting check, corrected)",
  e8b_model_configs_dev: "E8b · Base vs fine-tuned vs routed, 56 development cases",
  e8c_model_configs_heldout: "E8c · Base vs fine-tuned vs routed, 30 held-out questions",
  final_retrieval_test: "Held-out retrieval test (30 questions)",
};
const CHART_METRIC: Record<string, string[]> = {
  e1_chunking_embeddings: ["recall", "mrr", "ndcg"],
  e2_reranking: ["precision", "recall", "mrr", "ndcg"],
  e3_advanced_rag_retrieval: ["recall", "mrr", "ndcg"],
  e4_prompt_engineering: [
    "answer_correct",
    "behavior_accuracy",
    "json_valid",
    "citation_precision",
  ],
  e5_e6_basic_vs_advanced_rag_end_to_end: [
    "answer_correct",
    "behavior_accuracy",
    "citation_precision",
    "abstention_accuracy_unanswerable",
  ],
  e7_base_vs_finetuned_rescored: ["task_success", "json_valid", "citation_f1", "abstain_correct"],
  e7d_independent_test_rescored: ["task_success", "json_valid", "citation_f1", "key_terms_hit"],
  e7b_context_mismatch_semantic_rescored: ["task_success", "json_valid", "citation_f1"],
  e8b_model_configs_dev: ["answer_correct", "behavior_accuracy", "citation_precision"],
  e8c_model_configs_heldout: ["answer_correct", "citation_precision", "json_valid"],
};

/** One line per "|" part, so long configuration names fit a narrow axis in full. */
function StackedTick({
  x = 0,
  y = 0,
  payload,
}: {
  x?: number | string;
  y?: number | string;
  payload?: { value: string };
}) {
  const parts = (payload?.value || "").split("|");
  return (
    <text x={x} y={y} textAnchor="end" fontSize={10} fill="#666">
      {parts.map((part, i) => (
        <tspan key={i} x={x} dy={i ? 12 : 4 - (parts.length - 1) * 6}>
          {part}
        </tspan>
      ))}
    </text>
  );
}

function EvalChart({
  rows,
  metrics,
}: {
  rows: [string, Record<string, number | null>][];
  metrics: string[];
}) {
  const [width, setWidth] = useState(0);
  // A phone has no room for one-line names (210px) and bars side by side.
  const narrow = width > 0 && width < 480;
  return (
    <ResponsiveContainer
      width="100%"
      height={Math.max(220, rows.length * (narrow ? 46 : 34))}
      onResize={(w) => setWidth(w)}
    >
      <BarChart
        data={rows.map(([label, r]) => ({ label, ...r }))}
        layout="vertical"
        margin={{ left: narrow ? 0 : 40 }}
      >
        <CartesianGrid strokeDasharray="3 3" stroke="#edf0e8" />
        <XAxis type="number" domain={[0, 1]} fontSize={12} />
        {narrow ? (
          <YAxis type="category" dataKey="label" width={128} interval={0} tick={<StackedTick />} />
        ) : (
          <YAxis type="category" dataKey="label" width={210} fontSize={11} />
        )}
        <Tooltip />
        <Legend />
        {metrics.map((m, i) => (
          <Bar key={m} dataKey={m} fill={SERIES[i % SERIES.length]} />
        ))}
      </BarChart>
    </ResponsiveContainer>
  );
}

function EvalTab() {
  const q = useQuery({
    queryKey: ["lab-eval"],
    queryFn: () => api<{ items: EvalItem[] }>("/lab/eval"),
  });
  if (q.isLoading) return <Loading />;
  if (q.error || !q.data) return <ErrorState error={q.error} retry={() => q.refetch()} />;
  if (!q.data.items.length)
    return (
      <p className="muted">
        No evaluation has been run yet. Run <code>python -m app.genai.evaluation all</code>.
      </p>
    );
  return (
    <div className="stack">
      {q.data.items.map((item) => {
        const rows = Object.entries(item.summary).filter(
          ([k, v]) => !k.startsWith("by_") && typeof v === "object" && v && !("skipped" in v),
        ) as [string, Record<string, number | null>][];
        const skipped = Object.entries(item.summary).filter(
          ([, v]) => typeof v === "object" && v && "skipped" in v,
        );
        const metrics = (CHART_METRIC[item.experiment] || []).filter((m) =>
          rows.some(([, r]) => r[m] != null),
        );
        const columns = Array.from(new Set(rows.flatMap(([, r]) => Object.keys(r)))).filter(
          (k) => typeof rows[0][1][k] !== "object",
        );
        return (
          <section key={item.experiment} className="panel padded">
            <div className="split">
              <h2>{TITLES[item.experiment] || item.experiment}</h2>
              <span className="field-hint">
                n = {item.n_cases} · {new Date(item.ran_at).toLocaleString()}
              </span>
            </div>
            <a
              className="text-link"
              download={`${item.experiment}.json`}
              href={`/api/lab/eval/${encodeURIComponent(item.experiment)}`}
            >
              Download experiment results (JSON)
            </a>
            {metrics.length > 0 && (
              <div className="chart-box">
                <EvalChart rows={rows} metrics={metrics} />
              </div>
            )}
            <div className="table-scroll">
              <table className="metric-table">
                <thead>
                  <tr>
                    <th>Configuration</th>
                    {columns.map((c) => (
                      <th key={c}>{c.replaceAll("_", " ")}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {rows.map(([label, r]) => (
                    <tr key={label}>
                      <td>{label}</td>
                      {columns.map((c) => (
                        <td key={c}>
                          {r[c] == null
                            ? "—"
                            : typeof r[c] === "number"
                              ? Number(r[c]).toFixed(
                                  c.includes("ms") ||
                                    c.includes("chunks") ||
                                    c.includes("bytes") ||
                                    c.includes("chars") ||
                                    c.includes("seconds") ||
                                    c.includes("tokens")
                                    ? 0
                                    : 3,
                                )
                              : String(r[c])}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {skipped.length > 0 && (
              <p className="field-hint">
                Not run: {skipped.map(([k]) => k).join(", ")} (local model server was offline).
              </p>
            )}
          </section>
        );
      })}
    </div>
  );
}

// ------------------------------------------------------------------ health
type Health = {
  database: { ok: boolean; dialect?: string };
  pgvector?: { ok: boolean; version: string };
  indexes: { strategy: string; model: string; chunks: number }[];
  llm: {
    base_model: string;
    endpoint: string;
    server_online: boolean;
    finetuned_available: boolean;
    runs_in_browser?: boolean;
    provider?: string;
  };
  external_cache: { provider: string; entries: number; last_fetch: string }[];
  last_eval: { experiment: string; at: string } | null;
  assistant: { requests: number; mean_latency_ms: number };
  config: Record<string, unknown>;
};

function Dot({ ok }: { ok: boolean }) {
  return (
    <span
      className={`health-dot ${ok ? "ok" : "down"}`}
      aria-label={ok ? "healthy" : "unavailable"}
    />
  );
}

function HealthTab() {
  const q = useQuery({
    queryKey: ["lab-health"],
    queryFn: () => api<Health>("/lab/health"),
    refetchInterval: 15000,
  });
  if (q.isLoading) return <Loading />;
  if (q.error || !q.data) return <ErrorState error={q.error} retry={() => q.refetch()} />;
  const h = q.data;
  return (
    <div className="stack">
      <section className="panel padded health-grid">
        <div>
          <Dot ok={h.database.ok} /> PostgreSQL ({h.database.dialect})
        </div>
        <div>
          <Dot ok={!!h.pgvector?.ok} /> pgvector {h.pgvector?.version}
        </div>
        <div>
          <Dot ok={h.llm.server_online} />{" "}
          {h.llm.runs_in_browser
            ? `Language models run in your browser · ${h.llm.provider}`
            : `Local LLM server · ${h.llm.endpoint}`}
        </div>
        <div>
          <Dot ok={h.llm.finetuned_available} /> QLoRA adapter
        </div>
      </section>
      <section className="panel padded">
        <h2>Vector indexes</h2>
        <table>
          <tbody>
            {h.indexes.map((i) => (
              <tr key={i.strategy + i.model}>
                <td>{i.strategy}</td>
                <td>{i.model}</td>
                <td>{i.chunks} chunks</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
      <section className="panel padded">
        <h2>External APIs (cached)</h2>
        <table>
          <tbody>
            {h.external_cache.map((c) => (
              <tr key={c.provider}>
                <td>{c.provider}</td>
                <td>{c.entries} cached responses</td>
                <td>last fetch {c.last_fetch}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <p className="field-hint">
          Assistant requests: {h.assistant.requests} · mean latency {h.assistant.mean_latency_ms} ms
          · last evaluation:{" "}
          {h.last_eval ? `${h.last_eval.experiment} at ${h.last_eval.at}` : "none"}
        </p>
      </section>
      <details className="panel padded">
        <summary>Active pipeline configuration</summary>
        <pre className="code-block">{JSON.stringify(h.config, null, 2)}</pre>
      </details>
    </div>
  );
}
