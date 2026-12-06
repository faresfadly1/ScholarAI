#!/usr/bin/env bash
# Export ScholarAI 2.0 reference data (knowledge base + verified catalog) from the local database
# that every evaluation used, as a plain-SQL, data-only file. No user data is included: the tables
# below hold official documents, chunks with their embeddings and the verified catalog only.
#
#   infra/oracle/kb_export.sh [out.sql]      # reads DATABASE_URL from apps/api/.env
set -euo pipefail
root="$(cd "$(dirname "$0")/../.." && pwd)"
out="${1:-$HOME/dev/scholarai-gguf/scholarai-kb-data.sql}"
PG_BIN="${PG_BIN:-/opt/homebrew/opt/postgresql@18/bin}"
url="$(grep '^DATABASE_URL=' "$root/apps/api/.env" | cut -d= -f2- | sed 's/postgresql+psycopg/postgresql/')"
tables=(kb_documents kb_pages kb_chunks universities catalog_scholarships catalog_requirements catalog_funding)
args=(); for t in "${tables[@]}"; do args+=(--table="public.$t"); done
"$PG_BIN/pg_dump" "$url" --data-only --no-owner --no-privileges "${args[@]}" > "$out"
echo "wrote $out ($(wc -c < "$out" | tr -d ' ') bytes)"
for t in "${tables[@]}"; do printf "%s=%s " "$t" "$("$PG_BIN/psql" "$url" -Atc "select count(*) from $t")"; done; echo
shasum -a 256 "$out"
