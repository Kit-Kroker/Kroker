"""P7 agent gateway roles (T018): the role table grants what FR-GW-002 says, and the tools are safe.

The fixture `fixtures/agent-gateway/` is a stand-in gateway: `roles.yaml` and
one YAML file per tool under `tools/`. Each test works on a copy in
`tmp_path`; the fixture itself is never written.
"""

from __future__ import annotations

import re
import shutil
from pathlib import Path

import pytest
import yaml

import scripts.contracts.agent_roles as ar

FIXTURE = Path(__file__).parent / "fixtures" / "agent-gateway"


@pytest.fixture
def gateway(tmp_path: Path) -> Path:
    shutil.copytree(FIXTURE, tmp_path / "gateway")
    return tmp_path / "gateway"


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def edit(gateway: Path, old: str, new: str) -> None:
    path = gateway / "roles.yaml"
    text = path.read_text(encoding="utf-8")
    assert old in text, f"{old!r} is not in roles.yaml"
    path.write_text(text.replace(old, new), encoding="utf-8")


def tool(gateway: Path, name: str) -> Path:
    return gateway / "tools" / f"{name}.yaml"


def report(gateway: Path, tmp_path: Path) -> list[tuple[str, str]]:
    return [(str(f.path.relative_to(tmp_path)), f.message) for f in ar.check_agent_roles(gateway)]


def test_the_valid_fixture_is_clean(gateway: Path, tmp_path: Path):
    # The five roles, each with the tools FR-GW-002 gives it, and 18 agent-zone tools.
    assert report(gateway, tmp_path) == []


def test_tools_without_a_table_are_clean(gateway: Path, tmp_path: Path):
    # Without roles.yaml the tools are still checked, and the table is not judged.
    (gateway / "roles.yaml").unlink()
    assert report(gateway, tmp_path) == []


def test_a_tool_in_the_system_zone_is_reported(gateway: Path, tmp_path: Path):
    # Every tool writes the agent zone only; a system zone is one finding, on the tool.
    path = tool(gateway, "brain.read")
    path.write_text(
        path.read_text(encoding="utf-8").replace("x-kroker-zone: agent", "x-kroker-zone: system"),
        encoding="utf-8",
    )
    assert report(gateway, tmp_path) == [
        (
            "gateway/tools/brain.read.yaml",
            "x-kroker-zone is 'system': every tool writes the agent zone only",
        )
    ]


def test_a_denylisted_name_is_reported(gateway: Path, tmp_path: Path):
    # A tool named for a system-write action is reported, whatever its file name.
    (gateway / "roles.yaml").unlink()
    write(tool(gateway, "lab.flag"), "name: score\nx-kroker-zone: agent\n")
    assert report(gateway, tmp_path) == [
        (
            "gateway/tools/lab.flag.yaml",
            "name 'score' contains 'score': a system-zone write no tool may map to",
        )
    ]


def test_a_sixth_role_is_reported(gateway: Path, tmp_path: Path):
    # Only the five agent roles may appear in the table.
    path = gateway / "roles.yaml"
    path.write_text(path.read_text(encoding="utf-8") + "  observer:\n    tools: []\n")
    assert report(gateway, tmp_path) == [
        ("gateway/roles.yaml", "role 'observer' is not one of the five agent roles")
    ]


def test_a_role_without_a_tool_is_reported(gateway: Path, tmp_path: Path):
    # The researcher's table line lacks board.read, which FR-GW-002 gives every role.
    edit(gateway, "sandbox.run, archive.read, board.read]", "sandbox.run, archive.read]")
    assert report(gateway, tmp_path) == [
        ("gateway/roles.yaml", "role 'researcher' does not grant 'board.read'")
    ]


