"""Local measurement bridge: an OpenAI-compatible endpoint whose completions are produced by WebLLM
running on WebGPU in a real browser tab, so the existing parity/evaluation harnesses
(``ml/gguf_parity.py``, …) can measure the browser runtime unchanged.

    apps/api/.venv/bin/python ml/webllm_bridge.py --models ~/dev/scholarai-mlc/out \
        --libs ~/dev/scholarai-mlc/libs --port 8095
    # open http://127.0.0.1:8095/ in a WebGPU browser, then e.g.
    apps/api/.venv/bin/python ml/gguf_parity.py --gguf-url http://127.0.0.1:8095/finetuned/v1 ...

``/{variant}/v1/chat/completions`` queues a job for the page (variant = base | finetuned); the page
long-polls ``/jobs/next``, runs ``engine.chat.completions.create`` with the request's own
temperature / max_tokens, and posts the text, token usage, wall time and WebLLM's runtime stats.
Local measurement tool only: binds to 127.0.0.1 and serves nothing else.
"""

from __future__ import annotations

import argparse
import itertools
import json
import mimetypes
import queue
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BUNDLE = ROOT / "node_modules/@mlc-ai/web-llm/lib/index.js"
PAGE = Path(__file__).with_suffix(".html")
VARIANTS = {
    "base": "scholarai-qwen2.5-1.5b-base-q4f16_1-MLC",
    "finetuned": "scholarai-qwen2.5-1.5b-ckpt500-q4f16_1-MLC",
}
jobs: queue.Queue = queue.Queue()
results: dict[int, dict] = {}
done = threading.Condition()
ids = itertools.count(1)
log: list[dict] = []


def make_handler(models: Path, libs: Path):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):  # quiet
            pass

        def _send(self, code, body: bytes, ctype="application/json"):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _json(self, code, obj):
            self._send(code, json.dumps(obj).encode())

        def do_GET(self):
            p = self.path.split("?")[0]
            if p == "/":
                return self._send(200, PAGE.read_bytes(), "text/html; charset=utf-8")
            if p == "/webllm.js":
                return self._send(200, BUNDLE.read_bytes(), "text/javascript")
            if p == "/config.json":
                return self._json(200, {"variants": VARIANTS})
            if p == "/jobs/next":
                try:
                    job = jobs.get(timeout=25)
                except queue.Empty:
                    return self._send(204, b"")
                try:
                    return self._json(200, job)
                except OSError:  # the page's poll was dropped mid-handoff: keep the job
                    jobs.put(job)
                    raise
            if p == "/log":
                return self._json(200, log)
            if p == "/status":
                return self._json(
                    200, {"queued": jobs.qsize(), "results_waiting": len(results)}
                )
            if p.endswith("/v1/models"):
                return self._json(200, {"data": [{"id": v} for v in VARIANTS]})
            for prefix, base in (("/models/", models), ("/libs/", libs)):
                if p.startswith(prefix):
                    rel = p[len(prefix) :].replace("/resolve/main/", "/")
                    f = (base / rel).resolve()
                    if base.resolve() in f.parents and f.is_file():
                        ctype = (
                            mimetypes.guess_type(f.name)[0]
                            or "application/octet-stream"
                        )
                        if f.suffix == ".wasm":
                            ctype = "application/wasm"
                        return self._send(200, f.read_bytes(), ctype)
            self._send(404, b"{}")

        def do_POST(self):
            length = int(self.headers.get("Content-Length") or 0)
            body = json.loads(self.rfile.read(length) or b"{}")
            p = self.path
            if p.startswith("/jobs/"):
                job_id = int(p.rsplit("/", 1)[1])
                with done:
                    results[job_id] = body
                    done.notify_all()
                log.append(
                    {"job": job_id, **{k: v for k, v in body.items() if k != "text"}}
                )
                return self._json(200, {"ok": True})
            variant = p.strip("/").split("/")[0]
            if variant not in VARIANTS or not p.endswith("/chat/completions"):
                return self._json(404, {"error": "unknown variant"})
            job_id = next(ids)
            jobs.put(
                {
                    "id": job_id,
                    "model_id": VARIANTS[variant],
                    "messages": body["messages"],
                    "temperature": body.get("temperature", 0),
                    "max_tokens": body.get("max_tokens", 600),
                    "repetition_penalty": body.get("repetition_penalty", 1),
                    # optional: the exact model the ScholarAI API asked for (published HF revision)
                    "model": body.get("webllm_model"),
                }
            )
            with done:
                done.wait_for(lambda: job_id in results, timeout=900)
            res = results.pop(job_id, None)
            if not res or res.get("error"):
                return self._json(
                    502, {"error": (res or {}).get("error", "browser timeout")}
                )
            self._json(
                200,
                {
                    "choices": [
                        {"message": {"role": "assistant", "content": res["text"]}}
                    ],
                    "usage": res.get("usage") or {},
                    "webllm": {
                        k: v for k, v in res.items() if k not in ("text", "usage")
                    },
                },
            )

    return Handler


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--models", type=Path, required=True)
    ap.add_argument("--libs", type=Path, required=True)
    ap.add_argument("--port", type=int, default=8095)
    args = ap.parse_args()
    server = ThreadingHTTPServer(
        ("127.0.0.1", args.port), make_handler(args.models, args.libs)
    )
    print(f"bridge on http://127.0.0.1:{args.port}/", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
