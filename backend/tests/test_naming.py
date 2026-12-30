from collections.abc import Iterator

import pytest
from sqlalchemy import CheckConstraint, Table, UniqueConstraint
from sqlalchemy.dialects import postgresql
from sqlalchemy.schema import CreateIndex, CreateTable
from sqlmodel import Field, SQLModel


@pytest.fixture
def tables() -> Iterator[tuple[Table, Table]]:
    """Make two tables with each kind of constraint, and remove them after the test."""

    class NamingParent(SQLModel, table=True):
        id: int | None = Field(default=None, primary_key=True)

    class NamingChild(SQLModel, table=True):
        __table_args__ = (
            UniqueConstraint("code", "parent_id"),
            CheckConstraint("code <> ''", name="code_not_empty"),
        )

        id: int | None = Field(default=None, primary_key=True)
        code: str = Field(unique=True)
        label: str = Field(index=True)
        parent_id: int = Field(foreign_key="namingparent.id")

    parent = SQLModel.metadata.tables["namingparent"]
    child = SQLModel.metadata.tables["namingchild"]
    yield parent, child
    SQLModel.metadata.remove(child)
    SQLModel.metadata.remove(parent)


def test_each_constraint_and_index_gets_a_name(tables: tuple[Table, Table]) -> None:
    _, child = tables
    dialect = postgresql.dialect()  # type: ignore[no-untyped-call]

    ddl = str(CreateTable(child).compile(dialect=dialect))
    index_ddl = [str(CreateIndex(index).compile(dialect=dialect)) for index in child.indexes]

    assert "CONSTRAINT pk_namingchild PRIMARY KEY" in ddl
    assert "CONSTRAINT uq_namingchild_code UNIQUE" in ddl
    assert "CONSTRAINT uq_namingchild_code_parent_id UNIQUE" in ddl
    assert "CONSTRAINT ck_namingchild_code_not_empty CHECK" in ddl
    assert "CONSTRAINT fk_namingchild_parent_id_namingparent FOREIGN KEY" in ddl
    assert index_ddl == ["CREATE INDEX ix_namingchild_label ON namingchild (label)"]
