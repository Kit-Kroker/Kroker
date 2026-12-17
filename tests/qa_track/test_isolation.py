"""Q101: the QA track's isolation rules, checked statically (no server, no pytest session here).

The QA track reads only the frozen contract. Its Python (`tests/qa_track/`, the QA-2 files of
`tests/schemathesis/`) may import `sdlc.contracts` and nothing else from `sdlc`, and nothing from
`kroker_server`, `kroker_gateway`, `kroker_migrate` or `ee`. Its TypeScript (`qa/e2e/`) may not
import `interfaces/` outside the generated API client. The scaffolding that makes a `qa_stack` run
safe (the marker, its deselection, and the conftest gate that refuses the stub target) is checked
here too.

Python is scanned with `ast`, so function-level, conditional and aliased imports count, and comments
and string literals never do. TypeScript is scanned after comments are blanked and string literals
are skipped as import keywords; relative specifiers and root-relative `interfaces/...` specifiers
are resolved, bare package names are not."""

from __future__ import annotations

import ast
import importlib.util
import json
import os
import re
import shlex
import tomllib
from collections.abc import Iterable, Iterator
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
from _pytest.mark.expression import Expression

ROOT = Path(__file__).resolve().parents[2]
QA_TRACK = ROOT / "tests" / "qa_track"
CONFTEST = QA_TRACK / "conftest.py"
SCHEMATHESIS = ROOT / "tests" / "schemathesis"
QA_E2E = ROOT / "qa" / "e2e"
PYPROJECT = ROOT / "pyproject.toml"
INTERFACES = ROOT / "interfaces"
GENERATED = ROOT / "interfaces" / "dashboard" / "frontend" / "src" / "api" / "generated"

# The QA-2 files of tests/schemathesis/ named by tasks-qa.md §Stage QA-2; each is checked when
# present.
QA_2_FILES = (
    "test_links_static.py",
    "test_stateful_links.py",
    "permission_matrix.py",
    "test_permission_matrix_gen.py",
    "test_permission_matrix.py",
    "test_idempotency_replay.py",
    "test_contract_scenarios.py",
    "contract_gate_mutations.py",
    "test_contract_gate_mutations_unit.py",
    "qa_live.py",
)

ALLOWED_SDLC = "sdlc.contracts"
FORBIDDEN_TOP_LEVEL = frozenset({"kroker_server", "kroker_gateway", "kroker_migrate", "ee"})

# The TypeScript scanner masks every non-code region before matching import forms: comments and
# regex literals are blanked (the mask keeps every position and newline), string and template
# literals stay intact but are reported as spans — a keyword that sits inside one is no import —
# and a template literal's `${...}` interpolations stay code, because an import there is still an
# import.
_REGEX_KEYWORDS = frozenset(
    {
        "await",
        "case",
        "delete",
        "do",
        "else",
        "in",
        "instanceof",
        "new",
        "of",
        "return",
        "throw",
        "typeof",
        "void",
        "yield",
    }
)
_REGEX_PRECEDERS = frozenset("(,=:[!&|?{};+-*%~^<>")
_TS_FROM = re.compile(
    r"\b(?P<kw>import|export)\b[^;\n]*?\bfrom\s*(?P<q>['\"`])(?P<spec>[^'\"`\n]+)(?P=q)"
)
_TS_SIDE_EFFECT = re.compile(r"\b(?P<kw>import)\s*(?P<q>['\"`])(?P<spec>[^'\"`\n]+)(?P=q)")
_TS_CALL = re.compile(
    r"\b(?P<kw>import|require)\s*\(\s*(?P<q>['\"`])(?P<spec>[^'\"`\n]+)(?P=q)\s*\)"
)
_TS_SUFFIXES = frozenset({".ts", ".tsx", ".mts", ".cts"})


# --- Python: ast scanner -------------------------------------------------------------------------


def _module_problem(name: str) -> list[str]:
    top = name.split(".", 1)[0]
    if top in FORBIDDEN_TOP_LEVEL:
        return [f"imports {name}"]
    if top == "sdlc" and not (name == ALLOWED_SDLC or name.startswith(ALLOWED_SDLC + ".")):
        return [f"imports {name}"]
    return []


