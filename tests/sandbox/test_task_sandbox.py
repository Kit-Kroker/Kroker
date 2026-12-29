"""One sandbox per code task (027 T209; FR-PLT-020).

A code task's sandbox is addressed by a deterministic id, made from the run's id and the task's;
the harness activity creates it, attaches to it or re-creates it; the harness CLI, its toolchain,
the task's tree and the containment hook run inside it. These rows start with the id; the rest of
the task's rows follow as the task is built.
"""

from __future__ import annotations

import asyncio
import io
import subprocess
import sys
import tarfile
import tempfile
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

import sdlc.sandbox.process
from sdlc.sandbox.activities import ACTIVITIES, sandbox_attach, sandbox_create, sandbox_stop
from sdlc.sandbox.container import HOME, NAME_PREFIX, WORKSPACE, ContainerRuntime
from sdlc.sandbox.engine import PYTHON_INSIDE, STAGED, EngineError, _opened, cli_stream
from sdlc.sandbox.policy import (
    SANDBOX_IMAGE_ENV,
    SandboxPolicyError,
    sandbox_image,
    set_worker_runtime,
)
from sdlc.sandbox.process import ProcessRuntime
from sdlc.sandbox.runtime import (
    ID_PATTERN,
    NO_ISOLATION,
    Sandbox,
    SandboxError,
    SandboxNotWired,
    SandboxTier,
    SandboxUnavailable,
    sandbox_id_for,
    validate_id,
)
from sdlc.sandbox.task import (
    LOCKS_ROOT_ENV,
    SandboxBusy,
    SandboxTaskInput,
    TaskSandbox,
    open_task_sandbox,
    sandbox_lock,
    task_spec,
    wiring_wanted,
)
from tests.sandbox.engine import docker_row
from tests.sandbox.recorder import NAME, SPEC, Engine, _runtime
from tests.sandbox.task_fakes import FakeRuntime

# ------------------------------------------------------------------ the id of a task's sandbox


def test_the_id_is_deterministic_and_one_the_engine_takes() -> None:
    first = sandbox_id_for("feature-my-run", "t04")
    second = sandbox_id_for("feature-my-run", "t04")

    assert first == second
    validate_id(first)  # a container's name and a directory's: it raises if it is neither
    assert ID_PATTERN.fullmatch(first), first


def test_two_tasks_of_one_run_differ_and_one_task_keeps_its_id_across_attempts() -> None:
    # The id is from the run and the task alone (FR-PLT-020): a retry or a restart of the run
    # under the same id addresses the same sandbox, and two tasks never share one.
    assert sandbox_id_for("feature-my-run", "t04") != sandbox_id_for("feature-my-run", "t05")
    assert sandbox_id_for("feature-my-run", "t04") != sandbox_id_for("feature-other-run", "t04")
    assert sandbox_id_for("feature-my-run", "t04") == sandbox_id_for("feature-my-run", "t04")


def test_the_id_folds_what_the_engine_refuses() -> None:
    # A workflow id may carry any character a slug kept, and a task id is an unconstrained
    # string; the sandbox id is lower-case and spells every other run of characters one dash.
    sandbox_id = sandbox_id_for("Feature/My Run: Té", "Task #4 (auth)")

    assert ID_PATTERN.fullmatch(sandbox_id), sandbox_id
    assert "--" not in sandbox_id and sandbox_id == sandbox_id.lower(), sandbox_id
    assert sandbox_id.startswith("feature-my-run"), sandbox_id
    # and nothing an engine refuses is left at the edges either, be the id long or short
    edged = sandbox_id_for("-Feature-My-Run-", "-t4-")
    assert edged.startswith("feature-my-run-t4-"), edged
    validate_id(edged)


def test_long_ids_are_cut_and_the_hash_keeps_them_apart() -> None:
    # Two runs — or two tasks — whose ids agree on more than the id keeps must not address one
    # sandbox; and what the id keeps is cut, whatever it was given.
    prefix = "a-run-whose-id-is-far-longer-than-what-a-sandbox-id-keeps-of-it-" * 4
    alike = sandbox_id_for(prefix + "one", "t04")
    other = sandbox_id_for(prefix + "two", "t04")
    third = sandbox_id_for("x" * 300, "y" * 300 + "a")
    fourth = sandbox_id_for("x" * 300, "y" * 300 + "b")

    assert alike != other and third != fourth
    assert max(len(alike), len(other), len(third), len(fourth)) <= 128


