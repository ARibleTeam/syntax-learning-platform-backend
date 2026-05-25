from pathlib import Path

import sqlalchemy.ext.asyncio as sa_async
from sqlalchemy.dialects import postgresql
from sqlalchemy.schema import CreateIndex, CreateTable

# Avoid DB driver imports: we only need metadata classes.
sa_async.create_async_engine = lambda *args, **kwargs: None  # type: ignore[assignment]

from app.database import Base
from app import models  # noqa: F401 - ensure model metadata is loaded


def main() -> None:
    dialect = postgresql.dialect()
    lines: list[str] = [
        "-- Auto-generated from SQLAlchemy models",
        "-- Target dialect: PostgreSQL",
        "",
    ]

    for table in Base.metadata.sorted_tables:
        lines.append(str(CreateTable(table).compile(dialect=dialect)).rstrip() + ";")
        lines.append("")

    for table in Base.metadata.sorted_tables:
        for index in table.indexes:
            lines.append(str(CreateIndex(index).compile(dialect=dialect)).rstrip() + ";")
            lines.append("")

    out_path = Path(__file__).resolve().parent / "schema_drawsql.sql"
    out_path.write_text("\n".join(lines), encoding="utf-8")
    print(f"Schema exported to: {out_path}")


if __name__ == "__main__":
    main()
