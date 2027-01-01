"""027 T104 (stage BE-1): the migration runner, kroker_migrate, and deploy/postgres/logins.sh.

The contract is .workspace/tmp/be1-executor/t104/contract.md. Round A (qa-happy) wrote the shared
ground and h01-h14, Round B (qa-chaos) c01-c10, both RED before anything was implemented; c11 was
added with the fix it pins, after the reviewer's first round. kroker_migrate and psycopg are
imported lazily, inside a test or helper, so a test is counted RED on its own. The docker tests
carry the docker marker and skip without Docker; every container and network is removed in the
fixture's finally, and the module's guard fails it if a Postgres data volume outlived it.
"""

import hashlib
import importlib
import os
import re
import secrets
import shutil
import stat
import subprocess
import sys
import time
import tomllib
from collections.abc import Callable, Iterator, Mapping
from pathlib import Path, PurePath
from typing import Any

import pytest

from tests.conftest import child_env

REPO_ROOT = Path(__file__).resolve().parents[2]
PG_IMAGE = "postgres:16.16"
DOCS = REPO_ROOT / "docs/data-model"
VERSIONS = REPO_ROOT / "src/kroker_migrate/versions"
SCRIPT = REPO_ROOT / "deploy/postgres/logins.sh"
CANARY = "canary-t104"
ROLES = (
    "kroker_control", "kroker_agent", "kroker_gateway", "kroker_system", "kroker_secrets",
    "kroker_harness",
)  # fmt: skip
LOGIN = {role: f"{role}_login" for role in ROLES}
PASSWORD_VAR = {role: "KROKER_LOGIN_PASSWORD_" + role[len("kroker_") :].upper() for role in ROLES}
DB_VARS = (
    "KROKER_CONTROL_DB",
    "KROKER_DATA_DB",
    "TEMPORAL_DB",
    "TEMPORAL_VISIBILITY_DB",
    "HINDSIGHT_DB",
)
DSN_UNREACHABLE = "postgresql://postgres@127.0.0.1:1/postgres?connect_timeout=2"
DATA_MOUNT = (
    '{{range .Mounts}}{{if eq .Destination "/var/lib/postgresql/data"}}{{.Name}}{{end}}{{end}}'
)
VOLUME_OF: dict[str, str] = {}  # the Postgres container's anonymous data volume, for the guard
requires_docker = pytest.mark.skipif(shutil.which("docker") is None, reason="docker not on PATH")


def mod() -> Any:
    """kroker_migrate.runner, imported here so that each test is counted RED on its own."""
    return importlib.import_module("kroker_migrate.runner")


def need(path: Path) -> None:
    assert path.is_file(), f"missing {path}"


def docker(*argv: str, env: Mapping[str, str] | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["docker", *argv], capture_output=True, text=True, timeout=300, check=False,
        env=dict(env) if env is not None else None,
    )  # fmt: skip


def poll(check: Callable[[], bool], what: str, seconds: float = 90) -> None:
    deadline = time.monotonic() + seconds
    while not check():
        if time.monotonic() > deadline:
            pytest.fail(f"timed out waiting for {what}")
        time.sleep(1)


def _apply(base: dict[str, str], over: Mapping[str, str | None]) -> dict[str, str]:
    for key, value in over.items():
        if value is None:
            base.pop(key, None)
        else:
            base[key] = value
    return base


