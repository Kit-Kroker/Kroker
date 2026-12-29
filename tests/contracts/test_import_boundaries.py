"""P7 import contracts (T027, T402): the tests of `.importlinter`, which `lint-imports` reads.

The file holds seven contracts (T402 adds the last two): each is live once its source package
exists, and a staged one is a commented block until then. Every test reads the real file through
`config_text()`; the copy in `make_copy` is built from the same contracts, with
one import planted, so each forbidden module is shown to be caught.
"""

import configparser
import re
import subprocess
import sys
import tomllib
from pathlib import Path

from tests.conftest import child_env

REPO = Path(__file__).resolve().parents[2]
CONFIG = REPO / ".importlinter"
PREFIX = "importlinter:contract:"
LINT_IMPORTS = Path(sys.executable).with_name("lint-imports")
STAGED_HEADER = re.compile(r"# \[importlinter:contract:([^\]]+)\]\s*$")
ENABLED_BE4 = "enabled in BE-4 when kroker_server exists"
FORBIDDEN = {
    "kroker-api-does-not-import-sdlc": ["sdlc"],
    "sdlc-does-not-import-kroker-api": ["kroker_api"],
    # R-10 also names sdlc.activities; it joins once it exists: lint-imports refuses a missing one.
    "sdlc-contracts-does-not-import-engine-runtime": [
        "sdlc.workflows",
        "sdlc.stages",
        "sdlc.harness",
    ],
    "kroker-migrate-does-not-import-app-code": ["sdlc", "kroker_api", "django"],
    "control-plane-does-not-import-content-modules": [
        "sdlc.artifacts",
        "sdlc.memory",
        "sdlc.board",
        "sdlc.harness",
    ],
    "sdlc-does-not-import-django-or-services": [
        "django",
        "kroker_server",
        "kroker_gateway",
        "kroker_migrate",
    ],
    "kroker-gateway-does-not-import-kroker-server": ["kroker_server"],
}
SOURCES = {
    "kroker-api-does-not-import-sdlc": "kroker_api",
    "sdlc-does-not-import-kroker-api": "sdlc",
    "sdlc-contracts-does-not-import-engine-runtime": "sdlc.contracts",
    "kroker-migrate-does-not-import-app-code": "kroker_migrate",
    "control-plane-does-not-import-content-modules": "kroker_server",
    "sdlc-does-not-import-django-or-services": "sdlc",
    "kroker-gateway-does-not-import-kroker-server": "kroker_gateway",
}


def config_text() -> str:
    assert CONFIG.is_file(), f"{CONFIG} is missing"
    return CONFIG.read_text(encoding="utf-8")


def _parse(text: str) -> configparser.ConfigParser:
    parser = configparser.ConfigParser(interpolation=None)
    parser.read_string(text)
    return parser


def _list(raw: str) -> list[str]:
    return [line.strip() for line in raw.splitlines() if line.strip()]


def _as_list(value) -> list:
    return value if isinstance(value, list) else [value]


def _value(raw: str):
    return _list(raw) if "\n" in raw else raw


def _sections(text: str) -> dict:
    parser = _parse(text)
    return {
        name[len(PREFIX) :]: {key: _value(raw) for key, raw in parser[name].items()}
        for name in parser.sections()
        if name.startswith(PREFIX)
    }


def session_options() -> dict:
    parser = _parse(config_text())
    return {
        "root_packages": parser.get("importlinter", "root_packages"),
        "include_external_packages": parser.get(
            "importlinter", "include_external_packages", fallback=None
        ),
    }


def live_contracts() -> dict:
    return _sections(config_text())


def staged_blocks() -> list[str]:
    """Each staged block, uncommented: its header, then the `#` lines that follow it."""
    blocks: list[str] = []
    lines = config_text().splitlines()
    index = 0
    while index < len(lines):
        match = STAGED_HEADER.match(lines[index])
        index += 1
        if match is None:
            continue
        block = [f"[{PREFIX}{match.group(1)}]"]
        while index < len(lines) and lines[index].startswith("#"):
            line = lines[index]
            block.append(line[2:] if line.startswith("# ") else line[1:])
            index += 1
        blocks.append("\n".join(block) + "\n")
    return blocks


def staged_contracts() -> dict:
    merged: dict = {}
    for block in staged_blocks():
        merged.update(_sections(block))
    return merged


