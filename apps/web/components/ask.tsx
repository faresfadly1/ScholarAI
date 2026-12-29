"use client";
// The Assistant page. Every answer is put together by the server from official sources, so it works
// on any device. A student may also let an AI model on their own device reword an answer; the server
// checks that text against the same sources before it is shown as the answer.
import Link from "next/link";
import { useCallback, useEffect, useRef, useState, useSyncExternalStore } from "react";
import { useSearchParams } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ArrowUp,
  BookOpenCheck,
  Check,
  ChevronDown,
  Copy,
  ExternalLink,
  History,
  LoaderCircle,
  PenLine,
  RotateCcw,
  ShieldCheck,
  Sparkles,
  Square,
  SquarePen,
  Trash2,
} from "lucide-react";
import { api, ApiError, apiStream, waitForAuthServer } from "@/lib/api";
import {
  type BrowserModel,
  downloadModel,
  getBrowserLlmState,
  isDownloaded,
  MODEL_BYTES,
  OnDeviceUnsupported,
  removeModel,
  stopWorker,
  subscribeBrowserLlm,
  writeOnDevice,
  writingSupport,
} from "@/lib/browser-llm";
import { copyText } from "@/lib/prose";
import { formatDate } from "@/lib/utils";
import { Prose } from "./prose";
import { Button } from "./ui/button";
import { Loading, Modal, PageHeader } from "./ui/common";

type Source = {
  n: number;
  title: string;
  quote: string;
  url: string | null;
  page: number | null;
  cycle: string | null;
  checked: string | null;
};
export type Answer = {
  text: string;
  lang: "en" | "ar" | "tr";
  kind: string;
  sources: Source[];
  links: { label: string; url: string; kind: "app" | "official" }[];
  options: string[];
  followups?: string[];
  mode: "evidence" | "device";
  model?: Variant;
  used_profile?: boolean;
};
type Variant = "base" | "finetuned";
type Writer = "none" | Variant;
type Stage = "searching" | "waking" | "writing" | "checking";
type Turn = {
  key: string;
  /** Id of the stored message. */
  id?: string;
  question: string;
  answer?: Answer;
  stage?: Stage;
  draft?: string;
  note?: string;
  error?: string;
  stopped?: boolean;
  /** What the assistant knew about the conversation before this question. */
  before: unknown;
};
type Options = { device_models: Partial<Record<Variant, BrowserModel>>; stored: boolean };

const SUGGESTIONS = [
  "Which fully funded master’s scholarships are open now?",
  "What are the requirements for Stipendium Hungaricum?",
  "Compare the KTH and Radboud scholarships",
  "When is the next Global Korea Scholarship deadline?",
];
const MODEL_NAME: Record<Variant, string> = {
  base: "Base model",
  finetuned: "Fine-tuned model",
};
const SIZE = Math.round(MODEL_BYTES / 1e6);
const REJECTED =
  "The AI wording did not match the sources, so it was not used. This is the checked answer.";
const WRITER_KEY = "scholarai-assistant-writer";

let chosenWriter: Writer | undefined; // read once; a private window may not be able to store it
const writerListeners = new Set<() => void>();
function onWriterChange(listener: () => void) {
  writerListeners.add(listener);
  return () => void writerListeners.delete(listener);
}
function readWriter(): Writer {
  if (chosenWriter) return chosenWriter;
  let saved: string | null = null;
  try {
    saved = localStorage.getItem(WRITER_KEY);
  } catch {
    /* storage is blocked */
  }
  return (chosenWriter = saved === "base" || saved === "finetuned" ? saved : "none");
}
function saveWriter(next: Writer) {
  chosenWriter = next;
  try {
    localStorage.setItem(WRITER_KEY, next);
  } catch {
    /* kept until the page is closed */
  }
  writerListeners.forEach((listener) => listener());
}

