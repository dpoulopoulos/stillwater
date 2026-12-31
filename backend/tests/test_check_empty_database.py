import pytest
from sqlalchemy import text
from sqlmodel import Session

from scripts.check_empty_database import find_leftovers, main


def test_an_empty_schema_has_no_leftovers(session: Session, empty_schema: str) -> None:
    assert find_leftovers(session.connection(), empty_schema) == []


@pytest.mark.parametrize(
    ("statement", "leftover"),
    [
        ("CREATE TABLE {schema}.thing (id integer)", "table thing"),
        ("CREATE VIEW {schema}.thing AS SELECT 1 AS id", "view thing"),
        ("CREATE MATERIALIZED VIEW {schema}.thing AS SELECT 1 AS id", "materialized view thing"),
        ("CREATE SEQUENCE {schema}.thing", "sequence thing"),
        ("CREATE TYPE {schema}.thing AS ENUM ('small', 'large')", "type thing"),
        ("CREATE TYPE {schema}.thing AS (id integer)", "type thing"),
        ("CREATE DOMAIN {schema}.thing AS integer", "type thing"),
    ],
)
def test_each_kind_of_object_is_a_leftover(session: Session, empty_schema: str, statement: str, leftover: str) -> None:
    session.connection().execute(text(statement.format(schema=empty_schema)))

    assert find_leftovers(session.connection(), empty_schema) == [leftover]


def test_the_leftovers_are_in_a_fixed_sequence(session: Session, empty_schema: str) -> None:
    session.connection().execute(text(f"CREATE TYPE {empty_schema}.size AS ENUM ('small', 'large')"))
    session.connection().execute(text(f"CREATE TABLE {empty_schema}.box (id integer)"))
    session.connection().execute(text(f"CREATE TABLE {empty_schema}.apple (id integer)"))

    assert find_leftovers(session.connection(), empty_schema) == ["table apple", "table box", "type size"]


def test_the_version_table_of_alembic_is_not_a_leftover(session: Session, empty_schema: str) -> None:
    # `alembic downgrade base` empties this table, but does not remove it.
    session.connection().execute(text(f"CREATE TABLE {empty_schema}.alembic_version (version_num varchar(32))"))

    assert find_leftovers(session.connection(), empty_schema) == []


def test_the_check_fails_when_the_database_has_the_tables_of_the_app(capsys: pytest.CaptureFixture[str]) -> None:
    # The tests run with all the migrations applied, so the database is not empty.
    assert main() == 1
    assert "table user" in capsys.readouterr().out
