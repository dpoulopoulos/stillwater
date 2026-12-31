"""The SQL of the check rules that more than one table has."""

from enum import StrEnum


def one_of(column: str, values: type[StrEnum]) -> str:
    """Give the SQL of a check rule that permits only the values of the enum in the column.

    Alembic does not see a change in a check rule. After a change in the enum, write the migration by hand.
    """
    listed = ", ".join(f"'{value}'" for value in values)
    return f"{column} IN ({listed})"