def python_violations(source: str) -> list[str]:
    """Each forbidden import or dynamic-load call in `source` as `line N: ...`.

    Relative imports stay in their own package and are not checked. A call that loads a module by
    name (`__import__`, `importlib.import_module`, under any alias) is refused outright, whatever
    its argument: the scanner cannot see what it loads, so QA files import statically. An
    unparsable source is one violation, never a crash."""
    try:
        tree = ast.parse(source)
    except SyntaxError as error:
        return [f"line {error.lineno or 1}: unparsable ({error.msg})"]
    dynamic_names = {"__import__"}
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module == "importlib":
            for alias in node.names:
                if alias.name == "import_module":
                    dynamic_names.add(alias.asname or alias.name)
    found: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                found += [
                    f"line {node.lineno}: {problem}" for problem in _module_problem(alias.name)
                ]
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                continue
            module = node.module or ""
            if module == "sdlc":
                # `from sdlc import contracts` binds the allowed submodule; any other name
                # breaks it.
                for alias in node.names:
                    if f"{module}.{alias.name}" != ALLOWED_SDLC:
                        found.append(f"line {node.lineno}: imports {module}.{alias.name}")
            elif module:
                found += [f"line {node.lineno}: {problem}" for problem in _module_problem(module)]
        elif isinstance(node, ast.Call):
            func = node.func
            name = ""
            if isinstance(func, ast.Name) and func.id in dynamic_names:
                name = func.id
            elif isinstance(func, ast.Attribute) and func.attr == "import_module":
                name = func.attr
            if name:
                found.append(f"line {node.lineno}: dynamic import call {name}()")
    return found


def _python_files(directory: Path) -> Iterator[Path]:
    if directory.is_dir():
        yield from sorted(directory.rglob("*.py"))


# --- TypeScript: specifier scanner ---------------------------------------------------------------


def _string_end(text: str, quote_at: int, hi: int) -> int:
    """The index just past the quoted string that opens at `quote_at` (a `"` or `'`)."""
    quote = text[quote_at]
    j = quote_at + 1
    while j < hi:
        c = text[j]
        if c == "\\":
            j += 2
        elif c == quote:
            return j + 1
        elif c == "\n":
            return j  # an unterminated single-line string ends at its newline
        else:
            j += 1
    return hi


def _regex_end(text: str, slash_at: int, hi: int) -> int:
    """The index just past the regex literal that opens at `slash_at`, flags included."""
    j = slash_at + 1
    in_class = False
    while j < hi:
        c = text[j]
        if c == "\\":
            j += 2
            continue
        if c == "\n":
            break  # an unterminated regex: stop at the newline
        if in_class:
            in_class = c != "]"
        elif c == "[":
            in_class = True
        elif c == "/":
            break
        j += 1
    j += 1
    while j < hi and text[j].isalpha():
        j += 1
    return min(j, hi)


def _regex_can_start(text: str, slash_at: int) -> bool:
    """True when the `/` at `slash_at` opens a regex literal: the token before it is an operator,
    an opener or a keyword — never an identifier, a literal or a closing bracket."""
    i = slash_at - 1
    while i >= 0 and text[i] in " \t\n":
        i -= 1
    if i < 0:
        return True
    if text[i] in _REGEX_PRECEDERS:
        return True
    end = i + 1
    start = end
    while start > 0 and (text[start - 1].isalnum() or text[start - 1] in "_$"):
        start -= 1
    return text[start:end] in _REGEX_KEYWORDS


def _js_mask(text: str) -> tuple[str, list[tuple[int, int]]]:
    """The text with its comments and regex literals blanked, and the spans of its string and
    template-literal segments, which stay intact.

    Every position of the mask matches the input, so the spans index into it. A template
    literal's `${...}` interpolations stay code and contribute no spans — an import there is
    still an import; their inner strings do contribute."""
    out: list[str] = []
    spans: list[tuple[int, int]] = []

    def blank(a: int, b: int) -> str:
        return re.sub(r"[^\n]", " ", text[a:b])

    def template(lo: int, hi: int) -> int:
        out.append("`")
        start = lo + 1
        i = start
        while i < hi:
            c = text[i]
            if c == "\\":
                i += 2
            elif c == "`":
                spans.append((start, i))
                out.append(text[start:i])
                out.append("`")
                return i + 1
            elif text[i : i + 2] == "${":
                spans.append((start, i))
                out.append(text[start:i])
                out.append("${")
                i += 2
                depth = 1
                while i < hi and depth:
                    c = text[i]
                    if c in "'\"":
                        j = _string_end(text, i, hi)
                        spans.append((i, j))
                        out.append(text[i:j])
                        i = j
                    elif c == "`":
                        i = template(i, hi)
                    else:
                        if c == "{":
                            depth += 1
                        elif c == "}":
                            depth -= 1
                        out.append(c)
                        i += 1
                start = i
            else:
                i += 1
        spans.append((start, hi))
        out.append(text[start:hi])
        out.append("`")  # unterminated
        return hi

    i = 0
    hi = len(text)
    while i < hi:
        c = text[i]
        two = text[i : i + 2]
        if two == "//":
            j = text.find("\n", i)
            j = hi if j == -1 else j
            out.append(blank(i, j))
            i = j
        elif two == "/*":
            j = text.find("*/", i + 2)
            j = hi if j == -1 else j + 2
            out.append(blank(i, j))
            i = j
        elif c == "/" and _regex_can_start(text, i):
            j = _regex_end(text, i, hi)
            out.append(blank(i, j))
            i = j
        elif c in "'\"":
            j = _string_end(text, i, hi)
            spans.append((i, j))
            out.append(text[i:j])
            i = j
        elif c == "`":
            i = template(i, hi)
        else:
            out.append(c)
            i += 1
    return "".join(out), spans