def test_a_role_granting_another_tool_is_reported(gateway: Path, tmp_path: Path):
    # The reviewer is given lab.flag, which FR-GW-002 gives only to the auditor.
    edit(gateway, "lab.compare, board.read]", "lab.compare, lab.flag, board.read]")
    assert report(gateway, tmp_path) == [
        (
            "gateway/roles.yaml",
            "role 'reviewer' grants 'lab.flag', which FR-GW-002 does not give it",
        )
    ]


def test_keys_the_check_does_not_read_are_ignored(gateway: Path, tmp_path: Path):
    # Keys beside the table (a version and an extra role field) are not this check's business.
    edit(gateway, "roles:\n", "version: 1\nroles:\n")
    edit(gateway, "  coordinator:\n", "  coordinator:\n    brain_write_spaces: [digests]\n")
    assert report(gateway, tmp_path) == []


def test_the_order_of_tools_and_roles_is_ignored(gateway: Path, tmp_path: Path):
    # Tools and roles are compared as sets by name, so their order in the file does not matter.
    path = gateway / "roles.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    roles = data["roles"]
    roles["coordinator"]["tools"] = [
        "board.read",
        "archive.read",
        "board.create_task",
        "brain.write",
        "brain.read",
    ]
    order = ("builder", "reviewer", "auditor", "coordinator", "researcher")
    data["roles"] = {name: roles[name] for name in order}
    path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    assert report(gateway, tmp_path) == []


def test_a_tool_fr_gw_002_names_without_a_file_is_reported(gateway: Path, tmp_path: Path):
    # The auditor's lab.flag grant has no tool file behind it.
    tool(gateway, "lab.flag").unlink()
    assert report(gateway, tmp_path) == [
        ("gateway/roles.yaml", "role 'auditor' lists 'lab.flag', which has no tool file")
    ]


def test_the_fixed_table_is_the_one_fr_gw_002_states():
    # The constants hold FR-GW-002: five roles, 18 tools, 37 grants, and R-18 for board.release.
    assert ar.ROLES == ("researcher", "builder", "reviewer", "auditor", "coordinator")
    assert set(ar.FR_GW_002) == set(ar.ROLES)
    assert len(ar.SPEC_TOOLS) == 18
    assert ar.SPEC_TOOLS == frozenset().union(*ar.FR_GW_002.values())
    assert sum(len(tools) for tools in ar.FR_GW_002.values()) == 37
    assert all(ar.FR_GW_002[role] for role in ar.ROLES)
    assert all(any(name in granted for granted in ar.FR_GW_002.values()) for name in ar.SPEC_TOOLS)
    assert all("board.read" in ar.FR_GW_002[role] for role in ar.ROLES)
    assert {role for role in ar.ROLES if "board.release" in ar.FR_GW_002[role]} == {
        "researcher",
        "builder",
        "reviewer",
    }
    assert all(re.fullmatch(r"[a-z]+\.[a-z_]+", name) for name in ar.SPEC_TOOLS)


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("score", "score"),
        ("lab.score", "score"),
        ("rules.write", "rules.write"),
        ("x.rules.write.all", "rules.write"),
        ("hidden.list", "hidden"),
        ("Lab.Score", "score"),
        ("registry.score", "score"),
        ("lab.rescore", None),
        ("brain.read", None),
        ("review.comment", None),
    ],
)
def test_denied_word_matches_whole_dot_separated_parts(name: str, expected: str | None):
    # A denylist name counts only as a whole dot-separated part, ignoring case;
    # when several match, the first listed wins.
    assert ar.denied_word(name) == expected


def test_the_real_tools_write_the_agent_zone():
    # No real tools exist yet, so this passes trivially; once they do, each must be agent-zone.
    tools, problems = ar.load_tools(ar.GATEWAY_DIR / "tools")
    assert problems == []
    assert ar.check_tools(tools) == []


def test_the_real_role_table_matches_fr_gw_002() -> None:
    if not (ar.GATEWAY_DIR / "roles.yaml").is_file():
        pytest.skip("api/agent-gateway/roles.yaml does not exist yet")
    assert ar.check_agent_roles() == []


