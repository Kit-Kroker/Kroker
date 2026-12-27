"""Q312: the CLI flow tests. AS-CLI-01, AS-CLI-02, AS-ID-13, AS-ID-14.

The CLI (`python -m sdlc.cli`) runs as a subprocess and is pointed at the examples stub through the
relay in `conftest.py`. Nothing here imports `sdlc`. The server setting is discovered from `--help`
at test time (`server_setting`), never hard-coded.

Authored state, stated so no one reads these failures as a defect in the tests. Today's CLI predates
P7. Where a test fails today, the failure names the cause:

- No server setting: the CLI's `--help` names no flag or env var for the API origin. The flows
  cannot point the CLI at the stub. T517 adds the setting.
- No verb: `list`, `steer`, `cancel` and `benchmark start` are not CLI commands today.
  `benchmark run` and `benchmark score` are (`score` takes `--bench` and scores locally).
- No scope example: `decisions_answerDecision` has no `scope-missing-403` case in `api/examples`,
  so the AS-ID-13 refusal cannot be served. The test checks for the case and fails naming the gap;
  it does not invent the expectation.
- No server, no refusal: today `start` exits 0 with no server running and writes a local run
  (into the graph store, which these tests point at a per-test directory). AS-CLI-02 requires a
  failure with a message to start the `dev` profile, so AS-CLI-02 fails on that.

Each test's assertions bind the THEN of its spec line. The expected strings are read from the
example case the stub serves, so the comparison is against the contract, not against the author.
Every request is checked by what the relay recorded for that step, not by what was served before
it, so one step's request cannot pass for another's.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
import yaml

pytestmark = pytest.mark.contract

REPO = Path(__file__).resolve().parents[3]
EXAMPLES = REPO / "api" / "examples" / "control-plane"

ANSWER = "/decisions/{decision_id}/answer"
SCOPE_CASE = "scope-missing-403"
UNAUTHENTICATED_CASE = "unauthenticated-401"
POISON = "127.0.0.1:1"
TRACEBACK = "Traceback (most recent call last)"

# `dev` as a word of its own: "/dev/null" or "dev.py" in a traceback does not name the profile.
_DEV_WORD = re.compile(r"(?<![\w./-])dev(?![\w./-])")
# A host:port token, whole: "127.0.0.1:1" is not a prefix of "127.0.0.1:12345".
_ENDPOINT = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}:\d+\b|\blocalhost:\d+\b")
_NUMBER = re.compile(r"(?<![\w.])-?\d+(?:\.\d+)?(?![\w.])")


def _example(relative: str) -> dict[str, Any]:
    """The `value` of one example case, as the stub serves it."""
    document = yaml.safe_load((EXAMPLES / relative).read_text(encoding="utf-8"))
    return document["value"]


def _answer_cases() -> set[str]:
    prefix = "decisions_answerDecision."
    return {
        path.name[len(prefix) : -len(".yaml")]
        for path in (EXAMPLES / "decisions").glob(f"{prefix}*.yaml")
    }


def _output(result: Any) -> str:
    return result.stdout + result.stderr


def _endpoints(text: str) -> set[str]:
    """Every host:port the output names, each whole."""
    return set(_ENDPOINT.findall(text))


def _has_number(text: str, value: float) -> bool:
    return any(abs(float(found) - value) < 0.005 for found in _NUMBER.findall(text))


@dataclass(frozen=True)
class Step:
    """One CLI verb in AS-CLI-01: the argv it takes, the contract request it makes, the strings its
    example case says the output carries, and the numbers it says it carries."""

    name: str
    verb: tuple[str, ...]
    argv: tuple[str, ...]
    method: str
    template: str
    example: str
    says: Callable[[dict[str, Any]], tuple[str, ...]]
    numbers: Callable[[dict[str, Any]], tuple[float, ...]] = lambda value: ()


STEPS: tuple[Step, ...] = (
    Step(
        name="start",
        verb=("start",),
        argv=("--title", "Pin the OIDC issuer so staging sign-in works"),
        method="POST",
        template="/runs",
        example="work/work_startRun.ok.yaml",
        says=lambda v: (v["id"],),
    ),
    Step(
        name="list",
        verb=("list",),
        argv=(),
        method="GET",
        template="/runs",
        example="work/work_listRuns.ok.yaml",
        says=lambda v: (v["items"][0]["id"],),
    ),
    Step(
        name="answer",
        verb=("answer",),
        argv=("--id", "run_01j8k2m3n4", "--text", "Approve"),
        method="POST",
        template=ANSWER,
        # The example is Tess's Slack answer; the CLI answers as Dana's token, so the name is not
        # the load-bearing string. The outcome the CLI sends (`--text Approve`) is.
        example="decisions/decisions_answerDecision.ok.yaml",
        says=lambda v: (v["winner"]["outcome"],),
    ),
    Step(
        name="steer",
        verb=("steer",),
        argv=("--id", "feature-billing-rate-limit", "--text", "Keep the limit at 100 rps"),
        method="POST",
        template="/runs/{run_id}/steer",
        example="work/work_steerRun.ok.yaml",
        says=lambda v: (v["run_id"], v["delivery"]),
    ),
    Step(
        name="cancel",
        verb=("cancel",),
        argv=("--id", "feature-billing-rate-limit"),
        method="POST",
        template="/runs/{run_id}/cancel",
        example="work/work_cancelRun.ok.yaml",
        says=lambda v: (v["id"], v["outcome"]),
    ),
    Step(
        name="benchmark start",
        verb=("benchmark", "start"),
        argv=("--case", "case-01"),
        method="POST",
        template="/benchmarks",
        example="factory/factory_startBenchmark.ok.yaml",
        says=lambda v: (v["id"], v["state"]),
    ),
    Step(
        name="benchmark score",
        verb=("benchmark", "score"),
        argv=("--bench", "run-771"),
        method="POST",
        template="/benchmarks/{run_id}/score",
        example="factory/factory_scoreBenchmark.ok.yaml",
        says=lambda v: (v["id"],),
        numbers=lambda v: (v["score"]["composite"],),
    ),
)


def test_as_cli_01(cli_surface, server_setting, api, run_cli, cli_env):  # clause: AS-CLI-01
    """AS-CLI-01 (spec-work.md): Dana's token runs start, list, answer, steer, cancel and the
    benchmark start and score. Each succeeds and says what its example case says, and the request
    reaches the API origin, not local state."""
    assert server_setting is not None, cli_surface.no_server_reason()
    missing = [step for step in STEPS if not cli_surface.has_verb(step.verb)]
    assert not missing, (
        "the CLI lacks these commands: "
        + "; ".join(f"`{' '.join(step.verb)}`" for step in missing)
        + f" (its commands: {', '.join(cli_surface.commands)}). T517 adds them; the flow cannot "
        "run. No step ran, so no run was started."
    )
    for step in STEPS:
        before = len(api.served())
        argv, extra = server_setting.apply((*step.verb, *step.argv), api.origin)
        result = run_cli(argv, cli_env(extra))
        output = _output(result)
        assert result.returncode == 0, (
            f"{step.name}: exited {result.returncode}; the stderr tail is {result.stderr[-500:]!r}"
        )
        made = api.served()[before:]
        assert made, (
            f"{step.name}: the CLI made no request to the API origin {api.origin}. A local-only "
            "path answers instead of the server, which the spec forbids (no serverless path)."
        )
        last = made[-1]
        assert last.is_(step.method, step.template) and 200 <= last.status < 300, (
            f"{step.name}: the last request was {last.method} {last.path} answered {last.status} "
            f"(case {last.case!r}); expected {step.method} {step.template} answered 2xx."
        )
        example = _example(step.example)
        for needle in step.says(example):
            assert needle.lower() in output.lower(), (
                f"{step.name}: the output lacks {needle!r}, which the example case {step.example} "
                f"says it carries. Output tail: {output[-400:]!r}"
            )
        for number in step.numbers(example):
            assert _has_number(output, number), (
                f"{step.name}: the output lacks the composite {number}, which the example case "
                f"{step.example} says it carries. Output tail: {output[-400:]!r}"
            )


def test_as_cli_02(  # clause: AS-CLI-02
    cli_surface, server_setting, dead_origin, run_cli, cli_env
):
    """AS-CLI-02 (spec-work.md): with no server running, a command that starts work fails with a
    message to start the stack (the `dev` profile). Setting TEMPORAL_ADDRESS to a dead address
    changes nothing: the failure is the same API-origin failure."""
    assert server_setting is not None, cli_surface.no_server_reason()
    host_port = dead_origin.removeprefix("http://")
    argv, extra = server_setting.apply(("start", "--title", "no server running"), dead_origin)
    plain = run_cli(argv, cli_env({**extra, "TEMPORAL_ADDRESS": None}))
    poisoned = run_cli(argv, cli_env({**extra, "TEMPORAL_ADDRESS": POISON}))
    for label, result in (("without TEMPORAL_ADDRESS", plain), ("with TEMPORAL_ADDRESS", poisoned)):
        out = _output(result)
        assert result.returncode != 0, (
            f"start {label} exited 0 with no server running. Today's CLI starts the run locally "
            "with no server: the spec requires a failure and no serverless path (AS-CLI-02)."
        )
        assert TRACEBACK not in out, (
            f"start {label} crashed with a traceback rather than failing with the stack message. "
            f"Output tail: {out[-400:]!r}"
        )
        assert _DEV_WORD.search(out), (
            f"start {label} failed without naming the `dev` profile to start the stack. "
            f"Output tail: {out[-400:]!r}"
        )
        assert host_port in out, (
            f"start {label} does not name the API origin {host_port} it could not reach. "
            f"Output tail: {out[-400:]!r}"
        )
        stray = _endpoints(out) - {host_port}
        assert not stray, (
            f"start {label} names {sorted(stray)} besides the API origin {host_port}: the CLI "
            "reached for a second service with no server running."
        )
    assert poisoned.returncode == plain.returncode, (
        f"TEMPORAL_ADDRESS changed the exit code: {plain.returncode} without, "
        f"{poisoned.returncode} with. The poison address must change nothing."
    )
    assert POISON not in _endpoints(_output(poisoned)), (
        f"the failure names the poisoned Temporal address {POISON}; the CLI reached for "
        "Temporal, not the API origin"
    )


def _post_answers(served: tuple[Any, ...]) -> list[Any]:
    return [entry for entry in served if entry.method == "POST" and entry.is_("POST", ANSWER)]


def test_as_id_13(cli_surface, server_setting, api, run_cli, cli_env):  # clause: AS-ID-13
    """AS-ID-13 (spec-identity.md): a token without the decision-answer scope is refused for scope.
    The refusal is the contract's problem-403 case for the answer operation."""
    assert server_setting is not None, cli_surface.no_server_reason()
    cases = _answer_cases()
    assert SCOPE_CASE in cases, (
        f"contract gap: decisions_answerDecision has no `{SCOPE_CASE}` example (its cases are "
        f"{sorted(cases)}). The decision-answer scope refusal is not in api/examples; the owner "
        "adds it. This test does not invent the expectation."
    )
    api.set_routes(("POST", ANSWER, (SCOPE_CASE,)))
    argv, extra = server_setting.apply(
        ("answer", "--id", "run_01j8k2m3n4", "--text", "Approve"), api.origin
    )
    result = run_cli(argv, cli_env(extra))
    out = _output(result)
    served = api.served()
    posts = _post_answers(served)
    assert len(posts) == 1, (
        f"the CLI sent {len(posts)} answer request(s) for one refused answer; a refusal must be "
        "sent once. A retry or a fallback would hide the refusal and flake."
    )
    assert served[-1] is posts[0], (
        f"the answer was not the CLI's last request: after it the CLI sent {served[-1]}. A "
        "refusal handled by a second call is a retry, not a refusal."
    )
    assert posts[0].case == SCOPE_CASE and posts[0].status == 403, (
        f"the relay served case {posts[0].case!r} with status {posts[0].status}, "
        f"not the scope refusal ({SCOPE_CASE}, 403)"
    )
    assert result.returncode != 0, "the answer succeeded with a token lacking the scope"
    assert re.search(r"\bscope\b", out, re.IGNORECASE), (
        f"the CLI's refusal does not name the scope. Output tail: {out[-400:]!r}"
    )
    assert TRACEBACK not in out, (
        f"the CLI crashed rather than reporting the refusal: {out[-400:]!r}"
    )