def ts_specifiers(text: str) -> list[str]:
    """The module specifiers of the import, export-from, side-effect, dynamic import and require
    forms.

    A keyword that sits inside a string literal is not an import."""
    code, spans = _js_mask(text)

    def in_string(position: int) -> bool:
        return any(start <= position < end for start, end in spans)

    found: set[tuple[int, str]] = set()
    for pattern in (_TS_FROM, _TS_SIDE_EFFECT, _TS_CALL):
        for match in pattern.finditer(code):
            if not in_string(match.start("kw")):
                found.add((match.start("spec"), match.group("spec")))
    return [spec for _, spec in sorted(found)]


def _under(path: Path, base: Path) -> bool:
    return path == base or base in path.parents


def _interface_packages() -> dict[str, Path]:
    """This repository's workspace packages that ship interfaces code, by package.json name:
    importing one reaches `interfaces/` without touching the generated client."""
    found: dict[str, Path] = {}
    for candidate in (INTERFACES / "ui", INTERFACES / "dashboard" / "frontend"):
        manifest = candidate / "package.json"
        if not manifest.is_file():
            continue
        try:
            name = json.loads(manifest.read_text(encoding="utf-8")).get("name")
        except (OSError, ValueError):
            continue
        if isinstance(name, str) and name:
            found[name] = candidate
    return found


def _ts_target(source: Path, specifier: str) -> Path | None:
    if specifier.startswith("."):
        return Path(os.path.normpath(source.parent / specifier))
    if specifier.startswith("/"):
        return Path(os.path.normpath(specifier))
    if specifier.startswith("interfaces/"):
        return Path(os.path.normpath(ROOT / specifier))
    packages = _interface_packages()
    if specifier in packages:
        return packages[specifier]
    for name, candidate in packages.items():
        if specifier.startswith(f"{name}/"):  # a subpath import, e.g. @kroker/ui/Button
            return candidate
    return None  # a bare package name that is not this repository's own UI


def ts_violations(source: Path, text: str) -> list[str]:
    """Each specifier of `text` (a file at `source`) that resolves under `interfaces/` outside the
    generated client, as `<spec>`."""
    found: list[str] = []
    for specifier in ts_specifiers(text):
        target = _ts_target(source, specifier)
        if target is not None and _under(target, INTERFACES) and not _under(target, GENERATED):
            found.append(specifier)
    return found


def _ts_files(directory: Path) -> Iterator[Path]:
    if directory.is_dir():
        yield from sorted(p for p in directory.rglob("*") if p.suffix in _TS_SUFFIXES)


# --- Scanner self-checks (fixtures held as strings; nothing is read from disk) ------------------


def test_isolation_scanner_flags_bare_and_submodule_sdlc_imports():
    source = "import sdlc\nimport sdlc.stages.intake\nfrom sdlc.workflows import run\n"
    assert len(python_violations(source)) == 3


def test_isolation_scanner_flags_from_sdlc_import_of_a_non_contract_name():
    assert python_violations("from sdlc import stages\n") == ["line 1: imports sdlc.stages"]


def test_isolation_scanner_allows_sdlc_contracts_in_all_three_forms():
    source = (
        "import sdlc.contracts\nfrom sdlc.contracts.ids import encode\nfrom sdlc import contracts\n"
    )
    assert python_violations(source) == []


def test_isolation_scanner_flags_forbidden_packages_and_their_submodules():
    source = "import ee\nfrom kroker_server.app import create\nimport kroker_migrate.db as m\n"
    assert len(python_violations(source)) == 3


def test_isolation_scanner_flags_function_level_conditional_and_aliased_imports():
    source = (
        "def load():\n    import sdlc as s\n    return s\n\n"
        "if True:\n    from kroker_gateway import handler\n"
    )
    assert len(python_violations(source)) == 2


