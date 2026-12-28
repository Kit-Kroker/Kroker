"""``sdlc secrets set <name>`` and ``sdlc secrets rotate`` (027 T213).

The value comes from stdin only: never an argument, so never in a shell history or a process
list. Every failure is one line on stderr and exit 1, and no line holds a value, a key or a DSN.
"""

from __future__ import annotations

import argparse
import getpass
import logging
import sys


class _NoStrayArguments(argparse.ArgumentParser):
    """argparse quotes an argument it does not know, and here that argument is most likely the
    secret itself: refuse it without saying what it was (exit 2, like any usage error)."""

    def parse_known_args(self, args=None, namespace=None):
        parsed, extras = super().parse_known_args(args, namespace)
        if extras:
            self.error("unexpected argument; a secret value is read from stdin, never given here")
        return parsed, extras


def add_secrets_parser(sub: argparse._SubParsersAction) -> None:
    secrets = sub.add_parser("secrets", help="set and rotate the install's secrets")
    verbs = secrets.add_subparsers(
        dest="secrets_cmd", required=True, parser_class=_NoStrayArguments
    )
    put = verbs.add_parser("set", help="store a secret; the value is read from stdin")
    put.add_argument("name", help="company/<name> or project/<id>/<name>")
    put.add_argument("--by", default=None, help="who is setting it; default cli:<os user>")
    verbs.add_parser("rotate", help="re-wrap every secret under the current install key")


def _prompt() -> str:
    """One line typed at a terminal, not echoed. A terminal takes about 4 KiB on one line:
    pipe a longer value."""
    try:
        import termios
    except ImportError:  # Windows
        return getpass.getpass("secret value: ")
    fd = sys.stdin.fileno()
    before = termios.tcgetattr(fd)
    quiet = termios.tcgetattr(fd)
    quiet[3] &= ~termios.ECHO
    termios.tcsetattr(fd, termios.TCSAFLUSH, quiet)
    try:
        sys.stderr.write("secret value: ")
        sys.stderr.flush()
        return sys.stdin.readline()
    finally:
        termios.tcsetattr(fd, termios.TCSAFLUSH, before)
        sys.stderr.write("\n")


def _read_value() -> str:
    """Stdin as text, less one trailing newline and nothing else."""
    from .backend import MAX_VALUE_BYTES, SecretValueError

    if sys.stdin.isatty():
        text = _prompt()
    else:
        # one byte past the limit and a CRLF: enough to tell "too long" without reading it all
        data = sys.stdin.buffer.read(MAX_VALUE_BYTES + 3)
        decoded: str | None = None
        try:
            decoded = data.decode("utf-8")
        except UnicodeDecodeError:
            decoded = None
        if decoded is None:
            raise SecretValueError("the value on stdin is not UTF-8")
        text = decoded
    if text.endswith("\r\n"):
        return text[:-2]
    return text.removesuffix("\n")


def _run(args: argparse.Namespace) -> None:
    from ..storage.postgres import RolePools
    from .backend import ROLE, Keyring, PostgresSecretsBackend, check_name

    keyring = Keyring.from_env()
    if args.secrets_cmd == "set":
        check_name(args.name)
    with RolePools.from_env(roles=(ROLE,)) as pools:
        store = PostgresSecretsBackend(pools, keyring)
        if args.secrets_cmd == "rotate":
            print(f"re-wrapped {store.rotate()} secret(s) under the current key")
            return
        by = f"cli:{getpass.getuser()}" if args.by is None else args.by
        meta = store.set(args.name, _read_value(), by)
        print(f"set {meta.name} at {meta.set_at.isoformat()}")


def run_secrets(args: argparse.Namespace) -> int:
    """Runs one verb; 0, or 1 with one line on stderr."""
    import psycopg

    from ..storage.postgres import DataStoreConfigError
    from .backend import SecretsError

    # the pool's own warnings would be further lines on stderr, and name the host and login
    pool_log = logging.getLogger("psycopg.pool")
    level = pool_log.level
    pool_log.setLevel(logging.CRITICAL + 1)
    try:
        _run(args)
        return 0
    except (SecretsError, DataStoreConfigError) as exc:
        message = str(exc)
    except psycopg.Error as exc:  # a PoolTimeout is one; its text may quote the connection
        message = f"the data store failed ({type(exc).__name__})"
    except KeyboardInterrupt:
        message = "interrupted"
    finally:
        pool_log.setLevel(level)
    print(f"sdlc secrets: {message}", file=sys.stderr)
    return 1