def test_an_id_with_nothing_left_to_spell_still_starts_right() -> None:
    # ID_PATTERN starts with a letter or a digit: an id made only of characters the engine
    # refuses must not begin with a dash or be empty.
    sandbox_id = sandbox_id_for("---", "task")

    assert ID_PATTERN.fullmatch(sandbox_id), sandbox_id
    assert sandbox_id[0].isalnum(), sandbox_id


@pytest.mark.parametrize(
    ("run_id", "task_id"),
    [
        ("feature-my-run", "t04"),
        ("Feature/My Run: Té", "Task #4 (auth)"),
        ("---", "task"),
        ("x" * 300, "y" * 300),
        ("run.with.dots", "task_with_underscores"),
        ("", ""),
    ],
)
def test_every_id_the_function_makes_is_one_the_engine_takes(run_id: str, task_id: str) -> None:
    validate_id(sandbox_id_for(run_id, task_id))


# --------------------- a code task's sandbox: the image, the activities, the lock, an attempt

IMAGE = "kroker-sandbox:row"
"""The image a row names for a code task's sandbox."""


@pytest.fixture
def the_worker_runtime() -> Iterator[FakeRuntime]:
    """The worker process's one runtime, a fake for the length of a row."""
    runtime = FakeRuntime()
    set_worker_runtime(runtime)
    yield runtime
    set_worker_runtime(None)


def _open(
    runtime: FakeRuntime,
    *,
    worktree: Path,
    env: dict[str, str] | None = None,
    attempt: int = 1,
) -> TaskSandbox:
    """The task's sandbox, on a fake that is the worker's runtime for the length of the call."""
    set_worker_runtime(runtime)
    try:
        return open_task_sandbox("run", "t04", worktree=worktree, env=env or {}, attempt=attempt)
    finally:
        set_worker_runtime(None)


def _worktree(path: Path) -> Path:
    """A task's worktree as the worker has it: files, and the ``.git`` file of a linked worktree."""
    (path / "src").mkdir(parents=True)
    (path / "src" / "a.py").write_text("print(1)\n", encoding="utf-8")
    (path / ".git").write_text("gitdir: /elsewhere/.git/worktrees/wt\n", encoding="utf-8")
    return path


def _names(tree: bytes) -> list[str]:
    with tarfile.open(fileobj=io.BytesIO(tree)) as tar:
        return sorted(tar.getnames())


