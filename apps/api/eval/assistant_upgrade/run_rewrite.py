"""How well a model on the student's device rewords checked answers (development questions only):

python -m eval.assistant_upgrade.run_rewrite base|finetuned|small [limit]

Uses ml/webllm_bridge.py, so the model runs in a browser exactly as it does for a student. "small" is
the published Qwen2.5-0.5B-Instruct (290 MB instead of 880 MB). A draft that ``writer.problems``
rejects is never shown as the answer.
"""

import json
import sys
import time
from datetime import date
from pathlib import Path

import httpx

from app.assistant import writer
from app.assistant.engine import compose
from app.db.session import SessionLocal
from app.genai.profiles import eligibility_profile, target_level
from eval.assistant_upgrade.score import repeats

HERE = Path(__file__).parent
SMALL = {
    "url": "https://huggingface.co/mlc-ai/Qwen2.5-0.5B-Instruct-q4f16_1-MLC",
    "model_id": "Qwen2.5-0.5B-Instruct-q4f16_1-MLC",
    "model_lib": "https://raw.githubusercontent.com/mlc-ai/binary-mlc-llm-libs/main/web-llm-models/"
    "v0_2_87/base/Qwen2-0.5B-Instruct-q4f16_1_cs1k-webgpu.wasm",
}


def main():
    which = sys.argv[1]
    limit = int(sys.argv[2]) if len(sys.argv) > 2 else 40
    from eval.assistant_upgrade.dev_cases import CASES

    cases = list(CASES)
    for name in ("holdout", "final"):
        cases += json.loads((HERE / f"{name}.json").read_text())["cases"]
    work = []
    with SessionLocal() as db:
        for case in cases:
            context = compose(db, case["after"])["context"] if case["after"] else None
            answer = compose(
                db, case["question"], context=context, today=date(2026, 12, 29),
                profile=eligibility_profile(case["profile"]) if case["profile"] else None,
                target_level=target_level(case["profile"]),
            )  # fmt: skip
            if writer.may_reword(case["question"], answer):
                work.append((case, answer))
    step = max(1, len(work) // limit)
    work = work[::step][:limit]
    path, out = HERE / "results" / f"rewrite-{which}.json", []
    for case, answer in work:
        body = {
            "messages": writer.messages(case["question"], answer),
            "max_tokens": 320,
            "temperature": 0,
            "repetition_penalty": 1.05,
            **({"webllm_model": SMALL} if which == "small" else {}),
        }
        variant = "base" if which == "small" else which
        started = time.perf_counter()
        res = httpx.post(
            f"http://127.0.0.1:8095/{variant}/v1/chat/completions", json=body, timeout=600
        ).json()
        seconds = round(time.perf_counter() - started, 1)
        raw = res["choices"][0]["message"]["content"]
        final = writer.finish(raw, answer)
        problems = writer.problems(final, answer, case["question"])
        out.append(
            {"id": case["id"], "lang": answer["lang"], "seconds": seconds, "tokens": res["usage"],
             "accepted": not problems, "problems": problems, "raw_repeats": repeats(raw),
             "question": case["question"], "answer": answer["text"], "raw": raw, "final": final}
        )  # fmt: skip
        path.write_text(json.dumps(out, ensure_ascii=False, indent=1))
        print(case["id"], seconds, "ok" if not problems else problems, flush=True)
    ok = sum(o["accepted"] for o in out)
    print(f"{which}: accepted {ok}/{len(out)}, repeated {sum(o['raw_repeats'] for o in out)}")


if __name__ == "__main__":
    main()
