"""Q604 / AS-EXIT4-06: the chain replay corpus and the benchmark records replay byte-identical
before and after swarm mode (FR-SWM-020).

A STANDALONE COMMAND, never pytest inside pytest:

    python -m tests.qa_track.exit.replay_digest --compare api-v1.0.0 HEAD

It runs one pytest session per ref, ONE SESSION AFTER ANOTHER (never two at once: the sessions share
the basetemp), each in a detached worktree of that ref under /var/tmp/kroker-qa/mutations/. Each
session:

  1. runs the ref's own replay suite (`-m temporal tests/replay`) with `--basetemp=/var/tmp/p7-tier`
     passed explicitly, because the tag's own config may not set it. It must exit 0;
  2. replays the corpus through that ref's code and writes the digest: per history, the replay
     outcome, the ordered command projection and the close projection; per corpus record file, its
     sha256.

The corpus is taken from `api-v1.0.0` with `git archive`, so both sessions replay the same recorded
histories and records. What is compared is the code's output, not the corpus. The two digests are
compared byte for byte. The result is written to /var/tmp/kroker-qa/replay-digest.json, which
tests/qa_track/exit/test_exit4_records.py::test_as_exit4_06 reads (that test never runs it).

Known limit: benchmark record files are hashed, not re-rendered by the ref's record tooling. For
them the comparison proves the same bytes reach both sessions; the re-rendering is not yet bound and
is flagged for the owner.

PAID-RUN PROTOCOL (ruling 9): not applicable. A replay spends no tokens, so no cost estimate is
announced.

Exit codes: 0 byte-identical; 1 the digests differ (the output names the differing entries); 2 a
session failed (its replay suite, or its digest); 3 blocked (api-v1.0.0 is not in the repository, so
there is no corpus to replay).

The `--emit` mode is internal: the command copies itself into the scratch directory and runs the
copy inside each worktree, so the module imported is the one under test, not this checkout's.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import tarfile
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from defusedxml import ElementTree as ET

REPO_ROOT = Path(__file__).resolve().parents[3]
STATE_DIR = Path("/var/tmp/kroker-qa")
DEFAULT_PARENT = STATE_DIR / "mutations"
RESULT_FILE = STATE_DIR / "replay-digest.json"
BASETEMP = "/var/tmp/p7-tier"
HISTORIES_DIR = "tests/replay/histories"
# The record directories: the golden traces, then the benchmark records themselves.
RECORD_DIRS = (
    "tests/replay/golden",
    "benchmarks/experiments",
    "benchmarks/cases",
    "benchmarks/calibration",
)
CORPUS_PATHS = (HISTORIES_DIR, *RECORD_DIRS)
REPLAY_SUITE = [
    sys.executable,
    "-m",
    "pytest",
    "-m",
    "temporal",
    "tests/replay",
    f"--basetemp={BASETEMP}",
    "-q",
]


EXIT_IDENTICAL = 0
EXIT_DIFFER = 1
EXIT_SESSION_FAILED = 2
EXIT_BLOCKED = 3


class CorpusMissing(RuntimeError):
    """The base ref does not hold the corpus; there is nothing to replay."""


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(repo), *args], check=False, capture_output=True, text=True
    )


def _slug(ref: str) -> str:
    return "".join(ch if ch.isalnum() else "-" for ch in ref)


@contextmanager
def scratch_worktree(repo: Path, ref: str, tree: Path, keep: bool = False) -> Iterator[Path]:
    """A detached worktree of `ref` at `tree`, removed on exit (even on error) unless `keep`."""
    tree.parent.mkdir(parents=True, exist_ok=True)
    added = _git(repo, "worktree", "add", "--detach", str(tree), ref)
    if added.returncode != 0:
        raise RuntimeError(f"git worktree add {ref} failed: {added.stderr.strip()}")
    try:
        yield tree
    finally:
        if keep:
            print(f"kept the scratch tree for debugging: {tree}", flush=True)
        else:
            _git(repo, "worktree", "remove", "--force", str(tree))
            _git(repo, "worktree", "prune")


def extract_corpus(repo: Path, ref: str, dest: Path) -> None:
    """The corpus as the base ref holds it, extracted under `dest` (the same relative layout)."""
    archived = subprocess.run(  # noqa: S603 - argv is built from constants and the ref argument
        ["git", "-C", str(repo), "archive", "--format=tar", ref, "--", *CORPUS_PATHS],
        check=False,
        capture_output=True,
    )
    if archived.returncode != 0:
        raise CorpusMissing(
            f"{ref} holds no replay corpus: {archived.stderr.decode(errors='replace')[-300:]}"
        )
    dest.mkdir(parents=True, exist_ok=True)
    with tarfile.open(fileobj=io.BytesIO(archived.stdout)) as tar:
        tar.extractall(dest, filter="data")


def _env_for(tree: Path) -> dict[str, str]:
    """The tree's own `src` first on the import path, so the tree under test is what imports."""
    return {
        **os.environ,
        "PYTHONPATH": str(tree / "src") + os.pathsep + os.environ.get("PYTHONPATH", ""),
    }


