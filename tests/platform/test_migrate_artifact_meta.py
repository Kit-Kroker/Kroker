"""027 T426: the artifact meta columns of system.board_artifact_version, as data migration 0002.

Contract: .workspace/tmp/be4/t426/contract.md. docs/data-model/data.sql gains five nullable class-A
columns; version 1 of the data store is frozen (its sha256 is pinned in test_migrate.py, h03), so
the columns arrive as src/kroker_migrate/versions/data/0002_artifact_meta.sql, which adds them and
nothing else. These rows are pure (no database); the docker row that applies them is test_migrate.py
h25.
"""

from __future__ import annotations

import hashlib
import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
DOCS = REPO / "docs" / "data-model" / "data.sql"
VERSIONS = REPO / "src" / "kroker_migrate" / "versions" / "data"
FROZEN = VERSIONS / "0001_frozen_ddl.sql"
MIGRATION = VERSIONS / "0002_artifact_meta.sql"
FROZEN_SHA256 = "0ba6064bb8c510be539d4ae467a112567094336fb36bc6e1ccc247d42b78faf9"
META = (
    ("title", "text"),
    ("kind", "text"),
    ("approved_by", "text"),
    ("soft_score", "double precision"),
    ("decided_at", "timestamptz"),
)


def _table_lines(text: str) -> list[str]:
    match = re.search(r"CREATE TABLE system\.board_artifact_version \((.*?)\n\);", text, re.S)
    assert match, "no CREATE TABLE system.board_artifact_version"
    return [line.strip() for line in match.group(1).splitlines() if line.strip()]


def _column_names(lines: list[str]) -> set[str]:
    return {line.split()[0] for line in lines if not line.startswith("CONSTRAINT")}


def _statements(path: Path) -> tuple[str, list[str]]:
    text = path.read_text(encoding="utf-8")
    body = "\n".join(line for line in text.splitlines() if not line.lstrip().startswith("--"))
    return text, [part.strip() for part in body.split(";") if part.strip()]


def test_x01_the_docs_table_gains_the_five_nullable_meta_columns_after_created_at():
    lines = _table_lines(DOCS.read_text(encoding="utf-8"))
    created = next(i for i, line in enumerate(lines) if line.startswith("created_at "))
    assert lines[created + 1 : created + 6] == [
        "title text, -- class:A",
        "kind text, -- class:A",
        "approved_by text, -- class:A",
        "soft_score double precision, -- class:A",
        "decided_at timestamptz, -- class:A",
    ], lines[created:]


def test_x02_migration_0002_only_adds_the_five_columns_with_their_types_and_no_not_null():
    assert MIGRATION.is_file(), f"{MIGRATION.name} is missing"
    text, statements = _statements(MIGRATION)
    assert statements, "0002_artifact_meta.sql holds no statement"
    added: list[tuple[str, str]] = []
    for statement in statements:
        assert re.match(r"(?i)ALTER\s+TABLE\s+(system\.)?board_artifact_version\b", statement), (
            statement[:120]
        )
        assert "NOT NULL" not in statement.upper(), statement[:120]
        added += re.findall(r"(?i)ADD\s+COLUMN\s+(\w+)\s+(double\s+precision|\w+)", statement)
    normal = [(name, kind.lower()) for name, kind in added]
    assert sorted(normal) == sorted(META), normal
    assert not re.search(r";[ \t]*--", text), "a comment follows a statement's ';' on its line"


def test_x03_the_frozen_version_one_is_pinned_and_has_none_of_the_meta_columns():
    assert hashlib.sha256(FROZEN.read_bytes()).hexdigest() == FROZEN_SHA256
    names = _column_names(_table_lines(FROZEN.read_text(encoding="utf-8")))
    assert not {name for name, _ in META} & names, sorted(names)


def test_x04_the_docs_table_is_the_frozen_table_plus_migration_0002():
    frozen = _column_names(_table_lines(FROZEN.read_text(encoding="utf-8")))
    docs = _column_names(_table_lines(DOCS.read_text(encoding="utf-8")))
    assert docs == frozen | {name for name, _ in META}, sorted(docs ^ frozen)