def test_the_real_table_check_fails_once_a_wrong_table_exists(
    gateway: Path, monkeypatch: pytest.MonkeyPatch
):
    # Proves the test above fails, rather than skips, once a wrong table exists.
    monkeypatch.setattr(ar, "GATEWAY_DIR", gateway)
    test_the_real_role_table_matches_fr_gw_002()
    path = gateway / "roles.yaml"
    path.write_text(path.read_text(encoding="utf-8") + "  observer:\n    tools: []\n")
    with pytest.raises(AssertionError) as info:
        test_the_real_role_table_matches_fr_gw_002()
    assert "role 'observer' is not one of the five agent roles" in str(info.value)


def test_main_prints_a_summary_or_the_findings(
    gateway: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
):
    # main reads ar.GATEWAY_DIR at call time: a clean gateway returns 0, a missing table
    # returns 0 with a note, and a sixth role returns 1 with its finding.
    monkeypatch.setattr(ar, "GATEWAY_DIR", gateway)
    assert ar.main() == 0
    assert capsys.readouterr().out == "agent roles ok: 5 roles, 18 tools\n"

    (gateway / "roles.yaml").unlink()
    assert ar.main() == 0
    assert capsys.readouterr().out == (
        f"agent roles: no role table at {gateway / 'roles.yaml'}; 18 tools checked\n"
    )

    write(gateway / "roles.yaml", (FIXTURE / "roles.yaml").read_text(encoding="utf-8"))
    path = gateway / "roles.yaml"
    path.write_text(path.read_text(encoding="utf-8") + "  observer:\n    tools: []\n")
    assert ar.main() == 1
    assert capsys.readouterr().out == (
        f"{gateway / 'roles.yaml'}: role 'observer' is not one of the five agent roles\n"
    )


# ---- edge cases (qa-chaos) ----

R = "gateway/roles.yaml"
T = "gateway/tools/lab.flag.yaml"
ZONE = "every tool writes the agent zone only"
DENIED = "a system-zone write no tool may map to"
YAML_FAIL = "cannot be read as YAML: "
AUDITOR = "    tools: [brain.read, brain.write, metrics.read, activity.read, lab.flag, board.read]"
GRANT = "role 'auditor': tools must be a list of tool names"


def tools_only(gateway: Path) -> None:
    (gateway / "roles.yaml").unlink()


def lab_flag(gateway: Path, text: str) -> None:
    write(tool(gateway, "lab.flag"), text)


def orphan(gateway: Path) -> None:
    write(tool(gateway, "lab.scorex"), "name: lab.scorex\nx-kroker-zone: agent\n")


def unreadable(found: list[tuple[str, str]], path: str) -> None:
    assert len(found) == 1
    assert found[0][0] == path
    assert found[0][1].startswith(YAML_FAIL)


def test_an_empty_directory_has_no_findings(tmp_path: Path):
    (tmp_path / "gateway").mkdir()
    assert report(tmp_path / "gateway", tmp_path) == []


def test_a_missing_directory_has_no_findings(tmp_path: Path):
    assert report(tmp_path / "nowhere", tmp_path) == []


@pytest.mark.parametrize(
    ("zone", "shown"),
    [
        ("", "missing"),
        ("x-kroker-zone: person\n", "'person'"),
        ("x-kroker-zone: Agent\n", "'Agent'"),
        ("x-kroker-zone: [agent]\n", "['agent']"),
        ("x-kroker-zone:\n", "None"),
    ],
    ids=["missing", "person", "Agent", "list", "null"],
)
def test_a_zone_other_than_agent_is_reported(gateway: Path, tmp_path: Path, zone: str, shown: str):
    tools_only(gateway)
    lab_flag(gateway, f"name: lab.flag\n{zone}")
    assert report(gateway, tmp_path) == [(T, f"x-kroker-zone is {shown}: {ZONE}")]