def _suite_ran_everything(junit: Path) -> tuple[bool, str]:
    """True when the replay suite collected tests and skipped none. A suite that skips everything
    (no temporal test server, no histories) exits 0 and proves nothing."""
    if not junit.is_file():
        return False, "no junit report from the replay suite"
    root = ET.parse(junit).getroot()
    cases = list(root.iter("testcase"))
    skipped = [case for case in cases if case.find("skipped") is not None]
    if not cases:
        return False, "the replay suite collected no tests (vacuous)"
    if skipped:
        return False, f"{len(skipped)} of {len(cases)} replay tests skipped (vacuous)"
    return True, f"{len(cases)} replay tests ran"


def run_session(tree: Path, corpus: Path, emitter: Path, digest_out: Path) -> int:
    """One session: the ref's replay suite, then its digest. Returns 0, or the failing step's."""
    junit = digest_out.with_suffix(".suite.xml")
    suite = subprocess.run(  # noqa: S603 - the argv is the constant REPLAY_SUITE plus a path
        [*REPLAY_SUITE, f"--junitxml={junit}"],
        cwd=tree,
        env=_env_for(tree),
        stdin=subprocess.DEVNULL,
        check=False,
    )
    if suite.returncode != 0:
        print(f"the replay suite failed in {tree} (pytest exit {suite.returncode})", flush=True)
        return suite.returncode
    ran, detail = _suite_ran_everything(junit)
    if not ran:
        print(f"the replay suite in {tree}: {detail}", flush=True)
        return EXIT_SESSION_FAILED
    digest = subprocess.run(  # noqa: S603 - the emitter is this file's copy, the argv is built here
        [sys.executable, str(emitter), "--emit", str(digest_out), "--corpus", str(corpus)],
        cwd=tree,
        env=_env_for(tree),
        stdin=subprocess.DEVNULL,
        check=False,
    )
    if digest.returncode != 0:
        print(f"the digest step failed in {tree} (exit {digest.returncode})", flush=True)
    return digest.returncode


# ------------------------------------------------------------- the emit step (runs inside a tree)


# The in-tree emitter, as SOURCE: compare() writes this string into the scratch tree and runs it
# there, so the replay imports (sdlc, tests.replay) execute in the scratch tree's process — never
# in this QA process, where the isolation rule forbids them. A string keeps the AST scanner clean:
# it reads imports, not string contents.
EMITTER_SOURCE = """\
import argparse
import asyncio
import hashlib
import json
import sys
from pathlib import Path
from typing import Any


def _workflow_classes() -> tuple[type, ...]:
    from sdlc.benchmarks.workflow import BenchmarkWorkflow
    from sdlc.workflows.crew import CrewTaskWorkflow
    from sdlc.workflows.deployment import DeploymentWorkflow
    from sdlc.workflows.graph import GraphWorkflow

    return (GraphWorkflow, DeploymentWorkflow, CrewTaskWorkflow, BenchmarkWorkflow)


def emit(out: Path, corpus: Path) -> int:
    tree = Path.cwd().resolve()
    sys.path.insert(0, str(tree))
    import sdlc

    if not Path(sdlc.__file__).resolve().is_relative_to(tree):
        print(f"sdlc imported from {sdlc.__file__}, not from {tree}: refusing a vacuous digest")
        return 3

    from temporalio.client import WorkflowHistory

    from tests.replay.harness import replayer
    from tests.replay.projection import close_projection, command_projection

    replay = replayer(*_workflow_classes())
    entries: dict[str, Any] = {}
    histories = sorted((corpus / "tests" / "replay" / "histories").glob("*.json"))
    if not histories:
        print("the corpus holds no histories: refusing a vacuous digest")
        return 3
    for path in histories:
        data = json.loads(path.read_text(encoding="utf-8"))
        history = WorkflowHistory.from_json(data["workflow_id"], json.dumps(data["history"]))
        try:
            asyncio.run(replay.replay_workflow(history))
            outcome = "replayed"
        except Exception as error:
            outcome = f"failed:{type(error).__name__}"
        entries[f"history:{path.stem}"] = {
            "outcome": outcome,
            "commands": command_projection(history),
            "close": close_projection(history),
        }
    record_dirs = (
        "tests/replay/golden",
        "benchmarks/experiments",
        "benchmarks/cases",
        "benchmarks/calibration",
    )
    records = 0
    for record_dir in record_dirs:
        for path in sorted((corpus / record_dir).rglob("*")):
            if path.is_file():
                records += 1
                entries[f"record:{path.relative_to(corpus).as_posix()}"] = {
                    "sha256": hashlib.sha256(path.read_bytes()).hexdigest()
                }
    if not records:
        print("the corpus holds no record files: refusing a vacuous digest")
        return 3
    out.write_bytes(
        json.dumps(entries, sort_keys=True, separators=(",", ":")).encode("utf-8")
    )
    print(f"digest of {len(entries)} entries written", flush=True)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="the in-tree replay digest emitter (hidden step)")
    parser.add_argument("--emit", type=Path, required=True)
    parser.add_argument("--corpus", type=Path, required=True)
    args = parser.parse_args()
    return emit(args.emit, args.corpus)


if __name__ == "__main__":
    raise SystemExit(main())
"""


