"""Write docs/database/schema.md from the SQLAlchemy models (the schema Alembic migrates to).

apps/api/.venv/bin/python scripts/gen_db_docs.py
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "apps/api"))

import app.models  # noqa: F401  (registers every table)
from app.db.session import Base
from sqlalchemy.dialects import postgresql

PG = postgresql.dialect()

GROUPS = {
    "Scholarship discovery (search, sources, saved items)": ("discovery_",),
    "Knowledge base and retrieval (pgvector)": (
        "kb_",
        "external_api_cache",
        "rag_traces",
        "eval_runs",
    ),
    "Structured scholarship catalogue": (
        "catalog_",
        "universities",
        "saved_scholarships",
    ),
}

lines = [
    "# Database schema (PostgreSQL 16+ with pgvector)",
    "",
    "Generated from the SQLAlchemy models by `scripts/gen_db_docs.py`; migrations:",
    "`apps/api/alembic/versions/0001_initial.py` (application) and `0002_knowledge_base.py`",
    "(knowledge base, catalogue, traces, external-API cache, pgvector HNSW index) and",
    "`0003_scholarship_discovery.py` (search catalogue; kept apart from the academic corpus). Every table with",
    "`user_id` belongs to one account; the API filters by the signed-in owner (verified for",
    "documents and the tracker: another account receives 404 / sees nothing).",
    "",
]
tables = sorted(Base.metadata.tables.values(), key=lambda t: t.name)


def group(name):
    for title, prefixes in GROUPS.items():
        if name.startswith(prefixes):
            return title
    return "Application (accounts, profiles, documents, analyses)"


for title in ["Application (accounts, profiles, documents, analyses)", *GROUPS]:
    members = [t for t in tables if group(t.name) == title]
    lines += [f"## {title}", ""]
    for t in members:
        lines += [
            f"### `{t.name}`",
            "",
            "| Column | Type | Null | Key / reference |",
            "|---|---|---|---|",
        ]
        for c in t.columns:
            refs = ", ".join(f"→ `{fk.target_fullname}`" for fk in c.foreign_keys)
            key = "PK" if c.primary_key else ("unique" if c.unique else "")
            if c.index:
                key = (key + " indexed").strip()
            lines.append(
                f"| `{c.name}` | {c.type.compile(dialect=PG)} | {'yes' if c.nullable else 'no'} | {' '.join(x for x in (key, refs) if x)} |"
            )
        lines.append("")
out = ROOT / "docs/database/schema.md"
out.parent.mkdir(exist_ok=True)
out.write_text("\n".join(lines) + "\n")
print(out, len(tables), "tables")