def test_a_code_task_sandbox_is_made_from_the_image_the_variable_names(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv(SANDBOX_IMAGE_ENV, raising=False)
    assert sandbox_image({}) == ""
    assert sandbox_image({SANDBOX_IMAGE_ENV: " kroker-sandbox:t209 "}) == "kroker-sandbox:t209"
    monkeypatch.setenv(SANDBOX_IMAGE_ENV, "kroker-sandbox:from-env")
    assert sandbox_image() == "kroker-sandbox:from-env"


def test_an_os_level_tier_refuses_by_name_when_no_image_is_named(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Every tier through an engine is made from an image; without a name the refusal says which
    # variable. The process tier runs a code task in its own worktree and is made from none.
    monkeypatch.delenv(SANDBOX_IMAGE_ENV, raising=False)
    for tier in (SandboxTier.CONTAINER, SandboxTier.CONTAINER_NESTED, SandboxTier.MICROVM):
        with pytest.raises(SandboxUnavailable, match=SANDBOX_IMAGE_ENV):
            task_spec("run", "t04", {}, tier)
    monkeypatch.setenv(SANDBOX_IMAGE_ENV, IMAGE)
    spec = task_spec("run", "t04", {"A": "1"}, SandboxTier.CONTAINER)
    assert spec.image == IMAGE and dict(spec.env) == {"A": "1"}
    assert spec.sandbox_id == sandbox_id_for("run", "t04")
    spec.validate()
    # The process tier is made from no image, whatever the variable names.
    bare = task_spec("run", "t04", {}, SandboxTier.PROCESS)
    assert bare.image == "process"
    bare.validate()


def test_the_script_tier_is_no_tier_for_a_code_task() -> None:
    with pytest.raises(SandboxPolicyError, match="script"):
        task_spec("run", "t04", {}, SandboxTier.SCRIPT)


def test_create_attach_and_stop_are_activities_that_call_the_runtime(
    the_worker_runtime: FakeRuntime, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(SANDBOX_IMAGE_ENV, IMAGE)
    runtime = the_worker_runtime
    runtime.made = "attached"
    inp = SandboxTaskInput(run_id="run", task_id="t04", env={"K": "v"})
    sandbox_id = sandbox_id_for("run", "t04")

    created = sandbox_create(inp)
    attached = sandbox_attach(inp)
    sandbox_stop(inp)

    assert [call[0] for call in runtime.calls] == [
        "ensure",
        "how_made",
        "ensure",
        "how_made",
        "stop",
    ]
    assert runtime.spec is not None
    assert runtime.spec.sandbox_id == sandbox_id and dict(runtime.spec.env) == {"K": "v"}
    assert (created.sandbox_id, created.tier, created.isolation) == (
        sandbox_id,
        "container",
        "fake (a row)",
    )
    assert created.made == "attached" and attached == created
    assert runtime.calls[-1] == ("stop", sandbox_id)
    assert [activity.__name__ for activity in ACTIVITIES] == [
        "sandbox_create",
        "sandbox_attach",
        "sandbox_checkpoint",
        "sandbox_restore",
        "sandbox_stop",
    ]
    for defined in ACTIVITIES:
        assert hasattr(defined, "__temporal_activity_definition"), defined


def test_one_attempt_of_a_sandbox_at_a_time(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # A retry that overlaps the attempt it retries must not send a tree into the sandbox under
    # the first one's feet; another sandbox is not held up, and the lock outlives neither.
    monkeypatch.setenv(LOCKS_ROOT_ENV, str(tmp_path))
    with sandbox_lock("sbx_a"):
        with pytest.raises(SandboxBusy, match="sbx_a"):
            with sandbox_lock("sbx_a"):
                pass
        with sandbox_lock("sbx_b"):
            pass
    with sandbox_lock("sbx_a"):
        pass
    assert (tmp_path / "sbx_a.lock").is_file()


def test_the_first_attempt_creates_and_a_later_one_attaches(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(SANDBOX_IMAGE_ENV, IMAGE)
    runtime = FakeRuntime(made="re-created")
    worktree = _worktree(tmp_path / "wt")

    first = _open(runtime, worktree=worktree)
    later = _open(runtime, worktree=worktree, attempt=2)

    assert (first.sandbox_id, first.tier, first.isolation, first.made) == (
        sandbox_id_for("run", "t04"),
        SandboxTier.CONTAINER,
        "fake (a row)",
        "re-created",
    )
    assert first.workspace == WORKSPACE and later.workspace == WORKSPACE
    assert first.record == later.record
    assert [call[0] for call in runtime.calls] == ["ensure", "how_made", "ensure", "how_made"]


def test_on_an_os_level_tier_the_tree_is_cleared_sent_and_made_a_repository(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(SANDBOX_IMAGE_ENV, IMAGE)
    runtime = FakeRuntime()
    worktree = _worktree(tmp_path / "wt")
    sandbox = _open(runtime, worktree=worktree)

    sandbox.send_tree()

    assert [call[0] for call in runtime.calls] == ["ensure", "how_made", "exec", "put_tree", "exec"]
    # An attached sandbox carries nothing of the attempt before: its workspace is cleared first.
    assert runtime.calls[2][1:] == (("find", WORKSPACE, "-mindepth", "1", "-delete"), WORKSPACE)
    assert runtime.calls[3][1:] == (runtime.tree, WORKSPACE)
    names = _names(runtime.tree)
    assert "./.git" not in names, names  # the linked worktree's git file is the worker's
    assert "./src/a.py" in names, names
    (words, where) = runtime.calls[4][1:]
    assert where == WORKSPACE and " ".join(words).startswith("sh -c git init"), words
    assert "git add -A" in words[2] and "commit" in words[2], words


def test_the_tree_comes_back_over_the_worktree_and_keeps_its_git_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(SANDBOX_IMAGE_ENV, IMAGE)
    runtime = FakeRuntime()
    worktree = _worktree(tmp_path / "wt")
    sandbox = _open(runtime, worktree=worktree)
    # What the harness left inside: a.py gone, b.py new, a git repository of the sandbox's own.
    left = tmp_path / "left"
    (left / "src").mkdir(parents=True)
    (left / "src" / "b.py").write_text("print(2)\n", encoding="utf-8")
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w") as tar:
        tar.add(left / "src" / "b.py", arcname="./src/b.py")
    runtime.tree = buffer.getvalue()

    sandbox.receive_tree()

    assert runtime.calls[-1] == ("get_tree", WORKSPACE)
    assert not (worktree / "src" / "a.py").exists()
    assert (worktree / "src" / "b.py").read_text(encoding="utf-8") == "print(2)\n"
    assert (worktree / ".git").read_text(encoding="utf-8").startswith("gitdir: /elsewhere")


def test_a_file_the_cli_needs_is_staged_into_the_sandbox_s_home(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(SANDBOX_IMAGE_ENV, IMAGE)
    runtime = FakeRuntime()
    worktree = _worktree(tmp_path / "wt")
    settings = worktree / "settings.json"
    settings.write_text('{"hooks": {}}', encoding="utf-8")
    sandbox = _open(runtime, worktree=worktree)

    inside = sandbox.stage(settings, "settings.json")
    first = runtime.tree
    again = sandbox.stage(settings, "grants.json")

    assert inside == f"{STAGED}/settings.json" and again == f"{STAGED}/grants.json"
    assert runtime.calls[2][1] == ("mkdir", "-p", "-m", "700", STAGED)  # the place is made once
    assert runtime.calls[3][1:] == (first, STAGED) and runtime.calls[4][1:] == (
        runtime.tree,
        STAGED,
    )
    assert _names(first) == ["settings.json"] and _names(runtime.tree) == ["grants.json"]
    assert sandbox.home == HOME and sandbox.python == PYTHON_INSIDE


def test_the_process_tier_runs_in_the_worktree_and_copies_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv(SANDBOX_IMAGE_ENV, raising=False)
    runtime = FakeRuntime(tier=SandboxTier.PROCESS, isolation=NO_ISOLATION)
    worktree = _worktree(tmp_path / "wt")
    settings = worktree / "settings.json"
    settings.write_text("{}", encoding="utf-8")

    sandbox = _open(runtime, worktree=worktree)
    sandbox.send_tree()
    sandbox.receive_tree()

    assert sandbox.workspace == str(worktree)
    assert sandbox.stage(settings, "settings.json") == str(settings)
    assert sandbox.python == sys.executable and sandbox.home is None
    assert sandbox.isolation == NO_ISOLATION
    assert [call[0] for call in runtime.calls] == ["ensure", "how_made"]


def test_ending_a_task_sandbox_stops_it_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(SANDBOX_IMAGE_ENV, IMAGE)
    runtime = FakeRuntime()
    sandbox = _open(runtime, worktree=tmp_path)

    sandbox.end()
    sandbox.end()

    assert [call[0] for call in runtime.calls] == ["ensure", "how_made", "stop"]


# ------------------------------- the engine's words: a tree in and out, a spawned command


def _gvisored(**engine: Any) -> tuple[ContainerRuntime, Engine]:
    """The runtime on an engine that offers gVisor: the container tier's first delivery."""
    return _runtime(runtimes=("runc", "runsc"), **engine)


def _ensured() -> tuple[ContainerRuntime, Engine, Sandbox]:
    runtime, cli = _gvisored()
    sandbox = runtime.ensure(SPEC)
    cli.calls.clear()
    return runtime, cli, sandbox


def test_a_tree_goes_in_as_a_tar_the_sandbox_s_own_user_unpacks() -> None:
    # tar inside the sandbox reads the stream and owns what it writes: a tree copied in
    # root-owned would be one the sandbox's user could not write.
    runtime, cli, sandbox = _ensured()

    runtime.put_tree(sandbox, io.BytesIO(b"A TREE"), WORKSPACE)

    assert cli.calls == [
        ("docker", "exec", "-i", NAME, "tar", "-x", "-f", "-", "-C", WORKSPACE, "--no-same-owner")
    ]
    assert cli.trees == {WORKSPACE: b"A TREE"}


def test_a_tree_comes_out_as_a_tar_without_the_repository_the_task_made() -> None:
    runtime, cli, sandbox = _ensured()
    cli.trees[WORKSPACE] = b"THE TREE"

    assert runtime.get_tree(sandbox, WORKSPACE) == b"THE TREE"
    assert cli.calls == [
        (
            "docker",
            "exec",
            NAME,
            "tar",
            "-c",
            "-f",
            "-",
            "-C",
            WORKSPACE,
            "--exclude=./.git",
            ".",
        )
    ]


def test_a_tree_is_refused_for_a_sandbox_this_runtime_did_not_ensure() -> None:
    runtime, cli = _gvisored()
    other = Sandbox("sbx_other", SandboxTier.CONTAINER, "gVisor (runsc)")

    with pytest.raises(SandboxError, match="not ensured by this runtime"):
        runtime.put_tree(other, b"", WORKSPACE)
    with pytest.raises(SandboxError, match="not ensured by this runtime"):
        runtime.get_tree(other, WORKSPACE)

    assert cli.calls == []  # nothing reached the engine


def test_a_tree_the_engine_refuses_is_the_engine_s_failure_with_its_words() -> None:
    runtime, cli, sandbox = _ensured()
    cli.fail["exec"] = "tar: /tmp/workspace: cannot open"

    with pytest.raises(EngineError, match="put a tree into") as refused:
        runtime.put_tree(sandbox, b"", WORKSPACE)

    assert refused.value.returncode == 125
    assert "tar: /tmp/workspace: cannot open" in refused.value.stderr


def test_the_record_says_whether_the_sandbox_was_created_attached_to_or_made_again() -> None:
    runtime, cli = _gvisored()
    assert runtime.ensure(SPEC) and runtime.how_made(SPEC.sandbox_id) == "created"
    assert runtime.ensure(SPEC) and runtime.how_made(SPEC.sandbox_id) == "attached"
    cli.records[NAME]["HostConfig"]["Memory"] = 1  # no longer what the spec asks for
    runtime.ensure(SPEC)
    assert runtime.how_made(SPEC.sandbox_id) == "re-created"
    assert runtime.how_made("sbx_never") == ""
    runtime.stop(Sandbox(SPEC.sandbox_id, SandboxTier.CONTAINER, ""))
    assert runtime.how_made(SPEC.sandbox_id) == ""


def test_a_spawned_command_reads_its_environment_from_a_file_that_lives_while_the_sandbox_does(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    runtime, cli, sandbox = _ensured()
    seen: dict[str, Any] = {}

    async def spawn(*argv: str, **kwargs: Any) -> str:
        seen["argv"], seen["kwargs"] = argv, kwargs
        return "a process"

    monkeypatch.setattr(asyncio, "create_subprocess_exec", spawn)

    process = asyncio.run(runtime.spawn(sandbox, ["claude", "-p", "x"], timeout_s=60))

    assert process == "a process"
    argv = list(seen["argv"])
    env_file = Path(argv[argv.index("--env-file") + 1])
    name_at = argv.index(NAME)
    assert argv[: name_at + 1] == [
        "docker",
        "exec",
        "--workdir",
        WORKSPACE,
        "--env-file",
        str(env_file),
        NAME,
    ]
    assert argv[name_at + 1 :] == ["timeout", "-k", "5", "60", "claude", "-p", "x"]
    assert env_file.read_text(encoding="utf-8") == "TASK_SECRET=s3\n"
    # one file for the sandbox, for every command: the second command reads the same one
    asyncio.run(runtime.spawn(sandbox, ["opencode", "run"], timeout_s=60))
    again = Path(list(seen["argv"])[list(seen["argv"]).index("--env-file") + 1])
    assert again == env_file
    assert seen["kwargs"]["stdin"] == asyncio.subprocess.DEVNULL  # type: ignore[attr-defined]
    assert seen["kwargs"]["limit"] == 10_000_000
    assert env_file.is_file()  # it lives while the sandbox is ensured ...
    runtime.stop(sandbox)
    assert not env_file.exists()  # ... and no longer


# --------------------------- on a real sandbox: the tree, a command that streams (an engine)


async def _inside(task: TaskSandbox, *command: str) -> tuple[int, str, str]:
    """One command inside the sandbox through the task's own spawn: its exit code and streams."""
    process = await task.spawn(list(command))
    assert process.stdout is not None and process.stderr is not None
    out, err = await asyncio.gather(process.stdout.read(), process.stderr.read())
    return await process.wait(), out.decode(errors="replace"), err.decode(errors="replace")


def _run_inside(task: TaskSandbox, *command: str) -> tuple[int, str, str]:
    return asyncio.run(_inside(task, *command))


@docker_row
def test_docker_a_task_sandbox_takes_the_tree_gives_it_back_and_ends(
    needs_engine: None,
    sandbox_image: str,
    no_leftover_sandboxes: list[str],
    unique_id: str,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setenv(SANDBOX_IMAGE_ENV, sandbox_image)
    monkeypatch.setenv(LOCKS_ROOT_ENV, str(tmp_path / "locks"))
    sandbox_id = sandbox_id_for("row", unique_id)
    no_leftover_sandboxes.append(NAME_PREFIX + sandbox_id)
    runtime = ContainerRuntime()
    set_worker_runtime(runtime)
    worktree = _worktree(tmp_path / "wt")
    (worktree / "bin").mkdir()
    script = worktree / "bin" / "run.sh"
    script.write_text("#!/bin/sh\necho ran\n", encoding="utf-8")
    script.chmod(0o755)

    with sandbox_lock(sandbox_id):
        task = open_task_sandbox("row", unique_id, worktree=worktree, env={"TASK_VAR": "t209"})
        try:
            assert task.in_engine and task.workspace == WORKSPACE
            task.send_tree()
            code, out, err = _run_inside(
                task,
                "sh",
                "-c",
                "cat src/a.py; echo; git status --porcelain | wc -l; git log --oneline | wc -l; "
                "stat -c %u:%g src/a.py; stat -c %a bin/run.sh; echo $TASK_VAR; "
                "test -w src/a.py && echo writable; git rev-parse --is-inside-work-tree",
            )
            assert code == 0, err
            assert out.splitlines() == [
                "print(1)",
                "",  # the `echo` after a file that ends in a newline
                "0",  # one commit, nothing uncommitted: the tree is a repository of its own
                "1",
                "65532:65532",  # the sandbox's own user owns what it was given
                "755",  # and the tree keeps its modes: an executable is one inside too
                "t209",  # the task's environment, from the file
                "writable",
                "true",
            ]
            code, _, err = _run_inside(
                task,
                "sh",
                "-c",
                "echo 'print(2)' > src/b.py && rm src/a.py && git add -A && "
                "git -c user.name=t -c user.email=t@t commit -qm work",
            )
            assert code == 0, err
            task.receive_tree()
            task.end()
        finally:
            set_worker_runtime(None)

    # over the worker's worktree: what the sandbox has, and nothing it has not
    assert (worktree / "src" / "b.py").read_text(encoding="utf-8") == "print(2)\n"
    assert not (worktree / "src" / "a.py").exists()
    assert not (worktree / ".git").is_dir()  # the sandbox's repository does not come out
    assert (worktree / ".git").read_text(encoding="utf-8").startswith("gitdir: /elsewhere")
    assert (worktree / "bin" / "run.sh").stat().st_mode & 0o111 == 0o111  # type: ignore[operator]
    left = subprocess.run(
        ["docker", "ps", "-aq", "--filter", f"name=^/{NAME_PREFIX}{sandbox_id}$"],
        capture_output=True,
        text=True,
        check=True,
    )
    assert left.stdout.strip() == ""  # ended


@docker_row
def test_docker_sending_a_tree_again_leaves_nothing_of_the_one_before(
    needs_engine: None,
    sandbox_image: str,
    no_leftover_sandboxes: list[str],
    unique_id: str,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setenv(SANDBOX_IMAGE_ENV, sandbox_image)
    monkeypatch.setenv(LOCKS_ROOT_ENV, str(tmp_path / "locks"))
    sandbox_id = sandbox_id_for("row", unique_id)
    no_leftover_sandboxes.append(NAME_PREFIX + sandbox_id)
    set_worker_runtime(ContainerRuntime())
    worktree = _worktree(tmp_path / "wt")
    try:
        task = open_task_sandbox("row", unique_id, worktree=worktree, env={})
        task.send_tree()
        (worktree / "src" / "a.py").unlink()
        (worktree / "later.txt").write_text("later\n", encoding="utf-8")
        task.send_tree()

        code, out, err = _run_inside(
            task, "sh", "-c", "ls -A; echo --; ls -A src; echo --; git status --porcelain | wc -l"
        )

        assert code == 0, err
        # later.txt (and the empty src/) in a repository made again: nothing of a.py is left
        # (.git is the sandbox's own repository, made again with the second tree)
        assert out.splitlines() == [".git", "later.txt", "src", "--", "--", "0"]
    finally:
        set_worker_runtime(None)


@docker_row
def test_docker_a_spawned_command_streams_and_stop_ends_what_it_started(
    needs_engine: None,
    sandbox_image: str,
    no_leftover_sandboxes: list[str],
    unique_id: str,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setenv(SANDBOX_IMAGE_ENV, sandbox_image)
    monkeypatch.setenv(LOCKS_ROOT_ENV, str(tmp_path / "locks"))
    sandbox_id = sandbox_id_for("row", unique_id)
    no_leftover_sandboxes.append(NAME_PREFIX + sandbox_id)
    set_worker_runtime(ContainerRuntime())
    worktree = _worktree(tmp_path / "wt")
    try:
        task = open_task_sandbox("row", unique_id, worktree=worktree, env={})
        code, out, err = _run_inside(task, "sh", "-c", "echo out; echo err >&2; exit 3")
        assert (code, out, err) == (3, "out\n", "err\n")

        async def _start_and_stop() -> int:
            hanging = await task.spawn(["sh", "-c", "sleep 300"])
            task.end()  # the client's end does not end the command; this does
            assert hanging.stdout is not None
            return await asyncio.wait_for(hanging.wait(), timeout=60)

        assert asyncio.run(_start_and_stop()) != 0
    finally:
        set_worker_runtime(None)


@docker_row
def test_docker_the_hook_module_is_inside_on_the_image_s_own_interpreter(
    needs_engine: None,
    sandbox_image: str,
    no_leftover_sandboxes: list[str],
    unique_id: str,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setenv(SANDBOX_IMAGE_ENV, sandbox_image)
    monkeypatch.setenv(LOCKS_ROOT_ENV, str(tmp_path / "locks"))
    sandbox_id = sandbox_id_for("row", unique_id)
    no_leftover_sandboxes.append(NAME_PREFIX + sandbox_id)
    set_worker_runtime(ContainerRuntime())
    try:
        task = open_task_sandbox("row", unique_id, worktree=tmp_path, env={})
        code, out, err = _run_inside(
            task,
            PYTHON_INSIDE,
            "-c",
            "import sdlc.harness.hook; import sdlc.sandbox.task; print('hook ok')",
        )
        assert (code, out.strip(), err) == (0, "hook ok", "")
        code, out, _ = _run_inside(task, "git", "--version")
        assert code == 0 and out.startswith("git version")
        task.end()
    finally:
        set_worker_runtime(None)


# ---------------- the wiring a code task's sandbox wants: two refusals apart from all others


def test_the_wiring_a_sandbox_wants_is_refused_by_its_own_name(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    # Ruled 2026-12-26 (option B): outside prod a coding task falls back to the worker on
    # exactly these two, and on nothing else, so each is a class of its own, under its own name.
    monkeypatch.delenv(SANDBOX_IMAGE_ENV, raising=False)
    with pytest.raises(SandboxNotWired) as wanted:
        task_spec("run", "t04", {}, SandboxTier.CONTAINER)
    assert wanted.value.wiring == "image" and SANDBOX_IMAGE_ENV in str(wanted.value)
    again = wiring_wanted(SandboxTier.CONTAINER)
    assert again is not None and (again.wiring, str(again)) == ("image", str(wanted.value))
    monkeypatch.setattr(sdlc.sandbox.process.os, "geteuid", lambda: 0)  # the dev stack's worker
    with pytest.raises(SandboxNotWired) as wanted:
        ProcessRuntime(root=tmp_path / "sandboxes").ensure(
            task_spec("run", "t04", {}, SandboxTier.PROCESS)
        )
    assert wanted.value.wiring == "process-user" and "root" in str(wanted.value)
    again = wiring_wanted(SandboxTier.PROCESS)
    assert again is not None and (again.wiring, str(again)) == ("process-user", str(wanted.value))
    assert not (tmp_path / "sandboxes").exists()  # nothing was made along the way


def test_where_the_wiring_is_there_nothing_is_wanted(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(SANDBOX_IMAGE_ENV, IMAGE)
    for tier in SandboxTier:
        if tier is not SandboxTier.SCRIPT:
            assert wiring_wanted(tier) is None, tier


def test_no_other_refusal_is_a_wiring(monkeypatch: pytest.MonkeyPatch) -> None:
    # An engine that does not answer, a tier this host cannot deliver, the script tier: each is
    # an ordinary failure, and a coding task fails with it.
    with pytest.raises(SandboxPolicyError) as refused:
        task_spec("run", "t04", {}, SandboxTier.SCRIPT)
    assert not isinstance(refused.value, SandboxNotWired)
    runtime, cli = _gvisored()
    cli.fail["info"] = "Cannot connect to the Docker daemon"
    with pytest.raises(SandboxError) as refused:
        runtime.ensure(SPEC)
    assert not isinstance(refused.value, SandboxNotWired), refused.value
    runtime, cli = _runtime()  # a rootful engine without gVisor: the tier is undeliverable
    with pytest.raises(SandboxUnavailable) as refused:
        runtime.ensure(SPEC)
    assert not isinstance(refused.value, SandboxNotWired), refused.value


# ---------------------------------------- the stream through a real process (no engine)


def test_a_tree_given_as_bytes_goes_through_a_process_s_stdin() -> None:
    # `put_tree` hands the engine a tar as bytes; a process's stdin is a descriptor, not a
    # buffer. Measured on a real sandbox (027 T209, docker-1.log): "docker: fileno".
    tree = io.BytesIO()
    with tarfile.open(fileobj=tree, mode="w") as tar:
        info = tarfile.TarInfo("./one")
        info.size = 3
        tar.addfile(info, io.BytesIO(b"one"))
    payload = tree.getvalue()

    with _opened(payload) as source, tempfile.TemporaryFile() as sink:
        done = cli_stream(["sh", "-c", "cat"], source, sink, 30)
        sink.seek(0)
        assert (done.returncode, sink.read()) == (0, payload)


@docker_row
def test_docker_a_script_of_the_task_s_tree_runs_inside(
    needs_engine: None,
    sandbox_image: str,
    no_leftover_sandboxes: list[str],
    unique_id: str,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    # A coding task builds and runs what it writes: a project script, a venv's interpreter, a
    # test binary. The workspace is a tmpfs, and gVisor mounts a tmpfs noexec unless the words
    # say `exec` (027 T209 measured: `./x.sh` was "Permission denied" with mode 755 intact).
    monkeypatch.setenv(SANDBOX_IMAGE_ENV, sandbox_image)
    monkeypatch.setenv(LOCKS_ROOT_ENV, str(tmp_path / "locks"))
    sandbox_id = sandbox_id_for("row", unique_id)
    no_leftover_sandboxes.append(NAME_PREFIX + sandbox_id)
    set_worker_runtime(ContainerRuntime())
    worktree = tmp_path / "wt"
    worktree.mkdir()
    script = worktree / "run.sh"
    script.write_text("#!/bin/sh\necho ran\n", encoding="utf-8")
    script.chmod(0o755)
    try:
        task = open_task_sandbox("row", unique_id, worktree=worktree, env={})
        task.send_tree()
        code, out, err = _run_inside(task, "sh", "-c", "./run.sh")
        task.end()
    finally:
        set_worker_runtime(None)

    assert (code, out, err) == (0, "ran\n", "")


# ------------------------------------------------------- the worktree's two ways (no engine needed)


def test_a_repository_inside_the_tree_does_not_travel_with_it(tmp_path: Path) -> None:
    # The worker's worktree carries its own ``.git`` file, and anything below the tree may carry
    # a repository of its own (a submodule, a directory the agent initialised): none of them is
    # the sandbox's to see.
    from sdlc.vcs.worktree import pack_worktree

    worktree = _worktree(tmp_path / "wt")
    (worktree / "sub" / ".git").mkdir(parents=True)
    (worktree / "sub" / ".git" / "config").write_text("[core]\n", encoding="utf-8")
    (worktree / "sub" / "keep.txt").write_text("kept\n", encoding="utf-8")

    names = _names(pack_worktree(worktree))

    assert "./sub/keep.txt" in names and "./src/a.py" in names
    assert not [name for name in names if ".git" in Path(name).parts], names


def test_a_tar_that_reaches_outside_the_worktree_is_read_as_data(tmp_path: Path) -> None:
    # What comes out of a sandbox is the sandbox's own output: it is read as data, never trusted.
    from sdlc.vcs.worktree import unpack_worktree

    worktree = tmp_path / "wt"
    worktree.mkdir()
    outside = tmp_path / "outside.txt"
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w") as tar:
        info = tarfile.TarInfo("../outside.txt")
        info.size = 4
        tar.addfile(info, io.BytesIO(b"nope"))
        inside = tarfile.TarInfo("./inside.txt")
        inside.size = 2
        tar.addfile(inside, io.BytesIO(b"ok"))

    with pytest.raises(tarfile.FilterError, match="outside"):
        unpack_worktree(worktree, buffer.getvalue())

    assert not outside.exists()
