#!/usr/bin/env python3
"""Derive deploy/sandbox/seccomp.json from Docker's default seccomp profile, by removing syscalls.

The container tier's fallback (027 T205) runs a rootless engine with a syscall filter. A filter
given to the engine replaces Docker's built-in one, so a weaker file would weaken every sandbox:
this script only ever SUBTRACTS from the upstream allowlist, and refuses an upstream it does not
know.

    python3 scripts/contracts/make_seccomp_profile.py <upstream default.json>   # prints it
    python3 scripts/contracts/make_seccomp_profile.py <upstream default.json> --write

The upstream is ``seccomp/default.json`` of https://github.com/moby/profiles (Apache-2.0; it is what
Moby compiles in). Fetch the pinned revision:

    curl -o /tmp/default.json \\
      https://raw.githubusercontent.com/moby/profiles/<UPSTREAM_REVISION>/seccomp/default.json

The file is formatted as upstream formats it (tabs, one name a line), so ``diff`` against the
upstream shows the removals and nothing else, beside the final newline this repo's hooks require.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
PROFILE = ROOT / "deploy" / "sandbox" / "seccomp.json"
UPSTREAM_REVISION = "9ee3204f0d0cfa19ca2c6a7b0fcf5a2b353954ae"
UPSTREAM_SHA256 = "3320527d4568265ac97a077609b1bfd4cfd0d789eeb9239b7e094b1526675406"
UPSTREAM_NAMES = 426

REMOVED: dict[str, str] = {
    "perf_event_open": "performance counters: a side channel, and a way to load the host",
    "ptrace": "attaching to another process of the sandbox, where the harness's tokens live",
    "process_vm_readv": "reading another process's memory, the same way",
    "process_vm_writev": "writing another process's memory, the same way",
}
"""What the profile takes out of upstream's allowlist, each with why. Nothing is ever added."""


def derive(upstream: bytes) -> str:
    """The profile: upstream minus REMOVED, in upstream's own formatting."""
    parsed: dict[str, Any] = json.loads(upstream)
    if json.dumps(parsed, indent="\t") != upstream.decode("utf-8").rstrip("\n"):
        raise SystemExit("the upstream is not in the formatting this script knows; nothing written")
    gone = set(REMOVED)
    before = {name for group in parsed["syscalls"] for name in group["names"]}
    groups = []
    for group in parsed["syscalls"]:
        names = [name for name in group["names"] if name not in gone]
        if names:
            group["names"] = names
            groups.append(group)
    parsed["syscalls"] = groups
    text = json.dumps(parsed, indent="\t") + "\n"
    after = {name for group in groups for name in group["names"]}
    if any(f'"{name}"' in text for name in gone):
        raise SystemExit("a removed syscall is still named in the derived profile; nothing written")
    if after != before - gone:
        raise SystemExit(
            "the derived profile is not the upstream allowlist minus the removed; nothing written"
        )
    if len(after) != UPSTREAM_NAMES - len(gone):
        raise SystemExit(
            f"the upstream names {len(before)} syscalls, not {UPSTREAM_NAMES}; nothing written"
        )
    return text


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument(
        "upstream", type=Path, help="moby/profiles seccomp/default.json, at the pinned revision"
    )
    parser.add_argument(
        "--write", action="store_true", help=f"write {PROFILE.relative_to(ROOT)}; default prints"
    )
    parser.add_argument(
        "--expect-sha256",
        default=UPSTREAM_SHA256,
        help="the upstream revision's hash; pass another only with a reviewed change of this file",
    )
    args = parser.parse_args(argv)
    upstream = args.upstream.read_bytes()
    digest = hashlib.sha256(upstream).hexdigest()
    if digest != args.expect_sha256:
        print(
            f"{args.upstream} has sha256 {digest}, not the pinned {args.expect_sha256}: "
            "this is another upstream revision; derive nothing from it by accident",
            file=sys.stderr,
        )
        return 1
    text = derive(upstream)
    if args.write:
        PROFILE.parent.mkdir(parents=True, exist_ok=True)
        PROFILE.write_text(text, encoding="utf-8")
        print(
            f"wrote {PROFILE.relative_to(ROOT)}: upstream {UPSTREAM_REVISION[:12]} "
            f"minus {sorted(REMOVED)}"
        )
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
