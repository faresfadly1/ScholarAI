"""ScholarAI 2.0 production cutover and rollback, step by step (see docs/deployment/cutover-2.0.md).

    apps/api/.venv/bin/python scripts/cutover_2_0.py plan          # read-only: what would change
    apps/api/.venv/bin/python scripts/cutover_2_0.py prepare-db    # migrate + import the KB data
    apps/api/.venv/bin/python scripts/cutover_2_0.py apply-env     # Render + Vercel production env
    apps/api/.venv/bin/python scripts/cutover_2_0.py rollback      # previous Vercel + Render deploys

Credentials: Render API key and Vercel token from ``~/.config/scholarai`` (0600). Production
connection details are read from the Render service's environment and kept in memory; no value
is printed. Every step refuses to run without ``--yes`` except ``plan``.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
CFG = Path.home() / ".config/scholarai"
PG_BIN = Path(os.environ.get("PG_BIN", "/opt/homebrew/opt/postgresql@18/bin"))
RENDER_PROD = (
    "srv-davcccnavr4c73beg0g0"  # scholarai-faresfadly1-api (auto-deploys main)
)
RENDER_PROD_PREVIOUS_DEPLOY = (
    "dep-dc7j030n74is73bclceg"  # live before the cutover (2470eb2)
)
VERCEL_PROJECT = "prj_7vPEM0J0Z4422xAXl6nev4GfpA6C"
VERCEL_TEAM = "team_ikEXnywGS1fecdCXAJNM1bJz"
VERCEL_PREVIOUS_PRODUCTION = "dpl_6VCDU7riayrsNzDNb9UU7MGpyfWa"  # main @ 2470eb2
KB_TABLES = [
    "universities",
    "catalog_scholarships",
    "catalog_funding",
    "catalog_requirements",
    "kb_documents",
    "kb_chunks",
    "kb_pages",
]
# Same values as the tested staging service (Hugging Face revisions pinned).
RENDER_ENV = {
    "KB_RUNTIME": "onnx",
    "KB_ONNX_PRECISION": "int8",
    "LLM_BACKEND": "browser",
    "WEBLLM_BASE_URL": "https://huggingface.co/faresfadly/scholarai-qwen2.5-1.5b-base-q4f16_1-MLC/resolve/7e9156b324dad5b20b27dbfeea210b98709012c8/",
    "WEBLLM_FINETUNED_URL": "https://huggingface.co/faresfadly/scholarai-qwen2.5-1.5b-ckpt500-q4f16_1-MLC/resolve/b3b5033267da072fbe63d05fada7ef1050c635e0/",
    "LLM_FINETUNED_LABEL": "scholarai-qlora-checkpoint-500 (fused, WebLLM q4f16_1)",
    "HF_HUB_OFFLINE": "true",
    "MALLOC_ARENA_MAX": "2",
}


def render(method: str, path: str, **kw):
    key = (CFG / "render_api_key").read_text().strip()
    r = httpx.request(
        method,
        f"https://api.render.com/v1{path}",
        headers={"Authorization": f"Bearer {key}", "Accept": "application/json"},
        timeout=60,
        **kw,
    )
    r.raise_for_status()
    return r.json() if r.content else {}


def vercel(method: str, path: str, **kw):
    token = (CFG / "vercel_token").read_text().strip()
    sep = "&" if "?" in path else "?"
    r = httpx.request(
        method,
        f"https://api.vercel.com{path}{sep}teamId={VERCEL_TEAM}",
        headers={"Authorization": f"Bearer {token}"},
        timeout=60,
        **kw,
    )
    r.raise_for_status()
    return r.json() if r.content else {}


def prod_env() -> dict[str, str]:
    return {
        e["envVar"]["key"]: e["envVar"]["value"]
        for e in render(
            "GET", f"/services/{RENDER_PROD}/env-vars", params={"limit": 100}
        )
    }


def vercel_prod_keys() -> set[str]:
    envs = vercel("GET", f"/v10/projects/{VERCEL_PROJECT}/env")["envs"]
    return {e["key"] for e in envs if "production" in (e.get("target") or [])}


def psql(url: str, sql: str) -> str:
    return subprocess.run(
        [PG_BIN / "psql", url, "-X", "-At", "-v", "ON_ERROR_STOP=1", "-c", sql],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()


def libpq(url: str) -> str:
    return url.replace("postgresql+psycopg://", "postgresql://", 1)


def plan(args):
    env = prod_env()
    print("Render production: settings to add or change (names and public values only)")
    for k, v in RENDER_ENV.items():
        state = "unchanged" if env.get(k) == v else ("change" if k in env else "add")
        print(f"  {k}: {state} -> {v}")
    lab = "unchanged" if env.get("LAB_OPEN_TO_ALL") == args.lab_open else "add/change"
    print(f"  LAB_OPEN_TO_ALL: {lab} -> {args.lab_open}")
    keys = vercel_prod_keys()
    print(
        "Vercel production: INTERNAL_PROXY_SECRET",
        "present"
        if "INTERNAL_PROXY_SECRET" in keys
        else "missing -> copy from Render production",
    )
    url = libpq(env["DATABASE_URL"])
    version = psql(url, "select version_num from alembic_version")
    present = psql(
        url,
        "select string_agg(table_name, ',') from information_schema.tables where "
        f"table_schema = 'public' and table_name in ({','.join(repr(t) for t in KB_TABLES)})",
    )
    print(
        f"Production database: alembic {version}; KB tables present: {present or 'none'}"
    )
    if present:
        for t in present.split(","):
            print(f"  {t}: {psql(url, f'select count(*) from public.{t}')} rows")


def prepare_db(args):
    env = prod_env()
    url = libpq(env["DATABASE_URL"])
    sub_env = {**os.environ, "DATABASE_URL": env["DATABASE_URL"]}
    subprocess.run(
        [ROOT / "apps/api/.venv/bin/alembic", "upgrade", "head"],
        cwd=ROOT / "apps/api",
        env=sub_env,
        check=True,
    )
    print("alembic:", psql(url, "select version_num from alembic_version"))
    print(
        "pgvector:",
        psql(url, "select extversion from pg_extension where extname = 'vector'"),
    )
    for t in KB_TABLES:
        n = int(psql(url, f"select count(*) from public.{t}"))
        if n:
            sys.exit(f"refusing to import: public.{t} already has {n} rows")
    subprocess.run(
        [
            PG_BIN / "psql",
            url,
            "-X",
            "-q",
            "-v",
            "ON_ERROR_STOP=1",
            "-1",
            "-f",
            args.dump,
        ],
        check=True,
        stdout=subprocess.DEVNULL,
    )
    for t in KB_TABLES:
        print(f"{t}: {psql(url, f'select count(*) from public.{t}')}")


def apply_env(args):
    env = prod_env()
    for k, v in {**RENDER_ENV, "LAB_OPEN_TO_ALL": args.lab_open}.items():
        render("PUT", f"/services/{RENDER_PROD}/env-vars/{k}", json={"value": v})
        print("Render production:", k, "set")
    if "INTERNAL_PROXY_SECRET" not in vercel_prod_keys():
        vercel(
            "POST",
            f"/v10/projects/{VERCEL_PROJECT}/env",
            json={
                "key": "INTERNAL_PROXY_SECRET",
                "value": env["INTERNAL_PROXY_SECRET"],
                "type": "sensitive",
                "target": ["production"],
            },
        )
        print(
            "Vercel production: INTERNAL_PROXY_SECRET added (same value as Render production)"
        )


def rollback(args):
    # The 1.x container runs `alembic upgrade head` at start and refuses an unknown revision, so
    # it cannot start while the database says 0002 (observed during the cutover). Record 0001; the
    # 0002 tables stay and are ignored by 1.x. To return to 2.0 later: alembic stamp 0002.
    url = libpq(prod_env()["DATABASE_URL"])
    psql(url, "update alembic_version set version_num = '0001'")
    print("Database: alembic_version set to 0001 (2.0 tables kept)")
    # Render next: its endpoint was rehearsed on staging (back and forward, both healthy).
    render(
        "POST",
        f"/services/{RENDER_PROD}/rollback",
        json={"deployId": RENDER_PROD_PREVIOUS_DEPLOY},
    )
    print("Render: rollback to", RENDER_PROD_PREVIOUS_DEPLOY, "started")
    # Vercel Hobby can roll back only to the immediately previous production deployment, so this
    # works while the 2.0 merge is the only production deployment after the 1.x one.
    try:
        vercel(
            "POST",
            f"/v1/projects/{VERCEL_PROJECT}/rollback/{VERCEL_PREVIOUS_PRODUCTION}",
        )
        print("Vercel: production alias rolled back to", VERCEL_PREVIOUS_PRODUCTION)
    except httpx.HTTPStatusError as exc:
        print(
            "Vercel rollback refused (HTTP",
            exc.response.status_code,
            "): revert the merge on main instead; Vercel then builds 1.x as a new production "
            "deployment.",
        )
    print(
        "Then revert the merge on main (git revert -m 1 <merge>) so the next push does not "
        "redeploy 2.0; Render rollbacks keep auto-deploy on. After a Vercel rollback, production "
        "domains are no longer assigned automatically: promote the reverted deployment in Vercel. "
        "The added database tables are unused by the old code."
    )


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("step", choices=["plan", "prepare-db", "apply-env", "rollback"])
    ap.add_argument(
        "--yes", action="store_true", help="required for every step except plan"
    )
    ap.add_argument("--lab-open", default="true", choices=["true", "false"])
    ap.add_argument(
        "--dump",
        default=str(Path.home() / "dev/scholarai-gguf/scholarai-kb-data.sql"),
        help="data-only dump of the KB/catalog tables (the one imported into staging)",
    )
    args = ap.parse_args()
    if args.step != "plan" and not args.yes:
        sys.exit(f"{args.step} changes production; re-run with --yes after approval")
    {
        "plan": plan,
        "prepare-db": prepare_db,
        "apply-env": apply_env,
        "rollback": rollback,
    }[args.step](args)


if __name__ == "__main__":
    main()