def test_isolation_scanner_ignores_comments_and_strings_that_look_like_imports():
    source = '# import sdlc\n"""from ee import feature"""\ntext = "import kroker_server"\n'
    assert python_violations(source) == []


def test_isolation_scanner_ignores_relative_imports():
    assert python_violations("from . import helpers\nfrom .. import sibling\n") == []


def test_isolation_ts_scanner_flags_a_component_import_outside_the_generated_client():
    source = ROOT / "qa" / "e2e" / "specs" / "a.pw.ts"
    text = "import { Shell } from '../../../interfaces/dashboard/frontend/src/shell/Shell';\n"
    assert ts_violations(source, text) == ["../../../interfaces/dashboard/frontend/src/shell/Shell"]


def test_isolation_ts_scanner_allows_the_generated_client():
    source = ROOT / "qa" / "e2e" / "specs" / "a.pw.ts"
    text = (
        "import { client } from "
        "'../../../interfaces/dashboard/frontend/src/api/generated/client';\n"
    )
    assert ts_violations(source, text) == []


def test_isolation_ts_scanner_flags_dynamic_and_root_relative_interface_imports():
    source = ROOT / "qa" / "e2e" / "specs" / "a.pw.ts"
    text = "const m = await import('interfaces/dashboard/frontend/src/shell/Shell');\n"
    assert ts_violations(source, text) == ["interfaces/dashboard/frontend/src/shell/Shell"]


def test_isolation_ts_scanner_ignores_comments_strings_and_packages():
    source = ROOT / "qa" / "e2e" / "specs" / "a.pw.ts"
    text = (
        "// import x from '../../../interfaces/dashboard/frontend/src/shell/Shell';\n"
        "const s = \"import y from 'interfaces/dashboard/frontend/src/shell/Shell'\";\n"
        "import { test } from '@playwright/test';\n"
    )
    assert ts_violations(source, text) == []


# --- Adversarial self-checks (Q101 chaos pass) ----------------------------------------------------
#
# Decision on dynamic imports (the scanner must apply it): a call that loads a module by a computed
# or named target (`__import__(...)`, `importlib.import_module(...)`, under any alias) is refused
# outright in QA files, whatever its argument. The checker cannot see what such a call loads, so a
# literal allowed name is refused too: QA files import statically and the verdict stays a complete
# reading of the file. NOT covered by any rule here, flagged for arbitration: string execution
# (`exec`, `eval`, `compile`, `runpy.run_module`) is not an import statement and is not scanned.


def _file_violations(path: Path) -> list[str]:
    """One Python file's violations, as the tree scans take them. An unreadable or unparsable file
    is a violation, never a crash."""
    try:
        source = path.read_bytes().decode("utf-8")
    except UnicodeDecodeError as error:
        return [f"line 1: undecodable ({error.reason})"]
    return python_violations(source)


def test_isolation_scanner_allows_contracts_in_aliased_and_nested_forms():  # clause: Q101-ALLOW-1
    source = (
        "import sdlc.contracts as c\n"
        "from sdlc import contracts as k\n"
        "from sdlc.contracts import Foo as Bar\n"
        "def f():\n"
        "    import sdlc.contracts.ids\n"
        "    return c, k, Bar\n"
    )
    assert python_violations(source) == []


def test_isolation_scanner_does_not_mistake_lookalike_packages_for_forbidden_ones():  # clause: Q101-ALLOW-2  # noqa: E501
    source = "import eel\nfrom keeper import x\nimport kroker_serverless\nimport kroker_docs.api\n"
    assert python_violations(source) == []


def test_isolation_scanner_refuses_bare_and_non_contract_sdlc_imports_in_every_form():  # clause: Q101-REFUSE-1  # noqa: E501
    sources = [
        "import sdlc\n",
        "from sdlc import x\n",
        "import sdlc.foo\n",
        "from sdlc.foo import x\n",
        "from sdlc import *\n",
        "import sdlc.contracts_old\n",  # prefix lookalike of the allowed package
        "from sdlc.contractsx import y\n",
    ]
    for source in sources:
        assert len(python_violations(source)) == 1, source


def test_isolation_scanner_refuses_forbidden_packages_in_every_form():  # clause: Q101-REFUSE-2
    sources = [
        "import ee\n",
        "from ee import x\n",
        "import ee.feature as f\n",
        "import kroker_server\n",
        "from kroker_gateway import h\n",
        "import kroker_migrate as m\n",
        "from kroker_server import *\n",
    ]
    for source in sources:
        assert len(python_violations(source)) == 1, source