def psql_spy(
    tmp_path: Path, verdict: str = "t", code: int = 0, stderr: str = ""
) -> tuple[Path, Path]:
    """A fake psql first on PATH: appends its arguments and copies its stdin, then prints each
    login's verdict, writes `stderr` (if any) to its stderr and exits `code`. Returns (the
    argument log, the stdin log)."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(parents=True, exist_ok=True)
    argv_log, stdin_log = tmp_path / "psql.argv", tmp_path / "psql.stdin"
    rows = "".join(f"echo '{login}|{verdict}'\n" for login in LOGIN.values())
    err = f"echo '{stderr}' >&2\n" if stderr else ""
    text = f'#!/bin/sh\necho "$*" >> "{argv_log}"\ncat >> "{stdin_log}"\n{rows}{err}exit {code}\n'
    (bin_dir / "psql").write_text(text, encoding="ascii")
    (bin_dir / "psql").chmod(0o755)
    return argv_log, stdin_log


def logins_env(tmp_path: Path, **over: str | None) -> dict[str, str]:
    """A complete valid environment for logins.sh: CANARY in every secret, the spy first on PATH,
    TMPDIR a scratch directory the test checks is empty afterwards. None unsets a variable.
    (The spy's directory is needed, so tmp_path comes first; see the module's notes.)"""
    scratch = tmp_path / "scratch"
    scratch.mkdir(parents=True, exist_ok=True)
    base = {
        "PATH": f"{tmp_path / 'bin'}:{os.environ.get('PATH', '')}",
        "TMPDIR": str(scratch),
        "SQL_HOST": "pg.invalid",
        "SQL_PORT": "5432",
        "SQL_USER": "admin",
        "SQL_PASSWORD": CANARY,
        **{var: f"{CANARY}-{role}" for role, var in PASSWORD_VAR.items()},
    }
    return _apply(base, over)


def _write(root: Path, files: Mapping[str, str]) -> None:
    for rel, text in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")


class Stack:
    """One throwaway Postgres on one network. Every database name is fresh per test."""

    def __init__(self, net: str, pg: str, pw: str) -> None:
        self.net, self.pg, self.pw, self.port = net, pg, pw, 0

    def name(self, prefix: str) -> dict[str, str]:
        """The five database variables, each named t104_<prefix>_<n>, for one test's own use."""
        return {var: f"t104_{prefix}_{i}" for i, var in enumerate(DB_VARS)}

    def env(self, **over: str | None) -> dict[str, str]:
        """The child environment of the CLI: the DSN to the container, no ambient kroker names."""
        base = {
            k: v for k, v in child_env().items()
            if not k.startswith("KROKER_MIGRATE_") and k not in DB_VARS
        }  # fmt: skip
        base["KROKER_MIGRATE_DSN"] = (
            f"postgresql://postgres:{self.pw}@127.0.0.1:{self.port}/postgres?connect_timeout=5"
        )
        return _apply(base, over)

    def cli(
        self,
        over: Mapping[str, str] | None = None,
        versions: Path | None = None,
        argv: tuple[str, ...] = (),
    ) -> subprocess.CompletedProcess:
        merged = dict(over or {})
        if versions is not None:
            merged["KROKER_MIGRATE_VERSIONS_DIR"] = str(versions)
        cmd = [sys.executable, "-m", "kroker_migrate", *argv]
        return subprocess.run(
            cmd, cwd=REPO_ROOT, env=self.env(**merged), capture_output=True, text=True,
            timeout=120, check=False,
        )  # fmt: skip

    def connect(self, db: str, user: str = "postgres", password: str | None = None) -> Any:
        psycopg = importlib.import_module("psycopg")
        return psycopg.connect(
            host="127.0.0.1", port=self.port, dbname=db, user=user,
            password=password or self.pw, autocommit=True, connect_timeout=5,
        )  # fmt: skip

    def rows(
        self,
        db: str,
        query: str,
        params: tuple[Any, ...] = (),
        user: str = "postgres",
        password: str | None = None,
    ) -> list[tuple]:
        with self.connect(db, user, password) as conn:
            return conn.execute(query, params).fetchall()

    def dump(self, db: str) -> str:
        """pg_dump -s of one database, without its \\restrict and \\unrestrict lines: pg_dump of
        postgres:16.16 puts a fresh random token in them, so two dumps of one schema would never
        be equal. Everything else is compared byte for byte."""
        done = docker("exec", self.pg, "pg_dump", "-s", "-U", "postgres", db)
        assert done.returncode == 0, done.stderr
        volatile = ("\\restrict ", "\\unrestrict ")
        return "".join(
            line for line in done.stdout.splitlines(keepends=True)
            if not line.startswith(volatile)
        )  # fmt: skip

    def ledger(self, db: str) -> list[tuple]:
        query = "SELECT version, name, checksum FROM kroker_migration.ledger ORDER BY version"
        return self.rows(db, query)

    def logins(self, over: Mapping[str, str] | None = None) -> tuple[Any, dict[str, str]]:
        """Runs logins.sh in a second container on the network, with fresh passwords; returns
        the process and the password of each role. Every secret travels by environment."""
        need(SCRIPT)
        values = {var: f"{CANARY}-{secrets.token_hex(6)}" for var in PASSWORD_VAR.values()}
        values |= {"SQL_HOST": self.pg, "SQL_PORT": "5432", "SQL_USER": "postgres"}
        values |= {"SQL_PASSWORD": self.pw, "KROKER_CONTROL_DB": "kroker_control"}
        values |= dict(over or {})
        flags = [item for var in values for item in ("-e", var)]
        name = f"kroker-test-t104-lg-{os.getpid()}-{secrets.token_hex(3)}"
        cmd = [
            "run", "--rm", "--name", name, "--network", self.net,
            "-v", f"{SCRIPT}:/logins.sh:ro", *flags, PG_IMAGE, "/bin/sh", "/logins.sh",
        ]  # fmt: skip
        done = docker(*cmd, env={**os.environ, **values})
        return done, {role: values[var] for role, var in PASSWORD_VAR.items()}

    def run(self, db: str, sql: str) -> None:
        """One statement that returns no rows (DDL, ALTER SYSTEM): autocommit, nothing fetched."""
        with self.connect(db) as conn:
            conn.execute(sql)

    def _psql(self, sql: str) -> list[str]:
        """One statement on the container's own socket, as postgres: its output lines."""
        done = docker(
            "exec", self.pg, "psql", "-X", "-q", "-At", "-U", "postgres", "-d", "postgres",
            "-c", sql,
        )  # fmt: skip
        assert done.returncode == 0, done.stderr
        return done.stdout.splitlines()

    def reset(self) -> None:
        """Empties the cluster of what T104 makes: every t104_* database (FORCE), then the six
        logins, then the six roles. Version 1 creates the roles cluster-wide, so each docker
        test starts here and names its own databases."""
        query = "SELECT datname FROM pg_database WHERE starts_with(datname, 't104_')"
        for db in self._psql(query):
            assert re.fullmatch(r"t104_[a-z0-9_]+", db), db
            self._psql(f'DROP DATABASE "{db}" WITH (FORCE)')
        for role in (*LOGIN.values(), *ROLES):
            self._psql(f"DROP ROLE IF EXISTS {role}")


@pytest.fixture(autouse=True, scope="module")
def _no_leaked_volume() -> Iterator[None]:
    """Fails the module if the Postgres container's anonymous data volume outlived it."""
    yield
    volume = VOLUME_OF.pop("pg_data", "")
    if not volume or docker("volume", "inspect", volume).returncode != 0:
        return
    docker("volume", "rm", volume)
    pytest.fail(
        "the postgres anonymous /var/lib/postgresql/data volume outlived its container: "
        f"{volume[:12]}; remove containers with 'docker rm -f -v'"
    )


@pytest.fixture(scope="module")
def stack() -> Iterator[Stack]:
    """One Postgres container of the pinned image, polled ready, removed with its volume."""
    pid = os.getpid()
    net, pg = f"kroker-test-t104-net-{pid}", f"kroker-test-t104-pg-{pid}"
    made = Stack(net, pg, secrets.token_urlsafe(18))
    assert docker("network", "create", net).returncode == 0
    try:
        run = ["run", "-d", "--name", pg, "--network", net, "-e", "POSTGRES_PASSWORD"]
        started = docker(
            *run, "-p", "127.0.0.1:0:5432", PG_IMAGE,
            env={**os.environ, "POSTGRES_PASSWORD": made.pw},
        )  # fmt: skip
        assert started.returncode == 0, started.stderr
        VOLUME_OF["pg_data"] = docker("inspect", "-f", DATA_MOUNT, pg).stdout.strip()
        made.port = int(docker("port", pg, "5432").stdout.splitlines()[0].rsplit(":", 1)[1])
        ready = ["exec", pg, "pg_isready", "-h", "127.0.0.1", "-U", "postgres"]
        poll(lambda: docker(*ready).returncode == 0, "postgres ready")
        yield made
    finally:
        docker("rm", "-f", "-v", pg)
        docker("network", "rm", net)


