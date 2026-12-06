"""ScholarAI 2.0 deployment acceptance: functional, AI inference, security and timing checks
through the PUBLIC web origin (the same path a browser uses: Next.js → /api proxy → FastAPI).

    apps/api/.venv/bin/python scripts/acceptance_2_0.py https://scholarai-indol.vercel.app \
        --out docs/deployment/acceptance/production-<date>.json

A new synthetic account (`acceptance-<timestamp>@example.com`, random password never printed) is
registered for the run. Every check records pass/fail, the observed value and the latency. The
script exits non-zero if any required check fails. It never prints cookies, tokens or passwords.
"""

from __future__ import annotations

import argparse
import json
import os
import secrets
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

import httpx

PAGES = [
    "/",
    "/login",
    "/register",
    "/discover",
    "/assistant",
    "/lab",
    "/tracker",
    "/dashboard",
]


class Run:
    def __init__(self, base: str, timeout: float):
        self.base = base.rstrip("/")
        self.client = httpx.Client(
            base_url=self.base, timeout=timeout, follow_redirects=False
        )
        self.csrf = ""
        self.results: list[dict] = []

    def check(
        self, name: str, ok: bool, value=None, ms: int | None = None, required=True
    ):
        self.results.append(
            {
                "check": name,
                "pass": bool(ok),
                "required": required,
                "value": value,
                "ms": ms,
            }
        )
        mark = "PASS" if ok else ("FAIL" if required else "WARN")
        print(
            f"[{mark}] {name}"
            + (f" ({ms} ms)" if ms is not None else "")
            + f" — {value}"
        )

    def call(self, method: str, path: str, **kw):
        headers = kw.pop("headers", {})
        if method != "GET" and self.csrf and "X-CSRF-Token" not in headers:
            headers["X-CSRF-Token"] = self.csrf
        t = time.perf_counter()
        r = self.client.request(method, f"/api{path}", headers=headers, **kw)
        ms = round((time.perf_counter() - t) * 1000)
        try:
            body = r.json()
        except ValueError:
            body = None
        if isinstance(body, dict) and body.get("csrf_token"):
            self.csrf = body["csrf_token"]
        return r, body, ms


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("base")
    ap.add_argument("--timeout", type=float, default=290)
    ap.add_argument("--out", type=Path)
    ap.add_argument(
        "--skip-ai", action="store_true", help="functional/security checks only"
    )
    ap.add_argument(
        "--bypass-env",
        default="VERCEL_AUTOMATION_BYPASS_SECRET",
        help="env var holding a Vercel Protection Bypass secret (preview deployments only)",
    )
    args = ap.parse_args()
    run = Run(args.base, args.timeout)
    bypass = os.environ.get(args.bypass_env)
    if bypass:
        run.client.headers["x-vercel-protection-bypass"] = bypass
        run.client.headers["x-vercel-set-bypass-cookie"] = "true"
    started = datetime.now(UTC).isoformat(timespec="seconds")

    # --- availability, pages and security headers -------------------------------------------
    r, body, ms = run.call("GET", "/ready")
    run.check("API ready through the web proxy", r.status_code == 200, body, ms)
    for page in PAGES:
        t = time.perf_counter()
        p = run.client.get(page)
        run.check(
            f"page {page} served",
            p.status_code in (200, 307, 308),
            p.status_code,
            round((time.perf_counter() - t) * 1000),
        )
    home = run.client.get("/")
    csp = home.headers.get("content-security-policy", "")
    run.check(
        "CSP forbids framing", "frame-ancestors 'none'" in csp, "frame-ancestors" in csp
    )
    if run.base.startswith("https://"):
        run.check(
            "HSTS header",
            "max-age" in home.headers.get("strict-transport-security", ""),
            home.headers.get("strict-transport-security"),
        )

    # --- security: unauthenticated access is refused ------------------------------------------
    for path in ["/auth/me", "/tracker", "/lab/health", "/assistant/history"]:
        r, _, ms = run.call("GET", path)
        run.check(
            f"unauthenticated {path} refused", r.status_code == 401, r.status_code, ms
        )
    r, _, ms = run.call(
        "POST", "/assistant/ask", json={"question": "What is the GKS minimum GPA?"}
    )
    run.check(
        "unauthenticated assistant refused",
        r.status_code in (401, 403),
        r.status_code,
        ms,
    )

    # --- account lifecycle --------------------------------------------------------------------
    email = f"acceptance-{datetime.now(UTC):%Y%m%d%H%M%S}@example.com"
    password = secrets.token_urlsafe(18)
    r, body, ms = run.call(
        "POST",
        "/auth/register",
        json={"name": "Acceptance Check", "email": email, "password": password},
    )
    run.check("register synthetic account", r.status_code == 201, r.status_code, ms)
    secure = all("secure" in c.lower() for c in r.headers.get_list("set-cookie"))
    run.check(
        "session cookie Secure/HttpOnly",
        secure
        and all(
            "httponly" in c.lower()
            for c in r.headers.get_list("set-cookie")
            if "session" in c.lower()
        ),
        len(r.headers.get_list("set-cookie")),
        required=run.base.startswith("https://"),
    )
    r, _, ms = run.call("POST", "/auth/logout")
    run.check("logout", r.status_code in (200, 204), r.status_code, ms)
    r, _, ms = run.call(
        "POST", "/auth/login", json={"email": email, "password": password}
    )
    run.check("login again", r.status_code == 200, r.status_code, ms)
    r, body, ms = run.call("GET", "/auth/me")
    run.check(
        "session restored",
        r.status_code == 200 and body.get("user", {}).get("email") == email,
        r.status_code,
        ms,
    )
    r2, _, _ = run.call(
        "PUT", "/tracker/gks-graduate-2026", json={}, headers={"X-CSRF-Token": "wrong"}
    )
    run.check(
        "CSRF: wrong token rejected", r2.status_code in (400, 403), r2.status_code
    )

    # --- discovery, catalog, eligibility, tracker, external APIs ------------------------------
    r, body, ms = run.call("GET", "/catalog/scholarships")
    items = body.get("items", body) if isinstance(body, dict) else body
    run.check(
        "catalog lists verified scholarships",
        r.status_code == 200 and len(items or []) >= 4,
        len(items or []),
        ms,
    )
    r, body, ms = run.call("GET", "/opportunities")
    run.check("opportunity watch", r.status_code == 200, r.status_code, ms)
    r, body, ms = run.call("GET", "/catalog/scholarships/gks-graduate-2026")
    run.check(
        "scholarship detail with quoted requirements",
        r.status_code == 200 and len(body.get("requirements", [])) > 0,
        len((body or {}).get("requirements", [])),
        ms,
    )
    r, body, ms = run.call(
        "POST",
        "/catalog/scholarships/gks-graduate-2026/eligibility",
        json={
            "level": "master",
            "use_profile": False,
            "overrides": {"gpa_percent": 85},
        },
    )
    run.check(
        "deterministic eligibility check",
        r.status_code == 200
        and body.get("overall")
        in {"not_eligible", "needs_information", "meets_checked_requirements"},
        (body or {}).get("overall"),
        ms,
    )
    r, _, ms = run.call(
        "PUT", "/tracker/gks-graduate-2026", json={"status": "Interested"}
    )
    r2, body, _ = run.call("GET", "/tracker")
    run.check(
        "tracker add and list",
        r.status_code == 200
        and r2.status_code == 200
        and len(body.get("items", body)) >= 1,
        r.status_code,
        ms,
    )
    r, body, ms = run.call(
        "GET",
        "/external/fx",
        params={"amount": 900000, "currency": "KRW", "targets": "EUR,TRY"},
    )
    run.check(
        "Frankfurter exchange rates (external API)",
        r.status_code == 200,
        r.status_code,
        ms,
    )
    r, body, ms = run.call("GET", "/external/institution", params={"name": "KAIST"})
    run.check(
        "ROR + OpenAlex lookup (external API)", r.status_code == 200, r.status_code, ms
    )

    # --- AI Lab --------------------------------------------------------------------------------
    r, body, ms = run.call("GET", "/lab/health")
    llm = (body or {}).get("llm", {}) if isinstance(body, dict) else {}
    run.check(
        "Lab health",
        r.status_code == 200,
        {
            k: llm.get(k)
            for k in (
                "backend",
                "server_online",
                "finetuned_online",
                "finetuned_available",
            )
        },
        ms,
    )
    run.check(
        "base model server online", bool(llm.get("server_online")), llm.get("provider")
    )
    run.check(
        "fine-tuned model available",
        bool(llm.get("finetuned_available"))
        and llm.get("finetuned_online", True) is not False,
        llm.get("adapter_path"),
    )
    r, body, ms = run.call("GET", "/lab/documents")
    run.check(
        "Lab documents (knowledge base present)",
        r.status_code == 200,
        r.status_code,
        ms,
    )
    r, body, ms = run.call("GET", "/lab/eval")
    run.check(
        "Lab evaluation results",
        r.status_code == 200 and len(body.get("items", [])) >= 8,
        r.status_code,
        ms,
    )
    r, body, ms = run.call("GET", "/lab/finetune")
    run.check("Lab fine-tuning view", r.status_code == 200, r.status_code, ms)
    r, body, ms = run.call(
        "POST",
        "/lab/inspect",
        json={"question": "What is the minimum GPA for GKS graduate applicants?"},
    )
    ctx = (body or {}).get("selected_context") or (body or {}).get("evidence") or []
    run.check(
        "RAG inspector: hybrid retrieval + rerank + CRAG",
        r.status_code == 200 and len(ctx) > 0,
        len(ctx),
        ms,
    )

    if not args.skip_ai:
        # --- generation: base, fine-tuned, abstention, comparison -------------------------------
        q = "What is the minimum GPA for GKS graduate applicants?"
        r, body, ms = run.call(
            "POST", "/assistant/ask", json={"question": q, "model_variant": "base"}
        )
        checks = (body or {}).get("checks") or {}
        run.check(
            "assistant (base model) answers with citations",
            r.status_code == 200
            and bool(body.get("answer"))
            and bool(checks.get("citations")),
            {
                "citations": checks.get("citations"),
                "provider": (body.get("model") or {}).get("provider") if body else None,
            },
            ms,
        )
        r, body, ms = run.call(
            "POST",
            "/assistant/ask",
            json={
                "question": "What is the monthly stipend for Stipendium Hungaricum master's students?",
                "model_variant": "finetuned",
            },
        )
        model = (body or {}).get("model") or {}
        run.check(
            "assistant (fine-tuned model) answers",
            r.status_code == 200
            and bool(body.get("answer"))
            and model.get("variant") == "finetuned",
            {
                "adapter": model.get("adapter"),
                "citations": ((body or {}).get("checks") or {}).get("citations"),
            },
            ms,
        )
        r, body, ms = run.call(
            "POST",
            "/assistant/ask",
            json={"question": "Will I get the Chevening scholarship?"},
        )
        abstained = (body or {}).get("gate") == "crag_abstain" or (
            (body or {}).get("checks") or {}
        ).get("abstained")
        run.check(
            "out-of-scope question abstains (no prediction)",
            r.status_code == 200 and bool(abstained),
            (body or {}).get("gate"),
            ms,
        )
        r, body, ms = run.call(
            "POST", "/lab/compare", json={"question": q, "compare": "model"}
        )
        res = (body or {}).get("results") or {}
        run.check(
            "Lab live comparison base vs fine-tuned",
            r.status_code == 200
            and all(not v.get("error") for v in res.values())
            and len(res) == 2,
            {k: (v.get("error") or "ok") for k, v in res.items()},
            ms,
        )
        r, body, ms = run.call("GET", "/assistant/history")
        run.check(
            "assistant history persisted for the user",
            r.status_code == 200,
            r.status_code,
            ms,
        )

    failed = [c for c in run.results if c["required"] and not c["pass"]]
    summary = {
        "base": run.base,
        "started": started,
        "finished": datetime.now(UTC).isoformat(timespec="seconds"),
        "account": email,
        "checks": len(run.results),
        "failed_required": len(failed),
        "results": run.results,
    }
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(summary, indent=2, default=str))
    print(
        f"\n{len(run.results) - len(failed)}/{len(run.results)} checks passed; {len(failed)} required failures"
    )
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