def all_contracts() -> dict:
    merged = {**live_contracts(), **staged_contracts()}
    order = re.findall(r"^(?:# )?\[importlinter:contract:([^\]]+)\]", config_text(), re.M)
    return {cid: merged[cid] for cid in order}


def top(module: str) -> str:
    return module.split(".")[0]


def source_exists(source: str) -> bool:
    return (REPO / "src").joinpath(*source.split("."), "__init__.py").is_file()


def run_lint(cwd: Path, *arguments: str) -> subprocess.CompletedProcess:
    env = child_env(COLUMNS="80", NO_COLOR="1")
    env.pop("FORCE_COLOR", None)
    return subprocess.run(
        [str(LINT_IMPORTS), "--no-cache", "--no-logo", *arguments],
        cwd=cwd,
        env=env,
        timeout=180,
        capture_output=True,
        text=True,
    )


def make_copy(tmp_path: Path, *, plant=None, contracts=None) -> Path:
    if contracts is None:
        contracts = all_contracts()
    modules = sorted(
        {
            module
            for contract in contracts.values()
            for module in _as_list(contract["source_modules"])
            + _as_list(contract["forbidden_modules"])
        }
    )
    root = tmp_path / "copy"
    root.mkdir()
    lines = ["[importlinter]", "root_packages ="]
    lines += [f"    {package}" for package in sorted({top(m) for m in modules})]
    lines += ["include_external_packages = True", ""]
    for cid, contract in contracts.items():
        lines += [f"[{PREFIX}{cid}]", f"name = {contract['name']}", f"type = {contract['type']}"]
        lines += ["source_modules ="]
        lines += [f"    {m}" for m in _as_list(contract["source_modules"])]
        lines += ["forbidden_modules ="]
        lines += [f"    {m}" for m in _as_list(contract["forbidden_modules"])]
        lines.append("")
    (root / ".importlinter").write_text("\n".join(lines), encoding="utf-8")
    for module in modules:
        parts = module.split(".")
        for depth in range(1, len(parts) + 1):
            package = root.joinpath(*parts[:depth])
            package.mkdir(exist_ok=True)
            (package / "__init__.py").touch()
    if plant is not None:
        cid, module = plant
        # the planted file lives in the contract's source, as SOURCES names it: a contract the
        # file does not hold yet is then shown kept or missing by its result, not by a KeyError
        package = root.joinpath(*SOURCES[cid].split("."))
        package.mkdir(parents=True, exist_ok=True)
        (package / "planted.py").write_text(f"import {module}\n", encoding="utf-8")
    return root


def summary(stdout: str) -> str | None:
    for line in stdout.splitlines():
        if line.startswith("Contracts: "):
            return line
    return None


def test_h01_the_file_is_at_the_root_of_the_repository():
    assert config_text()
    assert CONFIG == REPO / ".importlinter"
    assert "[importlinter]\n" in config_text()


def test_h02_root_packages_is_a_list_of_source_packages():
    raw = session_options()["root_packages"]
    assert "\n" in raw
    packages = _list(raw)
    assert "sdlc" in packages
    assert len(packages) == len(set(packages))
    assert all(source_exists(package) for package in packages), packages
    named = {
        top(module)
        for contract in all_contracts().values()
        for module in _as_list(contract["source_modules"]) + _as_list(contract["forbidden_modules"])
    }
    assert set(packages) == {package for package in named if source_exists(package)}


def test_h03_external_packages_are_included_while_a_forbidden_top_is_not_a_root():
    roots = _list(session_options()["root_packages"])
    forbidden = [m for c in all_contracts().values() for m in _as_list(c["forbidden_modules"])]
    if any(top(m) not in roots for m in forbidden):
        assert session_options()["include_external_packages"] == "True"


def test_h18_root_packages_gains_kroker_gateway():
    assert "kroker_gateway" in _list(session_options()["root_packages"])


def test_h04_the_seven_contracts_have_the_seven_ids_and_different_names():
    contracts = all_contracts()
    assert set(contracts) == set(FORBIDDEN)
    names = [contract["name"] for contract in contracts.values()]
    assert all(isinstance(name, str) and name and name.strip() == name for name in names)
    assert len(set(names)) == 7


