"use client";
// On-device generation for the free public deployment (API backend "browser").
//
// The server retrieves, reranks, builds every prompt and verifies every answer. When an answer
// must be generated it replies {status: "generation_required", requests: [...]}; this module runs
// each request with WebLLM on WebGPU (the same base / checkpoint-500 models, q4f16_1) in a Web
// Worker, then repeats the API call with the outputs. Nothing generated here is trusted blindly:
// the server only accepts an output for a prompt it built itself and re-checks citations/numbers.
import type { AppConfig, WebWorkerMLCEngine } from "@mlc-ai/web-llm";
import { api } from "./api";

export type BrowserModel = {
  model_id: string;
  url: string;
  model_lib: string;
  model_lib_sri?: string;
  label: string;
};
export type GenerationRequest = {
  key: string;
  purpose: "answer" | "rewrite";
  variant: "base" | "finetuned";
  model: BrowserModel;
  messages: { role: string; content: string }[];
  max_tokens: number;
  temperature: number;
};
type GenerationRequired = { status: "generation_required"; requests: GenerationRequest[] };
type ClientGeneration = {
  key: string;
  text: string;
  runtime: Record<string, number | string | undefined>;
};

export type BrowserLlmState = {
  phase: "idle" | "loading" | "generating" | "error";
  text: string;
  progress?: number;
};

const CONSENT_KEY = "scholarai-on-device-ai";
const MODEL_BYTES = 880_062_168; // one q4f16_1 model (both variants have the same size)
let state: BrowserLlmState = { phase: "idle", text: "" };
const listeners = new Set<(s: BrowserLlmState) => void>();

function setState(next: BrowserLlmState) {
  state = next;
  listeners.forEach((fn) => fn(state));
}
export function getBrowserLlmState() {
  return state;
}
export function subscribeBrowserLlm(fn: (s: BrowserLlmState) => void) {
  listeners.add(fn);
  return () => {
    listeners.delete(fn);
  };
}

export class OnDeviceConsentRequired extends Error {
  constructor() {
    super("Enable on-device AI to generate this answer.");
  }
}
export class OnDeviceUnsupported extends Error {}

export function hasOnDeviceConsent() {
  try {
    return localStorage.getItem(CONSENT_KEY) === "1";
  } catch {
    return false;
  }
}
export function giveOnDeviceConsent() {
  try {
    localStorage.setItem(CONSENT_KEY, "1");
  } catch {
    /* private mode: consent lasts for this page only */
  }
  sessionConsent = true;
}
let sessionConsent = false;

/** WebLLM's worker rejects with plain strings; give the page an Error whose message can be shown. */
export function onDeviceError(error: unknown): Error {
  const raw = error instanceof Error ? error.message : typeof error === "string" ? error : "";
  const name = error instanceof Error ? error.name : "";
  if (/quota/i.test(`${name} ${raw}`))
    return new Error(
      "Your browser ran out of storage space for the AI model (about 0.9 GB). Private or incognito windows allow much less: open ScholarAI in a normal window, or free some space on this device, then ask again.",
    );
  if (error instanceof Error && raw) return error;
  return new Error(
    raw
      ? `The AI model could not run in this browser: ${raw}`
      : "The AI model could not run in this browser. Reload the page and try again.",
  );
}

type GpuAdapterLike = { features: Set<string>; info?: { vendor?: string; architecture?: string } };
type NavigatorWithGpu = Navigator & {
  gpu?: { requestAdapter(): Promise<GpuAdapterLike | null> };
  deviceMemory?: number;
};

/** Can this device run the q4f16_1 models? (WebGPU with 16-bit float shaders.) */
export async function onDeviceSupport(): Promise<{
  ok: boolean;
  reason?: string;
  adapter?: string;
}> {
  const nav = navigator as NavigatorWithGpu;
  if (!nav.gpu)
    return {
      ok: false,
      reason:
        "This browser does not offer WebGPU, which on-device answers need. Use a current Chrome or Edge on a computer, Chrome on Android, or Safari on iOS/macOS 26.",
    };
  const adapter = await nav.gpu.requestAdapter().catch(() => null);
  if (!adapter)
    return { ok: false, reason: "WebGPU is present but no compatible graphics adapter was found." };
  if (!adapter.features.has("shader-f16"))
    return {
      ok: false,
      reason:
        "This graphics adapter lacks 16-bit floating-point shader support (shader-f16), which the ScholarAI model build requires.",
    };
  const name = [adapter.info?.vendor, adapter.info?.architecture].filter(Boolean).join(" ");
  return { ok: true, adapter: name || "WebGPU adapter" };
}

let engine: WebWorkerMLCEngine | null = null;
let loaded: string | null = null;
const models = new Map<string, BrowserModel>();

function appConfig(): AppConfig {
  return {
    model_list: [...models.values()].map((m) => ({
      model: m.url,
      model_id: m.model_id,
      model_lib: m.model_lib,
      overrides: { context_window_size: 4096 },
      ...(m.model_lib_sri
        ? { integrity: { model_lib: m.model_lib_sri, onFailure: "error" as const } }
        : {}),
    })),
  };
}

