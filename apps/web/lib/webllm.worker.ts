// Runs WebLLM (WebGPU) off the main thread so the page stays responsive while a model downloads,
// compiles its GPU kernels and generates.
import { WebWorkerMLCEngineHandler } from "@mlc-ai/web-llm";

const handler = new WebWorkerMLCEngineHandler();
self.onmessage = (message: MessageEvent) => handler.onmessage(message);

// WebLLM keeps the model in the browser's Cache storage. Without "no-store" the browser keeps a
// second copy of all 880 MB in its page cache, which "Remove from this device" cannot delete.
const add = Cache.prototype.add;
Cache.prototype.add = function (request) {
  return add.call(this, new Request(request, { cache: "no-store" }));
};
