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
  /** Megabytes downloaded so far, while files are fetched. */
  megabytes?: number;
};

const CONSENT_KEY = "scholarai-on-device-ai";
export const MODEL_BYTES = 880_062_168; // one q4f16_1 model (both variants have the same size)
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

/** "Fetching param cache[3/30]: 123MB fetched. 14% completed" → 129 (WebLLM counts in MiB). */
export function fetchedMegabytes(text: string): number | undefined {
  const found = /Fetching param.*?(\d+)MB fetched/.exec(text);
  return found ? Math.round(Number(found[1]) * 1.048576) : undefined;
}

async function ensureModel(model: BrowserModel) {
  const webllm = await import("@mlc-ai/web-llm");
  models.set(model.model_id, model);
  const config = appConfig();
  if (!engine) {
    worker = new Worker(new URL("./webllm.worker.ts", import.meta.url), { type: "module" });
    engine = new webllm.WebWorkerMLCEngine(worker, {
      appConfig: config,
      initProgressCallback: (p) =>
        setState({
          phase: "loading",
          text: p.text,
          progress: Math.round(p.progress * 100),
          megabytes: fetchedMegabytes(p.text),
        }),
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

// ---------------------------------------------------------------- the Assistant page
// The Assistant answers without a model. These functions run only after the student has chosen a
// model and pressed Download, so asking a question can never start a download.

/** Everything a device needs to rewrite answers; `reason` is shown to the student as it is. */
export async function writingSupport(): Promise<{ ok: boolean; reason?: string }> {
  const memory = (navigator as NavigatorWithGpu).deviceMemory;
  if (memory && memory < 4)
    return { ok: false, reason: "This device does not have enough memory." };
  const support = await onDeviceSupport();
  return support.ok
    ? { ok: true }
    : { ok: false, reason: "This browser or graphics chip cannot run the AI model." };
}

export async function isDownloaded(model: BrowserModel): Promise<boolean> {
  try {
    const webllm = await import("@mlc-ai/web-llm");
    models.set(model.model_id, model);
    return await webllm.hasModelInCache(model.model_id, appConfig());
  } catch {
    return false;
  }
}

/** Downloads and prepares a model. Aborting keeps the finished parts, so a retry continues. */
export async function downloadModel(model: BrowserModel, signal: AbortSignal): Promise<void> {
  let cancel = () => {};
  const cancelled = new Promise<never>((_, reject) => {
    cancel = () => {
      stopWorker();
      reject(new DOMException("Cancelled", "AbortError"));
    };
  });
  signal.addEventListener("abort", cancel, { once: true });
  try {
    await Promise.race([ensureModel(model), cancelled]);
  } catch (cause) {
    if (signal.aborted) throw new DOMException("Cancelled", "AbortError");
    throw onDeviceError(cause);
  } finally {
    signal.removeEventListener("abort", cancel);
    setState({ phase: "idle", text: "" });
  }
}

let worker: Worker | null = null;
/** Ends a running download and frees the memory of a loaded model. */
export function stopWorker() {
  worker?.terminate();
  worker = null;
  engine = null;
  loaded = null;
}

export async function removeModel(model: BrowserModel): Promise<void> {
  if (loaded === model.model_id) stopWorker();
  const webllm = await import("@mlc-ai/web-llm");
  models.set(model.model_id, model);
  await webllm.deleteModelAllInfoInCache(model.model_id, appConfig());
}

/** Where a text starts to repeat itself, or -1. Small models sometimes fall into a loop. */
export function repetitionStart(text: string): number {
  const seen = new Set<string>();
  for (const part of text.matchAll(/[^.!?؟\n]+[.!?؟\n]+/g)) {
    const key = part[0]
      .replace(/\[\d+\]/g, "")
      .replace(/[\s\p{P}]+/gu, " ")
      .trim()
      .toLowerCase();
    if (key.length > 24 && seen.has(key)) return part.index;
    seen.add(key);
  }
  // A loop without full stops: the same eight words for the third time.
  const words = [...text.matchAll(/\S+/g)];
  const places = new Map<string, number[]>();
  for (let i = 0; i + 8 <= words.length; i += 1) {
    const key = words
      .slice(i, i + 8)
      .map((w) => w[0].toLowerCase())
      .join(" ");
    const list = [...(places.get(key) || []), words[i].index];
    if (list.length === 3) return list[1];
    places.set(key, list);
  }
  return -1;
}

/** Streams a rewritten answer from a model that is already on this device. */
export async function writeOnDevice(
  model: BrowserModel,
  messages: { role: string; content: string }[],
  onText: (text: string) => void,
  signal: AbortSignal,
): Promise<string> {
  try {
    if (!(await isDownloaded(model)))
      throw new OnDeviceUnsupported("The AI model is no longer on this device.");
    if (signal.aborted) return "";
    await ensureModel(model);
    if (signal.aborted) return "";
    setState({ phase: "generating", text: "" });
    const stop = () => void engine?.interruptGenerate();
    signal.addEventListener("abort", stop, { once: true });
    let text = "";
    try {
      const chunks = await engine!.chat.completions.create({
        messages: messages as never,
        temperature: 0,
        repetition_penalty: 1.05,
        max_tokens: 320,
        stream: true,
      });
      for await (const chunk of chunks) {
        text += chunk.choices[0]?.delta?.content || "";
        const loop = repetitionStart(text);
        if (loop >= 0) {
          text = text.slice(0, loop).trimEnd();
          onText(text);
          stop();
          break;
        }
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