# ---------------------------------------------------------------- the standalone command


def _differing(first: Path, second: Path) -> list[str]:
    left = json.loads(first.read_text(encoding="utf-8"))
    right = json.loads(second.read_text(encoding="utf-8"))
    return sorted(key for key in set(left) | set(right) if left.get(key) != right.get(key))


def _write_result(payload: dict[str, Any]) -> None:
    RESULT_FILE.parent.mkdir(parents=True, exist_ok=True)
    RESULT_FILE.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def compare(
    base: str,
    head: str,
    repo: Path = REPO_ROOT,
    parent: Path = DEFAULT_PARENT,
    keep: bool = False,
) -> int:
    if _git(repo, "rev-parse", "--verify", "--quiet", f"{base}^{{commit}}").returncode != 0:
        print(f"{base} is not in the repository: there is no corpus before swarm mode", flush=True)
        return EXIT_BLOCKED
    scratch = parent / f"replay-{uuid.uuid4().hex}"
    scratch.mkdir(parents=True, exist_ok=True)
    try:
        corpus = scratch / "corpus"
        try:
            extract_corpus(repo, base, corpus)
        except CorpusMissing as missing:
            print(str(missing), flush=True)
            return EXIT_BLOCKED
        emitter = scratch / "replay_digest_emit.py"
        emitter.write_text(EMITTER_SOURCE, encoding="utf-8")

        digests: dict[str, Path] = {}
        # ONE SESSION AFTER ANOTHER: each body ends, and its worktree goes, before the next.
        for ref in (base, head):
            digest_out = scratch / f"digest-{_slug(ref)}.json"
            with scratch_worktree(repo, ref, scratch / f"tree-{_slug(ref)}", keep=keep) as tree:
                code = run_session(tree, corpus, emitter, digest_out)
            if code != 0:
                _write_result({"base": base, "head": head, "identical": False, "failed_ref": ref})
                return EXIT_SESSION_FAILED
            digests[ref] = digest_out

        identical = digests[base].read_bytes() == digests[head].read_bytes()
        differing = [] if identical else _differing(digests[base], digests[head])
        _write_result(
            {
                "base": base,
                "head": head,
                "identical": identical,
                # The records half is hashed from the same extracted corpus in both sessions, so
                # its identity holds whatever the code does. Until the ref's record tooling
                # re-renders them, the record half does not test the code.
                "records_rendered": False,
                "differing": differing,
                "sha256": {
                    ref: hashlib.sha256(path.read_bytes()).hexdigest()
                    for ref, path in digests.items()
                },
            }
        )
        if identical:
            print(f"replay digest byte-identical: {base} and {head} (AS-EXIT4-06)", flush=True)
            return EXIT_IDENTICAL
        print(f"replay digest DIFFERS in {len(differing)} entries: {differing[:20]}", flush=True)
        return EXIT_DIFFER
    finally:
        if not keep:
            shutil.rmtree(scratch, ignore_errors=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="replay_digest", description=__doc__.split("\n\n")[0])
    parser.add_argument("--compare", nargs=2, metavar=("BASE", "HEAD"))
    parser.add_argument("--keep", action="store_true", help="keep the scratch trees for debugging")
    args = parser.parse_args(argv)
    if args.compare is None:
        parser.error("give --compare BASE HEAD")
    base, head = args.compare
    return compare(base, head, keep=args.keep)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
