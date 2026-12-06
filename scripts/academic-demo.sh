#!/usr/bin/env bash
# Start the academic stack on loopback. Requires dependencies and model weights already cached.
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
api="$root/apps/api"
web="$root/apps/web"
api_port="${API_PORT:-8300}"
web_port="${WEB_PORT:-3300}"
model_port="${MODEL_PORT:-8088}"
web_url="http://127.0.0.1:$web_port"
api_url="http://127.0.0.1:$api_port"
model_url="http://127.0.0.1:$model_port/v1"

# Default: the selected checkpoint kept locally (weights are gitignored; see ml/README or the fine-tuning report).
LLM_FINETUNED_ADAPTER="${LLM_FINETUNED_ADAPTER:-$root/ml/adapters/scholarai-qlora-checkpoint-500}"
if [[ "$LLM_FINETUNED_ADAPTER" != /* || ! -s "$LLM_FINETUNED_ADAPTER/adapters.safetensors" || ! -s "$LLM_FINETUNED_ADAPTER/adapter_config.json" ]]; then
  echo "The adapter directory must contain the selected model weights and adapter_config.json." >&2
  exit 1
fi
[[ -x "$api/.venv/bin/alembic" && -x "$api/.venv/bin/uvicorn" && -x "$root/ml/.venv/bin/mlx_lm.server" && -f "$web/.next/BUILD_ID" ]] || {
  echo "Install the API and ML dependencies and run npm run build before starting the demo." >&2
  exit 1
}
for port in "$api_port" "$web_port" "$model_port"; do
  [[ "$port" =~ ^[1-9][0-9]{0,4}$ && "$port" -le 65535 ]] || { echo "Invalid port: $port" >&2; exit 1; }
done
[[ "$api_port" != "$web_port" && "$api_port" != "$model_port" && "$web_port" != "$model_port" ]] || {
  echo "API_PORT, WEB_PORT and MODEL_PORT must be distinct." >&2
  exit 1
}

export HF_HUB_OFFLINE=1 ENVIRONMENT=development STORAGE_BACKEND=local REDIS_URL=""
export APP_URL="$web_url" LLM_LOCAL_URL="$model_url" LLM_FINETUNED_ADAPTER
export LAB_OPEN_TO_ALL=true
log_dir="$(mktemp -d "${TMPDIR:-/tmp}/scholarai-demo.XXXXXXXX")"
pids=()
cleanup() {
  for pid in "${pids[@]}"; do kill "$pid" 2>/dev/null || true; done
  wait 2>/dev/null || true
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

require_free_port() {
  if lsof -nP -iTCP:"$1" -sTCP:LISTEN >/dev/null 2>&1; then
    echo "Port $1 is already in use. Choose a different demo port." >&2
    exit 1
  fi
}

wait_for() {
  local label="$1" url="$2" pid="$3"
  for ((attempt=0; attempt<90; attempt++)); do
    if curl --fail --silent --max-time 2 "$url" >/dev/null; then return 0; fi
    kill -0 "$pid" 2>/dev/null || break
    sleep 1
  done
  echo "$label did not start. See $log_dir/$label.log." >&2
  return 1
}

SECONDS=0
stamp() { echo "[$(printf '%4d' "$SECONDS")s] $*"; }
if ! pg_isready -q -h 127.0.0.1 2>/dev/null && command -v brew >/dev/null; then
  stamp "Starting PostgreSQL (brew services)"
  brew services start postgresql@18 >/dev/null
  for _ in $(seq 1 30); do pg_isready -q -h 127.0.0.1 && break; sleep 1; done
fi
require_free_port "$api_port"
require_free_port "$web_port"
(
  cd "$api"
  .venv/bin/python - <<'PY'
from sqlalchemy import text
from sqlalchemy.engine import make_url
from app.core.config import settings
from app.db.session import engine

url = make_url(settings.database_url)
if url.get_backend_name() != "postgresql" or url.host not in ("127.0.0.1", "::1", "localhost"):
    raise SystemExit("The demo requires an explicitly configured loopback PostgreSQL DATABASE_URL.")
with engine.connect() as connection:
    connection.execute(text("SELECT 1"))
PY
  .venv/bin/alembic upgrade head
  .venv/bin/python - <<'PY'
from sqlalchemy import func, select
from app.core.config import settings
from app.db.session import SessionLocal
from app.models.knowledge import CatalogScholarship, KbChunk

with SessionLocal() as db:
    count = db.scalar(select(func.count()).select_from(KbChunk).where(
        KbChunk.strategy == settings.kb_default_strategy,
        KbChunk.embedding_model == settings.kb_embedding_model,
    ))
    catalog = db.scalar(select(func.count()).select_from(CatalogScholarship))
    if not count or not catalog:
        raise SystemExit("Knowledge base or verified catalog is empty. Follow the initialization steps in the live demo guide.")
    print(f"Knowledge base ready: {count} searchable chunks, {catalog} catalog records")
PY
  if [[ -n "${DEMO_PASSWORD:-}" ]]; then
    .venv/bin/python -m app.seed_demo_data
  fi
)
stamp "Database and knowledge base checked"
echo "Logs: $log_dir"
if curl --fail --silent --max-time 2 "$model_url/models" >/dev/null; then
  echo "Using the model server already running on port $model_port."
else
  require_free_port "$model_port"
  (cd "$root/ml" && exec .venv/bin/mlx_lm.server --model "${MODEL:-mlx-community/Qwen2.5-1.5B-Instruct-4bit}" --host 127.0.0.1 --port "$model_port") >"$log_dir/model.log" 2>&1 &
  pids+=("$!")
  wait_for model "$model_url/models" "$!"
fi
stamp "Model server ready"
(cd "$api" && exec .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port "$api_port") >"$log_dir/api.log" 2>&1 &
pids+=("$!")
wait_for api "$api_url/ready" "$!"
stamp "API ready"
(cd "$web" && API_INTERNAL_URL="$api_url" exec "$root/node_modules/.bin/next" start --hostname 127.0.0.1 -p "$web_port") >"$log_dir/web.log" 2>&1 &
pids+=("$!")
wait_for web "$web_url/health" "$!"
stamp "ScholarAI ready at $web_url/login (adapter: $LLM_FINETUNED_ADAPTER)"
while sleep 1; do
  for pid in "${pids[@]}"; do
    kill -0 "$pid" 2>/dev/null || { echo "A demo process exited. See $log_dir." >&2; exit 1; }
  done
done
