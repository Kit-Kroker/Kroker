"""The light class (027 T112, as it stands since 027 T220). Fast tier: no Temporal server.

``kroker-light`` is one of the eight queue classes: 61 activities, registered, disjoint from the
sandbox class's. The two variables' time is over — since T220 a light activity goes to the class,
the activity's own, and no variable names a queue for it (``KROKER_LIGHT_QUEUE`` is refused unless
blank or ``default``: ``tests/test_worker_main_pools.py``); the rows that pinned that time went
with it. What stays here: the class's own facts, its field validator, and the eight input
families' ``light_queue`` field — a wire contract stamped by nobody and read by nothing
(``tests/test_pools_call_sites.py`` refuses a reader).
"""

from __future__ import annotations

import importlib
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from tests.test_pools import _INPUT_NAMES as INPUT_NAMES
from tests.test_pools import _make_input  # the eight root inputs, built as test_pools.py does

NAME_RE = re.compile(r"^[A-Za-z0-9._-]{1,200}$")
BAD_FIELD = ["", " kroker-light", "a/b", "a\n", "a" * 201, "café"]


def _mod(name: str) -> Any:
    return importlib.import_module(name)


def _name(fn: Any) -> str:
    return str(fn.__temporal_activity_definition.name)


# ----------------------------------------------------------------- the class


def test_default_env_name_and_the_61_light_names_are_registered_and_disjoint() -> None:
    pools, worker = _mod("sdlc.pools"), _mod("sdlc.worker")
    assert pools.LIGHT_QUEUE_DEFAULT == "kroker-light"
    assert pools.LIGHT_QUEUE_ENV == "KROKER_LIGHT_QUEUE"
    light = pools.LIGHT_ACTIVITIES
    assert isinstance(light, frozenset) and len(light) == 61
    assert light.isdisjoint(pools.HARNESS_ACTIVITIES)
    assert all(NAME_RE.match(n) for n in light)
    assert light <= {_name(a) for a in worker.get_worker_activities()}


def test_the_light_class_worker_takes_the_61_names_in_registration_order() -> None:
    worker, pools = _mod("sdlc.worker"), _mod("sdlc.pools")

    took = [_name(a) for a in worker.activities_of_class(pools.QueueClass.LIGHT)]

    assert took == [_name(a) for a in worker.get_worker_activities() if _name(a) in took]
    assert sorted(took) == sorted(pools.LIGHT_ACTIVITIES)


def test_b_pools_with_light_names_stays_a_leaf() -> None:
    import os

    code = (
        "import sys, sdlc.pools as p; assert len(p.LIGHT_ACTIVITIES) == 61\n"
        "bad = [m for m in sys.modules\n"
        "       if m.startswith(('sdlc.worker', 'sdlc.stages', 'sdlc.workflows'))]\n"
        "assert not bad, bad"
    )
    env = {**os.environ, "PYTHONPATH": str(Path(_mod("sdlc").__file__).parents[1])}
    proc = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=env)
    assert proc.returncode == 0, proc.stderr


# ----------------------------------------------------------- the field's validator


@pytest.mark.parametrize("good", [None, "q", "my.q-1", "a" * 200])
def test_validate_light_queue_name_accepts(good: str | None) -> None:
    assert _mod("sdlc.pools").validate_light_queue_name(good) == good


@pytest.mark.parametrize("bad", ["", " q", "q ", "a/b", "a" * 201])
def test_validate_light_queue_name_refuses_and_names_the_field(bad: str) -> None:
    with pytest.raises(ValueError, match="light_queue"):
        _mod("sdlc.pools").validate_light_queue_name(bad)


# ------------------------------------------------- the eight input families' field


@pytest.mark.parametrize("name", INPUT_NAMES)
def test_inputs_default_to_none_omit_it_on_the_wire_and_round_trip(name: str) -> None:
    from sdlc.converter import sdlc_data_converter

    m = _make_input(name)
    assert m.light_queue is None and "light_queue" not in m.model_dump_json()
    assert b"light_queue" not in sdlc_data_converter.payload_converter.to_payloads([m])[0].data
    assert type(m).model_validate_json(m.model_dump_json()).light_queue is None  # pre-T112 shape
    m = _make_input(name, light_queue="kroker-light")
    assert type(m).model_validate_json(m.model_dump_json()).light_queue == "kroker-light"


@pytest.mark.parametrize("name", INPUT_NAMES)
def test_inputs_refuse_an_invalid_light_queue(name: str) -> None:
    with pytest.raises(ValidationError) as exc:
        _make_input(name, light_queue="bad q")
    assert any("light_queue" in e["loc"] for e in exc.value.errors())


@pytest.mark.parametrize("bad", BAD_FIELD, ids=["empty", "padded", "slash", "nl", "201", "utf"])
@pytest.mark.parametrize("name", INPUT_NAMES)
def test_b_inputs_refuse_boundary_names(name: str, bad: str) -> None:
    with pytest.raises(ValidationError) as exc:
        _make_input(name, light_queue=bad)
    errors = exc.value.errors()
    assert any("light_queue" in e["loc"] and e["type"] != "extra_forbidden" for e in errors)