@pytest.mark.parametrize(
    ("name", "word"),
    [
        ("lab.score", "score"),
        ("rules.write", "rules.write"),
        ("lab.rules.write.all", "rules.write"),
        ("hidden.list", "hidden"),
        ("Lab.Score", "score"),
        ("rescore", None),
        ("registry.score", "score"),
    ],
)
def test_a_denylisted_name_part_is_reported(
    gateway: Path, tmp_path: Path, name: str, word: str | None
):
    tools_only(gateway)
    lab_flag(gateway, f"name: {name}\nx-kroker-zone: agent\n")
    expected = [(T, f"name '{name}' contains '{word}': {DENIED}")] if word else []
    assert report(gateway, tmp_path) == expected


def test_a_denylisted_name_and_the_system_zone_are_two_causes(gateway: Path, tmp_path: Path):
    tools_only(gateway)
    lab_flag(gateway, "name: verdict\nx-kroker-zone: system\n")
    assert report(gateway, tmp_path) == [
        (T, f"x-kroker-zone is 'system': {ZONE}"),
        (T, f"name 'verdict' contains 'verdict': {DENIED}"),
    ]


@pytest.mark.parametrize(
    ("line", "message"),
    [
        ("", "name is missing"),
        ('name: "  "\n', "name must be a non-empty string, not a blank string"),
        ("name: 7\n", "name must be a non-empty string, not a number"),
    ],
    ids=["missing", "blank", "number"],
)
def test_a_tool_without_a_usable_name_is_reported(
    gateway: Path, tmp_path: Path, line: str, message: str
):
    tools_only(gateway)
    lab_flag(gateway, f"{line}x-kroker-zone: agent\n")
    assert report(gateway, tmp_path) == [(T, message)]


def test_a_missing_name_and_a_denylisted_zone_text_are_both_reported(gateway: Path, tmp_path: Path):
    tools_only(gateway)
    lab_flag(gateway, "x-kroker-zone: score\n")
    assert report(gateway, tmp_path) == [
        (T, "name is missing"),
        (T, f"x-kroker-zone is 'score': {ZONE}"),
    ]


def test_a_tool_file_that_is_not_a_mapping_is_reported(gateway: Path, tmp_path: Path):
    tools_only(gateway)
    lab_flag(gateway, "- name: lab.flag\n")
    assert report(gateway, tmp_path) == [
        (T, "expected a mapping (the tool is a JSON Schema document)")
    ]


def test_an_unreadable_tool_file_is_reported(gateway: Path, tmp_path: Path):
    lab_flag(gateway, "name: [lab.flag\n")
    unreadable(report(gateway, tmp_path), T)


def test_a_tool_file_that_reads_as_null_is_reported(gateway: Path, tmp_path: Path):
    lab_flag(gateway, "# nothing\n")
    assert report(gateway, tmp_path) == [
        (T, "expected a mapping (the tool is a JSON Schema document)")
    ]


def test_a_yml_tool_file_is_read(gateway: Path, tmp_path: Path):
    tools_only(gateway)
    write(gateway / "tools" / "extra.yml", "name: extra\nx-kroker-zone: system\n")
    assert report(gateway, tmp_path) == [
        ("gateway/tools/extra.yml", f"x-kroker-zone is 'system': {ZONE}")
    ]


def test_an_uppercase_suffix_is_not_read(gateway: Path, tmp_path: Path):
    tools_only(gateway)
    write(gateway / "tools" / "extra.YAML", "name: extra\nx-kroker-zone: system\n")
    assert report(gateway, tmp_path) == []


def test_a_txt_decoy_in_tools_is_not_read(gateway: Path, tmp_path: Path):
    write(gateway / "tools" / "README.txt", "name: score\nx-kroker-zone: system\n")
    assert report(gateway, tmp_path) == []