def test_isolation_scanner_refuses_imports_nested_in_any_block():  # clause: Q101-REFUSE-3
    sources = [
        "def load():\n    import ee\n",
        "try:\n    import kroker_server\nexcept ImportError:\n    pass\n",
        "if TYPE_CHECKING:\n    from sdlc.stages import x\n",
        "class Holder:\n    from ee import feature\n",
        "async def go():\n    async with ctx():\n        import kroker_gateway.app\n",
    ]
    for source in sources:
        assert len(python_violations(source)) == 1, source


def test_isolation_scanner_reports_the_line_of_each_violation():  # clause: Q101-REFUSE-4
    assert python_violations("x = 1\n\nimport ee\n") == ["line 3: imports ee"]


def test_isolation_scanner_counts_every_name_of_one_import_statement():  # clause: Q101-REFUSE-5
    assert len(python_violations("import ee, sdlc.stages, json\n")) == 2


def test_isolation_scanner_refuses_dynamic_import_calls_that_name_a_forbidden_module():  # clause: Q101-BYPASS-1  # noqa: E501
    sources = [
        "import importlib\nimportlib.import_module('ee')\n",
        "__import__('kroker_server')\n",
        "from importlib import import_module as im\nim('kroker_gateway')\n",
    ]
    for source in sources:
        found = python_violations(source)
        assert len(found) == 1 and found[0].startswith("line "), source


def test_isolation_scanner_refuses_dynamic_import_calls_with_a_computed_name():  # clause: Q101-BYPASS-2  # noqa: E501
    sources = [
        "import importlib\nname = 'ee'\nimportlib.import_module(name)\n",
        "__import__(''.join(['e', 'e']))\n",
    ]
    for source in sources:
        assert len(python_violations(source)) == 1, source


def test_isolation_scanner_refuses_dynamic_import_calls_even_for_the_allowed_contract():  # clause: Q101-BYPASS-3  # noqa: E501
    # Judgment call (see the decision above): a literal allowed name is refused too. Flagged.
    found = python_violations("import importlib\nimportlib.import_module('sdlc.contracts')\n")
    assert len(found) == 1


def test_isolation_scanner_reports_an_unparsable_source_as_a_violation_not_a_crash():  # clause: Q101-ROBUST-2  # noqa: E501
    found = python_violations("def broken(:\n")
    assert len(found) == 1 and found[0].startswith("line 1")


def test_isolation_file_check_reports_an_undecodable_file_as_a_violation(
    tmp_path,
):  # clause: Q101-ROBUST-3
    path = tmp_path / "helper.py"
    path.write_bytes(b"# \xff\xfe\nimport ee\n")
    assert len(_file_violations(path)) >= 1


def test_isolation_file_check_accepts_an_empty_file(tmp_path):  # clause: Q101-ROBUST-4
    path = tmp_path / "empty.py"
    path.write_bytes(b"")
    assert _file_violations(path) == []


def test_isolation_scanner_allows_empty_and_comment_only_sources():  # clause: Q101-ROBUST-1
    assert python_violations("") == []
    assert python_violations("# import ee\n\n") == []


def test_isolation_ts_scanner_flags_every_import_form_that_names_an_interface_file():  # clause: Q101-REFUSE-6  # noqa: E501
    source = ROOT / "qa" / "e2e" / "specs" / "a.pw.ts"
    shell = "../../../interfaces/dashboard/frontend/src/shell/Shell"
    text = (
        f"import type {{ Shell }} from '{shell}';\n"
        f"export {{ Shell }} from '{shell}';\n"
        f"export * from '{shell}';\n"
        f"import '{shell}';\n"
        f"const m = require('{shell}');\n"
    )
    assert ts_violations(source, text) == [shell] * 5


def test_isolation_ts_scanner_refuses_a_specifier_that_climbs_out_of_the_generated_client():  # clause: Q101-REFUSE-7  # noqa: E501
    source = ROOT / "qa" / "e2e" / "specs" / "a.pw.ts"
    api = "../../../interfaces/dashboard/frontend/src/api/"
    text = "import { S } from '" + api + "generated/../../shell/Shell';\n"
    assert len(ts_violations(source, text)) == 1


def test_isolation_ts_scanner_refuses_a_lookalike_of_the_generated_directory():  # clause: Q101-REFUSE-8  # noqa: E501
    source = ROOT / "qa" / "e2e" / "specs" / "a.pw.ts"
    api = "../../../interfaces/dashboard/frontend/src/api/"
    text = "import { c } from '" + api + "generated-shadow/client';\n"
    assert len(ts_violations(source, text)) == 1


