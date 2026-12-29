"""A code task's checkpoint: a pushed branch and a session snapshot, and the way back from them
(027 T210; FR-PLT-021, NFR-P7-11).

At each checkpoint the task's HEAD is force-pushed to :func:`checkpoint_branch` on ``origin``, and
one gzip tar, overwritten each time, goes into the ``sessions`` bucket: a ``manifest.json``, the
transcript compacted (``session.jsonl``), and under ``home/`` the files the harness CLI keeps of
its session in the sandbox's HOME. A lost host's work is re-made from the two.

A repository without an ``origin`` has nowhere to push to. Under the ``dev`` profile that is a
warning and the record says so; under any other profile it fails the run. A push that fails fails
it under every profile.

Nothing secret is kept: HOME is read through an allowlist, credential files are left out, what is
kept is scrubbed, and the origin is recorded without its userinfo."""

from __future__ import annotations

import hashlib
import io
import json
import logging
import re
import tarfile
import time
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from urllib.parse import urlsplit, urlunsplit

from temporalio.exceptions import ApplicationError

from sdlc.artifacts.store import artifact_store, safe_name
from sdlc.core.models import ArtifactRef
from sdlc.harness.models import CheckpointRecord, HarnessSession, SessionEvent
from sdlc.harness.session import compact_session, scrub_session, session_to_jsonl
from sdlc.memory.scrub import scrub
from sdlc.profile import DEV, profile
from sdlc.sandbox.engine import HOME
from sdlc.sandbox.policy import worker_runtime_if_any
from sdlc.sandbox.runtime import ENGINE_TIERS, Sandbox, SandboxError, sandbox_id_for
from sdlc.vcs.git import _git

_log = logging.getLogger(__name__)

CHECKPOINT_PREFIX = "sdlc-checkpoint"
SNAPSHOT_KIND = "harness_snapshot"
PUSH_TRIES = 3
PUSH_BACKOFF_S = 0.5
HOME_CAP_BYTES = 50 * 1024 * 1024
MANIFEST_CAP_BYTES = 1024 * 1024

# Where each harness CLI keeps its session, relative to HOME. Nothing outside is read or put back.
SESSION_DIRS: dict[str, tuple[str, ...]] = {
    "claude_code": (".claude/projects",),
    "opencode": (".local/share/opencode/storage",),
    "cursor": (".cursor/chats",),
}


@dataclass
class SandboxCheckpointInput:
    run_id: str
    task_id: str
    worktree: str
    harness: str | None = None
    session_id: str | None = None
    session_ref: ArtifactRef | None = None
    attempt: int = 1
    in_sandbox: bool = True  # False: the work ran on the worker, and there is no HOME to read


@dataclass
class SandboxRestoreInput:
    run_id: str
    task_id: str
    worktree: str


@dataclass
class RestoreRecord:
    worktree_restored: bool
    session_restored: bool
    commit_sha: str | None


def _ref_part(text: str) -> str:
    part = re.sub(r"[^A-Za-z0-9_.-]", "-", text)
    part = re.sub(r"\.{2,}", "-", part).strip(".-")
    if part.endswith(".lock"):
        part = part[: -len(".lock")] + "-lock"
    if part == text and part:
        return part
    return f"{part or 'x'}-{hashlib.sha256(text.encode()).hexdigest()[:8]}"


def checkpoint_branch(run_id: str, task_id: str) -> str:
    """The branch a task's checkpoints are pushed to: the same for the same run and task, and
    outside ``sdlc/``, where a task's own branch would be its parent directory."""
    return f"{CHECKPOINT_PREFIX}/{_ref_part(run_id)}/{_ref_part(task_id)}"


def task_of_worktree(worktree: str) -> tuple[str, str] | None:
    """The run and task a worktree's branch ``sdlc/<run>/<task>`` names, or None."""
    branch = _current_branch(worktree)
    parts = branch.split("/") if branch else []
    return (parts[1], parts[2]) if len(parts) == 3 and parts[0] == "sdlc" else None


def _current_branch(worktree: str) -> str | None:
    done = _git(["branch", "--show-current"], worktree)
    return done.stdout.strip() or None if done.returncode == 0 else None


def _without_userinfo(url: str) -> str:
    """An http(s) url loses its userinfo, any other url its password; an ssh login stays."""
    if "://" not in url:
        return url
    parts = urlsplit(url)
    userinfo, at, host = parts.netloc.rpartition("@")
    if not at:
        return url
    if parts.scheme not in ("http", "https"):
        host = f"{userinfo.partition(':')[0]}@{host}"
    return urlunsplit(parts._replace(netloc=host))


def _clean(text: str) -> str:
    return scrub(re.sub(r"(\w+://)[^/\s'\"]+@", r"\1", text)).strip()