def test_a_tool_file_in_a_subdirectory_is_read(gateway: Path, tmp_path: Path):
    write(gateway / "tools" / "board" / "score.yaml", "name: score\nx-kroker-zone: agent\n")
    path = "gateway/tools/board/score.yaml"
    assert report(gateway, tmp_path) == [
        (path, f"name 'score' contains 'score': {DENIED}"),
        (path, "'score' is granted to no role"),
    ]


def test_tools_that_is_a_file_is_reported(gateway: Path, tmp_path: Path):
    shutil.rmtree(gateway / "tools")
    write(gateway / "tools", "name: score\n")
    assert report(gateway, tmp_path) == [("gateway/tools", "expected a directory of tool files")]


def test_a_sixth_role_that_takes_a_tool_is_reported(gateway: Path, tmp_path: Path):
    edit(gateway, "lab.flag", "lab.flagg")
    path = gateway / "roles.yaml"
    path.write_text(path.read_text(encoding="utf-8") + "  observer:\n    tools: [lab.flag]\n")
    assert report(gateway, tmp_path) == [
        (R, "role 'auditor' does not grant 'lab.flag'"),
        (R, "role 'auditor' grants 'lab.flagg', which FR-GW-002 does not give it"),
        (R, "role 'observer' is not one of the five agent roles"),
    ]


def test_every_role_lacking_board_read_is_reported_in_role_order(gateway: Path, tmp_path: Path):
    edit(gateway, ", board.read]", "]")
    assert report(gateway, tmp_path) == [
        (R, f"role '{role}' does not grant 'board.read'") for role in ar.ROLES
    ]


def test_a_coordinator_tool_with_a_typo_is_reported_twice(gateway: Path, tmp_path: Path):
    edit(gateway, "board.create_task", "board.create_taks")
    assert report(gateway, tmp_path) == [
        (R, "role 'coordinator' does not grant 'board.create_task'"),
        (R, "role 'coordinator' grants 'board.create_taks', which FR-GW-002 does not give it"),
    ]


def test_a_renamed_role_is_missing_and_unexpected(gateway: Path, tmp_path: Path):
    edit(gateway, "  auditor:", "  audit:")
    assert report(gateway, tmp_path) == [
        (R, "role 'auditor' is missing from the table"),
        (R, "role 'audit' is not one of the five agent roles"),
    ]


def test_a_role_key_in_another_case_is_another_role(gateway: Path, tmp_path: Path):
    edit(gateway, "  auditor:", "  Auditor:")
    assert report(gateway, tmp_path) == [
        (R, "role 'auditor' is missing from the table"),
        (R, "role 'Auditor' is not one of the five agent roles"),
    ]


def test_a_role_with_empty_tools_lacks_each_of_its_tools(gateway: Path, tmp_path: Path):
    edit(gateway, AUDITOR, "    tools: []")
    wanted = (
        "activity.read",
        "board.read",
        "brain.read",
        "brain.write",
        "lab.flag",
        "metrics.read",
    )
    assert report(gateway, tmp_path) == [
        (R, f"role 'auditor' does not grant '{n}'") for n in wanted
    ]


def test_a_sixth_role_with_a_malformed_entry_is_one_cause(gateway: Path, tmp_path: Path):
    path = gateway / "roles.yaml"
    path.write_text(path.read_text(encoding="utf-8") + "  observer:\n    tools: nope\n")
    assert report(gateway, tmp_path) == [(R, "role 'observer' is not one of the five agent roles")]


def test_a_table_without_a_tools_directory_lists_every_grant_without_a_file(
    gateway: Path, tmp_path: Path
):
    shutil.rmtree(gateway / "tools")
    found = report(gateway, tmp_path)
    assert len(found) == 37
    assert all(path == R and message.endswith("which has no tool file") for path, message in found)
    assert found[0] == (R, "role 'researcher' lists 'archive.read', which has no tool file")
    assert found[-1] == (R, "role 'coordinator' lists 'brain.write', which has no tool file")
    order = [re.match(r"role '(\w+)'", message)[1] for _, message in found]
    assert [r for i, r in enumerate(order) if i == 0 or r != order[i - 1]] == list(ar.ROLES)