def test_isolation_ts_scanner_allows_a_path_that_returns_into_the_generated_client():  # clause: Q101-ALLOW-3  # noqa: E501
    source = ROOT / "qa" / "e2e" / "specs" / "a.pw.ts"
    api = "../../../interfaces/dashboard/frontend/src/api/"
    text = "import { c } from '" + api + "generated/../generated/client';\n"
    assert ts_violations(source, text) == []


def test_isolation_ts_scanner_ignores_imports_in_block_comments():  # clause: Q101-ALLOW-4
    source = ROOT / "qa" / "e2e" / "specs" / "a.pw.ts"
    text = (
        "/* import { S } from '../../../interfaces/dashboard/frontend/src/shell/Shell';\n*/\n"
        "const ok = 1;\n"
    )
    assert ts_violations(source, text) == []


def test_isolation_ts_scanner_keeps_a_slash_slash_inside_a_string_from_hiding_the_import():  # clause: Q101-ROBUST-5  # noqa: E501
    source = ROOT / "qa" / "e2e" / "specs" / "a.pw.ts"
    shell = "../../../interfaces/dashboard/frontend/src/shell/Shell"
    text = f"const u = 'http://x'; import {{ Shell }} from '{shell}';\n"
    assert ts_violations(source, text) == [shell]


def test_isolation_ts_scanner_flags_a_dynamic_import_written_with_a_template_literal():  # clause: Q101-BYPASS-4  # noqa: E501
    source = ROOT / "qa" / "e2e" / "specs" / "a.pw.ts"
    shell = "../../../interfaces/dashboard/frontend/src/shell/Shell"
    text = f"const m = await import(`{shell}`);\n"
    assert ts_violations(source, text) == [shell]


def test_isolation_ts_scanner_flags_an_import_inside_a_template_literal_interpolation():  # clause: Q101-BYPASS-5  # noqa: E501
    source = ROOT / "qa" / "e2e" / "specs" / "a.pw.ts"
    shell = "../../../interfaces/dashboard/frontend/src/shell/Shell"
    text = f"const x = `${{ await import('{shell}') }}`;\n"
    assert ts_violations(source, text) == [shell]


def test_isolation_ts_scanner_flags_an_import_that_follows_a_regex_literal_holding_a_quote():  # clause: Q101-BYPASS-6  # noqa: E501
    source = ROOT / "qa" / "e2e" / "specs" / "a.pw.ts"
    shell = "../../../interfaces/dashboard/frontend/src/shell/Shell"
    text = f"const re = /'/; import {{ Shell }} from '{shell}';\n"
    assert ts_violations(source, text) == [shell]


def test_isolation_ts_scanner_flags_a_named_import_with_a_string_export_name():  # clause: Q101-BYPASS-7  # noqa: E501
    source = ROOT / "qa" / "e2e" / "specs" / "a.pw.ts"
    shell = "../../../interfaces/dashboard/frontend/src/shell/Shell"
    text = 'import { "Shell" as S } from \'' + shell + "';\n"
    assert ts_violations(source, text) == [shell]


def test_isolation_ts_scanner_flags_an_absolute_filesystem_path_into_interfaces():  # clause: Q101-BYPASS-8  # noqa: E501
    source = ROOT / "qa" / "e2e" / "specs" / "a.pw.ts"
    spec = str(INTERFACES / "dashboard" / "frontend" / "src" / "shell" / "Shell")
    text = "import { Shell } from '" + spec + "';\n"
    assert ts_violations(source, text) == [spec]


def test_isolation_ts_scanner_refuses_a_bare_package_name_that_is_the_console_ui():  # clause: Q101-BYPASS-10  # noqa: E501
    # The scanner leaves bare names unchecked, but `@kroker/ui` is this repository's own workspace
    # package (interfaces/ui/package.json), so a spec importing it reaches interfaces/ outside the
    # generated client. Flagged for arbitration: the scanner should resolve workspace names.
    source = ROOT / "qa" / "e2e" / "specs" / "a.pw.ts"
    text = "import { Button } from '@kroker/ui';\n"
    assert len(ts_violations(source, text)) == 1


def test_isolation_ts_scanner_flags_a_subpath_import_of_a_workspace_package():
    # Reviewer fix (Q101 gate): a subpath import of a workspace package, e.g. @kroker/ui/Button,
    # reaches the same interfaces code and is refused like the bare name.
    source = ROOT / "qa" / "e2e" / "specs" / "a.pw.ts"
    text = "import { Button } from '@kroker/ui/Button';\n"
    assert len(ts_violations(source, text)) == 1


