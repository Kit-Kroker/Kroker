"""The install profile, and what ``prod`` refuses (027 T113, FR-PLT-015, FR-PLT-017).

Three profiles exist: ``dev`` (single user, local-process sandbox, development person, the
Temporal development server), ``prod`` (everything on durable stores, mutual TLS between
services) and ``idp`` (the bundled identity provider). ``KROKER_PROFILE`` names one; unset is
``dev``, which is every workstation and every test.

``prod`` keeps no state on a local disk. So under ``prod`` the three store switches must name
their durable backends, and a worker that boots with another value refuses before anything
connects. The compose file writes the three as fixed values; this refusal is what holds when a
worker is started by hand with another environment. Later tasks add to it (the sandbox tiers,
the development person).
"""

from __future__ import annotations

import os
from collections.abc import Mapping

PROFILE_ENV = "KROKER_PROFILE"
"""The install profile. Unset or blank is ``dev``."""

DEV = "dev"
PROD = "prod"
IDP = "idp"
PROFILES = (DEV, PROD, IDP)

DURABLE_STORES = {
    "SDLC_BOARD_BACKEND": "postgres",
    "SDLC_LEDGER_BACKEND": "postgres",
    "SDLC_ARTIFACT_BACKEND": "s3",
}
"""Each store switch and the only value it may hold under ``prod``."""


class ProfileConfigError(ValueError):
    """The profile or a store switch under it is wrong. The message names the variable."""


def profile(environ: Mapping[str, str] | None = None) -> str:
    """The profile the environment names: ``dev``, ``prod`` or ``idp``. Unset or blank is ``dev``;
    anything else is a ``ProfileConfigError`` naming ``KROKER_PROFILE`` and the value."""
    env = os.environ if environ is None else environ
    value = env.get(PROFILE_ENV, "").strip()
    if not value:
        return DEV
    if value not in PROFILES:
        raise ProfileConfigError(f"{PROFILE_ENV}={value!r} is not a profile this program knows")
    return value


def check_prod_stores(environ: Mapping[str, str] | None = None) -> None:
    """What a worker calls at boot. Under ``prod`` each store switch must hold its durable value,
    set or not; the refusal names the variable, the value it met and the profile. Under the other
    profiles nothing is checked."""
    env = os.environ if environ is None else environ
    if profile(env) != PROD:
        return
    for name, durable in DURABLE_STORES.items():
        value = env.get(name, "").strip()
        if value != durable:
            met = repr(value) if value else "is not set"
            raise ProfileConfigError(
                f"{name} {met} under the {PROD} profile: it must be {durable!r}, "
                "because prod keeps no store on a local disk"
            )
