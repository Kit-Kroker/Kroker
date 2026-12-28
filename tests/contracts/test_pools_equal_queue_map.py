"""027 T202 (stage BE-2): ``pools.py`` equals ``docs/data-model/queues.md``, name by name.

FR-PLT-030 and ADR-9's amendment (``docs/adr.md``): ``pools.py`` is the single authority that
maps every activity to exactly one of the eight queue classes. The map was frozen at gate 2 as
a document; from this task the two are tested equal. The live table is read with the queue
map's own parser (``read_map``, from ``test_queue_map``), so this file adds no second reading
of the document, and the comparison is the ``Class`` cell alone: a row's ``By`` cell names the
authority that first gave it the class, and that history stays.

The roles' own activities carry no ``@activity.defn``: the worker builds ``agent__<agent>__<kind>``
names at boot, and the map says they take their class from the role's spec. So the equality has
two halves: every name in the table, and every name the worker registers. The second half is
built the way the boot builds it — the agent's role (``roles.AGENT_ROLE``), then the role's
``queue_class`` — and the boot check itself is pinned: empty on the tree, one line per stranger.
"""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
import yaml

from sdlc import pools
from sdlc.agents.loader import RegistryError, load_registry
from sdlc.agents.roles import AGENT_ROLE
from sdlc.worker import get_worker_activities
from tests.contracts.test_queue_map import ROOT, _name, read_map

AGENTS = ROOT / "agents"

# The classes a role's own activities may run on: the agent and boundary zones of the queue table.
# kroker-orchestrator, kroker-light, kroker-eval and kroker-hidden are the system zone, polled by
# system credentials; kroker-memory is an activity class, not a role's.
ROLE_CLASSES = {
    pools.QueueClass.LLM,
    pools.QueueClass.REPO_READ,
    pools.QueueClass.SANDBOX,
}


@pytest.fixture(scope="module")
def parsed() -> dict:
    return read_map()


@pytest.fixture(scope="module")
def live(parsed: dict) -> dict[str, str]:
    """The live table as {activity name: class}."""
    return {_name(row[0]): row[2] for row in parsed["activities"]}


@pytest.fixture(scope="module")
def planned(parsed: dict) -> dict[str, str]:
    return {_name(row[0]): row[1] for row in parsed["planned"]}


def _agent_classes() -> dict[str, pools.QueueClass]:
    """Agent name to class, as the worker's boot builds it: the agent's role, then its spec."""
    roles = load_registry()
    return {agent: pools.QueueClass(roles[role].queue_class) for agent, role in AGENT_ROLE.items()}


def _registered_names() -> list[str]:
    return [act.__temporal_activity_definition.name for act in get_worker_activities()]


# --- the table: every live row has the class pools.py gives it -------------------------------


def test_every_live_row_has_the_class_pools_gives_it(live: dict[str, str]) -> None:
    differing = sorted(
        f"{name}: map {cls}, pools {pools.class_of(name).value}"
        if name in pools.known_activities()
        else f"{name}: map {cls}, pools knows it not"
        for name, cls in live.items()
        if name not in pools.known_activities() or pools.class_of(name).value != cls
    )
    assert not differing, "pools.py and queues.md disagree:\n  " + "\n  ".join(differing)


def test_pools_knows_no_name_the_map_does_not_list(live: dict[str, str]) -> None:
    surplus = sorted(pools.known_activities() - live.keys())
    assert not surplus, f"pools.py classes names the map does not list: {surplus}"


def test_no_name_sits_in_two_classes(live: dict[str, str]) -> None:
    counts = {name: sum(name in names for _, names in pools.CLASS_SETS) for name in live}
    twice = sorted(name for name, n in counts.items() if n != 1)
    assert not twice, f"names with a class count other than one: {twice}"


def test_each_class_holds_as_many_names_as_the_map_counts(parsed: dict) -> None:
    expected = {_name(row[0]): int(row[3]) for row in parsed["classes"]}
    held = {
        cls.value: sum(1 for name in pools.known_activities() if pools.class_of(name) is cls)
        for cls in pools.QueueClass
    }
    assert held == expected, f"names per class: pools {held}, map {expected}"


# --- the refusals: an unknown name is refused, by name -----------------------------------------


def test_an_unknown_name_is_refused() -> None:
    with pytest.raises(pools.UnknownActivity, match="no_such_activity"):
        pools.class_of("no_such_activity")


def test_a_planned_row_is_not_in_pools_until_it_is_built(planned: dict[str, str]) -> None:
    """A planned row stands for an activity no definition carries yet. pools.py classes names, not
    intentions: the row joins the authority the day its activity does."""
    for name in planned:
        assert name not in pools.known_activities(), f"{name} is planned and carries no definition"


# --- the roles: a role's class comes from its spec -----------------------------------------------


def test_every_role_takes_its_class_from_its_spec() -> None:
    roles = load_registry()
    assert roles, "the registry holds no role"
    bad = sorted(
        f"{role}: {cfg.queue_class!r}"
        for role, cfg in roles.items()
        if cfg.queue_class not in {cls.value for cls in ROLE_CLASSES}
    )
    assert not bad, f"a role's queue_class is not one a role may run on: {bad}"