def test_isolation_ts_files_include_every_typescript_extension(tmp_path):  # clause: Q101-BYPASS-9
    for name in ("a.ts", "b.tsx", "c.mts"):
        (tmp_path / name).write_text("", encoding="utf-8")
    assert {p.name for p in _ts_files(tmp_path)} == {"a.ts", "b.tsx", "c.mts"}


# --- Tree scans: every QA-track source ------------------------------------------------------------


def test_isolation_qa_track_python_imports_stay_within_the_contract():
    violations = {
        str(path.relative_to(ROOT)): _file_violations(path) for path in _python_files(QA_TRACK)
    }
    assert {p: v for p, v in violations.items() if v} == {}


@pytest.mark.parametrize("name", QA_2_FILES)
def test_isolation_qa_2_python_imports_stay_within_the_contract_when_present(name):
    path = SCHEMATHESIS / name
    if not path.is_file():
        return  # lands with QA-2; checked the day it exists
    assert _file_violations(path) == []


def test_isolation_qa_e2e_typescript_imports_stay_within_the_generated_client():
    if not QA_E2E.is_dir():
        return  # the directory lands with the Playwright suite
    violations = {
        str(path.relative_to(ROOT)): ts_violations(path, path.read_text(encoding="utf-8"))
        for path in _ts_files(QA_E2E)
    }
    assert {p: v for p, v in violations.items() if v} == {}


# --- Tree-scan skips and failures (Q101 chaos pass) -----------------------------------------------
#
# The tree tests above read module globals at call time, so each test swaps a global for a tmp_path
# and calls the test function directly (monkeypatch restores the global afterwards).


def test_isolation_qa_2_check_is_skipped_cleanly_when_its_files_are_absent(
    monkeypatch, tmp_path
):  # clause: Q101-SKIP-1
    monkeypatch.setitem(globals(), "SCHEMATHESIS", tmp_path)
    for name in QA_2_FILES:
        test_isolation_qa_2_python_imports_stay_within_the_contract_when_present(name)


def test_isolation_qa_2_check_fails_when_a_present_file_breaks_the_contract(
    monkeypatch, tmp_path
):  # clause: Q101-SKIP-2
    (tmp_path / "test_links_static.py").write_text("import ee\n", encoding="utf-8")
    monkeypatch.setitem(globals(), "SCHEMATHESIS", tmp_path)
    with pytest.raises(AssertionError):
        test_isolation_qa_2_python_imports_stay_within_the_contract_when_present(
            "test_links_static.py"
        )


def test_isolation_qa_2_check_reports_an_unparsable_present_file_as_a_failure_not_a_crash(
    monkeypatch, tmp_path
):  # clause: Q101-ROBUST-6
    (tmp_path / "test_links_static.py").write_text("def broken(:\n", encoding="utf-8")
    monkeypatch.setitem(globals(), "SCHEMATHESIS", tmp_path)
    with pytest.raises(AssertionError):
        test_isolation_qa_2_python_imports_stay_within_the_contract_when_present(
            "test_links_static.py"
        )


def test_isolation_qa_e2e_check_is_skipped_cleanly_when_the_directory_is_absent(
    monkeypatch, tmp_path
):  # clause: Q101-SKIP-3
    monkeypatch.setitem(globals(), "QA_E2E", tmp_path / "absent")
    test_isolation_qa_e2e_typescript_imports_stay_within_the_generated_client()


def test_isolation_qa_e2e_check_fails_on_a_present_interface_import(
    monkeypatch, tmp_path
):  # clause: Q101-SKIP-4
    # Re-root the scanner's globals under tmp_path so the file is a real in-tree case; the tree test
    # calls relative_to(ROOT), which fails for a file outside the repository.
    interfaces = tmp_path / "interfaces"
    generated = interfaces / "dashboard" / "frontend" / "src" / "api" / "generated"
    e2e = tmp_path / "qa" / "e2e"
    e2e.mkdir(parents=True)
    (e2e / "helper.ts").write_text(
        "import { Shell } from 'interfaces/dashboard/frontend/src/shell/Shell';\n", encoding="utf-8"
    )
    monkeypatch.setitem(globals(), "ROOT", tmp_path)
    monkeypatch.setitem(globals(), "INTERFACES", interfaces)
    monkeypatch.setitem(globals(), "GENERATED", generated)
    monkeypatch.setitem(globals(), "QA_E2E", e2e)
    with pytest.raises(AssertionError):
        test_isolation_qa_e2e_typescript_imports_stay_within_the_generated_client()


# --- The qa_stack scaffolding ---------------------------------------------------------------


