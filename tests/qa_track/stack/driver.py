"""Q401: the QA stack driver. Starts, seeds, addresses and stops the compose stack the stack-tier
tests run against.

    python -m tests.qa_track.stack.driver up     [--topology single|two-host|split]
    python -m tests.qa_track.stack.driver seed   [--topology single|two-host|split]
    python -m tests.qa_track.stack.driver origin
    python -m tests.qa_track.stack.driver down   [--topology single|two-host|split]

Standalone: argparse and subprocess only, no pytest inside. Every compose call runs under the
project name `kroker-qa` (both `-p` and COMPOSE_PROJECT_NAME), so it never touches a stack BE runs.

Exit codes: 0 done; 1 failed (a command or the contract disagreed); 3 blocked on a named task (not
a failure of this driver); 4 refused (the input is not authoritative yet).

Assumptions encoded here, each named where it is used:
- T117: `docs/operations/production.md` holds the install command. It is absent, so `up` refuses.
- M2: the prod profile of docker-compose.yml exists. It does not yet (the file has only `demo`), so
  the install command is a cited constant that `up` never runs while the doc is absent.
- T407 / T410 / T412: the seed's sign-in, token and project steps; see seed.py.
- T801: the split topology's deploy files; `deploy/split` is absent, so `--topology split` skips.
- ruling 5: the two-host topology needs the Docker context `kroker-qa-b`.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from tests.qa_track.stack.seed import (
    PRINCIPALS_FILE,
    STACK_FILE,
    SeedBlocked,
    SeedFailed,
    run_seed,
)

PROJECT_NAME = "kroker-qa"
REPO_ROOT = Path(__file__).resolve().parents[3]
STATE_DIR = Path("/var/tmp/kroker-qa")
SPLIT_DIR = REPO_ROOT / "deploy" / "split"
TOPOLOGIES = ("single", "two-host", "split")
TWO_HOST_CONTEXT = "kroker-qa-b"
COMMAND_TIMEOUT_SECONDS = 900
PROBE_TIMEOUT_SECONDS = 20

EXIT_OK = 0
EXIT_FAILED = 1
EXIT_BLOCKED = 3
EXIT_REFUSED = 4

# The install command, expected from M2. Source: docker-compose.yml's prod profile. That profile
# does not exist yet (the file declares only `demo`), so this constant is a placeholder that `up`
# never runs while docs/operations/production.md is absent (T117). It is not an invented install.
INSTALL_COMMAND_SOURCE = "docker-compose.yml, prod profile (expected from M2; not yet defined)"
INSTALL_COMMAND: tuple[str, ...] = (
    "docker",
    "compose",
    "-p",
    PROJECT_NAME,
    "--profile",
    "prod",
    "up",
    "--detach",
    "--wait",
)
TEARDOWN_COMMAND: tuple[str, ...] = ("docker", "compose", "-p", PROJECT_NAME, "down")

REFUSAL_T117 = (
    "docs/operations/production.md is absent (T117): the install command is not authoritative yet"
)


@dataclass(frozen=True)
class Outcome:
    code: int
    message: str


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m tests.qa_track.stack.driver",
        description="Start, seed, address and stop the QA compose stack (project kroker-qa).",
    )
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("up", "seed", "down"):
        sub = commands.add_parser(name, help=_HELP[name])
        sub.add_argument(
            "--topology",
            choices=TOPOLOGIES,
            default="single",
            help="single (default), two-host (Docker context kroker-qa-b) or split (T801)",
        )
    commands.add_parser("origin", help="print the API origin in stack.json")
    return parser


_HELP = {
    "up": "run the install command of docs/operations/production.md (refuses while absent)",
    "seed": "sign Olga in, create Billing and Search, invite the personas, mint their tokens",
    "down": "stop the kroker-qa compose project",
}


def compose_environment(base: Mapping[str, str] | None = None) -> dict[str, str]:
    """The environment for every compose call: the project name is always kroker-qa."""
    env = dict(os.environ if base is None else base)
    env["COMPOSE_PROJECT_NAME"] = PROJECT_NAME
    return env


def _run(argv: Sequence[str], *, cwd: Path, timeout: int) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # noqa: S603 - argv is a constant or built from validated inputs
        list(argv),
        cwd=cwd,
        env=compose_environment(),
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )


def topology_blocker(topology: str, *, probe: bool = True) -> Outcome | None:
    """None when the topology can run here; otherwise the named task that unblocks it."""
    if topology not in TOPOLOGIES:
        return Outcome(EXIT_FAILED, f"unknown topology {topology!r}")
    if topology == "two-host":
        if not probe:
            return None
        try:
            found = _run(
                ("docker", "context", "inspect", TWO_HOST_CONTEXT),
                cwd=REPO_ROOT,
                timeout=PROBE_TIMEOUT_SECONDS,
            )
        except (OSError, subprocess.TimeoutExpired) as error:
            return Outcome(EXIT_BLOCKED, f"BLOCKED (ruling 5): cannot probe Docker: {error}")
        if found.returncode != 0:
            return Outcome(
                EXIT_BLOCKED,
                f"BLOCKED (ruling 5): Docker context {TWO_HOST_CONTEXT!r} is absent",
            )
    if topology == "split" and not SPLIT_DIR.is_dir():
        return Outcome(EXIT_BLOCKED, f"BLOCKED (T801): {SPLIT_DIR} is absent")
    return None


def cmd_up(topology: str, *, repo: Path = REPO_ROOT, probe: bool = True) -> Outcome:
    doc = repo / "docs" / "operations" / "production.md"
    if not doc.is_file():
        return Outcome(EXIT_REFUSED, REFUSAL_T117)
    blocker = topology_blocker(topology, probe=probe)
    if blocker is not None:
        return blocker
    try:
        done = _run(INSTALL_COMMAND, cwd=repo, timeout=COMMAND_TIMEOUT_SECONDS)
    except subprocess.TimeoutExpired:
        return Outcome(EXIT_FAILED, f"up timed out after {COMMAND_TIMEOUT_SECONDS}s")
    if done.returncode != 0:
        return Outcome(EXIT_FAILED, f"up failed ({done.returncode}): {done.stderr.strip()}")
    return Outcome(EXIT_OK, f"stack {PROJECT_NAME} is up")


def cmd_seed(topology: str, *, state_dir: Path = STATE_DIR, probe: bool = True) -> Outcome:
    blocker = topology_blocker(topology, probe=probe)
    if blocker is not None:
        return blocker
    try:
        principals = run_seed(state_dir)
    except SeedBlocked as blocked:
        return Outcome(EXIT_BLOCKED, str(blocked))
    except SeedFailed as failed:
        return Outcome(EXIT_FAILED, f"seed failed: {failed}")
    except Exception as error:  # an API refusal or an unreachable stack: named, never silent
        return Outcome(EXIT_FAILED, f"seed failed: {error}")
    return Outcome(
        EXIT_OK,
        f"seeded {len(principals)} personas into {state_dir / PRINCIPALS_FILE}",
    )


def cmd_origin(*, state_dir: Path = STATE_DIR) -> Outcome:
    stack = state_dir / STACK_FILE
    if not stack.is_file():
        return Outcome(EXIT_BLOCKED, f"BLOCKED (T117): {stack} is absent: run up and seed first")
    try:
        data = json.loads(stack.read_text(encoding="utf-8"))
    except ValueError as error:
        return Outcome(EXIT_FAILED, f"{stack} is not JSON: {error}")
    base = data.get("baseURL") if isinstance(data, dict) else None
    if not isinstance(base, str) or not base.startswith("http"):
        return Outcome(EXIT_FAILED, f"{stack} has no HTTP baseURL")
    return Outcome(EXIT_OK, base)


def cmd_down(topology: str, *, repo: Path = REPO_ROOT) -> Outcome:
    blocker = topology_blocker(topology, probe=False)
    if blocker is not None:
        return blocker
    try:
        done = _run(TEARDOWN_COMMAND, cwd=repo, timeout=COMMAND_TIMEOUT_SECONDS)
    except subprocess.TimeoutExpired:
        return Outcome(EXIT_FAILED, f"down timed out after {COMMAND_TIMEOUT_SECONDS}s")
    if done.returncode != 0:
        return Outcome(EXIT_FAILED, f"down failed ({done.returncode}): {done.stderr.strip()}")
    return Outcome(EXIT_OK, f"stack {PROJECT_NAME} is down")


def dispatch(args: argparse.Namespace) -> Outcome:
    if args.command == "origin":
        return cmd_origin()
    if args.command == "up":
        return cmd_up(args.topology)
    if args.command == "seed":
        return cmd_seed(args.topology)
    return cmd_down(args.topology)


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    outcome = dispatch(args)
    stream = sys.stdout if outcome.code == EXIT_OK else sys.stderr
    print(outcome.message, file=stream)
    return outcome.code


if __name__ == "__main__":
    raise SystemExit(main())
