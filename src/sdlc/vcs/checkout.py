"""A run's branches travel through ``origin``, so that no activity needs a particular host
(027 T221; ADR-29).

Every sandbox host has its own base clone at the run's repository path. Branches are pushed as
they move and fetched on demand, and never forced: a branch that moved on ``origin`` is taken
forward or refused. Nothing here carries a credential: an origin is recorded without its userinfo
and every message is redacted. What authenticates is the host's own git configuration.
"""

from __future__ import annotations

import asyncio
import os
import re
import shutil
import tempfile
from dataclasses import replace
from typing import Any
from urllib.parse import urlsplit, urlunsplit

from temporalio import activity
from temporalio.exceptions import ApplicationError

from ..harness.base import heartbeat_while
from .git import _git
from .models import CheckoutSource
from .models import p7_repo_path as p7_repo_path  # where a host keeps a start's clone

# a git command of ours never starts a helper a URL names (ext::sh ...)
SAFE = ["-c", "protocol.ext.allow=never"]


def without_userinfo(url: str) -> str:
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


def _redact(text: str) -> str:
    return re.sub(r"(\w+://)[^/\s'\"]+@", r"\1", text).strip()[-2000:]


def _refused(type_: str, message: str, *, retry: bool = False) -> ApplicationError:
    return ApplicationError(_redact(message), type=type_, non_retryable=not retry)


def _failed(what: str, done) -> ApplicationError:
    return _refused("GitRemoteFailed", f"{what}: {done.stderr or done.stdout}", retry=True)


def _branch_name(repo: str, branch: str) -> str:
    """`branch` when it is a ref name, never something git would read as an option."""
    named = None
    if branch[:1] != "-" and "\x00" not in branch:  # a NUL never reaches git's argv
        named = _git(["check-ref-format", "--branch", branch], repo)
    if named is None or named.returncode != 0:
        raise _refused("BadBranchName", f"{branch!r} is no branch name")
    return branch


def _sha(repo: str, ref: str) -> str | None:
    done = _git(["rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}"], repo)
    return done.stdout.strip() if done.returncode == 0 else None


def _is_ancestor(repo: str, older: str, newer: str) -> bool:
    return _git(["merge-base", "--is-ancestor", older, newer], repo).returncode == 0


def has_origin(repo: str) -> bool:
    return _git(["remote", "get-url", "origin"], repo).returncode == 0


def origin_url(repo: str) -> str | None:
    """The origin's url without userinfo, or None."""
    done = _git(["remote", "get-url", "origin"], repo)
    if done.returncode != 0:
        return None
    return without_userinfo(done.stdout.strip()) or None


def on_origin(repo: str, ref: str) -> bool:
    """Whether origin has `ref`. A failure to ask is an error, never a "no"."""
    done = _git([*SAFE, "ls-remote", "--exit-code", "origin", ref], repo)
    if done.returncode not in (0, 2):
        raise _failed("cannot ask origin", done)
    return done.returncode == 0


def push_branch(repo: str, branch: str) -> None:
    """Push `branch` from a repository or worktree; without an origin there is nowhere to."""
    if not has_origin(repo):
        return
    ref = f"refs/heads/{_branch_name(repo, branch)}"
    done = _git([*SAFE, "push", "--quiet", "origin", f"{ref}:{ref}"], repo)
    if done.returncode == 0:
        return
    if re.search(r"non-fast-forward|fetch first|\[rejected\]", done.stderr):
        raise _refused("BranchMoved", f"{branch} moved on origin: {done.stderr}", retry=True)
    raise _failed(f"cannot push {branch}", done)


def sync_branch(repo: str, branch: str) -> bool:
    """Take the local `branch` forward to origin's; whether origin has it. A diverged branch is
    refused: neither side is overwritten."""
    if not has_origin(repo):
        return False
    ref = f"refs/heads/{_branch_name(repo, branch)}"
    if not on_origin(repo, ref):
        return False
    tracking = f"refs/remotes/origin/{branch}"
    done = _git([*SAFE, "fetch", "--quiet", "origin", f"+{ref}:{tracking}"], repo)
    if done.returncode != 0:
        raise _failed(f"cannot fetch {branch}", done)
    local, remote = _sha(repo, ref), _sha(repo, tracking)
    if remote is None:
        raise _refused("GitRemoteFailed", f"{branch} did not arrive from origin", retry=True)
    if local is None:
        done = _git(["update-ref", ref, remote], repo)
    elif local == remote or _is_ancestor(repo, remote, local):
        return True
    elif _is_ancestor(repo, local, remote):
        from .worktree import _find_live_worktree_for_branch

        held = _find_live_worktree_for_branch(repo, ref)
        if held and os.path.isdir(held):  # git refuses to write over what is not committed
            done = _git(["merge", "--quiet", "--ff-only", remote], held)
            if done.returncode != 0:
                raise _refused("CheckoutBlocked", f"cannot take {branch} forward: {done.stderr}")
        else:
            done = _git(["update-ref", ref, remote, local], repo)
    else:
        raise _refused(
            "BranchDiverged", f"{branch} here ({local}) and on origin ({remote}) diverged"
        )
    if done.returncode != 0:
        raise _failed(f"cannot move {branch}", done)
    return True


