"""The migration job (027 T104): numbered SQL per database, a ledger, one transaction per
version and an advisory lock.

    KROKER_MIGRATE_DSN=... python -m kroker_migrate      applies, control store first
    python -m kroker_migrate pack                        rewrites version 1 from docs/data-model

What a migration must never do, and how this job avoids it:

- Apply twice. Every applied version is a row of ``kroker_migration.ledger`` with the sha256 of
  its file; a later run finds the row and does nothing. An applied version whose file changed or
  vanished stops the run: a version file is frozen from the moment it is applied anywhere, and a
  change is a new file (``pack`` refuses to rewrite version 1 once a later version exists).
- Apply half a version. A version is one transaction together with its ledger row. When its SQL
  raises, the rollback leaves nothing of it and the versions before it stay applied.
- Apply beside another run. Each database is guarded by a session advisory lock, taken with
  ``pg_try_advisory_lock``: a second runner is refused at once instead of waiting.

Version 1 is the frozen data model of ``docs/data-model``: ``control.sql`` and ``data.sql``, and
``roles.sql`` split per database with every line exactly once. The roles are cluster-wide, so
their ``CREATE ROLE`` statements belong to the control store, which always migrates first.

Exit status: 0 when every database is up to date, 1 when the run was refused or failed, 2 when
the invocation is wrong (then nothing was connected). Every diagnostic is one stderr line.
"""

from __future__ import annotations

import hashlib
import itertools
import os
import re
import sys
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import psycopg
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict, make_conninfo

DATABASES = ("control", "data")
"""The versioned databases, in the order they migrate."""

DB_NAME_VARS = {
    "control": "KROKER_CONTROL_DB",
    "data": "KROKER_DATA_DB",
    "temporal": "TEMPORAL_DB",
    "temporal_visibility": "TEMPORAL_VISIBILITY_DB",
    "hindsight": "HINDSIGHT_DB",
}
"""The variable that overrides each database's name, in the order the job handles them."""

DEFAULT_DB_NAMES = {
    "control": "kroker_control",
    "data": "kroker_data",
    "temporal": "temporal",
    "temporal_visibility": "temporal_visibility",
    "hindsight": "hindsight",
}

FROZEN = "0001_frozen_ddl.sql"
"""Version 1: the frozen data model, written by `pack` and rewritten only while nothing follows."""

VERSION_NAME = re.compile(r"([0-9]{4})_([a-z0-9_]+)\.sql")
NAME_PATTERN = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,62}")
VERSIONS = Path(__file__).resolve().parent / "versions"
USAGE = "usage: python -m kroker_migrate [apply | pack]"

LOCK_KEY = 0x4B524F4B4552
"""The advisory lock's key, the same in every database: "KROKER" as a 48-bit integer."""

LEDGER = "kroker_migration.ledger"
LEDGER_DDL = """
CREATE SCHEMA IF NOT EXISTS kroker_migration;
CREATE TABLE IF NOT EXISTS kroker_migration.ledger (
    version    integer PRIMARY KEY,
    name       text NOT NULL,
    checksum   text NOT NULL,
    applied_at timestamptz NOT NULL DEFAULT now()
);
"""


def say(message: str) -> None:
    """One stderr line; a driver message that spans lines is folded into it."""
    print(f"kroker_migrate: {' '.join(message.split())}", file=sys.stderr)


def checksum(data: bytes) -> str:
    """The sha256 of a version file's bytes, as the ledger records it."""
    return hashlib.sha256(data).hexdigest()


@dataclass(frozen=True)
class Version:
    """One packaged file: its number, its file name, the sha256 and the text of its bytes."""

    number: int
    name: str
    checksum: str
    text: str


@dataclass(frozen=True)
class Target:
    """One invocation that passed its usage checks."""

    dsn: str
    secret: str
    names: dict[str, str]
    versions: dict[str, list[Version]]

    def clean(self, text: str) -> str:
        """`text` with the DSN and its password struck out: a driver message may hold either."""
        for hidden in (self.dsn, self.secret):
            if hidden:
                text = text.replace(hidden, "***")
        return text


