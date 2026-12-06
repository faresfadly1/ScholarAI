// Runs WebLLM (WebGPU) off the main thread so the page stays responsive while a model downloads,
// compiles its GPU kernels and generates.
import { WebWorkerMLCEngineHandler } from "@mlc-ai/web-llm";

const handler = new WebWorkerMLCEngineHandler();
self.onmessage = (message: MessageEvent) => handler.onmessage(message);
