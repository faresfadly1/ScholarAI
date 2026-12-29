"use client";
import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import { useSearchParams } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowUp, History, LoaderCircle, SquarePen, Square } from "lucide-react";
import { api, apiStream } from "@/lib/api";
import {
  type BrowserModel,
  getBrowserLlmState,
  onDeviceSupport,
  OnDeviceUnsupported,
  subscribeBrowserLlm,
  unloadModel,
  writeOnDevice,
} from "@/lib/browser-llm";
import { formatDate } from "@/lib/utils";
import { Prose } from "./prose";
import { Button } from "./ui/button";
import { Loading, Modal, More } from "./ui/common";

type Source = {
  n: number;
  title: string;
  quote: string;
  url: string | null;
  page: number | null;
  cycle: string | null;
  level: string | null;
  checked: string | null;
};
type Answer = {
  text: string;
  lang: "en" | "ar" | "tr";
  kind: string;
  sources: Source[];
  links: { label: string; url: string; kind: "app" | "official" }[];
  options: string[];
  mode: "evidence" | "hosted" | "device";
  used_profile?: boolean;
};
type Turn = {
  key: string;
  id?: string;
  question: string;
  answer?: Answer;
  /** What is being done right now; empty when finished. */
  stage?: "searching" | "writing";
  draft?: string;
  note?: string;
  error?: string;
  stopped?: boolean;
};
type Options = {
  hosted: boolean;
  hosted_provider: string | null;
  device_model: BrowserModel | null;
  stored: boolean;
};
type Writer = "none" | "device" | "hosted";
type Settings = { profile: boolean; writer: Writer; shareProfile: boolean };

const SUGGESTIONS = [
  "Which fully funded master’s scholarships are open now?",
  "What are the requirements for the Stipendium Hungaricum master’s?",
  "When is the next Global Korea Scholarship deadline?",
];
const SKIPPED: Record<string, string> = {
  daily_limit: "Today’s free limit for rewritten answers is used up, so you see the plain answer.",
  unavailable: "The writing service did not respond, so you see the plain answer.",
  failed_check: "The rewritten text did not match the sources, so you see the checked answer.",
};
const DEFAULTS: Settings = { profile: false, writer: "none", shareProfile: false };
const KEY = "scholarai-assistant";
function readSettings(): Settings {
  try {
    return { ...DEFAULTS, ...JSON.parse(localStorage.getItem(KEY) || "{}") };
  } catch {
    return DEFAULTS;
  }
}

