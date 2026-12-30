"""The names of the database constraints and indexes.

Without these names, Alembic writes `None` as the name of a new constraint, and the downgrade of that migration fails.
"""

from sqlmodel import SQLModel

# SQLAlchemy gives a name to a constraint when the constraint joins its table. So this must run before the first
# table class, and the app package imports this module first.
SQLModel.metadata.naming_convention = {
    "ix": "ix_%(table_name)s_%(column_0_N_name)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    # A check constraint has no column to take a name from, so the code must give it a name.
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_N_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}
