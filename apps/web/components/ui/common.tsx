"use client";
import { LoaderCircle, X } from "lucide-react";
import * as DialogPrimitive from "@radix-ui/react-dialog";
import { Button } from "./button";
import { label } from "@/lib/utils";

const GOOD = ["SATISFIED", "Processed", "Ready", "Completed", "eligible"];
const BAD = ["NOT_SATISFIED", "Failed", "Critical", "not_eligible"];
export function Badge({ status = "", children }: { status?: string; children?: React.ReactNode }) {
  const tone = GOOD.includes(status) ? "green" : BAD.includes(status) ? "red" : "amber";
  return <span className={`badge badge-${tone}`}>{children || label(status)}</span>;
}
export function Loading({ text = "Loading…" }: { text?: string }) {
  return (
    <div className="loading" role="status">
      <LoaderCircle className="spin" size={22} aria-hidden />
      {text}
    </div>
  );
}
export function ErrorState({ error, retry }: { error: Error | null; retry?: () => void }) {
  return (
    <div className="state" role="alert">
      <h2>This could not be loaded</h2>
      <p>{error?.message || "Check your connection and try again."}</p>
      {retry && (
        <Button variant="outline" onClick={retry}>
          Try again
        </Button>
      )}
    </div>
  );
}
export function Empty({
  title,
  description,
  children,
}: {
  title: string;
  description?: string;
  children?: React.ReactNode;
}) {
  return (
    <div className="state">
      <h2>{title}</h2>
      {description && <p>{description}</p>}
      {children}
    </div>
  );
}
export function PageHeader({
  title,
  description,
  before,
  children,
}: {
  title: string;
  description?: React.ReactNode;
  before?: React.ReactNode;
  children?: React.ReactNode;
}) {
  return (
    <div className="page-head">
      <div>
        {before}
        <h1>{title}</h1>
        {description && <p>{description}</p>}
      </div>
      {children && <div className="actions">{children}</div>}
    </div>
  );
}
export function Disclaimer() {
  return (
    <p className="hint">
      The Fit Score shows how well your evidence matches the published requirements. It is not a
      chance of admission.
    </p>
  );
}
export function More({
  title,
  open,
  children,
  onOpen,
}: {
  title: React.ReactNode;
  open?: boolean;
  children: React.ReactNode;
  onOpen?: () => void;
}) {
  return (
    <details
      className="more"
      open={open}
      onToggle={(e) => {
        if (e.currentTarget.open) onOpen?.();
      }}
    >
      <summary>{title}</summary>
      <div className="more-body">{children}</div>
    </details>
  );
}
export function Modal({
  open,
  onOpenChange,
  title,
  description,
  side = false,
  children,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  title: string;
  description?: string;
  /** Slide-over panel instead of a centred dialog. */
  side?: boolean;
  children: React.ReactNode;
}) {
  return (
    <DialogPrimitive.Root open={open} onOpenChange={onOpenChange}>
      <DialogPrimitive.Portal>
        <DialogPrimitive.Overlay className="modal-overlay" />
        <DialogPrimitive.Content
          className={side ? "sheet" : "modal"}
          {...(description ? {} : { "aria-describedby": undefined })}
        >
          <div className="modal-head">
            <DialogPrimitive.Title asChild>
              <h2>{title}</h2>
            </DialogPrimitive.Title>
            <DialogPrimitive.Close asChild>
              <Button variant="ghost" size="icon" aria-label="Close">
                <X size={20} />
              </Button>
            </DialogPrimitive.Close>
          </div>
          {description && (
            <DialogPrimitive.Description className="muted">
              {description}
            </DialogPrimitive.Description>
          )}
          {children}
        </DialogPrimitive.Content>
      </DialogPrimitive.Portal>
    </DialogPrimitive.Root>
  );
}