def test_h05_a_contract_is_live_exactly_when_its_source_package_exists():
    live, staged = live_contracts(), staged_contracts()
    assert not set(live) & set(staged)
    for cid, contract in all_contracts().items():
        source = _as_list(contract["source_modules"])[0]
        assert (cid in live) == source_exists(source), cid


def test_h06_each_contract_is_forbidden_with_one_source_and_the_listed_modules():
    contracts = all_contracts()
    assert set(contracts) == set(FORBIDDEN)
    for cid, contract in contracts.items():
        assert contract["type"] == "forbidden", cid
        assert _as_list(contract["source_modules"]) == [SOURCES[cid]], cid
        assert contract["forbidden_modules"] == FORBIDDEN[cid], cid


def test_h07_every_named_module_is_dotted_lower_case_and_no_list_repeats():
    for cid, contract in all_contracts().items():
        for key in ("source_modules", "forbidden_modules"):
            items = _as_list(contract[key])
            assert len(set(items)) == len(items), (cid, key)
            for module in items:
                assert re.fullmatch(r"[a-z0-9_]+(\.[a-z0-9_]+)*", module), (cid, module)


def test_h08_each_staged_block_is_commented_with_its_enabling_rule():
    lines = config_text().splitlines()
    sources = {cid: _as_list(c["source_modules"])[0] for cid, c in staged_contracts().items()}
    checked = []
    for index, line in enumerate(lines):
        match = STAGED_HEADER.match(line)
        if match is None:
            continue
        cid = match.group(1)
        above = []
        for prior in reversed(lines[:index]):
            if not prior.strip():
                break
            above.append(prior)
        text = "\n".join(above)
        assert "enabled" in text and sources[cid] in text, cid
        if cid == "control-plane-does-not-import-content-modules":
            assert ENABLED_BE4 in text
        checked.append(cid)
    assert sorted(checked) == sorted(staged_contracts())
    head = lines[: lines.index("[importlinter]")]
    assert "staged" in "\n".join(head)


def test_h09_each_staged_block_is_a_complete_section_when_uncommented():
    blocks = staged_blocks()
    assert len(blocks) == len(FORBIDDEN) - len(live_contracts())
    for block in blocks:
        parser = _parse(block)
        (section,) = parser.sections()
        assert set(parser[section]) == {"name", "type", "source_modules", "forbidden_modules"}


def test_h10_the_real_run_passes_and_the_tool_reports_its_version():
    live = live_contracts()
    result = run_lint(REPO)
    assert result.returncode == 0, result.stdout + result.stderr
    assert summary(result.stdout) == f"Contracts: {len(live)} kept, 0 broken."
    lines = result.stdout.splitlines()
    for contract in live.values():
        assert any(line.endswith("KEPT") and contract["name"] in line for line in lines)
    assert not any("BROKEN" in line for line in lines)
    version = run_lint(REPO, "--version")
    assert version.stdout.strip() == "import-linter 2.17"


def test_h11_the_session_and_live_sections_hold_exactly_their_keys():
    text = config_text()
    parser = _parse(text)
    assert set(parser["importlinter"]) == {"root_packages", "include_external_packages"}
    for cid in live_contracts():
        assert set(parser[PREFIX + cid]) == {
            "name",
            "type",
            "source_modules",
            "forbidden_modules",
        }, cid


def test_h12_the_sections_are_the_session_section_and_the_live_contracts():
    text = config_text()
    parser = _parse(text)
    assert parser.sections() == ["importlinter"] + [PREFIX + cid for cid in live_contracts()]


def test_h13_each_staged_block_names_its_source_as_a_whole_name_above_its_header():
    lines = config_text().splitlines()
    sources = {cid: _as_list(c["source_modules"])[0] for cid, c in staged_contracts().items()}
    checked = []
    for index, line in enumerate(lines):
        match = STAGED_HEADER.match(line)
        if match is None:
            continue
        above = []
        for prior in reversed(lines[:index]):
            if not prior.strip():
                break
            above.append(prior)
        cid = match.group(1)
        whole = r"(?<![A-Za-z0-9_.])" + re.escape(sources[cid]) + r"(?![A-Za-z0-9_.])"
        assert re.search(whole, "\n".join(above)), cid
        checked.append(cid)
    assert sorted(checked) == sorted(sources)