def _snapshot_names(run_id: str, task_id: str) -> tuple[str, str]:
    run = safe_name(run_id)
    if not run.strip("."):
        run = "_"
    return run, f"{safe_name(task_id)}.snapshot.tar.gz"


# ------------------------------------------------------------------------------ checkpoint


def checkpoint(inp: SandboxCheckpointInput) -> CheckpointRecord:
    head = _git(["rev-parse", "HEAD"], inp.worktree)
    sha = head.stdout.strip() if head.returncode == 0 else None
    origin = _git(["remote", "get-url", "origin"], inp.worktree)
    branch: str | None = None
    skipped: str | None = None
    if origin.returncode == 0:
        branch = checkpoint_branch(inp.run_id, inp.task_id)
        _push(inp.worktree, branch)
    else:
        current = profile()
        skipped = f"no origin remote in {inp.worktree!r}: no checkpoint branch was pushed"
        if current != DEV:
            raise ApplicationError(
                f"profile {current!r} needs a checkpoint branch and there is no origin remote "
                f"in {inp.worktree!r}",
                type="CheckpointNoOrigin",
                non_retryable=True,
            )
        _log.warning("checkpoint of task %r: %s", inp.task_id, skipped)
    manifest = {
        "branch": branch,
        "task_branch": _current_branch(inp.worktree),
        "commit_sha": sha,
        "origin": _without_userinfo(origin.stdout.strip()) if branch else None,
        "session_id": inp.session_id,
        "harness": inp.harness,
        "attempt": inp.attempt,
        "pushed": branch is not None,
        "skipped_reason": skipped,
    }
    run, name = _snapshot_names(inp.run_id, inp.task_id)
    snapshot = artifact_store().put(SNAPSHOT_KIND, run, name, _pack(inp, manifest))
    return CheckpointRecord(
        branch=branch,
        commit_sha=sha,
        pushed=branch is not None,
        skipped_reason=skipped,
        snapshot=snapshot,
    )


def _push(worktree: str, branch: str) -> None:
    for attempt in range(1, PUSH_TRIES + 1):
        done = _git(["push", "--force", "origin", f"HEAD:refs/heads/{branch}"], worktree)
        if done.returncode == 0:
            return
        if attempt < PUSH_TRIES:
            time.sleep(PUSH_BACKOFF_S * attempt)
    raise ApplicationError(
        f"checkpoint push to {branch!r} failed after {PUSH_TRIES} tries: "
        f"{_clean(done.stderr or done.stdout)[-2000:]}",
        type="CheckpointPushFailed",
    )


def _pack(inp: SandboxCheckpointInput, manifest: dict[str, object]) -> bytes:
    files: dict[str, bytes] = {"manifest.json": json.dumps(manifest, indent=2).encode()}
    transcript = _compacted(inp.session_ref)
    if transcript is not None:
        files["session.jsonl"] = transcript
    for path, data in _home_files(inp).items():
        files[f"home/{path}"] = data
    return _tar(files, "w:gz")


def _tar(files: dict[str, bytes], mode: str) -> bytes:
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode=mode) as tar:  # type: ignore[call-overload]
        for name, data in files.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            info.mode = 0o600
            tar.addfile(info, io.BytesIO(data))
    return buffer.getvalue()


def _compacted(ref: ArtifactRef | None) -> bytes | None:
    """The stored transcript, compacted; None where there is none to read."""
    if ref is None:
        return None
    try:
        lines = artifact_store().get(ref).decode("utf-8").splitlines()
        head = HarnessSession.model_validate_json(lines[0])
        events = [SessionEvent.model_validate_json(line) for line in lines[1:] if line.strip()]
        session = scrub_session(head.model_copy(update={"events": events}))
        return session_to_jsonl(compact_session(session)).encode("utf-8")
    except Exception:  # noqa: BLE001 -- the branch and HOME are still worth keeping
        _log.warning("checkpoint: the transcript could not be read", exc_info=True)
        return None


def _session_path(name: str, harness: str | None) -> str | None:
    """A tar member's name as a path under HOME, when it is a session file of this harness."""
    path = PurePosixPath(name)
    if path.is_absolute() or ".." in path.parts:
        return None
    text = path.as_posix()
    if not any(text.startswith(f"{root}/") for root in SESSION_DIRS.get(harness or "", ())):
        return None
    lowered = path.name.lower()
    if lowered.startswith("auth") or "credential" in lowered:
        return None
    return text


def _engine_sandbox(run_id: str, task_id: str):
    runtime = worker_runtime_if_any()
    if runtime is None or runtime.tier not in ENGINE_TIERS:
        return None
    return runtime, Sandbox(sandbox_id_for(run_id, task_id), runtime.tier, "")


