"""Tests for T074 ruled generator mends (F-T74-b allOf normalizer + F-T74-c email mapping)."""

from __future__ import annotations

import importlib
import sys
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path

from scripts.contracts import codegen_python as cp


@contextmanager
def isolate_kroker_api(output: Path) -> Iterator[Callable[[str], object]]:
    """Import generated modules from `output`, hiding any installed `src/kroker_api`."""
    saved_path = list(sys.path)
    saved_mods = {
        n: sys.modules.pop(n) for n in list(sys.modules) if n.split(".")[0] == "kroker_api"
    }
    sys.path[:] = [str(output), *(p for p in saved_path if not (Path(p) / "kroker_api").is_dir())]
    importlib.invalidate_caches()
    try:
        yield importlib.import_module
    finally:
        sys.path[:] = saved_path
        for name in [n for n in sys.modules if n.split(".")[0] == "kroker_api"]:
            del sys.modules[name]
        sys.modules.update(saved_mods)
        importlib.invalidate_caches()


def test_t74_generator_flags_and_allof_normalizer() -> None:
    # F-T74-b + F-T74-c: generator flags
    assert "--keep-field-defaults-off-branch-roots" in cp.GENERATOR_FLAGS
    assert "--type-mappings" in cp.GENERATOR_FLAGS
    idx = cp.GENERATOR_FLAGS.index("--type-mappings")
    assert cp.GENERATOR_FLAGS[idx + 1] == "email=string"

    # F-T74-b: Case 1 (enum-$ref narrowing) + Case 2 (contradictory oneOf branch pruning)
    doc = {
        "openapi": "3.1.0",
        "info": {"title": "t", "version": "1"},
        "components": {
            "schemas": {
                "ProblemCode": {"type": "string", "enum": ["unauthenticated", "forbidden"]},
                "Problem": {
                    "type": "object",
                    "required": ["status", "code"],
                    "properties": {
                        "status": {"type": "integer"},
                        "code": {"$ref": "#/components/schemas/ProblemCode"},
                    },
                },
                "Problem401": {
                    "allOf": [
                        {"$ref": "#/components/schemas/Problem"},
                        {
                            "type": "object",
                            "properties": {
                                "status": {"const": 401},
                                "code": {"const": "unauthenticated"},
                            },
                        },
                    ]
                },
                "ChainMode": {"type": "string", "const": "chain"},
                "SwarmMode": {"type": "string", "const": "swarm"},
                "BaseRun": {
                    "type": "object",
                    "required": ["id"],
                    "properties": {"id": {"type": "string"}},
                    "oneOf": [
                        {
                            "type": "object",
                            "required": ["mode", "steps"],
                            "properties": {
                                "mode": {"$ref": "#/components/schemas/ChainMode"},
                                "steps": {"type": "integer"},
                            },
                        },
                        {
                            "type": "object",
                            "required": ["mode", "agents"],
                            "properties": {
                                "mode": {"$ref": "#/components/schemas/SwarmMode"},
                                "agents": {"type": "integer"},
                            },
                        },
                    ],
                },
                "ChainRun": {
                    "allOf": [
                        {"$ref": "#/components/schemas/BaseRun"},
                        {"type": "object", "properties": {"extra": {"type": "string"}}},
                    ],
                    "properties": {"mode": {"$ref": "#/components/schemas/ChainMode"}},
                },
            }
        },
    }
    normalized = cp.normalize_allof_for_mypy(doc)
    p401 = normalized["components"]["schemas"]["Problem401"]
    assert "allOf" not in p401
    assert p401["properties"]["code"] == {"const": "unauthenticated"}
    assert set(p401["required"]) == {"status", "code"}

    chain = normalized["components"]["schemas"]["ChainRun"]
    assert "allOf" not in chain
    assert "steps" in chain["properties"]
    assert "agents" not in chain["properties"]
    assert "extra" in chain["properties"]