def test_as_id_14(cli_surface, server_setting, api, run_cli, cli_env):  # clause: AS-ID-14
    """AS-ID-14 (spec-identity.md): Dana revokes a token; the next call with it is refused. The
    revoke happens in the console (identity_revokePat), which the CLI cannot do, so the route plan
    stands in for it: the first call is answered `ok` and the next one `unauthenticated-401`."""
    assert server_setting is not None, cli_surface.no_server_reason()
    cases = _answer_cases()
    assert "ok" in cases and UNAUTHENTICATED_CASE in cases, (
        f"contract gap: decisions_answerDecision needs both `ok` and `{UNAUTHENTICATED_CASE}` "
        f"examples (its cases are {sorted(cases)})."
    )
    api.set_routes(("POST", ANSWER, ("ok", UNAUTHENTICATED_CASE)))
    argv, extra = server_setting.apply(
        ("answer", "--id", "run_01j8k2m3n4", "--text", "Approve"), api.origin
    )
    env = cli_env(extra)

    first = run_cli(argv, env)
    after_first = api.served()
    assert first.returncode == 0, (
        f"before revocation the token must work: the first answer exited {first.returncode}. "
        f"Stderr tail: {first.stderr[-400:]!r}"
    )
    first_posts = _post_answers(after_first)
    assert len(first_posts) == 1 and 200 <= first_posts[0].status < 300, (
        f"before revocation the first answer was served {first_posts or 'nothing'}, not one 2xx "
        "answer request"
    )

    second = run_cli(argv, env)
    second_posts = _post_answers(api.served()[len(after_first) :])
    assert len(second_posts) == 1, (
        f"the CLI sent {len(second_posts)} answer request(s) after revocation; a refusal must be "
        "sent once, not retried"
    )
    refusal = second_posts[0]
    assert refusal.case == UNAUTHENTICATED_CASE and refusal.status == 401, (
        f"the call after revocation was served case {refusal.case!r} with status {refusal.status}, "
        "not the 401 refusal"
    )
    assert second.returncode != 0, "the call with a revoked token succeeded"
    assert TRACEBACK not in _output(second), (
        f"the CLI crashed rather than reporting the refusal: {_output(second)[-400:]!r}"
    )
    detail = _example(f"decisions/decisions_answerDecision.{UNAUTHENTICATED_CASE}.yaml")["detail"]
    out = _output(second)
    named = (
        detail in out
        or re.search(r"\bunauthenticated\b", out, re.IGNORECASE) is not None
        or re.search(r"\b401\b", out) is not None
    )
    assert named, (
        f"the CLI's refusal names neither the 401, the code, nor the detail of the problem. "
        f"Output tail: {out[-400:]!r}"
    )
