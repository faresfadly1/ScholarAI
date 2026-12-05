"""Inference parity: MLX base vs MLX + adapter vs exported GGUF (fused adapter) on identical prompts.

    ml/.venv/bin/python ml/gguf_parity.py --n 12 --gguf-url http://127.0.0.1:8090/v1 \
        --out apps/api/eval/results/gguf_parity_<variant>.json

Prompts: the first N examples of the frozen E7d independent set (assessment use only; nothing is
selected on it). Decoding: temperature 0, max_tokens 500, identical messages. For each prompt we
record each output, whether it parses as the ScholarAI JSON schema, its cited source ids, and
whether the GGUF output matches the MLX adapter output exactly / on the cited ids, and differs
from the MLX base output — the evidence that the learned adaptation survived export.
"""

import argparse
import json
import re
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "ml/data_independent_test/test.jsonl"
KEYS = {"answer", "key_facts", "missing_information", "conflicts", "next_steps",
        "insufficient_evidence"}


def chat(url, messages, model, adapter=None):
    body = {"model": model, "messages": messages, "temperature": 0, "max_tokens": 500}
    if adapter:
        body["adapters"] = adapter
    t = time.perf_counter()
    r = httpx.post(f"{url}/chat/completions", json=body, timeout=300)
    r.raise_for_status()
    data = r.json()
    return data["choices"][0]["message"]["content"], round((time.perf_counter() - t) * 1000), data.get("usage", {})


def parse(text):
    m = re.search(r"\{.*\}", text, re.S)
    try:
        obj = json.loads(m.group(0)) if m else None
    except json.JSONDecodeError:
        obj = None
    return obj if isinstance(obj, dict) and KEYS <= set(obj) else None


def cites(text):
    return sorted(set(re.findall(r"\b[SDA]\d+\b", text)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=12)
    ap.add_argument("--mlx-url", default="http://127.0.0.1:8088/v1")
    ap.add_argument("--mlx-model", default="mlx-community/Qwen2.5-1.5B-Instruct-4bit")
    ap.add_argument("--adapter", default=str(ROOT / "ml/adapters/scholarai-qlora-checkpoint-500"))
    ap.add_argument("--gguf-url", required=True)
    ap.add_argument("--gguf-label", required=True)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    examples = [json.loads(x) for x in DATA.read_text().splitlines()][: args.n]
    rows = []
    for i, ex in enumerate(examples):
        msgs = ex["messages"][:-1]
        base, tb, _ = chat(args.mlx_url, msgs, args.mlx_model)
        adapted, ta, _ = chat(args.mlx_url, msgs, args.mlx_model, args.adapter)
        gguf, tg, usage = chat(args.gguf_url, msgs, "gguf")
        rows.append({
            "index": i,
            "mlx_base": base, "mlx_adapter": adapted, "gguf": gguf,
            "latency_ms": {"mlx_base": tb, "mlx_adapter": ta, "gguf": tg},
            "gguf_usage": usage,
            "schema_valid": {"mlx_base": parse(base) is not None,
                             "mlx_adapter": parse(adapted) is not None, "gguf": parse(gguf) is not None},
            "gguf_equals_adapter": gguf.strip() == adapted.strip(),
            "gguf_same_citations_as_adapter": cites(gguf) == cites(adapted),
            "gguf_equals_base": gguf.strip() == base.strip(),
            "adapter_differs_from_base": adapted.strip() != base.strip(),
        })
        print(i, rows[-1]["gguf_equals_adapter"], rows[-1]["gguf_same_citations_as_adapter"], flush=True)
    n = len(rows)
    summary = {
        "gguf": args.gguf_label, "n": n,
        "schema_valid": {k: sum(r["schema_valid"][k] for r in rows) for k in ("mlx_base", "mlx_adapter", "gguf")},
        "gguf_identical_to_adapter": sum(r["gguf_equals_adapter"] for r in rows),
        "gguf_same_citations_as_adapter": sum(r["gguf_same_citations_as_adapter"] for r in rows),
        "gguf_identical_to_base": sum(r["gguf_equals_base"] for r in rows),
        "adapter_differs_from_base": sum(r["adapter_differs_from_base"] for r in rows),
        "mean_latency_ms": {k: round(sum(r["latency_ms"][k] for r in rows) / n) for k in ("mlx_base", "mlx_adapter", "gguf")},
    }
    args.out.write_text(json.dumps({"summary": summary, "rows": rows}, indent=1, ensure_ascii=False))
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