def _tables(stack: Stack, db: str, schema: str) -> int:
    query = "SELECT count(*) FROM pg_tables WHERE schemaname = %s"
    return stack.rows(db, query, (schema,))[0][0]


def _state(stack: Stack, names: Mapping[str, str]) -> dict[str, Any]:
    """Everything a second run must leave alone: the databases, both schema dumps and both
    ledgers, applied_at included."""
    stores = (names["KROKER_CONTROL_DB"], names["KROKER_DATA_DB"])
    ledger = "SELECT version, name, checksum, applied_at FROM kroker_migration.ledger"
    return {
        "dbs": sorted(r[0] for r in stack.rows("postgres", "SELECT datname FROM pg_database")),
        "dumps": {db: stack.dump(db) for db in stores},
        "ledgers": {db: stack.rows(db, f"{ledger} ORDER BY version") for db in stores},
    }


# --- shared ground above; Round A (qa-happy) below -------------------------------------------


def _home(line: str) -> str | None:
    """The version file a roles.sql line belongs to: CREATE ROLE lines and the grants to or
    revokes from kroker_control are control's, the grants to the other five are data's."""
    if line.startswith("CREATE ROLE"):
        return "control"
    for role in ROLES:
        if re.search(rf"\b(TO|FROM) {role}\b", line):
            return "control" if role == "kroker_control" else "data"
    return None


def test_h01_build_versions_starts_each_text_with_its_ddl_and_splits_roles_byte_for_byte():
    built = mod().build_versions(DOCS)
    control_ddl = (DOCS / "control.sql").read_bytes()
    data_ddl = (DOCS / "data.sql").read_bytes()
    assert built["control"].encode("utf-8").startswith(control_ddl)
    assert built["data"].encode("utf-8").startswith(data_ddl)
    control_share = built["control"].encode("utf-8")[len(control_ddl) :]
    data_share = built["data"].encode("utf-8")[len(data_ddl) :]
    assert control_share + data_share == (DOCS / "roles.sql").read_bytes()


def test_h02_each_roles_line_lands_in_the_remainder_its_grantee_names():
    built = mod().build_versions(DOCS)
    ctrl_share = built["control"][len((DOCS / "control.sql").read_text(encoding="utf-8")) :]
    data_share = built["data"][len((DOCS / "data.sql").read_text(encoding="utf-8")) :]
    ctrl = ctrl_share.splitlines(keepends=True)
    data = data_share.splitlines(keepends=True)
    roles = (DOCS / "roles.sql").read_text(encoding="utf-8").splitlines(keepends=True)
    misplaced = []
    for line in roles:
        home = _home(line)
        if home == "control" and (line not in ctrl or line in data):
            misplaced.append(f"control: {line.strip()}")
        if home == "data" and (line not in data or line in ctrl):
            misplaced.append(f"data: {line.strip()}")
    assert roles and misplaced == []
    assert any(_home(line) == "control" for line in roles)
    assert any(_home(line) == "data" for line in roles)


FROZEN_CONTROL_SHA256 = "b5e8e63927adccfbd654ad55969029da5ad6f4e18081a20f2d7f1d0aedf5408c"
# T426: data version 1 is frozen too; the artifact meta columns are migration 0002, not an edit.
FROZEN_DATA_SHA256 = "0ba6064bb8c510be539d4ae467a112567094336fb36bc6e1ccc247d42b78faf9"
"""Version 1 of the control store, frozen by contract item 1 (T410b): its bytes never change."""
FROZEN_PAT_SHA256 = "ce473d4dff3a18a5a27cbceb4c14d27846ceaae9b4e2b1d15beab77b7905cb0d"
"""Version 2 of the control store, frozen by T410 (0002_pat_name.sql)."""


def test_h03_the_frozen_control_version_one_is_pinned_and_pack_writes_what_the_docs_build(tmp_path):
    runner = mod()
    built = runner.build_versions(DOCS)
    frozen = VERSIONS / "control" / "0001_frozen_ddl.sql"
    assert hashlib.sha256(frozen.read_bytes()).hexdigest() == FROZEN_CONTROL_SHA256
    frozen_data = (VERSIONS / "data" / "0001_frozen_ddl.sql").read_bytes()
    assert hashlib.sha256(frozen_data).hexdigest() == FROZEN_DATA_SHA256
    target = tmp_path / "versions"
    for db in ("control", "data"):
        (target / db).mkdir(parents=True)
    assert runner.pack(DOCS, target) == 0
    for db in ("control", "data"):
        assert (target / db / "0001_frozen_ddl.sql").read_bytes() == built[db].encode("utf-8"), db


def test_h15_the_docs_pat_table_gains_name_and_created_at_after_last_used_at():
    ddl = (DOCS / "control.sql").read_text(encoding="utf-8")
    table = re.search(r"CREATE TABLE pat \((.*?)\n\);", ddl, re.S)
    assert table, "docs/data-model/control.sql has no CREATE TABLE pat"
    lines = [line.strip() for line in table.group(1).splitlines()]
    last = next(i for i, line in enumerate(lines) if line.startswith("last_used_at "))
    assert lines[last + 1 : last + 3] == [
        "name text NOT NULL, -- class:D",
        "created_at timestamptz NOT NULL, -- class:D",
    ], lines[last:]


def test_h16_migration_0002_only_adds_the_two_pat_columns():
    path = VERSIONS / "control" / "0002_pat_name.sql"
    need(path)
    text = path.read_text(encoding="utf-8")
    body = "\n".join(line for line in text.splitlines() if not line.lstrip().startswith("--"))
    statements = [part.strip() for part in body.split(";") if part.strip()]
    assert statements, "0002_pat_name.sql holds no statement"
    for statement in statements:
        assert re.match(r"(?i)ALTER\s+TABLE\s+pat\b", statement), statement[:120]
    assert re.search(r"(?i)\bADD\s+COLUMN\s+name\s+text\s+NOT\s+NULL\b", body), body
    assert re.search(r"(?i)\bADD\s+COLUMN\s+created_at\s+timestamptz\s+NOT\s+NULL\b", body)