export function AskPage() {
  const search = useSearchParams(),
    client = useQueryClient();
  const [turns, setTurns] = useState<Turn[]>([]),
    [conversation, setConversation] = useState<string | null>(null),
    [text, setText] = useState(""),
    [panel, setPanel] = useState<"history" | "writing" | null>(null),
    [profile, setProfile] = useState(false);
  const writer = useSyncExternalStore(onWriterChange, readWriter, () => "none" as Writer);
  const context = useRef<unknown>(null),
    running = useRef<AbortController | null>(null),
    box = useRef<HTMLTextAreaElement>(null),
    asked = useRef(false);
  const options = useQuery({
    queryKey: ["assistant-options"],
    queryFn: () => api<Options>("/assistant/options"),
    staleTime: Infinity,
  });
  const models = options.data?.device_models;
  const busy = turns.some((t) => t.stage);

  useEffect(() => () => running.current?.abort(), []);
  useEffect(() => {
    const el = box.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 150)}px`;
  }, [text]);

  const ask = useCallback(
    async (question: string, again?: Turn) => {
      const q = question.replace(/\s+/g, " ").trim();
      if (q.length < 2 || running.current) return;
      const control = new AbortController();
      running.current = control;
      const key = crypto.randomUUID();
      const before = again ? again.before : context.current;
      const update = (patch: Partial<Turn>) =>
        setTurns((all) => all.map((t) => (t.key === key ? { ...t, ...patch } : t)));
      setTurns((all) => [
        ...all.filter((t) => t.key !== again?.key),
        { key, question: q, stage: "searching", before },
      ]);
      if (!again) setText("");
      const model = writer === "none" ? undefined : models?.[writer];
      let answer: Answer | undefined,
        rewrite: { role: string; content: string }[] | undefined,
        messageId: string | undefined;
      const send = () =>
        apiStream(
          "/assistant/chat",
          {
            question: q,
            conversation_id: conversation,
            context: before,
            use_profile: profile,
            writer: model ? "device" : "none",
            ...(again?.id && conversation ? { replaces: again.id } : {}),
          },
          ({ event, data }) => {
            if (event === "answer") {
              answer = data as unknown as Answer;
              update({ answer, stage: "searching" });
            } else if (event === "error") update({ error: String(data.detail) });
            else if (event === "done") {
              context.current = data.context;
              messageId = data.message_id as string | undefined;
              rewrite = data.rewrite as typeof rewrite;
              if (data.conversation_id) setConversation(String(data.conversation_id));
              update({ id: messageId });
            }
          },
          control.signal,
        );
      try {
        try {
          await send();
        } catch (e) {
          // The free server sleeps when nobody uses it: wait for it once and ask again.
          if (answer || !(e instanceof ApiError) || ![502, 503, 504].includes(e.status)) throw e;
          update({ stage: "waking" });
          await waitForAuthServer();
          if (control.signal.aborted) return;
          update({ stage: "searching" });
          await send();
        }
        if (control.signal.aborted) return;
        if (!answer) {
          update({ error: "The answer did not arrive. Please try again." });
        } else if (rewrite && model) {
          update({ stage: "writing" });
          const draft = await writeOnDevice(
            model,
            rewrite,
            (value) => update({ draft: value }),
            control.signal,
          );
          if (control.signal.aborted) return;
          update({ stage: "checking" });
          const checked = await api<{ accepted: boolean; answer?: Answer }>("/assistant/drafts", {
            method: "POST",
            body: JSON.stringify({
              text: draft || " ",
              model: writer,
              ...(messageId ? { message_id: messageId } : { answer }),
            }),
          });
          update(checked.accepted ? { answer: checked.answer } : { note: REJECTED });
        }
      } catch (e) {
        if (control.signal.aborted) return;
        if (answer)
          update({
            note:
              e instanceof OnDeviceUnsupported || /storage space/.test((e as Error).message)
                ? `${(e as Error).message} This is the answer from the sources.`
                : "The AI on this device could not finish. This is the answer from the sources.",
          });
        else
          update({
            error: !navigator.onLine
              ? "You are offline. Connect to the internet and try again."
              : e instanceof ApiError
                ? e.message
                : "The connection was interrupted. Please try again.",
          });
      } finally {
        update({
          stage: undefined,
          draft: undefined,
          ...(control.signal.aborted && !answer ? { stopped: true } : {}),
        });
        running.current = null;
        void client.invalidateQueries({ queryKey: ["conversations"] });
      }
    },
    [client, conversation, models, profile, writer],
  );

  // Other pages link here with a question, e.g. /assistant?q=…
  useEffect(() => {
    const first = search.get("q");
    if (first && !asked.current) {
      asked.current = true;
      void ask(first);
    }
  }, [ask, search]);

  // A new question moves to the top of the screen, so its answer is read from the first line.
  const last = turns.at(-1);
  const lastKey = last?.stage ? last.key : undefined;
  useEffect(() => {
    if (!lastKey) return;
    const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
    document
      .getElementById(`turn-${lastKey}`)
      ?.scrollIntoView({ block: "start", behavior: calm ? "auto" : "smooth" });
  }, [lastKey, last?.answer]);

  const start = () => {
    running.current?.abort();
    setTurns([]);
    setConversation(null);
    context.current = null;
    box.current?.focus();
  };
  const open = useMutation({
    mutationFn: (id: string) =>
      api<{ id: string; messages: { id: string; question: string; answer: Answer }[] }>(
        `/assistant/conversations/${id}`,
      ),
    onSuccess: (c) => {
      running.current?.abort();
      setTurns(c.messages.map((m) => ({ key: m.id, before: null, ...m })));
      setConversation(c.id);
      context.current = null; // the server keeps the context of a stored conversation
      setPanel(null);
      setTimeout(() => {
        const newest = c.messages.at(-1);
        if (newest) document.getElementById(`turn-${newest.id}`)?.scrollIntoView();
      }, 60);
    },
  });

  return (
    <>
      <PageHeader
        title="Scholarship assistant"
        description="Ask in English, Arabic or Turkish. Answers come from official pages and show their sources."
      >
        {turns.length > 0 && (
          <Button variant="outline" onClick={start}>
            <SquarePen size={16} aria-hidden /> New chat
          </Button>
        )}
        {options.data?.stored && (
          <Button variant="outline" onClick={() => setPanel("history")}>
            <History size={16} aria-hidden /> History
          </Button>
        )}
      </PageHeader>
      <section className="panel ask" aria-label="Chat">
        <div className="ask-log" role="log" aria-label="Conversation" aria-busy={busy}>
          {turns.map((t, i) => (
            <TurnView
              key={t.key}
              turn={t}
              last={i === turns.length - 1}
              busy={busy}
              onAsk={(q) => void ask(q)}
              onRetry={() => void ask(t.question, t)}
            />
          ))}
          {!turns.length && (
            <div className="ask-start">
              <h2>What would you like to know?</h2>
              <div className="question-suggestions">
                {SUGGESTIONS.map((s) => (
                  <button key={s} type="button" onClick={() => void ask(s)}>
                    {s}
                  </button>
                ))}
              </div>
            </div>
          )}
        </div>
        <form
          className="ask-composer"
          onSubmit={(e) => {
            e.preventDefault();
            void ask(text);
          }}
        >
          <div className="ask-box">
            <textarea
              ref={box}
              rows={1}
              dir="auto"
              aria-label="Your question"
              placeholder="Ask about a scholarship"
              maxLength={600}
              value={text}
              enterKeyHint="send"
              onChange={(e) => setText(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
                  e.preventDefault();
                  void ask(text);
                } else if (e.key === "Escape") running.current?.abort();
              }}
            />
            {busy ? (
              <Button
                key="stop"
                type="button"
                size="icon"
                variant="outline"
                aria-label="Stop"
                title="Stop"
                onClick={() => running.current?.abort()}
              >
                <Square size={14} fill="currentColor" aria-hidden />
              </Button>
            ) : (
              <Button
                key="send"
                type="submit"
                size="icon"
                aria-label="Send"
                title="Send"
                disabled={text.trim().length < 2}
              >
                <ArrowUp size={19} aria-hidden />
              </Button>
            )}
          </div>
          <div className="ask-settings">
            <label className="check-row">
              <input
                type="checkbox"
                checked={profile}
                onChange={(e) => setProfile(e.target.checked)}
              />
              Use my profile and CV
            </label>
            <button type="button" className="ask-tool" onClick={() => setPanel("writing")}>
              <PenLine size={14} aria-hidden /> AI wording:{" "}
              {writer === "none" ? "off" : MODEL_NAME[writer].toLowerCase()}
            </button>
          </div>
          {profile && (
            <p className="field-hint">
              <ShieldCheck size={13} aria-hidden /> Your grades, test score, age and nationality are
              compared with the rules on ScholarAI’s own server. They are not sent to any AI
              company.
            </p>
          )}
        </form>
      </section>
      <p className="chat-footnote">
        Confirm requirements on the official page before you apply. The assistant cannot predict
        admission.
      </p>
      <Modal
        open={panel === "history"}
        onOpenChange={(o) => setPanel(o ? "history" : null)}
        title="History"
        description="Only you can see your conversations."
      >
        <Conversations
          current={conversation}
          onOpen={(id) => open.mutate(id)}
          onDeleted={(id) => {
            if (!id || id === conversation) start();
          }}
        />
        {open.error && (
          <p className="error-message" role="alert">
            {open.error.message}
          </p>
        )}
      </Modal>
      <Modal
        open={panel === "writing"}
        onOpenChange={(o) => setPanel(o ? "writing" : null)}
        title="AI wording"
        description="You get complete answers without this. An AI model on your device can also put them in more natural words."
      >
        <WritingPanel writer={writer} choose={saveWriter} models={models} />
      </Modal>
    </>
  );
}

function TurnView({
  turn: t,
  last,
  busy,
  onAsk,
  onRetry,
}: {
  turn: Turn;
  last: boolean;
  busy: boolean;
  onAsk: (q: string) => void;
  onRetry: () => void;
}) {
  const details = useRef<HTMLDetailsElement>(null);
  const [target, setTarget] = useState<number | null>(null);
  const a = t.answer;
  const cite = (n: number) => {
    if (!details.current) return;
    details.current.open = true;
    setTarget(n);
    const row = details.current.querySelector<HTMLElement>(`[data-source="${n}"]`);
    row?.focus({ preventScroll: true });
    row?.scrollIntoView({ block: "nearest" });
  };
  const chips = a && last && !t.stage ? [...a.options, ...(a.followups || [])] : [];
  return (
    <article className="ask-turn" id={`turn-${t.key}`}>
      <p className="chat-user" dir="auto">
        <span className="sr-only">You: </span>
        {t.question}
      </p>
      <div className="ask-answer">
        <span className="sr-only">Assistant: </span>
        {a && <Prose text={a.text} lang={a.lang} onCite={a.sources.length ? cite : undefined} />}
        {t.stage && <Working stage={t.stage} answered={!!a} />}
        {t.draft && (
          <div className="ask-draft">
            <p className="field-hint">
              <Sparkles size={13} aria-hidden /> AI wording, not checked yet
            </p>
            <Prose text={t.draft} lang={a?.lang} />
          </div>
        )}
        {t.error && (
          <p className="error-message" role="alert">
            {t.error}
          </p>
        )}
        {t.stopped && <p className="muted">Stopped.</p>}
        {t.note && <p className="field-hint">{t.note}</p>}
        {a && !!a.sources.length && (
          <details className="chat-sources" ref={details}>
            <summary>
              <BookOpenCheck size={15} aria-hidden />
              {a.sources.length === 1 ? "1 source" : `${a.sources.length} sources`}
              <ChevronDown size={15} className="ask-chevron" aria-hidden />
            </summary>
            <ol>
              {a.sources.map((s) => (
                <li
                  key={s.n}
                  data-source={s.n}
                  tabIndex={-1}
                  className={target === s.n ? "is-target" : ""}
                >
                  <span className="cite">{s.n}</span>
                  <div>
                    {s.url ? (
                      <a href={s.url} target="_blank" rel="noreferrer">
                        {s.title} <ExternalLink size={12} aria-hidden />
                        <span className="sr-only"> (opens in a new tab)</span>
                      </a>
                    ) : (
                      <strong>{s.title}</strong>
                    )}
                    <blockquote dir="auto">{s.quote}</blockquote>
                    <p>
                      {[
                        s.page && `Page ${s.page}`,
                        s.cycle && `${s.cycle} call`,
                        s.checked && `checked ${formatDate(s.checked)}`,
                      ]
                        .filter(Boolean)
                        .join(", ")}
                    </p>
                  </div>
                </li>
              ))}
            </ol>
          </details>
        )}
        {a && !t.stage && (
          <p className="chat-mode">
            {a.mode === "device"
              ? `Written by AI on your device${a.model ? ` (${MODEL_NAME[a.model].toLowerCase()})` : ""} and checked against the sources`
              : "Taken from the sources, not written by AI"}
            {a.used_profile && ". Your profile was used"}
          </p>
        )}
        {!t.stage && (a || t.error || t.stopped) && (
          <div className="ask-tools">
            {a && <CopyButton answer={a} />}
            {last && (
              <button type="button" className="ask-tool" disabled={busy} onClick={onRetry}>
                <RotateCcw size={14} aria-hidden /> Try again
              </button>
            )}
            {a?.links.map((l) =>
              l.kind === "official" ? (
                <a
                  key={l.url}
                  className="ask-tool"
                  href={l.url}
                  target="_blank"
                  rel="noreferrer"
                  dir="auto"
                >
                  {l.label} <ExternalLink size={13} aria-hidden />
                </a>
              ) : (
                <Link key={l.url} className="ask-tool" href={l.url} dir="auto">
                  {l.label}
                </Link>
              ),
            )}
          </div>
        )}
        {!!chips.length && (
          <div className="suggestions" dir={a?.lang === "ar" ? "rtl" : undefined}>
            {chips.map((o) => (
              <button key={o} type="button" disabled={busy} onClick={() => onAsk(o)}>
                {o}
              </button>
            ))}
          </div>
        )}
      </div>
    </article>
  );
}

function Working({ stage, answered }: { stage: Stage; answered: boolean }) {
  const [slow, setSlow] = useState(false);
  useEffect(() => {
    const timer = setTimeout(() => setSlow(true), 7000);
    return () => clearTimeout(timer);
  }, []);
  if (stage === "searching" && answered) return null;
  const label = {
    searching: slow
      ? "Still searching. The free server is slow at the moment…"
      : "Searching the official sources…",
    waking: "The free server is starting. This can take a minute or two…",
    writing: "Writing on your device…",
    checking: "Checking the text against the sources…",
  }[stage];
  return (
    <p className="muted pending-line" role="status">
      <LoaderCircle size={15} className="spin" aria-hidden /> {label}
    </p>
  );
}

function CopyButton({ answer }: { answer: Answer }) {
  const [state, setState] = useState<"" | "copied" | "failed">("");
  return (
    <button
      type="button"
      className="ask-tool"
      onClick={async () => {
        try {
          await navigator.clipboard.writeText(copyText(answer));
          setState("copied");
        } catch {
          setState("failed");
        }
        setTimeout(() => setState(""), 2500);
      }}
    >
      {state === "copied" ? <Check size={14} aria-hidden /> : <Copy size={14} aria-hidden />}
      <span aria-live="polite">
        {state === "copied" ? "Copied" : state === "failed" ? "Could not copy" : "Copy"}
      </span>
    </button>
  );
}

type Conversation = { id: string; title: string; updated_at: string };
function Conversations({
  current,
  onOpen,
  onDeleted,
}: {
  current: string | null;
  onOpen: (id: string) => void;
  onDeleted: (id: string | null) => void;
}) {
  const client = useQueryClient();
  const [all, setAll] = useState(false);
  const q = useQuery({
    queryKey: ["conversations"],
    queryFn: () => api<{ items: Conversation[] }>("/assistant/conversations"),
  });
  const remove = useMutation({
    mutationFn: (id: string | null) =>
      api(id ? `/assistant/conversations/${id}` : "/assistant/conversations", { method: "DELETE" }),
    onSuccess: (_, id) => {
      setAll(false);
      onDeleted(id);
      void client.invalidateQueries({ queryKey: ["conversations"] });
    },
  });
  if (q.isLoading) return <Loading text="Loading your conversations…" />;
  if (q.error)
    return (
      <p className="error-message" role="alert">
        {q.error.message}
      </p>
    );
  if (!q.data?.items.length) return <p className="muted">Your conversations will appear here.</p>;
  return (
    <>
      <ul className="ask-history">
        {q.data.items.map((c) => (
          <li key={c.id}>
            <button type="button" aria-current={c.id === current} onClick={() => onOpen(c.id)}>
              <span dir="auto">{c.title}</span>
              <small>{formatDate(c.updated_at)}</small>
            </button>
            <button
              type="button"
              className="icon-button"
              aria-label={`Delete “${c.title}”`}
              disabled={remove.isPending}
              onClick={() => remove.mutate(c.id)}
            >
              <Trash2 size={16} aria-hidden />
            </button>
          </li>
        ))}
      </ul>
      {remove.error && (
        <p className="error-message" role="alert">
          {remove.error.message}
        </p>
      )}
      {all ? (
        <div className="actions">
          <span>Delete all conversations? This cannot be undone.</span>
          <Button
            size="sm"
            variant="destructive"
            disabled={remove.isPending}
            onClick={() => remove.mutate(null)}
          >
            Delete all
          </Button>
          <Button size="sm" variant="outline" onClick={() => setAll(false)}>
            Keep them
          </Button>
        </div>
      ) : (
        <div className="actions">
          <Button size="sm" variant="ghost" onClick={() => setAll(true)}>
            Delete all
          </Button>
        </div>
      )}
    </>
  );
}

function WritingPanel({
  writer,
  choose,
  models,
}: {
  writer: Writer;
  choose: (w: Writer) => void;
  models?: Options["device_models"];
}) {
  const client = useQueryClient();
  const [device, setDevice] = useState(getBrowserLlmState()),
    [wanted, setWanted] = useState<Writer>(writer),
    [error, setError] = useState("");
  const control = useRef<AbortController | null>(null);
  useEffect(() => subscribeBrowserLlm(setDevice), []);
  useEffect(() => () => control.current?.abort(), []);
  const support = useQuery({
    queryKey: ["writing-support"],
    queryFn: writingSupport,
    staleTime: Infinity,
  });
  const model = wanted === "none" ? undefined : models?.[wanted];
  const downloaded = useQuery({
    queryKey: ["model-downloaded", model?.model_id],
    queryFn: () => isDownloaded(model!),
    enabled: !!model && !!support.data?.ok,
  });
  const [loading, setLoading] = useState(false);
  const recheck = () => client.invalidateQueries({ queryKey: ["model-downloaded"] });
  const download = async () => {
    if (!model || wanted === "none") return;
    setError("");
    setLoading(true);
    control.current = new AbortController();
    try {
      await downloadModel(model, control.current.signal);
      choose(wanted);
    } catch (e) {
      if ((e as Error).name !== "AbortError") setError(plainModelError(e as Error));
    } finally {
      control.current = null;
      setLoading(false);
      void recheck();
    }
  };
  const pick = (next: Writer) => {
    setWanted(next);
    setError("");
    if (next === "none") {
      stopWorker();
      choose("none");
    }
  };
  const usable = !!support.data?.ok;
  return (
    <>
      <fieldset className="ask-choices" disabled={loading}>
        <legend className="sr-only">Who writes the answer</legend>
        <Choice
          checked={wanted === "none"}
          onChoose={() => pick("none")}
          title="Off"
          text="Answers are taken from the sources. Works at once on every device."
        />
        {(["base", "finetuned"] as const).map((v) =>
          models?.[v] ? (
            <Choice
              key={v}
              checked={wanted === v}
              disabled={!usable}
              onChoose={() => pick(v)}
              title={MODEL_NAME[v]}
              text={
                v === "base"
                  ? "Qwen2.5-1.5B-Instruct as published."
                  : "The same model, fine-tuned with QLoRA for this project."
              }
            />
          ) : null,
        )}
      </fieldset>
      {support.data && !usable && (
        <p className="field-hint">{support.data.reason} Your answers are complete without it.</p>
      )}
      {usable && wanted !== "none" && (
        <p className="field-hint">
          The model rewords short facts in English, such as a deadline or an amount, and each draft
          is checked against the sources. Personal answers, comparisons and quotes are not reworded.
        </p>
      )}
      {loading ? (
        <div className="ask-download">
          <progress max={100} value={device.progress || 0} aria-label="Download of the AI model" />
          <p role="status">
            {device.megabytes
              ? `${Math.min(device.megabytes, SIZE)} of ${SIZE} MB`
              : `Preparing the model… ${device.progress || 0}%`}
          </p>
          <Button size="sm" variant="outline" onClick={() => control.current?.abort()}>
            Cancel
          </Button>
        </div>
      ) : model && usable ? (
        downloaded.data ? (
          <div className="ask-download">
            <p>
              <Check size={15} aria-hidden /> On this device ({SIZE} MB). It is not downloaded
              again.
            </p>
            {writer !== wanted && (
              <Button size="sm" onClick={() => choose(wanted)}>
                Use this model
              </Button>
            )}
            <Button
              size="sm"
              variant="outline"
              onClick={async () => {
                await removeModel(model).catch(() => undefined);
                pick("none");
                void recheck();
              }}
            >
              Remove from this device
            </Button>
          </div>
        ) : (
          <div className="ask-download">
            <p>
              Downloads {SIZE} MB once. Use Wi-Fi, and a computer if you can: phones may run out of
              memory. The model runs in your browser, so your questions stay on this device and
              ScholarAI’s server.
            </p>
            <Button size="sm" disabled={downloaded.isLoading} onClick={download}>
              Download {SIZE} MB
            </Button>
          </div>
        )
      ) : null}
      {error && (
        <p className="error-message" role="alert">
          {error}
        </p>
      )}
      <p className="field-hint">
        Course work: the <Link href="/lab">AI Lab</Link> and the{" "}
        <Link href="/lab/assistant">original assistant</Link>, where the model writes every answer.
      </p>
    </>
  );
}

function plainModelError(e: Error) {
  return /storage space/.test(e.message)
    ? e.message
    : navigator.onLine
      ? "The model could not start on this device. You can keep using the assistant without it."
      : "The download stopped because you are offline. Try again later; the finished part is kept.";
}

function Choice({
  checked,
  disabled,
  onChoose,
  title,
  text,
}: {
  checked: boolean;
  disabled?: boolean;
  onChoose: () => void;
  title: string;
  text: string;
}) {
  return (
    <label className={disabled ? "is-disabled" : ""}>
      <input type="radio" name="writer" checked={checked} disabled={disabled} onChange={onChoose} />
      <span>
        <strong>{title}</strong>
        <small>{text}</small>
      </span>
    </label>
  );
}
