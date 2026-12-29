"""The ``prod`` profile."""

from __future__ import annotations

from .base import *  # noqa: F403
from .base import dmr_settings

DMR_SETTINGS = dmr_settings(validate_responses=False)
