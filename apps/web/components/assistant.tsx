"use client";
import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api";
import type { ChatMessage } from "@/types";
import { Button } from "./ui/button";
import { ErrorState, Loading } from "./ui/common";

const SUGGESTIONS = ["What documents am I missing?", "What should I improve first?"];
/** Questions about one saved result, answered from its own evidence. */
export function Questions({ analysisId }: { analysisId: string }) {
  const client = useQueryClient(),
    [message, setMessage] = useState("");
  const q = useQuery({
    queryKey: ["chat", analysisId],
    queryFn: () => api<ChatMessage[]>(`/analyses/${analysisId}/chat`),
    refetchInterval: (query) =>
      query.state.data?.some((m) => m.data.status === "Processing") ? 1500 : false,
  });
  const send = useMutation({
    mutationFn: (text: string) =>
      api(`/analyses/${analysisId}/chat`, {
        method: "POST",
        body: JSON.stringify({ message: text }),
      }),
    onSuccess: () => {
      setMessage("");
      client.invalidateQueries({ queryKey: ["chat", analysisId] });
    },
  });
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorState error={q.error} retry={() => q.refetch()} />;
  return (
    <>
      <div className="section" aria-live="polite">
        {q.data?.map((m) => (
          <div className="turn" key={m.id}>
            <p className="turn-q">{m.data.question}</p>
            <div className="turn-a">
              {m.data.status === "Processing" ? (
                <p className="muted">Looking at your result…</p>
              ) : (
                <p style={{ whiteSpace: "pre-wrap" }}>{m.data.answer}</p>
              )}
              {!!m.data.sources?.length && (
                <details className="sources">
                  <summary>
                    {m.data.sources.length} {m.data.sources.length === 1 ? "source" : "sources"}
                  </summary>
                  <ol>
                    {m.data.sources.map((s, i) => (
                      <li key={s.id}>
                        <span className="cite">{i + 1}</span>
                        <div>
                          <strong>{s.title}</strong>
                          <blockquote>{s.requirement || s.text}</blockquote>
                          {s.evidence?.map((e, j) => (
                            <p key={j} className="hint">
                              {e.source}
                              {e.page ? `, page ${e.page}` : ""}: {e.snippet}
                            </p>
                          ))}
                        </div>
                      </li>
                    ))}
                  </ol>
                </details>
              )}
            </div>
          </div>
        ))}
      </div>
      {!q.data?.length && (
        <div className="chips">
          {SUGGESTIONS.map((s) => (
            <button
              key={s}
              className="chip"
              onClick={() => send.mutate(s)}
              disabled={send.isPending}
            >
              {s}
            </button>
          ))}
        </div>
      )}
      {send.error && (
        <p className="error-message" role="alert">
          {send.error.message}
        </p>
      )}
      <form
        className="search"
        onSubmit={(e) => {
          e.preventDefault();
          if (message.trim()) send.mutate(message);
        }}
      >
        <input
          aria-label="Question about this result"
          value={message}
          onChange={(e) => setMessage(e.target.value)}
          maxLength={2000}
          placeholder="Ask about this result"
        />
        <Button type="submit" disabled={send.isPending || !message.trim()}>
          Ask
        </Button>
      </form>
    </>
  );
}