def _ini_options() -> dict[str, Any]:
    return tomllib.loads(PYPROJECT.read_text(encoding="utf-8"))["tool"]["pytest"]["ini_options"]


def test_isolation_qa_stack_marker_is_registered_in_pyproject():
    markers = _ini_options().get("markers", [])
    assert any(str(marker).split(":", 1)[0].strip() == "qa_stack" for marker in markers), (
        "the qa_stack marker is not registered in pyproject.toml [tool.pytest.ini_options] markers"
    )


def _addopts_expression() -> str:
    addopts = _ini_options().get("addopts", "")
    tokens = shlex.split(" ".join(addopts) if isinstance(addopts, list) else addopts)
    assert "-m" in tokens, "addopts carries no -m expression to deselect the qa_stack tier"
    return tokens[tokens.index("-m") + 1]


def test_isolation_qa_stack_marker_is_deselected_by_the_default_addopts():
    expression = Expression.compile(_addopts_expression())
    assert expression.evaluate(lambda name: name == "qa_stack") is False, (
        "a qa_stack-marked test is not deselected by addopts: the default fast tier would run it"
    )


def test_isolation_addopts_still_run_an_unmarked_fast_test():
    expression = Expression.compile(_addopts_expression())
    assert expression.evaluate(lambda name: False) is True


def test_isolation_qa_track_conftest_exists():
    assert CONFTEST.is_file(), (
        "tests/qa_track/conftest.py is missing: the stub target is not refused"
    )


class _Marker:
    pass


class _Item:
    """The part of a collected item the conftest gate reads."""

    def __init__(self, name: str, markers: Iterable[str] = ()) -> None:
        self.name = name
        self._markers = set(markers)
        self.keywords = {marker: True for marker in self._markers}

    def get_closest_marker(self, name: str) -> _Marker | None:
        return _Marker() if name in self._markers else None


def _load_conftest() -> ModuleType:
    assert CONFTEST.is_file(), "tests/qa_track/conftest.py is missing"
    spec = importlib.util.spec_from_file_location("qa_track_conftest_under_test", CONFTEST)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _collection_gate(module: ModuleType):
    hook = getattr(module, "pytest_collection_modifyitems", None)
    assert callable(hook), "tests/qa_track/conftest.py has no pytest_collection_modifyitems gate"
    return hook


def test_isolation_conftest_stops_a_qa_stack_run_on_the_stub_target_with_exit_code_4(monkeypatch):
    monkeypatch.setenv("KROKER_QA_TARGET", "stub")
    gate = _collection_gate(_load_conftest())
    with pytest.raises(pytest.exit.Exception) as caught:
        gate(session=None, config=None, items=[_Item("test_zone", ["qa_stack"])])
    assert caught.value.returncode == 4
    assert "qa_stack" in str(caught.value) and "stub" in str(caught.value)


def test_isolation_conftest_defaults_to_the_stub_target_and_stops_a_qa_stack_run(monkeypatch):
    monkeypatch.delenv("KROKER_QA_TARGET", raising=False)
    gate = _collection_gate(_load_conftest())
    with pytest.raises(pytest.exit.Exception) as caught:
        gate(session=None, config=None, items=[_Item("test_zone", ["qa_stack"])])
    assert caught.value.returncode == 4


def test_isolation_conftest_lets_the_fast_tier_collect_on_the_stub_target(monkeypatch):
    monkeypatch.setenv("KROKER_QA_TARGET", "stub")
    gate = _collection_gate(_load_conftest())
    gate(session=None, config=None, items=[_Item("test_fast_unit")])  # must not raise


def test_isolation_conftest_lets_a_qa_stack_run_collect_on_the_stack_target(monkeypatch):
    monkeypatch.setenv("KROKER_QA_TARGET", "stack")
    gate = _collection_gate(_load_conftest())
    gate(session=None, config=None, items=[_Item("test_zone", ["qa_stack"])])  # must not raise


def test_isolation_conftest_gate_runs_after_pytest_deselects_the_marker():
    # Reviewer fix (Q101 gate): pluggy invokes later-registered hookimpls first, so without
    # trylast the gate would run before pytest's own -m deselection and the default fast tier
    # would refuse a qa_stack test it never selected.
    hook = _collection_gate(_load_conftest())
    opts = getattr(hook, "pytest_impl", None) or getattr(hook, "_pytest_hookimpl", {})
    assert opts.get("trylast") is True, (
        "pytest_collection_modifyitems must be @pytest.hookimpl(trylast=True): pytest deselects "
        "-m before the gate reads the items"
    )