def test_h17_the_control_versions_are_one_through_four_and_data_is_one_and_two():
    found = mod().read_versions(VERSIONS)
    assert not isinstance(found, str), found
    assert [v.name for v in found["control"]] == [
        "0001_frozen_ddl.sql",
        "0002_pat_name.sql",
        "0003_project_settings.sql",
        "0004_secret_ref.sql",
    ]
    assert [v.name for v in found["data"]] == ["0001_frozen_ddl.sql", "0002_artifact_meta.sql"]


def test_h18_the_docs_project_table_gains_settings_after_colour_as_class_c_jsonb():
    ddl = (DOCS / "control.sql").read_text(encoding="utf-8")
    table = re.search(r"CREATE TABLE project \((.*?)\n\);", ddl, re.S)
    assert table, "docs/data-model/control.sql has no CREATE TABLE project"
    lines = [line.strip() for line in table.group(1).splitlines()]
    colour = next(i for i, line in enumerate(lines) if line.startswith("colour "))
    assert lines[colour + 1] == "settings jsonb NOT NULL DEFAULT '{}', -- class:C", lines[colour:]


def test_h19_migration_0003_only_adds_the_settings_column_to_project_with_no_trailing_comment():
    path = VERSIONS / "control" / "0003_project_settings.sql"
    need(path)
    text = path.read_text(encoding="utf-8")
    body = "\n".join(line for line in text.splitlines() if not line.lstrip().startswith("--"))
    statements = [part.strip() for part in body.split(";") if part.strip()]
    assert statements, "0003_project_settings.sql holds no statement"
    for statement in statements:
        assert re.match(r"(?i)ALTER\s+TABLE\s+project\b", statement), statement[:120]
    assert re.search(
        r"(?i)\bADD\s+COLUMN\s+settings\s+jsonb\s+NOT\s+NULL\s+DEFAULT\s+'\{\}'::jsonb\b"
        r"|\bADD\s+COLUMN\s+settings\s+jsonb\s+NOT\s+NULL\s+DEFAULT\s+'\{\}'",
        body,
    ), body
    assert not re.search(r";[ \t]*--", text), "a comment follows a statement's ';' on its line"


def test_h22_the_docs_secret_ref_table_is_the_contracts_six_columns_and_key():
    ddl = (DOCS / "control.sql").read_text(encoding="utf-8")
    table = re.search(r"CREATE TABLE secret_ref \((.*?)\n\);", ddl, re.S)
    assert table, "docs/data-model/control.sql has no CREATE TABLE secret_ref"
    lines = [line.strip() for line in table.group(1).splitlines() if line.strip()]
    assert lines == [
        "company_id text NOT NULL, -- class:D",
        "ref text NOT NULL, -- class:D",
        "kind text NOT NULL, -- class:D",
        "masked_credential text, -- class:D",
        "set_by text NOT NULL, -- class:D",
        "set_at timestamptz NOT NULL, -- class:D",
        "PRIMARY KEY (company_id, ref)",
    ], lines


def test_h23_migration_0004_only_creates_secret_ref_and_grants_it_to_kroker_control():
    path = VERSIONS / "control" / "0004_secret_ref.sql"
    need(path)
    text = path.read_text(encoding="utf-8")
    body = "\n".join(line for line in text.splitlines() if not line.lstrip().startswith("--"))
    statements = [part.strip() for part in body.split(";") if part.strip()]
    assert len(statements) == 2, statements
    create, grant = statements
    assert re.match(r"(?i)CREATE\s+TABLE\s+secret_ref\s*\(", create), create[:120]
    assert re.search(r"(?i)PRIMARY\s+KEY\s*\(\s*company_id\s*,\s*ref\s*\)", create), create
    assert re.fullmatch(
        r"(?i)GRANT\s+ALL\s+PRIVILEGES\s+ON\s+TABLE\s+secret_ref\s+TO\s+kroker_control", grant
    ), grant
    assert not re.search(r";[ \t]*--", text), "a comment follows a statement's ';' on its line"


def test_h24_roles_sql_grants_secret_ref_to_kroker_control_once():
    lines = (DOCS / "roles.sql").read_text(encoding="utf-8").splitlines()
    grant = "GRANT ALL PRIVILEGES ON TABLE secret_ref TO kroker_control;"
    assert lines.count(grant) == 1, [line for line in lines if "secret_ref" in line]


def test_h21_the_frozen_version_two_is_pinned_by_its_sha256():
    packaged = VERSIONS / "control" / "0002_pat_name.sql"
    need(packaged)
    assert hashlib.sha256(packaged.read_bytes()).hexdigest() == FROZEN_PAT_SHA256


def test_h04_pyproject_ships_the_versions_and_every_level_is_a_package():
    project = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    patterns = project["tool"]["setuptools"]["package-data"]["kroker_migrate"]
    sample = "kroker_migrate/versions/control/0001_frozen_ddl.sql"
    assert any(PurePath(sample).full_match(p) for p in patterns), patterns
    for pkg in ("kroker_migrate", "kroker_migrate/versions", "kroker_migrate/versions/control",
                "kroker_migrate/versions/data"):  # fmt: skip
        need(REPO_ROOT / "src" / pkg / "__init__.py")


@pytest.mark.parametrize(("argv", "dsn"), [([], None), (["apply"], None), (["apply"], "  ")])
def test_h05_no_dsn_is_a_usage_error_before_any_connection(capsys, argv, dsn):
    env = {} if dsn is None else {"KROKER_MIGRATE_DSN": dsn}
    assert mod().main(argv, env) == 2
    out, err = capsys.readouterr()
    assert out == "" and "KROKER_MIGRATE_DSN is required" in err