def _is_repository(path: str) -> bool:
    return os.path.isdir(path) and _git(["rev-parse", "--git-dir"], path).returncode == 0


def ensure_clone(repo_path: str, url: str) -> None:
    """The host's base clone, made from `url` where the path holds none. What is at the path and
    is no repository is left alone. Safe beside another making the same clone: it is made aside
    and renamed into place, so the path never holds half of one."""
    if _is_repository(repo_path):
        return
    if url.startswith("-") or "::" in url:
        raise _refused("BadOriginUrl", "the origin url names a helper or an option")
    occupied = _refused("NoClone", f"{repo_path!r} exists and is no repository")
    if os.path.exists(repo_path) and (not os.path.isdir(repo_path) or os.listdir(repo_path)):
        raise occupied
    target = os.path.abspath(repo_path)
    parent = os.path.dirname(target)
    os.makedirs(parent, exist_ok=True)
    aside = tempfile.mkdtemp(prefix=".clone-", dir=parent)
    try:
        done = _git([*SAFE, "clone", "--quiet", "--", url, aside], parent)
        if done.returncode != 0:
            raise _failed("cannot clone", done)
        # a fresh host may name no committer, and the run's merges and checkpoints commit here
        if _git(["config", "user.email"], aside).returncode != 0:
            _git(["config", "user.name", "sdlc"], aside)
            _git(["config", "user.email", "sdlc@localhost"], aside)
        os.chmod(aside, 0o755)  # mkdtemp's 0700 is not a repository's
        try:
            os.rename(aside, target)
        except OSError:
            if not _is_repository(repo_path):  # else another made it first: theirs stands
                raise occupied from None
    finally:
        shutil.rmtree(aside, ignore_errors=True)


def clone_and_update(repo_path: str, url: str, base_branch: str) -> None:
    """The host's clone of `url` with `base_branch` as origin has it now, so that a clone an
    earlier run made never starts this one from old code."""
    ensure_clone(repo_path, url)
    sync_branch(repo_path, base_branch)


def ensure_checkout(source: CheckoutSource | None, worktree: str) -> str:
    """The worktree of `source`'s branch, made on this host where it is not: the path to use.
    Without a source (an older workflow, or no origin) `worktree` is what it was."""
    if source is None:
        return worktree
    from .integration import adopt_run
    from .worktree import _ensure_worktree

    branch = _branch_name(".", source.branch)  # before anything is cloned or fetched
    ensure_clone(source.repo_path, source.origin_url)
    if branch.startswith("sdlc/") and branch.count("/") >= 2:
        adopt_run(source.repo_path, branch.removeprefix("sdlc/").rsplit("/", 1)[0])
    sync_branch(source.repo_path, branch)
    if _sha(source.repo_path, f"refs/heads/{branch}") is None:
        raise _refused("BranchMissing", f"{branch} is neither here nor on origin")
    if os.path.isdir(worktree):
        inside = _git(["rev-parse", "--is-inside-work-tree"], worktree)
        if inside.returncode == 0:
            return worktree
    return _ensure_worktree(source.repo_path, branch, worktree, branch)


def _beat() -> None:
    try:
        activity.heartbeat()
    except RuntimeError:
        pass  # a direct call: there is no activity to report to


async def on_this_host(inp: Any) -> Any:
    """An activity's input with its worktree made on this host (and its base worktree, where it
    names one that is not here). Without a source the input is what it was."""
    if getattr(inp, "source", None) is None:
        return inp
    from .integration import materialize_base

    async with heartbeat_while(_beat):
        worktree = await asyncio.to_thread(ensure_checkout, inp.source, inp.worktree)
        inp = replace(inp, worktree=worktree)
        base = getattr(inp, "base_worktree", None)
        if base and not os.path.isdir(base) and getattr(inp, "base_sha", ""):
            made = await asyncio.to_thread(materialize_base, worktree, inp.base_sha, base)
            inp = replace(inp, base_worktree=made.path, base_reason=made.reason)
    return inp