def test_roles_yaml_that_is_a_directory_is_reported(gateway: Path, tmp_path: Path):
    (gateway / "roles.yaml").unlink()
    (gateway / "roles.yaml").mkdir()
    unreadable(report(gateway, tmp_path), R)


def test_an_unreadable_table_is_reported(gateway: Path, tmp_path: Path):
    write(gateway / "roles.yaml", "roles: [\n")
    unreadable(report(gateway, tmp_path), R)


@pytest.mark.parametrize("text", ["- roles\n", "# nothing\n"], ids=["list", "null"])
def test_a_table_that_is_not_a_mapping_is_reported(gateway: Path, tmp_path: Path, text: str):
    write(gateway / "roles.yaml", text)
    assert report(gateway, tmp_path) == [(R, "expected a mapping (roles: {role: {tools: [...]}})")]


def test_a_table_without_roles_is_reported(gateway: Path, tmp_path: Path):
    write(gateway / "roles.yaml", "version: 1\n")
    assert report(gateway, tmp_path) == [
        (R, "roles is missing: the table names the five agent roles")
    ]


def test_roles_that_is_a_list_is_reported(gateway: Path, tmp_path: Path):
    write(gateway / "roles.yaml", "roles:\n  - researcher\n")
    assert report(gateway, tmp_path) == [
        (R, "roles must be a mapping of role name to tools, not a list")
    ]


def test_an_empty_roles_mapping_misses_all_five_roles(gateway: Path, tmp_path: Path):
    write(gateway / "roles.yaml", "roles: {}\n")
    assert report(gateway, tmp_path) == [
        (R, f"role '{role}' is missing from the table") for role in ar.ROLES
    ]


def test_a_role_entry_that_is_a_list_is_reported_once(gateway: Path, tmp_path: Path):
    edit(gateway, f"  auditor:\n{AUDITOR}\n", "  auditor: [brain.read]\n")
    assert report(gateway, tmp_path) == [
        (R, "role 'auditor': expected a mapping with a tools list, not a list")
    ]


def test_a_role_entry_without_tools_is_reported_once(gateway: Path, tmp_path: Path):
    edit(gateway, f"  auditor:\n{AUDITOR}\n", "  auditor:\n    note: none\n")
    assert report(gateway, tmp_path) == [(R, "role 'auditor': tools is missing")]


@pytest.mark.parametrize(
    ("tools", "kind"),
    [("brain.read", "a string"), ("{brain.read: true}", "a mapping")],
    ids=["string", "mapping"],
)
def test_role_tools_that_is_not_a_list_is_reported(
    gateway: Path, tmp_path: Path, tools: str, kind: str
):
    edit(gateway, AUDITOR, f"    tools: {tools}")
    assert report(gateway, tmp_path) == [(R, f"{GRANT}, not {kind}")]


@pytest.mark.parametrize(("item", "shown"), [("7", "7"), ('" "', "' '")], ids=["number", "blank"])
def test_a_tools_entry_that_is_not_a_name_is_reported(
    gateway: Path, tmp_path: Path, item: str, shown: str
):
    edit(gateway, "lab.flag", f"lab.flag, {item}")
    assert report(gateway, tmp_path) == [(R, f"{GRANT} ({shown} is not a name)")]


def test_a_tool_listed_twice_is_reported(gateway: Path, tmp_path: Path):
    edit(gateway, "lab.flag", "lab.flag, lab.flag")
    assert report(gateway, tmp_path) == [(R, "role 'auditor': 'lab.flag' is listed more than once")]


