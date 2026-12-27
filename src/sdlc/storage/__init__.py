"""Access to Kroker's Postgres data stores: one connection pool per database role.

:mod:`sdlc.storage.postgres` is the only module today; this package re-exports its names.
The pools are for activities and services, and no workflow module imports this package.
"""

from .postgres import DSN_PREFIX, ROLES, DataStoreConfigError, RolePools, dsn_variable

__all__ = ["DSN_PREFIX", "ROLES", "DataStoreConfigError", "RolePools", "dsn_variable"]
