from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory

from app.database import get_engine


def test_the_database_is_at_the_newest_migration(alembic_config: Config) -> None:
    with get_engine().connect() as connection:
        current = MigrationContext.configure(connection).get_current_heads()

    assert set(current) == set(ScriptDirectory.from_config(alembic_config).get_heads())