def test_two_tools_listed_twice_are_one_finding(gateway: Path, tmp_path: Path):
    names = "brain.read, board.read, brain.read, metrics.read, board.read"
    edit(gateway, AUDITOR, f"    tools: [{names}]")
    assert report(gateway, tmp_path) == [
        (R, "role 'auditor': 'brain.read' is listed more than once")
    ]


MISSING = "role 'auditor' is missing from the table"
BAD_NAME = "role name must be a non-empty string, not "


@pytest.mark.parametrize(
    ("key", "messages"),
    [
        ("7", [BAD_NAME + "a number", MISSING]),
        ('" "', [BAD_NAME + "a blank string", MISSING]),
        ('"auditor "', [MISSING, "role 'auditor ' is not one of the five agent roles"]),
    ],
    ids=["number", "blank", "trailing-space"],
)
def test_an_unusable_role_name_is_reported(
    gateway: Path, tmp_path: Path, key: str, messages: list[str]
):
    edit(gateway, "  auditor:", f"  {key}:")
    assert report(gateway, tmp_path) == [(R, message) for message in messages]


def test_a_tool_file_no_role_grants_is_reported(gateway: Path, tmp_path: Path):
    orphan(gateway)
    assert report(gateway, tmp_path) == [
        ("gateway/tools/lab.scorex.yaml", "'lab.scorex' is granted to no role")
    ]


def test_an_orphan_is_reported_beside_an_independent_table_finding(gateway: Path, tmp_path: Path):
    orphan(gateway)
    edit(gateway, "sandbox.run, archive.read, board.read]", "sandbox.run, archive.read]")
    assert report(gateway, tmp_path) == [
        (R, "role 'researcher' does not grant 'board.read'"),
        ("gateway/tools/lab.scorex.yaml", "'lab.scorex' is granted to no role"),
    ]


def test_a_spec_tool_dropped_from_the_table_and_the_files_is_one_finding(
    gateway: Path, tmp_path: Path
):
    tool(gateway, "lab.flag").unlink()
    edit(gateway, "lab.flag, ", "")
    assert report(gateway, tmp_path) == [(R, "role 'auditor' does not grant 'lab.flag'")]


def test_an_extra_tool_file_is_not_reported_while_a_role_is_missing(gateway: Path, tmp_path: Path):
    orphan(gateway)
    write(gateway / "roles.yaml", "roles: {}\n")
    assert report(gateway, tmp_path) == [
        (R, f"role '{role}' is missing from the table") for role in ar.ROLES
    ]


def test_the_cross_check_runs_beside_a_zone_finding(gateway: Path, tmp_path: Path):
    lab_flag(gateway, "name: lab.flag\nx-kroker-zone: system\n")
    write(tool(gateway, "extra"), "name: extra\nx-kroker-zone: agent\n")
    assert report(gateway, tmp_path) == [
        (T, f"x-kroker-zone is 'system': {ZONE}"),
        ("gateway/tools/extra.yaml", "'extra' is granted to no role"),
    ]


def test_a_tool_without_a_name_gets_no_echo_from_the_table(gateway: Path, tmp_path: Path):
    lab_flag(gateway, "x-kroker-zone: agent\n")
    assert report(gateway, tmp_path) == [(T, "name is missing")]


def test_a_sixth_role_and_a_system_zone_are_both_reported_in_order(gateway: Path, tmp_path: Path):
    path = gateway / "roles.yaml"
    path.write_text(path.read_text(encoding="utf-8") + "  observer:\n    tools: []\n")
    write(tool(gateway, "brain.read"), "name: brain.read\nx-kroker-zone: system\n")
    assert report(gateway, tmp_path) == [
        ("gateway/tools/brain.read.yaml", f"x-kroker-zone is 'system': {ZONE}"),
        (R, "role 'observer' is not one of the five agent roles"),
    ]


