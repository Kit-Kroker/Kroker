"""The queue fields are read by nobody (027 T220).

``harness_queue`` and ``light_queue`` stay on the eight input families as a wire contract, and
nothing reads them: a run routes from the queue it was started on, and an activity goes to its
own class. A read is an attribute access, a ``getattr``-family call, a string key, a keyword or
a parameter naming a field. A field's definition in a model's body is not a read; ``pools.py``
keeps its own parameter of the drain's old harness queue, a different thing with the same name.
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parent.parent / "src" / "sdlc"
FIELDS = ("harness_queue", "light_queue")
GETATTR_FAMILY = {"getattr", "setattr", "hasattr", "delattr"}


def _parse_tree() -> dict[str, ast.Module]:
    root = SRC.parent.parent
    return {
        path.relative_to(root).as_posix(): ast.parse(
            path.read_text(encoding="utf-8"), filename=str(path)
        )
        for path in sorted(SRC.rglob("*.py"))
    }


# ------------------------------------------------------- the queue fields are read by nobody


def _field_readers(tree: ast.Module) -> list[str]:
    """Every read of a run's queue fields in ``tree``: an attribute, a ``getattr``-family call, a
    string key, a keyword or a parameter naming one. A field's definition in a model's class body
    is not a read: it is an annotated assignment to the bare name, none of these shapes."""
    found: list[str] = []

    def visit(node: ast.AST, parent: ast.AST | None) -> None:
        line = getattr(node, "lineno", 0)
        if isinstance(node, ast.Attribute) and node.attr in FIELDS:
            found.append(f"{line}: touches .{node.attr}")
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id in GETATTR_FAMILY
            and len(node.args) >= 2
            and isinstance(node.args[1], ast.Constant)
            and node.args[1].value in FIELDS
        ):
            found.append(f"{line}: {node.func.id}() names {node.args[1].value}")
        if (
            isinstance(node, ast.Constant)
            and isinstance(node.value, str)
            and node.value in FIELDS
            and isinstance(parent, ast.Subscript | ast.Dict)
        ):
            found.append(f"{line}: {node.value!r} used as a key")
        if isinstance(node, ast.keyword) and node.arg in FIELDS:
            found.append(f"{line}: keyword {node.arg}=")
        if isinstance(node, ast.arg) and node.arg in FIELDS:
            found.append(f"{line}: parameter {node.arg}")
        for child in ast.iter_child_nodes(node):
            visit(child, node)

    visit(tree, None)
    return found


def test_no_code_reads_a_run_s_queue_fields() -> None:
    offenders = [
        f"{rel}:{msg}"
        for rel, tree in _parse_tree().items()
        if not rel.endswith("/pools.py")  # the drain's old harness queue is a parameter's name
        for msg in _field_readers(tree)
    ]

    assert not offenders, (
        f"{len(offenders)} read(s) of harness_queue / light_queue: the fields are a wire "
        "contract nothing reads (027 T220)\n" + "\n".join(sorted(offenders))
    )


@pytest.mark.parametrize(
    ("src", "what"),
    [
        pytest.param("x = cfg.light_queue\n", "touches .light_queue", id="attribute"),
        pytest.param(
            "q = getattr(state.config, 'harness_queue', None)\n",
            "names harness_queue",
            id="getattr",
        ),
        pytest.param("cfg.light_queue = 'kroker-light'\n", "touches .light_queue", id="assignment"),
        pytest.param("q = cfg['harness_queue']\n", "used as a key", id="string-key"),
        pytest.param(
            "start(TriageInput(repo_dir='/r', harness_queue=q))\n",
            "keyword harness_queue=",
            id="keyword",
        ),
        pytest.param(
            "def _price(self, light_queue=None):\n    return light_queue\n",
            "parameter light_queue",
            id="parameter",
        ),
        pytest.param("ok = hasattr(cfg, 'light_queue')\n", "names light_queue", id="hasattr"),
    ],
)
def test_the_reader_refusal_catches_each_shape(src: str, what: str) -> None:
    found = _field_readers(ast.parse(src))

    assert found and what in found[0], found


def test_the_reader_refusal_leaves_a_field_definition_alone() -> None:
    src = (
        "class Input(BaseModel):\n"
        "    harness_queue: Annotated[str | None, AfterValidator(v)] = Field(default=None)\n"
        "    light_queue: Annotated[str | None, AfterValidator(v)] = Field(default=None)\n"
    )
    assert _field_readers(ast.parse(src)) == []
