from alembic import context
from app.db.session import Base, engine
from app.models import discovery, entities, knowledge  # noqa: F401

with engine.connect() as connection:
    context.configure(
        connection=connection,
        target_metadata=Base.metadata,
        compare_type=True,
        # pgvector ANN indexes are managed by raw SQL in migrations, not by the ORM metadata.
        include_object=lambda obj, name, type_, reflected, compare_to: not (
            type_ == "index" and name and name.endswith("_hnsw")
        ),
    )
    with context.begin_transaction():
        context.run_migrations()