def _home_files(inp: SandboxCheckpointInput) -> dict[str, bytes]:
    """The harness's session files in the sandbox's HOME, scrubbed. The ``process`` tier's HOME
    is the worker's own and is never read."""
    held = _engine_sandbox(inp.run_id, inp.task_id) if inp.in_sandbox else None
    if held is None or inp.harness not in SESSION_DIRS:
        return {}
    runtime, sandbox = held
    try:
        return _scrubbed_session_files(runtime.get_tree(sandbox, HOME), inp.harness)
    except Exception:  # noqa: BLE001
        # No sandbox here (no image wired), one a timeout has already ended, or a HOME that
        # cannot be read: the branch and the transcript are still this checkpoint.
        _log.warning("checkpoint: no sandbox HOME for task %r", inp.task_id, exc_info=True)
        return {}


def _scrubbed_session_files(tree: bytes, harness: str) -> dict[str, bytes]:
    kept: dict[str, bytes] = {}
    total = 0
    with tarfile.open(fileobj=io.BytesIO(tree), mode="r:*") as tar:
        for member in tar:
            path = _session_path(member.name, harness)
            if path is None or not member.isfile() or total + member.size > HOME_CAP_BYTES:
                continue
            handle = tar.extractfile(member)
            if handle is None:
                continue
            try:
                data = scrub(handle.read().decode("utf-8")).encode("utf-8")
            except Exception:  # noqa: BLE001 -- what cannot be scrubbed is not kept
                continue
            kept[path] = data
            total += len(data)
    return kept


# ------------------------------------------------------------------------------ restore


def restore(inp: SandboxRestoreInput) -> RestoreRecord:
    nothing = RestoreRecord(worktree_restored=False, session_restored=False, commit_sha=None)
    run, name = _snapshot_names(inp.run_id, inp.task_id)
    store = artifact_store()
    try:
        data = store.get(store.ref_for(SNAPSHOT_KIND, run, name))
        files = _bounded_members(data)
        manifest = json.loads(files["manifest.json"])
        if not isinstance(manifest, dict):
            raise ValueError("the manifest is no object")
    except FileNotFoundError:
        return nothing
    except (tarfile.TarError, KeyError, ValueError, EOFError, OSError):
        _log.warning("restore of task %r: the snapshot is unreadable", inp.task_id, exc_info=True)
        return nothing
    restored = _restore_worktree(inp, manifest)
    sha = manifest.get("commit_sha")
    return RestoreRecord(
        worktree_restored=restored,
        session_restored=_restore_home(inp, manifest, files),
        commit_sha=sha if isinstance(sha, str) else None,
    )


def _bounded_members(data: bytes) -> dict[str, bytes]:
    """The manifest and the home files of a snapshot, never more than their caps in memory: a
    snapshot is bytes from a bucket, and a small one can inflate to any size."""
    files: dict[str, bytes] = {}
    home = 0
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:*") as tar:
        for member in tar:
            name = member.name.removeprefix("./")
            if not member.isfile():
                continue
            if name == "manifest.json":
                if member.size > MANIFEST_CAP_BYTES:
                    raise ValueError("the manifest is over its cap")
            elif name.startswith("home/") and home + member.size <= HOME_CAP_BYTES:
                home += member.size
            else:
                continue
            handle = tar.extractfile(member)
            if handle is not None:
                files[name] = handle.read()
    return files


def _restore_worktree(inp: SandboxRestoreInput, manifest: dict) -> bool:
    """The worktree re-made from the checkpoint branch, where its path holds nothing."""
    target = Path(inp.worktree)
    origin = manifest.get("origin")
    branch = checkpoint_branch(inp.run_id, inp.task_id)
    if target.exists() or manifest.get("branch") != branch or not isinstance(origin, str):
        return False
    target.parent.mkdir(parents=True, exist_ok=True)
    done = _git(
        ["clone", "--quiet", "--branch", branch, "--", origin, str(target)], str(target.parent)
    )
    if done.returncode != 0:
        _log.warning("restore of task %r: clone failed: %s", inp.task_id, _clean(done.stderr))
        return False
    task_branch = manifest.get("task_branch")
    if isinstance(task_branch, str) and task_branch.startswith("sdlc/"):
        _git(["checkout", "--quiet", "-B", task_branch], str(target))
    return True


def _restore_home(inp: SandboxRestoreInput, manifest: dict, files: dict[str, bytes]) -> bool:
    held = _engine_sandbox(inp.run_id, inp.task_id)
    harness = manifest.get("harness")
    if held is None or not isinstance(harness, str):
        return False
    kept: dict[str, bytes] = {}
    for name, data in files.items():
        path = _session_path(name.removeprefix("home/"), harness)
        if name.startswith("home/") and path is not None:
            kept[path] = data
    if not kept:
        return False
    runtime, sandbox = held
    try:
        runtime.put_tree(sandbox, _tar(kept, "w"), HOME)
    except SandboxError:
        _log.warning("restore of task %r: no sandbox to put HOME into", inp.task_id, exc_info=True)
        return False
    return True