@pytest.mark.parametrize("argv", [["--help"], ["migrate"], ["pack", "extra"]])
def test_h06_an_unknown_verb_or_flag_is_a_usage_error_with_empty_stdout(capsys, argv):
    assert mod().main(argv, {"KROKER_MIGRATE_DSN": DSN_UNREACHABLE}) == 2
    out, err = capsys.readouterr()
    assert out == "" and err.startswith("kroker_migrate: ")


def test_h07_a_bad_database_name_and_two_equal_names_name_their_variables(capsys):
    env = {"KROKER_MIGRATE_DSN": DSN_UNREACHABLE}
    assert mod().main(["apply"], {**env, "KROKER_CONTROL_DB": "bad name"}) == 2
    out, err = capsys.readouterr()
    assert out == "" and "KROKER_CONTROL_DB" in err and "bad name" not in err
    twins = {**env, "KROKER_DATA_DB": "same", "KROKER_CONTROL_DB": "same"}
    assert mod().main(["apply"], twins) == 2
    out, err = capsys.readouterr()
    assert out == "" and "KROKER_DATA_DB" in err and "KROKER_CONTROL_DB" in err


@pytest.mark.parametrize("shape", ["missing", "empty", "stray", "twin"])
def test_h08_a_bad_versions_directory_is_refused_before_anything_connects(tmp_path, capsys, shape):
    versions = tmp_path / "versions"
    if shape == "empty":
        versions.mkdir()
    elif shape == "stray":
        _write(versions, {"control/x.sql": "SELECT 1;", "data/0001_frozen_ddl.sql": "SELECT 2;"})
    elif shape == "twin":
        _write(versions, {
            "control/0001_a.sql": "SELECT 1;", "control/0001_b.sql": "SELECT 2;",
            "data/0001_frozen_ddl.sql": "SELECT 3;",
        })  # fmt: skip
    env = {"KROKER_MIGRATE_DSN": DSN_UNREACHABLE, "KROKER_MIGRATE_VERSIONS_DIR": str(versions)}
    assert mod().main(["apply"], env) == 2
    out, err = capsys.readouterr()
    assert out == "" and err.startswith("kroker_migrate: ") and "cannot connect" not in err


def test_h09_logins_sh_is_an_executable_posix_script_with_no_literal_password():
    need(SCRIPT)
    # On-disk mode follows the cloning umask (0002 writes 775); the exec bit is the intent (h09b).
    assert stat.S_IMODE(SCRIPT.stat().st_mode) & 0o100, "logins.sh is not executable"
    text = SCRIPT.read_text(encoding="ascii")
    assert text.startswith("#!/bin/sh\n") and "\nset -eu\n" in text
    assert subprocess.run(["sh", "-n", str(SCRIPT)], capture_output=True).returncode == 0
    bashisms = [r"\[\[\s", r"\blocal -n\b", r"(?m)(^|[\s=])\$'", r"&>", r"\w=\("]
    bashisms += [rf"(?m)(^|\s){word}\s" for word in ("function", "source", "declare")]
    for pattern in bashisms:
        assert not re.search(pattern, text), pattern
    assert not re.search(r"(?i)password=(?![$\"])\S", text), "a password value is in the file"


def test_h10_logins_sh_calls_psql_once_and_sends_the_six_roles_in_order(tmp_path):
    argv_log, stdin_log = psql_spy(tmp_path)
    env = logins_env(tmp_path)
    done = subprocess.run(
        [str(SCRIPT)], env=env, capture_output=True, text=True, timeout=60, check=False
    )
    assert done.returncode == 0, done.stderr
    assert done.stdout == "logins: 6 logins are in place, each a member of exactly one role\n"
    calls = argv_log.read_text(encoding="utf-8").splitlines()
    assert len(calls) == 1
    for flag in ("-h pg.invalid", "-p 5432", "-U admin", "-d kroker_control", "-v ON_ERROR_STOP=1"):
        assert flag in calls[0], flag
    assert CANARY not in calls[0]
    sql = stdin_log.read_text(encoding="utf-8")
    order = [sql.index("BEGIN;")]
    for role in ROLES:
        create = (
            f"CREATE ROLE {LOGIN[role]} LOGIN PASSWORD '{env[PASSWORD_VAR[role]]}' IN ROLE {role};"
        )
        assert create in sql, role
        order.append(sql.index(create))
    order += [sql.index("COMMIT;"), sql.rindex("SELECT")]
    assert order == sorted(order), order
    assert CANARY not in done.stdout + done.stderr
    assert not list((tmp_path / "scratch").iterdir())


@requires_docker
@pytest.mark.docker
def test_h11_apply_on_an_empty_cluster_builds_both_stores_and_the_roles(stack):
    stack.reset()
    names = stack.name("h11")
    done = stack.cli(names)
    assert done.returncode == 0, done.stderr
    control, data = names["KROKER_CONTROL_DB"], names["KROKER_DATA_DB"]
    databases = {row[0] for row in stack.rows("postgres", "SELECT datname FROM pg_database")}
    assert set(names.values()) <= databases
    assert _tables(stack, control, "public") == 37  # + secret_ref (T418 part 2)
    assert _tables(stack, control, "kroker_migration") == 1
    assert {s: _tables(stack, data, s) for s in ("agent", "system", "secrets", "gateway")} == {
        "agent": 12, "system": 21, "secrets": 1, "gateway": 1,
    }  # fmt: skip
    for db, kind in ((control, "control"), (data, "data")):
        packaged = sorted((VERSIONS / kind).glob("*.sql"))
        expected = [
            (number, path.name, hashlib.sha256(path.read_bytes()).hexdigest())
            for number, path in enumerate(packaged, 1)
        ]
        assert stack.ledger(db) == expected, db
        for path in packaged:
            assert f"{db}: applied {path.name}" in done.stdout, path.name
    roles = stack.rows(
        control, "SELECT rolname, rolcanlogin FROM pg_roles WHERE rolname = ANY(%s)",
        (list(ROLES),),
    )  # fmt: skip
    assert sorted(roles) == sorted((role, False) for role in ROLES)