def test_h14_the_file_is_the_tools_only_configuration():
    config_text()
    setup = REPO / "setup.cfg"
    if setup.is_file():
        parser = configparser.ConfigParser(interpolation=None)
        parser.read(setup, encoding="utf-8")
        assert not parser.has_section("importlinter"), (
            "setup.cfg has an [importlinter] section: the tool reads setup.cfg before "
            ".importlinter, so it would REPLACE .importlinter for the tool"
        )
    pyproject = REPO / "pyproject.toml"
    if pyproject.is_file():
        data = tomllib.loads(pyproject.read_text(encoding="utf-8"))
        assert not data.get("tool", {}).get("importlinter", {}), (
            "pyproject.toml has a [tool.importlinter] table: the tool reads it only when "
            ".importlinter has no section, so it would be DEAD configuration beside .importlinter"
        )


def test_h15_every_contract_name_is_at_most_79_characters():
    for cid, contract in all_contracts().items():
        assert len(contract["name"]) <= 79, cid


def test_h16_the_file_is_ascii_only():
    text = config_text()
    assert text.isascii(), (
        "import-linter reads .importlinter in the locale's encoding, so a byte that is not "
        "ASCII makes it exit 1 wherever the locale is not UTF-8: keep the file ASCII"
    )


# The chaos block (contract Part F, T11-T17): every contract, live or staged, proved in a copy.
# The imports stand here because no line above the block may change.
import shutil

import pytest

# The ids of I05-I09 (the five contracts of T027 and its amendments, in that order) and I10, I11
# (the two T402 contracts); and every (contract, forbidden module) pair. Both are built from the
# constant: a read of the file at collection would raise while it is missing.
I05, I06, I07, I08, _I09, I10, I11 = FORBIDDEN
CASES = [(cid, module) for cid, modules in FORBIDDEN.items() for module in modules]


@pytest.mark.parametrize(("cid", "module"), CASES, ids=[f"{c}:{m}" for c, m in CASES])
def test_c01_each_forbidden_import_breaks_its_contract_and_no_other(tmp_path, cid, module):
    contracts = all_contracts()
    result = run_lint(make_copy(tmp_path, plant=(cid, module)))
    assert result.returncode == 1, result.stdout + result.stderr
    assert summary(result.stdout) == f"Contracts: {len(contracts) - 1} kept, 1 broken."
    lines = result.stdout.splitlines()
    assert f"{contracts[cid]['name']} BROKEN" in lines, result.stdout
    assert f"-   {SOURCES[cid]}.planted -> {module} (l.1)" in lines, result.stdout
    for other, contract in contracts.items():
        if other != cid:
            assert any(contract["name"] in x and x.endswith("KEPT") for x in lines), other
    assert sum(x.endswith(("KEPT", "BROKEN")) for x in lines) == len(contracts), result.stdout


def test_c02_a_copy_with_nothing_planted_keeps_all_seven_contracts(tmp_path):
    contracts = all_contracts()
    result = run_lint(make_copy(tmp_path))
    assert result.returncode == 0, result.stdout + result.stderr
    assert summary(result.stdout) == f"Contracts: {len(FORBIDDEN)} kept, 0 broken."
    lines = result.stdout.splitlines()
    for cid, contract in contracts.items():
        assert any(contract["name"] in x and x.endswith("KEPT") for x in lines), cid


def test_c03_a_from_import_breaks_the_live_contract(tmp_path):
    name = all_contracts()[I06]["name"]
    copy = make_copy(tmp_path)
    planted = copy.joinpath(*SOURCES[I06].split("."), "planted.py")
    planted.write_text("from kroker_api import nothing\n", encoding="utf-8")
    result = run_lint(copy)
    assert result.returncode == 1, result.stdout + result.stderr
    assert f"{name} BROKEN" in result.stdout.splitlines(), result.stdout


def test_c04_an_import_of_a_child_of_a_forbidden_package_breaks_the_contract(tmp_path):
    name = all_contracts()[I06]["name"]
    copy = make_copy(tmp_path)
    (copy / "kroker_api" / "control_plane.py").write_text("", encoding="utf-8")
    planted = copy.joinpath(*SOURCES[I06].split("."), "planted.py")
    planted.write_text("import kroker_api.control_plane\n", encoding="utf-8")
    result = run_lint(copy)
    assert result.returncode == 1, result.stdout + result.stderr
    lines = result.stdout.splitlines()
    assert f"{name} BROKEN" in lines, result.stdout
    assert any(x.endswith("-> kroker_api.control_plane (l.1)") for x in lines), result.stdout


