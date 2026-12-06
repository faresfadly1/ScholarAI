"use client";
import { useEffect, useState } from "react";
import { Cpu, LoaderCircle } from "lucide-react";
import {
  getBrowserLlmState,
  giveOnDeviceConsent,
  OnDeviceConsentRequired,
  OnDeviceUnsupported,
  subscribeBrowserLlm,
} from "@/lib/browser-llm";
import { Button } from "./ui/button";

/** Live progress of the on-device model (download, GPU preparation, generation). */
export function OnDeviceStatus() {
  const [s, setS] = useState(getBrowserLlmState());
  useEffect(() => subscribeBrowserLlm(setS), []);
  if (s.phase === "idle" || s.phase === "error") return null;
  return (
    <p className="muted pending-line" role="status" aria-live="polite">
      <LoaderCircle size={15} className="spin" /> {s.text}
      {s.phase === "loading" && typeof s.progress === "number" ? ` (${s.progress}%)` : ""}
    </p>
  );
}

/** Shown when an answer needs the on-device model and the visitor has not enabled it yet. */
export function OnDeviceGate({ error, onEnable }: { error: unknown; onEnable: () => void }) {
  if (error instanceof OnDeviceUnsupported)
    return (
      <div className="state" role="alert">
        <Cpu size={26} />
        <h3>This device cannot run the ScholarAI model</h3>
        <p>{error.message}</p>
        <p className="field-hint">
          Retrieval, evidence, catalog data and the rule-based eligibility check still work; only
          the generated explanation needs WebGPU.
        </p>
      </div>
    );
  if (!(error instanceof OnDeviceConsentRequired)) return null;
  return (
    <div className="state">
      <Cpu size={26} />
      <h3>Generate answers on your device</h3>
      <p>
        ScholarAI runs its language models (Qwen2.5-1.5B: base, and the course&apos;s QLoRA
        fine-tuned checkpoint) in your browser with WebGPU, so the service stays free and your
        question is not sent to an AI company. The first answer downloads about 0.9 GB per model
        from Hugging Face; your browser then keeps it for later visits.
      </p>
      <p className="field-hint">
        Works in current Chrome or Edge on a computer, Chrome on Android and Safari 26. Use Wi-Fi on
        mobile. Retrieval, reranking and answer verification run on ScholarAI&apos;s server.
      </p>
      <Button
        onClick={() => {
          giveOnDeviceConsent();
          onEnable();
        }}
      >
        Enable on-device AI and answer
      </Button>
    </div>
  );
}