@requires_docker
@pytest.mark.docker
def test_h12_a_second_apply_changes_nothing_and_says_up_to_date(stack):
    stack.reset()
    names = stack.name("h12")
    first = stack.cli(names)
    assert first.returncode == 0, first.stderr
    before = _state(stack, names)
    second = stack.cli(names)
    assert second.returncode == 0, second.stderr
    assert "up to date" in second.stdout
    assert _state(stack, names) == before


@requires_docker
@pytest.mark.docker
def test_h13_each_login_logs_in_is_one_role_member_and_the_roles_stay_closed(stack):
    stack.reset()
    names = stack.name("h13")
    assert stack.cli(names).returncode == 0
    control = names["KROKER_CONTROL_DB"]
    done, passwords = stack.logins({"KROKER_CONTROL_DB": control})
    assert done.returncode == 0, done.stderr
    for role in ROLES:
        who = stack.rows(
            control, "SELECT current_user", user=LOGIN[role], password=passwords[role]
        )  # fmt: skip
        assert who == [(LOGIN[role],)], role
        member_of = stack.rows(
            control,
            "SELECT r.rolname FROM pg_auth_members m JOIN pg_roles r ON r.oid = m.roleid "
            "JOIN pg_roles l ON l.oid = m.member WHERE l.rolname = %s",
            (LOGIN[role],),
        )  # fmt: skip
        assert member_of == [(role,)], role
    closed = stack.rows(
        control, "SELECT rolname FROM pg_roles WHERE rolname = ANY(%s) AND rolcanlogin",
        (list(ROLES),),
    )  # fmt: skip
    assert closed == []
    logins = list(LOGIN.values())
    auth = "SELECT rolname, rolpassword FROM pg_authid WHERE rolname = ANY(%s)"
    before = sorted(stack.rows("postgres", auth, (logins,)))
    again, other = stack.logins({"KROKER_CONTROL_DB": control})
    assert again.returncode == 0, again.stderr
    assert other != passwords
    assert sorted(stack.rows("postgres", auth, (logins,))) == before


@requires_docker
@pytest.mark.docker
def test_h14_the_agent_login_is_refused_on_system_and_is_limited_not_broken(stack):
    stack.reset()
    names = stack.name("h14")
    assert stack.cli(names).returncode == 0
    done, passwords = stack.logins({"KROKER_CONTROL_DB": names["KROKER_CONTROL_DB"]})
    assert done.returncode == 0, done.stderr
    psycopg = importlib.import_module("psycopg")
    login, password = LOGIN["kroker_agent"], passwords["kroker_agent"]
    with stack.connect(names["KROKER_DATA_DB"], login, password) as conn:
        for sql in (
            "INSERT INTO system.task_state DEFAULT VALUES",
            "UPDATE system.task_state SET nonexistent_column = 1",
        ):  # fmt: skip
            with pytest.raises(psycopg.errors.InsufficientPrivilege) as refused:
                conn.execute(sql)
            assert refused.value.sqlstate == "42501", sql
        assert conn.execute("SELECT count(*) FROM agent.board_task").fetchone() == (0,)


# --- Round B (qa-chaos): c01-c10, appended below Round A's tests --------------------------------

BOOM = "CREATE TABLE public.boom (i int);\nSELECT 1/0;\n"
OK = "CREATE TABLE public.ok_thing (i int);\n"


def _versions(root: Path, *extra: tuple[str, str, str]) -> Path:
    """A copy of the packaged versions at `root`, plus the (database, name, text) files given."""
    shutil.copytree(VERSIONS, root, ignore=shutil.ignore_patterns("__pycache__"))
    _write(root, {f"{db}/{name}": text for db, name, text in extra})
    return root


def _has(stack: Stack, db: str, table: str) -> bool:
    return stack.rows(db, "SELECT to_regclass(%s) IS NOT NULL", (f"public.{table}",))[0][0]


def _script(env: dict[str, str], *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [str(SCRIPT), *args], env=env, capture_output=True, text=True, timeout=60, check=False
    )


def _assert_refused(done, var: str, tmp_path: Path, argv_log: Path) -> None:
    assert done.returncode == 1, done.stdout + done.stderr
    assert done.stderr.strip() and (not var or var in done.stderr), done.stderr
    assert not argv_log.exists(), "psql was called"
    assert CANARY not in done.stdout + done.stderr
    assert not list((tmp_path / "scratch").iterdir())


def _packaged_control() -> int:
    """How many control versions are packaged: the c-rows' extra files come after them."""
    found = mod().read_versions(VERSIONS)
    assert not isinstance(found, str), found
    return len(found["control"])


def _packaged_data() -> int:
    """How many data versions are packaged (T426 added 0002_artifact_meta.sql)."""
    found = mod().read_versions(VERSIONS)
    assert not isinstance(found, str), found
    return len(found["data"])


@requires_docker
@pytest.mark.docker
def test_c01_a_failed_version_rolls_back_and_the_applied_one_stays(stack, tmp_path):
    stack.reset()
    names = stack.name("c01")
    control = names["KROKER_CONTROL_DB"]
    base = _packaged_control()
    boom_name = f"{base + 1:04d}_boom.sql"
    boom = _versions(tmp_path / "boom", ("control", boom_name, BOOM))
    failed = stack.cli(names, versions=boom)
    assert failed.returncode == 1, failed.stderr
    assert boom_name in failed.stderr
    assert not _has(stack, control, "boom")
    assert len(stack.ledger(control)) == base
    ok_name = f"{base + 1:04d}_ok.sql"
    ok = _versions(tmp_path / "ok", ("control", ok_name, OK))
    done = stack.cli(names, versions=ok)
    assert done.returncode == 0, done.stderr
    assert _has(stack, control, "ok_thing") and len(stack.ledger(control)) == base + 1
    again = stack.cli(names, versions=ok)
    assert again.returncode == 0 and "up to date" in again.stdout, again.stdout


