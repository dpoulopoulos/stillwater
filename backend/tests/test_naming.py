from sqlalchemy import Table
from sqlalchemy.dialects import postgresql
from sqlalchemy.schema import CreateIndex, CreateTable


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
