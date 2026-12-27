"""027 T113 (stage BE-1): the five places that connect to Temporal read their TLS setting from
the one reader, and a wrong setting is never mistaken for the network's.

Round 1 of the reviewer gate found the defect these rows pin. The demo's connect site imported
``sdlc.demo.temporal_tls`` (one dot too few), and because the import sat inside the site's retry
loop, the demo reported "cannot reach Temporal" in every profile and never connected. No tool saw
it: h17 of tests/platform/test_compose_prod.py checks each site's text for the call, and mypy's
``ignore_missing_imports`` silences a missing module. So t01 resolves the import each site uses,
wherever it sits, and t02 and t03 run the demo's site.
"""

from __future__ import annotations

import ast
import asyncio
import importlib
import importlib.util
import sys
from pathlib import Path

import pytest

import sdlc.demo.__main__ as demo
import sdlc.temporal_tls
from sdlc.temporal_tls import TemporalTLSConfigError

CONNECT_SITES = (
    "sdlc/worker.py",
    "sdlc/cli.py",
    "sdlc/operator/runtime.py",
    "sdlc/benchmarks/cli.py",
    "sdlc/demo/__main__.py",
)
SRC = Path(sdlc.__file__).parent.parent  # src/: the sites are named from here
TLS_ENV = ("TEMPORAL_TLS_CA", "TEMPORAL_TLS_CERT", "TEMPORAL_TLS_KEY", "TEMPORAL_TLS_SERVER_NAME")


def reader_imports(rel: str):
    """Every ``from …temporal_tls import …`` of one site, each resolved to a module name."""
    tree = ast.parse((SRC / rel).read_text(encoding="utf-8"))
    package = ".".join(Path(rel).parts[:-1])
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and any(a.name == "tls_from_env" for a in node.names):
            if node.level:  # relative: resolved against the site's own package
                yield importlib.util.resolve_name("." * node.level + (node.module or ""), package)
            else:
                yield node.module


@pytest.mark.parametrize("rel", CONNECT_SITES, ids=[p.replace("/", ":") for p in CONNECT_SITES])
def test_t01_each_site_imports_the_one_reader_and_the_import_resolves(rel: str) -> None:
    names = list(reader_imports(rel))
    assert len(names) == 1, (rel, names)
    assert names[0] == "sdlc.temporal_tls", (rel, names[0])
    assert importlib.import_module(names[0]) is sdlc.temporal_tls


def test_t02_the_demo_hands_its_client_the_tls_setting(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(demo, "_CONNECT_WAIT_S", 0)
    for name in TLS_ENV:
        monkeypatch.delenv(name, raising=False)
    calls: list[tuple[str, object]] = []

    class Client:
        @staticmethod
        async def connect(host: str, data_converter: object = None, tls: object = None) -> str:
            calls.append((host, tls))
            return "connected"

    assert asyncio.run(demo._connect("temporal:7233", Client, object())) == "connected"
    assert calls == [("temporal:7233", None)]


def test_t03_a_wrong_tls_setting_is_its_own_error_at_once_not_a_failed_connection(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(demo, "_CONNECT_WAIT_S", 30.0)  # the real wait: nothing may sit through it
    monkeypatch.setenv("TEMPORAL_TLS_CA", str(SRC / "no-such-ca.crt"))
    monkeypatch.setenv("TEMPORAL_TLS_CERT", str(SRC / "no-such-client.crt"))
    monkeypatch.setenv("TEMPORAL_TLS_KEY", str(SRC / "no-such-client.key"))

    class Client:
        @staticmethod
        async def connect(*args: object, **kwargs: object) -> str:
            raise AssertionError("a client was asked to connect with a setting that cannot be read")

    with pytest.raises(TemporalTLSConfigError, match="TEMPORAL_TLS_CA"):
        asyncio.run(asyncio.wait_for(demo._connect("temporal:7233", Client, object()), 5))


def test_t04_the_demo_entry_point_reaches_its_connect(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """``python -m sdlc.demo`` again. Round 1 of the gate found, beside the row above, the import
    of ``sdlc.demo.converter``, which does not exist (since aae1357f, 2026-11-19): main() raised
    ModuleNotFoundError before any connect. With no server to reach it must come back from its own
    connect with 1."""
    monkeypatch.setattr(sys, "argv", ["python -m sdlc.demo"])
    monkeypatch.setenv("TEMPORAL_HOST", "127.0.0.1:1")
    monkeypatch.setattr(demo, "_CONNECT_WAIT_S", 0)
    assert asyncio.run(demo.main()) == 1
    assert "cannot reach Temporal at 127.0.0.1:1" in capsys.readouterr().out