@requires_docker
@pytest.mark.docker
@pytest.mark.parametrize("change", ["comment", "removed"])
def test_c02_an_applied_version_that_changed_stops_the_run(stack, tmp_path, change):
    stack.reset()
    names = stack.name("c02")
    control = names["KROKER_CONTROL_DB"]
    assert stack.cli(names).returncode == 0
    before = _state(stack, names)
    base = _packaged_control()
    edited = _versions(tmp_path / "edited", ("control", f"{base + 1:04d}_ok.sql", OK))
    frozen = edited / "control" / "0001_frozen_ddl.sql"
    if change == "removed":
        frozen.unlink()
    else:
        frozen.write_text(frozen.read_text(encoding="utf-8") + "-- edited\n", encoding="utf-8")
    done = stack.cli(names, versions=edited)
    assert done.returncode == 1, done.stderr
    assert "0001" in done.stderr
    assert _state(stack, names) == before
    assert not _has(stack, control, "ok_thing")


@requires_docker
@pytest.mark.docker
def test_c03_a_held_lock_refuses_the_run_quickly_and_nothing_applies(stack, tmp_path):
    stack.reset()
    names = stack.name("c03")
    control = names["KROKER_CONTROL_DB"]
    assert stack.cli(names).returncode == 0
    base = _packaged_control()
    pending = _versions(tmp_path / "pending", ("control", f"{base + 1:04d}_ok.sql", OK))
    with stack.connect(control) as conn:
        conn.execute("SELECT pg_advisory_lock(%s)", (mod().LOCK_KEY,))
        started = time.monotonic()
        held = stack.cli(names, versions=pending)
        elapsed = time.monotonic() - started
    assert held.returncode == 1 and elapsed < 15, held.stderr
    assert "another" in held.stderr
    assert len(stack.ledger(control)) == base and not _has(stack, control, "ok_thing")
    done = stack.cli(names, versions=pending)
    assert done.returncode == 0, done.stderr
    assert _has(stack, control, "ok_thing") and len(stack.ledger(control)) == base + 1


@requires_docker
@pytest.mark.docker
def test_c04_a_failed_control_version_leaves_the_data_store_untouched(stack, tmp_path):
    stack.reset()
    names = stack.name("c04")
    data = names["KROKER_DATA_DB"]
    assert stack.cli(names).returncode == 0
    boom_name = f"{_packaged_control() + 1:04d}_boom.sql"
    ok_name = f"{_packaged_data() + 1:04d}_ok.sql"
    both = _versions(
        tmp_path / "both",
        ("control", boom_name, BOOM),
        ("data", ok_name, "CREATE TABLE public.data_ok (i int);\n"),
    )
    done = stack.cli(names, versions=both)
    assert done.returncode == 1 and boom_name in done.stderr, done.stderr
    assert len(stack.ledger(data)) == _packaged_data()
    assert not _has(stack, data, "data_ok")


@requires_docker
@pytest.mark.docker
def test_c05_a_usage_error_touches_no_database(stack):
    stack.reset()
    names = stack.name("c05")
    names["TEMPORAL_DB"] = "bad name"
    query = "SELECT datname FROM pg_database ORDER BY 1"
    before = stack.rows("postgres", query)
    done = stack.cli(names)
    assert done.returncode == 2 and done.stdout == "", done.stderr
    after = stack.rows("postgres", query)
    assert after == before and not set(names.values()) & {row[0] for row in after}


def test_c06_pack_refuses_a_later_version_and_a_docs_dir_without_roles(
    tmp_path, monkeypatch, capsys
):
    runner = mod()
    target = _versions(tmp_path / "versions")
    for stale in target.rglob("*.sql"):
        if stale.name != "0001_frozen_ddl.sql":
            stale.unlink()
    assert runner.pack(DOCS, target) == 0
    _write(target, {"control/0002_later.sql": "SELECT 1;\n"})
    snapshot = {p: p.read_bytes() for p in sorted(target.rglob("*.sql"))}
    assert runner.pack(DOCS, target) == 1
    monkeypatch.chdir(REPO_ROOT)
    out, _err = capsys.readouterr()  # only the CLI call below is judged
    assert out == "packaged control/0001_frozen_ddl.sql\npackaged data/0001_frozen_ddl.sql\n"
    assert mod().main(["pack"], {"KROKER_MIGRATE_VERSIONS_DIR": str(target)}) == 1
    out, err = capsys.readouterr()
    assert out == "" and "frozen" in err and err.startswith("kroker_migrate: "), err
    assert {p: p.read_bytes() for p in sorted(target.rglob("*.sql"))} == snapshot
    partial = tmp_path / "docs"
    shutil.copytree(DOCS, partial, ignore=shutil.ignore_patterns("roles.sql"))
    fresh = tmp_path / "fresh"
    (fresh / "control").mkdir(parents=True)
    (fresh / "data").mkdir()
    assert runner.pack(partial, fresh) == 2
    assert not any(fresh.rglob("*.sql"))


def _refused_cases() -> list:
    """c07's table: each secret unset, empty or blank; a password with a quote, a backslash or a
    newline; a bad host, port or control name; one argument."""
    cases = []
    for var in ("SQL_PASSWORD", *PASSWORD_VAR.values()):
        for value in (None, "", "   "):
            cases.append(pytest.param(var, {var: value}, (), id=f"{var}={value!r}"))
    quoted = PASSWORD_VAR["kroker_control"]
    for bad in ("pa'ss", "pa\\ss", "pa\nss", "pa$ss"):
        cases.append(pytest.param(quoted, {quoted: bad}, (), id=f"{quoted}={bad!r}"))
    bad_values = [
        ("SQL_HOST", ""), ("SQL_HOST", "pg host"), ("SQL_PORT", "abc"), ("SQL_PORT", "0"),
        ("SQL_PORT", "70000"), ("KROKER_CONTROL_DB", "1abc"), ("KROKER_CONTROL_DB", "bad name"),
        ("KROKER_CONTROL_DB", "a" * 64),
    ]  # fmt: skip
    cases += [pytest.param(var, {var: v}, (), id=f"{var}={v!r}") for var, v in bad_values]
    cases.append(pytest.param("", {}, ("extra",), id="argument"))
    return cases


