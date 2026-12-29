"use client";
import { useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { LoaderCircle } from "lucide-react";
import { api } from "@/lib/api";
import { uploadDocument } from "@/lib/uploads";
import { formatDate, label } from "@/lib/utils";
import type { Document, Fact } from "@/types";
import { ProfileHeader } from "./profile-nav";
import { Button } from "./ui/button";
import { ErrorState, Loading, Modal } from "./ui/common";

export const documentTypes = [
  "CV",
  "Transcript",
  "Diploma",
  "Enrollment certificate",
  "Graduation certificate",
  "TOEFL certificate",
  "IELTS certificate",
  "GRE certificate",
  "GMAT certificate",
  "Recommendation letter",
  "Statement of Purpose",
  "Research paper",
  "Passport",
  "Scholarship guide",
  "Other",
];
const MAX_MB = process.env.NEXT_PUBLIC_FREE_DEPLOYMENT_MODE === "true" ? 4 : 15;

export function DocumentsPage() {
  const client = useQueryClient(),
    input = useRef<HTMLInputElement>(null);
  const [chosen, setType] = useState<string | null>(null),
    [selected, setSelected] = useState<string | null>(null),
    [removing, setRemoving] = useState<Document | null>(null);
  const q = useQuery({
    queryKey: ["documents"],
    queryFn: () => api<Document[]>("/documents"),
    // Ask again only while something is being read.
    refetchInterval: (query) =>
      query.state.data?.some((d) => d.status === "Processing") ? 2500 : false,
  });
  const refresh = () => {
    client.invalidateQueries({ queryKey: ["documents"] });
    client.invalidateQueries({ queryKey: ["applications"] });
  };
  const docs = q.data || [];
  const hasCv = docs.some((d) => d.document_type === "CV" && d.status !== "Failed");
  const type = chosen || (hasCv ? "Transcript" : "CV");
  const upload = useMutation({
    mutationFn: (file: File) => uploadDocument(file, type),
    onSuccess: () => {
      setType(null);
      refresh();
    },
  });
  const remove = useMutation({
    mutationFn: (id: string) => api(`/documents/${id}`, { method: "DELETE" }),
    onSuccess: () => {
      setRemoving(null);
      refresh();
    },
  });
  const reprocess = useMutation({
    mutationFn: (id: string) => api(`/documents/${id}/reprocess`, { method: "POST" }),
    onSuccess: refresh,
  });
  const error = upload.error || reprocess.error;
  return (
    <>
      <ProfileHeader />
      <section
        className="dropzone"
        aria-label="Add a document"
        onDragOver={(e) => e.preventDefault()}
        onDrop={(e) => {
          e.preventDefault();
          if (e.dataTransfer.files[0]) upload.mutate(e.dataTransfer.files[0]);
        }}
      >
        <h2>{hasCv || q.isLoading ? "Add a document" : "Start with your CV"}</h2>
        <div className="dropzone-row">
          <label className="field">
            This file is my
            <select value={type} onChange={(e) => setType(e.target.value)}>
              {documentTypes.map((t) => (
                <option key={t}>{t}</option>
              ))}
            </select>
          </label>
          <Button disabled={upload.isPending} onClick={() => input.current?.click()}>
            {upload.isPending ? "Uploading…" : "Choose file"}
          </Button>
          <input
            ref={input}
            type="file"
            aria-label="File"
            tabIndex={-1}
            accept=".pdf,.docx,.png,.jpg,.jpeg"
            className="sr-only"
            onChange={(e) => {
              if (e.target.files?.[0]) upload.mutate(e.target.files[0]);
              e.target.value = "";
            }}
          />
        </div>
        <p className="hint">
          PDF, Word or photo, up to {MAX_MB} MB. Only you can open your files, and you can delete
          them at any time.
        </p>
      </section>
      {error && (
        <p className="error-message" role="alert">
          {error.message}
        </p>
      )}
      {q.isLoading ? (
        <Loading />
      ) : q.error ? (
        <ErrorState error={q.error} retry={() => q.refetch()} />
      ) : (
        docs.length > 0 && (
          <section aria-label="My documents">
            <ul aria-live="polite">
              {docs.map((d) => (
                <li className="doc" key={d.id}>
                  <div>
                    <h3 className="wrap">{d.document_type}</h3>
                    <p className="muted wrap">
                      {d.filename}, added {formatDate(d.created_at)}
                    </p>
                    {d.status === "Processing" && (
                      <p className="muted">
                        <LoaderCircle size={16} className="spin" aria-hidden /> Reading…
                      </p>
                    )}
                    {d.status === "Failed" && (
                      <p className="tone-bad">{d.error || "This file could not be read."}</p>
                    )}
                  </div>
                  <div className="actions">
                    {d.status === "Failed" ? (
                      <Button
                        size="sm"
                        variant="outline"
                        disabled={reprocess.isPending}
                        onClick={() => reprocess.mutate(d.id)}
                      >
                        Try again
                      </Button>
                    ) : (
                      d.status === "Processed" && (
                        <Button size="sm" variant="outline" onClick={() => setSelected(d.id)}>
                          Check what we read
                          <span className="sr-only"> in {d.filename}</span>
                        </Button>
                      )
                    )}
                    <Button asChild size="sm" variant="ghost">
                      <a href={`/api/documents/${d.id}/download`}>
                        Download<span className="sr-only"> {d.filename}</span>
                      </a>
                    </Button>
                    <Button size="sm" variant="ghost" onClick={() => setRemoving(d)}>
                      Delete<span className="sr-only"> {d.filename}</span>
                    </Button>
                  </div>
                </li>
              ))}
            </ul>
          </section>
        )
      )}
      <Modal
        side
        open={!!selected}
        onOpenChange={(open) => !open && setSelected(null)}
        title="What we read"
        description="Correct anything that is wrong. Your next eligibility check uses the corrected value."
      >
        {selected && <DocumentReview id={selected} />}
      </Modal>
      <Modal
        open={!!removing}
        onOpenChange={(open) => !open && setRemoving(null)}
        title="Delete this document?"
        description="The file and everything read from it are deleted. Results you already have stay until you delete them."
      >
        <p className="wrap">{removing?.filename}</p>
        {remove.error && (
          <p className="error-message" role="alert">
            {remove.error.message}
          </p>
        )}
        <div className="actions">
          <Button
            variant="destructive"
            disabled={remove.isPending}
            onClick={() => removing && remove.mutate(removing.id)}
          >
            Delete
          </Button>
          <Button variant="outline" onClick={() => setRemoving(null)}>
            Keep
          </Button>
        </div>
      </Modal>
    </>
  );
}

function DocumentReview({ id }: { id: string }) {
  const q = useQuery({
    queryKey: ["document", id],
    queryFn: () => api<Document>(`/documents/${id}`),
  });
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorState error={q.error} retry={() => q.refetch()} />;
  const warnings = q.data?.extraction.warnings;
  return (
    <>
      {Array.isArray(warnings) &&
        warnings.map((w, i) => (
          <p key={i} className="notice is-due">
            {String(w)}
          </p>
        ))}
      {q.data?.facts?.length ? (
        q.data.facts.map((f) => <FactEditor key={f.id} fact={f} documentId={id} />)
      ) : (
        <p>
          Nothing could be read from this file. If it is a scan, try a sharper photo or the original
          PDF.
        </p>
      )}
    </>
  );
}

function FactEditor({ fact, documentId }: { fact: Fact; documentId: string }) {
  const client = useQueryClient();
  const [value, setValue] = useState(String(fact.value));
  const save = useMutation({
    mutationFn: () =>
      api(`/documents/${documentId}/facts/${fact.id}`, {
        method: "PATCH",
        body: JSON.stringify({ value }),
      }),
    onSuccess: () => client.invalidateQueries({ queryKey: ["document", documentId] }),
  });
  const changed = value !== String(fact.value);
  return (
    <form
      className="field"
      onSubmit={(e) => {
        e.preventDefault();
        save.mutate();
      }}
    >
      <label htmlFor={`fact-${fact.id}`}>{label(fact.key)}</label>
      <div className="inline-edit">
        <input id={`fact-${fact.id}`} value={value} onChange={(e) => setValue(e.target.value)} />
        <Button
          size="sm"
          variant="outline"
          type="submit"
          disabled={save.isPending || (fact.verified && !changed)}
        >
          {changed ? "Save" : fact.verified ? "Confirmed" : "Correct"}
        </Button>
      </div>
      <span className="hint">
        {!fact.verified && fact.confidence < 0.7 && <strong>Please check this one. </strong>}
        Page {fact.page}: “{fact.snippet}”
        {fact.corrected_at && ` We first read ${String(fact.original_value)}.`}
      </span>
      {save.error && (
        <span className="field-error" role="alert">
          {save.error.message}
        </span>
      )}
    </form>
  );
}