def _registry_with(tmp_path: Path, role: str, key: str, value: str) -> Path:
    """A copy of the registry with ``key: value`` declared in ``role``'s agent.yaml."""
    copy = tmp_path / "agents"
    shutil.copytree(AGENTS, copy)
    spec = copy / role / "agent.yaml"
    data = yaml.safe_load(spec.read_text(encoding="utf-8"))
    data[key] = value
    spec.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    return copy


@pytest.mark.parametrize(
    ("refused", "reason"),
    [
        ("kroker-orchestrator", "system zone"),
        ("kroker-light", "system zone"),
        ("kroker-eval", "system zone"),
        ("kroker-hidden", "system zone"),
        ("kroker-memory", "activity class"),
    ],
)
def test_a_role_declaring_a_class_it_may_not_run_on_is_refused_at_load(
    tmp_path: Path, refused: str, reason: str
) -> None:
    """ADR-9: an agent-zone credential cannot schedule on a system-zone queue, and
    ``kroker-memory`` is an activity class. A role that claims either is refused when the
    registry loads, which is the worker's boot, and the refusal says which of the two it is."""
    with pytest.raises(RegistryError, match=f"queue_class '{refused}'.*{reason}"):
        load_registry(_registry_with(tmp_path, "analyst", "queue_class", refused))


def test_a_harness_role_declaring_a_class_is_refused_at_load(tmp_path: Path) -> None:
    """A harness role builds no agent, so the class of its activities is never read: declared,
    it is silent dead config (VR-1b), refused like ``validation_retries`` is."""
    with pytest.raises(RegistryError, match="kind=harness and declares queue_class"):
        load_registry(_registry_with(tmp_path, "dev", "queue_class", "kroker-sandbox"))


def test_an_unknown_class_in_the_registry_defaults_is_refused(tmp_path: Path) -> None:
    copy = tmp_path / "agents"
    shutil.copytree(AGENTS, copy)
    reg = copy / "registry.yaml"
    data = yaml.safe_load(reg.read_text(encoding="utf-8"))
    data["defaults"]["queue_class"] = "kroker-nothing"
    reg.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    with pytest.raises(RegistryError, match="kroker-nothing"):
        load_registry(copy)


# --- the worker: every name it registers has exactly one class, or it does not boot ----------


def test_every_activity_the_worker_registers_has_exactly_one_class() -> None:
    names = _registered_names()
    assert len(names) > 100, (
        f"the worker registers {len(names)} names; the agent activities are missing"
    )
    problems = pools.classification_problems(names, _agent_classes())
    assert not problems, "activities without exactly one class:\n  " + "\n  ".join(problems)


def test_an_unregistered_activity_name_is_refused_at_boot() -> None:
    problems = pools.classification_problems(
        ["evaluate_gate", "no_such_activity"], _agent_classes()
    )
    assert problems == ["no_such_activity: no queue class; pools.py is the authority (FR-PLT-030)"]


def test_an_agent_activity_of_an_unknown_agent_is_refused_at_boot() -> None:
    problems = pools.classification_problems(
        ["agent__nobody_agent__model_request"], _agent_classes()
    )
    assert len(problems) == 1 and "agent__nobody_agent__model_request" in problems[0]


def test_an_activity_named_after_agents_of_two_classes_is_refused() -> None:
    """One authority cannot give two answers: where two agent names both prefix an activity
    and sit in different classes, the name is refused, not resolved to the first match."""
    two = {"x": pools.QueueClass.SANDBOX, "x__y": pools.QueueClass.LLM}
    with pytest.raises(pools.UnknownActivity, match="two queue classes"):
        pools.class_of("agent__x__y__model_request", two)
    assert pools.classification_problems(["agent__x__y__model_request"], two) == [
        "agent__x__y__model_request: named after agents of two queue classes, "
        "kroker-llm, kroker-sandbox"
    ]
    assert pools.class_of("agent__x__model_request", two) is pools.QueueClass.SANDBOX


def test_every_temporal_agent_has_a_role_to_take_its_class_from() -> None:
    """``AGENT_ROLE`` is the whole bridge: an agent missing from it has no class to give its
    activities, so the boot refuses it by name."""
    from sdlc.agents.roles import ALL_TEMPORAL_AGENTS

    missing = sorted(agent.name for agent in ALL_TEMPORAL_AGENTS if agent.name not in AGENT_ROLE)
    assert not missing, f"Temporal agents with no registry role: {missing}"
    assert set(_agent_classes()) == {agent.name for agent in ALL_TEMPORAL_AGENTS}


def test_the_worker_boots_only_when_every_registered_name_has_a_class(monkeypatch) -> None:
    """The boot check itself: empty on the tree, and one line naming an activity that is registered
    yet has no class (``main`` turns any line into ``SystemExit``)."""
    from types import SimpleNamespace

    from sdlc import worker

    assert worker.pool_boot_problems() == []

    def with_a_stranger() -> list:
        return [
            *get_worker_activities(),
            SimpleNamespace(
                __temporal_activity_definition=SimpleNamespace(name="no_such_activity")
            ),
        ]

    monkeypatch.setattr(worker, "get_worker_activities", with_a_stranger)
    assert worker.pool_boot_problems() == [
        "no_such_activity: no queue class; pools.py is the authority (FR-PLT-030)"
    ]