@pytest.mark.parametrize(("var", "over", "args"), _refused_cases())
def test_c07_logins_sh_refuses_a_bad_invocation_before_it_calls_psql(tmp_path, var, over, args):
    argv_log, _ = psql_spy(tmp_path)
    done = _script(logins_env(tmp_path, **over), *args)
    _assert_refused(done, var, tmp_path, argv_log)


def test_c07_a_psql_bin_that_is_no_executable_file_is_refused(tmp_path):
    argv_log, _ = psql_spy(tmp_path)
    plain = tmp_path / "psql-plain"
    plain.write_text("#!/bin/sh\nexit 0\n", encoding="ascii")
    plain.chmod(0o644)
    done = _script(logins_env(tmp_path, PSQL_BIN=str(plain)))
    _assert_refused(done, "PSQL_BIN", tmp_path, argv_log)


def test_c08_a_psql_failure_is_refused_and_its_error_line_keeps_no_secret(tmp_path):
    psql_spy(tmp_path, code=3, stderr=f"ERROR:  boom {CANARY}")
    done = _script(logins_env(tmp_path))
    assert done.returncode == 1 and "ERROR" in done.stderr and "boom" in done.stderr, done.stderr
    assert CANARY not in done.stdout + done.stderr


def test_c08_a_login_that_does_not_log_in_is_refused_by_name(tmp_path):
    psql_spy(tmp_path, verdict="f")
    done = _script(logins_env(tmp_path))
    assert done.returncode == 1, done.stdout
    assert any(login in done.stderr for login in LOGIN.values()), done.stderr
    assert CANARY not in done.stdout + done.stderr


def test_c08_an_empty_verdict_list_is_refused(tmp_path):
    psql_spy(tmp_path)
    (tmp_path / "bin" / "psql").write_text("#!/bin/sh\ncat > /dev/null\n", encoding="ascii")
    done = _script(logins_env(tmp_path))
    assert done.returncode == 1 and done.stderr.strip(), done.stderr
    assert CANARY not in done.stdout + done.stderr


@pytest.mark.parametrize(
    ("dsn", "code"),
    [
        (f"postgresql://postgres:{CANARY}@127.0.0.1:1/postgres?connect_timeout=2", 1),
        (f"bad key={CANARY}", 2),
        (f"password='{CANARY}", 2),
    ],
)
def test_c09_an_unreachable_or_unparsable_dsn_is_refused_without_its_secret(capsys, dsn, code):
    assert mod().main(["apply"], {"KROKER_MIGRATE_DSN": dsn}) == code
    out, err = capsys.readouterr()
    assert err.startswith("kroker_migrate: ") and CANARY not in out + err, err


@requires_docker
@pytest.mark.docker
def test_c10_the_server_log_shows_statements_but_no_login_password(stack):
    stack.reset()
    names = stack.name("c10")
    assert stack.cli(names).returncode == 0
    stack.run("postgres", "ALTER SYSTEM SET log_statement = 'all'")
    try:
        stack.rows("postgres", "SELECT pg_reload_conf()")
        poll(lambda: stack.rows("postgres", "SHOW log_statement")[0][0] == "all", "logging")
        stack.run("postgres", "CREATE TABLE public.t104_c10_marker (i int)")
        done, passwords = stack.logins({"KROKER_CONTROL_DB": names["KROKER_CONTROL_DB"]})
        assert done.returncode == 0, done.stderr
        log = docker("logs", stack.pg)
        text = log.stdout + log.stderr
        assert "t104_c10_marker" in text
        assert not [p for p in passwords.values() if p in text]
    finally:
        stack.run("postgres", "DROP TABLE IF EXISTS public.t104_c10_marker")
        stack.run("postgres", "ALTER SYSTEM RESET log_statement")
        stack.rows("postgres", "SELECT pg_reload_conf()")


@requires_docker
@pytest.mark.docker
def test_c11_a_login_that_may_not_read_the_ledger_is_refused_in_one_line(stack):
    """A failure outside a version's own transaction (here: the ledger SELECT under a login with
    no grant) is one kroker_migrate line, not a traceback."""
    stack.reset()
    names = stack.name("c11")
    assert stack.cli(names).returncode == 0
    control = names["KROKER_CONTROL_DB"]
    stack.run("postgres", "CREATE ROLE t104_reader LOGIN PASSWORD 'reader'")
    dsn = f"postgresql://t104_reader:reader@127.0.0.1:{stack.port}/{control}?connect_timeout=5"
    done = stack.cli({**names, "KROKER_MIGRATE_DSN": dsn})
    assert done.returncode == 1, done.stdout + done.stderr
    lines = done.stderr.splitlines()
    assert len(lines) == 1 and "Traceback" not in done.stderr, done.stderr
    assert lines[0].startswith(f"kroker_migrate: {control}: "), done.stderr
    assert "permission denied" in lines[0]


META_TYPES = (
    ("title", "text"),
    ("kind", "text"),
    ("approved_by", "text"),
    ("soft_score", "double precision"),
    ("decided_at", "timestamp with time zone"),
)


@requires_docker
@pytest.mark.docker
def test_h25_apply_adds_the_five_meta_columns_as_nullable_and_records_both_data_versions(stack):
    """T426: migration 0002 adds the artifact meta columns to a store that already holds version 1
    and nothing else changes; the ledger holds both data versions."""
    stack.reset()
    names = stack.name("h25")
    done = stack.cli(names)
    assert done.returncode == 0, done.stderr
    data = names["KROKER_DATA_DB"]
    found = stack.rows(
        data,
        "SELECT column_name, data_type, is_nullable FROM information_schema.columns"
        " WHERE table_schema = 'system' AND table_name = 'board_artifact_version'"
        " AND column_name = ANY(%s)",
        (list(name for name, _ in META_TYPES),),
    )  # fmt: skip
    assert sorted(found) == sorted((name, kind, "YES") for name, kind in META_TYPES), found
    assert [row[1] for row in stack.ledger(data)] == [
        "0001_frozen_ddl.sql",
        "0002_artifact_meta.sql",
    ]  # fmt: skip