export function AssistantPage() {
  const search = useSearchParams(),
    client = useQueryClient();
  const [turns, setTurns] = useState<Turn[]>([]),
    [conversation, setConversation] = useState<string | null>(null),
    [text, setText] = useState(() => search.get("q") || ""),
    [panel, setPanel] = useState<"history" | "options" | null>(null),
    [settings, setSettings] = useState<Settings>(readSettings);
  const context = useRef<unknown>(null),
    running = useRef<AbortController | null>(null),
    log = useRef<HTMLDivElement>(null),
    box = useRef<HTMLTextAreaElement>(null),
    follow = useRef(true);
  const options = useQuery({
    queryKey: ["assistant-options"],
    queryFn: () => api<Options>("/assistant/options"),
    staleTime: Infinity,
  });
  const busy = turns.some((t) => t.stage);
  const change = (next: Partial<Settings>) => {
    const value = { ...settings, ...next };
    setSettings(value);
    try {
      localStorage.setItem(KEY, JSON.stringify(value));
    } catch {
      /* private mode: kept for this page only */
    }
  };

  // Keep the newest text in view, unless the student scrolled up to read.
  useEffect(() => {
    if (follow.current && log.current) log.current.scrollTop = log.current.scrollHeight;
  }, [turns]);
  useEffect(() => () => running.current?.abort(), []);

  const ask = useCallback(
    async (question: string, replace?: string) => {
      const q = question.trim();
      if (q.length < 2 || running.current) return;
      const control = new AbortController();
      running.current = control;
      follow.current = true;
      const key = crypto.randomUUID();
      const update = (patch: Partial<Turn>) =>
        setTurns((all) => all.map((t) => (t.key === key ? { ...t, ...patch } : t)));
      setTurns((all) => [
        ...all.filter((t) => t.key !== replace),
        { key, question: q, stage: "searching" },
      ]);
      setText("");
      const writer: Writer =
        settings.writer === "hosted" && !options.data?.hosted ? "none" : settings.writer;
      let answer: Answer | undefined,
        rewrite: { role: string; content: string }[] | undefined,
        messageId: string | undefined;
      try {
        await apiStream(
          "/assistant/chat",
          {
            question: q,
            conversation_id: conversation,
            context: conversation ? null : context.current,
            use_profile: settings.profile,
            writer,
            share_profile: settings.shareProfile,
          },
          ({ event, data }) => {
            if (event === "status") update({ stage: data.stage as Turn["stage"] });
            else if (event === "answer") {
              answer = data as unknown as Answer;
              update({ answer, draft: undefined });
            } else if (event === "delta")
              setTurns((all) =>
                all.map((t) =>
                  t.key === key ? { ...t, draft: (t.draft || "") + String(data.text) } : t,
                ),
              );
            else if (event === "rewrite_skipped")
              update({ draft: undefined, note: SKIPPED[String(data.reason)] });
            else if (event === "error") update({ error: String(data.detail) });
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
        if (!answer) update({ error: "The answer did not arrive. Try again." });
        else if (rewrite && options.data?.device_model) {
          update({ stage: "writing" });
          const draft = await writeOnDevice(
            options.data.device_model,
            rewrite,
            (value) => update({ draft: value }),
            control.signal,
          );
          if (!control.signal.aborted) {
            const checked = await api<{ accepted: boolean; answer?: Answer }>("/assistant/drafts", {
              method: "POST",
              body: JSON.stringify({
                text: draft || " ",
                ...(messageId ? { message_id: messageId } : { answer }),
              }),
            });
            update(checked.accepted ? { answer: checked.answer } : { note: SKIPPED.failed_check });
          }
        }
      } catch (e) {
        if (!control.signal.aborted)
          update(
            answer
              ? {
                  note:
                    e instanceof OnDeviceUnsupported || /storage space/.test((e as Error).message)
                      ? (e as Error).message
                      : "The AI on this device could not rewrite this answer, so you see it as it is in the sources.",
                }
              : {
                  error: navigator.onLine
                    ? (e as Error).message
                    : "You are offline. Connect to the internet and try again.",
                },
          );
      } finally {
        update({
          stage: undefined,
          draft: undefined,
          ...(control.signal.aborted && !answer ? { stopped: true } : {}),
        });
        running.current = null;
        client.invalidateQueries({ queryKey: ["conversations"] });
      }
    },
    [client, conversation, options.data, settings],
  );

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
      follow.current = true;
      setTurns(c.messages.map((m) => ({ key: m.id, ...m })));
      setConversation(c.id);
      setPanel(null);
    },
  });
  const typing = (on: boolean) => {
    document.documentElement.classList.toggle("is-typing", on);
  };
  useEffect(() => () => typing(false), []);

  return (
    <div className="chat">
      <div className="chat-head">
        <h1>AI assistant</h1>
        <div className="actions">
          {turns.length > 0 && (
            <Button variant="ghost" size="sm" onClick={start}>
              <SquarePen size={18} aria-hidden /> New
            </Button>
          )}
          {options.data?.stored && (
            <Button variant="ghost" size="sm" onClick={() => setPanel("history")}>
              <History size={18} aria-hidden /> History
            </Button>
          )}
        </div>
      </div>
      <div
        className="chat-log"
        ref={log}
        role="log"
        aria-label="Conversation"
        aria-busy={busy}
        tabIndex={0}
        onScroll={(e) => {
          const el = e.currentTarget;
          follow.current = el.scrollHeight - el.scrollTop - el.clientHeight < 60;
        }}
      >
        {turns.length ? (
          turns.map((t) => (
            <TurnView
              key={t.key}
              turn={t}
              busy={busy}
              onAsk={ask}
              onRetry={() => ask(t.question, t.key)}
            />
          ))
        ) : (
          <div className="chat-start">
            <h2>What would you like to know?</h2>
            <div className="chat-suggest">
              {SUGGESTIONS.map((s) => (
                <button key={s} type="button" onClick={() => ask(s)}>
                  {s}
                </button>
              ))}
            </div>
            <p className="hint">
              Ask in English, Arabic or Turkish. Answers come from official pages and show their
              sources.
            </p>
          </div>
        )}
      </div>
      <form
        className="composer"
        onSubmit={(e) => {
          e.preventDefault();
          void ask(text);
        }}
      >
        <div
          className="composer-box"
          onMouseDown={(e) => {
            // Send and Stop keep the focus, and with it the phone's keyboard, in the text box.
            if ((e.target as Element).closest("button")) e.preventDefault();
          }}
        >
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
            onFocus={() => typing(true)}
            onBlur={() => {
              // The bottom bar returns after the tap that took the focus, so buttons do not move
              // away from under the finger.
              setTimeout(() => {
                if (document.activeElement !== box.current) typing(false);
              }, 300);
            }}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
                e.preventDefault();
                void ask(text);
              }
            }}
          />
          {busy ? (
            <Button
              type="button"
              size="icon"
              variant="outline"
              aria-label="Stop"
              onClick={() => running.current?.abort()}
            >
              <Square size={16} fill="currentColor" aria-hidden />
            </Button>
          ) : (
            <Button type="submit" size="icon" aria-label="Send" disabled={text.trim().length < 2}>
              <ArrowUp size={20} aria-hidden />
            </Button>
          )}
        </div>
        <div className="composer-foot">
          <label className="check">
            <input
              type="checkbox"
              checked={settings.profile}
              onChange={(e) => change({ profile: e.target.checked })}
            />
            Use my profile and CV
          </label>
          <button type="button" className="link-button" onClick={() => setPanel("options")}>
            Options
          </button>
        </div>
      </form>
      <Modal
        side
        open={panel === "history"}
        onOpenChange={(o) => setPanel(o ? "history" : null)}
        title="History"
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
        side
        open={panel === "options"}
        onOpenChange={(o) => setPanel(o ? "options" : null)}
        title="Options"
      >
        <OptionsPanel settings={settings} change={change} options={options.data} />
      </Modal>
    </div>
  );
}

