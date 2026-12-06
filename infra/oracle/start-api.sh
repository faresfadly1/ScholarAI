#!/bin/sh
# API entrypoint on the VM: additive migrations, idempotent demo seed, then one Uvicorn process.
set -eu
alembic upgrade head
python -m app.seed_demo_data
exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --proxy-headers --forwarded-allow-ips='*' \
  --timeout-keep-alive 75
