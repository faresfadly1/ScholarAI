"""Read-only backup of the production database and private file bucket before the 2.0 cutover.

    apps/api/.venv/bin/python scripts/prod_backup.py [--out ~/ScholarAI-backups]

Connection details are read from the production Render service's environment through the Render
API (key in ``~/.config/scholarai/render_api_key``, mode 0600) and kept in memory; nothing secret is
printed or written except the backup itself. Writes ``<out>/<UTC timestamp>/`` (mode 0700):

* ``db.dump``  — ``pg_dump --format=custom`` of the whole database (schema + data), verified with
  ``pg_restore --list``;
* ``row_counts.json`` — exact row count of every table in ``public``;
* ``storage/<key>`` — every object of the private bucket, with ``storage_manifest.json`` (size,
  SHA-256);
* ``manifest.json`` — summary, the dump's SHA-256 and a restore check: the dump is restored into
  a temporary local database and every table's row count compared with the source.

Restore (only if ever needed): ``pg_restore --clean --if-exists --no-owner -d "$URL" db.dump``.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
from datetime import UTC, datetime
from pathlib import Path

import boto3
import httpx
from botocore.config import Config

PROD_SERVICE = "srv-davcccnavr4c73beg0g0"  # scholarai-faresfadly1-api
PG_BIN = Path(os.environ.get("PG_BIN", "/opt/homebrew/opt/postgresql@18/bin"))
KEY_FILE = Path.home() / ".config/scholarai/render_api_key"


def service_env(service: str) -> dict[str, str]:
    key = KEY_FILE.read_text().strip()
    r = httpx.get(
        f"https://api.render.com/v1/services/{service}/env-vars",
        params={"limit": 100},
        headers={"Authorization": f"Bearer {key}", "Accept": "application/json"},
        timeout=60,
    )
    r.raise_for_status()
    return {e["envVar"]["key"]: e["envVar"]["value"] for e in r.json()}


def libpq_url(url: str) -> str:
    return url.replace("postgresql+psycopg://", "postgresql://", 1)


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def verify_restore(dump: Path, counts: dict[str, int]) -> dict:
    """Restore the dump into a temporary local database and compare every table's row count."""
    db = f"scholarai_restore_check_{os.getpid()}"
    sql = subprocess.run(
        [PG_BIN / "pg_restore", "--no-owner", "--no-acl", "-f", "-", dump],
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    # Neon (staging) annotates columns with a provider-only option that stock PostgreSQL rejects
    sql = "\n".join(ln for ln in sql.splitlines() if "pg_attver" not in ln)
    subprocess.run([PG_BIN / "createdb", db], check=True)
    try:
        schema = "extensions" if "extensions.vector" in sql else "public"
        prep = f"create schema if not exists {schema}; create extension if not exists vector schema {schema};"
        subprocess.run([PG_BIN / "psql", "-X", "-q", "-d", db, "-c", prep], check=True)
        res = subprocess.run(
            [PG_BIN / "psql", "-X", "-q", "-d", db, "-v", "ON_ERROR_STOP=0", "-f", "-"],
            input=sql,
            capture_output=True,
            text=True,
            check=False,  # errors are counted; row counts decide
        )
        errors = [ln for ln in res.stderr.splitlines() if "ERROR" in ln]
        restored = {}
        for t in counts:
            q = subprocess.run(
                [
                    PG_BIN / "psql",
                    "-X",
                    "-At",
                    "-d",
                    db,
                    "-c",
                    f'select count(*) from public."{t}"',
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            restored[t] = int(q.stdout.strip()) if q.returncode == 0 else None
    finally:
        subprocess.run([PG_BIN / "dropdb", db], check=True)
    mismatched = {
        t: (counts[t], restored[t]) for t in counts if restored[t] != counts[t]
    }
    return {
        "restore_errors": len(errors),
        "restore_error_samples": errors[:5],
        "tables_matching": len(counts) - len(mismatched),
        "tables_mismatched": mismatched,
        "ok": not mismatched,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=Path.home() / "ScholarAI-backups")
    ap.add_argument(
        "--service", default=PROD_SERVICE, help="Render service (staging: rehearsal)"
    )
    args = ap.parse_args()
    env = service_env(args.service)
    url = libpq_url(env["DATABASE_URL"])
    out = args.out.expanduser() / datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    out.mkdir(parents=True, mode=0o700)
    os.chmod(out.parent, 0o700)
    pg_env = {**os.environ, "PGCONNECT_TIMEOUT": "30"}

    dump = out / "db.dump"
    subprocess.run(
        # the application's schema only: provider schemas (Supabase auth/storage, …) are not
        # restorable elsewhere and hold no ScholarAI data; files are copied separately below
        [
            PG_BIN / "pg_dump",
            "--format=custom",
            "--no-owner",
            "--no-acl",
            "--schema=public",
            "--file",
            dump,
            url,
        ],
        check=True,
        env=pg_env,
    )
    dump.chmod(0o600)
    listing = subprocess.run(
        [PG_BIN / "pg_restore", "--list", dump],
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    tables = subprocess.run(
        [
            PG_BIN / "psql",
            url,
            "-X",
            "-At",
            "-c",
            "select tablename from pg_tables where schemaname = 'public' order by 1",
        ],
        check=True,
        capture_output=True,
        text=True,
        env=pg_env,
    ).stdout.split()
    counts = {}
    for t in tables:
        counts[t] = int(
            subprocess.run(
                [
                    PG_BIN / "psql",
                    url,
                    "-X",
                    "-At",
                    "-c",
                    f'select count(*) from public."{t}"',
                ],
                check=True,
                capture_output=True,
                text=True,
                env=pg_env,
            ).stdout.strip()
        )
    (out / "row_counts.json").write_text(json.dumps(counts, indent=2) + "\n")

    objects = []
    if env.get("STORAGE_BACKEND", "s3") == "s3" and env.get("S3_ENDPOINT"):
        s3 = boto3.client(
            "s3",
            endpoint_url=env["S3_ENDPOINT"],
            aws_access_key_id=env["S3_ACCESS_KEY"],
            aws_secret_access_key=env["S3_SECRET_KEY"],
            region_name=env.get("S3_REGION", "eu-central-1"),
            config=Config(signature_version="s3v4", s3={"addressing_style": "path"}),
        )
        bucket = env.get("S3_BUCKET", "scholarai-private")
        for page in s3.get_paginator("list_objects_v2").paginate(Bucket=bucket):
            for obj in page.get("Contents", []):
                target = (out / "storage" / obj["Key"]).resolve()
                assert target.is_relative_to((out / "storage").resolve()), obj["Key"]
                target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
                s3.download_file(bucket, obj["Key"], str(target))
                target.chmod(0o600)
                objects.append(
                    {"key": obj["Key"], "bytes": obj["Size"], "sha256": sha256(target)}
                )
        (out / "storage_manifest.json").write_text(
            json.dumps({"bucket": bucket, "objects": objects}, indent=2) + "\n"
        )

    check = verify_restore(dump, counts)
    manifest = {
        "created_utc": out.name,
        "render_service": args.service,
        "db_dump_bytes": dump.stat().st_size,
        "db_dump_sha256": sha256(dump),
        "db_dump_toc_entries": sum(
            1 for ln in listing.splitlines() if ln and not ln.startswith(";")
        ),
        "tables": len(counts),
        "rows_total": sum(counts.values()),
        "storage_objects": len(objects),
        "storage_bytes": sum(o["bytes"] for o in objects),
        "restore_check": check,
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    for f in out.glob("*.json"):
        f.chmod(0o600)
    print(
        json.dumps({"backup_dir": str(out), **manifest, "row_counts": counts}, indent=2)
    )


if __name__ == "__main__":
    main()