function TurnView({
  turn: t,
  busy,
  onAsk,
  onRetry,
}: {
  turn: Turn;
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
  return (
    <article className="turn">
      <p className="turn-q" dir="auto">
        <span className="sr-only">You: </span>
        {t.question}
      </p>
      <div className="turn-a">
        {t.draft ? (
          <Prose text={t.draft} lang={a?.lang} />
        ) : (
          a && <Prose text={a.text} lang={a.lang} onCite={a.sources.length ? cite : undefined} />
        )}
        {t.stage && <Working stage={t.stage} />}
        {t.error && (
          <div className="error-message" role="alert">
            {t.error}
          </div>
        )}
        {t.stopped && <p className="muted">Stopped.</p>}
        {(t.error || t.stopped) && (
          <div>
            <Button size="sm" variant="outline" disabled={busy} onClick={onRetry}>
              Try again
            </Button>
          </div>
        )}
        {t.note && <p className="hint">{t.note}</p>}
        {a && !!a.options.length && (
          <div className="chips" dir={a.lang === "ar" ? "rtl" : undefined}>
            {a.options.map((o) => (
              <button
                key={o}
                type="button"
                className="chip"
                disabled={busy}
                onClick={() => onAsk(o)}
              >
                {o}
              </button>
            ))}
          </div>
        )}
        {a && !!a.links.length && (
          <div className="actions" dir={a.lang === "ar" ? "rtl" : undefined}>
            {a.links.map((l) =>
              l.kind === "official" ? (
                <Button key={l.url} asChild size="sm" variant="outline">
                  <a href={l.url} target="_blank" rel="noreferrer">
                    {l.label}
                  </a>
                </Button>
              ) : (
                <Button key={l.url} asChild size="sm" variant="outline">
                  <Link href={l.url}>{l.label}</Link>
                </Button>
              ),
            )}
          </div>
        )}
        {a && !!a.sources.length && (
          <details className="sources" ref={details}>
            <summary>
              {a.sources.length} {a.sources.length === 1 ? "source" : "sources"}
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
                        {s.title}
                      </a>
                    ) : (
                      <strong>{s.title}</strong>
                    )}
                    <blockquote dir="auto">{s.quote}</blockquote>
                    <p className="hint">
                      {[
                        s.page && `Page ${s.page}`,
                        s.cycle && `call ${s.cycle}`,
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
          <div className="turn-tools">
            <span>
              {a.mode === "evidence"
                ? "Put together from the sources, not written by AI"
                : `Written by AI ${a.mode === "device" ? "on your device" : "online"}, checked against the sources`}
              {a.used_profile && ", with your profile"}
            </span>
            <CopyButton text={a.text} />
          </div>
        )}
      </div>
    </article>
  );
}

function Working({ stage }: { stage: "searching" | "writing" }) {
  const [device, setDevice] = useState(getBrowserLlmState());
  useEffect(() => subscribeBrowserLlm(setDevice), []);
  const loading = stage === "writing" && device.phase === "loading";
  return (
    <p className="muted" role="status">
      <LoaderCircle size={16} className="spin" aria-hidden />{" "}
      {stage === "searching"
        ? "Looking in the official sources…"
        : loading
          ? `Getting the AI model ready, ${device.progress || 0}%`
          : "Rewriting the answer…"}
    </p>
  );
}

function CopyButton({ text }: { text: string }) {
  const [copied, setCopied] = useState(false);
  return (
    <button
      type="button"
      className="link-button"
      onClick={async () => {
        await navigator.clipboard.writeText(text.replace(/\*\*/g, ""));
        setCopied(true);
        setTimeout(() => setCopied(false), 2000);
      }}
    >
      {copied ? "Copied" : "Copy"}
    </button>
  );
}

type Conversation = { id: string; title: string; messages: number; updated_at: string };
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
      client.invalidateQueries({ queryKey: ["conversations"] });
    },
  });
  if (q.isLoading) return <Loading />;
  if (q.error) return <p className="error-message">{q.error.message}</p>;
  if (!q.data?.items.length) return <p className="muted">Your conversations appear here.</p>;
  return (
    <>
      <ul className="history">
        {q.data.items.map((c) => (
          <li key={c.id}>
            <button
              type="button"
              dir="auto"
              aria-current={c.id === current}
              onClick={() => onOpen(c.id)}
            >
              {c.title}
              <span className="hint" style={{ display: "block" }}>
                {formatDate(c.updated_at)}
              </span>
            </button>
            <Button
              size="sm"
              variant="ghost"
              disabled={remove.isPending}
              onClick={() => remove.mutate(c.id)}
            >
              Delete<span className="sr-only"> {c.title}</span>
            </Button>
          </li>
        ))}
      </ul>
      {remove.error && (
        <p className="error-message" role="alert">
          {remove.error.message}
        </p>
      )}
      {all ? (
        <div className="notice is-due">
          <p>Delete all conversations? This cannot be undone.</p>
          <div className="actions">
            <Button
              size="sm"
              variant="destructive"
              disabled={remove.isPending}
              onClick={() => remove.mutate(null)}
            >
              Delete all
            </Button>
            <Button size="sm" variant="outline" onClick={() => setAll(false)}>
              Keep
            </Button>
          </div>
        </div>
      ) : (
        <div>
          <button type="button" className="link-button" onClick={() => setAll(true)}>
            Delete all conversations
          </button>
        </div>
      )}
    </>
  );
}