def build_versions(docs_dir: Path) -> dict[str, str]:
    """Version 1 per database: its DDL file, then its share of `roles.sql`.

    The control share runs through the last line of roles.sql that names kroker_control: the six
    CREATE ROLE statements, which are cluster-wide and so belong to the store that migrates
    first, and the grants of kroker_control. The data share is every line after it.
    """
    roles = (docs_dir / "roles.sql").read_bytes().decode("utf-8").splitlines(keepends=True)
    last = max(i for i, line in enumerate(roles, 1) if re.search(r"\bkroker_control\b", line))
    share = {"control": "".join(roles[:last]), "data": "".join(roles[last:])}
    return {
        db: (docs_dir / f"{db}.sql").read_bytes().decode("utf-8") + share[db] for db in DATABASES
    }


def pack(docs_dir: Path, versions_dir: Path) -> int:
    """Writes version 1 of both databases from `docs_dir`: 0, 1 once a later version exists,
    2 when the data model is not under `docs_dir` (then nothing is written)."""
    try:
        texts = build_versions(docs_dir)
    except FileNotFoundError as exc:
        say(f"{exc.filename} is missing")
        return 2
    except (OSError, ValueError) as exc:
        say(f"cannot package {docs_dir}: {exc}")
        return 2
    later = sorted(
        path.name
        for db in DATABASES
        for path in (versions_dir / db).glob("*.sql")
        if path.name != FROZEN
    )
    if later:
        say(
            f"versions directory {versions_dir} holds {later[0]}: version 1 is frozen once a "
            "later version exists; add a new version file instead"
        )
        return 1
    for db, text in texts.items():
        target = versions_dir / db / FROZEN
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(text.encode("utf-8"))
        print(f"packaged {db}/{FROZEN}")
    return 0


def read_versions(versions_dir: Path) -> dict[str, list[Version]] | str:
    """The packaged versions of each database in number order, or why the directory is not one."""
    found: dict[str, list[Version]] = {}
    for db in DATABASES:
        folder = versions_dir / db
        if not folder.is_dir():
            return f"versions directory {folder} does not exist"
        seen: dict[int, Version] = {}
        for path in sorted(folder.iterdir()):
            if path.suffix != ".sql":
                continue
            match = VERSION_NAME.fullmatch(path.name)
            if match is None:
                return f"{path} is not NNNN_name.sql"
            number = int(match.group(1))
            if number in seen:
                return f"{db}: version {number:04d} is packaged twice"
            raw = path.read_bytes()
            seen[number] = Version(number, path.name, checksum(raw), raw.decode("utf-8"))
        if not seen:
            return f"versions directory {folder} has no .sql file"
        found[db] = [seen[number] for number in sorted(seen)]
    return found


def read_target(environ: Mapping[str, str]) -> Target | str:
    """Everything `apply` needs, or the reason the invocation is wrong. Nothing is connected."""
    dsn = environ.get("KROKER_MIGRATE_DSN", "").strip()
    if not dsn:
        return "KROKER_MIGRATE_DSN is required"
    try:
        parsed = conninfo_to_dict(dsn)
    except (psycopg.Error, ValueError):
        # libpq's own text may quote a part of the string: it is never printed.
        return "KROKER_MIGRATE_DSN is not a valid connection string"
    password = parsed.get("password")
    secret = "" if password is None else str(password)
    names: dict[str, str] = {}
    for key, variable in DB_NAME_VARS.items():
        name = environ.get(variable) or DEFAULT_DB_NAMES[key]
        if not NAME_PATTERN.fullmatch(name):
            return f"{variable} does not match [A-Za-z_][A-Za-z0-9_]{{0,62}}"
        names[key] = name
    for first, second in itertools.combinations(names, 2):
        if names[first] == names[second]:
            return f"{DB_NAME_VARS[first]} and {DB_NAME_VARS[second]} must differ"
    versions = read_versions(Path(environ.get("KROKER_MIGRATE_VERSIONS_DIR") or VERSIONS))
    if isinstance(versions, str):
        return versions
    return Target(dsn, secret, names, versions)


