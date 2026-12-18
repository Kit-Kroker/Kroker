"""One connection pool per data-store role (027 T105): how an activity or a service reaches
Kroker's Postgres data stores, and from nowhere else.

    pools = RolePools.from_env(roles=("kroker_system",))     at boot: nothing connects
    with pools.connection("kroker_system") as conn:          in an activity or a service
        conn.execute(...)

Boot. A worker names the roles it asks for. One that the environment does not give, or gives
blank or unparsable, raises :class:`DataStoreConfigError` there, before any pool is built and
before anything connects. The message names the variable and never a value: a DSN holds a
password, and libpq's own text can quote a part of the string.

Opened only inside activities and services. A pool is built closed, and boot opens nothing: not
even to look, so a wrong password or an unreachable host is seen at the first borrow, never at
boot. The first ``connection(role)`` opens the pool of that role, and that call belongs in an
activity or a service. No workflow module imports this package, and the package imports the
standard library, ``psycopg`` and ``psycopg_pool`` alone; tests/platform/test_storage_postgres.py
proves both.

The login is the role's and the pool adds nothing to it: the server decides what a connection
may do (AS-PLT-08).
"""

from __future__ import annotations

import os
import threading
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager

import psycopg
from psycopg.conninfo import conninfo_to_dict
from psycopg_pool import ConnectionPool

ROLES = (
    "kroker_agent",
    "kroker_gateway",
    "kroker_system",
    "kroker_secrets",
    "kroker_harness",
)
"""The five data-store roles of the design, in the canonical order of docs/data-model/zones.md.
``kroker_control`` is not among them: the control store is the control plane's."""

DSN_PREFIX = "KROKER_DATA_DSN_"
MAX_SIZE_VAR = "KROKER_DATA_POOL_MAX_SIZE"
DEFAULT_MAX_SIZE = 8
MAX_SIZE_RANGE = (1, 100)
MIN_SIZE = 0
"""No idle connection is held for a role that is doing nothing."""


class DataStoreConfigError(ValueError):
    """The environment does not give a role the worker asked for, or gives it badly."""


def dsn_variable(role: str) -> str:
    """The variable that gives a role its DSN: kroker_system -> KROKER_DATA_DSN_SYSTEM."""
    return DSN_PREFIX + role.removeprefix("kroker_").upper()


def _max_size(environ: Mapping[str, str]) -> int:
    raw = environ.get(MAX_SIZE_VAR, "").strip()
    low, high = MAX_SIZE_RANGE
    if not raw:
        return DEFAULT_MAX_SIZE
    # isdigit() alone is true for a Unicode digit that int() refuses, or reads as another number
    if raw.isascii() and raw.isdigit() and low <= int(raw) <= high:
        return int(raw)
    raise DataStoreConfigError(f"{MAX_SIZE_VAR} must be an integer from {low} to {high}")


def _pool(
    role: str, dsn: str, settings: Mapping[str, str | int | None], max_size: int
) -> ConnectionPool:
    """A closed pool: ``open=False`` so that building it starts no thread and no connection."""
    return ConnectionPool(
        dsn,
        min_size=MIN_SIZE,
        max_size=max_size,
        open=False,
        check=ConnectionPool.check_connection,
        name=role,
        kwargs={"application_name": str(settings.get("application_name") or role)},
    )


class RolePools:
    """One connection pool per database role the worker was given, opened on first use."""

    def __init__(self, pools: dict[str, ConnectionPool]) -> None:
        self._pools = pools
        self._lock = threading.Lock()
        self._closed = False

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None, roles: Sequence[str] = ()) -> RolePools:
        """What a worker calls at boot with the roles it asks for. ``env`` None means
        ``os.environ``. Everything is checked before any pool is built."""
        environ = os.environ if env is None else env
        for role in roles:
            if role not in ROLES:
                raise DataStoreConfigError(f"{role!r} is not a data-store role: {', '.join(ROLES)}")
        asked = [role for role in ROLES if role in set(roles)]
        parsed: dict[str, tuple[str, Mapping[str, str | int | None]]] = {}
        for role in asked:
            variable = dsn_variable(role)
            dsn = environ.get(variable, "").strip()
            if not dsn:
                raise DataStoreConfigError(f"{variable} is required")
            try:
                parsed[role] = (dsn, conninfo_to_dict(dsn))
            except (psycopg.Error, ValueError):
                # libpq's own text may quote a part of the string: it is never printed.
                raise DataStoreConfigError(f"{variable} is not a valid connection string") from None
        if not parsed:
            return cls({})  # no role asked for: nothing else is read
        max_size = _max_size(environ)
        pools = {
            role: _pool(role, dsn, settings, max_size) for role, (dsn, settings) in parsed.items()
        }
        return cls(pools)

    @property
    def roles(self) -> frozenset[str]:
        return frozenset(self._pools)

    def pool(self, role: str) -> ConnectionPool:
        """The pool of a role the worker was given; ``name`` is the role."""
        try:
            return self._pools[role]
        except KeyError:
            raise DataStoreConfigError(
                f"{role} was not given to this worker: {dsn_variable(role)}"
            ) from None

    @contextmanager
    def connection(self, role: str, timeout: float | None = None) -> Iterator[psycopg.Connection]:
        """A connection of the role's pool: commits on success, rolls back on an exception. The
        pool opens here the first time the role is used, and only here."""
        pool = self.pool(role)
        with self._lock:
            if not self._closed and pool.closed:
                pool.open()
        with pool.connection(timeout=timeout) as conn:
            yield conn

    def close(self) -> None:
        """Closes every pool; a later ``connection()`` raises ``psycopg_pool.PoolClosed``."""
        with self._lock:
            self._closed = True
            pools = list(self._pools.values())
        for pool in pools:
            if not pool.closed:
                pool.close()

    def __enter__(self) -> RolePools:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()
