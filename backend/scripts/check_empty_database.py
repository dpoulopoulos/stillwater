"""Check that the database has no objects of the app.

Run it after `alembic downgrade base`, to find what a downgrade forgot to remove:

    uv run python -m scripts.check_empty_database
"""

import sys

from sqlalchemy import Connection, text

from app.database import get_engine

# Each table, view, sequence and type of a schema. An index goes away with its table, so the
# tables cover the indexes. `alembic downgrade base` empties the version table of Alembic, but
# does not remove it. Postgres makes a type for each table, and the last condition skips those.
_LEFTOVERS = text(
    """
    SELECT 'table' AS kind, tablename AS name FROM pg_tables
    WHERE schemaname = :schema AND tablename <> 'alembic_version'
    UNION ALL
    SELECT 'view', viewname FROM pg_views WHERE schemaname = :schema
    UNION ALL
    SELECT 'materialized view', matviewname FROM pg_matviews WHERE schemaname = :schema
    UNION ALL
    SELECT 'sequence', sequencename FROM pg_sequences WHERE schemaname = :schema
    UNION ALL
    SELECT 'type', pg_type.typname FROM pg_type
    JOIN pg_namespace ON pg_namespace.oid = pg_type.typnamespace
    LEFT JOIN pg_class ON pg_class.oid = pg_type.typrelid
    WHERE pg_namespace.nspname = :schema
      AND (pg_type.typtype IN ('e', 'd', 'r') OR pg_class.relkind = 'c')
    ORDER BY kind, name
    """
)


def find_leftovers(connection: Connection, schema: str = "public") -> list[str]:
    """Give the kind and the name of each object in the schema, for example `table user`."""
    return [f"{kind} {name}" for kind, name in connection.execute(_LEFTOVERS, {"schema": schema})]


def main() -> int:
    """Print the result, and give the exit code: 0 for an empty database, 1 for a database with objects."""
    with get_engine().connect() as connection:
        leftovers = find_leftovers(connection)
    if not leftovers:
        print("The database is empty.")
        return 0
    print("The database is not empty. These objects are in it:")
    for leftover in leftovers:
        print(f"- {leftover}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