def migrate(dsn: str, name: str, versions: Sequence[Version], clean: Callable[[str], str]) -> bool:
    """One database under its advisory lock: True when it is up to date, False after a refusal
    or a failure was said. The lock is session-level: closing the connection releases it."""
    try:
        conn = psycopg.connect(dsn)
    except psycopg.Error as exc:
        say(f"{name}: cannot connect: {clean(str(exc))}")
        return False
    with conn:
        try:
            return locked(conn, name, versions, clean)
        except psycopg.Error as exc:
            # A statement outside a version's own transaction (the lock, the ledger) or a
            # connection that dropped: still one line, never a traceback.
            conn.rollback()
            say(f"{name}: {clean(str(exc))}")
            return False


def locked(
    conn: psycopg.Connection[Any],
    name: str,
    versions: Sequence[Version],
    clean: Callable[[str], str],
) -> bool:
    """The body of one database, called with its connection open; a version that fails is
    named, anything else is left to the caller."""
    held = conn.execute("SELECT pg_try_advisory_lock(%s)", (LOCK_KEY,)).fetchone()
    if held is None or not held[0]:
        say(f"{name}: another kroker_migrate run holds the lock")
        return False
    conn.execute(LEDGER_DDL)
    conn.commit()
    rows = conn.execute(f"SELECT version, name, checksum FROM {LEDGER} ORDER BY version")
    applied_rows = rows.fetchall()
    packaged = {version.number: version for version in versions}
    for number, _name, digest in applied_rows:
        found = packaged.get(number)
        if found is None:
            say(f"{name}: applied version {number:04d} has no packaged file")
            return False
        if found.checksum != digest:
            say(f"{name}: applied version {number:04d} was changed after it was applied")
            return False
    done = {row[0] for row in applied_rows}
    applied = 0
    for version in versions:
        if version.number in done:
            continue
        try:
            conn.execute(version.text)
            conn.execute(
                f"INSERT INTO {LEDGER} (version, name, checksum) VALUES (%s, %s, %s)",
                (version.number, version.name, version.checksum),
            )
            conn.commit()
        except psycopg.Error as exc:
            conn.rollback()
            say(f"{name}: version {version.name} failed: {clean(str(exc))}")
            return False
        applied += 1
        print(f"{name}: applied {version.name}")
    if not applied:
        print(f"{name}: up to date ({len(applied_rows)} applied)")
    return True


def apply(target: Target) -> int:
    """Creates the missing databases, then migrates control and data, control first."""
    try:
        admin = psycopg.connect(target.dsn, autocommit=True)
    except psycopg.Error as exc:
        say(f"cannot connect: {target.clean(str(exc))}")
        return 1
    with admin:
        try:
            for name in target.names.values():
                found = admin.execute("SELECT 1 FROM pg_database WHERE datname = %s", (name,))
                if found.fetchone() is not None:
                    continue
                admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
                print(f"{name}: database created")
        except psycopg.Error as exc:
            say(f"cannot create the databases: {target.clean(str(exc))}")
            return 1
    for database in DATABASES:
        name = target.names[database]
        if not migrate(
            make_conninfo(target.dsn, dbname=name), name, target.versions[database], target.clean
        ):
            return 1
    return 0


def main(argv: Sequence[str] | None = None, env: Mapping[str, str] | None = None) -> int:
    """The CLI. With `env` given, the variables are read from it alone."""
    environ = os.environ if env is None else env
    args = list(sys.argv[1:] if argv is None else argv)
    versions_dir = Path(environ.get("KROKER_MIGRATE_VERSIONS_DIR") or VERSIONS)
    if args == ["pack"]:
        return pack(Path.cwd() / "docs" / "data-model", versions_dir)
    if args not in ([], ["apply"]):
        say(USAGE)
        return 2
    target = read_target(environ)
    if isinstance(target, str):
        say(target)
        return 2
    return apply(target)