def test_load_tools_reads_every_tool_file_in_path_order():
    tools, problems = ar.load_tools(FIXTURE / "tools")
    assert problems == []
    assert len(tools) == 18
    assert [t.path for t in tools] == sorted(t.path for t in tools)
    assert all(t.name == t.path.stem for t in tools)
    assert all(t.zone == "agent" for t in tools)


def test_load_tools_on_a_missing_directory(tmp_path: Path):
    assert ar.load_tools(tmp_path / "nowhere") == ([], [])


def test_load_roles_reads_or_reports(tmp_path: Path):
    document, problems = ar.load_roles(FIXTURE / "roles.yaml")
    assert problems == []
    assert isinstance(document["roles"], dict)
    assert set(document["roles"]) == set(ar.ROLES)
    path = tmp_path / "roles.yaml"
    write(path, "roles: [\n")
    document, problems = ar.load_roles(path)
    assert document is None
    assert len(problems) == 1
    assert problems[0].path == path
    assert problems[0].message.startswith(YAML_FAIL)


@pytest.mark.parametrize(
    ("target", "content"),
    [
        ("tool", "7"),
        ("tool", "- a\n- b\n"),
        ("tool", "[[[[x]]]]"),
        ("tool", "name: {a: {b: {c: [1, 2, {d: null}]}}}\n"),
        ("tool", b"\xff\xfe\x00name"),
        ("tool", b"name: \x00\n"),
        ("table", "roles: {researcher: 5, builder: null, reviewer: [x], auditor: {tools: {}}}\n"),
        ("table", 'roles: {"": {tools: [""]}, "研究": {tools: [1]}}\n'),
        ("table", "roles: !!binary aGk=\n"),
        ("table", "7"),
    ],
)
def test_nothing_raises_on_garbage(gateway: Path, target: str, content: str | bytes):
    path = tool(gateway, "lab.flag") if target == "tool" else gateway / "roles.yaml"
    path.write_bytes(content if isinstance(content, bytes) else content.encode("utf-8"))
    found = ar.check_agent_roles(gateway)
    assert isinstance(found, list)
    assert all(isinstance(f, ar.Finding) for f in found)
    assert all(gateway == f.path or gateway in f.path.parents for f in found)


def test_constants():
    import importlib

    assert ar.ZONE_KEY == "x-kroker-zone"
    assert ar.AGENT_ZONE == "agent"
    assert len(ar.DENYLIST) == 7
    assert [name for name in ar.DENYLIST if "." in name] == ["rules.write"]
    assert ar.Finding is importlib.import_module("scripts.contracts.validate_examples").Finding


@pytest.mark.parametrize(
    ("name", "word"),
    [
        (" score", "score"),
        ("VERDICT ", "verdict"),
        ("\thidden.list\n", "hidden"),
        (" rules.write", "rules.write"),
        ("lab. score", None),
    ],
)
def test_surrounding_space_does_not_hide_a_denylisted_name(name: str, word: str | None):
    assert ar.denied_word(name) == word


@pytest.mark.parametrize(
    ("written", "word"), [('" score"', "score"), ('"VERDICT "', "verdict")], ids=["lead", "trail"]
)
def test_a_tool_file_whose_name_has_surrounding_space_is_reported(
    gateway: Path, tmp_path: Path, written: str, word: str
):
    tools_only(gateway)
    lab_flag(gateway, f"name: {written}\nx-kroker-zone: agent\n")
    assert report(gateway, tmp_path) == [(T, f"name {written[1:-1]!r} contains '{word}': {DENIED}")]


def test_a_tool_a_role_grants_is_not_also_reported_as_granted_to_no_role(
    gateway: Path, tmp_path: Path
):
    write(tool(gateway, "extra"), "name: extra\nx-kroker-zone: agent\n")
    edit(gateway, "lab.compare, board.read]", "lab.compare, extra, board.read]")
    assert report(gateway, tmp_path) == [
        (R, "role 'reviewer' grants 'extra', which FR-GW-002 does not give it")
    ]
