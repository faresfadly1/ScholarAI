#!/bin/sh
# Prepare an empty Neon (PostgreSQL + pgvector) database for ScholarAI:
#   pgvector, Alembic migrations, then the knowledge-base / catalog data dump.
#
#   scripts/neon_bootstrap.sh ~/.config/scholarai/neon_database_url path/to/scholarai-kb-data.sql
#
# The connection string is read from a 0600 file and never printed. The dump is data-only
# (pg_dump --data-only of universities, catalog_*, kb_*), so it must be loaded into freshly
# migrated, still-empty tables; the script refuses otherwise. Sequences are reset afterwards
# because a data-only dump carries explicit ids.
set -eu
URL_FILE=$1
DUMP=$2
PSQL=${PSQL:-/opt/homebrew/opt/postgresql@18/bin/psql}
ROOT=$(cd "$(dirname "$0")/.." && pwd)
DATABASE_URL=$(cat "$URL_FILE")
export DATABASE_URL
TABLES="universities catalog_scholarships catalog_funding catalog_requirements kb_documents kb_chunks kb_pages"

q() { "$PSQL" "$DATABASE_URL" -v ON_ERROR_STOP=1 -X -q -At -c "$1"; }

echo "server: $(q 'show server_version')"
q "create extension if not exists vector"
echo "pgvector: $(q "select extversion from pg_extension where extname = 'vector'")"

(cd "$ROOT/apps/api" && .venv/bin/alembic upgrade head)
echo "alembic: $(q 'select version_num from alembic_version')"

for t in $TABLES; do
  n=$(q "select count(*) from public.$t")
  if [ "$n" != 0 ]; then
    echo "refusing to import: public.$t already has $n rows" >&2
    exit 1
  fi
done

"$PSQL" "$DATABASE_URL" -v ON_ERROR_STOP=1 -X -q -1 -f "$DUMP" >/dev/null
for t in $TABLES; do
  q "select setval(pg_get_serial_sequence('public.$t', 'id'), coalesce(max(id), 1)) from public.$t" >/dev/null
  echo "$t: $(q "select count(*) from public.$t")"
done
echo "database size: $(q 'select pg_size_pretty(pg_database_size(current_database()))')"