async function ensureModel(model: BrowserModel) {
  const webllm = await import("@mlc-ai/web-llm");
  models.set(model.model_id, model);
  const config = appConfig();
  if (!engine) {
    const worker = new Worker(new URL("./webllm.worker.ts", import.meta.url), { type: "module" });
    engine = new webllm.WebWorkerMLCEngine(worker, {
      appConfig: config,
      initProgressCallback: (p) =>
        setState({ phase: "loading", text: p.text, progress: Math.round(p.progress * 100) }),
    });
  } else {
    engine.setAppConfig(config);
  }
  if (loaded === model.model_id) return;
  // Keep within the browser's storage quota: drop the other variant if it is cached and this one
  // is not and there is no room for both.
  const cached = await webllm.hasModelInCache(model.model_id, config).catch(() => false);
  if (!cached && navigator.storage?.estimate) {
    const { quota = 0, usage = 0 } = await navigator.storage.estimate();
    if (quota - usage < MODEL_BYTES * 1.1) {
      for (const other of models.keys())
        if (other !== model.model_id)
          await webllm.deleteModelAllInfoInCache(other, config).catch(() => undefined);
    }
  }
  setState({ phase: "loading", text: `Preparing ${model.label}…`, progress: 0 });
  await engine.reload(model.model_id);
  loaded = model.model_id;
}

async function runRequest(req: GenerationRequest, adapter?: string): Promise<ClientGeneration> {
  await ensureModel(req.model);
  setState({
    phase: "generating",
    text: `Generating on your device with the ${req.variant === "finetuned" ? "fine-tuned" : "base"} model…`,
  });
  const started = performance.now();
  const reply = await engine!.chat.completions.create({
    messages: req.messages as never,
    temperature: req.temperature,
    top_p: 1,
    repetition_penalty: 1,
    max_tokens: req.max_tokens,
  });
  const extra = (reply.usage as { extra?: Record<string, number> } | undefined)?.extra || {};
  return {
    key: req.key,
    text: reply.choices[0]?.message?.content || "",
    runtime: {
      latency_ms: Math.round(performance.now() - started),
      prompt_tokens: reply.usage?.prompt_tokens,
      completion_tokens: reply.usage?.completion_tokens,
      decode_tokens_per_s: extra.decode_tokens_per_s,
      prefill_tokens_per_s: extra.prefill_tokens_per_s,
      finish_reason: reply.choices[0]?.finish_reason || undefined,
      webgpu_adapter: adapter?.slice(0, 120),
    },
  };
}

/** Rewrites a finished answer on this device, piece by piece. Stops when the signal is aborted. */
export async function writeOnDevice(
  model: BrowserModel,
  messages: { role: string; content: string }[],
  onText: (text: string) => void,
  signal: AbortSignal,
): Promise<string> {
  try {
    const support = await onDeviceSupport();
    if (!support.ok) throw new OnDeviceUnsupported(support.reason);
    await ensureModel(model);
    if (signal.aborted) return "";
    setState({ phase: "generating", text: "Writing on your device…" });
    const stop = () => void engine?.interruptGenerate();
    signal.addEventListener("abort", stop, { once: true });
    let text = "";
    try {
      const chunks = await engine!.chat.completions.create({
        messages: messages as never,
        temperature: 0,
        max_tokens: 320,
        stream: true,
      });
      for await (const chunk of chunks) {
        text += chunk.choices[0]?.delta?.content || "";
        onText(text);
      }
    } finally {
      signal.removeEventListener("abort", stop);
    }
    return text;
  } catch (cause) {
    throw onDeviceError(cause);
  } finally {
    setState({ phase: "idle", text: "" });
  }
}
/** Frees the model's memory; the downloaded files stay for next time. */
export async function unloadModel() {
  await engine?.unload().catch(() => undefined);
  loaded = null;
}

function isRequired(body: unknown): body is GenerationRequired {
  return (
    typeof body === "object" &&
    body !== null &&
    (body as GenerationRequired).status === "generation_required"
  );
}

/**
 * POST to an AI endpoint; if the server asks for generations, run them on this device and repeat
 * the call with their outputs (a pending query rewrite needs one extra round).
 */
export async function apiWithOnDeviceGeneration<T>(path: string, body: object): Promise<T> {
  const generations: ClientGeneration[] = [];
  try {
    for (let round = 0; round < 4; round += 1) {
      const payload = generations.length ? { ...body, generations } : body;
      const res = await api<T | GenerationRequired>(path, {
        method: "POST",
        body: JSON.stringify(payload),
      });
      if (!isRequired(res)) return res as T;
      if (!hasOnDeviceConsent() && !sessionConsent) throw new OnDeviceConsentRequired();
      const support = await onDeviceSupport();
      if (!support.ok) throw new OnDeviceUnsupported(support.reason);
      // fewest model switches: base requests first, then fine-tuned
      const order = [...res.requests].sort((a, b) => a.variant.localeCompare(b.variant));
      for (const req of order) generations.push(await runRequest(req, support.adapter));
    }
    throw new Error("The answer could not be completed. Please retry.");
  } catch (cause) {
    const error = onDeviceError(cause);
    if (!(error instanceof OnDeviceConsentRequired))
      setState({ phase: "error", text: error.message });
    throw error;
  } finally {
    if (state.phase !== "error") setState({ phase: "idle", text: "" });
  }
}