function OptionsPanel({
  settings,
  change,
  options,
}: {
  settings: Settings;
  change: (next: Partial<Settings>) => void;
  options?: Options;
}) {
  const support = useQuery({
    queryKey: ["on-device-support"],
    queryFn: onDeviceSupport,
    staleTime: Infinity,
  });
  const device = settings.writer === "device",
    hosted = settings.writer === "hosted" && !!options?.hosted;
  return (
    <>
      <section className="field">
        <label className="check">
          <input
            type="checkbox"
            checked={settings.profile}
            onChange={(e) => change({ profile: e.target.checked })}
          />
          Use my profile and CV
        </label>
        <p className="hint">
          Compares rules with your grades, language score, age and nationality.
          {!(hosted && settings.shareProfile) &&
            " This happens on ScholarAI’s server and is not sent to an AI company."}
        </p>
      </section>
      {options?.hosted && (
        <section className="field">
          <label className="check">
            <input
              type="checkbox"
              checked={hosted}
              onChange={(e) => change({ writer: e.target.checked ? "hosted" : "none" })}
            />
            More natural wording
          </label>
          <p className="hint">
            Sends your question and the official text we found to {options.hosted_provider}, which
            rewrites the answer. Your account details are not sent.
          </p>
          {hosted && settings.profile && (
            <>
              <label className="check">
                <input
                  type="checkbox"
                  checked={settings.shareProfile}
                  onChange={(e) => change({ shareProfile: e.target.checked })}
                />
                Also for answers that use my profile
              </label>
              <p className="hint">
                Those answers contain values such as your GPA, so they are sent too. Your files
                never are.
              </p>
            </>
          )}
        </section>
      )}
      <More title="Advanced" open={device}>
        {options?.device_model && (
          <>
            <label className="check">
              <input
                type="checkbox"
                checked={device}
                disabled={!support.data?.ok && !device}
                onChange={(e) => {
                  change({ writer: e.target.checked ? "device" : "none" });
                  if (!e.target.checked) void unloadModel();
                }}
              />
              Rewrite answers with AI on this device
            </label>
            <p className="hint">
              {support.data && !support.data.ok
                ? `Not available here. ${support.data.reason} You do not need it to get answers.`
                : "Downloads about 900 MB once and needs a recent computer or phone. Use Wi-Fi. The rewriting stays on your device."}
            </p>
          </>
        )}
        <p>
          <Link href="/lab">AI Lab</Link> has the model, search and test settings.
        </p>
      </More>
    </>
  );
}