def test_c05_an_import_from_deep_under_the_source_breaks_the_contract(tmp_path):
    name = all_contracts()[I05]["name"]
    copy = make_copy(tmp_path)
    deep = copy / "kroker_api" / "control_plane"
    deep.mkdir()
    (deep / "__init__.py").write_text("", encoding="utf-8")
    (deep / "dto.py").write_text("import sdlc\n", encoding="utf-8")
    result = run_lint(copy)
    assert result.returncode == 1, result.stdout + result.stderr
    lines = result.stdout.splitlines()
    assert f"{name} BROKEN" in lines, result.stdout
    chain = "-   kroker_api.control_plane.dto -> sdlc (l.1)"
    assert any(x.startswith(chain) for x in lines), result.stdout


def test_c06_with_the_module_off_the_list_the_same_planting_is_kept(tmp_path):
    contracts = all_contracts()
    (module,) = FORBIDDEN[I06]
    listed = _as_list(contracts[I06]["forbidden_modules"])
    assert module in listed
    other = [f"{m}_other" if m == module else m for m in listed]
    contracts[I06] = {**contracts[I06], "forbidden_modules": other}
    result = run_lint(make_copy(tmp_path, plant=(I06, module), contracts=contracts))
    assert result.returncode == 0, result.stdout + result.stderr
    name = contracts[I06]["name"]
    lines = result.stdout.splitlines()
    assert any(name in x and x.endswith("KEPT") for x in lines), result.stdout


def test_c07_a_contract_whose_source_is_missing_stops_the_tool(tmp_path):
    copy = make_copy(tmp_path)
    shutil.rmtree(copy.joinpath(*SOURCES[I07].split(".")))
    result = run_lint(copy)
    assert result.returncode == 1, result.stdout + result.stderr
    assert f"Module '{SOURCES[I07]}' does not exist." in result.stdout, result.stdout


def test_c08_the_gateway_may_import_the_data_plane_dtos_and_breaks_no_contract(tmp_path):
    copy = make_copy(tmp_path)
    dto = copy / "kroker_api" / "data_plane"
    dto.mkdir()
    (dto / "__init__.py").write_text("", encoding="utf-8")
    (dto / "core.py").write_text("", encoding="utf-8")
    planted = copy.joinpath(*SOURCES[I11].split("."))
    planted.mkdir(parents=True, exist_ok=True)
    (planted / "planted.py").write_text("import kroker_api.data_plane.core\n", encoding="utf-8")
    result = run_lint(copy)
    assert result.returncode == 0, result.stdout + result.stderr
    assert summary(result.stdout) == f"Contracts: {len(FORBIDDEN)} kept, 0 broken."


def test_c09_a_child_of_django_breaks_the_sdlc_contract(tmp_path):
    assert I10 in all_contracts(), f"{I10} is not in .importlinter"
    name = all_contracts()[I10]["name"]
    copy = make_copy(tmp_path)
    (copy / "django" / "conf.py").write_text("", encoding="utf-8")
    planted = copy.joinpath(*SOURCES[I10].split("."))
    planted.mkdir(parents=True, exist_ok=True)
    (planted / "planted.py").write_text("import django.conf\n", encoding="utf-8")
    result = run_lint(copy)
    assert result.returncode == 1, result.stdout + result.stderr
    lines = result.stdout.splitlines()
    assert f"{name} BROKEN" in lines, result.stdout
    assert any(x.endswith("-> django.conf (l.1)") for x in lines), result.stdout


# --- T032: H17, appended by qa-happy after Amendment 7 (the un-staging of T027's block) ---


# H17 — Amendment 8: a live contract names only modules that exist among those under a root
# package: each such module exists by source_exists; an external one is the tool's to tolerate.
def test_h17_every_module_under_a_root_package_that_a_live_contract_names_exists():
    roots = _list(session_options()["root_packages"])
    for cid, contract in live_contracts().items():
        named = _as_list(contract["source_modules"]) + _as_list(contract["forbidden_modules"])
        # The tool refuses an absent module under a root package; an absent external one it keeps.
        for module in named:
            if top(module) not in roots:
                continue
            assert source_exists(module), f"live contract {cid} names {module}, not in the tree"
